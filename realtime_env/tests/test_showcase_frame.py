import dataclasses

import pytest

from host import links
from host.showcase import frame

KEY = bytes(range(16))


def reading(counter=7, payload=b"123456789"):
    return frame.Header(frame.METER, counter, len(payload), frame.KIND_READING), payload


def test_header_packs_to_16_bytes_and_back():
    header, _ = reading()
    aad = header.pack()
    assert len(aad) == 16 and aad[0] == 0x30 and aad[1:9] == b"MTR-0001"
    assert aad[9:13] == (7).to_bytes(4, "big") and aad[13:15] == (9).to_bytes(2, "big") and aad[15] == 2
    assert frame.Header.unpack(aad) == header


def test_iv_is_the_device_then_the_counter():
    assert frame.Header(frame.METER, 258, 1, frame.KIND_COMMAND).iv == b"MTR-0001" + bytes([0, 0, 1, 2])


def test_unpad_keeps_the_real_length_and_refuses_dirty_padding():
    header = frame.Header(frame.METER, 1, 3, frame.KIND_READING)
    assert frame.unpad(header, b"abc" + bytes(13)) == b"abc"
    with pytest.raises(ValueError):
        frame.unpad(header, b"abc\x01" + bytes(12))


def test_the_ip_seals_exactly_what_the_standard_library_seals():
    header, payload = reading()
    soft = frame.seal_soft(KEY, header, payload)
    ip = frame.seal_ip(links.ModelChannel(), KEY, header, payload)
    assert (ip.ciphertext, ip.tag) == (soft.ciphertext, soft.tag)
    assert len(soft.ciphertext) == 16 and frame.open_soft(KEY, ip) == payload


def test_the_ip_opens_what_the_standard_library_sealed_and_refuses_one_flipped_bit():
    payload = b"\x01abcd"
    sealed = frame.seal_soft(KEY, frame.Header(frame.HEADEND, 5, len(payload), frame.KIND_COMMAND), payload)
    assert frame.open_ip(links.ModelChannel(), KEY, sealed) == payload
    flipped = dataclasses.replace(sealed, ciphertext=bytes([sealed.ciphertext[0] ^ 1]) + sealed.ciphertext[1:])
    assert frame.open_ip(links.ModelChannel(), KEY, flipped) is None


def test_open_ip_many_answers_every_message_in_one_exchange(monkeypatch):
    channel = links.ModelChannel()
    calls = []
    real = channel.exchange
    monkeypatch.setattr(channel, "exchange",
                        lambda packets, name="", on_chunk=None: calls.append(name) or real(packets, name))
    sealed = [frame.seal_soft(KEY, *reading(counter)) for counter in (1, 2, 3)]
    sealed[1] = dataclasses.replace(sealed[1], tag=bytes(16))
    assert frame.open_ip_many(channel, KEY, sealed) == [b"123456789", None, b"123456789"]
    assert len(calls) == 1


def test_firmware_info_travels_as_a_second_aad_block():
    info = frame.FirmwareInfo(model=1, version=0x010200, index=3, total=10)
    sealed = frame.seal_soft(KEY, frame.Header(frame.VENDOR, 4, 240, frame.KIND_FIRMWARE), bytes(240), info.pack())
    assert len(sealed.aad) == 32 and frame.FirmwareInfo.unpack(sealed.aad[16:]) == info
    assert frame.open_ip(links.ModelChannel(), KEY, sealed) == bytes(240)


def test_payload_longer_than_240_bytes_or_unlike_its_header_is_refused():
    with pytest.raises(ValueError):
        frame.seal_soft(KEY, frame.Header(frame.METER, 1, 240, frame.KIND_READING), bytes(241))
    with pytest.raises(ValueError):
        frame.seal_soft(KEY, frame.Header(frame.METER, 1, 3, frame.KIND_READING), b"abcd")
