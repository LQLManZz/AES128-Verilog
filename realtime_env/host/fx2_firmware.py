"""Firmware for the CY7C68013A (EZ-USB FX2LP): synchronous 8-bit slave FIFO for rtl/common/fx2_fifo_link.sv.

The 8051 only has to set registers once, so the program is a straight list of writes and a loop,
assembled here: no SDCC or Keil needed. The host loads it into RAM on every open (vendor request
0xA0, as in the Cypress default firmware), so the board needs no EEPROM. With RENUM = 0 the FX2LP
keeps its default descriptors: VID:PID 04B4:8613, interface 0, alternate setting 1 has EP2 OUT and
EP6 IN bulk, 512 B, double-buffered (EZ-USB TRM, default alternate settings).

Usage: python -m host.fx2_firmware out.ihx   (writes Intel HEX for CyControl or fxload)
"""

import sys
from pathlib import Path
from typing import Iterable, List, Tuple

FIRMWARE_LOAD = 0xA0  # Vendor request of the FX2LP boot loader: write internal RAM
CPUCS = 0xE600        # 8051 reset is bit 0; writable through FIRMWARE_LOAD
SYNC_NOPS = 4         # SYNCDELAY: at least 3 cycles at 48 MHz with IFCLK down to 25 MHz

# XDATA registers (EZ-USB TRM, chapter 15)
IFCONFIG, PINFLAGSAB, PINFLAGSCD, FIFORESET = 0xE601, 0xE602, 0xE603, 0xE604
FIFOPINPOLAR, REVCTL = 0xE609, 0xE60B
EP2CFG, EP6CFG = 0xE612, 0xE614
EP2FIFOCFG, EP6FIFOCFG = 0xE618, 0xE61A
EP6AUTOINLENH, EP6AUTOINLENL = 0xE624, 0xE625
OUTPKTEND = 0xE649
PORTACFG = 0xE670
# SFRs
IOA, OEA = 0x80, 0xB2
READY_BIT = 0x80      # PA7: tells the FPGA the FIFOs are set up (fx2_ready)

# (register, value, needs SYNCDELAY), in order
REGISTER_WRITES: List[Tuple[int, int, bool]] = [
    (CPUCS, 0x10, False),         # 48 MHz CPU, CLKOUT off
    (IFCONFIG, 0x03, True),       # IFCLK from the FPGA, not inverted, synchronous, slave FIFO
    (REVCTL, 0x03, True),         # DYN_OUT + ENH_PKT: AUTOOUT only after arming, as Cypress requires
    (EP2CFG, 0xA2, True),         # EP2: valid, OUT, bulk, 512 B, double
    (EP6CFG, 0xE2, True),         # EP6: valid, IN, bulk, 512 B, double
    (FIFORESET, 0x80, True),      # NAK the host while the FIFOs reset
    (FIFORESET, 0x82, True),
    (FIFORESET, 0x86, True),
    (FIFORESET, 0x00, True),
    (EP2FIFOCFG, 0x00, True),     # AUTOOUT 0 -> 1 needs the buffers armed in between
    (OUTPKTEND, 0x82, True),      # Arm both EP2 buffers (skip)
    (OUTPKTEND, 0x82, True),
    (EP2FIFOCFG, 0x10, True),     # AUTOOUT, 8-bit
    (EP6FIFOCFG, 0x08, True),     # AUTOIN, 8-bit, no zero-length packets
    (EP6AUTOINLENH, 0x02, True),  # Commit IN packets at 512 B; PKTEND sends shorter ones
    (EP6AUTOINLENL, 0x00, True),
    (PINFLAGSAB, 0xE8, True),     # FLAGB = EP6 full, FLAGA = EP2 empty
    (PINFLAGSCD, 0x00, True),
    (FIFOPINPOLAR, 0x00, True),   # Flags, SLRD, SLWR, SLOE, PKTEND all active low
    (PORTACFG, 0x00, True),       # PA7 is a plain port pin: the ready line, not SLCS# or FLAGD
]


def assemble(writes: Iterable[Tuple[int, int, bool]] = REGISTER_WRITES) -> bytes:
    """8051 code: each write, then PA7 high, then a loop forever. Starts at 0x0000, no interrupts."""
    code = bytearray()
    for register, value, sync in writes:
        code += bytes([0x90, register >> 8, register & 0xFF])  # MOV DPTR,#register
        code += bytes([0x74, value])                           # MOV A,#value
        code += b"\xF0"                                        # MOVX @DPTR,A
        if sync:
            code += b"\x00" * SYNC_NOPS                        # NOP
    code += bytes([0x75, IOA, READY_BIT])                      # MOV IOA,#80h
    code += bytes([0x75, OEA, READY_BIT])                      # MOV OEA,#80h: PA7 drives high
    code += b"\x80\xFE"                                        # SJMP $
    return bytes(code)


def intel_hex(code: bytes, line_bytes: int = 16) -> str:
    lines = []
    for address in range(0, len(code), line_bytes):
        chunk = code[address:address + line_bytes]
        record = bytes([len(chunk), address >> 8, address & 0xFF, 0]) + chunk
        lines.append(f":{record.hex().upper()}{(-sum(record)) & 0xFF:02X}")
    lines.append(":00000001FF")
    return "\n".join(lines) + "\n"


def load(device, code: bytes = None, chunk: int = 1024, timeout_ms: int = 1000) -> None:
    """Holds the 8051 in reset, writes the code to RAM and lets it run (the FPGA sees PA7 go high)."""
    code = assemble() if code is None else code

    def write(address: int, data: bytes) -> None:
        device.ctrl_transfer(0x40, FIRMWARE_LOAD, address, 0, data, timeout_ms)

    write(CPUCS, b"\x01")
    for address in range(0, len(code), chunk):
        write(address, code[address:address + chunk])
    write(CPUCS, b"\x00")


def main(argv: List[str]) -> int:
    if len(argv) != 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    Path(argv[1]).write_text(intel_hex(assemble()), encoding="ascii")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
