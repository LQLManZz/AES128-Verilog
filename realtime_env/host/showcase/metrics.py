"""Counters for the showcase screen, capacity figures, and the saved measurements."""

import json
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Set

UART_BYTES_PER_S = 1.2e6
CORE_BYTES_PER_S = 800e6
MEASUREMENTS = Path(__file__).resolve().parents[2] / "output" / "showcase" / "measurements.json"


def vn(value: float, digits: int = 2) -> str:
    """A number as Vietnamese writes it: comma for the decimals."""
    return f"{value:.{digits}f}".replace(".", ",")


def percent_of(bytes_per_s: float, capacity: float) -> float:
    return 100.0 * bytes_per_s / capacity


def load_measurements(path: Path = MEASUREMENTS) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_measurement(name: str, value, path: Path = MEASUREMENTS) -> None:
    path = Path(path)
    data = load_measurements(path)
    data[name] = value
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


@dataclass
class Counters:
    """Written by the pipeline threads, read by the window: every update goes through the lock.

    `ip_messages` counts every message the IP encrypted or decrypted. `checked` counts the messages where the
    IP and the standard library worked on the same message from both ends (an attacked message is not one),
    `matched` those where they agreed, so matched/checked is the interoperability ratio.
    """
    blocked: Dict[str, int] = field(default_factory=dict)
    ip_messages: int = 0
    checked: int = 0
    matched: int = 0
    duplicate_ivs: int = 0
    _ivs: Set[bytes] = field(default_factory=set, repr=False, compare=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False, compare=False)

    def add_messages(self, ip: int = 0, checked: int = 0, matched: int = 0) -> None:
        with self._lock:
            self.ip_messages += ip
            self.checked += checked
            self.matched += matched

    def block(self, kind: str) -> None:
        with self._lock:
            self.blocked[kind] = self.blocked.get(kind, 0) + 1

    def blocked_snapshot(self) -> Dict[str, int]:
        with self._lock:
            return dict(self.blocked)

    @property
    def total_blocked(self) -> int:
        with self._lock:
            return sum(self.blocked.values())

    def record_iv(self, iv: bytes) -> None:
        with self._lock:
            if iv in self._ivs:
                self.duplicate_ivs += 1
            self._ivs.add(iv)
