"""Scene 5: a call. Phone A seals each 20 ms μ-law frame (160 B, 10 blocks) with the standard library; the server
in the middle only relays ciphertext; device B, a cheap device without AES instructions, has the IP open and
verify every frame before it plays.

Frames go four at a time (80 ms) per exchange, so the fixed cost of a UART transfer stays a small part of the link
time. F flips a bit in the next frame (the IP refuses it, the frame is muted), R replays a frame from about two
seconds ago (the counter refuses it), I injects a frame made without the key (the IP refuses it). A switches what
the speaker plays, receiver or server, when sounddevice is installed; without it the scene only draws waveforms.

Once a second a STAT line in the run log gives the frames, muted, blocked, link and latency p95 and the link share,
so a run on the kit can be measured afterwards.
"""

import dataclasses
import os
import threading
import time
import wave
from collections import deque
from pathlib import Path
from typing import Deque, List, Optional

import cv2
import numpy as np
from PIL import Image, ImageDraw

from .. import links, run_log
from ..camera_view import (_BACKGROUND, _BAD, _CARD, _DIVIDER, _FAIL_PANEL, _GAP, _GOOD, _MUTED, _SURFACE,
                           _TEXT, _WARN, draw_card, draw_pill, load_font)
from . import attacker, frame, metrics, nonce, relay
from .shell import SCENE_HEIGHT, WIDTH

RATE = 8000
FRAME_SAMPLES = 160          # 20 ms of G.711 μ-law: one byte a sample
BATCH = 4                    # Frames per exchange: 80 ms
HISTORY_S = 2.0
REPLAY_AGE_S = 2.0
_BIAS, _CLIP = 0x84, 32635
_CARD_WIDTH = (WIDTH - 4 * _GAP) // 3
_PAD = 14
_WAVE = (_CARD_WIDTH - 2 * _PAD, 220)
_REDRAW_S = 0.1
_TITLES = ("Đầu A (Gửi)", "Server (Ciphertext)", "Đầu B (IP giải mã)")


# μ-law (G.711), in numpy: audioop left Python in 3.13

def mulaw_encode(pcm: np.ndarray) -> bytes:
    samples = pcm.astype(np.int32)
    sign = (samples < 0).astype(np.int32) << 7
    magnitude = np.minimum(np.abs(samples), _CLIP) + _BIAS
    exponent = np.clip(np.floor(np.log2(magnitude)).astype(np.int32) - 7, 0, 7)
    mantissa = (magnitude >> (exponent + 3)) & 0x0F
    return (~(sign | exponent << 4 | mantissa) & 0xFF).astype(np.uint8).tobytes()


def mulaw_decode(data: bytes) -> np.ndarray:
    code = ~np.frombuffer(data, dtype=np.uint8).astype(np.int32) & 0xFF
    exponent, mantissa = (code >> 4) & 0x07, code & 0x0F
    magnitude = ((mantissa << 3) + _BIAS << exponent) - _BIAS
    return np.where(code & 0x80, -magnitude, magnitude).astype(np.int16)


def load_wav(path: Path) -> np.ndarray:
    """16-bit PCM WAV as mono int16 at 8 kHz."""
    try:
        return _read_wav(path)
    except (wave.Error, EOFError) as error:  # So the command line shows one line
        raise ValueError(f"{path}: not a 16-bit PCM WAV ({error})") from error


def _read_wav(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as clip:
        if clip.getsampwidth() != 2:
            raise ValueError(f"{path}: only 16-bit PCM WAV, got {8 * clip.getsampwidth()}-bit")
        rate, channels = clip.getframerate(), clip.getnchannels()
        samples = np.frombuffer(clip.readframes(clip.getnframes()), dtype=np.int16)
    mono = samples.reshape(-1, channels).mean(axis=1)
    if rate > RATE:  # A moving average first, so the higher tones do not fold back as noise
        width = int(np.ceil(rate / RATE))
        mono = np.convolve(mono, np.ones(width) / width, mode="same")
    if rate != RATE:
        mono = np.interp(np.arange(0, len(mono), rate / RATE), np.arange(len(mono)), mono)
    if len(mono) < FRAME_SAMPLES:
        raise ValueError(f"{path}: shorter than one 20 ms frame")
    return mono.astype(np.int16)


def synthetic_voice(seconds: float = 6.0) -> np.ndarray:
    """A voice-like signal: syllables of a few harmonics with pauses, for runs without a WAV file."""
    t = np.arange(int(seconds * RATE)) / RATE
    pitch = 150 + 40 * np.sin(2 * np.pi * 0.7 * t)
    phase = 2 * np.pi * np.cumsum(pitch) / RATE
    tone = sum(np.sin(k * phase) / k for k in (1, 2, 3, 4))
    syllables = np.clip(np.sin(2 * np.pi * 3.0 * t), 0, 1) * (np.sin(2 * np.pi * 0.25 * t) > -0.3)
    return (9000 * tone * syllables).astype(np.int16)


@dataclasses.dataclass
class BatchResult:
    sent: int = 0          # Genuine frames the phone sent
    heard: int = 0         # Genuine frames the IP verified
    muted: int = 0         # Genuine frames the IP refused (tampered on the way)
    blocked: int = 0       # Attacker frames refused (by the IP or the counter)
    link_ms: float = 0.0
    latency_ms: float = 0.0


class CallScene:
    key = "5"
    title = "Cuộc gọi"
    short_title = "Cuộc gọi"
    hints = "F lật bit · R phát lại · I khung giả · A đổi loa · Q thoát"

    def __init__(self, channel, counters: metrics.Counters, audio: Optional[np.ndarray] = None,
                 key: Optional[bytes] = None, speaker: bool = True, wire=None):
        self._channel, self._counters = channel, counters
        self._net = wire or relay.LocalWire()
        self._audio = synthetic_voice() if audio is None else audio
        self._audio_name = "giọng tổng hợp" if audio is None else "file WAV"
        self._key = key or os.urandom(16)
        self._origin = "[kit]" if isinstance(channel, links.HardwareChannel) else "[giả lập]"
        self._counter = nonce.Counter()
        self._window = nonce.ReplayWindow()
        self._history: Deque[frame.Sealed] = deque(maxlen=int(REPLAY_AGE_S * RATE / FRAME_SAMPLES) + 1)
        self._attacks = deque()            # Keys waiting for the next batch
        self._lock = threading.Lock()
        self._position = 0
        size = int(HISTORY_S * RATE)
        self._original = np.zeros(size, dtype=np.int16)
        self._server = np.zeros(size, dtype=np.int16)
        self._received = np.zeros(size, dtype=np.int16)
        self._muted = np.zeros(size, dtype=bool)
        self._link_ms: List[float] = []      # This second only, for the STAT line
        self._latency_ms: List[float] = []
        self._link_shown: Deque[float] = deque(maxlen=50)  # The last 4 s, for the screen
        self._failure: Optional[Exception] = None
        self._second = BatchResult()
        self._totals = BatchResult()
        self._second_started = time.monotonic()
        self._listen_server = False
        self._play: Deque[np.ndarray] = deque(maxlen=20)
        self._speaker_wanted, self._stream = speaker, None
        self._speaker_note = ""
        self._thread: Optional[threading.Thread] = None
        self._running = False
        self._note, self._note_ok = "", True
        self._image: Optional[np.ndarray] = None
        self._drawn_at = 0.0
        self._fonts = {size: load_font(size) for size in (13, 14, 15, 19)}
        self._mono = {13: load_font(13, mono=True), 15: load_font(15, bold=True, mono=True)}

    # Lifecycle

    def start(self) -> None:
        self._open_speaker()
        run_log.event("call", f"bắt đầu: {self._audio_name}, {FRAME_SAMPLES} B mỗi khung 20 ms, {BATCH} khung mỗi lần "
                              f"truyền, loa: {self._speaker_note}")
        self._second, self._second_started = BatchResult(), time.monotonic()
        self._link_ms, self._latency_ms, self._failure = [], [], None
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self._thread is not None:
            self._thread.join(timeout=5.0)
            self._thread = None
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception as error:  # A vanished audio device must not take the showcase down
                run_log.event("call", f"đóng loa lỗi: {error}")
            self._stream = None
        t = self._totals
        run_log.event("call", f"dừng: {t.sent} khung gửi, {t.heard} nghe được, {t.muted} bị câm, {t.blocked} gói "
                              f"tấn công bị chặn")

    def _open_speaker(self) -> None:
        if not self._speaker_wanted:
            self._speaker_note = "tắt"
            return
        try:
            import sounddevice
        except ImportError:  # Optional: the scene still shows everything without sound
            self._speaker_note = "không có sounddevice (pip install sounddevice), chỉ hiện dạng sóng"
            return
        try:
            self._stream = sounddevice.OutputStream(samplerate=RATE, channels=1, dtype="int16",
                                                    blocksize=FRAME_SAMPLES, callback=self._fill_speaker)
            self._stream.start()
            self._speaker_note = "bật"
        except Exception as error:  # A missing or busy audio device must not stop the call
            self._stream, self._speaker_note = None, f"lỗi ({error})"

    def _fill_speaker(self, out, frames, _time, _status) -> None:
        buffer = np.zeros(frames, dtype=np.int16)
        filled = 0
        while filled < frames and self._play:
            chunk = self._play.popleft()
            take = min(len(chunk), frames - filled)
            buffer[filled:filled + take] = chunk[:take]
            if take < len(chunk):
                self._play.appendleft(chunk[take:])
            filled += take
        out[:, 0] = buffer

    def _loop(self) -> None:
        period = BATCH * FRAME_SAMPLES / RATE
        next_at = time.monotonic()
        while self._running:
            wait = next_at - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            next_at += period
            if next_at < time.monotonic() - 0.5:  # The link fell behind: start the clock again, say so
                run_log.event("call", "link chậm hơn thời gian thực, bỏ nhịp")
                next_at = time.monotonic()
            try:
                self.step()
            except Exception as error:  # Stop, and let compose() hand it to the shell: it resyncs the link
                run_log.error("call", error)
                self._failure = error if isinstance(error, (OSError, TimeoutError, ValueError)) else \
                    ValueError(f"{type(error).__name__}: {error}")
                self._running = False
            if time.monotonic() - self._second_started >= 1.0:  # On a timer: a stalled link still gets a line
                self._log_second()

    # One batch: phone, server, device

    def _next_pcm(self) -> np.ndarray:
        end = self._position + FRAME_SAMPLES
        if end > len(self._audio):
            self._position, end = 0, FRAME_SAMPLES
        pcm = self._audio[self._position:end]
        self._position = end
        return pcm

    def step(self) -> BatchResult:
        started = time.perf_counter()
        pcms = [self._next_pcm() for _ in range(BATCH)]
        genuine = [frame.seal_soft(self._key, frame.Header(frame.PHONE, self._counter.next(), FRAME_SAMPLES,
                                                           frame.KIND_VOICE), mulaw_encode(pcm)) for pcm in pcms]
        for sealed in genuine:
            self._counters.record_iv(sealed.header.iv)
        wire, tampered, extra = list(genuine), set(), []
        while self._attacks:
            kind = self._attacks.popleft()
            if kind == "f":
                wire[0] = dataclasses.replace(wire[0], ciphertext=attacker.flip_bit(wire[0].ciphertext, 3))
                tampered.add(0)
            elif kind == "r" and len(self._history) == self._history.maxlen:
                extra.append(("voice_replay", self._history[0]))
            elif kind == "i":
                header = frame.Header(frame.PHONE, self._counter.peek + 1000, FRAME_SAMPLES, frame.KIND_VOICE)
                extra.append(("voice_fake", frame.Sealed(header, os.urandom(FRAME_SAMPLES), os.urandom(16))))
        self._history.extend(genuine)

        result = BatchResult(sent=len(genuine))
        flipped = {wire[i].to_bytes() for i in tampered}
        arrived, lost = relay.deliver(self._net, "call", wire)  # The server in the middle: here or on the network
        fresh = []  # (kind, sealed, in_call): in_call frames belong to the call's own sequence
        for _, origin, sealed in arrived:
            if origin is None:
                fresh.append(("voice_flip" if sealed.to_bytes() in flipped else None, sealed, True))
            else:
                fresh.append(("net_modified" if origin == relay.MODIFIED else "net_added", sealed,
                              origin == relay.MODIFIED))
        fresh += [(kind, sealed, False) for kind, sealed in extra]
        to_ip, admitted = [], set()  # admitted: counters already let through in this batch
        for kind, sealed, in_call in fresh:
            name = (sealed.header.device, sealed.header.counter)
            if name not in admitted and self._window.check(*name):
                admitted.add(name)
                to_ip.append((kind, sealed, in_call))
            else:  # The counter refuses it before the IP sees it
                result.blocked += 1
                self._block("net_replay" if kind == "net_added" else kind, sealed, "bộ đếm đã dùng")
        link_started = time.perf_counter()
        plains = frame.open_ip_many(self._channel, self._key, [sealed for _, sealed, _ in to_ip])
        result.link_ms = (time.perf_counter() - link_started) * 1e3
        genuine_plains = [plain for (kind, _, _), plain in zip(to_ip, plains) if kind is None]
        self._counters.add_messages(ip=len(to_ip), checked=len(genuine_plains),
                                    matched=sum(plain is not None for plain in genuine_plains))
        heard = []
        for (kind, sealed, in_call), plain in zip(to_ip, plains):
            if kind is None or in_call or kind == "voice_flip":
                if plain is None:
                    result.muted += 1
                    heard.append(None)
                    self._block(kind, sealed, "IP: TAG FAIL, khung câm")
                else:
                    self._window.commit(sealed.header.device, sealed.header.counter)
                    result.heard += 1
                    heard.append(mulaw_decode(plain))
            elif plain is None:
                result.blocked += 1
                self._block("net_forged" if kind == "net_added" else kind, sealed, "IP: TAG FAIL")
            else:
                run_log.event("attack", f"{kind}: CẢNH BÁO, IP chấp nhận gói của kẻ tấn công")
        if lost:  # The receiver sees the counter jump: those frames are silence
            result.muted += lost
            heard += [None] * lost
            self._counters.block("net_dropped")
            run_log.event("attack", f"net_dropped: mất {lost} khung trên đường, bộ đếm nhảy, phát im lặng")
        result.latency_ms = (time.perf_counter() - started) * 1e3
        self._publish(pcms, wire, heard, result)
        return result

    def _block(self, kind: Optional[str], sealed: frame.Sealed, why: str) -> None:
        if kind is None:
            return
        self._counters.block(kind)
        run_log.event("attack", f"{kind}: khung bộ đếm {sealed.header.counter}, {why}")
        with self._lock:
            self._note, self._note_ok, self._image = f"{metrics_name(kind)}: {why}", True, None

    def _publish(self, pcms, wire, heard, result: BatchResult) -> None:
        sent = np.concatenate(pcms)
        server = np.concatenate([mulaw_decode(s.ciphertext[:FRAME_SAMPLES]) for s in wire[:BATCH]])
        got = np.concatenate([h if h is not None else np.zeros(FRAME_SAMPLES, dtype=np.int16) for h in heard])
        muted = np.concatenate([np.full(FRAME_SAMPLES, h is None) for h in heard])
        with self._lock:
            for buffer, new in ((self._original, sent), (self._server, server), (self._received, got),
                                (self._muted, muted)):
                buffer[:-len(new)] = buffer[len(new):]
                buffer[-len(new):] = new
            self._link_ms.append(result.link_ms)
            self._latency_ms.append(result.latency_ms)
            self._link_shown.append(result.link_ms)
            for total in (self._second, self._totals):
                for name in ("sent", "heard", "muted", "blocked"):
                    setattr(total, name, getattr(total, name) + getattr(result, name))
        if self._stream is not None:
            self._play.append(server if self._listen_server else got)

    def _log_second(self) -> None:
        with self._lock:
            s, links_ms, waits = self._second, self._link_ms, self._latency_ms
            self._second, self._second_started = BatchResult(), time.monotonic()
            self._link_ms, self._latency_ms = [], []
        if not links_ms:
            run_log.stat("call", "0 khung trong giây vừa qua: link đứng hoặc chậm")
            return
        share = 100 * np.mean(links_ms) / (BATCH * FRAME_SAMPLES / RATE * 1e3) if links_ms else 0.0
        run_log.stat("call", f"{s.sent} khung | nghe {s.heard} | câm {s.muted} | chặn {s.blocked} | "
                             f"link p95 {np.percentile(links_ms, 95):.1f} ms | xử lý p95 {np.percentile(waits, 95):.1f} ms "
                             f"(cộng {BATCH * 20} ms gom khung) | link chiếm {share:.0f} % thời gian thực")

    # Keys

    def on_key(self, key: str) -> Optional[str]:
        if key in ("f", "r", "i"):
            if key == "r" and len(self._history) < self._history.maxlen:
                return f"Chưa đủ {REPLAY_AGE_S:g} giây cuộc gọi để phát lại"
            self._attacks.append(key)
            return {"f": "Lật 1 bit khung kế tiếp", "r": "Phát lại khung 2 giây trước",
                    "i": "Chèn khung giả không có key"}[key]
        if key == "a":
            self._listen_server = not self._listen_server
            if self._stream is None:
                return f"Loa: {self._speaker_note}"
            return "Loa phát: server (nhiễu)" if self._listen_server else "Loa phát: thiết bị B"
        return None

    # Drawing

    def compose(self) -> np.ndarray:
        if self._failure is not None:
            failure, self._failure = self._failure, None
            raise failure
        now = time.monotonic()
        if self._image is None or now - self._drawn_at > _REDRAW_S:
            self._image = self._draw()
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
        top = tops[0]
        with self._lock:
            waves = (self._original.copy(), self._server.copy(), self._received.copy())
            muted = self._muted.copy()
            totals = dataclasses.replace(self._totals)
            links_ms, note, note_ok = list(self._link_shown), self._note, self._note_ok
        for index, samples in enumerate(waves):
            wx = self._left(index) + _PAD
            base[top:top + _WAVE[1], wx:wx + _WAVE[0]] = _BACKGROUND
            cv2.rectangle(base, (wx - 1, top - 1), (wx + _WAVE[0], top + _WAVE[1]), _DIVIDER, 1)
            _draw_wave(base, samples, muted if index == 2 else None, wx, top, _BAD if index == 1 else _GOOD)

        layer = Image.fromarray(base)
        draw = ImageDraw.Draw(layer)
        below = top + _WAVE[1] + 16
        draw.text((self._left(0) + _PAD, below), f"{self._audio_name} · μ-law 8 kHz · 20 ms / khung",
                  font=self._fonts[14], fill=_MUTED)
        draw.text((self._left(1) + _PAD, below), f"Ciphertext · {BATCH} khung / gói (80 ms)",
                  font=self._fonts[14], fill=_MUTED)
        if self._listen_server:
            draw_pill(draw, self._left(1) + _PAD, below + 36, "LOA: SERVER", _WARN, size=12)

        left2 = self._left(2) + _PAD
        half_w = (_CARD_WIDTH - 2 * _PAD) // 2
        link = f"{np.percentile(links_ms, 95):.1f} ms" if links_ms else "--"
        cells = (
            (0, 0, "Nghe", f"{totals.heard}/{totals.sent}", _TEXT),
            (1, 0, "Câm", str(totals.muted), _BAD if totals.muted else _TEXT),
            (0, 1, "Chặn", str(totals.blocked), _WARN if totals.blocked else _TEXT),
            (1, 1, "Link p95", link, _TEXT),
        )
        for col, row, label, val, color in cells:
            cx, cy = left2 + col * half_w, below + row * 40
            draw.text((cx, cy), label, font=self._fonts[13], fill=_MUTED)
            draw.text((cx, cy + 16), val, font=self._mono[15], fill=color)
        spk = "tắt" if self._stream is None else ("Server" if self._listen_server else "Đầu B")
        draw.text((left2, below + 90), f"Loa: {spk}", font=self._fonts[13], fill=_MUTED)
        if note:
            color = _WARN if note_ok else _BAD
            box_y = SCENE_HEIGHT - _GAP - 50
            right2 = self._left(2) + _CARD_WIDTH - _PAD
            draw.rounded_rectangle((left2, box_y, right2, box_y + 34), radius=4,
                                   fill=_SURFACE if note_ok else _FAIL_PANEL, outline=color)
            draw.text((left2 + 10, box_y + 17), note[:54], font=self._fonts[13], fill=color, anchor="lm")
        return np.asarray(layer).copy()


def _draw_wave(base: np.ndarray, samples: np.ndarray, muted: Optional[np.ndarray], left: int, top: int,
               color) -> None:
    width, height = _WAVE
    middle = top + height // 2
    columns = np.array_split(np.arange(len(samples)), width)
    for x, index in enumerate(columns):
        part = samples[index].astype(np.int32)
        low, high = (int(part.min()), int(part.max())) if len(part) else (0, 0)
        y1, y2 = middle - high * height // 65536, middle - low * height // 65536
        bad = muted is not None and len(index) and muted[index].any()
        if bad:
            cv2.line(base, (left + x, top + 8), (left + x, top + height - 8), _BAD, 1)
        else:
            cv2.line(base, (left + x, y1), (left + x, max(y2, y1 + 1)), color, 1)
    cv2.line(base, (left, middle), (left + width, middle), _DIVIDER, 1)


def metrics_name(kind: str) -> str:
    from .screens import KIND_NAMES
    return KIND_NAMES.get(kind, kind)
