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
_GAP = 8
_HEADER_HEIGHT = 36
_CAPTION_HEIGHT = 24
_METRIC_HEIGHT = 32  # One status bar under the panels
_REDRAW_MS = 30         # About a camera's frame rate, drawing included: faster only takes CPU from the link
_TEXT_PERIOD_S = 0.25   # Redrawing text is the slow part, and numbers that change faster are unreadable
_FAIL_HOLD_S = 0.5      # One failed frame must stay on screen long enough to be seen
_RECENT_S = 3.0         # The slowest frame in use takes about 2.2 s, so the numbers never fall to 0 between frames
_QUIT_KEYS = (ord("q"), 27)
_CIPHER_TAIL = 24 * 1024  # Ciphertext bytes the middle panel shows: an H.264 frame alone fills only a few cells

_BACKGROUND = (34, 32, 30)
_CARD = (48, 45, 42)
_TEXT = (235, 235, 235)
_MUTED = (170, 165, 160)
_GOOD = (113, 204, 46)
_BAD = (74, 75, 226)
_WARN = (39, 159, 239)
_FAIL_PANEL = (29, 29, 90)
_DIVIDER = (72, 68, 64)

_FONTS = ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf")
_BOLD_FONTS = ("seguisb.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf")


def load_font(size: int, bold: bool = False):
    for name in _BOLD_FONTS if bold else _FONTS:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


@lru_cache(maxsize=None)
def _font(size: int, bold: bool = False):
    return load_font(size, bold)


def draw_header(draw: ImageDraw.ImageDraw, width: int, title: str, badge: str = "", subtitle: str = "",
                right: str = "", title_color=_TEXT) -> None:
    """Title, then a badge chip or a muted subtitle, and muted context on the right."""
    middle = _HEADER_HEIGHT // 2
    left = _GAP + 4
    draw.text((left, middle), title, font=_font(17, True), fill=title_color, anchor="lm")
    left += draw.textlength(title, font=_font(17, True)) + 12
    if badge:
        badge_width = draw.textlength(badge, font=_font(13)) + 18
        draw.rounded_rectangle((left, middle - 11, left + badge_width, middle + 11), radius=11, outline=_WARN)
        draw.text((left + 9, middle), badge, font=_font(13), fill=_WARN, anchor="lm")
        left += badge_width + 12
    if subtitle:
        draw.text((left, middle), subtitle, font=_font(14), fill=_MUTED, anchor="lm")
    if right:
        draw.text((width - _GAP - 4, middle), right, font=_font(14), fill=_MUTED, anchor="rm")


def draw_caption(draw: ImageDraw.ImageDraw, left: int, width: int, label: str, detail: str = "",
                 detail_color=_MUTED, label_color=_TEXT) -> None:
    """A panel's name above its left edge, what it holds now above its right edge."""
    middle = _HEADER_HEIGHT + _CAPTION_HEIGHT // 2
    draw.text((left, middle), label, font=_font(14), fill=label_color, anchor="lm")
    if detail:
        draw.text((left + width, middle), detail, font=_font(13), fill=detail_color, anchor="rm")


def draw_status(draw: ImageDraw.ImageDraw, top: int, width: int, items) -> None:
    """One bar of (label, value, color) in equal columns, so a changing number never moves its neighbours."""
    draw.rectangle((_GAP, top, width - _GAP - 1, top + _METRIC_HEIGHT - 1), fill=_CARD)
    middle = top + _METRIC_HEIGHT // 2
    column = (width - 2 * _GAP) / len(items)
    for index, (label, value, color) in enumerate(items):
        left = _GAP + index * column
        if index:
            draw.line((left, middle - 8, left, middle + 8), fill=_DIVIDER)
        draw.text((left + 14, middle), label, font=_font(13), fill=_MUTED, anchor="lm")
        value_left = left + 14 + draw.textlength(label, font=_font(13)) + 8
        draw.text((value_left, middle), value, font=_font(15, True), fill=color, anchor="lm")


COUNTER_NOTE = "IP xác thực IV, so bộ đếm ở host"  # Under a frame `accept` refused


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
        self._panel = (frame_size[0] * _PANEL_HEIGHT // frame_size[1], _PANEL_HEIGHT)
        self._width = 3 * self._panel[0] + 4 * _GAP
        self._panels_top = _HEADER_HEIGHT + _CAPTION_HEIGHT
        self._metrics_top = self._panels_top + _PANEL_HEIGHT + _GAP
        height = self._metrics_top + _METRIC_HEIGHT + _GAP
        self.canvas = np.full((height, self._width, 3), _BACKGROUND, dtype=np.uint8)
        self._fonts = {size: load_font(size) for size in (15, 19, 34)}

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
        self._write(panel, middle, f"Đang đệm {min(self._filled, backlog.preroll)}/{backlog.preroll}", 19, _MUTED, "mm")
        return panel

    def _third_panel(self, now: float) -> Tuple[np.ndarray, tuple]:
        if now >= self._failed_until and self._plain is not None:
            return self._plain, _GOOD if self._shown else _CARD
        panel = np.full((self._panel[1], self._panel[0], 3), _FAIL_PANEL, dtype=np.uint8)
        middle = (self._panel[0] // 2, self._panel[1] // 2)
        waiting = self._waiting and now >= self._failed_until
        # The IP refuses a bad tag (TAG FAIL); a replay has a good tag and only the host's counter check stops it
        by_counter = self._failed_by_counter and not waiting
        self._write(panel, (middle[0], middle[1] - 22), "BỊ CHẶN" if by_counter else "TAG FAIL", 34, _TEXT, "mm")
        detail = "chờ khung I" if waiting else (self._failed_reason or "không xuất plaintext")
        self._write(panel, (middle[0], middle[1] + 20), f"Khung {self._failed_number}: {detail}", 15, _TEXT, "mm")
        if by_counter:
            self._write(panel, (middle[0], middle[1] + 44), COUNTER_NOTE, 15, _TEXT, "mm")
        return panel, _BAD

    def _captions(self, dropped: int) -> Tuple[Tuple[str, str], ...]:
        """(name, what it holds now) for each panel; the details wait for the first frame."""
        heads = self._labels or (self._source_name, "Ciphertext", "Sau giải mã")
        first = f"bỏ {dropped} khung" if dropped else ""
        if self._shown is None:
            return (heads[0], first), (heads[1], ""), (heads[2], "")
        kind = "I" if self._shown.key_frame else "P"
        size_kb = len(self._shown.cipher) / 1024
        delay = "" if self._delay_s is None else f" · trễ {self._delay_s:.2f} s"
        return ((heads[0], first), (heads[1], f"khung {self._last_number} ({kind}) · {size_kb:.1f} KB"),
                (heads[2], f"khung {self._last_number}{delay}"))

    def _draw_text(self, stats, dropped: int, backlog: Optional[Backlog]) -> None:
        stats.display_delay_s = self._delay_s
        layer = Image.new("RGB", (self._width, self._panels_top), _BACKGROUND)
        draw = ImageDraw.Draw(layer)
        draw_header(draw, self._width, "AES-GCM realtime", badge=self._badge, right=self._title)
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
        return (("Xử lý", f"{recent.fps:.1f} fps", _TEXT),
                ("Trễ p95", "--" if recent.rtt_p95 is None else f"{recent.rtt_p95:.1f} ms", _TEXT),
                ("Thông lượng", f"{recent.mbps:.2f} MB/s", _TEXT),
                ("Tag", f"{failed} khung lỗi" if failed else "PASS", _BAD if failed else _GOOD))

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
        left = _GAP + 2 * (self._panel[0] + _GAP)
        corner = (left + self._panel[0] - 1, self._panels_top + self._panel[1] - 1)
        cv2.rectangle(self.canvas, (left, self._panels_top), corner, border, 2)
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
