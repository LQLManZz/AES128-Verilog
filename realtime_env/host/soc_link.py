"""Talks to kit/soc_server/soc_server.py on the kit's Linux over TCP (Ethernet J3).

Supports both the legacy 240 B packet protocol (`links.stream`) and the 0xB0 bulk binary
framing (`exchange_bulk`) with full-duplex pipelining for full 1 Gbps LAN throughput.
"""

import socket
import threading
from dataclasses import dataclass
from typing import Callable, List, Optional, Tuple

from . import framing, links
from .packet_file import Packet
from .protocol import (
    BLOCK_BYTES, BULK_ERR_LEN, BULK_MAGIC, BULK_OK, BULK_REQ_STRUCT, BULK_RESP_STRUCT, BULK_VERIFY_FAIL,
    BURST_MESSAGES, CMD_ACKS, CMD_LOAD_AAD, CMD_LOAD_IV, CMD_LOAD_KEY, CMD_LOAD_PLAINTEXT, CMD_LOAD_TAG_REF,
    CMD_NAMES, CMD_START_DECRYPT, CMD_START_ENCRYPT, MAX_DATA_BYTES, MAX_LAN_BLOCKS, RESP_AUTH_TAG, RESP_CIPHERTEXT,
    RESP_VERIFY_RESULT, VERIFY_FAIL, VERIFY_PASS,
)

TRNG_PORT = 5002
_MAX_BULK_BYTES = MAX_LAN_BLOCKS * BLOCK_BYTES


class SocLink:
    """Packet stream with the methods of the UART client, plus bulk binary framing."""

    def __init__(self, host: str, port: int, timeout: float = 3.0):
        self.port = f"{host}:{port}"
        self._sock = socket.create_connection((host, port), timeout=timeout)
        self._sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        for opt in (socket.SO_RCVBUF, socket.SO_SNDBUF):
            try:
                self._sock.setsockopt(socket.SOL_SOCKET, opt, 4 << 20)
            except OSError:
                pass
        self._pending = bytearray()
        self._pos = 0

    def send_stream(self, data: bytes) -> None:
        self._sock.sendall(data)

    def _take(self, count: int) -> bytes:
        if count == 0:
            return b""
        avail = len(self._pending) - self._pos
        if avail == 0:
            self._pending.clear()
            self._pos = 0
            if count >= (1 << 14):
                buf = bytearray(count)
                mv = memoryview(buf)
                got = 0
                while got < count:
                    n = self._sock.recv_into(mv[got:])
                    if not n:
                        raise ConnectionError(f"soc_server on {self.port} closed the connection")
                    got += n
                return bytes(buf)
        while avail < count:
            if self._pos >= (1 << 16):
                del self._pending[:self._pos]
                self._pos = 0
            chunk = self._sock.recv(max(1 << 16, count - avail))  # socket.timeout is a TimeoutError
            if not chunk:
                raise ConnectionError(f"soc_server on {self.port} closed the connection")
            self._pending += chunk
            avail = len(self._pending) - self._pos
        end = self._pos + count
        data = bytes(self._pending[self._pos:end])
        if end == len(self._pending):
            self._pending.clear()
            self._pos = 0
        else:
            self._pos = end
        return data

    def receive_packet(self) -> Tuple[int, bytes]:
        cmd, length = self._take(2)
        return cmd, self._take(length)

    def close(self) -> None:
        self._sock.close()


@dataclass
class _BulkMessage:
    acks: List[Packet]
    key: bytes
    iv: bytes
    aad: bytes
    data: bytes
    decrypt: bool
    tag_ref: bytes
    start: int


def _extract_bulk_groups(packets: List[Packet]) -> Optional[List[_BulkMessage]]:
    """Extracts complete GCM messages + their exact legacy ACK sequences, or None if non-standard."""
    groups: List[_BulkMessage] = []
    acks: List[Packet] = []
    key = iv = aad = tag_ref = b""
    data = bytearray()
    for cmd, payload in packets:
        if cmd in CMD_ACKS:
            acks.append((CMD_ACKS[cmd], b""))
            if cmd == CMD_LOAD_KEY:
                key = payload
                aad = tag_ref = b""
                data.clear()
            elif cmd == CMD_LOAD_IV:
                iv = payload
                aad = tag_ref = b""
                data.clear()
            elif cmd == CMD_LOAD_AAD:
                aad = payload
            elif cmd == CMD_LOAD_PLAINTEXT:
                data.extend(payload)
            elif cmd == CMD_LOAD_TAG_REF:
                tag_ref = payload
        elif cmd in (CMD_START_ENCRYPT, CMD_START_DECRYPT):
            decrypt = cmd == CMD_START_DECRYPT
            if (len(key) not in (16, 32) or len(iv) != framing.IV_BYTES
                    or len(aad) > MAX_DATA_BYTES or len(aad) % BLOCK_BYTES
                    or not data or len(data) > _MAX_BULK_BYTES or len(data) % BLOCK_BYTES
                    or (decrypt and len(tag_ref) != 16)):
                return None
            groups.append(_BulkMessage(acks, key, iv, aad, bytes(data), decrypt, tag_ref, cmd))
            acks = []
            aad = tag_ref = b""
            data = bytearray()
        else:
            return None
    if not groups or acks:
        return None
    return groups


def _pack_bulk_request(msg: _BulkMessage, send_key: bool) -> bytes:
    key = msg.key if send_key else b""
    flags = 1 if msg.decrypt else 0
    header = BULK_REQ_STRUCT.pack(BULK_MAGIC, flags, len(key), len(msg.iv), len(msg.aad), len(msg.data))
    parts = [header, key, msg.iv]
    if msg.decrypt:
        parts.append(msg.tag_ref)
    if msg.aad:
        parts.append(msg.aad)
    parts.append(msg.data)
    return b"".join(parts)


def _read_bulk_reply(client: SocLink, msg: _BulkMessage, index: int) -> List[Packet]:
    status, out_len = BULK_RESP_STRUCT.unpack(client._take(BULK_RESP_STRUCT.size))
    if status == BULK_ERR_LEN:
        raise ValueError(f"Chunk {index}, {CMD_NAMES[msg.start]}: ERR_LEN_MISMATCH (0xE1)")
    if status not in (BULK_OK, BULK_VERIFY_FAIL):
        raise ValueError(f"Chunk {index}, {CMD_NAMES[msg.start]}: unexpected bulk status 0x{status:02X}")
    tag = client._take(16)
    replies = list(msg.acks)
    if status == BULK_OK:
        if out_len != len(msg.data):
            raise ValueError(f"Chunk {index}, {CMD_NAMES[msg.start]}: expected {len(msg.data)} B, got {out_len} B")
        out = client._take(out_len)
        replies += [(RESP_CIPHERTEXT, part) for part in framing.packet_pieces(out)]
        replies.append((RESP_AUTH_TAG, tag))
        if msg.decrypt:
            replies.append((RESP_VERIFY_RESULT, VERIFY_PASS))
    else:
        if out_len != 0:
            raise ValueError(f"Chunk {index}, {CMD_NAMES[msg.start]}: unexpected {out_len} B on VERIFY_FAIL")
        replies.append((RESP_AUTH_TAG, tag))
        replies.append((RESP_VERIFY_RESULT, VERIFY_FAIL))
    return replies


def exchange_bulk(client: SocLink, packets: List[Packet], on_chunk: Optional[Callable[[int], None]] = None,
                  window: int = BURST_MESSAGES) -> List[Packet]:
    """Exchanges a packet stream over soc_server's 0xB0 bulk binary framing, returning identical Packet replies.

    Falls back to legacy `links.stream` for malformed/non-standard packet sequences.
    Multi-message streams (window > 1) pipeline TX and RX across two threads to saturate 1 Gbps TCP.
    """
    groups = _extract_bulk_groups(packets)
    if groups is None:
        return links.stream(client, packets, on_chunk, window, links.TCP_RX_BUDGET)

    responses: List[Packet] = []
    if len(groups) == 1 or window == 1:
        sent_key: Optional[bytes] = None
        for index, msg in enumerate(groups):
            client.send_stream(_pack_bulk_request(msg, msg.key != sent_key))
            sent_key = msg.key
            responses += _read_bulk_reply(client, msg, index)
            if on_chunk:
                on_chunk(index + 1)
        return responses

    stop_event = threading.Event()
    tx_error: List[BaseException] = []

    def sender() -> None:
        sent_key: Optional[bytes] = None
        try:
            for msg in groups:
                if stop_event.is_set():
                    break
                client.send_stream(_pack_bulk_request(msg, msg.key != sent_key))
                sent_key = msg.key
        except BaseException as exc:
            if not stop_event.is_set():
                tx_error.append(exc)

    tx_thread = threading.Thread(target=sender, daemon=True)
    tx_thread.start()
    try:
        for index, msg in enumerate(groups):
            responses += _read_bulk_reply(client, msg, index)
            if on_chunk:
                on_chunk(index + 1)
    finally:
        stop_event.set()
        tx_thread.join(timeout=0.5)
        if tx_thread.is_alive():
            try:
                client.close()
            except OSError:
                pass
            tx_thread.join(timeout=1.0)
    if tx_error:
        raise tx_error[0]
    return responses


def trng(host: str, count: int, timeout: float = 5.0) -> bytes:
    """`count` bytes from the kit's hardware TRNG, served by soc_server."""
    with socket.create_connection((host, TRNG_PORT), timeout=timeout) as sock:
        sock.sendall(bytes([count]))
        data = b""
        while len(data) < count:
            chunk = sock.recv(count - len(data))
            if not chunk:
                raise ConnectionError(f"soc_server on {host}:{TRNG_PORT} closed the connection")
            data += chunk
    return data
