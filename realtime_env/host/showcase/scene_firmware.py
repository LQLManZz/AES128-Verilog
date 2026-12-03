"""Scene 3: a firmware update. The vendor seals the image in 240-byte chunks whose AAD carries the model, the
version, the chunk index and the chunk total; the device's IP opens every chunk in one exchange.

The device installs only when every tag is good, the indices run 0..total-1 in order, and the version is newer.
U installs the genuine new image. F flips a byte of one chunk (the IP refuses it), R replays the old package
(every tag is good, the device refuses the older version), I sends a made-up image (the IP refuses chunk 0).

Synchronous: a 256 KB image is about 1100 chunks, so on the kit the window waits a few seconds while it installs.
"""

import dataclasses
import os
from typing import Collection, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw

from .. import links, run_log
from ..camera_view import (_ACCENT, _BACKGROUND, _BAD, _CARD, _DIVIDER, _FAIL_PANEL, _GAP, _GOOD, _MUTED,
                           _SURFACE, _TEXT, draw_card, draw_pill, draw_progress_bar, load_font)
from . import attacker, frame, metrics, nonce, relay
from .shell import SCENE_HEIGHT, WIDTH

MODEL = 1
OLD = 0x010100
NEW = 0x010200
CHUNK_BYTES = frame.MAX_PAYLOAD
_CARD_WIDTH = (WIDTH - 4 * _GAP) // 3
_PAD = 14
_WIRE_ROWS = 9
_BAR_WIDTH = _CARD_WIDTH - 2 * _PAD
_TITLES = ("Bản phát hành", "Đường truyền", "Thiết bị")
_DOWNGRADE = "Tag hợp lệ nhưng phiên bản cũ hơn: từ chối hạ cấp"


def version_text(version: int) -> str:
    return f"{version >> 16 & 0xFF}.{version >> 8 & 0xFF}.{version & 0xFF}"


def _chunks(image_bytes: int) -> int:
    return -(-image_bytes // CHUNK_BYTES)


def _size_text(size: int) -> str:
    return f"{size // 1024} KB" if size >= 1024 else f"{size} B"


class FirmwareScene:
    key = "3"
    title = "Cập nhật firmware"
    short_title = "Firmware"
    hints = "U cài bản mới · F sửa 1 byte · R hạ phiên bản · I bản giả · Q thoát"

    def __init__(self, channel, counters: metrics.Counters, image_bytes: int = 256 * 1024,
                 key: Optional[bytes] = None, wire=None):
        if image_bytes < 1:
            raise ValueError(f"The image needs at least 1 byte, got {image_bytes}")
        self._channel, self._counters, self._image_bytes = channel, counters, image_bytes
        self._net = wire or relay.LocalWire()
        self._key = key or os.urandom(16)
        self._origin = "[kit]" if isinstance(channel, links.HardwareChannel) else "[giả lập]"
        self._vendor_counter = nonce.Counter()  # Only rises: no IV repeats under this key
        self._wire: List[Tuple[str, bool]] = []
        self._progress = (0, 0)  # Chunks the IP has opened, and the chunks in the package
        self._result, self._result_ok = "", True
        self._sent = ""  # What the last exchange carried, for the run log
        self._image: Optional[np.ndarray] = None  # Redrawn only when something changed: Pillow text is slow
        self._fonts = {size: load_font(size) for size in (13, 14, 15, 19)}
        self._hero_font = load_font(34, bold=True, mono=True)
        self._mono = {size: load_font(size, mono=True) for size in (13, 14)}
        self.installed = OLD
        self._old_package = self.package(OLD)  # What the attacker captured when the device first updated

    def start(self) -> None:
        self._image = None

    def stop(self) -> None:
        pass

    # The vendor

    def _seal(self, version: int, index: int, total: int, data: bytes) -> frame.Sealed:
        header = frame.Header(frame.VENDOR, self._vendor_counter.next(), len(data), frame.KIND_FIRMWARE)
        return frame.seal_soft(self._key, header, data, frame.FirmwareInfo(MODEL, version, index, total).pack())

    def package(self, version: int) -> List[frame.Sealed]:
        """The vendor's image of that version as sealed chunks (standard library, so the IVs are not the IP's)."""
        image = os.urandom(self._image_bytes)
        total = _chunks(len(image))
        return [self._seal(version, index, total, image[index * CHUNK_BYTES:(index + 1) * CHUNK_BYTES])
                for index in range(total)]

    # The device

    def _on_chunk(self, done: int) -> None:
        self._progress = (done, self._progress[1])

    def _open(self, package: List[frame.Sealed], forged: Collection[int] = ()) -> Optional[int]:
        """Has the IP open every chunk. The index of the first one it refuses, or None.

        `forged` lists the chunks the attacker changed or made up; every other chunk the vendor sealed with the
        standard library, so each VERIFY_PASS of one is a match between the IP and the library."""
        self._progress = (0, len(package))
        plains = frame.open_ip_many(self._channel, self._key, package, self._on_chunk)
        genuine = [plain for k, plain in enumerate(plains) if k not in forged]
        self._counters.add_messages(ip=len(package), checked=len(genuine),
                                    matched=sum(plain is not None for plain in genuine))
        self._progress = (len(package), len(package))  # The model channel never calls back
        refused = next((k for k, plain in enumerate(plains) if plain is None), None)
        counters = [sealed.header.counter for sealed in package]
        self._sent = (f"{len(package)} chunk, bộ đếm {min(counters)}..{max(counters)}, "
                      f"IV đầu {package[0].header.iv.hex()}" if package else "0 chunk")
        shown = list(range(min(_WIRE_ROWS - 1, len(package))))  # The first chunks, then the refused one
        if refused is not None and refused not in shown:
            shown.append(refused)
        self._wire = [(f"FW #{package[k].header.counter} {package[k].ciphertext[:6].hex()} "
                       f"tag {package[k].tag[:3].hex()}" + (" bị từ chối" if k == refused else ""), k == refused)
                      for k in shown]
        return refused

    def _install(self, package: List[frame.Sealed], forged: Collection[int] = ()) -> Tuple[str, bool]:
        """Sends the package through the server in the middle, then installs what arrives."""
        arrived, lost = relay.deliver(self._net, "firmware", package, 16)
        if all(group == 0 and origin is None for group, origin, _ in arrived) and not lost:
            return self._install_here(package, forged)  # Arrived as sent
        mine = {package[k].to_bytes() for k in forged}
        first = [(origin, sealed) for group, origin, sealed in arrived if group == 0]
        delivered = [sealed for _, sealed in first]
        changed = {k for k, (origin, sealed) in enumerate(first) if origin is not None or sealed.to_bytes() in mine}
        message, ok = self._install_here(delivered, changed)
        if not ok and (lost or any(origin is not None for origin, _ in first)):
            kind = "net_dropped" if lost else "net_modified"
            self._counters.block(kind)
            run_log.event("attack", f"{kind}: gói firmware {'mất ' + str(lost) + ' chunk' if lost else 'bị sửa'} "
                                    f"trên đường; {message}")
        shown = self._progress, self._sent, self._wire  # The screen keeps the real package, not the attacker's
        for group in sorted({group for group, _, _ in arrived if group > 0}):
            extra = [sealed for g, _, sealed in arrived if g == group]
            extra_message, extra_ok = self._install_here(extra, range(len(extra)))
            if extra_ok:
                run_log.event("attack", f"CẢNH BÁO: gói thêm từ mạng được cài: {extra_message}")
            else:
                kind = "net_forged" if self._refused_by_ip else "net_replay"
                self._counters.block(kind)
                run_log.event("attack", f"{kind}: gói firmware thêm từ mạng, {extra_message}")
            message, ok = f"{message}; gói thêm từ mạng: {extra_message}", ok or extra_ok
        self._progress, self._sent, self._wire = shown
        return message, ok

    def _install_here(self, package: List[frame.Sealed], forged: Collection[int] = ()) -> Tuple[str, bool]:
        kept = version_text(self.installed)
        refused = self._open(package, forged)
        self._refused_by_ip = refused is not None
        if refused is not None:
            return f"IP từ chối chunk {refused}: giữ {kept}", False
        infos = [frame.FirmwareInfo.unpack(sealed.extra_aad) for sealed in package]
        version = infos[0].version if infos else 0
        if not infos or any(info != frame.FirmwareInfo(MODEL, version, k, len(infos)) for k, info in enumerate(infos)):
            return f"Gói thiếu chunk, sai thứ tự hoặc sai kiểu máy: giữ {kept}", False
        if version <= self.installed:
            return _DOWNGRADE, False
        self.installed = version
        return f"Đã cài {version_text(version)}", True

    def install(self, package: List[frame.Sealed]) -> str:
        return self._finish(*self._install(package), what="cài bản thật")

    def _finish(self, message: str, ok: bool, what: str) -> str:
        self._result, self._result_ok, self._image = message, ok, None
        run_log.event("firmware", f"{what} ({self._sent}): {message}")
        return message

    # Keys

    def on_key(self, key: str) -> Optional[str]:
        if key == "u":
            return self.install(self.package(NEW))
        if key == "f":
            package = self.package(NEW)
            bad = len(package) // 2
            package[bad] = dataclasses.replace(package[bad], ciphertext=attacker.flip_bit(package[bad].ciphertext))
            return self._attack(package, "fw_modified", forged=(bad,))
        if key == "r":
            return self._attack(self._old_package, "fw_downgrade")
        if key == "i":
            return self._fake()
        return None

    def _attack(self, package: List[frame.Sealed], kind: str, forged: Collection[int] = ()) -> str:
        message, ok = self._install(package, forged)
        if not ok:
            self._counters.block(kind)
        return self._finish(message, ok, what=f"tấn công {kind}")

    def _fake(self) -> str:
        """An image made without the key: random data and tag. One chunk is enough, the IP refuses the first."""
        real = self._seal(NEW, 0, _chunks(self._image_bytes), os.urandom(CHUNK_BYTES))
        fake = dataclasses.replace(real, ciphertext=attacker.random_like(real.ciphertext),
                                   tag=attacker.random_like(real.tag))
        refused = self._open([fake], forged=(0,))
        if refused is None:  # Only when 128 random bits match
            return self._finish(*self._install([fake], forged=(0,)), what="tấn công fw_fake")
        self._counters.block("fw_fake")
        return self._finish(f"IP từ chối firmware giả ở chunk {refused}", False, what="tấn công fw_fake")

    # Drawing

    def compose(self) -> np.ndarray:
        if self._image is None:
            self._image = self._draw()
        return self._image

    def _left(self, index: int) -> int:
        return _GAP + index * (_CARD_WIDTH + _GAP)

    def _draw(self) -> np.ndarray:
        layer = Image.fromarray(np.full((SCENE_HEIGHT, WIDTH, 3), _BACKGROUND, dtype=np.uint8))
        draw = ImageDraw.Draw(layer)
        tops = []
        for index, title in enumerate(_TITLES):
            left = self._left(index)
            right = "FPGA" if (index == 2 and self._origin == "[kit]") else ("SIM" if index == 2 else "")
            tops.append(draw_card(draw, (left, _GAP, left + _CARD_WIDTH - 1, SCENE_HEIGHT - _GAP - 1),
                                  title=title, right=right, right_color=_GOOD if right == "FPGA" else _MUTED))
        self._draw_vendor(draw, tops[0])
        self._draw_wire(draw, tops[1])
        self._draw_device(draw, tops[2])
        return np.asarray(layer).copy()

    def _draw_vendor(self, draw: ImageDraw.ImageDraw, top: int) -> None:
        left = self._left(0) + _PAD
        size = self._image_bytes
        draw.text((left, top), f"v{version_text(NEW)}", font=self._hero_font, fill=_TEXT)
        draw.text((left, top + 50), f"{_size_text(size)} · {_chunks(size)} chunk × {CHUNK_BYTES} B",
                  font=self._mono[14], fill=_TEXT)
        draw.text((left, top + 82), "AAD: model · version · index / total", font=self._fonts[13], fill=_MUTED)

    def _draw_wire(self, draw: ImageDraw.ImageDraw, top: int) -> None:
        left = self._left(1) + _PAD
        if not self._wire:
            draw.text((left, top), "Chưa truyền gói nào", font=self._fonts[14], fill=_MUTED)
            return
        for row, (text, bad) in enumerate(self._wire):
            y = top + row * 34
            draw.ellipse((left, y + 6, left + 6, y + 12), fill=_BAD if bad else _DIVIDER)
            draw.text((left + 14, y), text, font=self._mono[13], fill=_BAD if bad else _TEXT)
        total = self._progress[1]
        if total > len(self._wire):
            draw.text((left + 14, top + len(self._wire) * 34), f"+ {total - len(self._wire)} chunk",
                      font=self._mono[13], fill=_MUTED)

    def _draw_device(self, draw: ImageDraw.ImageDraw, top: int) -> None:
        left = self._left(2) + _PAD
        right = self._left(2) + _CARD_WIDTH - _PAD
        ver_text = f"v{version_text(self.installed)}"
        draw.text((left, top), ver_text, font=self._hero_font, fill=_TEXT)
        pill_x = left + draw.textlength(ver_text, font=self._hero_font) + 16
        is_latest = self.installed == NEW
        draw_pill(draw, pill_x, top + 19, "MỚI NHẤT" if is_latest else "HIỆN TẠI",
                  _GOOD if is_latest else _MUTED, size=12)
        done, total = self._progress
        bar_y = top + 64
        ratio = done / total if total else 0.0
        bar_color = (_GOOD if self._result_ok else _BAD) if total and done == total else _ACCENT
        draw_progress_bar(draw, left, bar_y, _BAR_WIDTH, 14, ratio, bar_color)
        pct = f" ({100 * done // total}%)" if total else ""
        draw.text((left, bar_y + 24), f"{done}/{total} chunk{pct}", font=self._mono[13], fill=_MUTED)
        if self._result:
            color = _GOOD if self._result_ok else _BAD
            box_y = SCENE_HEIGHT - _GAP - 52
            draw.rounded_rectangle((left, box_y, right, box_y + 36), radius=4,
                                   fill=_SURFACE if self._result_ok else _FAIL_PANEL, outline=color)
            draw.text((left + 10, box_y + 18), self._result[:54], font=self._fonts[13], fill=color, anchor="lm")
