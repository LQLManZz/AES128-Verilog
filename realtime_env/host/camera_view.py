"""The camera window: live camera, ciphertext and decrypted image side by side.

Text goes through Pillow because cv2.putText has no Vietnamese. Colors are BGR throughout, and
Pillow is only handed those arrays, so it needs no conversion.
"""

import time
from collections import deque
from functools import lru_cache
from dataclasses import dataclass
from typing import Callable, List, NamedTuple, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

_WINDOW = "AES-GCM realtime"
_PANEL_HEIGHT = 360
_MAX_PANEL_WIDTH = 624  # 3 * 624 + 4 * 8 = 1904 px: native 1:1 full-width on 1920x1080 without Win32 upscaling
_GAP = 8


def panel_size(frame_size: Tuple[int, int]) -> Tuple[int, int]:
    """Size of one preview panel: preserves aspect ratio natively (4:3 -> 480x360, 16:9 -> 624x351)."""
    width, height = frame_size
    pw = width * _PANEL_HEIGHT // height
    ph = _PANEL_HEIGHT
    if pw > _MAX_PANEL_WIDTH:
        pw = _MAX_PANEL_WIDTH
        ph = max(round(pw * height / width), 1)
    return pw, ph
_HEADER_HEIGHT = 36
_CAPTION_HEIGHT = 24
_METRIC_HEIGHT = 36  # One status bar under the panels (36+24+360+8+36+8 = 472)
_REDRAW_MS = 30         # About a camera's frame rate, drawing included: faster only takes CPU from the link
_TEXT_PERIOD_S = 0.25   # Redrawing text is the slow part, and numbers that change faster are unreadable
_FAIL_HOLD_S = 0.5      # One failed frame must stay on screen long enough to be seen
_RECENT_S = 3.0         # The slowest frame in use takes about 2.2 s, so the numbers never fall to 0 between frames
_QUIT_KEYS = (ord("q"), 27)
_CIPHER_TAIL = 24 * 1024  # Ciphertext bytes the middle panel shows: an H.264 frame alone fills only a few cells

# High-contrast Projector Dark design tokens (BGR) — shared across all OpenCV/Pillow views
_BACKGROUND = (13, 9, 7)      # #07090D
_CARD = (32, 21, 16)          # #101520
_SURFACE = (51, 34, 26)       # #1A2233
_DIVIDER = (85, 65, 51)       # #334155
_TEXT = (255, 255, 255)       # #FFFFFF
_MUTED = (225, 213, 203)      # #CBD5E1
_ACCENT = (250, 165, 96)      # #60A5FA
_GOOD = (128, 222, 74)        # #4ADE80
_BAD = (82, 82, 255)          # #FF5252
_WARN = (36, 191, 251)        # #FBBF24
_FAIL_PANEL = (21, 17, 43)    # #2B1115

_FONTS = ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf")
_BOLD_FONTS = ("seguisb.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf")
_MONO_FONTS = ("consola.ttf", "DejaVuSansMono.ttf")
_MONO_BOLD_FONTS = ("consolab.ttf", "DejaVuSansMono-Bold.ttf")


def load_font(size: int, bold: bool = False, mono: bool = False):
    if mono:
        candidates = _MONO_BOLD_FONTS if bold else _MONO_FONTS
    else:
        candidates = _BOLD_FONTS if bold else _FONTS
    for name in candidates:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


@lru_cache(maxsize=None)
def _font(size: int, bold: bool = False, mono: bool = False):
    return load_font(size, bold, mono)


def draw_pill(draw: ImageDraw.ImageDraw, left: float, middle: float, text: str, color: tuple,
              fill: tuple = _SURFACE, size: int = 12, bold: bool = True, mono: bool = False) -> float:
    """Rounded status chip with crisp 1px border; returns its width in pixels."""
    font = _font(size, bold, mono)
    pill_width = draw.textlength(text, font=font) + 18
    half_h = max(size // 2 + 5, 10)
    draw.rounded_rectangle((left, middle - half_h, left + pill_width, middle + half_h),
                           radius=half_h, fill=fill, outline=color)
    draw.text((left + pill_width / 2, middle), text, font=font, fill=color, anchor="mm")
    return pill_width


def draw_card(draw: ImageDraw.ImageDraw, box: Tuple[int, int, int, int], title: str = "", right: str = "",
              title_color: tuple = _TEXT, right_color: tuple = _MUTED, header_h: int = 38) -> int:
    """Elevated Swiss card with 1px hairline border and optional header; returns content top y."""
    x0, y0, x1, y1 = box
    draw.rectangle((x0, y0, x1, y1), fill=_CARD, outline=_DIVIDER)
    if not title and not right:
        return y0 + 14
    middle = y0 + header_h // 2
    if title:
        draw.text((x0 + 14, middle), title, font=_font(16, True), fill=title_color, anchor="lm")
    if right:
        draw.text((x1 - 14, middle), right, font=_font(13), fill=right_color, anchor="rm")
    draw.line((x0 + 1, y0 + header_h, x1 - 1, y0 + header_h), fill=_DIVIDER)
    return y0 + header_h + 14


def draw_progress_bar(draw: ImageDraw.ImageDraw, left: int, top: int, width: int, height: int,
                      ratio: float, color: tuple = _ACCENT) -> None:
    """Sleek rounded progress track with clamped fill."""
    clamped = max(0.0, min(1.0, ratio))
    radius = max(height // 2, 2)
    draw.rounded_rectangle((left, top, left + width, top + height), radius=radius, fill=_SURFACE, outline=_DIVIDER)
    fill_w = round(width * clamped)
    if fill_w >= height:
        draw.rounded_rectangle((left, top, left + fill_w, top + height), radius=radius, fill=color)
    elif fill_w > 0:
        draw.rectangle((left + 1, top + 1, left + fill_w, top + height - 1), fill=color)


def draw_header(draw: ImageDraw.ImageDraw, width: int, title: str, badge: str = "", subtitle: str = "",
                right: str = "", title_color=_TEXT, badge_color=_WARN) -> None:
    """Header strip with card fill, hairline divider, title, semantic pill, and compact right context."""
    draw.rectangle((0, 0, width - 1, _HEADER_HEIGHT - 1), fill=_CARD)
    draw.line((0, _HEADER_HEIGHT - 1, width - 1, _HEADER_HEIGHT - 1), fill=_DIVIDER)
    middle = _HEADER_HEIGHT // 2
    left = _GAP + 4
    title_font = _font(16, True)
    draw.text((left, middle), title, font=title_font, fill=title_color, anchor="lm")
    left += draw.textlength(title, font=title_font) + 12
    if badge:
        pill_color = _GOOD if badge == "FPGA" else badge_color
        left += draw_pill(draw, left, middle, badge, pill_color) + 12
    if subtitle:
        draw.text((left, middle), subtitle, font=_font(13), fill=_MUTED, anchor="lm")
    if right:
        draw.text((width - _GAP - 4, middle), right, font=_font(13), fill=_MUTED, anchor="rm")


def draw_caption(draw: ImageDraw.ImageDraw, left: int, width: int, label: str, detail: str = "",
                 detail_color=_MUTED, label_color=_TEXT) -> None:
    """A panel's name above its left edge, aligned monospace detail above its right edge."""
    middle = _HEADER_HEIGHT + _CAPTION_HEIGHT // 2
    draw.text((left, middle), label, font=_font(13, True), fill=label_color, anchor="lm")
    if detail:
        draw.text((left + width, middle), detail, font=_font(12, mono=True), fill=detail_color, anchor="rm")


def draw_status(draw: ImageDraw.ImageDraw, top: int, width: int, items) -> None:
    """One bar of (label, value, color) in equal columns with semantic dots and monospace values."""
    draw.rounded_rectangle((_GAP, top, width - _GAP - 1, top + _METRIC_HEIGHT - 1),
                           radius=4, fill=_CARD, outline=_DIVIDER)
    middle = top + _METRIC_HEIGHT // 2
    column = (width - 2 * _GAP) / len(items)
    for index, (label, value, color) in enumerate(items):
        left = _GAP + index * column
        if index:
            draw.line((left, middle - 9, left, middle + 9), fill=_DIVIDER)
        x = left + 14
        draw.text((x, middle), label, font=_font(12), fill=_MUTED, anchor="lm")
        x += draw.textlength(label, font=_font(12)) + 10
        if color in (_GOOD, _BAD, _WARN):
            draw.ellipse((x, middle - 3, x + 6, middle + 3), fill=color)
            x += 12
        draw.text((x, middle), value, font=_font(14, True, mono=True), fill=color, anchor="lm")


COUNTER_NOTE = "Bộ đếm cũ · kiểm tra ở host"  # Under a frame `accept` refused


@dataclass
class FrameResult:
    number: int
    cipher: bytes
    plain: Optional[bytes]  # The encoded frame, None when a tag failed: nothing of it may reach the screen
    captured_at: float = 0.0  # perf_counter() when the frame left the camera, 0 when unknown
    picture: Optional[np.ndarray] = None  # Decoded by the pipeline; None means decode `plain` as JPEG here
    key_frame: bool = True
    waiting: bool = False  # Tag passed, but H.264 waits for a key frame after an earlier failure
    reason: str = ""  # Why a frame with no plaintext was blocked, such as an attack label or a replay
    refused_by_counter: bool = False  # The tag passed and `accept` refused it (a replay): no plaintext either


class Backlog(NamedTuple):
    waiting: int
    capacity: int
    preroll: int


class Playback:
    """Releases frames at the pace of the camera.

    Without it a link faster than the camera would empty the send queue, and the delay the user
    chose would melt away within seconds. A period of 0 releases everything at once.
    """

    def __init__(self, period_s: float):
        self._period = period_s
        self._frames = deque()
        self._next = 0.0
        self._restart = False

    def __len__(self) -> int:
        return len(self._frames)

    def push(self, result: FrameResult) -> None:
        self._restart = self._restart or not self._frames
        self._frames.append(result)

    def take(self, now: float) -> List[FrameResult]:
        """Only a gap in the frames restarts the beat: a slow redraw catches up, or the delay would grow."""
        if self._restart:
            self._restart = False
            self._next = max(self._next, now)
        due = []
        while self._frames and now >= self._next:
            due.append(self._frames.popleft())
            self._next += self._period
        return due


def cipher_panel(cipher: bytes, size: Tuple[int, int]) -> np.ndarray:
    """Shows the real ciphertext bytes as RGB cells, as cipher.png does for raw pixels.

    A JPEG holds far fewer bytes than the picture has pixels, so the cells are large.
    """
    width, height = size
    columns = max(int((len(cipher) / 3 * width / height) ** 0.5), 1)
    rows = max(len(cipher) // (3 * columns), 1)
    cells = np.frombuffer(cipher[:rows * columns * 3], dtype=np.uint8).reshape(rows, columns, 3)
    return cv2.resize(cells, size, interpolation=cv2.INTER_NEAREST)


class View:
    def __init__(self, title: str, badge: str, frame_size: Tuple[int, int], source_name: str, period_s: float = 0.0,
                 labels: Optional[Tuple[str, str, str]] = None):
        self._title = title
        self._labels = labels  # Replaces the start of the three captions
        self._badge = badge
        self._source_name = source_name
        self._panel = panel_size(frame_size)
        self._width = 3 * self._panel[0] + 4 * _GAP
        self._panels_top = _HEADER_HEIGHT + _CAPTION_HEIGHT
        self._metrics_top = self._panels_top + self._panel[1] + _GAP
        height = self._metrics_top + _METRIC_HEIGHT + _GAP
        self.canvas = np.full((height, self._width, 3), _BACKGROUND, dtype=np.uint8)
        self._fonts = {size: load_font(size) for size in (13, 14, 15, 19, 32, 34)}

        self._playback = Playback(period_s)
        self._shown: Optional[FrameResult] = None
        self._cipher_tail = bytearray()
        self._waiting = False
        self._cipher = self._empty_panel()
        self._plain = self._empty_panel()
        self._last_number = 0
        self._delay_s: Optional[float] = None
        self._failed_number = 0
        self._failed_reason = ""
        self._failed_by_counter = False
        self._failed_until = 0.0
        self._filled = 0
        self._text_at = 0.0

    def publish(self, result: FrameResult) -> None:
        """Called by the decrypt stage."""
        self._playback.push(result)

    def _empty_panel(self) -> np.ndarray:
        return np.full((self._panel[1], self._panel[0], 3), _CARD, dtype=np.uint8)

    def _write(self, image: np.ndarray, position: Tuple[int, int], text: str, size: int, color=_TEXT, anchor="la") -> None:
        layer = Image.fromarray(image)
        ImageDraw.Draw(layer).text(position, text, font=self._fonts[size], fill=color, anchor=anchor)
        image[:] = np.asarray(layer)

    def _take_results(self, now: float) -> None:
        due = self._playback.take(now)
        if not due:
            return
        for result in due:  # A redraw may skip frames, but never a failed one
            self._cipher_tail += result.cipher
            if result.plain is None:
                self._failed_number = result.number
                self._failed_reason = result.reason
                self._failed_by_counter = result.refused_by_counter
                self._failed_until = now + _FAIL_HOLD_S
                self._text_at = 0.0  # The numbers must not keep saying PASS beside a failed frame
        del self._cipher_tail[:-_CIPHER_TAIL]
        result = due[-1]
        self._shown = result
        self._last_number = result.number
        self._delay_s = now - result.captured_at if result.captured_at else None
        self._cipher = cipher_panel(bytes(self._cipher_tail), self._panel)
        self._waiting = result.waiting
        if result.plain is None or result.waiting:
            self._plain = None
            return
        plain = result.picture
        if plain is None:
            plain = cv2.imdecode(np.frombuffer(result.plain, dtype=np.uint8), cv2.IMREAD_COLOR)
        self._plain = cv2.resize(plain, self._panel, interpolation=cv2.INTER_AREA)

    def _buffering_panel(self, backlog: Backlog) -> np.ndarray:
        self._filled = max(self._filled, backlog.waiting)  # The queue shrinks once sending starts
        panel = self._empty_panel()
        middle = (self._panel[0] // 2, self._panel[1] // 2)
        filled = min(self._filled, backlog.preroll)
        ratio = filled / max(backlog.preroll, 1)
        bar_w = min(200, max(self._panel[0] - 40, 20))
        layer = Image.fromarray(panel)
        draw_progress_bar(ImageDraw.Draw(layer), middle[0] - bar_w // 2, middle[1] + 12, bar_w, 8, ratio, _ACCENT)
        panel[:] = np.asarray(layer)
        self._write(panel, (middle[0], middle[1] - 12), f"Đang đệm {filled}/{backlog.preroll}", 15, _MUTED, "mm")
        return panel

    def _third_panel(self, now: float) -> Tuple[np.ndarray, tuple]:
        if now >= self._failed_until and self._plain is not None:
            return self._plain, _GOOD if self._shown else _DIVIDER
        panel = np.full((self._panel[1], self._panel[0], 3), _FAIL_PANEL, dtype=np.uint8)
        middle = (self._panel[0] // 2, self._panel[1] // 2)
        waiting = self._waiting and now >= self._failed_until
        # The IP refuses a bad tag (TAG FAIL); a replay has a good tag and only the host's counter check stops it
        by_counter = self._failed_by_counter and not waiting
        self._write(panel, (middle[0], middle[1] - 22), "BỊ CHẶN" if by_counter else "TAG FAIL", 32, _TEXT, "mm")
        detail = "chờ khung I" if waiting else (self._failed_reason or "không xuất plaintext")
        self._write(panel, (middle[0], middle[1] + 18), f"Khung {self._failed_number}: {detail}", 14, _TEXT, "mm")
        if by_counter:
            self._write(panel, (middle[0], middle[1] + 42), COUNTER_NOTE, 13, _MUTED, "mm")
        return panel, _BAD

    def _captions(self, dropped: int) -> Tuple[Tuple[str, str], ...]:
        """(name, what it holds now) for each panel; the details wait for the first frame."""
        heads = self._labels or (self._source_name, "Ciphertext", "Giải mã")
        first = f"bỏ {dropped}" if dropped else ""
        if self._shown is None:
            return (heads[0], first), (heads[1], ""), (heads[2], "")
        kind = "I" if self._shown.key_frame else "P"
        size_kb = len(self._shown.cipher) / 1024
        delay = "" if self._delay_s is None else f" · {self._delay_s:.2f}s"
        return ((heads[0], first), (heads[1], f"#{self._last_number} ({kind}) · {size_kb:.1f} KB"),
                (heads[2], f"#{self._last_number}{delay}"))

    def _draw_text(self, stats, dropped: int, backlog: Optional[Backlog]) -> None:
        stats.display_delay_s = self._delay_s
        layer = Image.new("RGB", (self._width, self._panels_top), _BACKGROUND)
        draw = ImageDraw.Draw(layer)
        draw_header(draw, self._width, "AES-GCM", badge=self._badge, right=self._title)
        for index, (label, detail) in enumerate(self._captions(dropped)):
            draw_caption(draw, _GAP + index * (self._panel[0] + _GAP), self._panel[0], label, detail,
                         _WARN if index == 0 else _MUTED)  # Only dropped frames show on the first panel
        self.canvas[:self._panels_top] = np.asarray(layer)

        bottom = self.canvas[self._metrics_top:]
        layer = Image.new("RGB", (self._width, bottom.shape[0]), _BACKGROUND)
        draw_status(ImageDraw.Draw(layer), 0, self._width, self.status_items(stats.recent(_RECENT_S), stats.failed))
        bottom[:] = np.asarray(layer)

    @staticmethod
    def status_items(recent, failed: int) -> Tuple[Tuple[str, str, tuple], ...]:
        """Throughput counts the bytes sent to the IP, framing included: UART 12 Mbaud tops out at 1.2 MB/s."""
        return (("FPS", f"{recent.fps:.1f}", _TEXT),
                ("Độ trễ p95", "--" if recent.rtt_p95 is None else f"{recent.rtt_p95:.1f} ms", _TEXT),
                ("Thông lượng", f"{recent.mbps:.2f} MB/s", _TEXT),
                ("Tag", f"{failed} lỗi" if failed else "PASS", _BAD if failed else _GOOD))

    def compose(self, live: Optional[np.ndarray], stats, dropped: int, backlog: Optional[Backlog] = None) -> np.ndarray:
        """Draws the current state. `live` never waits for the link."""
        now = time.perf_counter()
        self._take_results(now)
        if now - self._text_at >= _TEXT_PERIOD_S:
            self._text_at = now
            self._draw_text(stats, dropped, backlog)

        first = self._empty_panel() if live is None else cv2.resize(live, self._panel, interpolation=cv2.INTER_AREA)
        second, (third, border) = self._cipher, self._third_panel(now)
        if self._shown is None and backlog is not None:
            second = third = self._buffering_panel(backlog)
        for index, panel in enumerate((first, second, third)):
            left = _GAP + index * (self._panel[0] + _GAP)
            self.canvas[self._panels_top:self._panels_top + self._panel[1], left:left + self._panel[0]] = panel
            if index < 2:
                cv2.rectangle(self.canvas, (left - 1, self._panels_top - 1),
                              (left + self._panel[0], self._panels_top + self._panel[1]), _DIVIDER, 1)
        left = _GAP + 2 * (self._panel[0] + _GAP)
        cv2.rectangle(self.canvas, (left - 2, self._panels_top - 2),
                      (left + self._panel[0] + 1, self._panels_top + self._panel[1] + 1), border, 2)
        return self.canvas

    def run(self, peek: Callable, stats, dropped: Callable[[], int], running: Callable[[], bool],
            backlog: Callable[[], Optional[Backlog]] = lambda: None) -> None:
        """Runs on the main thread until the last frame is shown, or the user presses q, Esc or the X button."""
        cv2.namedWindow(_WINDOW, cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)
        cv2.resizeWindow(_WINDOW, self.canvas.shape[1], self.canvas.shape[0])
        try:
            while running() or len(self._playback):
                started = time.perf_counter()
                cv2.imshow(_WINDOW, self.compose(peek(), stats, dropped(), backlog()))
                spent_ms = (time.perf_counter() - started) * 1e3
                key = cv2.waitKey(max(_REDRAW_MS - int(spent_ms), 1)) & 0xFF
                if key in _QUIT_KEYS or cv2.getWindowProperty(_WINDOW, cv2.WND_PROP_VISIBLE) < 1:
                    break
        finally:
            cv2.destroyAllWindows()
