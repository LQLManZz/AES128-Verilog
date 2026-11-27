"""Counters for the showcase screen, capacity figures, and the saved measurements."""

import json
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Set

UART_BYTES_PER_S = 1.2e6
CORE_BYTES_PER_S = 800e6
MEASUREMENTS = Path(__file__).resolve().parents[2] / "output" / "showcase" / "measurements.json"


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
    """Written by the pipeline threads, read by the window: blocks and IVs go through the lock."""
    blocked: Dict[str, int] = field(default_factory=dict)
    ip_messages: int = 0
    standard_matches: int = 0
    plaintext_to_cloud: int = 0
    duplicate_ivs: int = 0
    _ivs: Set[bytes] = field(default_factory=set, repr=False, compare=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False, compare=False)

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
