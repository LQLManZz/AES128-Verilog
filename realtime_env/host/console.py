"""Step-by-step console report, also saved as a picture of exactly what was printed."""

import hashlib
import os
import sys
from pathlib import Path
from typing import Iterable, List, Optional, Sequence, Set, Tuple

from PIL import Image, ImageDraw, ImageFont

from . import run_log

_FONT_CANDIDATES = (r"C:\Windows\Fonts\consola.ttf", "DejaVuSansMono.ttf")
_FONT_SIZE = 16
_LINE_HEIGHT = 20
_MARGIN = 16
_SECTION_WIDTH = 78
_PICTURE_MIN = 256   # Smaller pictures are enlarged by a whole factor, so each pixel stays a crisp square
_PICTURE_MAX = 1024  # Larger ones are reduced smoothly, or the console picture grows past any screen
_BACKGROUND = (12, 12, 12)
_STYLES = {
    "": (204, 204, 204),
    "title": (97, 214, 214),
    "pass": (35, 209, 139),
    "fail": (241, 76, 76),
    "dim": (140, 140, 140),
}
_ANSI = {"title": "96", "pass": "92", "fail": "91", "dim": "90"}


def grouped(data: bytes) -> str:
    """Hex in groups of 8 digits, like a hardware register dump."""
    text = data.hex()
    return " ".join(text[i:i + 8] for i in range(0, len(text), 8))


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


def display_size(size: Tuple[int, int]) -> Tuple[Tuple[int, int], Image.Resampling]:
    """The size a picture is drawn at in the console picture, keeping its shape, and how to get there."""
    width, height = size
    longest = max(width, height, 1)
    if longest > _PICTURE_MAX:
        scale = _PICTURE_MAX / longest
        return (max(round(width * scale), 1), max(round(height * scale), 1)), Image.Resampling.LANCZOS
    factor = max(_PICTURE_MIN // longest, 1)
    return (width * factor, height * factor), Image.Resampling.NEAREST


def pick_chunks(count: int, show: int, keep: Set[int]) -> List[Optional[int]]:
    """Returns the chunks to print, first and last `show` plus `keep`; None marks a gap."""
    wanted = sorted({*range(min(show, count)), *range(max(count - show, 0), count), *keep})
    picked: List[Optional[int]] = []
    for index in wanted:
        if picked and picked[-1] != index - 1:
            picked.append(None)
        picked.append(index)
    return picked


class Report:
    """Prints each line as it happens and remembers it for save_png()."""

    def __init__(self, show_chunks: int = 3):
        self.show_chunks = show_chunks
        self.items: List[Tuple[str, object, str]] = []
        # Running an empty command is the documented way to enable ANSI on Windows consoles
        self._colors = sys.stdout.isatty() and os.system("") == 0

    def line(self, text: str = "", style: str = "") -> None:
        self.items.append(("text", text, style))
        run_log.console(text)
        code = _ANSI.get(style)
        print(f"\x1b[{code}m{text}\x1b[0m" if code and self._colors else text)

    def section(self, title: str, detail: str = "") -> None:
        self.line()
        left = f"═══ {title} "
        right = f" {detail}" if detail else ""
        self.line(left + "═" * max(_SECTION_WIDTH - len(left) - len(right), 3) + right, "title")

    def field(self, label: str, value: str, style: str = "") -> None:
        self.line(f" {label:<10} {value}", style)

    def chunk_table(self, header: str, rows: Sequence[Tuple[str, str]], keep: Iterable[int] = ()) -> None:
        """Prints (text, style) rows, one per chunk, leaving out the middle of long tables."""
        self.line(f" {header}", "dim")
        for index in pick_chunks(len(rows), self.show_chunks, set(keep)):
            if index is None:
                self.line(" …", "dim")
            else:
                text, style = rows[index]
                self.line(f" {text}", style)

    def pictures(self, named: Sequence[Tuple[str, Path]]) -> None:
        """Kept for save_png() only: the terminal shows no pictures, the image window does."""
        loaded = []
        for label, path in named:
            with Image.open(path) as image:
                loaded.append((label, image.convert("RGB")))
        self.items.append(("pictures", loaded, ""))

    def save_png(self, path: Path) -> None:
        font = _load_font()
        cell = font.getlength("M")
        widest = max((len(item) for kind, item, _ in self.items if kind == "text"), default=0)
        strips = [[(label, image, *display_size(image.size)) for label, image in item]
                  for kind, item, _ in self.items if kind == "pictures"]
        strip_width = max((sum(max(shown[0], int(font.getlength(label))) + _MARGIN for label, _, shown, _ in strip)
                           for strip in strips), default=0)
        height = _MARGIN * 2 + sum(_LINE_HEIGHT for kind, _, _ in self.items if kind == "text")
        height += sum(max(shown[1] for _, _, shown, _ in strip) + _LINE_HEIGHT * 2 for strip in strips)

        canvas = Image.new("RGB", (int(max(widest * cell, strip_width)) + _MARGIN * 2, height), _BACKGROUND)
        draw = ImageDraw.Draw(canvas)
        top = _MARGIN
        pending = iter(strips)
        for kind, item, style in self.items:
            if kind == "text":
                draw.text((_MARGIN, top), item, font=font, fill=_STYLES[style])
                top += _LINE_HEIGHT
                continue
            strip = next(pending)
            left = _MARGIN
            for label, image, shown, resample in strip:
                draw.text((left, top), label, font=font, fill=_STYLES["dim"])
                scaled = image if shown == image.size else image.resize(shown, resample)
                canvas.paste(scaled, (left, top + _LINE_HEIGHT))
                left += max(shown[0], int(font.getlength(label))) + _MARGIN
            top += max(shown[1] for _, _, shown, _ in strip) + _LINE_HEIGHT * 2
        canvas.save(path)


def _load_font() -> ImageFont.FreeTypeFont:
    for candidate in _FONT_CANDIDATES:
        try:
            return ImageFont.truetype(candidate, _FONT_SIZE)
        except OSError:
            continue
    return ImageFont.load_default(_FONT_SIZE)
