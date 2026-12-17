#!/bin/bash
set -e
rm -rf ~/hss
git clone --depth 1 --branch v2025.03 https://github.com/polarfire-soc/hart-software-services.git ~/hss
cd ~/hss
cp boards/mpfs-disco-kit/def_config .config
python3 - << 'PY'
from pathlib import Path

p = Path("services/mmc/mmc_api.c")
s = p.read_text()
assert "MSS_MMC_DATA_WIDTH_4BIT" in s
s = s.replace("MSS_MMC_DATA_WIDTH_4BIT", "MSS_MMC_DATA_WIDTH_1BIT", 1)
s = s.replace("MSS_MMC_CLOCK_50MHZ,\n    };", "MSS_MMC_CLOCK_25MHZ,\n    };", 1)
s = s.replace('//mHSS_DEBUG_PRINTF(LOG_ERROR, "MSS_MMC_init() returned unexpected %d\\n", retval);',
              'mHSS_DEBUG_PRINTF(LOG_ERROR, "MSS_MMC_init() returned unexpected %d\\n", retval);', 1)
s = s.replace("Attempting to select SDCARD ... ", "Attempting to select SDCARD (1-bit) ... ", 1)
p.write_text(s)

r = Path("application/rules.mk")
rs = r.read_text()
rs = rs.replace("-Werror", "-Wno-error")
rs = rs.replace("-march=$(PLATFORM_RISCV_ISA)", "-march=$(PLATFORM_RISCV_ISA)_zicsr_zifencei")
rs = rs.replace("CFLAGS_GCCEXT=$(CORE_CFLAGS)", "CFLAGS_GCCEXT=-std=gnu11 $(CORE_CFLAGS)")
r.write_text(rs)
print("Patched mmc_api.c and application/rules.mk OK")
PY
make BOARD=mpfs-disco-kit CROSS_COMPILE=riscv64-elf- -j8
ls -lh build/hss-envm-wrapper.*
cp build/hss-envm-wrapper.hex /mnt/c/Users/long5/.gemini/antigravity/brain/556835f1-3d7a-4103-8d6c-f704d86937b7/scratch/sd1bit/hss-envm-wrapper.mpfs-disco-kit.hex
echo "=== HSS 1-BIT BUILD COMPLETE ==="
