#!/bin/bash
set -e
cd ~/hss
python3 - << 'PY'
from pathlib import Path

# 1. Disable E51 watchdog in .config so 70s YMODEM never triggers WDOG reset
cfg = Path(".config")
s = cfg.read_text()
s = s.replace("CONFIG_SERVICE_WDOG_ENABLE_E51=y", "# CONFIG_SERVICE_WDOG_ENABLE_E51 is not set")
s = s.replace("CONFIG_SERVICE_WDOG=y", "# CONFIG_SERVICE_WDOG is not set")
cfg.write_text(s)

# 2. Fix ymodem_protocol.c putchar_ to emit on E51 UART (COM26) instead of hardcoded uart0 (COM28)
yp = Path("services/ymodem/ymodem_protocol.c")
ys = yp.read_text()
old_pc = "static void putchar_(uint8_t tx_byte)\n{\n    MSS_UART_polled_tx(g_my_uart, &tx_byte, 1);\n}"
new_pc = "static void putchar_(uint8_t tx_byte)\n{\n    MSS_UART_polled_tx(HSS_UART_GetInstance(HSS_HART_E51), &tx_byte, 1);\n}"
assert old_pc in ys, "putchar_ not found"
ys = ys.replace(old_pc, new_pc, 1)
yp.write_text(ys)
print("Patched .config (WDOG off) and ymodem_protocol.c (UART fix) OK")
PY
make BOARD=mpfs-disco-kit CROSS_COMPILE=riscv64-elf- clean
make BOARD=mpfs-disco-kit CROSS_COMPILE=riscv64-elf- -j8
python3 /mnt/c/Users/long5/.gemini/antigravity/brain/556835f1-3d7a-4103-8d6c-f704d86937b7/scratch/sd1bit/make_bm1_hex.py
