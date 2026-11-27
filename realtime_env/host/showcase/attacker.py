"""What the attacker does to a message on the wire: corrupt, record and replay, or forge."""

import os
import threading
from collections import deque
from typing import Any, Optional

KINDS = ("flip", "replay", "inject", "tamper_reading", "replay_command", "forge_command",
         "fw_modified", "fw_downgrade", "fw_fake")


def flip_bit(data: bytes, bit: int = 0) -> bytes:
    """Return a copy of data with one bit inverted; bit 0 is the least significant bit of byte 0."""
    out = bytearray(data)
    out[bit // 8] ^= 1 << (bit % 8)
    return bytes(out)


def random_like(data: bytes) -> bytes:
    return os.urandom(len(data))


class Recorder:
    """Remembers the last few items with the time they were seen, so an old one can be replayed."""

    def __init__(self, capacity: int = 300):
        self._items = deque(maxlen=capacity)
        self._lock = threading.Lock()

    def add(self, item: Any, now: float) -> None:
        with self._lock:
            self._items.append((now, item))

    def older_than(self, seconds: float, now: float) -> Optional[Any]:
        """The newest item at least `seconds` old, or None."""
        with self._lock:
            for seen, item in reversed(self._items):
                if now - seen >= seconds:
                    return item
        return None


class AttackQueue:
    """Attacks requested by key press, handed to the pipeline one at a time in request order."""

    def __init__(self):
        self._pending = []
        self._lock = threading.Lock()

    def request(self, kind: str) -> None:
        with self._lock:
            if kind not in self._pending:
                self._pending.append(kind)

    def take(self) -> Optional[str]:
        with self._lock:
            return self._pending.pop(0) if self._pending else None
