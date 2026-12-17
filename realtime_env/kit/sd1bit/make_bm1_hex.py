#!/usr/bin/env python3
import struct
from pathlib import Path

bin_path = Path("/home/long5/hss/build/hss-envm-wrapper.bin")
out_path = Path("/mnt/c/Users/long5/.gemini/antigravity/brain/556835f1-3d7a-4103-8d6c-f704d86937b7/scratch/sd1bit/hss-envm-wrapper.mpfs-disco-kit.hex")

raw = bin_path.read_bytes()
print("First 16 bytes of hss-envm-wrapper.bin:", raw[:16].hex())
# Pad to 16-byte boundary
pad = (-len(raw)) % 16
payload = raw + b"\x00" * pad
assert len(payload) + 0x100 <= 117248, f"Too large for eNVM client: {len(payload) + 0x100}"

# Build exact 256-byte PolarFire SoC Boot Mode 1 header (matching official v2025.03)
hdr = bytearray(0x100)
hdr[0x00:0x04] = bytes.fromhex("6F000010")                      # j +0x100 -> 0x20220100
hdr[0x04:0x08] = struct.pack("<I", len(payload))                # payload length
for i in range(5):
    hdr[0x08 + 4*i : 0x0C + 4*i] = struct.pack("<I", 0x20220100) # 5 hart entry vectors
hdr[0xD0:0xD4] = b"\xFF\xFF\xFF\xFF"
hdr[0xD4:0xEC] = b"BOOT MODE 1 DUMMY SBIC\x00\x00"
hdr[0xEC:0xF0] = b"\xFF\xFF\xFF\xFF"

image = bytes(hdr) + payload
print(f"Total BM1 eNVM image: {len(image)} bytes (payload={len(payload):#x})")

def ihex_rec(rectype, addr16, data):
    b = bytes([len(data), (addr16 >> 8) & 0xFF, addr16 & 0xFF, rectype]) + data
    chk = (-sum(b)) & 0xFF
    return ":" + b.hex().upper() + f"{chk:02X}\n"

lines = []
base = 0x20220000
cur_upper = None
for off in range(0, len(image), 16):
    addr = base + off
    upper = (addr >> 16) & 0xFFFF
    if upper != cur_upper:
        lines.append(ihex_rec(4, 0, struct.pack(">H", upper)))
        cur_upper = upper
    lines.append(ihex_rec(0, addr & 0xFFFF, image[off:off+16]))
lines.append(":00000001FF\n")
out_path.write_text("".join(lines), newline="\r\n")
print("Wrote", out_path, len(lines), "lines")
