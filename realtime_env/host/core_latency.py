"""Counts the clocks the AES-128-GCM core spends on each message, with and without a key change.

Usage: python -m host.core_latency   (from realtime_env/)
Runs rtl/aes128/tb_core_latency.sv in QuestaSim, which drives RTL/AES_GCM.sv directly with the
handshake of aes_gcm_engine.sv, and checks every ciphertext and tag against the model.
"""

import random
import re
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

from . import gcm_model, rtl_sim
from .showcase import metrics

TESTBENCH = "tb_core_latency"
# (new key, AAD blocks, data blocks); each new-key case is followed by the same shape keeping its key
SHAPES = [(True, 0, 1), (False, 0, 1), (True, 1, 7), (False, 1, 7), (True, 1, 8), (False, 1, 8),
          (True, 1, 15), (False, 1, 15), (True, 0, 94), (False, 0, 94)]
NIST_TC2_CIPHERTEXT = bytes.fromhex("0388dace60b6a392f328c2b971b2fe78")
NIST_TC2_TAG = bytes.fromhex("ab6e47d42cec13bdf53a67b21257bddf")


@dataclass
class Case:
    newkey: bool
    key: bytes
    iv: bytes
    aad: bytes
    data: bytes


NIST_TC2 = Case(True, bytes(16), bytes(12), b"", bytes(16))


def make_cases(seed: int = 1) -> List[Case]:
    """Case 0 is NIST GCM Test Case 2; every keep-key case reuses the key before it with a new IV."""
    rng = random.Random(seed)
    cases = []
    for newkey, aad_blocks, data_blocks in SHAPES:
        if not cases:
            cases.append(NIST_TC2)
            continue
        key = rng.randbytes(16) if newkey else cases[-1].key
        iv = rng.randbytes(12)
        while not newkey and iv == cases[-1].iv:
            iv = rng.randbytes(12)
        cases.append(Case(newkey, key, iv, rng.randbytes(16 * aad_blocks), rng.randbytes(16 * data_blocks)))
    return cases


def _blocks(data: bytes) -> List[str]:
    return [data[i:i + 16].hex() for i in range(0, len(data), 16)]


def write_stimulus(path: Path, cases: List[Case]) -> None:
    with Path(path).open("w", encoding="ascii") as stimulus:
        for case in cases:
            fields = [str(int(case.newkey)), str(len(case.aad) // 16), str(len(case.data) // 16),
                      case.key.hex(), case.iv.hex(), *_blocks(case.aad), *_blocks(case.data)]
            stimulus.write(" ".join(fields) + "\n")


def parse_results(text: str) -> List[Tuple[int, bytes, bytes]]:
    """Reads "<case> <clocks> <tag hex> <ciphertext hex>" lines as (clocks, tag, ciphertext)."""
    results = []
    for line in text.splitlines():
        fields = line.split()
        if fields:
            ciphertext = bytes.fromhex(fields[3]) if len(fields) > 3 else b""
            results.append((int(fields[1]), bytes.fromhex(fields[2]), ciphertext))
    return results


def measure(cases: Optional[List[Case]] = None) -> List[dict]:
    cases = make_cases() if cases is None else cases
    library = rtl_sim._compile(128)
    rtl_sim._run("vlog", "-quiet", "-sv", "-work", library, f"realtime_env/rtl/aes128/{TESTBENCH}.sv")
    run_dir = rtl_sim.RUN_ROOT / "core_latency"
    run_dir.mkdir(parents=True, exist_ok=True)
    stim, out = run_dir / "in.txt", run_dir / "out.txt"
    out.unlink(missing_ok=True)
    write_stimulus(stim, cases)
    rel = lambda p: p.relative_to(rtl_sim.REPO_ROOT).as_posix()
    log = rtl_sim._run("vsim", "-c", "-t", "1ps", "-lib", library, TESTBENCH, "-voptargs=+acc=npr",
                       f"+stim={rel(stim)}", f"+out={rel(out)}", "-do", "run -all; quit -f")
    (run_dir / "vsim.log").write_text(log, encoding="utf-8")
    done = re.search(r"CORE_LAT_DONE cases=(\d+)", log)
    if not done or int(done.group(1)) != len(cases):
        raise OSError(f"Simulation stopped early:\n{log[-2000:]}")

    measured = parse_results(out.read_text(encoding="ascii"))
    if len(measured) != len(cases):
        raise AssertionError(f"{len(measured)} results for {len(cases)} cases")
    results = []
    for index, (case, (clocks, tag, ciphertext)) in enumerate(zip(cases, measured)):
        expected_ciphertext, expected_tag = gcm_model.run_message(case.key, case.iv, case.aad, case.data)
        if (ciphertext, tag) != (expected_ciphertext, expected_tag):
            raise AssertionError(f"Case {index}: the RTL ciphertext or tag differs from the model")
        if index == 0 and case == NIST_TC2 and (ciphertext, tag) != (NIST_TC2_CIPHERTEXT, NIST_TC2_TAG):
            raise AssertionError("Case 0 differs from NIST GCM Test Case 2")
        aad, blocks = len(case.aad) // 16, len(case.data) // 16
        results.append({"case": index, "newkey": case.newkey, "aad": aad, "blocks": blocks,
                        "clocks": clocks, "overhead": clocks - aad - blocks})
    return results


def main() -> None:
    results = measure()
    print(f"{'case':>4} {'new key':>7} {'AAD':>3} {'blocks':>6} {'clocks':>6} {'overhead':>8}")
    for r in results:
        print(f"{r['case']:>4} {'yes' if r['newkey'] else 'no':>7} {r['aad']:>3} {r['blocks']:>6} "
              f"{r['clocks']:>6} {r['overhead']:>8}")
    metrics.save_measurement("m1", results)
    print(f"Saved to {metrics.MEASUREMENTS}")


if __name__ == "__main__":
    main()
