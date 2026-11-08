"""Measures how fast aes_gcm_engine itself runs when a parallel FIFO feeds it.

Usage: python -m host.engine_ceiling [payload KB] [tx hold clocks]
Runs rtl/aes256/tb_engine_fifo_stream.sv in QuestaSim and checks every reply against the model.
"""

import os
import re
import sys

from . import framing, gcm_model, rtl_sim
from .protocol import build_packet, parse_packets

TESTBENCH = "tb_engine_fifo_stream"


def measure(payload_bytes: int = 24_000, tx_hold: int = 1, key_bits: int = 256) -> dict:
    key, iv = os.urandom(key_bits // 8), os.urandom(12)
    data = os.urandom(payload_bytes)
    packets = framing.build_tx(data, key, iv)
    expected = gcm_model.simulate(packets)
    stream = b"".join(build_packet(cmd, payload) for cmd, payload in packets)
    reply = b"".join(build_packet(cmd, payload) for cmd, payload in expected)

    library = rtl_sim._compile(key_bits)
    rtl_sim._run("vlog", "-quiet", "-sv", "-work", library, f"realtime_env/rtl/aes256/{TESTBENCH}.sv")
    run_dir = rtl_sim.RUN_ROOT / f"engine_ceiling_hold{tx_hold}"
    run_dir.mkdir(parents=True, exist_ok=True)
    stim, out = run_dir / "in.hex", run_dir / "out.hex"
    stim.write_text(f"{len(stream)} {len(reply)} {stream.hex(' ')}\n", encoding="ascii")
    rel = lambda p: p.relative_to(rtl_sim.REPO_ROOT).as_posix()
    log = rtl_sim._run("vsim", "-c", "-t", "1ps", "-lib", library, TESTBENCH, "-voptargs=+acc=npr",
                       f"-gKEY_BITS={key_bits}", f"-gTX_HOLD={tx_hold}",
                       f"+stim={rel(stim)}", f"+out={rel(out)}", "-do", "run -all; quit -f")
    (run_dir / "vsim.log").write_text(log, encoding="utf-8")
    done = re.search(r"ENGINE_DONE elapsed_ns=(\d+) sent_ns=(\d+) in_bytes=(\d+) out_bytes=(\d+) "
                     r"stalls=(\d+) overflows=(\d+)", log)
    if not done:
        raise OSError(f"Simulation stopped early:\n{log[-2000:]}")
    elapsed_ns, sent_ns, in_bytes, out_bytes, stalls, overflows = map(int, done.groups())

    got = bytes.fromhex(out.read_text(encoding="ascii").split(" ", 1)[1])
    if parse_packets(got) != expected:
        raise AssertionError("RTL replies differ from the model")
    seconds = elapsed_ns * 1e-9
    return {
        "payload_bytes": payload_bytes, "tx_hold": tx_hold, "elapsed_ms": seconds * 1e3,
        "in_bytes": in_bytes, "out_bytes": out_bytes, "stalls": stalls, "overflows": overflows,
        "payload_MBps": payload_bytes / seconds / 1e6,
        "in_MBps": in_bytes / seconds / 1e6, "out_MBps": out_bytes / seconds / 1e6,
        "both_MBps": (in_bytes + out_bytes) / seconds / 1e6,
        "clocks_per_payload_byte": elapsed_ns / 20 / payload_bytes,
    }


def main(argv) -> None:
    kb = float(argv[1]) if len(argv) > 1 else 24
    hold = int(argv[2]) if len(argv) > 2 else 1
    result = measure(int(kb * 1000), hold)
    for name, value in result.items():
        print(f"{name:24s} {value:.3f}" if isinstance(value, float) else f"{name:24s} {value}")


if __name__ == "__main__":
    main(sys.argv)
