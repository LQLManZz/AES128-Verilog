"""Predicts what an FX2LP (USB 2.0 slave FIFO) link would do, from the uart12m runs already logged.

Usage: python -m host.link_predict [logs dir]   (read only; prints Markdown tables)

1. Fits the measured uart12m link time: link_ms = a + max(tx, rx) / R (UART is full duplex).
2. Swaps the wire term for an FX2LP one: link_ms = a_fx2 + (tx + rx) / R_fx2. USB 2.0 is half duplex
   and aes_gcm_engine parses and answers one after the other, so both directions share one rate.
3. Camera fps = min(source fps, 1000 / slowest of encode, link, decode) as the three threads overlap.
"""

import csv
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from statistics import median
from typing import Dict, List, Optional, Sequence, Tuple

UART_WIRE_MBPS = 1.2          # 12 Mbaud, 8N1
FTDI_LATENCY_MS = 1.0         # Latency timer the runs used; the part of `a` FX2LP does not pay
FX2_FIXED_FLOOR_MS = 0.25     # Two 125 us microframes: one OUT, one IN
SOURCE_FPS = 30.0

# Total bytes per second (tx + rx) for each FX2LP case
SCENARIOS: Dict[str, float] = {
    "pyusb dong bo (bi quan)": 10.0,
    "engine hien tai (do RTL)": 18.8,
    "engine nang cap, USB gioi han": 35.0,
}

EVENT_LINK = re.compile(r"EVENT\s+link\s+(\S+): (\d+) gói, tx (\d+) B, rx (\d+) B, ([\d.]+) ms")


@dataclass
class Sample:
    run: str
    tx: int
    rx: int
    link_ms: float


@dataclass
class Fit:
    a_ms: float
    rate_mbps: float
    r2: float
    n: int


def is_hardware(log: Path) -> bool:
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines()[:6]:
        if "INFO    link" in line:
            return "phần cứng" in line
    return False


def fit_line(xs: Sequence[float], ys: Sequence[float]) -> Tuple[float, float, float]:
    """Least squares y = a + b x; returns (a, b, r2)."""
    n = len(xs)
    if n < 2:
        raise ValueError("Need at least two points")
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx == 0:
        raise ValueError("All x values are equal")
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    a = my - b * mx
    ss_tot = sum((y - my) ** 2 for y in ys)
    ss_res = sum((y - a - b * x) ** 2 for x, y in zip(xs, ys))
    return a, b, (1 - ss_res / ss_tot) if ss_tot else 1.0


def fit_uart(samples: List[Sample]) -> Fit:
    a, ms_per_byte, r2 = fit_line([max(s.tx, s.rx) for s in samples], [s.link_ms for s in samples])
    return Fit(a, 1e-3 / ms_per_byte, r2, len(samples))


def fx2_fixed_ms(uart_a_ms: float) -> float:
    return max(FX2_FIXED_FLOOR_MS, uart_a_ms - FTDI_LATENCY_MS)


def fx2_link_ms(tx: float, rx: float, rate_mbps: float, fixed_ms: float) -> float:
    return fixed_ms + (tx + rx) / (rate_mbps * 1e3)


def camera_fps(encode_ms: float, link_ms: float, decode_ms: float, source_fps: float = SOURCE_FPS) -> float:
    return min(source_fps, 1000.0 / max(encode_ms, link_ms, decode_ms, 1e-6))


@dataclass
class CameraRun:
    name: str
    frames: int
    fps: float
    tx: float
    rx: float
    encode_ms: float
    link_ms: float
    decode_ms: float


def read_camera(csv_path: Path) -> Optional[CameraRun]:
    with csv_path.open(encoding="utf-8") as handle:
        rows = [r for r in csv.DictReader(handle) if r.get("link_ms")]
    if len(rows) < 30:
        return None
    t = [float(r["t_capture_s"]) for r in rows]
    span = t[-1] - t[0]
    med = lambda key: median(float(r[key]) for r in rows)
    return CameraRun(csv_path.name[:15], len(rows), (len(rows) - 1) / span if span > 0 else 0.0,
                     med("tx_bytes"), med("rx_bytes"), med("encode_ms"), med("link_ms"), med("decode_ms"))


def collect(logs: Path) -> Tuple[List[Sample], List[CameraRun], List[str]]:
    samples, cameras, skipped = [], [], []
    for log in sorted(logs.glob("*.log")):
        if not is_hardware(log):
            skipped.append(log.name)
            continue
        text = log.read_text(encoding="utf-8", errors="replace")
        for match in EVENT_LINK.finditer(text):
            name, _, tx, rx, ms = match.groups()
            if int(tx) >= 4096:  # Small transfers are all latency, they say nothing about the wire
                samples.append(Sample(f"{log.name[:15]} {name}", int(tx), int(rx), float(ms)))
        frames = log.with_name(log.stem + "_frames.csv")
        if frames.exists():
            with frames.open(encoding="utf-8") as handle:
                for row in csv.DictReader(handle):
                    if row.get("link_ms") and int(row["tx_bytes"]) >= 4096:
                        samples.append(Sample(log.name[:15], int(row["tx_bytes"]), int(row["rx_bytes"]),
                                              float(row["link_ms"])))
            run = read_camera(frames)
            if run:
                cameras.append(run)
    return samples, cameras, skipped


def raw_video_rows(fixed_ms: float) -> List[Tuple[str, float, Dict[str, float]]]:
    # Wire bytes per payload byte from the protocol: 258/240 out, 264/240 back for encryption
    tx_ratio, rx_ratio = 258 / 240, 264 / 240
    rows = []
    for label, size in (("640x480 xam", 640 * 480), ("640x480 RGB", 640 * 480 * 3), ("1280x720 RGB", 1280 * 720 * 3)):
        fps = {name: 1000.0 / fx2_link_ms(size * tx_ratio, size * rx_ratio, rate, fixed_ms)
               for name, rate in SCENARIOS.items()}
        uart_ms = size * rx_ratio / (UART_WIRE_MBPS * 1e3)
        rows.append((label, 1000.0 / uart_ms, fps))
    return rows


def report(logs: Path) -> str:
    samples, cameras, skipped = collect(logs)
    fit = fit_uart(samples)
    fixed = fx2_fixed_ms(fit.a_ms)
    names = list(SCENARIOS)
    out = [
        f"Run phan cung: {len({s.run[:15] for s in samples})}, mau >= 4 KB: {fit.n}; bo qua (sim/emu/model): "
        f"{', '.join(n[:15] for n in skipped) or 'khong'}",
        "",
        "| Tham so uart12m (hoi quy) | Gia tri |", "|---|---|",
        f"| a (chi phi co dinh / lan truyen) | {fit.a_ms:.2f} ms |",
        f"| R hieu dung (max(tx,rx)) | {fit.rate_mbps:.3f} MB/s |",
        f"| Hieu suat so voi 1,2 MB/s day | {fit.rate_mbps / UART_WIRE_MBPS:.1%} |",
        f"| R^2 | {fit.r2:.3f} |",
        f"| a_fx2 gia dinh | {fixed:.2f} ms |",
        "",
        "| Run | Khung | fps do | tx/rx KB | enc/dec ms | link do ms | "
        + " | ".join(f"link {n} ms" for n in names) + " | fps (gioi han 30) | tran fps, nut co chai |",
        "|---|---|---|---|---|---|" + "---|" * len(names) + "---|---|",
    ]
    nominal = SCENARIOS["engine hien tai (do RTL)"]
    for c in cameras:
        links = [fx2_link_ms(c.tx, c.rx, rate, fixed) for rate in SCENARIOS.values()]
        link = fx2_link_ms(c.tx, c.rx, nominal, fixed)
        stages = {"encode": c.encode_ms, "link": link, "decode": c.decode_ms}
        slowest = max(stages, key=stages.get)
        out.append(f"| {c.name} | {c.frames} | {c.fps:.1f} | {c.tx / 1e3:.1f}/{c.rx / 1e3:.1f} | "
                   f"{c.encode_ms:.1f}/{c.decode_ms:.1f} | {c.link_ms:.1f} | "
                   + " | ".join(f"{v:.2f}" for v in links)
                   + f" | {camera_fps(c.encode_ms, link, c.decode_ms):.1f} | "
                   f"{camera_fps(c.encode_ms, link, c.decode_ms, float('inf')):.0f}, {slowest} |")
    groups: Dict[str, List[Sample]] = {}
    for s in samples:
        if " " in s.run:
            groups.setdefault(f"{s.run.split(' ', 1)[1]} ({s.tx // 1000} KB)", []).append(s)
    out += ["", "| Anh (chieu) | Lan do | ms do (trung vi) | MB/s do | " + " | ".join(f"ms {n}" for n in names) + " |",
            "|---|---|---|---|" + "---|" * len(names)]
    for label, group in sorted(groups.items(), key=lambda kv: kv[1][0].tx):
        ms = median(s.link_ms for s in group)
        tx, rx = group[0].tx, group[0].rx
        out.append(f"| {label} | {len(group)} | {ms:.1f} | {max(tx, rx) / ms / 1e3:.2f} | "
                   + " | ".join(f"{fx2_link_ms(tx, rx, r, fixed):.1f}" for r in SCENARIOS.values()) + " |")
    out += ["", "| Video tho (ma hoa) | fps uart12m (tran day) | " + " | ".join(f"fps {n}" for n in names) + " |",
            "|---|---|" + "---|" * len(names)]
    for label, uart_fps, fps in raw_video_rows(fixed):
        out.append(f"| {label} | {uart_fps:.1f} | " + " | ".join(f"{fps[n]:.1f}" for n in names) + " |")
    return "\n".join(out)


def main(argv: List[str]) -> None:
    logs = Path(argv[1]) if len(argv) > 1 else Path(__file__).resolve().parents[1] / "logs"
    sys.stdout.reconfigure(encoding="utf-8")
    print(report(logs))


if __name__ == "__main__":
    main(sys.argv)
