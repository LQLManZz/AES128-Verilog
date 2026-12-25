"""Scene 1: a home camera streams to the cloud, and the viewer plays the attacker in between.

With E2EE off the cloud sees the video. With E2EE on the IP encrypts every frame, and the home app has
the IP decrypt and verify it. F, R and I make the attacker flip a bit, replay an old frame or forge one;
each is blocked by the tag or by the replay check, and counted.
"""

import dataclasses
import os
import struct
import time
import types
from typing import List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw

from .. import camera, framing, gcm_model, links, run_log
from ..camera_view import (_BACKGROUND, _BAD, _CAPTION_HEIGHT, _CARD, _DIVIDER, _GAP, _GOOD, _HEADER_HEIGHT,
                           _METRIC_HEIGHT, _TEXT, FrameResult, View, draw_caption, draw_header,
                           draw_pill, load_font, panel_size)
from . import attacker, frame, metrics, nonce, relay

STRIP_HEIGHT = 32
_TEXT_PERIOD_S = 0.25  # As the camera window: text is the slow part to draw
_RECENT_S = 3.0
_FIRST_IV = frame.CAMERA + (1).to_bytes(4, "big")
_LABELS = ("Camera", "Đám mây", "Sau giải mã")
FLIP, REPLAY, INJECT = "Lật 1 bit", "Phát lại khung cũ", "Khung giả"
_ATTACKS = {"f": ("flip", "Đã gửi: lật 1 bit"), "r": ("replay", "Đã gửi: phát lại khung cũ"),
            "i": ("inject", "Đã gửi: khung giả")}
NET_MODIFIED, NET_DROPPED, NET_ADDED = "Bị sửa trên mạng", "Mất chunk trên mạng", "Gói lạ từ mạng"
_KIND_OF = {FLIP: "flip", REPLAY: "replay", INJECT: "inject",  # FrameResult.reason -> counter
            NET_MODIFIED: "net_modified", NET_DROPPED: "net_dropped"}
_SENT_KEPT = 600  # Frames remembered by counter, so a frame the relay replays finds its own picture
_CHUNK_HEAD = 0x31  # First byte of a camera chunk on the relay; device and counter sit where frame.Header has them


def chunk_records(item: camera.Encrypted) -> List[bytes]:
    """One relay record per chunk: marker, IV (device + counter), ciphertext and AAD lengths, AAD, ciphertext, tag."""
    return [bytes([_CHUNK_HEAD]) + message.iv + struct.pack(">HB", len(reply.data), len(message.aad))
            + message.aad + reply.data + reply.tag for message, reply in zip(item.messages, item.replies)]


def parse_chunk(record: bytes) -> Optional[Tuple[bytes, bytes, bytes, bytes]]:
    """(IV, AAD, ciphertext, tag) of one record, or None when it does not even parse (the app drops it unread)."""
    if len(record) < 32 or record[0] != _CHUNK_HEAD:
        return None
    size, aad_size = struct.unpack(">HB", record[13:16])
    if len(record) != 16 + aad_size + size + 16:
        return None
    return record[1:13], record[16:16 + aad_size], record[16 + aad_size:-16], record[-16:]


def rebuild(item: camera.Encrypted, chunks: List[Tuple[bytes, bytes, bytes, bytes]], attack: str) -> camera.Encrypted:
    """The frame as the app received it: chunk k of `item` carries what arrived in its place."""
    messages = [dataclasses.replace(message, iv=iv, aad=aad) for message, (iv, aad, _, _) in zip(item.messages, chunks)]
    replies = [framing.Reply(data, tag) for _, _, data, tag in chunks]
    return dataclasses.replace(item, messages=messages, replies=replies, attack=attack, chunks=None)


class CameraScene:
    key = "1"
    title = "Camera gia đình"
    short_title = "Camera"
    hints = "E: E2EE · F: Lật bit · R: Phát lại · I: Giả · 1-2: Cảnh · Q: Thoát"

    def __init__(self, source: Optional[str], camera_index: int, size: Tuple[int, int], channel,
                 counters: metrics.Counters, codec: str = "h264", replay_after_s: float = 5.0,
                 key: Optional[bytes] = None, wire=None, link: str = ""):
        self._source_path, self._camera_index, self._size = source, camera_index, size
        self._link = link
        self._net = wire or relay.LocalWire()
        self._sent: dict = {}  # Counter of a frame's first chunk -> the frame, for frames the relay sends back
        self._channel, self._counters, self._codec = channel, counters, codec
        self._replay_after_s = replay_after_s
        self._key = key or os.urandom(16)
        self._aad = frame.Header(frame.CAMERA, 0, 0, frame.KIND_VIDEO).pack()
        self._origin = "[kit]" if isinstance(channel, links.HardwareChannel) else "[giả lập]"
        self._recorder = attacker.Recorder()
        self._attacks = attacker.AttackQueue()
        self._window = nonce.ReplayWindow()  # Kept across E2EE off and on, as the counter is
        self._fonts = {size: load_font(size) for size in (14, 15, 19)}
        self._mono_font = load_font(13, mono=True)
        self._panel = panel_size(size)
        self.encrypted = False
        self.stats = camera.Stats()
        self._source = None
        self._stream: Optional[camera.FrameStream] = None  # Running while E2EE is on
        self._last: Optional[camera.FrameStream] = None    # The newest stream, running or not: its next_iv goes on
        self._view: Optional[View] = None
        self._plain_base: Optional[np.ndarray] = None
        self._strip: Optional[np.ndarray] = None
        self._strip_text = ""
        self._strip_at = 0.0
        self._net_blocked = 0  # Relay attacks on this scene's frames that were refused (the counters mix scenes)

    def start(self) -> None:
        self.encrypted = False
        self._source = camera.open_source(self._source_path, self._camera_index,
                                          realtime=bool(self._source_path), loop=bool(self._source_path))

    def stop(self) -> None:
        """Safe after a start() that failed halfway, and twice."""
        try:
            self._end_stream()
        finally:
            source, self._source = self._source, None
            if source is not None:
                source.close()

    def on_key(self, key: str) -> Optional[str]:
        if key == "e":
            if self.encrypted:
                self._end_stream()
                return "E2EE tắt: đám mây thấy video rõ"
            if self._last is not None and self._last.alive():  # Its IVs are not final yet
                return "Luồng trước chưa dừng hẳn, bấm E lại sau"
            self._start_stream()
            return "E2EE bật: đám mây chỉ thấy ciphertext"
        if key not in _ATTACKS:
            return None
        if not self.encrypted:
            return "Bật E2EE trước (phím E)"
        kind, sent = _ATTACKS[key]
        if kind == "replay" and self._recorder.older_than(self._replay_after_s, time.monotonic()) is None:
            return "Chưa có khung cũ để phát lại"
        self._attacks.request(kind)
        return sent

    def _start_stream(self) -> None:
        low_latency = self._link in links.LINKS and links.LINKS[self._link].transport == "tcp"
        args = types.SimpleNamespace(size=self._size, quality=70, codec=self._codec, frames=0,
                                     buffer_frames=0 if low_latency else camera.BUFFER_FRAMES,
                                     fpga_decrypt=True, tamper_every=0, link=self._link)
        iv = self._last.next_iv if self._last is not None else _FIRST_IV
        secrets = types.SimpleNamespace(key=self._key, iv=iv, aad=self._aad)
        fps = getattr(self._source, "fps", 0)
        stats = camera.Stats()
        badge = "FPGA" if self._origin == "[kit]" else "SIM"
        right = f"{self._link} · AES-128-GCM" if self._link else "AES-128-GCM"
        period_s = 0.0 if low_latency else (1 / fps if fps else 0.0)
        view = View(right, badge, self._size, "", period_s, labels=_LABELS)
        stream = camera.FrameStream(args, secrets, self._channel, self._source, stats, self._publish,
                                    self._tap, self._accept)
        self.stats, self._view = stats, view
        stream.start()
        self._stream = self._last = stream
        self.encrypted = True

    def _end_stream(self) -> None:
        """Stops the stream and raises what stopped it, if anything did."""
        stream, self._stream = self._stream, None
        self.encrypted = False
        while self._attacks.take():  # An attack asked for under this stream goes with it
            pass
        if stream is not None:
            stream.stop()
            stream.finish()

    # On the pipeline threads

    def _publish(self, result: FrameResult) -> None:
        """Counts an attack only when its frame was really refused."""
        if result.plain is None and result.reason == NET_ADDED:  # Only the outcome tells replay from forgery
            self._counters.block("net_replay" if result.refused_by_counter else "net_forged")
            self._net_blocked += 1
            run_log.event("attack", f"camera khung {result.number}, gói lạ từ mạng: "
                                    + ("BỊ CHẶN (bộ đếm cũ)" if result.refused_by_counter else "TAG FAIL (IP từ chối)"))
        elif result.plain is None and result.reason in _KIND_OF:
            self._counters.block(_KIND_OF[result.reason])
            if result.reason in (NET_MODIFIED, NET_DROPPED):
                self._net_blocked += 1
            verdict = "BỊ CHẶN (tag đúng, bộ đếm cũ)" if result.refused_by_counter else "TAG FAIL (IP từ chối)"
            run_log.event("attack", f"camera khung {result.number}, {result.reason}: {verdict}")
        self._view.publish(result)

    def _tap(self, encrypted: camera.Encrypted) -> List[camera.Encrypted]:
        for message in encrypted.messages:
            self._counters.record_iv(message.iv)
        items = self._attack(encrypted)
        if self._net.remote:
            items = [arrived for item in items for arrived in self._via_relay(item)]
        # The IP encrypted the frame and decrypts each item; the library checks every tag of the encryption
        matched = sum(gcm_model.run_message(encrypted.key, message.iv, message.aad, message.data)[1] == reply.tag
                      for message, reply in zip(encrypted.messages, encrypted.replies))
        self._counters.add_messages(ip=len(encrypted.messages) + sum(len(item.messages) for item in items),
                                    checked=len(encrypted.messages), matched=matched)
        return items

    def _attack(self, encrypted: camera.Encrypted) -> List[camera.Encrypted]:
        """What the attacker sends on in place of the frame."""
        now = time.monotonic()
        old = self._recorder.older_than(self._replay_after_s, now)
        kind = self._attacks.take()
        if kind != "flip":  # A frame the attacker destroyed never reached the app: sending it later is no replay
            self._recorder.add(encrypted, now)
        if kind == "flip":
            first = encrypted.replies[0]
            replies = [first._replace(data=attacker.flip_bit(first.data))] + encrypted.replies[1:]
            return [dataclasses.replace(encrypted, replies=replies, attack=FLIP)]
        if kind == "replay":
            if old is None:  # Not old enough yet: try again with a later frame
                self._attacks.request(kind)
                return [encrypted]
            return [dataclasses.replace(old, attack=REPLAY), encrypted]
        if kind == "inject":
            forged = [framing.Reply(attacker.random_like(reply.data), attacker.random_like(reply.tag))
                      for reply in encrypted.replies]
            return [dataclasses.replace(encrypted, replies=forged, attack=INJECT), encrypted]
        return [encrypted]

    def _via_relay(self, item: camera.Encrypted) -> List[camera.Encrypted]:
        """The frame's chunks go to the relay machine and back; what returns is what the app gets."""
        records = chunk_records(item)
        counter = int.from_bytes(item.messages[0].iv[8:], "big")
        self._sent[counter] = item
        if len(self._sent) > _SENT_KEPT:
            del self._sent[next(iter(self._sent))]
        groups = self._net.carry("camera", records)
        out = []
        forwarded = groups[0] if groups else []
        if forwarded == records:
            out.append(item)
        else:  # Each chunk goes back to its place by its IV; a missing one is left empty, so the IP refuses it
            by_iv = {chunk[0]: chunk for chunk in map(parse_chunk, forwarded) if chunk is not None}
            fits = {message.iv for message, reply in zip(item.messages, item.replies) if message.iv in by_iv
                    and len(by_iv[message.iv][1]) == len(message.aad) and len(by_iv[message.iv][2]) == len(reply.data)}
            chunks = [by_iv[message.iv] if message.iv in fits else
                      (message.iv, message.aad, bytes(len(reply.data)), bytes(16))  # Missing or reshaped: unusable
                      for message, reply in zip(item.messages, item.replies)]
            lost = len(item.messages) - len(fits)
            if lost:
                run_log.event("attack", f"camera bộ đếm {counter}: mất {lost} chunk trên mạng, app điền rỗng")
            out.append(rebuild(item, chunks, NET_DROPPED if lost else NET_MODIFIED))
        for group in groups[1:]:
            chunks = [parse_chunk(record) for record in group]
            own = self._sent.get(int.from_bytes(chunks[0][0][8:], "big"), item) if chunks and chunks[0] else item
            if (not chunks or None in chunks or len(chunks) != len(own.messages)
                    or any(len(aad) != len(message.aad) or len(data) != len(reply.data)
                           for (_, aad, data, _), message, reply in zip(chunks, own.messages, own.replies))):
                run_log.event("attack", f"camera: gói lạ từ mạng không đọc được ({len(group)} bản ghi), app bỏ")
                continue
            out.append(rebuild(own, chunks, NET_ADDED))  # A replayed frame brings its own picture
        return out

    def _accept(self, encrypted: camera.Encrypted) -> Optional[str]:
        """Runs only after the tag passed, so only a good frame moves the window on."""
        counter = int.from_bytes(encrypted.messages[0].iv[8:], "big")
        if not self._window.check(frame.CAMERA, counter):
            run_log.event("attack", f"camera IV {encrypted.messages[0].iv.hex()}: bộ đếm {counter} đã dùng, bỏ khung")
            return NET_ADDED if encrypted.attack == NET_ADDED else REPLAY
        self._window.commit(frame.CAMERA, counter)
        return None

    # On the main thread

    def compose(self) -> np.ndarray:
        if not self.encrypted:
            return self._plain_view()
        stream = self._stream
        if not stream.alive():
            self._end_stream()  # Raises what stopped the stream
            raise OSError("Nguồn hình đã dừng")
        picture = self._view.compose(self._source.peek(), self.stats, stream.dropped, stream.backlog())
        return self._mark_lost(np.vstack([picture, self._metrics_strip(picture.shape[1])]))

    def _mark_lost(self, canvas: np.ndarray) -> np.ndarray:
        """Says on screen that the IP camera's stream dropped and is reconnecting, so a frozen frame is explained."""
        if not getattr(self._source, "reconnecting", False):
            return canvas
        layer = Image.fromarray(canvas)
        draw_pill(ImageDraw.Draw(layer), canvas.shape[1] // 2 - 120, _HEADER_HEIGHT // 2,
                  "Mất luồng camera · đang kết nối lại", _BAD, size=13)
        return np.asarray(layer)

    def _numbers(self) -> str:
        is_kit = self._origin == "[kit]"
        if is_kit and self._link == "soc":
            head = "SoC LAN · Key: TRNG"
        elif is_kit:
            head = "UART 12M" if self._link == "uart12m" else (self._link.upper() or "FPGA")
        else:
            head = f"SIM ({self._link})" if self._link else "SIM"
        blocked = self._counters.blocked_snapshot()
        flip, replay, inject = blocked.get("flip", 0), blocked.get("replay", 0), blocked.get("inject", 0)
        if flip or replay or inject or self._net.remote:
            parts = [f"lật {flip}", f"phát lại {replay}", f"giả {inject}"]
            if self._net.remote:
                parts.append(f"máy giữa {self._net_blocked}")
            block_text = "Chặn: " + " · ".join(parts)
        else:
            block_text = "Chặn: 0"
        checked = self._counters.checked
        matched = self._counters.matched
        pct = 100 if (checked > 0 and matched >= checked) else (min(99, (matched * 100) // checked) if checked else 0)
        return f"{head} · {block_text} · Tag GCM: {matched}/{checked} ({pct}%)"

    def _metrics_strip(self, width: int) -> np.ndarray:
        now = time.perf_counter()
        if self._strip is not None and self._strip.shape[1] == width and now - self._strip_at < _TEXT_PERIOD_S:
            return self._strip
        self._strip_at = now
        text = self._numbers()
        if self._strip is None or self._strip.shape[1] != width or text != self._strip_text:
            layer = Image.fromarray(np.full((STRIP_HEIGHT, width, 3), _CARD, dtype=np.uint8))
            draw = ImageDraw.Draw(layer)
            draw.line((0, 0, width - 1, 0), fill=_DIVIDER)
            draw.text((_GAP + 4, STRIP_HEIGHT // 2), text, font=self._mono_font, fill=_TEXT, anchor="lm")
            if self._origin == "[kit]":
                source_tag = "SoC FPGA" if self._link == "soc" else "FPGA"
                tag_color = _GOOD
            else:
                source_tag = "SIM"
                tag_color = _TEXT
            draw.text((width - _GAP - 4, STRIP_HEIGHT // 2), source_tag, font=self._mono_font,
                      fill=tag_color, anchor="rm")
            self._strip, self._strip_text = np.asarray(layer), text
        return self._strip

    def _left(self, index: int) -> int:
        return _GAP + index * (self._panel[0] + _GAP)

    def _draw_plain_base(self) -> np.ndarray:
        """The text of the E2EE-off screen, drawn once; the same size as the E2EE-on one."""
        panels_top = _HEADER_HEIGHT + _CAPTION_HEIGHT
        width = 3 * self._panel[0] + 4 * _GAP
        height = panels_top + self._panel[1] + _GAP + _METRIC_HEIGHT + _GAP + STRIP_HEIGHT
        layer = Image.fromarray(np.full((height, width, 3), _BACKGROUND, dtype=np.uint8))
        draw = ImageDraw.Draw(layer)
        right = f"{self._link} · Bấm E để bật" if self._link else "Bấm E để bật"
        draw_header(draw, width, "E2EE TẮT", badge="KHÔNG MÃ HOÁ", right=right,
                    title_color=_BAD, badge_color=_BAD)
        captions = ((_LABELS[0], _TEXT), ("Đám mây · video rõ", _BAD), ("App", _TEXT))
        for index, (caption, color) in enumerate(captions):
            draw_caption(draw, self._left(index), self._panel[0], caption, label_color=color)
        for index in (0, 2):
            left = self._left(index)
            draw.rectangle((left - 1, panels_top - 1, left + self._panel[0], panels_top + self._panel[1]),
                           outline=_DIVIDER)
        bottom = panels_top + self._panel[1] + _GAP
        bar_y1 = height - _GAP - 1
        draw.rounded_rectangle((_GAP, bottom, width - _GAP - 1, bar_y1), radius=4, fill=_CARD, outline=_DIVIDER)
        mid_y = (bottom + bar_y1) // 2
        msg = "Video rời nhà ở dạng rõ — Bấm E để bật E2EE"
        msg_w = draw.textlength(msg, font=self._fonts[15])
        dot_x = (width - msg_w) // 2 - 14
        draw.ellipse((dot_x, mid_y - 4, dot_x + 8, mid_y + 4), fill=_BAD)
        draw.text((width // 2 + 4, mid_y), msg, font=self._fonts[15], fill=_TEXT, anchor="mm")
        return np.asarray(layer)

    def _plain_view(self) -> np.ndarray:
        if self._plain_base is None:
            self._plain_base = self._draw_plain_base()
        canvas = self._plain_base.copy()
        live = self._source.peek() if self._source is not None else None
        panel = (np.full((self._panel[1], self._panel[0], 3), _CARD, dtype=np.uint8) if live is None
                 else cv2.resize(live, self._panel, interpolation=cv2.INTER_AREA))
        top = _HEADER_HEIGHT + _CAPTION_HEIGHT
        for index in range(3):
            canvas[top:top + self._panel[1], self._left(index):self._left(index) + self._panel[0]] = panel
        left = self._left(1)
        cv2.rectangle(canvas, (left, top), (left + self._panel[0] - 1, top + self._panel[1] - 1), _BAD, 3)
        return self._mark_lost(canvas)
