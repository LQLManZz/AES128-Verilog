import struct, subprocess
from pathlib import Path

wic = Path("/mnt/c/Users/long5/Documents/TKVM/__ProjectHOC__/AES_Verilog/realtime_env/kitcheck/downloads/core-image-minimal-dev-mpfs-disco-kit.rootfs-20250328185614.wic")
with wic.open("rb") as f:
    f.seek(139264 * 512)
    p2 = f.read(8 * 1024 * 1024)

pos = 0
while True:
    idx = p2.find(b"\xd0\x0d\xfe\xed", pos)
    if idx == -1:
        break
    totalsize = struct.unpack(">I", p2[idx+4:idx+8])[0]
    if 1024 < totalsize < 200000:
        print(f"Found DTB in payload at offset {idx:#x}, size={totalsize}")
        dtb_path = Path("/tmp/uboot.dtb")
        dtb_path.write_bytes(p2[idx:idx+totalsize])
        r = subprocess.run(["dtc", "-I", "dtb", "-O", "dts", str(dtb_path)], capture_output=True, text=True)
        in_mmc = False
        for line in r.stdout.splitlines():
            if "mmc@" in line:
                in_mmc = True
            if in_mmc:
                print("  [MMC]", line.strip())
                if line.strip() == "};":
                    in_mmc = False
    pos = idx + 4

with wic.open("rb") as f:
    f.seek(8192 * 512)
    boot = f.read(64 * 1024 * 1024)
pos = 0
hits = []
while True:
    idx = boot.find(b"\xd0\x0d\xfe\xed", pos)
    if idx == -1:
        break
    totalsize = struct.unpack(">I", boot[idx+4:idx+8])[0]
    if 1024 < totalsize < 40_000_000:
        hits.append((idx, totalsize))
    pos = idx + 4
print("FDT magics in boot partition:", [(hex(a), s) for a, s in hits[:10]])
for idx, sz in hits:
    if 4000 < sz < 200000:
        dtb_path = Path("/tmp/linux.dtb")
        dtb_path.write_bytes(boot[idx:idx+sz])
        r = subprocess.run(["dtc", "-I", "dtb", "-O", "dts", str(dtb_path)], capture_output=True, text=True)
        if "mmc@" in r.stdout:
            print(f"--- Linux DTB in boot part at {idx:#x}, size={sz} ---")
            in_mmc = False
            for line in r.stdout.splitlines():
                if "mmc@" in line:
                    in_mmc = True
                if in_mmc:
                    print("  [MMC]", line.strip())
                    if line.strip() == "};":
                        in_mmc = False
PY_EOF = None
