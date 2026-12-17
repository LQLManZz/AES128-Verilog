#!/bin/bash
set -e
cd /tmp/hss
python3 - << 'PY'
from pathlib import Path
for p in [Path("Makefile"), Path("application/rules.mk"), Path("boards/mpfs-disco-kit/Makefile")]:
    if not p.exists(): continue
    s = p.read_text()
    orig = s
    s = s.replace("-march=rv64gc ", "-march=rv64gc_zicsr_zifencei ")
    s = s.replace("-march=rv64imac ", "-march=rv64imac_zicsr_zifencei ")
    s = s.replace("-march=rv64gc\n", "-march=rv64gc_zicsr_zifencei\n")
    s = s.replace("-march=rv64imac\n", "-march=rv64imac_zicsr_zifencei\n")
    s = s.replace("-Werror", "-Wno-error")
    if s != orig:
        p.write_text(s)
        print("Updated", p)
# Also add -std=gnu11 to CFLAGS in application/rules.mk
r = Path("application/rules.mk")
rs = r.read_text()
if "-std=gnu11" not in rs:
    rs = rs.replace("CFLAGS += ", "CFLAGS += -std=gnu11 ", 1)
    r.write_text(rs)
    print("Added -std=gnu11 to application/rules.mk")
PY
# Also patch any other Makefile with -march=rv64gc or rv64imac
grep -rn "march=rv64" . --include="*.mk" --include="Makefile" || true
make BOARD=mpfs-disco-kit CROSS_COMPILE=riscv64-elf- clean
make BOARD=mpfs-disco-kit CROSS_COMPILE=riscv64-elf- -j8
ls -lh build/hss-envm-wrapper.*
cp build/hss-envm-wrapper.hex /mnt/c/Users/long5/.gemini/antigravity/brain/556835f1-3d7a-4103-8d6c-f704d86937b7/scratch/sd1bit/hss-envm-wrapper.mpfs-disco-kit.hex
