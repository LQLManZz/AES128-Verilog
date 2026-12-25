"""soc, socsw: one GCM message over several packets. The FPGA links must keep every byte as before."""

import hashlib

import pytest

from host import framing, gcm_model, links
from host.protocol import (
    CMD_LOAD_PLAINTEXT, MAX_DATA_BYTES, MAX_LAN_BLOCKS, RESP_CIPHERTEXT, RESP_ERR_LEN, build_packet,
)

KEY, IV = bytes(range(16)), bytes(range(100, 112))
# sha256 of the same streams made by the framing and model before LAN messages (git HEAD b5112de)
FPGA_STREAMS_DIGEST = "6f9c846f1563aeb40100b1add286bd868f9f50615cba949a4a9f644876374cf4"


def wire(packets):
    return b"".join(build_packet(cmd, payload) for cmd, payload in packets)


def test_fpga_streams_are_byte_for_byte_unchanged():
    digest = hashlib.sha256()
    for size, aad, blocks in ((1, b"", 15), (240, bytes(16), 15), (1000, bytes(32), 15), (4097, b"", 7),
                              (65536, bytes(240), 15)):
        data = bytes((i * 7) & 255 for i in range(size))
        tx = framing.build_tx(data, KEY, IV, aad, blocks)
        rx = gcm_model.simulate(tx)
        replies = framing.split_rx(rx)
        _, messages = framing.split_tx(tx)
        dec = framing.build_decrypt_tx(KEY, messages, [r.data for r in replies], [r.tag for r in replies])
        for part in (tx, rx, dec, gcm_model.simulate(dec), framing.flip_ciphertext(rx, len(replies) - 1)):
            digest.update(wire(part))
        digest.update(repr(links.reply_bytes(tx)).encode())
    assert digest.hexdigest() == FPGA_STREAMS_DIGEST


def test_fpga_links_still_refuse_more_than_15_blocks():
    with pytest.raises(ValueError, match="1..15"):
        framing.build_tx(bytes(16), KEY, IV, chunk_blocks=16)


@pytest.mark.parametrize("blocks", [256, 1024, MAX_LAN_BLOCKS])
def test_lan_message_spans_packets_and_round_trips(blocks):
    data = bytes((i * 13) & 255 for i in range(100_000))
    tx = framing.build_tx(data, KEY, IV, bytes(32), blocks, lan=True)
    assert all(len(payload) <= MAX_DATA_BYTES for _, payload in tx)
    _, messages = framing.split_tx(tx)
    assert len(messages) == framing.chunk_count(len(data), blocks)
    assert len({m.iv for m in messages}) == len(messages)  # one IV per chunk under the key
    assert all(len(m.data) <= blocks * 16 for m in messages)
    rx = gcm_model.simulate(tx)
    replies = framing.split_rx(rx)
    assert [r.tag for r in replies] == [gcm_model.run_message(KEY, m.iv, m.aad, m.data)[1] for m in messages]
    dec = framing.build_decrypt_tx(KEY, messages, [r.data for r in replies], [r.tag for r in replies])
    plain = framing.split_rx(gcm_model.simulate(dec))
    framing.check_replies([r.tag for r in replies], plain)
    assert b"".join(r.data for r in plain)[:len(data)] == data
    # read_reply takes the several CIPHERTEXT packets of one message
    queue = list(rx)
    got = links.read_replies(lambda: queue.pop(0), tx)
    assert got == rx and not queue


def test_lan_tamper_flips_the_right_chunk():
    tx = framing.build_tx(bytes(5000), KEY, IV, b"", 64, lan=True)
    _, messages = framing.split_tx(tx)
    replies = framing.split_rx(gcm_model.simulate(tx))
    tampered = framing.split_rx(framing.flip_ciphertext(gcm_model.simulate(tx), 1))
    assert [r.data == t.data for r, t in zip(replies, tampered)] == [True, False, True, True, True]
    dec = framing.build_decrypt_tx(KEY, messages, [r.data for r in tampered], [r.tag for r in replies])
    with pytest.raises(framing.TagMismatch, match="1"):
        framing.check_replies([r.tag for r in replies], framing.split_rx(gcm_model.simulate(dec)))


def test_lan_iv_counter_overflow_is_refused():
    with pytest.raises(ValueError, match="overflow"):
        framing.build_tx(bytes(16 * 3), KEY, IV[:8] + b"\xff\xff\xff\xff", b"", 1, lan=True)


def test_soc_server_refuses_a_message_over_its_limit():
    from test_soc_server import load_server
    session = load_server().Session(engine=None)
    piece = bytes(MAX_DATA_BYTES)
    answers = [session.answer(CMD_LOAD_PLAINTEXT, piece) for _ in range(MAX_LAN_BLOCKS * 16 // MAX_DATA_BYTES + 1)]
    assert answers[-1] == [(RESP_ERR_LEN, bytes([CMD_LOAD_PLAINTEXT]))]
    assert len(session.data) < MAX_LAN_BLOCKS * 16
