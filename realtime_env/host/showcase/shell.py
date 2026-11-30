"""The showcase window: one OpenCV window that switches between the demo scenes.

A scene is anything with `key`, `title`, `start()`, `stop()`, `compose()` and `on_key(key)`. The shell
owns the window, the title bar, the footer and the keys 0-5, T and q; every other key goes to the scene.
A scene that fails with a link or value error is stopped and named in the footer, and the shell stays usable;
`on_error` then runs (the showcase resyncs the link there). `on_exit` runs once when the window closes.
"""

import time
from typing import Callable, Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw

from .. import run_log
from ..camera_view import _BACKGROUND, _BAD, _CARD, _MUTED, _TEXT, _WARN, load_font
from . import control as remote_control
from . import preflight

WINDOW = "AES-128-GCM showcase"
WIDTH = 1472              # The width of the camera window at 640x480
SCENE_HEIGHT = 504        # The height of that window: a placeholder, and the card of a failed scene
TITLE_HEIGHT = 44
FOOTER_HEIGHT = 40
MESSAGE_S = 3.0
_REDRAW_MS = 30
_QUIT_KEYS = (ord("q"), ord("Q"), 27)
_SCENE_ERRORS = (OSError, TimeoutError, ValueError)
_HINT = "1-5 đổi cảnh   0, T màn phụ   Q thoát"
_PAD = 14

Screens = Dict[str, Callable[[], np.ndarray]]


def _fonts() -> Dict[int, object]:
    return {size: load_font(size) for size in (15, 19, 34)}


def _card(height: int, lines: List[Tuple[str, int, tuple]], fonts: Dict[int, object]) -> np.ndarray:
    """Centered lines of (text, font size, color) on a card the width of the window."""
    layer = Image.fromarray(np.full((height, WIDTH, 3), _CARD, dtype=np.uint8))
    draw = ImageDraw.Draw(layer)
    top = (height - sum(size + 14 for _, size, _ in lines)) // 2
    for text, size, color in lines:
        draw.text((WIDTH // 2, top + size // 2), text, font=fonts[size], fill=color, anchor="mm")
        top += size + 14
    return np.asarray(layer)


class Placeholder:
    """A scene that is not built yet."""

    def __init__(self, key: str, title: str, priority: str):
        self.key, self.title, self.priority = key, title, priority
        self._image: Optional[np.ndarray] = None

    def start(self) -> None:
        pass

    def stop(self) -> None:
        pass

    def compose(self) -> np.ndarray:
        if self._image is None:
            self._image = _card(SCENE_HEIGHT, [(self.title, 34, _TEXT), (f"Sắp có ({self.priority})", 19, _WARN)],
                                _fonts())
        return self._image

    def on_key(self, key: str) -> Optional[str]:
        return None


class Shell:
    def __init__(self, scenes: List, screens: Screens, subtitle: str,
                 on_error: Optional[Callable[[], None]] = None, on_exit: Optional[Callable[[], None]] = None,
                 control=None):
        self.scenes = scenes
        self._control = control  # A ControlServer: attacks typed on another machine, answered on this thread
        self._on_error, self._on_exit = on_error, on_exit
        self._screens = screens
        self._subtitle = subtitle
        self._fonts = _fonts()
        self._index = 0
        self._running = False   # Whether the current scene has been started and not yet stopped
        self._screen: Optional[str] = None
        self._message = ""
        self._message_until = 0.0
        self._error = ""        # Stays until another scene is chosen
        self._strips: Dict[str, Tuple[tuple, np.ndarray]] = {}

    @property
    def scene(self):
        return self.scenes[self._index]

    def _fail(self, error: Exception) -> None:
        self._error = f"[!] {preflight.explain(error, ' → ')}"
        run_log.event("error", f"{self.scene.title}: {self._error}")  # The window shows it; the log keeps it
        self._stop()
        if self._on_error is not None:  # After stop(): no thread of the scene still uses the link
            try:
                self._on_error()
            except _SCENE_ERRORS as reset_error:
                self._error += f" (resync: {reset_error})"

    def _stop(self) -> None:
        if not self._running:
            return
        self._running = False
        try:
            self.scene.stop()
        except _SCENE_ERRORS as error:
            self._error = self._error or f"[!] {error}"

    def _enter(self, index: int) -> None:
        self._stop()
        self._index, self._screen, self._error = index, None, ""
        self._running = True  # Before start(): a scene that fails halfway still gets stop() to release what it opened
        try:
            self.scene.start()
        except _SCENE_ERRORS as error:
            self._fail(error)

    def _say(self, text: str) -> None:
        self._message, self._message_until = text, time.monotonic() + MESSAGE_S

    def handle(self, key: int) -> bool:
        """One key from waitKey. False means quit."""
        if key < 0:
            return True
        key &= 0xFF
        if key in _QUIT_KEYS:
            return False
        if key == 0xFF:
            return True
        letter = chr(key).lower()
        picked = [index for index, scene in enumerate(self.scenes) if scene.key == letter]
        if picked:
            if picked[0] != self._index or not self._running:
                self._enter(picked[0])
            self._screen = None
        elif letter in ("0", "t"):
            self._toggle_screen(letter)
        elif self._running:
            try:
                reply = self.scene.on_key(letter)
            except _SCENE_ERRORS as error:
                self._fail(error)
            else:
                if reply:
                    self._say(reply)
        return True

    def remote(self, text: str, peer: str = "") -> str:
        """A command from the control port: the same keys a person at the window would press."""
        keys, error = remote_control.resolve(text)
        if error:
            return error
        reply = ""
        for key in keys:
            if key in [scene.key for scene in self.scenes] or key in ("0", "t"):
                self.handle(ord(key))
                reply = f"Đang ở cảnh {self.scene.key}: {self.scene.title}" if key not in ("0", "t") else (
                    f"Màn {key.upper()} {'đang mở' if self._screen else 'đã đóng'}")
            elif not self._running:
                reply = f"Cảnh {self.scene.title} đang dừng"
            else:
                try:
                    reply = self.scene.on_key(key) or "Cảnh không phản hồi lệnh này"
                except _SCENE_ERRORS as error:
                    self._fail(error)
                    reply = f"[!] {error}"
        self._say(f"Từ xa: {reply}")
        run_log.event("remote", f"{peer or 'cổng điều khiển'}: {text} -> {reply}")
        return reply

    def _toggle_screen(self, name: str) -> None:
        if name not in self._screens:
            self._say(f"Chưa có màn {name.upper()}")
        else:
            self._screen = None if self._screen == name else name

    def _strip(self, name: str, height: int, parts: List[Tuple[int, str, int, tuple, str]]) -> np.ndarray:
        """Redraws text only when it changed: Pillow is the slow part."""
        key = tuple(parts)
        cached = self._strips.get(name)
        if cached and cached[0] == key:
            return cached[1]
        layer = Image.fromarray(np.full((height, WIDTH, 3), _BACKGROUND, dtype=np.uint8))
        draw = ImageDraw.Draw(layer)
        for x, text, size, color, anchor in parts:
            draw.text((x, height // 2), text, font=self._fonts[size], fill=color, anchor=anchor)
        strip = np.asarray(layer)
        self._strips[name] = (key, strip)
        return strip

    def _body(self) -> np.ndarray:
        if self._screen is not None:
            try:
                return self._screens[self._screen]()
            except _SCENE_ERRORS as error:
                self._screen = None
                self._error = f"[!] {error}"
        if self._running:
            try:
                return self.scene.compose()
            except _SCENE_ERRORS as error:
                self._fail(error)
        return _card(SCENE_HEIGHT, [(self.scene.title, 34, _TEXT), ("Cảnh đã dừng", 19, _BAD),
                                    ("Bấm số của cảnh để chạy lại", 15, _MUTED)], self._fonts)

    def _footer(self) -> np.ndarray:
        parts = [(_PAD, _HINT, 15, _MUTED, "lm")]
        note, color = (self._error, _BAD) if self._error else (
            (self._message, _TEXT) if time.monotonic() < self._message_until else ("", _TEXT))
        if note:
            parts.append((_PAD + int(self._fonts[15].getlength(_HINT)) + 28, note, 15, color, "lm"))
        return self._strip("footer", FOOTER_HEIGHT, parts)

    def compose(self) -> np.ndarray:
        body = self._body()
        if body.shape[1] != WIDTH:
            body = cv2.resize(body, (WIDTH, max(round(body.shape[0] * WIDTH / body.shape[1]), 1)),
                              interpolation=cv2.INTER_AREA)
        title = self._strip("title", TITLE_HEIGHT, [
            (_PAD, f"Cảnh {self.scene.key}/{len(self.scenes)}: {self.scene.title}", 19, _TEXT, "lm"),
            (WIDTH - _PAD, self._subtitle, 15, _MUTED, "rm")])
        return np.vstack([title, body, self._footer()])

    def run(self) -> None:
        """Runs on the main thread until q, Esc or the X button."""
        cv2.namedWindow(WINDOW, cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)
        cv2.resizeWindow(WINDOW, WIDTH, TITLE_HEIGHT + SCENE_HEIGHT + FOOTER_HEIGHT)
        try:
            self._enter(0)
            while True:
                started = time.perf_counter()
                cv2.imshow(WINDOW, self.compose())
                spent_ms = (time.perf_counter() - started) * 1e3
                key = cv2.waitKey(max(_REDRAW_MS - int(spent_ms), 1))
                if self._control is not None:
                    self._control.serve_pending(self.remote)
                if not self.handle(key) or cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
                    break
        finally:
            try:
                self._stop()
            finally:
                try:
                    if self._on_exit is not None:
                        self._on_exit()
                finally:
                    cv2.destroyAllWindows()
