"""The image window: original, ciphertext and decrypted image side by side, pixel for pixel.

It looks like the camera window but shows the files the run wrote, so nothing in it is resampled
unless the image is too large or too small for the screen. Colors are BGR, as in camera_view.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw

from .camera_view import _BACKGROUND, _BAD, _CARD, _FAIL_PANEL, _GAP, _GOOD, _MUTED, _TEXT, load_font

_WINDOW = "AES-GCM image"
_PANEL_MIN = 256  # Smaller images are enlarged by a whole factor, so each pixel stays a crisp square
_PANEL_MAX = 512  # Three 512 px panels fit a 1920 px screen; larger images are reduced smoothly
_HEADER_HEIGHT = 40
_CAPTION_HEIGHT = 26
_METRIC_HEIGHT = 62
_FILES = (("preview.png", "Ảnh gốc"), ("cipher.png", "Ảnh mã"), ("decrypted.png", "Ảnh giải mã"))
_NEXT_KEYS = (ord("n"), ord(" "), 13, 0x270000)  # n, Space, Enter, Right arrow
_BACK_KEYS = (ord("p"), 0x250000)                # p, Left arrow
_QUIT_KEYS = (ord("q"), 27)


@dataclass
class Shown:
    """One image of the run, as the window shows it."""
    name: str
    folder: Path
    detail: str   # Size and AES, e.g. "512x512 gray8 | AES-256-GCM, 1093 chunk"
    verdict: str  # What the run concluded
    passed: bool


def panel_size(size: Tuple[int, int]) -> Tuple[Tuple[int, int], int]:
    """The size a panel draws an image at, keeping its shape, and the OpenCV interpolation to get there."""
    width, height = size
    longest = max(width, height, 1)
    if longest > _PANEL_MAX:
        scale = _PANEL_MAX / longest
        return (max(round(width * scale), 1), max(round(height * scale), 1)), cv2.INTER_AREA
    factor = max(_PANEL_MIN // longest, 1)
    return (width * factor, height * factor), cv2.INTER_NEAREST


def _load(path: Path) -> Optional[np.ndarray]:
    if not path.is_file():
        return None
    with Image.open(path) as image:
        return np.ascontiguousarray(np.asarray(image.convert("RGB"))[:, :, ::-1])


def _write(canvas: np.ndarray, position: Tuple[int, int], text: str, size: int, color=_TEXT, anchor="la") -> None:
    layer = Image.fromarray(canvas)
    ImageDraw.Draw(layer).text(position, text, font=load_font(size), fill=color, anchor=anchor)
    canvas[:] = np.asarray(layer)


def compose(shown: Shown, index: int = 0, count: int = 1) -> np.ndarray:
    """Draws one image of the run: three panels, their captions and the result."""
    pictures = [_load(shown.folder / name) for name, _ in _FILES]
    original = next((picture for picture in pictures if picture is not None), None)
    source = (original.shape[1], original.shape[0]) if original is not None else (_PANEL_MIN, _PANEL_MIN)
    (width, height), interpolation = panel_size(source)
    total = 3 * width + 4 * _GAP
    panels_top = _HEADER_HEIGHT + _CAPTION_HEIGHT
    metrics_top = panels_top + height + _GAP
    canvas = np.full((metrics_top + _METRIC_HEIGHT + _GAP, max(total, 720), 3), _BACKGROUND, dtype=np.uint8)

    _write(canvas, (_GAP + 4, 9), "AES-GCM ảnh", 19)
    _write(canvas, (_GAP + 150, 12), f"{shown.name}   ({index + 1}/{count})", 15, _MUTED)
    hint = "←/→ đổi ảnh, q đóng" if count > 1 else "q đóng"
    _write(canvas, (canvas.shape[1] - _GAP - 4, 12), hint, 15, _MUTED, "ra")
    for column, ((name, label), picture) in enumerate(zip(_FILES, pictures)):
        left = _GAP + column * (width + _GAP)
        _write(canvas, (left, _HEADER_HEIGHT + 3), f"{label} ({name})", 15, _MUTED)
        if picture is None:
            panel = np.full((height, width, 3), _FAIL_PANEL if shown.folder.is_dir() else _CARD, dtype=np.uint8)
            _write(panel, (width // 2, height // 2), "Không có ảnh", 19, _TEXT, "mm")
        elif picture.shape[1::-1] == (width, height):
            panel = picture
        else:
            panel = cv2.resize(picture, (width, height), interpolation=interpolation)
        canvas[panels_top:panels_top + height, left:left + width] = panel
    left = _GAP + 2 * (width + _GAP)  # The border sits in the gap, so every pixel of the image stays visible
    cv2.rectangle(canvas, (left - 2, panels_top - 2), (left + width + 1, panels_top + height + 1),
                  _GOOD if shown.passed else _BAD, 2)

    cards = (("Ảnh", shown.detail, _TEXT), ("Kết quả", shown.verdict, _GOOD if shown.passed else _BAD))
    card_width = (canvas.shape[1] - 3 * _GAP) // 2
    for column, (label, value, color) in enumerate(cards):
        left = _GAP + column * (card_width + _GAP)
        canvas[metrics_top:metrics_top + _METRIC_HEIGHT, left:left + card_width] = _CARD
        _write(canvas, (left + 12, metrics_top + 7), label, 13, _MUTED)
        _write(canvas, (left + 12, metrics_top + 27), value, 19, color)
    return canvas


def show(images: Sequence[Shown]) -> None:
    """Opens the window on the main thread until q, Esc or the X button; the arrows step through the run."""
    if not images:
        return
    index = 0
    cv2.namedWindow(_WINDOW, cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)
    try:
        shown_index = None
        while True:
            if shown_index != index:
                canvas = compose(images[index], index, len(images))
                cv2.resizeWindow(_WINDOW, canvas.shape[1], canvas.shape[0])
                cv2.imshow(_WINDOW, canvas)
                shown_index = index
            key = cv2.waitKeyEx(50)
            if key in _QUIT_KEYS or cv2.getWindowProperty(_WINDOW, cv2.WND_PROP_VISIBLE) < 1:
                break
            if key in _NEXT_KEYS:
                index = min(index + 1, len(images) - 1)
            elif key in _BACK_KEYS:
                index = max(index - 1, 0)
    finally:
        cv2.destroyWindow(_WINDOW)
