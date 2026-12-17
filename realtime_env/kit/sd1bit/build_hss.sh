#!/bin/bash
set -e
rm -rf /tmp/hss
git clone --depth 1 --branch v2025.03 https://github.com/polarfire-soc/hart-software-services.git /tmp/hss
cd /tmp/hss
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
print("Patched mmc_api.c OK")
PY
make BOARD=mpfs-disco-kit CROSS_COMPILE=riscv64-elf- -j8
cp build/hss-envm-wrapper.hex /mnt/c/Users/long5/.gemini/antigravity/brain/556835f1-3d7a-4103-8d6c-f704d86937b7/scratch/sd1bit/hss-envm-wrapper.mpfs-disco-kit.hex
ls -lh build/hss-envm-wrapper.* /mnt/c/Users/long5/.gemini/antigravity/brain/556835f1-3d7a-4103-8d6c-f704d86937b7/scratch/sd1bit/hss-envm-wrapper.mpfs-disco-kit.hex
