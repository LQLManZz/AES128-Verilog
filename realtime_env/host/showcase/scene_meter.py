"""Scene 2: a smart meter. Its IP seals every reading and the utility's head-end opens it with the standard
library; the head-end seals CUT and RESTORE and the meter's IP verifies them.

F makes the attacker flip a bit of the next reading, which the head-end refuses; R replays a captured CUT,
which the IP verifies (the tag is good) and the meter then refuses, because its counter is old; I sends a CUT
made up without the key (random ciphertext and tag), which the IP refuses.
"""

import dataclasses
import os
import struct
import time
from collections import deque
from typing import Deque, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw

from .. import run_log
from ..camera_view import _BACKGROUND, _BAD, _CARD, _GAP, _GOOD, _MUTED, _TEXT, load_font
from . import attacker, frame, metrics, nonce, relay
from .shell import SCENE_HEIGHT, WIDTH

TICK_S = 1.0
KWH_PER_TICK = 0.25
TARIFF_VND = 2500
CUT, RESTORE = 0x01, 0x02
_CARD_WIDTH = (WIDTH - 4 * _GAP) // 3
_WIRE_ROWS = 8
_HEAD_ROWS = 5
_PAD = 14
_YELLOW = (60, 210, 250)  # BGR
_GREY = (110, 108, 105)
_TITLES = ("Công tơ nhà bạn", "Đường truyền", "Công ty điện lực (head-end)")


_vn = metrics.vn


def _vnd(amount: int) -> str:
    return f"{amount:,}".replace(",", " ")


class MeterScene:
    key = "2"
    title = "Công tơ điện"

    def __init__(self, channel, counters: metrics.Counters, clock=time.monotonic, key: Optional[bytes] = None,
                 wire=None):
        self._channel, self._counters, self._clock = channel, counters, clock
        self._net = wire or relay.LocalWire()
        self._refused_by = ""  # Why _receive said None: "ip" or "counter"
        self._lost_down = False  # The last command never reached the meter
        self._key = key or os.urandom(16)
        self._meter_counter, self._head_counter = nonce.Counter(), nonce.Counter()
        self._meter_window, self._head_window = nonce.ReplayWindow(), nonce.ReplayWindow()  # Each side's replay check
        self._opened = self._last_tick = clock()
        self._tamper_next = False
        self._captured: Optional[frame.Sealed] = None  # The newest CUT the attacker saw on the wire
        self._wire: Deque[Tuple[str, bool]] = deque(maxlen=_WIRE_ROWS)
        self._notice = ""
        self._image: Optional[np.ndarray] = None  # Redrawn only when something changed: Pillow text is slow
        self._fonts = {size: load_font(size) for size in (15, 19, 34)}
        self.power_on = True
        self.kwh = 0.0
        self.readings: List[Tuple[int, float]] = []

    def start(self) -> None:
        self._last_tick = self._clock()  # Time spent on another scene is not made up with a burst of readings
        self._image = None

    def stop(self) -> None:
        pass

    def _seconds(self) -> int:
        return int(self._clock() - self._opened)

    def _wire_line(self, who: str, sealed: frame.Sealed, note: str, bad: bool) -> None:
        text = f"{who} #{sealed.header.counter} {sealed.ciphertext[:6].hex()} tag {sealed.tag[:3].hex()}"
        self._wire.append((f"{text} {note}".rstrip(), bad))

    # The meter side seals a reading, the head-end opens it

    def tick(self) -> str:
        """One reading, from the IP of the meter to the head-end."""
        if self.power_on:
            self.kwh += KWH_PER_TICK
        payload = struct.pack(">IIB", round(self.kwh * 1000), self._seconds(), self.power_on)
        header = frame.Header(frame.METER, self._meter_counter.next(), len(payload), frame.KIND_READING)
        sealed = frame.seal_ip(self._channel, self._key, header, payload)
        self._counters.record_iv(header.iv)
        tampered, self._tamper_next = self._tamper_next, False
        if tampered:
            sealed = dataclasses.replace(sealed, ciphertext=attacker.flip_bit(sealed.ciphertext))
        arrived, lost = relay.deliver(self._net, "meter-up", [sealed])
        for group, origin, extra in arrived:
            if group > 0:
                self._headend_extra(extra)
        first = [(origin, item) for group, origin, item in arrived if group == 0]
        if lost or not first:
            self._counters.block("net_dropped")
            self._wire_line("MTR", sealed, "mất trên đường", True)
            self._notice = "Head-end không nhận được chỉ số: mất gói, bộ đếm sẽ nhảy"
            run_log.event("attack", f"net_dropped: chỉ số #{header.counter} mất trên đường")
            self._image = None
            return self._notice
        origin, sealed = first[0]
        tampered = tampered or origin is not None
        plain = frame.open_soft(self._key, sealed)
        # A reading the attacker changed is no check of the IP against the library
        self._counters.add_messages(ip=1, checked=int(not tampered), matched=int(not tampered and plain is not None))
        self._image = None
        what = f"chỉ số #{header.counter} IV {header.iv.hex()}"
        if plain is None:
            self._counters.block("net_modified" if origin is not None else "tamper_reading")
            self._wire_line("MTR", sealed, "bị sửa", True)
            self._notice = "Head-end từ chối: chỉ số bị sửa"
            run_log.event("meter", f"{what}: head-end từ chối ({'bị sửa' if tampered else 'tag sai'})")
            return self._notice
        milli, _, _ = struct.unpack(">IIB", plain)
        if self._head_window.check(frame.METER, header.counter):  # Always true here: the counter only rises
            self._head_window.commit(frame.METER, header.counter)
            self.readings.append((header.counter, milli / 1000))
        self._wire_line("MTR", sealed, "", False)
        self._notice = f"Head-end nhận {_vn(milli / 1000)} kWh"
        run_log.event("meter", f"{what}: head-end nhận {_vn(milli / 1000)} kWh")
        return f"Head-end nhận {milli / 1000:.2f} kWh"

    def _headend_extra(self, sealed: frame.Sealed) -> None:
        """A reading the relay added: the head-end checks the counter, then the tag."""
        what = f"chỉ số thêm từ mạng #{sealed.header.counter}"
        if not self._head_window.check(sealed.header.device, sealed.header.counter):
            kind, why = "net_replay", "bộ đếm đã dùng"
        elif frame.open_soft(self._key, sealed) is None:
            kind, why = "net_forged", "tag sai"
        else:  # Genuine and newer than anything received: a late delivery, not an attack
            self._head_window.commit(sealed.header.device, sealed.header.counter)
            run_log.event("meter", f"{what}: chỉ số thật đến muộn, head-end nhận")
            return
        self._counters.block(kind)
        self._wire_line("NET", sealed, why, True)
        run_log.event("attack", f"{kind}: {what}, head-end từ chối ({why})")

    # The head-end seals a command, the IP of the meter verifies it

    def _receive(self, sealed: frame.Sealed, genuine: bool = True) -> Optional[int]:
        """The command code, or None when the IP refuses the tag or the meter refuses the old counter.
        `genuine`: the head-end sealed it with the standard library, so the IP's verdict checks the two agree."""
        plain = frame.open_ip(self._channel, self._key, sealed)
        self._counters.add_messages(ip=1, checked=int(genuine), matched=int(genuine and plain is not None))
        self._refused_by = "ip"
        if plain is None:
            return None
        code, _ = struct.unpack(">BI", plain)
        header = sealed.header
        if not self._meter_window.check(header.device, header.counter):
            self._refused_by = "counter"
            return None
        self._meter_window.commit(header.device, header.counter)  # Only after the tag was good
        return code

    def command(self, code: int) -> str:
        payload = struct.pack(">BI", code, self._seconds())
        header = frame.Header(frame.HEADEND, self._head_counter.next(), len(payload), frame.KIND_COMMAND)
        sealed = frame.seal_soft(self._key, header, payload)
        if code == CUT:
            self._captured = sealed
        received = self._through_network(sealed)
        self._image = None
        name = "CẮT" if code == CUT else "ĐÓNG"
        what = f"lệnh {name} #{header.counter} IV {header.iv.hex()}"
        if self._lost_down:
            self._wire_line("HES", sealed, name, True)
            self._notice = "Lệnh mất trên đường: công tơ không nhận được"
            run_log.event("meter", f"{what}: mất trên đường, IP không thấy")
            return self._notice
        if received not in (CUT, RESTORE):
            self._wire_line("HES", sealed, name, True)
            self._notice = "IP từ chối lệnh giả"
            run_log.event("meter", f"{what}: IP từ chối")
            return self._notice
        self._wire_line("HES", sealed, name, False)
        self.power_on = received == RESTORE
        self._notice = "Đã đóng điện" if self.power_on else "Đã cắt điện"
        run_log.event("meter", f"{what}: IP xác thực, công tơ thực hiện")
        return self._notice

    def _through_network(self, sealed: frame.Sealed) -> Optional[int]:
        """Sends a command down through the middle; the meter acts only on what its IP and counter accept."""
        arrived, lost = relay.deliver(self._net, "meter-down", [sealed])
        self._lost_down = bool(lost)
        received = None
        for group, origin, item in arrived:
            code = self._receive(item, genuine=origin is None)
            if group == 0:
                received = code
                if code is None and origin is not None:
                    self._counters.block("net_modified")
                    run_log.event("attack", f"net_modified: lệnh #{item.header.counter} bị sửa trên đường, IP từ chối")
            elif code is None:
                kind = "net_replay" if self._refused_by == "counter" else "net_forged"
                self._counters.block(kind)
                self._wire_line("NET", item, "lệnh thêm từ mạng", True)
                run_log.event("attack", f"{kind}: lệnh thêm từ mạng #{item.header.counter}, công tơ bỏ")
            else:
                self.power_on = code == RESTORE
                run_log.event("attack", f"CẢNH BÁO: lệnh thêm từ mạng #{item.header.counter} được thực hiện")
        if lost:
            self._counters.block("net_dropped")
            run_log.event("attack", f"net_dropped: lệnh #{sealed.header.counter} mất trên đường")
        return received

    def _forge(self) -> str:
        """A CUT made up without the key. The IP refuses the tag before the meter looks at the counter, so the
        counter is not committed and the power stays as it is."""
        payload_bytes = struct.calcsize(">BI")
        header = frame.Header(frame.HEADEND, self._head_counter.next(), payload_bytes, frame.KIND_COMMAND)
        sealed = frame.Sealed(header, attacker.random_like(bytes(16)), attacker.random_like(bytes(16)))
        received = self._receive(sealed, genuine=False)
        self._image = None
        what = f"lệnh giả #{header.counter} IV {header.iv.hex()}"
        if received is None:
            self._counters.block("forge_command")
            self._wire_line("HES", sealed, "CẮT giả", True)
            self._notice = "IP từ chối lệnh giả"
            run_log.event("attack", f"{what}: IP từ chối (tag sai)")
        else:  # A random tag verifies with probability 2**-128: only a broken IP, sim or bitstream gets here
            self._wire_line("HES", sealed, "CẮT giả", True)
            self._notice = "CẢNH BÁO: IP chấp nhận tag ngẫu nhiên"
            run_log.event("attack", f"{what}: CẢNH BÁO, IP chấp nhận tag ngẫu nhiên")
        return self._notice

    def _replay(self) -> str:
        if self._captured is None:
            return "Chưa bắt được lệnh cắt điện nào để phát lại"
        sealed = self._captured
        received = self._receive(sealed)  # Sealed by the head-end: genuine, only sent again
        self._image = None
        what = f"phát lại lệnh #{sealed.header.counter} IV {sealed.header.iv.hex()}"
        if received == CUT:  # Only when the counter was still new: nothing to refuse
            self.power_on = False
            self._notice = "Đã cắt điện"
            run_log.event("attack", f"{what}: bộ đếm còn mới, công tơ thực hiện")
            return self._notice
        self._counters.block("replay_command")
        self._wire_line("ATK", sealed, "phát lại", True)
        self._notice = "IP xác thực đúng nhưng bộ đếm cũ: bỏ lệnh phát lại"
        run_log.event("attack", f"{what}: IP xác thực, công tơ từ chối (bộ đếm cũ)")
        return self._notice

    def on_key(self, key: str) -> Optional[str]:
        if key == "c":
            return self.command(CUT)
        if key == "d":
            return self.command(RESTORE)
        if key == "f":
            self._tamper_next = True
            self._image = None
            return "Kẻ tấn công sẽ sửa chỉ số kế tiếp"
        if key == "r":
            return self._replay()
        if key == "i":
            return self._forge()
        return None

    # Drawing

    def compose(self) -> np.ndarray:
        now = self._clock()
        if now - self._last_tick >= TICK_S:
            self._last_tick = now
            self.tick()
        if self._image is None:
            self._image = self._draw()
        return self._image

    def _left(self, index: int) -> int:
        return _GAP + index * (_CARD_WIDTH + _GAP)

    def _draw(self) -> np.ndarray:
        layer = Image.fromarray(np.full((SCENE_HEIGHT, WIDTH, 3), _BACKGROUND, dtype=np.uint8))
        draw = ImageDraw.Draw(layer)
        for index, title in enumerate(_TITLES):
            left = self._left(index)
            draw.rectangle((left, _GAP, left + _CARD_WIDTH - 1, SCENE_HEIGHT - _GAP - 1), fill=_CARD)
            draw.text((left + _PAD, _GAP + _PAD), title, font=self._fonts[19], fill=_TEXT)
        self._draw_meter(draw)
        self._draw_wire(draw)
        self._draw_head_end(draw)
        canvas = np.asarray(layer).copy()
        self._draw_house(canvas)
        return canvas

    def _draw_meter(self, draw: ImageDraw.ImageDraw) -> None:
        left, top = self._left(0) + _PAD, _GAP + 60
        draw.text((left, top), f"{_vn(self.kwh)} kWh", font=self._fonts[34], fill=_TEXT)
        draw.text((left, top + 48), "Điện tiêu thụ [giả lập]", font=self._fonts[15], fill=_MUTED)  # Made up each tick
        state, color = ("Có điện", _GOOD) if self.power_on else ("Mất điện", _BAD)
        draw.text((left, top + 76), state, font=self._fonts[19], fill=color)
        if self._tamper_next:
            draw.text((left, SCENE_HEIGHT - _GAP - 70), "Kẻ tấn công sắp sửa chỉ số kế tiếp", font=self._fonts[15],
                      fill=_BAD)
        draw.text((left, SCENE_HEIGHT - _GAP - 44), "C cắt   D đóng   F sửa chỉ số   R phát lại lệnh cắt   I giả lệnh",
                  font=self._fonts[15], fill=_MUTED)

    def _draw_house(self, canvas: np.ndarray) -> None:
        color = _YELLOW if self.power_on else _GREY
        left, top = self._left(0) + _CARD_WIDTH // 2 - 70, _GAP + 220
        cv2.fillPoly(canvas, [np.array([(left - 15, top + 70), (left + 70, top), (left + 155, top + 70)])], color)
        cv2.rectangle(canvas, (left + 10, top + 70), (left + 130, top + 160), color, -1)
        cv2.rectangle(canvas, (left + 55, top + 105), (left + 85, top + 160), _CARD, -1)

    def _draw_wire(self, draw: ImageDraw.ImageDraw) -> None:
        left, top = self._left(1) + _PAD, _GAP + 60
        draw.text((left, top - 2), "Kẻ nghe lén chỉ thấy ciphertext và tag", font=self._fonts[15], fill=_MUTED)
        for row, (text, bad) in enumerate(self._wire):
            draw.text((left, top + 30 + row * 28), text, font=self._fonts[15], fill=_BAD if bad else _TEXT)
        draw.text((left, SCENE_HEIGHT - _GAP - 44), "Chữ đỏ: gói bị tấn công", font=self._fonts[15], fill=_MUTED)

    def _draw_head_end(self, draw: ImageDraw.ImageDraw) -> None:
        left, top = self._left(2) + _PAD, _GAP + 60
        draw.text((left, top - 2), "5 chỉ số cuối, mở bằng thư viện chuẩn [PC]", font=self._fonts[15], fill=_MUTED)
        for row, (counter, kwh) in enumerate(self.readings[-_HEAD_ROWS:]):
            draw.text((left, top + 30 + row * 28), f"#{counter}   {_vn(kwh)} kWh", font=self._fonts[19], fill=_TEXT)
        bill = round((self.readings[-1][1] if self.readings else 0.0) * TARIFF_VND)
        draw.text((left, top + 190), f"Tiền điện: {_vnd(bill)} đ [ước tính]", font=self._fonts[19], fill=_TEXT)
        draw.text((left, top + 220), "giá minh họa 2 500 đ/kWh", font=self._fonts[15], fill=_MUTED)
        refused = self._notice.startswith(("Head-end từ", "IP", "CẢNH BÁO"))
        draw.text((left, top + 260), self._notice, font=self._fonts[15], fill=_BAD if refused else _GOOD)
