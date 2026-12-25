#!/usr/bin/env python3
"""Answers the menu's packets (host/protocol.py) over TCP on the kit's Linux, as root.

Port 5000: the AES-GCM IP on FIC0 (DMA window 0x6010_0000, or --window led: 0x6002_0000). Port 5001: OpenSSL on the U54, the software
golden model, so the same run can be timed and checked with and without the IP.
Copy this folder and host/protocol.py to the kit, then: python3 soc_server.py
"""

import argparse
import ctypes
import ctypes.util
import mmap
import os
import queue
import socket
import socketserver
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "host")]  # protocol.py beside us on the kit, host/ in the repo
from protocol import (  # noqa: E402
    BLOCK_BYTES, BULK_ERR_LEN, BULK_MAGIC, BULK_OK, BULK_REQ_STRUCT, BULK_RESP_STRUCT, BULK_VERIFY_FAIL, CMD_ACKS,
    CMD_LOAD_AAD, CMD_LOAD_IV, CMD_LOAD_KEY, CMD_LOAD_PLAINTEXT, CMD_LOAD_TAG_REF, CMD_START_DECRYPT,
    CMD_START_ENCRYPT, MAX_DATA_BYTES, MAX_LAN_BLOCKS, RESP_AUTH_TAG, RESP_CIPHERTEXT, RESP_ERR_LEN, RESP_ERR_UNKNOWN,
    RESP_VERIFY_RESULT, VERIFY_FAIL, VERIFY_PASS, build_packet,
)

MAX_MESSAGE = MAX_LAN_BLOCKS * BLOCK_BYTES  # bytes from the network: a longer message is refused, not buffered

PORT_IP, PORT_SW, PORT_TRNG = 5000, 5001, 5002


class IpEngine:
    """The IP behind /dev/mem. One lock: both clients would share one IP."""
    name = "ip"
    takes_views = True  # aad and data may be writable memoryviews: no bytes copy on the kit's slow memcpy

    def __init__(self, window="dma", zero_copy=True):
        name = {"dma": "aes_ip_dma", "fdma": "aes_ip_fdma", "led": "aes_ip",
                "dma-mc": "aes_ip_dma_mc", "fdma-mc": "aes_ip_fdma_mc"}[window]  # the bitstream decides; -mc: big messages on several cores
        source, lib = HERE / f"{name}.c", HERE / f"{name}.so"
        if not lib.exists() or lib.stat().st_mtime < source.stat().st_mtime:
            subprocess.run(["gcc", "-O2", "-shared", "-fPIC", "-o", str(lib), str(source)], check=True)
        self._lib = ctypes.CDLL(str(lib))
        base, span = (ctypes.c_ulong.in_dll(self._lib, n).value for n in ("aes_ip_base", "aes_ip_span"))
        fd = os.open("/dev/mem", os.O_RDWR | os.O_SYNC)
        self._map = mmap.mmap(fd, span, offset=base)
        os.close(fd)
        self._base = ctypes.addressof(ctypes.c_char.from_buffer(self._map))
        self._lock = threading.Lock()
        if zero_copy and hasattr(self._lib, "aes_ip_run_in_place"):  # aes_ip_fdma only
            self.run_in_place = self._run_in_place
            self._lib.aes_ip_begin.restype = ctypes.c_void_p
            self._half = ctypes.c_ulong.in_dll(self._lib, "aes_ip_half").value
            self._dma = None

    def run(self, key, iv, aad, data, decrypt, tag_ref):
        if len(key) != 16:
            raise ValueError("the IP is AES-128 only")
        out, tag, verified = bytearray(len(data)), ctypes.create_string_buffer(16), ctypes.c_int()
        view = lambda b: b if isinstance(b, bytes) else (ctypes.c_char * len(b)).from_buffer(b)  # C reads and writes in place
        with self._lock:
            failed = self._lib.aes_ip_run(ctypes.c_void_p(self._base), bytes(key), bytes(iv), view(aad), len(aad),
                                          view(data), len(data), view(out), tag, int(decrypt),
                                          bytes(tag_ref) or bytes(16), ctypes.byref(verified))
        if failed:
            raise TimeoutError("IP did not answer within 1 s" if failed == -1 else "IP reported a bus error or the message was too large")
        if decrypt and verified.value:
            return out, tag_ref, True  # the hardware found its tag equal to tag_ref
        return out, tag.raw, bool(verified.value)


    def _run_in_place(self, key, iv, aad_len, data_len, decrypt, tag_ref, fill, reply, split):
        """fill(view) receives AAD||data straight into the DMA buffer, reply(tag, output, verified) sends straight
        from it; the IP lock is held from fill to the wipe. False if the client left during fill."""
        tag, verified, base = ctypes.create_string_buffer(16), ctypes.c_int(), ctypes.c_void_p(self._base)
        with self._lock:
            t0 = time.perf_counter()
            ptr = self._lib.aes_ip_begin(base)
            if not ptr:
                raise TimeoutError("IP is held by an engine that cannot be stopped")
            try:
                if self._dma is None:
                    self._dma = memoryview((ctypes.c_char * (2 * self._half)).from_address(ptr)).cast("B")
                if not fill(self._dma[:aad_len + data_len]):
                    return False
                t1 = time.perf_counter()
                failed = self._lib.aes_ip_run_in_place(base, key, iv, aad_len, data_len, tag, int(decrypt),
                                                       tag_ref or bytes(16), ctypes.byref(verified))
                if failed:
                    raise TimeoutError("IP did not answer within 1 s" if failed == -1 else "IP reported a bus error")
                t2 = time.perf_counter()
                ok = bool(verified.value)
                reply(tag_ref if decrypt and ok else tag.raw, self._dma[self._half:self._half + data_len], ok)
                t3 = time.perf_counter()
            finally:
                self._lib.aes_ip_end(base, aad_len, data_len, int(decrypt))
            for i, dt in enumerate((t1 - t0, t2 - t1, t3 - t2, time.perf_counter() - t3)):
                split[i] += dt
        return True


class SwEngine:
    """OpenSSL libcrypto on one U54 core: the golden model."""
    name = "sw"
    GET_TAG, SET_TAG = 0x10, 0x11

    def __init__(self):
        c = ctypes.CDLL(ctypes.util.find_library("crypto") or "libcrypto.so.3")
        vp, cp, i = ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int
        for fn in ("EVP_CIPHER_CTX_new", "EVP_aes_128_gcm", "EVP_aes_256_gcm"):
            getattr(c, fn).restype = vp
        c.EVP_CIPHER_CTX_free.argtypes = [vp]
        c.EVP_CipherInit_ex.argtypes = [vp, vp, vp, cp, cp, i]
        c.EVP_CipherUpdate.argtypes = [vp, vp, vp, cp, i]
        c.EVP_CipherFinal_ex.argtypes = [vp, vp, vp]
        c.EVP_CIPHER_CTX_ctrl.argtypes = [vp, i, i, vp]
        self._c = c

    def _gcm(self, key, iv, aad, data, encrypt, tag_ref=b""):
        c, n = self._c, ctypes.c_int()
        ctx = c.EVP_CIPHER_CTX_new()
        try:
            cipher = c.EVP_aes_128_gcm() if len(key) == 16 else c.EVP_aes_256_gcm()
            c.EVP_CipherInit_ex(ctx, cipher, None, key, iv, int(encrypt))
            if aad:
                c.EVP_CipherUpdate(ctx, None, ctypes.byref(n), aad, len(aad))
            out = ctypes.create_string_buffer(len(data))
            c.EVP_CipherUpdate(ctx, out, ctypes.byref(n), data, len(data))
            tag = ctypes.create_string_buffer(tag_ref, 16)
            if not encrypt:
                c.EVP_CIPHER_CTX_ctrl(ctx, self.SET_TAG, 16, tag)
            ok = c.EVP_CipherFinal_ex(ctx, out, ctypes.byref(n)) == 1  # GCM writes no bytes here
            if encrypt:
                c.EVP_CIPHER_CTX_ctrl(ctx, self.GET_TAG, 16, tag)
            return out.raw, tag.raw, ok
        finally:
            c.EVP_CIPHER_CTX_free(ctx)

    def run(self, key, iv, aad, data, decrypt, tag_ref):
        if not decrypt:
            return self._gcm(key, iv, aad, data, True)
        plain, _, ok = self._gcm(key, iv, aad, data, False, tag_ref)
        if ok:
            return plain, tag_ref, True
        # The IP answers with the tag it computed: get it by encrypting the plaintext back
        return plain, self._gcm(key, iv, aad, plain, True)[1], False


class Session:
    """State between packets, as aes_gcm_engine keeps it (see host/gcm_model.py)."""

    def __init__(self, engine):
        self.engine = engine
        self.key = self.iv = self.aad = self.tag_ref = b""
        self.data = bytearray()
        self.messages = self.bytes = 0
        self.busy_s = 0.0
        self.split = [0.0] * 4  # zero-copy seconds: recv, engine, send, wipe

    def answer(self, cmd, payload):
        if cmd == CMD_LOAD_PLAINTEXT:  # a message may span several packets, joined in order
            if len(self.data) + len(payload) > MAX_MESSAGE:
                self.data.clear()
                return [(RESP_ERR_LEN, bytes([cmd]))]
            self.data.extend(payload)
            return [(CMD_ACKS[cmd], b"")]
        if cmd in CMD_ACKS:
            if cmd in (CMD_LOAD_KEY, CMD_LOAD_IV):
                self.aad = self.tag_ref = b""
                self.data.clear()
            setattr(self, {CMD_LOAD_KEY: "key", CMD_LOAD_IV: "iv", CMD_LOAD_AAD: "aad",
                           CMD_LOAD_TAG_REF: "tag_ref"}[cmd], payload)
            return [(CMD_ACKS[cmd], b"")]
        if cmd not in (CMD_START_ENCRYPT, CMD_START_DECRYPT):
            return [(RESP_ERR_UNKNOWN, bytes([cmd]))]
        decrypt = cmd == CMD_START_DECRYPT
        if not self.data or len(self.data) % BLOCK_BYTES or len(self.aad) % BLOCK_BYTES or (decrypt and not self.tag_ref):
            return [(RESP_ERR_LEN, bytes([cmd]))]
        raw_data = bytes(self.data)
        started = time.perf_counter()
        try:
            output, tag, verified = self.engine.run(self.key, self.iv, self.aad, raw_data, decrypt, self.tag_ref)
        except ValueError:
            return [(RESP_ERR_LEN, bytes([cmd]))]
        self.busy_s += time.perf_counter() - started
        self.messages += 1
        self.bytes += len(raw_data)
        passed = verified  # the engine's own verdict: the IP checks the tag in hardware
        responses = [(RESP_CIPHERTEXT, output[i:i + MAX_DATA_BYTES]) for i in range(0, len(output), MAX_DATA_BYTES)
                     ] if passed else []  # a failed decrypt withholds the plaintext
        responses.append((RESP_AUTH_TAG, tag))
        if decrypt:
            responses.append((RESP_VERIFY_RESULT, VERIFY_PASS if passed else VERIFY_FAIL))
        self.aad = self.tag_ref = b""
        self.data.clear()
        return responses

    def answer_bulk_in_place(self, flags, key, iv, tag_ref, aad_len, data_len, fill, send):
        """answer_bulk with no copy of AAD, data or output on the kit (engines with run_in_place).
        True when answered, False when the client left, None when answer_bulk must answer (it also sends the errors)."""
        key = bytes(key) or self.key
        if (len(key) != 16 or len(iv) != 12 or not data_len or data_len % BLOCK_BYTES or aad_len % BLOCK_BYTES
                or not hasattr(self.engine, "run_in_place")):
            return None
        self.key = key

        def reply(tag, output, verified):
            if verified:
                send(BULK_RESP_STRUCT.pack(BULK_OK, data_len) + tag)
                send(output)
            else:
                send(BULK_RESP_STRUCT.pack(BULK_VERIFY_FAIL, 0) + tag)  # no plaintext from a bad tag

        started = time.perf_counter()
        if not self.engine.run_in_place(key, bytes(iv), aad_len, data_len, flags == 1, bytes(tag_ref),
                                        fill, reply, self.split):
            return False
        self.busy_s += time.perf_counter() - started
        self.messages += 1
        self.bytes += data_len
        return True

    def answer_bulk(self, flags, key, iv, tag_ref, aad, data):
        """One full GCM message over the 0xB0 bulk binary framing (no 240 B packet splitting).
        Returns the reply as parts to send one after the other (no joined copy of the output)."""
        decrypt = flags == 1
        key, iv, tag_ref = bytes(key), bytes(iv), bytes(tag_ref)
        if not getattr(self.engine, "takes_views", False):
            aad, data = bytes(aad), bytes(data)
        if key:
            if len(key) not in (16, 32):
                return [BULK_RESP_STRUCT.pack(BULK_ERR_LEN, 0)]
            self.key = key
        if (not self.key or len(iv) != 12 or not data or len(data) % BLOCK_BYTES or len(aad) % BLOCK_BYTES
                or (decrypt and len(tag_ref) != 16)):
            return [BULK_RESP_STRUCT.pack(BULK_ERR_LEN, 0)]
        started = time.perf_counter()
        try:
            output, tag, verified = self.engine.run(self.key, iv, aad, data, decrypt, tag_ref)
        except ValueError:
            return [BULK_RESP_STRUCT.pack(BULK_ERR_LEN, 0)]
        self.busy_s += time.perf_counter() - started
        self.messages += 1
        self.bytes += len(data)
        if verified:
            return [BULK_RESP_STRUCT.pack(BULK_OK, len(output)) + tag, output]
        return [BULK_RESP_STRUCT.pack(BULK_VERIFY_FAIL, 0) + tag]


class TrngHandler(socketserver.BaseRequestHandler):
    """One byte n in, n bytes of the System Controller TRNG out (mpfs-rng), for keys and IVs."""
    source = "/dev/hwrng"

    def handle(self):
        count = self.request.recv(1)
        if count:
            # unbuffered: a buffered open reads 8 KB from the slow TRNG (about 1.3 s) to return a few bytes
            with open(self.source, "rb", buffering=0) as rng:
                data = b""
                while len(data) < count[0]:
                    chunk = rng.read(count[0] - len(data))
                    if not chunk:
                        return
                    data += chunk
                self.request.sendall(data)


def handler_for(engine, spread=False):
    """spread: replies go out from a sender thread, so the next message is received and run on another core
    while this one is sent (replies keep their order: one queue, one sender)."""
    class Handler(socketserver.BaseRequestHandler):
        def handle(self):
            sock = self.request
            send, flush, sender = sock.sendall, lambda: None, None
            if spread:
                parts, failed = queue.Queue(maxsize=64), []

                def send_all():
                    while (part := parts.get()) is not None:
                        try:
                            failed or sock.sendall(part)
                        except OSError as exc:
                            failed.append(exc)
                        parts.task_done()
                    parts.task_done()

                def send(part):
                    if failed:
                        raise failed[0]
                    parts.put(part)

                flush = parts.join  # before a reply sent straight from the DMA buffer (zero-copy), which is wiped after
                sender = threading.Thread(target=send_all, daemon=True)
                sender.start()
            try:
                self._serve(sock, send, flush)
            except OSError:
                pass  # the sender thread lost the client
            finally:
                if sender:
                    parts.put(None)
                    sender.join()

        def _serve(self, sock, send, flush):
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            for opt in (socket.SO_RCVBUF, socket.SO_SNDBUF):
                try:
                    sock.setsockopt(socket.SOL_SOCKET, opt, 1 << 20)
                except OSError:
                    pass
            session = Session(engine)
            pending = bytearray()
            pos = 0

            def ensure(count):
                nonlocal pos
                while len(pending) - pos < count:
                    if pos:
                        if pos == len(pending):
                            pending.clear()
                            pos = 0
                        elif pos >= (1 << 16):
                            del pending[:pos]
                            pos = 0
                    need = count - (len(pending) - pos)
                    chunk = sock.recv(max(1 << 16, need))
                    if not chunk:
                        return False
                    pending.extend(chunk)
                return True

            def take(count, mv=None):
                """The next count bytes as a writable memoryview (into mv if given): what is already buffered,
                then recv_into the rest."""
                nonlocal pos
                mv = memoryview(bytearray(count)) if mv is None else mv
                have = min(len(pending) - pos, count)
                with memoryview(pending) as buffered:
                    mv[:have] = buffered[pos:pos + have]
                pos += have
                if pos == len(pending):
                    pending.clear()
                    pos = 0
                while have < count:
                    n = sock.recv_into(mv[have:])
                    if not n:
                        return None
                    have += n
                return mv

            while True:
                if pos == len(pending):
                    pending.clear()
                    pos = 0
                    chunk = sock.recv(1 << 16)
                    if not chunk:
                        break
                    pending += chunk
                if pending[pos] == BULK_MAGIC:
                    if not ensure(BULK_REQ_STRUCT.size):
                        break
                    _, flags, key_len, iv_len, aad_len, data_len = BULK_REQ_STRUCT.unpack_from(pending, pos)
                    pos += BULK_REQ_STRUCT.size
                    if (flags not in (0, 1) or key_len > 64 or iv_len > 64
                            or aad_len > MAX_DATA_BYTES or data_len > MAX_MESSAGE):
                        send(BULK_RESP_STRUCT.pack(BULK_ERR_LEN, 0))
                        break
                    tag_len = 16 if flags == 1 else 0
                    head = take(key_len + iv_len + tag_len)
                    if head is None:
                        break
                    key, iv, tag_ref = head[:key_len], head[key_len:key_len + iv_len], head[key_len + iv_len:]
                    flush()
                    sock.settimeout(5)  # the IP lock is held while receiving and sending: a stalled client must not keep it
                    try:
                        done = session.answer_bulk_in_place(flags, key, iv, tag_ref, aad_len, data_len,
                                                            lambda view: take(len(view), view) is not None, sock.sendall)
                    except OSError:
                        break
                    finally:
                        sock.settimeout(None)
                    if done is False:
                        break
                    if done is None:
                        body = take(aad_len + data_len)
                        if body is None:
                            break
                        for part in session.answer_bulk(flags, key, iv, tag_ref, body[:aad_len], body[aad_len:]):
                            send(part)
                    continue

                if not ensure(2):
                    break
                replies = []
                eof = False
                while len(pending) - pos >= 2 and pending[pos] != BULK_MAGIC:
                    length = pending[pos + 1]
                    if len(pending) - pos < 2 + length:
                        if not replies:
                            if not ensure(2 + length):
                                eof = True
                                break
                        else:
                            break
                    cmd = pending[pos]
                    payload = bytes(pending[pos + 2:pos + 2 + length])
                    pos += 2 + length
                    replies += [build_packet(c, d) for c, d in session.answer(cmd, payload)]
                if replies:
                    send(b"".join(replies))
                if eof:
                    break
            if session.messages:
                rate = session.bytes / session.busy_s / 1e6 if session.busy_s else 0
                print(f"[{engine.name}] {self.client_address[0]}: {session.messages} message, {session.bytes} B, "
                      f"engine {session.busy_s * 1e3:.2f} ms, {rate:.2f} MB/s", flush=True)
                if any(session.split):
                    print(f"[{engine.name}] zero-copy ms: " + ", ".join(
                        f"{n} {t * 1e3:.2f}" for n, t in zip(("recv", "engine", "send", "wipe"), session.split)), flush=True)
    return Handler


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--no-ip", action="store_true", help="Serve only the software model (no bitstream loaded)")
    parser.add_argument("--window", choices=("dma", "fdma", "led", "dma-mc", "fdma-mc"), default="dma",
                        help="dma: CPU through the DMA window (aes_soc_dma*, aes_soc_fdma); "
                             "fdma: the fabric DMA engine (aes_soc_fdma only); led: aes_soc_led; "
                             "fdma-mc: same, messages >= 60 KiB on 4 cores; dma-mc: >= 64 KiB on 2 cores")
    parser.add_argument("--zero-copy", choices=("on", "off"), default="off",
                        help="fdma: on = receive into and send from the DMA buffer (not faster, holds the IP lock longer); off = the copying path")
    parser.add_argument("--spread", action="store_true",
                        help="Spread a connection over cores: a sender thread per connection, and the IP wait sleeps "
                             "instead of spinning (FDMA_WAIT=sleep unless set)")
    parser.add_argument("--port-offset", type=int, default=0,
                        help="Add this to every port, to run a second server beside the first (e.g. 10: 5010-5012)")
    args = parser.parse_args()
    if args.spread:
        os.environ.setdefault("FDMA_WAIT", "sleep")  # read by aes_ip_fdma*.c when it maps the buffer
    engines = [(SwEngine(), PORT_SW)]
    if not args.no_ip:
        engines.insert(0, (IpEngine(args.window, args.zero_copy == "on"), PORT_IP))
    servers = [("trng", PORT_TRNG, TrngHandler)] + [(e.name, port, handler_for(e, args.spread)) for e, port in engines]
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    for name, port, handler in servers:
        port += args.port_offset
        server = socketserver.ThreadingTCPServer(("0.0.0.0", port), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        print(f"[{name}] listening on port {port}", flush=True)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
