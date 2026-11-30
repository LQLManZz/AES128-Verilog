"""Remote attacks, level 2: the server in the middle is a real machine on the network.

`python main.py relay` runs on the attacker's laptop (or any machine; its operator may also come in over SSH).
The showcase, started with `--relay HOST:PORT`, sends every sealed message that crosses the untrusted middle to
that machine and takes back whatever it returns. The relay sees only what an eavesdropping server sees (the AAD
header in clear, ciphertext, tag) and holds no key. Its operator types an attack, and it is applied to the next
batch of that kind of traffic:

  flip    flips one bit of the ciphertext of the first message
  replay  adds a batch it forwarded earlier (about 2 s ago, or the oldest it kept)
  inject  adds a batch it made up: header copied with a higher counter, random ciphertext and tag
  drop    removes the middle message (or the only one)

The showcase still decides everything with the IP and the counter, so the audience sees attacks from another
machine blocked. Camera and app both run on the demo PC (one kit), but the bytes really go out and back.

Wire format: request = topic (u8 length + UTF-8), u32 count, count x (u32 length + bytes); reply = u32 groups,
each group u32 count + records. Group 0 is the forwarded batch, every other group something the attacker added.
Every record starts with the 16-byte header of frame.Header (or one laid out the same: device at bytes 1..8,
counter at 9..12), which is what lets the relay make up a believable header. No OpenCV here.
"""

import os
import socket
import struct
import threading
import time
from collections import deque
from typing import Callable, Deque, Dict, List, Optional, Tuple

DEFAULT_PORT = 47900
ATTACKS = ("flip", "replay", "inject", "drop")
TOPICS = ("camera", "call", "firmware", "meter-up", "meter-down")  # What the scenes send through deliver/carry
REPLAY_AGE_S = 2.0
_HISTORY = 200        # Batches kept per topic, for replay
_MAX_RECORD, _MAX_COUNT = 1 << 20, 1 << 16  # A length beyond these means the stream is broken
_COUNTER = slice(9, 13)
_TAG_BYTES = 16

Group = List[bytes]


def parse_address(text: str, default_port: int = DEFAULT_PORT) -> Tuple[str, int]:
    """`host`, `host:port`, `[v6]` or `[v6]:port`."""
    if text.startswith("["):
        host, _, rest = text[1:].partition("]")
        port = rest[1:] if rest.startswith(":") else ""
    elif text.count(":") == 1:
        host, _, port = text.partition(":")
    else:
        host, port = text, ""
    if not port:
        return host, default_port
    if not port.isdigit() or not 0 <= int(port) <= 65535:
        raise ValueError(f"Cổng không hợp lệ trong '{text}'")
    return host, int(port)


# The wire

def _read_exact(connection: socket.socket, size: int) -> bytes:
    data = bytearray()
    while len(data) < size:
        part = connection.recv(size - len(data))
        if not part:
            raise ConnectionError("Relay closed the connection")
        data += part
    return bytes(data)


def _u32(connection: socket.socket) -> int:
    return struct.unpack(">I", _read_exact(connection, 4))[0]


def _pack_group(records: Group) -> bytes:
    return struct.pack(">I", len(records)) + b"".join(struct.pack(">I", len(r)) + r for r in records)


def _bounded(connection: socket.socket, limit: int) -> int:
    value = _u32(connection)
    if value > limit:
        raise ConnectionError(f"Độ dài {value} vô lý: luồng đã lệch")
    return value


def _read_group(connection: socket.socket) -> Group:
    return [_read_exact(connection, _bounded(connection, _MAX_RECORD)) for _ in range(_bounded(connection, _MAX_COUNT))]


class LocalWire:
    """No relay: what is sent arrives untouched."""
    remote = False
    label = "trong máy"

    def carry(self, topic: str, records: Group) -> List[Group]:
        return [list(records)]

    def close(self) -> None:
        pass


class RelayWire:
    """The showcase's side: one TCP connection, one batch at a time (scenes on several threads share it)."""
    remote = True

    def __init__(self, host: str, port: int = DEFAULT_PORT, timeout: float = 5.0):
        self.label = f"qua máy chuyển tiếp {host}:{port}"
        self._address, self._timeout = (host, port), timeout
        self._connection: Optional[socket.socket] = None
        self._lock = threading.Lock()

    def _connect(self) -> socket.socket:
        if self._connection is None:
            try:
                self._connection = socket.create_connection(self._address, timeout=self._timeout)
            except OSError as error:
                raise OSError(f"Không nối được máy chuyển tiếp {self._address[0]}:{self._address[1]}: {error}") from error
            self._connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        return self._connection

    def carry(self, topic: str, records: Group) -> List[Group]:
        name = topic.encode("utf-8")
        request = bytes([len(name)]) + name + _pack_group(records)
        with self._lock:
            try:
                connection = self._connect()
                connection.sendall(request)
                return [_read_group(connection) for _ in range(_bounded(connection, _MAX_COUNT))]
            except Exception as error:
                lost = self._connection is not None  # Else _connect failed and already said so
                self._drop()  # The next batch reconnects; this one fails like a dead link
                if not isinstance(error, OSError):
                    raise OSError(f"Máy chuyển tiếp trả dữ liệu hỏng: {error}") from error
                if not lost:
                    raise
                where = f"{self._address[0]}:{self._address[1]}"
                raise OSError(f"Mất kết nối tới máy chuyển tiếp {where}: {error}. "
                              f"Mở lại relay rồi bấm số của cảnh") from error

    def _drop(self) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None

    def close(self) -> None:
        with self._lock:
            self._drop()


# The relay

def flip(record: bytes) -> bytes:
    """One bit of the last ciphertext byte, just before the tag: never the header."""
    data = bytearray(record)
    data[-_TAG_BYTES - 1] ^= 0x01
    return bytes(data)


def forge(record: bytes, counter: int) -> bytes:
    """The header as seen on the wire with another counter, then random bytes: what anyone without the key makes."""
    head = bytearray(record[:16])
    head[_COUNTER] = struct.pack(">I", counter & 0xFFFFFFFF)
    return bytes(head) + os.urandom(len(record) - 16)


def counter_of(record: bytes) -> int:
    return struct.unpack(">I", record[_COUNTER])[0] if len(record) >= 16 else 0


class Relay:
    """Forwards batches and applies the operator's attacks. `say` gets one line per batch and per attack."""

    def __init__(self, say: Callable[[str], None] = print, clock: Callable[[], float] = time.monotonic):
        self._say, self._clock = say, clock
        self._pending: Deque[Tuple[str, str]] = deque()  # (attack, topic or "*")
        self._history: Dict[str, Deque[Tuple[float, Group]]] = {}
        self._lock = threading.Lock()
        self.forwarded = 0
        self.verbose = True

    def request(self, attack: str, topic: str = "*") -> str:
        if attack not in ATTACKS:
            raise ValueError(f"Không có tấn công '{attack}'. Dùng: {', '.join(ATTACKS)}")
        if topic != "*" and topic not in TOPICS:  # A typo would wait forever for a batch that never comes
            raise ValueError(f"Không có luồng '{topic}'. Dùng: {', '.join(TOPICS)}, hoặc bỏ trống")
        with self._lock:
            self._pending.append((attack, topic))
        return f"Chờ batch {topic if topic != '*' else 'kế tiếp'} để {attack}"

    def _take(self, topic: str) -> Tuple[Optional[str], str]:
        with self._lock:
            for item in list(self._pending):
                if item[1] in ("*", topic):
                    self._pending.remove(item)
                    return item
        return None, "*"

    def forward(self, topic: str, records: Group) -> List[Group]:
        now = self._clock()
        history = self._history.setdefault(topic, deque(maxlen=_HISTORY))
        groups = [list(records)]
        attack, asked_for = self._take(topic) if records else (None, "*")
        if attack == "flip":
            groups[0][0] = flip(groups[0][0])
        elif attack == "drop":
            del groups[0][len(groups[0]) // 2]
        elif attack == "replay":
            # The newest batch at least REPLAY_AGE_S old, or the oldest one kept
            old = next((batch for at, batch in reversed(history) if now - at >= REPLAY_AGE_S),
                       history[0][1] if history else None)
            if old is None:
                attack = None
                with self._lock:  # Nothing seen yet on this topic: first in line for the next batch
                    self._pending.appendleft(("replay", asked_for))
                self._say(f"[tấn công] replay trên {topic}: chưa có batch cũ để phát lại, chờ batch sau")
            else:
                groups.append(list(old))
        elif attack == "inject":
            top = max(counter_of(r) for r in records) + 1000
            groups.append([forge(r, top + k) for k, r in enumerate(records)])
        if records:
            history.append((now, list(records)))
        self.forwarded += len(records)
        size = sum(len(r) for r in records)
        if attack:
            self._say(f"[tấn công] {attack} trên {topic}: {sum(len(g) for g in groups)} gói đi tiếp")
        elif self.verbose:
            first = records[0] if records else b""
            self._say(f"{topic}: {len(records)} gói, {size} B, bộ đếm {counter_of(first)}, "
                      f"ciphertext {first[16:24].hex()}...")
        return groups

    def serve(self, connection: socket.socket, peer: str) -> None:
        self._say(f"[+] {peer} nối vào")
        self._history.clear()  # A new showcase session has new keys: what it sent before is not a replay of it
        connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        try:
            with connection:
                while True:
                    topic = _read_exact(connection, _read_exact(connection, 1)[0]).decode("utf-8", "replace")
                    groups = self.forward(topic, _read_group(connection))
                    connection.sendall(struct.pack(">I", len(groups)) + b"".join(_pack_group(g) for g in groups))
        except (ConnectionError, OSError):
            self._say(f"[-] {peer} ngắt")


class RelayServer:
    def __init__(self, relay: Relay, host: str = "0.0.0.0", port: int = DEFAULT_PORT):
        self.relay = relay
        self._socket = socket.create_server((host, port))
        self.port = self._socket.getsockname()[1]
        self._thread = threading.Thread(target=self._accept, daemon=True)
        self._thread.start()

    def _accept(self) -> None:
        while True:
            try:
                connection, address = self._socket.accept()
            except OSError:
                return
            threading.Thread(target=self.relay.serve, args=(connection, f"{address[0]}:{address[1]}"),
                             daemon=True).start()

    def close(self) -> None:
        self._socket.close()


RELAY_HELP = ("Lệnh: flip | replay | inject | drop [topic]   (topic: camera, call, firmware, meter-up, meter-down;"
              " bỏ trống = batch kế tiếp)\n      quiet / verbose: ẩn / hiện từng batch;  quit: thoát")


def relay_console(server: RelayServer, read: Callable[[str], str] = input, write: Callable[[str], None] = print) -> int:
    """The attacker's prompt on the relay machine."""
    write(RELAY_HELP)
    while True:
        try:
            line = read("relay> ").strip()
        except EOFError:
            return 0
        words = line.lower().split()
        if not words:
            continue
        if words[0] in ("quit", "exit", "q"):
            return 0
        if words[0] in ("quiet", "verbose"):
            server.relay.verbose = words[0] == "verbose"
            continue
        if words[0] in ("help", "?"):
            write(RELAY_HELP)
            continue
        try:
            write(server.relay.request(words[0], words[1] if len(words) > 1 else "*"))
        except ValueError as error:
            write(f"[!] {error}")


# The receiving side

MODIFIED, ADDED = "modified", "added"


def deliver(wire, topic: str, sent: list, extra_aad_bytes: int = 0) -> Tuple[list, int]:
    """Sends frame.Sealed messages over `wire`; returns (group, origin, sealed) for what arrived and how many never
    did. Group 0 is the forwarded batch; each other group is one batch the relay added.

    origin None: arrived exactly as sent. MODIFIED: in the forwarded batch with a known header but changed bytes.
    ADDED: something the relay put in (a replay or a forgery). A record that does not even parse is dropped, as a
    receiver would before its IP sees it. Whether any of it is good is for the IP and the counter to say."""
    from . import frame  # Not at the top: the relay machine needs none of it
    raw = [sealed.to_bytes() for sealed in sent]
    groups = wire.carry(topic, raw)
    sent_bytes, sent_heads = set(raw), {record[:16] for record in raw}
    arrived, seen = [], set()
    for index, group in enumerate(groups):
        for record in group:
            try:
                sealed, = frame.read_records(record, extra_aad_bytes)
            except ValueError:
                continue
            if index == 0 and record[:16] in seen:
                origin = ADDED  # A second copy inside the batch: the counter must refuse it
            elif index == 0 and record in sent_bytes:
                origin = None
            elif index == 0 and record[:16] in sent_heads:
                origin = MODIFIED
            else:
                origin = ADDED
            if index == 0 and origin != ADDED:
                seen.add(record[:16])
            arrived.append((index, origin, sealed))
    return arrived, sum(record[:16] not in seen for record in raw)
