"""The 32-bit message counter that makes every IV unique, and the receiver's replay check."""

import threading
from typing import Dict

MAX_COUNTER = 2**32 - 1


class Counter:
    """Hands out 1, 2, 3, ... and refuses to wrap, since a repeated IV breaks GCM."""

    def __init__(self, start: int = 1):
        self._next = start
        self._lock = threading.Lock()

    @property
    def peek(self) -> int:
        return self._next

    def next(self) -> int:
        with self._lock:
            if self._next > MAX_COUNTER:
                raise OverflowError("Message counter is exhausted; open a new session with a new key")
            value = self._next
            self._next += 1
            return value


class ReplayWindow:
    """Per device, the highest counter whose tag was good. Commit only after the tag verifies."""

    def __init__(self):
        self._seen: Dict[bytes, int] = {}
        self._lock = threading.Lock()

    def check(self, device: bytes, counter: int) -> bool:
        with self._lock:
            return counter > self._seen.get(device, 0)

    def commit(self, device: bytes, counter: int) -> None:
        with self._lock:
            if counter > self._seen.get(device, 0):
                self._seen[device] = counter
