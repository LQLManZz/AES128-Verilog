#!/bin/bash
set -e
cd /tmp/hss
python3 - << 'PY'
from pathlib import Path
r = Path("application/rules.mk")
s = r.read_text()
s = s.replace("-march=$(PLATFORM_RISCV_ISA)", "-march=$(PLATFORM_RISCV_ISA)_zicsr_zifencei")
s = s.replace("CFLAGS_GCCEXT=$(CORE_CFLAGS)", "CFLAGS_GCCEXT=-std=gnu11 $(CORE_CFLAGS)")
r.write_text(s)
print("Patched application/rules.mk OK")
PY
make BOARD=mpfs-disco-kit CROSS_COMPILE=riscv64-elf- -j8
ls -lh build/hss-envm-wrapper.*
cp build/hss-envm-wrapper.hex /mnt/c/Users/long5/.gemini/antigravity/brain/556835f1-3d7a-4103-8d6c-f704d86937b7/scratch/sd1bit/hss-envm-wrapper.mpfs-disco-kit.hex
echo "=== DONE COPYING HEX ==="
