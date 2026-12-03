"""Scene 4: a camera records to its memory card through the IP, so a stolen or tampered card gives nothing away.

The camera keeps one frame a second and closes a segment every 10 frames (G closes it now). The IP seals the
segment in 240-byte chunks whose AAD carries the segment number, the chunk index, the chunk total and the time;
the file on the card holds those records. Playback has the IP open every chunk, then checks the numbering: the
AAD is authenticated, so a moved or deleted segment shows as a gap even though every tag is good.

S shows what a thief sees, F flips a bit in one file, D deletes one, R swaps two, I adds a made-up segment,
P plays the card back, N starts a new card. Every recorded segment, playback and attack goes to the run log
with its bytes, chunks, time and throughput, so the kit run can be measured afterwards.
"""

import dataclasses
import os
import threading
import time
from pathlib import Path
from typing import Callable, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw

from .. import links, run_log
from ..camera_view import (_ACCENT, _BACKGROUND, _BAD, _CARD, _DIVIDER, _GAP, _GOOD, _MUTED, _TEXT, _WARN,
                           cipher_panel, draw_card, draw_pill, draw_progress_bar, load_font)
from . import attacker, frame, metrics, nonce
from .shell import SCENE_HEIGHT, WIDTH

CARD_FOLDER = metrics.MEASUREMENTS.parent.parent / "sdcard"
SEGMENT_FRAMES = 10
MAX_SEGMENTS = 6       # Loop recording: the card keeps the newest, so playback stays short
FRAME_PERIOD_S = 1.0
THUMB_SIZE = (320, 240)
JPEG_QUALITY = 60
_PATTERN = "seg_*.bin"
_CARD_WIDTH = (WIDTH - 4 * _GAP) // 3
_PAD = 14
_PANEL = (_CARD_WIDTH - 2 * _PAD, (_CARD_WIDTH - 2 * _PAD) * 3 // 4)
_REDRAW_S = 0.5
_ROWS = 7
_TITLES = ("Ghi hình", "Thẻ nhớ", "Phát lại")
_INFO_BYTES = 16


def file_name(segment: int) -> str:
    return f"seg_{segment:06d}.bin"


def pack_frames(jpegs: List[bytes]) -> bytes:
    return b"".join(len(jpeg).to_bytes(4, "big") + jpeg for jpeg in jpegs)


def unpack_frames(payload: bytes) -> List[bytes]:
    jpegs, at = [], 0
    while at + 4 <= len(payload):
        size = int.from_bytes(payload[at:at + 4], "big")
        jpegs.append(payload[at + 4:at + 4 + size])
        at += 4 + size
    return jpegs


def synthetic_frame(number: int) -> np.ndarray:
    """A picture with the time on it, for runs without a camera."""
    image = np.zeros((THUMB_SIZE[1], THUMB_SIZE[0], 3), dtype=np.uint8)
    image[:] = (60 + number * 17 % 120, 90, 140)
    cv2.putText(image, time.strftime("%H:%M:%S"), (40, 120), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255, 255, 255), 2)
    cv2.putText(image, f"#{number}", (40, 170), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
    return image


@dataclasses.dataclass
class Verdict:
    name: str
    text: str
    ok: bool
    segment: Optional[int] = None
    plain: bytes = b""


class StorageScene:
    key = "4"
    title = "Lưu trữ an toàn"
    short_title = "Thẻ nhớ"
    hints = "G ghi · P phát lại · S trộm thẻ · N thẻ mới · F sửa · D xoá · R đổi chỗ · I giả · Q thoát"

    def __init__(self, channel, counters: metrics.Counters, open_source: Optional[Callable[[], object]] = None,
                 folder: Path = CARD_FOLDER, key: Optional[bytes] = None, period_s: float = FRAME_PERIOD_S):
        self._channel, self._counters, self._open_source = channel, counters, open_source
        self.folder, self._period_s = Path(folder), period_s
        self._key = key or os.urandom(16)
        self._origin = "[kit]" if isinstance(channel, links.HardwareChannel) else "[giả lập]"
        self._counter = nonce.Counter()   # Only rises, card after card: no IV repeats under this key
        self._lock = threading.RLock()     # The recorder thread and the keys share the link and the state
        self._source = None
        self._source_name = ""
        self._thread: Optional[threading.Thread] = None
        self._running = False
        self._pending: List[bytes] = []    # JPEG frames of the segment being recorded
        self._shown = 0                     # Frames grabbed, for the synthetic picture
        self._live: Optional[np.ndarray] = None
        self.next_segment = 1
        self.written: List[int] = []        # What the camera itself remembers writing on this card
        self.verdicts: List[Verdict] = []
        self._stolen = False
        self._result, self._result_ok = "Chờ đoạn đầu tiên (mỗi 10 giây, hoặc bấm G)", True
        self._image: Optional[np.ndarray] = None
        self._drawn_at = 0.0
        self._fonts = {size: load_font(size) for size in (13, 14, 15, 19)}
        self._mono = load_font(13, mono=True)
        self._card_ready = False  # The card is wiped on first use, not when the showcase is built
        self._failure: Optional[Exception] = None  # Raised from compose(), so the shell resyncs the link

    # Lifecycle

    def _ensure_card(self) -> None:
        if not self._card_ready:
            self._fresh_card()

    def start(self) -> None:
        self._ensure_card()
        self._failure = None
        self._source, self._source_name = None, "ảnh tổng hợp, không có camera"
        if self._open_source is not None:
            try:
                self._source, self._source_name = self._open_source(), "camera"
            except OSError:
                pass
        run_log.event("storage", f"bắt đầu ghi: nguồn {self._source_name}, {SEGMENT_FRAMES} khung mỗi đoạn, "
                                 f"1 khung mỗi {self._period_s:g} s, thẻ {self.folder}")
        self._running = True
        self._thread = threading.Thread(target=self._record_loop, daemon=True)
        self._thread.start()
        self._image = None

    def stop(self) -> None:
        self._running = False
        if self._thread is not None:
            self._thread.join(timeout=5.0)
            self._thread = None
        if self._source is not None:
            self._source.close()
            self._source = None

    def _record_loop(self) -> None:
        next_at = time.monotonic()
        while self._running:
            wait = next_at - time.monotonic()
            if wait > 0:
                time.sleep(min(wait, 0.1))
                continue
            next_at += self._period_s
            try:
                self.grab()
                if len(self._pending) >= SEGMENT_FRAMES:
                    self.close_segment()
            except Exception as error:  # Stop, and let compose() hand it to the shell: it resyncs the link
                run_log.error("storage", error)
                self._failure = error if isinstance(error, (OSError, TimeoutError, ValueError)) else \
                    ValueError(f"{type(error).__name__}: {error}")
                self._running = False

    # The camera

    def grab(self) -> None:
        picture = self._source.read() if self._source is not None else None
        self._shown += 1
        if picture is None:
            picture = synthetic_frame(self._shown)
        small = cv2.resize(picture, THUMB_SIZE, interpolation=cv2.INTER_AREA)
        ok, jpeg = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
        if not ok:
            raise ValueError("JPEG encode failed")
        with self._lock:
            self._pending.append(jpeg.tobytes())
            self._live = small

    def close_segment(self) -> Optional[str]:
        """Seals the frames recorded so far through the IP and writes them as the next file on the card."""
        with self._lock:
            if not self._pending:
                return None
            self._ensure_card()
            jpegs, self._pending = self._pending, []
            segment, stamp = self.next_segment, int(time.time())
            payload = pack_frames(jpegs)
            pieces = [payload[at:at + frame.MAX_PAYLOAD] for at in range(0, len(payload), frame.MAX_PAYLOAD)]
            items = [(frame.Header(frame.RECORDER, self._counter.next(), len(piece), frame.KIND_SEGMENT), piece,
                      frame.SegmentInfo(segment, index, len(pieces), stamp).pack())
                     for index, piece in enumerate(pieces)]
            started, sizes = time.perf_counter(), {}
            sealed = frame.seal_ip_many(self._channel, self._key, items, sizes=sizes)
            spent = time.perf_counter() - started
            matched = sum(frame.open_soft(self._key, record) == piece for record, (_, piece, _) in zip(sealed, items))
            self._counters.add_messages(ip=len(sealed), checked=len(sealed), matched=matched)
            for record in sealed:
                self._counters.record_iv(record.header.iv)
            name = file_name(segment)
            (self.folder / name).write_bytes(b"".join(record.to_bytes() for record in sealed))
            self.next_segment += 1
            self.written.append(segment)
            while len(self.written) > MAX_SEGMENTS:  # Loop recording overwrites the oldest segment
                (self.folder / file_name(self.written.pop(0))).unlink(missing_ok=True)
            self._result, self._result_ok, self._image = f"Đã ghi đoạn {segment}: {len(jpegs)} khung", True, None
            run_log.event("storage", f"ghi đoạn {segment}: {len(jpegs)} khung, {len(payload)} B, {len(sealed)} chunk, "
                                     f"bộ đếm {sealed[0].header.counter}..{sealed[-1].header.counter}, "
                                     f"IP niêm phong {spent * 1e3:.1f} ms ({_mbps(len(payload), spent)} MB/s, "
                                     f"gồm cả host), {_wire(sizes)}, thư viện chuẩn mở lại {matched}/{len(sealed)}, "
                                     f"file {name}")
            return self._result

    # The card

    def _fresh_card(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        self._card_ready = True
        for old in self.folder.glob(_PATTERN):  # Only the scene's own files
            old.unlink()
        self.written, self.verdicts = [], []

    def files(self) -> List[Path]:
        return sorted(self.folder.glob(_PATTERN))

    def play(self, what: str = "phát lại") -> List[Verdict]:
        """Has the IP open every chunk on the card, then checks the numbering against the AAD."""
        with self._lock:
            parsed: List[Tuple[Path, Optional[List[frame.Sealed]], str]] = []
            for path in self.files():
                try:
                    parsed.append((path, frame.read_records(path.read_bytes(), _INFO_BYTES), ""))
                except (ValueError, OSError) as error:
                    parsed.append((path, None, str(error)))
            records = [record for _, recs, _ in parsed if recs for record in recs]
            started, sizes = time.perf_counter(), {}
            plains = frame.open_ip_many(self._channel, self._key, records, sizes=sizes) if records else []
            spent = time.perf_counter() - started
            self._counters.add_messages(ip=len(records))
            verdicts, at = [], 0
            for path, recs, problem in parsed:
                if recs is None:
                    verdicts.append(Verdict(path.name, f"hỏng cấu trúc ({problem})", False))
                    continue
                opened, at = plains[at:at + len(recs)], at + len(recs)
                verdicts.append(self._check_file(path.name, recs, opened))
            self._check_order(verdicts, self.written[0] if self.written else None)
            self.verdicts = verdicts
            bad = [v for v in verdicts if not v.ok]
            missing_tail = [s for s in self.written if s > max([v.segment or 0 for v in verdicts], default=0)]
            if missing_tail:
                bad.append(Verdict("", f"thiếu đoạn cuối {missing_tail[0]}..{missing_tail[-1]} "
                                       f"(camera nhớ đã ghi tới {self.written[-1]})", False))
                self.verdicts.append(bad[-1])
            size = sum(len(r.ciphertext) for r in records)
            self._result_ok = not bad
            self._result = (f"{len(verdicts)} đoạn hợp lệ, đúng thứ tự" if not bad
                            else f"Phát hiện {len(bad)} chỗ sai: {bad[0].name} {bad[0].text}".strip())
            self._image = None
            run_log.event("storage", f"{what}: {len(verdicts)} file, {len(records)} chunk, IP mở {spent * 1e3:.1f} ms "
                                     f"({_mbps(size, spent)} MB/s, gồm cả host), {_wire(sizes)}: "
                                     + "; ".join(f"{v.name or '-'} {v.text}" for v in self.verdicts))
            return self.verdicts

    @staticmethod
    def _check_file(name: str, records: List[frame.Sealed], opened: List[Optional[bytes]]) -> Verdict:
        refused = next((k for k, plain in enumerate(opened) if plain is None), None)
        if refused is not None:
            return Verdict(name, f"TAG FAIL ở chunk {refused}: không phát", False)
        infos = [frame.SegmentInfo.unpack(record.extra_aad) for record in records]
        segment = infos[0].segment if infos else 0
        if not infos or any((i.segment, i.index, i.total) != (segment, k, len(infos)) for k, i in enumerate(infos)):
            return Verdict(name, "thiếu chunk hoặc sai thứ tự chunk", False)
        return Verdict(name, f"đoạn {segment}, {len(records)} chunk", True, segment, b"".join(opened))

    @staticmethod
    def _check_order(verdicts: List[Verdict], first: Optional[int]) -> None:
        """`first` is the first segment the camera wrote on this card, so a deleted first file shows too."""
        previous = None if first is None else first - 1
        for verdict in verdicts:
            if not verdict.ok:
                continue
            if verdict.name != file_name(verdict.segment):
                verdict.ok, verdict.text = False, f"tên file lệch AAD (là đoạn {verdict.segment}): bị đổi chỗ"
            elif previous is not None and verdict.segment != previous + 1:
                verdict.ok, verdict.text = False, f"thiếu đoạn {previous + 1}..{verdict.segment - 1} trước đoạn này"
            previous = verdict.segment

    # Keys

    def on_key(self, key: str) -> Optional[str]:
        if key == "g":
            return self.close_segment() or "Chưa có khung nào để ghi"
        if key == "p":
            self.play()
            return self._result
        if key == "s":
            self._stolen, self._image = not self._stolen, None
            if self._stolen:
                self._counters.block("sd_stolen")
                run_log.event("attack", f"sd_stolen: kẻ trộm đọc {len(self.files())} file, chỉ thấy ciphertext")
            return "Kẻ trộm cắm thẻ vào máy khác" if self._stolen else "Trả thẻ"
        if key == "n":
            with self._lock:
                self._fresh_card()
                self._pending = []
                self._key = os.urandom(16)  # A new card gets a new key: nothing from the old card opens on it
                self._result, self._result_ok, self._image = "Thẻ mới, key mới", True, None
            run_log.event("storage", f"thẻ mới, key mới, đoạn kế tiếp {self.next_segment}")
            return self._result
        if key in ("f", "d", "r", "i"):
            return self._attack(key)
        return None

    def _attack(self, key: str) -> str:
        with self._lock:
            files = self.files()
            if len(files) < 3:
                return "Cần ít nhất 3 đoạn trên thẻ: bấm G hoặc chờ"
            middle = files[len(files) // 2]
            if key == "f":
                kind, data = "sd_modified", bytearray(middle.read_bytes())
                data[frame.HEADER_BYTES + _INFO_BYTES + 5] ^= 1  # Inside the first chunk's ciphertext
                middle.write_bytes(bytes(data))
                done, caught = f"lật 1 bit trong {middle.name}", "TAG FAIL"
            elif key == "d":
                kind, done, caught = "sd_deleted", f"xóa {middle.name}", "thiếu đoạn"
                middle.unlink()
            elif key == "r":
                kind, first = "sd_reordered", files[0]
                a, b = first.read_bytes(), middle.read_bytes()
                first.write_bytes(b)
                middle.write_bytes(a)
                done, caught = f"đổi chỗ {first.name} và {middle.name}", "đổi chỗ"
            else:
                kind = "sd_fake"
                header = frame.Header(frame.RECORDER, self._counter.peek + 1000, frame.MAX_PAYLOAD,
                                      frame.KIND_SEGMENT)  # Made up without the key: needs no file to copy
                fake = frame.Sealed(header, os.urandom(frame.MAX_PAYLOAD), os.urandom(16),
                                    frame.SegmentInfo(0, 0, 1, int(time.time())).pack())
                (self.folder / file_name(0)).write_bytes(fake.to_bytes())
                done, caught = f"chèn {file_name(0)} giả (không có key)", "TAG FAIL"
            verdicts = self.play(f"phát lại sau tấn công {kind}")
            detected = any(caught in v.text for v in verdicts if not v.ok)
            if detected:
                self._counters.block(kind)
            run_log.event("attack", f"{kind}: {done}; " + ("bị phát hiện" if detected else "CẢNH BÁO: không phát hiện"))
            return f"{done}: " + ("bị phát hiện" if detected else "không phát hiện")

    # Drawing

    def compose(self) -> np.ndarray:
        if self._failure is not None:
            failure, self._failure = self._failure, None
            raise failure
        now = time.monotonic()
        if self._image is None or now - self._drawn_at > _REDRAW_S:
            if self._lock.acquire(blocking=self._image is None):  # While the IP seals, show the last picture
                try:
                    self._image = self._draw()
                finally:
                    self._lock.release()
                self._drawn_at = now
        return self._image

    def _left(self, index: int) -> int:
        return _GAP + index * (_CARD_WIDTH + _GAP)

    def _draw(self) -> np.ndarray:
        layer = Image.fromarray(np.full((SCENE_HEIGHT, WIDTH, 3), _BACKGROUND, dtype=np.uint8))
        draw = ImageDraw.Draw(layer)
        origin_tag = "FPGA" if self._origin == "[kit]" else "SIM"
        tops = []
        for index, title in enumerate(_TITLES):
            left = self._left(index)
            right = origin_tag if index == 2 else ""
            tops.append(draw_card(draw, (left, _GAP, left + _CARD_WIDTH - 1, SCENE_HEIGHT - _GAP - 1),
                                  title=title, right=right, right_color=_GOOD if right == "FPGA" else _MUTED))
        base = np.asarray(layer).copy()
        top = tops[0] - 2
        self._paste(base, self._live, self._left(0) + _PAD, top, _DIVIDER)
        if self._stolen and self.files():
            noise = cipher_panel(self.files()[-1].read_bytes()[:30000], _PANEL)
            self._paste(base, noise, self._left(1) + _PAD, top, _WARN)
        good = [v for v in self.verdicts if v.ok and v.plain]
        play_picture = None
        if good:
            jpegs = unpack_frames(good[-1].plain)
            play_picture = cv2.imdecode(np.frombuffer(jpegs[-1], dtype=np.uint8), cv2.IMREAD_COLOR) if jpegs else None
        play_border = (_GOOD if self._result_ok else _BAD) if self.verdicts else _DIVIDER
        self._paste(base, play_picture, self._left(2) + _PAD, top, play_border)

        layer = Image.fromarray(base)
        draw = ImageDraw.Draw(layer)
        text_top = top + _PANEL[1] + 12
        self._draw_camera(draw, self._left(0) + _PAD, text_top)
        self._draw_card(draw, self._left(1) + _PAD, tops[1] if not self._stolen else text_top)
        self._draw_player(draw, self._left(2) + _PAD, text_top)
        return np.asarray(layer).copy()

    @staticmethod
    def _paste(base: np.ndarray, picture: Optional[np.ndarray], left: int, top: int, border: tuple) -> None:
        if picture is not None:
            base[top:top + _PANEL[1], left:left + _PANEL[0]] = cv2.resize(picture, _PANEL, interpolation=cv2.INTER_AREA)
        else:
            base[top:top + _PANEL[1], left:left + _PANEL[0]] = _BACKGROUND
        cv2.rectangle(base, (left - 1, top - 1), (left + _PANEL[0], top + _PANEL[1]), border, 1)

    def _draw_camera(self, draw: ImageDraw.ImageDraw, left: int, top: int) -> None:
        right = left + _PANEL[0]
        draw.text((left, top), f"Đoạn #{self.next_segment} · {self._source_name}", font=self._fonts[14], fill=_TEXT)
        draw.text((right, top), f"{len(self._pending)}/{SEGMENT_FRAMES}", font=self._mono, fill=_MUTED, anchor="ra")
        draw_progress_bar(draw, left, top + 28, _PANEL[0], 10, len(self._pending) / max(SEGMENT_FRAMES, 1), _ACCENT)

    def _draw_card(self, draw: ImageDraw.ImageDraw, left: int, top: int) -> None:
        right = left + _PANEL[0]
        if self._stolen:
            draw_pill(draw, left, top + 16, "TRỘM THẺ — chỉ thấy ciphertext", _WARN, size=12)
            return
        files = self.files()
        for row, path in enumerate(files[-_ROWS:]):
            y = top + row * 32
            draw.text((left, y), path.name, font=self._mono, fill=_TEXT)
            draw.text((right, y), f"{path.stat().st_size // 1024} KB", font=self._mono, fill=_MUTED, anchor="ra")
        if not files:
            draw.text((left, top), "Thẻ trống", font=self._fonts[14], fill=_MUTED)
        draw.text((left, SCENE_HEIGHT - _GAP - 30), f"{len(files)}/{MAX_SEGMENTS} đoạn",
                  font=self._mono, fill=_MUTED)

    def _draw_player(self, draw: ImageDraw.ImageDraw, left: int, top: int) -> None:
        for row, verdict in enumerate(self.verdicts[-3:]):
            y = top + row * 20
            mark = "✓" if verdict.ok else "✕"
            color = _GOOD if verdict.ok else _BAD
            draw.text((left, y), f"{mark} {verdict.name} {verdict.text}".strip()[:52], font=self._fonts[13], fill=color)
        draw.text((left, SCENE_HEIGHT - _GAP - 28), self._result[:56], font=self._fonts[13],
                  fill=_GOOD if self._result_ok else _BAD)


def _wire(sizes: dict) -> str:
    """Bytes on the link each way and the link's own time, as the kit run will be read."""
    if not sizes:
        return "link -"
    return (f"link {sizes['link_s'] * 1e3:.1f} ms, tx {sizes['tx']} B, rx {sizes['rx']} B "
            f"({_mbps(sizes['tx'] + sizes['rx'], sizes['link_s'])} MB/s trên dây)")


def _mbps(size: int, seconds: float) -> str:
    return f"{size / seconds / 1e6:.3f}" if seconds > 0 else "-"
