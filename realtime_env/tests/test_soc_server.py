"""kit/soc_server with its OpenSSL golden model, reached through the soc link, answers as gcm_model does."""

import argparse
import ctypes.util
import importlib.util
import socketserver
import threading
from pathlib import Path

import pytest

from host import cli, console, framing, gcm_model, links, soc_link
from host.soc_link import SocLink

SERVER = Path(__file__).resolve().parents[1] / "kit" / "soc_server" / "soc_server.py"
needs_libcrypto = pytest.mark.skipif(not ctypes.util.find_library("crypto"), reason="needs libcrypto")


def load_server():
    spec = importlib.util.spec_from_file_location("soc_server", SERVER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def server_port():
    module = load_server()
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), module.handler_for(module.SwEngine()))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_address[1]
    server.shutdown()


@needs_libcrypto
@pytest.mark.parametrize("key_bytes", [16, 32])
def test_golden_model_matches_gcm_model_through_the_link(server_port, key_bytes):
    key, iv = bytes(range(key_bytes)), bytes(range(12))
    encrypt = framing.build_tx(b"raw text " * 300, key, iv, bytes(32))
    client = SocLink("127.0.0.1", server_port)
    try:
        replies = links.stream(client, encrypt)
        assert replies == gcm_model.simulate(encrypt)
        _, messages = framing.split_tx(encrypt)
        tampered = framing.flip_ciphertext(replies, 2)  # chunk 2 must be refused, the rest pass
        answers = framing.split_rx(tampered)
        decrypt = framing.build_decrypt_tx(key, messages, [a.data for a in answers], [a.tag for a in answers])
        assert links.stream(client, decrypt) == gcm_model.simulate(decrypt)
    finally:
        client.close()


def test_trng_key_and_iv_come_from_the_kit(tmp_path, monkeypatch):
    module = load_server()
    source = tmp_path / "hwrng"
    source.write_bytes(bytes(range(64)))
    monkeypatch.setattr(module.TrngHandler, "source", str(source))
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), module.TrngHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(soc_link, "TRNG_PORT", server.server_address[1])
    try:
        report = console.Report()
        args = argparse.Namespace(link="soc", soc_host="127.0.0.1", key=None, iv=None, aad="")
        secrets = cli.read_secrets(args, report)
        assert (secrets.key, secrets.iv) == (bytes(range(16)), bytes(range(16, 28)))
        with pytest.raises(ValueError, match="TRNG"):
            cli.read_secrets(argparse.Namespace(link="socsw", soc_host="127.0.0.1", key="00" * 16, iv=None, aad=""), report)
        # Explicit key + IV overrides TRNG cleanly (for fixed raw/testcase verification on the kit)
        custom = cli.read_secrets(
            argparse.Namespace(link="soc", soc_host="127.0.0.1", key="11" * 16, iv="22" * 12, aad="33" * 16), report
        )
        assert (custom.key, custom.iv, custom.aad) == (bytes([0x11]) * 16, bytes([0x22]) * 12, bytes([0x33]) * 16)
    finally:
        server.shutdown()


def test_trng_mono_keeps_the_key_and_reads_a_new_iv(monkeypatch):
    reads = []

    def fake_trng(host, count):
        reads.append(count)
        return bytes([len(reads)]) * count

    monkeypatch.setattr(soc_link, "trng", fake_trng)
    report = console.Report()
    fresh = argparse.Namespace(link="soc", soc_host="kit", key=None, iv=None, aad="")
    first, second = cli.read_secrets(fresh, report), cli.read_secrets(fresh, report)
    assert first.key != second.key and first.iv != second.iv  # --no-mono: key and IV new every run
    kept = argparse.Namespace(link="socsw", soc_host="kit", key=None, iv=None, aad="",
                              trng_key="ab" * 16, trng_key_note="vòng 1")
    third, fourth = cli.read_secrets(kept, report), cli.read_secrets(kept, report)
    assert third.key == fourth.key == bytes([0xAB]) * 16 and third.iv != fourth.iv
    assert reads == [28, 28, 12, 12]
    with pytest.raises(ValueError, match="trng-key"):
        cli.read_secrets(argparse.Namespace(link="uart12m", key="00" * 16, iv="00" * 12, aad="", trng_key="ab" * 16), report)


class FakeGcmEngine:
    """Pure-Python AES-GCM engine matching IpEngine/SwEngine API so bulk tests run even without libcrypto."""

    name = "fake"

    def __init__(self, aes128_only: bool = False):
        self._aes128_only = aes128_only

    def run(self, key, iv, aad, data, decrypt, tag_ref):
        if self._aes128_only and len(key) != 16:
            raise ValueError("the IP is AES-128 only")
        output, tag = gcm_model.run_message(key, iv, aad, data, decrypt)
        verified = True if not decrypt else (tag == tag_ref)
        return output, tag, verified


class FakeInPlaceEngine(FakeGcmEngine):
    """FakeGcmEngine with IpEngine's zero-copy API: the replies must be byte-identical to the copying path."""

    def run_in_place(self, key, iv, aad_len, data_len, decrypt, tag_ref, fill, reply, split):
        dma = memoryview(bytearray(aad_len + data_len))
        if not fill(dma):
            return False
        output, tag, ok = self.run(key, iv, bytes(dma[:aad_len]), bytes(dma[aad_len:]), decrypt, tag_ref)
        reply(tag_ref if decrypt and ok else tag, memoryview(output), ok)
        return True


@pytest.fixture(params=[(FakeGcmEngine, False), (FakeInPlaceEngine, False), (FakeGcmEngine, True), (FakeInPlaceEngine, True)],
                ids=["copy", "zero-copy", "copy-spread", "zero-copy-spread"])
def fake_server_port(request):
    module = load_server()
    engine, spread = request.param
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), module.handler_for(engine(), spread))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_address[1]
    server.shutdown()


@pytest.mark.parametrize("key_bytes", [16, 32])
def test_bulk_encrypt_decrypt_and_tamper_match_gcm_model(fake_server_port, key_bytes):
    key, iv = bytes(range(key_bytes)), bytes(range(12))
    data = bytes((i * 31) & 255 for i in range(150_000))  # 3 chunks at 64 KiB
    encrypt = framing.build_tx(data, key, iv, bytes(32), chunk_blocks=4096, lan=True)
    client = SocLink("127.0.0.1", fake_server_port)
    try:
        seen = []
        replies = soc_link.exchange_bulk(client, encrypt, on_chunk=seen.append)
        assert seen == [1, 2, 3]
        assert replies == gcm_model.simulate(encrypt)

        _, messages = framing.split_tx(encrypt)
        tampered = framing.flip_ciphertext(replies, 1)  # chunk 1 must be refused, 0 and 2 pass
        answers = framing.split_rx(tampered)
        decrypt = framing.build_decrypt_tx(key, messages, [a.data for a in answers], [a.tag for a in answers])
        dec_seen = []
        dec_replies = soc_link.exchange_bulk(client, decrypt, on_chunk=dec_seen.append)
        assert dec_seen == [1, 2, 3]
        assert dec_replies == gcm_model.simulate(decrypt)
    finally:
        client.close()


def test_bulk_and_legacy_coexist_on_same_connection(fake_server_port):
    key, iv = bytes(range(16)), bytes(range(12))
    pkt_legacy = framing.build_tx(b"legacy path test " * 40, key, iv, bytes(16))
    pkt_bulk = framing.build_tx(b"bulk path test!! " * 40, key, framing.advance_iv(iv, 10), bytes(16))
    client = SocLink("127.0.0.1", fake_server_port)
    try:
        assert links.stream(client, pkt_legacy) == gcm_model.simulate(pkt_legacy)
        assert soc_link.exchange_bulk(client, pkt_bulk) == gcm_model.simulate(pkt_bulk)
        assert links.stream(client, pkt_legacy) == gcm_model.simulate(pkt_legacy)
    finally:
        client.close()


def test_bulk_rejects_aes256_on_aes128_only_engine_and_oversized_frame():
    import socket
    from host.protocol import BULK_ERR_LEN, BULK_MAGIC, BULK_REQ_STRUCT, BULK_RESP_STRUCT, MAX_LAN_BLOCKS

    module = load_server()
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), module.handler_for(FakeGcmEngine(aes128_only=True)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    try:
        # 32-byte key against AES-128-only engine raises ERR_LEN_MISMATCH
        client = SocLink("127.0.0.1", port)
        try:
            tx256 = framing.build_tx(bytes(32), bytes(32), bytes(12))
            with pytest.raises(ValueError, match="ERR_LEN_MISMATCH"):
                soc_link.exchange_bulk(client, tx256)
            # Connection stays usable after in-bounds ERR_LEN
            tx128 = framing.build_tx(bytes(32), bytes(16), bytes(12))
            assert soc_link.exchange_bulk(client, tx128) == gcm_model.simulate(tx128)
        finally:
            client.close()

        # Oversized data_len (> MAX_MESSAGE) returns BULK_ERR_LEN immediately without buffering
        with socket.create_connection(("127.0.0.1", port), timeout=2.0) as raw:
            raw.sendall(BULK_REQ_STRUCT.pack(BULK_MAGIC, 0, 16, 12, 0, MAX_LAN_BLOCKS * 16 + 16))
            hdr = raw.recv(BULK_RESP_STRUCT.size)
            status, out_len = BULK_RESP_STRUCT.unpack(hdr)
            assert (status, out_len) == (BULK_ERR_LEN, 0)
    finally:
        server.shutdown()


def test_bulk_multi_megabyte_pipelined_loopback(fake_server_port):
    key, iv = bytes(range(16)), bytes(range(12))
    payload = bytes((i * 17) & 255 for i in range(2 * 1024 * 1024))  # 2 MiB = 32 x 64 KiB chunks
    tx = framing.build_tx(payload, key, iv, b"", chunk_blocks=4096, lan=True)
    client = SocLink("127.0.0.1", fake_server_port, timeout=10.0)
    try:
        rx = soc_link.exchange_bulk(client, tx)
        _, messages = framing.split_tx(tx)
        enc = framing.split_rx(rx)
        assert len(enc) == 32
        dec_tx = framing.build_decrypt_tx(key, messages, [r.data for r in enc], [r.tag for r in enc])
        dec_rx = soc_link.exchange_bulk(client, dec_tx)
        dec = framing.split_rx(dec_rx)
        framing.check_replies([r.tag for r in enc], dec)
        assert b"".join(r.data for r in dec) == payload
    finally:
        client.close()


def test_open_channel_soc_uses_bulk_and_default_64k_chunks(fake_server_port, monkeypatch):
    from host.protocol import MAX_LAN_BLOCKS

    assert cli.LAN_CHUNK_BLOCKS == MAX_LAN_BLOCKS
    preset = links.Preset("SoC test", "tcp", tcp_port=fake_server_port)
    monkeypatch.setitem(links.LINKS, "soc", preset)
    calls = []
    real_bulk = soc_link.exchange_bulk

    def spy_bulk(client, packets, on_chunk=None, window=links.BURST_MESSAGES):
        calls.append(len(packets))
        return real_bulk(client, packets, on_chunk, window)

    monkeypatch.setattr(soc_link, "exchange_bulk", spy_bulk)
    channel = links.open_channel("soc", None, links.Options(soc_host="127.0.0.1"), bytes(16))
    try:
        tx = framing.build_tx(bytes(65536), bytes(16), bytes(12), chunk_blocks=4096, lan=True)
        res = channel.exchange(tx)
        assert len(calls) == 1
        assert res.responses == gcm_model.simulate(tx)
    finally:
        channel.close()


@needs_libcrypto
def test_bulk_with_openssl_sw_engine(server_port):
    key, iv = bytes(range(16)), bytes(range(12))
    tx = framing.build_tx(b"openssl bulk check " * 5000, key, iv, bytes(16), chunk_blocks=4096, lan=True)
    client = SocLink("127.0.0.1", server_port)
    try:
        assert soc_link.exchange_bulk(client, tx) == gcm_model.simulate(tx)
    finally:
        client.close()
