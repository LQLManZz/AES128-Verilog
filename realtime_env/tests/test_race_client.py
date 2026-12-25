import contextlib
import os
import socket
import struct
import threading
import time

import pytest
from Crypto.Cipher import AES

cv2 = pytest.importorskip("cv2")
import numpy as np  # noqa: E402

from host.showcase import race_client  # noqa: E402


def _recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise EOFError("closed")
        buf += chunk
    return bytes(buf)


@contextlib.contextmanager
def mock_race_server(*, corrupt_seq=None, delay_s=0.0, chunk_us_by_mode=None, status=0):
    """Loopback TCP server implementing the exact 48B header + chunk+36B + 24B trailer RACE protocol."""
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", 0))
    srv.listen(4)
    port = srv.getsockname()[1]
    stop = threading.Event()

    def handle(conn: socket.socket):
        try:
            hdr = _recv_exact(conn, 48)
            magic, mode, chunk_bytes, num_chunks, flags, key, iv = struct.unpack("<4sIIII16s12s", hdr)
            assert magic == b"RACE"
            oneway = bool(flags & race_client.FLAG_ONEWAY)
            cpu = (88.0, 96.0, 98.0, 99.0) if mode == 1 else (3.0, 22.0, 20.0, 100.0)
            us = (chunk_us_by_mode or {1: 13500, 2: 2800}).get(mode, 3000)
            t0 = time.perf_counter()
            for seq in range(num_chunks):
                pt = _recv_exact(conn, chunk_bytes)
                if delay_s:
                    time.sleep(delay_s)
                c = AES.new(key, AES.MODE_GCM, nonce=race_client.make_iv(iv, seq))
                ct, tag = c.encrypt_and_digest(pt)
                if corrupt_seq is not None and seq == corrupt_seq:
                    tag = bytes([tag[0] ^ 1]) + tag[1:]
                meta = struct.pack("<I4f", us, *cpu)
                conn.sendall((tag + meta) if oneway else (ct + tag + meta))
            elapsed = max(time.perf_counter() - t0, 1e-4)
            conn.sendall(struct.pack("<If4f", status, elapsed, *cpu))
        except (OSError, EOFError):
            pass
        finally:
            conn.close()

    def loop():
        srv.settimeout(0.1)
        while not stop.is_set():
            try:
                conn, _ = srv.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(target=handle, args=(conn,), daemon=True).start()

    th = threading.Thread(target=loop, daemon=True)
    th.start()
    try:
        yield port
    finally:
        stop.set()
        srv.close()
        th.join(timeout=1.0)


def test_load_payload_pads_odd_file_and_preserves_original_length(tmp_path):
    p = tmp_path / "odd.bin"
    raw = os.urandom(65536 * 2 + 137)
    p.write_bytes(raw)
    pl = race_client.load_race_payload(p, size_mib=256)
    assert len(pl.raw) == len(raw)
    assert len(pl.padded) == 65536 * 3
    assert pl.num_chunks == 3
    assert pl.is_image is False
    assert pl.orig_bgr is None


def test_load_default_synthetic_payload_has_bright_sample_image():
    pl = race_client.load_race_payload(None, size_mib=1)
    assert pl.num_chunks == 16
    assert len(pl.padded) == 1024 * 1024
    assert pl.is_image is True
    assert pl.orig_bgr is not None and pl.orig_bgr.ndim == 3


def test_run_stage_verifies_all_tags_and_decrypts_exact_bytes(tmp_path):
    img_path = tmp_path / "bright.png"
    arr = np.full((128, 160, 3), (200, 140, 40), dtype=np.uint8)
    cv2.imwrite(str(img_path), arr)
    pl = race_client.load_race_payload(img_path, size_mib=256)
    seen_progress = []
    with mock_race_server() as port:
        res = race_client.run_stage(
            "127.0.0.1", port, None, race_client.MODE_IP, pl,
            bytes(16), bytes(12), threading.Event(), seen_progress.append,
            capture_proof=True,
        )
    assert res.tag_pass == pl.num_chunks and res.tag_fail == 0
    assert res.byte_errors == 0
    assert res.p95_ms == pytest.approx(2.8, rel=0.05)
    assert res.decrypted_bgr is not None and res.decrypted_bgr.shape == arr.shape
    assert np.array_equal(res.decrypted_bgr, arr)
    assert len(res.cipher_sample) >= 16
    assert seen_progress


def test_run_stage_counts_tampered_tag_as_fail(tmp_path):
    p = tmp_path / "data.bin"
    p.write_bytes(os.urandom(65536 * 3))
    pl = race_client.load_race_payload(p, size_mib=256)
    with mock_race_server(corrupt_seq=1) as port:
        res = race_client.run_stage(
            "127.0.0.1", port, None, race_client.MODE_IP, pl,
            bytes(16), bytes(12), threading.Event(), lambda _: None,
            capture_proof=True,
        )
    assert res.tag_pass == 2 and res.tag_fail == 1


def test_run_stage_aborts_cleanly_on_stop_event(tmp_path):
    p = tmp_path / "slow.bin"
    p.write_bytes(os.urandom(65536 * 8))
    pl = race_client.load_race_payload(p, size_mib=256)
    stop = threading.Event()
    with mock_race_server(delay_s=0.04) as port:
        def cancel_soon(prog):
            if prog.done_chunks >= 1:
                stop.set()
        with pytest.raises(race_client.RaceAborted):
            race_client.run_stage(
                "127.0.0.1", port, None, race_client.MODE_SW4, pl,
                bytes(16), bytes(12), stop, cancel_soon,
            )


def test_percentile_95_calculation():
    samples = [1000] * 95 + [14000] * 5
    assert race_client.percentile_95(samples) == pytest.approx(14.0, rel=0.05)
    assert race_client.percentile_95([]) == 0.0


def test_run_stage_times_out_on_stalled_server(tmp_path):
    p = tmp_path / "stall.bin"
    p.write_bytes(os.urandom(65536))
    pl = race_client.load_race_payload(p)
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    port = srv.getsockname()[1]
    accepted = []

    def accept_and_hang():
        try:
            conn, _ = srv.accept()
            accepted.append(conn)
            time.sleep(2.0)
        except OSError:
            pass

    th = threading.Thread(target=accept_and_hang, daemon=True)
    th.start()
    try:
        t0 = time.perf_counter()
        with pytest.raises(TimeoutError):
            race_client.run_stage(
                "127.0.0.1", port, None, race_client.MODE_IP, pl,
                bytes(16), bytes(12), threading.Event(), lambda _: None,
                idle_timeout_s=0.35,
            )
        assert time.perf_counter() - t0 < 1.5
    finally:
        for c in accepted:
            c.close()
        srv.close()
        th.join(timeout=1.0)


def test_run_stage_reports_server_rejection_status_trailer(tmp_path):
    p = tmp_path / "rej.bin"
    p.write_bytes(os.urandom(65536))
    pl = race_client.load_race_payload(p)
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    port = srv.getsockname()[1]

    def reject():
        conn, _ = srv.accept()
        try:
            _recv_exact(conn, 48)
            conn.sendall(struct.pack("<If4f", 2, 0.0, 0.0, 0.0, 0.0, 0.0))
            conn.shutdown(socket.SHUT_WR)
            time.sleep(0.05)
        finally:
            conn.close()

    th = threading.Thread(target=reject, daemon=True)
    th.start()
    try:
        with pytest.raises(RuntimeError, match="status=2"):
            race_client.run_stage(
                "127.0.0.1", port, None, race_client.MODE_IP, pl,
                bytes(16), bytes(12), threading.Event(), lambda _: None,
            )
    finally:
        srv.close()
        th.join(timeout=1.0)


def test_load_payload_shares_single_backing_buffer(tmp_path):
    p = tmp_path / "odd2.bin"
    raw = os.urandom(65536 + 77)
    p.write_bytes(raw)
    pl = race_client.load_race_payload(p)
    assert isinstance(pl.raw, memoryview) and pl.raw.obj is pl.padded.obj
    assert bytes(pl.raw) == raw


def test_run_stage_oneway_verifies_tags_and_reports_1way_bandwidth(tmp_path):
    p = tmp_path / "oneway.bin"
    p.write_bytes(os.urandom(65536 * 3))
    pl = race_client.load_race_payload(p)
    with mock_race_server() as port:
        res = race_client.run_stage(
            "127.0.0.1", port, None, race_client.MODE_IP, pl,
            bytes(16), bytes(12), threading.Event(), lambda _: None,
            capture_proof=True, oneway=True,
        )
    assert res.oneway is True
    assert res.tag_pass == 3 and res.tag_fail == 0 and res.byte_errors == 0
    assert res.cipher_sample == b"" and res.decrypted_bgr is None
    assert res.bw_2way_mbps == pytest.approx(res.speed_mbps * 8.0, rel=1e-6)

    with mock_race_server(corrupt_seq=2) as port:
        bad = race_client.run_stage(
            "127.0.0.1", port, None, race_client.MODE_IP, pl,
            bytes(16), bytes(12), threading.Event(), lambda _: None,
            oneway=True,
        )
    assert bad.tag_pass == 2 and bad.tag_fail == 1
