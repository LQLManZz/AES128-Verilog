"""The showcase message: a 16-byte header that travels as AAD, sealed with AES-128-GCM."""

import struct
from dataclasses import dataclass
from typing import List, Optional, Tuple

from .. import framing, gcm_model
from ..protocol import CMD_LOAD_KEY, CMD_START_DECRYPT, MAX_DATA_BYTES

SC = 0x30
KIND_VIDEO, KIND_READING, KIND_COMMAND, KIND_FIRMWARE, KIND_SEGMENT, KIND_VOICE = 1, 2, 3, 4, 5, 6
CAMERA, METER, HEADEND, VENDOR = b"CAM-0001", b"MTR-0001", b"HES-0001", b"VND-0001"
RECORDER, PHONE = b"SDC-0001", b"PHN-0001"  # Own device codes: the IVs never meet another scene's
MAX_PAYLOAD = MAX_DATA_BYTES
HEADER_BYTES = 16


@dataclass(frozen=True)
class Header:
    """SC, device, counter, real length and kind. The IV is the device then the counter."""
    device: bytes
    counter: int
    length: int
    kind: int
    sc: int = SC

    def __post_init__(self):
        if len(self.device) != 8:
            raise ValueError(f"Device code must be 8 bytes, got {len(self.device)}")
        if not 0 <= self.counter < 1 << 32:
            raise ValueError(f"Counter must fit 32 bits, got {self.counter}")
        if not 0 <= self.length <= MAX_PAYLOAD:
            raise ValueError(f"Length must be 0..{MAX_PAYLOAD}, got {self.length}")

    def pack(self) -> bytes:
        return struct.pack(">B8sIHB", self.sc, self.device, self.counter, self.length, self.kind)

    @classmethod
    def unpack(cls, aad: bytes) -> "Header":
        if len(aad) != HEADER_BYTES:
            raise ValueError(f"Header must be {HEADER_BYTES} bytes, got {len(aad)}")
        sc, device, counter, length, kind = struct.unpack(">B8sIHB", aad)
        return cls(device, counter, length, kind, sc)

    @property
    def iv(self) -> bytes:
        return self.device + self.counter.to_bytes(4, "big")


@dataclass(frozen=True)
class FirmwareInfo:
    """The second AAD block of a firmware chunk: four 32-bit big-endian fields."""
    model: int
    version: int
    index: int
    total: int

    def pack(self) -> bytes:
        return struct.pack(">4I", self.model, self.version, self.index, self.total)

    @classmethod
    def unpack(cls, block: bytes) -> "FirmwareInfo":
        return cls(*struct.unpack(">4I", block))


@dataclass(frozen=True)
class SegmentInfo:
    """The second AAD block of a recorded chunk: segment number, chunk index, chunk total, Unix time."""
    segment: int
    index: int
    total: int
    time: int

    def pack(self) -> bytes:
        return struct.pack(">4I", self.segment, self.index, self.total, self.time)

    @classmethod
    def unpack(cls, block: bytes) -> "SegmentInfo":
        return cls(*struct.unpack(">4I", block))


@dataclass(frozen=True)
class Sealed:
    header: Header
    ciphertext: bytes
    tag: bytes
    extra_aad: bytes = b""

    @property
    def aad(self) -> bytes:
        return self.header.pack() + self.extra_aad

    def to_bytes(self) -> bytes:
        """Header, extra AAD, padded ciphertext, tag: how a record sits in a file."""
        return self.aad + self.ciphertext + self.tag


def read_records(data: bytes, extra_aad_bytes: int) -> List[Sealed]:
    """Splits a file of to_bytes() records. ValueError when a record is cut short or a header is malformed."""
    records, at = [], 0
    while at < len(data):
        header = Header.unpack(data[at:at + HEADER_BYTES])
        body = header.length + -header.length % framing.BLOCK_BYTES
        end = at + HEADER_BYTES + extra_aad_bytes + body + framing.BLOCK_BYTES
        if end > len(data):
            raise ValueError(f"Record at byte {at} is cut short")
        extra = data[at + HEADER_BYTES:at + HEADER_BYTES + extra_aad_bytes]
        cipher_at = at + HEADER_BYTES + extra_aad_bytes
        records.append(Sealed(header, data[cipher_at:cipher_at + body], data[cipher_at + body:end], extra))
        at = end
    return records


def unpad(header: Header, plain: bytes) -> bytes:
    """Cuts the zero padding back to the real length."""
    if len(plain) < header.length or any(plain[header.length:]):
        raise ValueError("Padding is not zero or the length is wrong")
    return plain[:header.length]


def _check(header: Header, payload: bytes) -> None:
    if header.length != len(payload):
        raise ValueError(f"Header says {header.length} bytes, payload has {len(payload)}")
    if not 1 <= len(payload) <= MAX_PAYLOAD:
        raise ValueError(f"Payload must be 1..{MAX_PAYLOAD} bytes, got {len(payload)}")


def seal_soft(key: bytes, header: Header, payload: bytes, extra_aad: bytes = b"") -> Sealed:
    """Seals with the standard library."""
    _check(header, payload)
    ciphertext, tag = gcm_model.run_message(key, header.iv, header.pack() + extra_aad,
                                            framing.zero_pad(payload))
    return Sealed(header, ciphertext, tag, extra_aad)


def open_soft(key: bytes, sealed: Sealed) -> Optional[bytes]:
    """Opens with the standard library. None when the tag is wrong."""
    plain = gcm_model.open_message(key, sealed.header.iv, sealed.aad, sealed.ciphertext, sealed.tag)
    return None if plain is None else unpad(sealed.header, plain)


def seal_ip(channel, key: bytes, header: Header, payload: bytes, extra_aad: bytes = b"") -> Sealed:
    """Seals through the IP: one exchange."""
    _check(header, payload)
    packets = framing.build_tx(payload, key, header.iv, header.pack() + extra_aad)
    reply, = framing.split_rx(channel.exchange(packets, "seal").responses)
    return Sealed(header, reply.data, reply.tag, extra_aad)


def _measure(sizes: Optional[dict], packets, exchange) -> None:
    """Bytes each way on the link and the time of the exchange, for the run log."""
    if sizes is not None:
        sizes.update(tx=framing.wire_bytes(packets), rx=framing.wire_bytes(exchange.responses),
                     link_s=exchange.elapsed_s)


def seal_ip_many(channel, key: bytes, items: List[Tuple[Header, bytes, bytes]], on_chunk=None,
                 sizes: Optional[dict] = None) -> List[Sealed]:
    """Seals every (header, payload, extra AAD) through the IP in one exchange. `sizes` gets tx, rx, link_s."""
    if not items:
        return []
    packets = [(CMD_LOAD_KEY, key)]
    for header, payload, extra_aad in items:
        _check(header, payload)
        packets += framing.build_tx(payload, key, header.iv, header.pack() + extra_aad)[1:]  # One key for all
    exchange = channel.exchange(packets, "seal", on_chunk)
    _measure(sizes, packets, exchange)
    replies = framing.split_rx(exchange.responses)
    if len(replies) != len(items):
        raise ValueError(f"Expected {len(items)} replies, got {len(replies)}")
    return [Sealed(header, reply.data, reply.tag, extra_aad) for (header, _, extra_aad), reply in zip(items, replies)]


def open_ip_many(channel, key: bytes, sealed: List[Sealed], on_chunk=None,
                 sizes: Optional[dict] = None) -> List[Optional[bytes]]:
    """Opens every message through the IP in one exchange. None where the IP says VERIFY_FAIL."""
    if not sealed:
        return []
    messages = [framing.Message(s.header.iv, s.aad, s.ciphertext, CMD_START_DECRYPT, s.tag) for s in sealed]
    packets = framing.build_decrypt_tx(key, messages, [s.ciphertext for s in sealed], [s.tag for s in sealed])
    exchange = channel.exchange(packets, "open", on_chunk)
    _measure(sizes, packets, exchange)
    replies = framing.split_rx(exchange.responses)
    if len(replies) != len(sealed):
        raise ValueError(f"Expected {len(sealed)} replies, got {len(replies)}")
    return [unpad(s.header, r.data) if r.verified else None for s, r in zip(sealed, replies)]


def open_ip(channel, key: bytes, sealed: Sealed) -> Optional[bytes]:
    return open_ip_many(channel, key, [sealed])[0]
