"""Binary 1 Gbps 2-way TCP client and payload loader for Showcase Scene 2 (Stresstest).

Talks to `realtime_env/kit/soc_server/race_server.c` on TCP port 5005:
- Request header (48 B, little-endian): magic="RACE", mode(u32), chunk_bytes(u32),
  num_chunks(u32), flags(u32), key[16], iv[12].
- Client streams `num_chunks * chunk_bytes` plaintext.
- Server replies per chunk: ciphertext[chunk_bytes] + tag[16] + chunk_us(u32) + cpu_live[4](f32).
- Server trailer (24 B): status(u32), kit_elapsed_s(f32), cpu_avg[4](f32).
"""

from dataclasses import dataclass
import os
from pathlib import Path
import queue
import socket
import struct
import threading
import time
from typing import Callable, List, Optional, Sequence, Tuple

from Crypto.Cipher import AES
import cv2
import numpy as np
from PIL import Image

from .. import soc_link

MAGIC = b"RACE"
DEFAULT_PORT = 5005
CHUNK_BYTES = 65536
MODE_SW4 = 1
MODE_IP = 2
FLAG_ONEWAY = 1
SIZE_PRESETS_MIB = {"s": 64, "m": 128, "l": 256}

_REQ_FMT = "<4sIIII16s12s"
_META_FMT = "<I4f"
_META_BYTES = struct.calcsize(_META_FMT)
_TRAILER_FMT = "<If4f"
_TRAILER_BYTES = struct.calcsize(_TRAILER_FMT)
_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".webp"}
_SYNTH_W, _SYNTH_H = 256, 256
_SYNTH_BYTES = _SYNTH_W * _SYNTH_H * 3
_CIPHER_SAMPLE_MAX = 2 * 1024 * 1024  # 2 MiB of real IP ciphertext for synced zoom viewer
_MAX_DISPLAY_SIDE = 7500


class RaceAborted(Exception):
    """Raised when the user stops a running stage via X, scene switch, or window close."""


@dataclass
class RacePayload:
    raw: memoryview
    padded: memoryview
    num_chunks: int
    label: str
    is_image: bool
    is_synthetic: bool
    orig_bgr: Optional[np.ndarray]


@dataclass
class LiveProgress:
    mode: int
    done_chunks: int
    total_chunks: int
    tag_pass: int
    tag_fail: int
    elapsed_s: float
    speed_mbps: float
    bw_2way_mbps: float
    p95_ms: float
    cpu_live: Tuple[float, float, float, float]
    cpu_avg: float
    oneway: bool = False


@dataclass
class StageResult:
    mode: int
    total_bytes: int
    total_chunks: int
    tag_pass: int
    tag_fail: int
    elapsed_s: float
    kit_elapsed_s: float
    speed_mbps: float
    bw_2way_mbps: float
    p95_ms: float
    cpu_avg: Tuple[float, float, float, float]
    byte_errors: int
    cipher_sample: bytes
    decrypted_bgr: Optional[np.ndarray]
    oneway: bool = False


def make_iv(base_iv: bytes, seq: int) -> bytes:
    ctr = (int.from_bytes(base_iv[8:12], "big") + seq) & 0xFFFFFFFF
    return base_iv[:8] + ctr.to_bytes(4, "big")


def percentile_95(samples_us: Sequence[int]) -> float:
    """Returns 95th percentile latency in milliseconds from microsecond samples."""
    if not samples_us:
        return 0.0
    ordered = sorted(samples_us)
    idx = min(len(ordered) - 1, int(0.95 * (len(ordered) - 1) + 0.999999))
    return ordered[idx] / 1000.0


def fetch_key_iv(host: str) -> Tuple[bytes, bytes, bool]:
    """Reads 28 B from kit TRNG (port 5002) if reachable; falls back to os.urandom."""
    try:
        raw = soc_link.trng(host, 28, timeout=2.0)
        return raw[:16], raw[16:28], True
    except OSError:
        return os.urandom(16), os.urandom(12), False


def _make_synthetic_image() -> np.ndarray:
    """Bright vivid sample image (256x256 BGR) for default no-file stresstest."""
    img = np.zeros((_SYNTH_H, _SYNTH_W, 3), dtype=np.uint8)
    # Vivid blue sky gradient + warm ground + crisp geometric accents
    for y in range(_SYNTH_H):
        if y < 160:
            t = y / 160.0
            img[y, :, 0] = int(210 - 30 * t)
            img[y, :, 1] = int(145 + 55 * t)
            img[y, :, 2] = int(45 + 155 * t)
        else:
            img[y, :] = (70, 145, 200)
    cv2.circle(img, (198, 54), 24, (130, 235, 255), -1)
    pts = np.array([[0, 175], [72, 84], [148, 150], [210, 74], [255, 156], [255, 175]], np.int32)
    cv2.fillPoly(img, [pts], (130, 65, 30))
    cv2.rectangle(img, (142, 132), (242, 232), (30, 185, 240), -1)
    cv2.rectangle(img, (152, 154), (232, 212), (45, 45, 225), -1)
    cv2.rectangle(img, (24, 148), (68, 222), (40, 205, 250), -1)
    return img


def _decode_display_bgr(raw_bytes) -> Optional[np.ndarray]:
    """Decodes an encoded image (including 700+ MP gigapixel JPEGs) into a smooth display BGR array."""
    buf = np.frombuffer(raw_bytes, dtype=np.uint8)
    # Inspect header dimensions first (without decoding pixels) to pick optimal JPEG reduction factor
    pixels = 0
    old_max = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = None
    try:
        import io
        with Image.open(io.BytesIO(raw_bytes)) as probe:
            pixels = probe.size[0] * probe.size[1]
    except Exception:
        pixels = 0
    finally:
        Image.MAX_IMAGE_PIXELS = old_max

    if pixels > 50_000_000 or len(raw_bytes) > 40 * 1024 * 1024:
        flag = cv2.IMREAD_REDUCED_COLOR_4
    elif pixels > 16_000_000 or len(raw_bytes) > 15 * 1024 * 1024:
        flag = cv2.IMREAD_REDUCED_COLOR_2
    else:
        flag = cv2.IMREAD_COLOR
    img = cv2.imdecode(buf, flag)
    if img is None:
        old_max = Image.MAX_IMAGE_PIXELS
        Image.MAX_IMAGE_PIXELS = None
        try:
            import io
            with Image.open(io.BytesIO(raw_bytes)) as pil:
                if max(pil.size) > _MAX_DISPLAY_SIDE:
                    pil.thumbnail((_MAX_DISPLAY_SIDE, _MAX_DISPLAY_SIDE), Image.Resampling.LANCZOS)
                img = np.ascontiguousarray(np.asarray(pil.convert("RGB"))[:, :, ::-1])
        except Exception:
            return None
        finally:
            Image.MAX_IMAGE_PIXELS = old_max
    if img is not None and max(img.shape[0], img.shape[1]) > _MAX_DISPLAY_SIDE:
        scale = _MAX_DISPLAY_SIDE / max(img.shape[0], img.shape[1])
        img = cv2.resize(img, (max(1, round(img.shape[1] * scale)), max(1, round(img.shape[0] * scale))),
                         interpolation=cv2.INTER_AREA)
    return img


def load_race_payload(path: Optional[Path], size_mib: int = 256) -> RacePayload:
    """Loads a real file (auto-sized, single padded buffer) or builds a synthetic buffer of `size_mib` MiB."""
    if path is not None:
        file_path = Path(path)
        orig_len = file_path.stat().st_size
        if orig_len == 0:
            raise ValueError(f"File rỗng: {path}")
        rem = orig_len % CHUNK_BYTES
        padded_len = orig_len + (CHUNK_BYTES - rem if rem else 0)
        backing = bytearray(padded_len)
        with file_path.open("rb") as fh:
            got = fh.readinto(memoryview(backing)[:orig_len])
        if got != orig_len:
            raise OSError(f"Đọc không đủ byte từ {path}: {got}/{orig_len}")
        padded_view = memoryview(backing)
        raw_view = padded_view[:orig_len]
        num_chunks = padded_len // CHUNK_BYTES
        is_image = file_path.suffix.lower() in _IMAGE_EXTS
        orig_bgr = _decode_display_bgr(raw_view) if is_image else None
        if orig_bgr is None:
            is_image = False
        mb = orig_len / 1e6
        short = file_path.stem
        if len(short) > 24:
            short = short[:21] + "..."
        return RacePayload(
            raw=raw_view,
            padded=padded_view,
            num_chunks=num_chunks,
            label=f"{short} ({mb:.0f} MB)",
            is_image=is_image,
            is_synthetic=False,
            orig_bgr=orig_bgr,
        )

    total_bytes = max(1, int(size_mib)) * 1024 * 1024
    num_chunks = total_bytes // CHUNK_BYTES
    sample = _make_synthetic_image()
    sample_bytes = sample.tobytes()  # Exactly 196,608 B = 3 chunks of 64 KiB
    buf = bytearray(total_bytes)
    buf[:_SYNTH_BYTES] = sample_bytes
    base_chunk = sample_bytes[:CHUNK_BYTES]
    pos = _SYNTH_BYTES
    idx = 3
    while pos < total_bytes:
        end = min(pos + CHUNK_BYTES, total_bytes)
        buf[pos:end] = base_chunk[:end - pos]
        buf[pos:pos + 4] = idx.to_bytes(4, "little")
        pos = end
        idx += 1
    view = memoryview(buf)
    return RacePayload(
        raw=view,
        padded=view,
        num_chunks=num_chunks,
        label=f"{total_bytes / 1e6:.0f} MB",
        is_image=True,
        is_synthetic=True,
        orig_bgr=sample,
    )


def _recv_exact(
    sock: socket.socket,
    buf: bytearray,
    stop_event: threading.Event,
    idle_timeout_s: float,
    allow_rejection_trailer: bool = False,
) -> None:
    view = memoryview(buf)
    got = 0
    total = len(buf)
    last_rx = time.perf_counter()
    while got < total:
        if stop_event.is_set():
            raise RaceAborted()
        try:
            r = sock.recv_into(view[got:], total - got)
        except socket.timeout:
            if time.perf_counter() - last_rx >= idle_timeout_s:
                raise TimeoutError(f"race_server không phản hồi sau {idle_timeout_s:.1f} s")
            continue
        except OSError as exc:
            if stop_event.is_set():
                raise RaceAborted() from exc
            if allow_rejection_trailer and got == _TRAILER_BYTES:
                status, _el, *_ = struct.unpack_from(_TRAILER_FMT, buf, 0)
                raise RuntimeError(f"race_server từ chối yêu cầu (status={status})") from exc
            raise
        if r == 0:
            if stop_event.is_set():
                raise RaceAborted()
            if allow_rejection_trailer and got == _TRAILER_BYTES:
                status, _el, *_ = struct.unpack_from(_TRAILER_FMT, buf, 0)
                raise RuntimeError(f"race_server từ chối yêu cầu (status={status})")
            raise EOFError("Kết nối tới race_server bị đóng đột ngột")
        got += r
        last_rx = time.perf_counter()


def _count_byte_errors(expected: memoryview, actual: bytearray) -> int:
    if len(expected) != len(actual):
        return abs(len(expected) - len(actual))
    if expected == actual:
        return 0
    a = np.frombuffer(expected, dtype=np.uint8)
    b = np.frombuffer(actual, dtype=np.uint8)
    return int(np.count_nonzero(a != b))


def run_stage(
    host: str,
    port: int,
    local_bind: Optional[str],
    mode: int,
    payload: RacePayload,
    key: bytes,
    iv: bytes,
    stop_event: threading.Event,
    on_progress: Callable[[LiveProgress], None],
    capture_proof: bool = False,
    oneway: bool = False,
    timeout_s: float = 5.0,
    idle_timeout_s: float = 10.0,
) -> StageResult:
    """Streams `payload` over TCP to `race_server` (2-way or 1-way encrypt-only), verifying 100% of GCM tags."""
    if stop_event.is_set():
        raise RaceAborted()

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(timeout_s)
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4 << 20)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 << 20)
    if local_bind:
        sock.bind((local_bind, 0))
    try:
        sock.connect((host, port))
    except OSError as exc:
        sock.close()
        raise ConnectionError(f"Không kết nối được race_server tại {host}:{port}: {exc}") from exc

    num_chunks = payload.num_chunks
    flags = FLAG_ONEWAY if oneway else 0
    hdr = struct.pack(_REQ_FMT, MAGIC, mode, CHUNK_BYTES, num_chunks, flags, key, iv)
    tx_err: List[BaseException] = []
    padded = payload.padded
    tx_thread: Optional[threading.Thread] = None

    def sender() -> None:
        try:
            step = 16 * CHUNK_BYTES   # 1 MiB per send call: fewer syscalls than one per chunk
            total = num_chunks * CHUNK_BYTES
            for off in range(0, total, step):
                if stop_event.is_set():
                    return
                chunk_view = padded[off:min(off + step, total)]
                sent = 0
                last_tx = time.perf_counter()
                while sent < len(chunk_view):
                    if stop_event.is_set():
                        return
                    try:
                        n = sock.send(chunk_view[sent:])
                    except socket.timeout:
                        if time.perf_counter() - last_tx >= idle_timeout_s:
                            tx_err.append(TimeoutError(f"Hết thời gian gửi tới race_server ({idle_timeout_s:.1f} s)"))
                            return
                        continue
                    if n <= 0:
                        return
                    sent += n
                    last_tx = time.perf_counter()
        except BaseException as exc:
            if not stop_event.is_set():
                tx_err.append(exc)

    tag_pass = 0
    tag_fail = 0
    samples_us: List[int] = []
    last_emit = 0.0
    cpu_live = (0.0, 0.0, 0.0, 0.0)
    cipher_sample = bytearray()
    want_proof = capture_proof and not oneway
    dec_full = bytearray(num_chunks * CHUNK_BYTES) if want_proof else None
    bw_mult = 8.0 if oneway else 16.0
    rx_size = (16 + _META_BYTES) if oneway else (CHUNK_BYTES + 16 + _META_BYTES)
    # Tag checks run on their own thread so the next chunk is received meanwhile (the AES call drops the GIL).
    verify_q: "queue.Queue[Optional[Tuple[int, bytearray]]]" = queue.Queue(maxsize=64)
    verify_err: List[BaseException] = []

    def verifier() -> None:
        nonlocal tag_pass, tag_fail
        try:
            while (item := verify_q.get()) is not None:
                seq, buf = item
                if oneway:
                    tag = bytes(memoryview(buf)[:16])
                    off = seq * CHUNK_BYTES
                    pt_src = padded[off:off + CHUNK_BYTES]
                    _, exp_tag = AES.new(key, AES.MODE_GCM, nonce=make_iv(iv, seq)).encrypt_and_digest(pt_src)
                    if exp_tag == tag:
                        tag_pass += 1
                    else:
                        tag_fail += 1
                    continue
                ct = memoryview(buf)[:CHUNK_BYTES]
                tag = bytes(memoryview(buf)[CHUNK_BYTES:CHUNK_BYTES + 16])
                try:
                    pt = AES.new(key, AES.MODE_GCM, nonce=make_iv(iv, seq)).decrypt_and_verify(ct, tag)
                    tag_pass += 1
                except ValueError:
                    tag_fail += 1
                    pt = AES.new(key, AES.MODE_GCM, nonce=make_iv(iv, seq)).decrypt(ct) if dec_full is not None else b""
                if dec_full is not None:
                    off = seq * CHUNK_BYTES
                    dec_full[off:off + CHUNK_BYTES] = pt
        except BaseException as exc:
            verify_err.append(exc)
            while verify_q.get() is not None:   # keep draining so the receiver never blocks
                pass

    vf_thread = threading.Thread(target=verifier, name="race-verify", daemon=True)
    vf_thread.start()

    def emit(done_chunks: int) -> None:
        elapsed = max(time.perf_counter() - t0, 1e-6)
        spd = done_chunks * CHUNK_BYTES / elapsed / 1e6
        on_progress(LiveProgress(
            mode=mode,
            done_chunks=done_chunks,
            total_chunks=num_chunks,
            tag_pass=tag_pass,
            tag_fail=tag_fail,
            elapsed_s=elapsed,
            speed_mbps=spd,
            bw_2way_mbps=spd * bw_mult,
            p95_ms=percentile_95(samples_us),
            cpu_live=cpu_live,
            cpu_avg=sum(cpu_live) / 4.0,
            oneway=oneway,
        ))

    t0 = time.perf_counter()
    try:
        sock.sendall(hdr)
        sock.settimeout(0.25)
        t0 = time.perf_counter()
        tx_thread = threading.Thread(target=sender, name="race-tx", daemon=True)
        tx_thread.start()

        for seq in range(num_chunks):
            rx_buf = bytearray(rx_size)
            _recv_exact(sock, rx_buf, stop_event, idle_timeout_s, allow_rejection_trailer=(seq == 0))
            if oneway:
                chunk_us, c0, c1, c2, c3 = struct.unpack_from(_META_FMT, rx_buf, 16)
            else:
                ct = memoryview(rx_buf)[:CHUNK_BYTES]
                chunk_us, c0, c1, c2, c3 = struct.unpack_from(_META_FMT, rx_buf, CHUNK_BYTES + 16)
                if want_proof and len(cipher_sample) < _CIPHER_SAMPLE_MAX:
                    need = min(CHUNK_BYTES, _CIPHER_SAMPLE_MAX - len(cipher_sample))
                    cipher_sample.extend(ct[:need])
            cpu_live = (c0, c1, c2, c3)
            samples_us.append(chunk_us)

            verify_q.put((seq, rx_buf))

            now = time.perf_counter()
            if now - last_emit >= 0.10:
                emit(seq + 1)
                last_emit = now

        trailer_buf = bytearray(_TRAILER_BYTES)
        _recv_exact(sock, trailer_buf, stop_event, idle_timeout_s)
        status, kit_elapsed, a0, a1, a2, a3 = struct.unpack(_TRAILER_FMT, trailer_buf)
        if status != 0:
            raise RuntimeError(f"race_server báo lỗi (status={status})")
    except BaseException:
        try:
            sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        raise
    finally:
        sock.close()
        if tx_thread is not None:
            tx_thread.join(timeout=1.5)
        verify_q.put(None)
        vf_thread.join()

    if tx_err:
        raise tx_err[0]
    if verify_err:
        raise verify_err[0]
    if stop_event.is_set():
        raise RaceAborted()

    emit(num_chunks)   # every tag checked: final counts
    elapsed = max(time.perf_counter() - t0, 1e-6)
    total_bytes = num_chunks * CHUNK_BYTES
    spd = total_bytes / elapsed / 1e6

    byte_errors = 0
    dec_bgr: Optional[np.ndarray] = None
    if want_proof and dec_full is not None:
        del dec_full[len(payload.raw):]
        byte_errors = _count_byte_errors(payload.raw, dec_full)
        if payload.is_image and not stop_event.is_set():
            if payload.is_synthetic:
                dec_bgr = np.frombuffer(dec_full[:_SYNTH_BYTES], dtype=np.uint8).reshape((_SYNTH_H, _SYNTH_W, 3)).copy()
            else:
                dec_bgr = _decode_display_bgr(dec_full)

    return StageResult(
        mode=mode,
        total_bytes=total_bytes,
        total_chunks=num_chunks,
        tag_pass=tag_pass,
        tag_fail=tag_fail,
        elapsed_s=elapsed,
        kit_elapsed_s=kit_elapsed,
        speed_mbps=spd,
        bw_2way_mbps=spd * bw_mult,
        p95_ms=percentile_95(samples_us),
        cpu_avg=(a0, a1, a2, a3),
        byte_errors=byte_errors,
        cipher_sample=bytes(cipher_sample),
        decrypted_bgr=dec_bgr,
        oneway=oneway,
    )
