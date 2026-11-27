"""Measures software AES-128-GCM on this PC, with and without AES-NI, for the appendix screen (M2).

Usage: python -m host.sw_baseline   (from realtime_env/)
Uses `openssl speed` when openssl is installed, pycryptodome otherwise. AES-NI is switched off
for openssl with OPENSSL_ia32cap (it also masks PCLMULQDQ, so GHASH is software too).
"""

import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Optional

from .showcase import metrics

NO_AESNI_MASK = "~0x200000200000000"
GIT_OPENSSL = r"C:\Program Files\Git\usr\bin\openssl.exe"
CHUNK = 16 * 1024
# a "tắt AES-NI" rate above this share of the "bật" rate means the mask did nothing on this CPU
OFF_IS_REAL_BELOW = 0.8


def find_openssl() -> Optional[str]:
    found = shutil.which("openssl")
    if found:
        return found
    return GIT_OPENSSL if Path(GIT_OPENSSL).is_file() else None


def parse_speed(output: str) -> float:
    """MB/s of the last (largest block) column of the AES-128-GCM row of `openssl speed`."""
    for line in output.splitlines():
        if line.strip().lower().startswith("aes-128-gcm"):
            # openssl counts k = 1000 bytes per second, so MB/s here is decimal
            numbers = re.findall(r"([\d.]+)k\b", line)
            if numbers:
                return float(numbers[-1]) / 1000.0
    raise ValueError("no AES-128-GCM row in the openssl speed output")


def measure_openssl(openssl: str, no_aesni: bool) -> float:
    # Windows upper-cases environment names, so drop a stale OPENSSL_ia32cap whatever its case
    env = {k: v for k, v in os.environ.items() if k.upper() != "OPENSSL_IA32CAP"}
    if no_aesni:
        env["OPENSSL_ia32cap"] = NO_AESNI_MASK
    done = subprocess.run([openssl, "speed", "-evp", "aes-128-gcm", "-seconds", "3"],
                          env=env, capture_output=True, text=True, timeout=60, check=True)
    return parse_speed(done.stdout)


def _rate(value: float) -> str:
    return "n/a" if value != value else f"{value:.1f} MB/s"


def measure_pycryptodome(no_aesni: bool, seconds: float = 1.0) -> float:
    from Crypto.Cipher import AES
    options = {"use_aesni": False} if no_aesni else {}
    key, nonce, block = bytes(16), bytes(12), bytes(CHUNK)
    done = 0
    start = time.perf_counter()
    try:
        while time.perf_counter() - start < seconds:
            AES.new(key, AES.MODE_GCM, nonce=nonce, **options).encrypt_and_digest(block)
            done += CHUNK
    except TypeError:
        return float("nan")
    return done / (time.perf_counter() - start) / 1e6


def measure() -> dict:
    openssl = find_openssl()
    result = None
    if openssl:
        try:
            result = {"tool": "openssl", "aesni_on_MBps": measure_openssl(openssl, False),
                      "aesni_off_MBps": measure_openssl(openssl, True)}
        except (OSError, ValueError, subprocess.SubprocessError):
            result = None
    if result is None:
        result = {"tool": "pycryptodome", "aesni_on_MBps": measure_pycryptodome(False),
                  "aesni_off_MBps": measure_pycryptodome(True)}
    on, off = result["aesni_on_MBps"], result["aesni_off_MBps"]
    # NaN fails every comparison, so an unavailable rate also counts as "not lowered"
    result["aesni_off_effective"] = bool(off < OFF_IS_REAL_BELOW * on)
    metrics.save_measurement("m2", result)
    return result


def main() -> None:
    result = measure()
    print(f"{result['tool']}: AES-NI on {_rate(result['aesni_on_MBps'])}, "
          f"off {_rate(result['aesni_off_MBps'])}")
    if not result["aesni_off_effective"]:
        print("Warning: the 'off' rate is not clearly lower, AES-NI may not be switched off on this CPU")


if __name__ == "__main__":
    main()
