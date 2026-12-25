"""Full-size 3-frame pop-up viewer with synchronized Zoom (1x..16x) and Pan (Key V in Stresstest)."""

from dataclasses import dataclass
from typing import Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw

from ..camera_view import (_ACCENT, _BACKGROUND, _BAD, _CARD, _DIVIDER, _FAIL_PANEL, _GAP, _GOOD, _MUTED, _SURFACE,
                           _TEXT, _WARN, load_font)

_POP_WINDOW = "Stresstest · Kiểm chứng 3 khung (V)"
_HEADER_H = 38
_CAPTION_H = 26
_FOOTER_H = 32
_PANEL_W = 480
_PANEL_H = 380
_MIN_ZOOM = 1.0
_MAX_ZOOM = 16.0
_CLOSE_KEYS = (ord("v"), ord("V"), ord("q"), ord("Q"), 27)


@dataclass
class ZoomState:
    zoom: float = 1.0
    cx: float = 0.5
    cy: float = 0.5

    def clamp(self) -> None:
        self.zoom = max(_MIN_ZOOM, min(_MAX_ZOOM, float(self.zoom)))
        half = 0.5 / self.zoom
        self.cx = max(half, min(1.0 - half, float(self.cx)))
        self.cy = max(half, min(1.0 - half, float(self.cy)))

    def zoom_at(self, factor: float, rx: float, ry: float) -> None:
        old_zoom = self.zoom
        new_zoom = max(_MIN_ZOOM, min(_MAX_ZOOM, old_zoom * factor))
        wx = self.cx + (rx - 0.5) / old_zoom
        wy = self.cy + (ry - 0.5) / old_zoom
        self.zoom = new_zoom
        self.cx = wx - (rx - 0.5) / new_zoom
        self.cy = wy - (ry - 0.5) / new_zoom
        self.clamp()

    def pan(self, dx_frac: float, dy_frac: float) -> None:
        self.cx -= dx_frac / self.zoom
        self.cy -= dy_frac / self.zoom
        self.clamp()

    def reset(self) -> None:
        self.zoom, self.cx, self.cy = 1.0, 0.5, 0.5

    def crop_rect(self, width: int, height: int) -> Tuple[int, int, int, int]:
        self.clamp()
        crop_w = max(1, round(width / self.zoom))
        crop_h = max(1, round(height / self.zoom))
        x0 = round(self.cx * width - crop_w / 2)
        y0 = round(self.cy * height - crop_h / 2)
        x0 = max(0, min(width - crop_w, x0))
        y0 = max(0, min(height - crop_h, y0))
        return x0, y0, x0 + crop_w, y0 + crop_h


def cipher_bytes_to_bgr(cipher_sample: bytes, shape: Tuple[int, int]) -> np.ndarray:
    """Maps genuine IP ciphertext bytes into an RGB/BGR noise texture matching (height, width)."""
    h, w = max(1, shape[0]), max(1, shape[1])
    # Cap texture size to ~1200 px longest side so zoom/pan stays instant even for 7500 px masters
    scale = min(1.0, 1200.0 / max(h, w))
    th, tw = max(1, round(h * scale)), max(1, round(w * scale))
    need = th * tw * 3
    if not cipher_sample:
        return np.full((th, tw, 3), _SURFACE, dtype=np.uint8)
    raw = np.frombuffer(cipher_sample, dtype=np.uint8)
    if raw.size < need:
        reps = (need + raw.size - 1) // raw.size
        raw = np.tile(raw, reps)[:need]
    else:
        raw = raw[:need]
    return raw.reshape((th, tw, 3)).copy()


def _binary_placeholder(label: str, ok: bool) -> np.ndarray:
    panel = np.full((_PANEL_H, _PANEL_W, 3), _CARD if ok else _FAIL_PANEL, dtype=np.uint8)
    layer = Image.fromarray(panel)
    draw = ImageDraw.Draw(layer)
    draw.text((_PANEL_W // 2, _PANEL_H // 2 - 12), label, font=load_font(18, bold=True),
              fill=_GOOD if ok else _BAD, anchor="mm")
    draw.text((_PANEL_W // 2, _PANEL_H // 2 + 16), "Dữ liệu nhị phân", font=load_font(14),
              fill=_MUTED, anchor="mm")
    return np.asarray(layer).copy()


def gcm_pct(passed: int, total: int) -> int:
    """Never rounds partial passes (e.g. 4037/4038) up to 100%."""
    if total <= 0:
        return 0
    if passed >= total:
        return 100
    return min(99, (passed * 100) // total)


def popup_status_text(tag_pass: int, tag_total: int, byte_errors: int, zoom: float) -> str:
    pct = gcm_pct(tag_pass, tag_total)
    z_txt = f"{zoom:.1f}".replace(".", ",")
    if tag_pass == tag_total and tag_total > 0 and byte_errors == 0:
        return f"✓ Tag GCM: {tag_pass}/{tag_total} ({pct}%) · Giải mã khớp gốc (0 lỗi) · Zoom {z_txt}×"
    return f"✗ Tag GCM: {tag_pass}/{tag_total} ({pct}%) · Tag lỗi · Lệch {byte_errors} byte · Zoom {z_txt}×"


def _render_cropped_panel(src: np.ndarray, state: ZoomState, pw: int, ph: int) -> np.ndarray:
    x0, y0, x1, y1 = state.crop_rect(src.shape[1], src.shape[0])
    crop = src[y0:y1, x0:x1]
    interp = cv2.INTER_NEAREST if state.zoom >= 8.0 and crop.shape[1] < pw else cv2.INTER_AREA
    if crop.shape[1] < pw and state.zoom < 8.0:
        interp = cv2.INTER_LINEAR
    return cv2.resize(crop, (pw, ph), interpolation=interp)


def _panel_bounds(total_w: int) -> Tuple[int, int, int]:
    pw = (total_w - 4 * _GAP) // 3
    return pw, _HEADER_H + _CAPTION_H, _PANEL_H


def compose_popup(
    orig_bgr: Optional[np.ndarray],
    cipher_bgr: np.ndarray,
    dec_bgr: Optional[np.ndarray],
    state: ZoomState,
    tag_pass: int,
    tag_total: int,
    byte_errors: int,
    title: str,
) -> np.ndarray:
    """Renders the 3-frame pop-up window (Gốc | Mã hoá | Giải mã) at the current synchronized zoom."""
    total_w = 3 * _PANEL_W + 4 * _GAP
    total_h = _HEADER_H + _CAPTION_H + _PANEL_H + _GAP + _FOOTER_H
    canvas = np.full((total_h, total_w, 3), _BACKGROUND, dtype=np.uint8)

    ok = tag_pass == tag_total and tag_total > 0 and byte_errors == 0
    orig_img = orig_bgr if orig_bgr is not None else _binary_placeholder("Gốc", True)
    dec_img = dec_bgr if dec_bgr is not None else _binary_placeholder("Giải mã khớp gốc" if ok else "Giải mã lỗi", ok)
    sources = (orig_img, cipher_bgr, dec_img)
    pan_y = _HEADER_H + _CAPTION_H

    for col, src in enumerate(sources):
        px = _GAP + col * (_PANEL_W + _GAP)
        canvas[pan_y:pan_y + _PANEL_H, px:px + _PANEL_W] = _render_cropped_panel(src, state, _PANEL_W, _PANEL_H)
        border_col = (_GOOD if ok else _BAD) if col == 2 else _DIVIDER
        cv2.rectangle(canvas, (px - 1, pan_y - 1), (px + _PANEL_W, pan_y + _PANEL_H), border_col, 2 if col == 2 else 1)

    layer = Image.fromarray(canvas)
    draw = ImageDraw.Draw(layer)
    # Header bar
    draw.rectangle((0, 0, total_w - 1, _HEADER_H - 1), fill=_CARD)
    draw.line((0, _HEADER_H - 1, total_w - 1, _HEADER_H - 1), fill=_DIVIDER)
    status = popup_status_text(tag_pass, tag_total, byte_errors, state.zoom)
    draw.text((14, _HEADER_H // 2), status, font=load_font(14, bold=True, mono=True),
              fill=_GOOD if ok else _BAD, anchor="lm")
    if title:
        draw.text((total_w - 14, _HEADER_H // 2), title, font=load_font(13, mono=True),
                  fill=_MUTED, anchor="rm")

    # 3 short captions
    captions = (("Gốc", _TEXT), ("Mã hoá", _WARN), ("Giải mã", _GOOD if ok else _BAD))
    for col, (text, color) in enumerate(captions):
        cx = _GAP + col * (_PANEL_W + _GAP) + _PANEL_W // 2
        draw.text((cx, _HEADER_H + _CAPTION_H // 2), text, font=load_font(15, bold=True), fill=color, anchor="mm")

    # Compact footer
    fy = total_h - _FOOTER_H
    draw.rectangle((0, fy, total_w - 1, total_h - 1), fill=_CARD)
    draw.line((0, fy, total_w - 1, fy), fill=_DIVIDER)
    draw.text((14, fy + _FOOTER_H // 2), "Cuộn / +/-: Zoom đồng bộ · Kéo: Di chuyển · R: 1× · Esc / V: Đóng",
              font=load_font(13), fill=_MUTED, anchor="lm")
    return np.asarray(layer).copy()


def show_popup(
    orig_bgr: Optional[np.ndarray],
    cipher_sample: bytes,
    dec_bgr: Optional[np.ndarray],
    tag_pass: int,
    tag_total: int,
    byte_errors: int,
    title: str,
) -> None:
    """Opens the interactive 3-frame pop-up with synchronized zoom & pan until V, Esc, Q, or X."""
    ref_shape = (orig_bgr.shape[0], orig_bgr.shape[1]) if orig_bgr is not None else (_PANEL_H, _PANEL_W)
    cipher_bgr = cipher_bytes_to_bgr(cipher_sample, ref_shape)
    state = ZoomState()
    dirty = [True]
    drag = {"active": False, "x": 0, "y": 0}
    total_w = 3 * _PANEL_W + 4 * _GAP
    pan_y = _HEADER_H + _CAPTION_H

    def on_mouse(event, x, y, flags, _param):
        if event == cv2.EVENT_MOUSEWHEEL:
            # Find relative cursor position inside whichever panel cursor hovers over
            rx, ry = 0.5, 0.5
            for col in range(3):
                px = _GAP + col * (_PANEL_W + _GAP)
                if px <= x < px + _PANEL_W and pan_y <= y < pan_y + _PANEL_H:
                    rx = (x - px) / _PANEL_W
                    ry = (y - pan_y) / _PANEL_H
                    break
            factor = 1.25 if flags > 0 else 0.8
            state.zoom_at(factor, rx, ry)
            dirty[0] = True
        elif event == cv2.EVENT_LBUTTONDOWN:
            drag["active"], drag["x"], drag["y"] = True, x, y
        elif event == cv2.EVENT_MOUSEMOVE and drag["active"]:
            dx = (x - drag["x"]) / _PANEL_W
            dy = (y - drag["y"]) / _PANEL_H
            drag["x"], drag["y"] = x, y
            state.pan(dx, dy)
            dirty[0] = True
        elif event == cv2.EVENT_LBUTTONUP:
            drag["active"] = False
        elif event == cv2.EVENT_LBUTTONDBLCLK:
            state.reset()
            dirty[0] = True

    cv2.namedWindow(_POP_WINDOW, cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)
    cv2.setMouseCallback(_POP_WINDOW, on_mouse)
    try:
        frame = compose_popup(orig_bgr, cipher_bgr, dec_bgr, state, tag_pass, tag_total, byte_errors, title)
        cv2.resizeWindow(_POP_WINDOW, frame.shape[1], frame.shape[0])
        cv2.imshow(_POP_WINDOW, frame)
        dirty[0] = False
        while True:
            if dirty[0]:
                frame = compose_popup(orig_bgr, cipher_bgr, dec_bgr, state, tag_pass, tag_total, byte_errors, title)
                cv2.imshow(_POP_WINDOW, frame)
                dirty[0] = False
            key = cv2.waitKey(25)
            if cv2.getWindowProperty(_POP_WINDOW, cv2.WND_PROP_VISIBLE) < 1:
                break
            if key < 0:
                continue
            k = key & 0xFF
            if k in _CLOSE_KEYS:
                break
            if k in (ord("r"), ord("R")):
                state.reset()
                dirty[0] = True
            elif k in (ord("+"), ord("=")):
                state.zoom_at(1.35, 0.5, 0.5)
                dirty[0] = True
            elif k in (ord("-"), ord("_")):
                state.zoom_at(1 / 1.35, 0.5, 0.5)
                dirty[0] = True
    finally:
        try:
            cv2.destroyWindow(_POP_WINDOW)
        except cv2.error:
            pass
