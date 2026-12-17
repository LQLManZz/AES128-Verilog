#!/usr/bin/env python3
import gzip, hashlib, struct, subprocess, zlib
from pathlib import Path

WIC_IN = Path("/mnt/c/Users/long5/Documents/TKVM/__ProjectHOC__/AES_Verilog/realtime_env/kitcheck/downloads/core-image-minimal-dev-mpfs-disco-kit.rootfs-20250328185614.wic")
OUT_DIR = Path("/mnt/c/Users/long5/.gemini/antigravity/brain/556835f1-3d7a-4103-8d6c-f704d86937b7/scratch/sd1bit")

def patch_dtb_1bit(dtb_bytes: bytes, label: str) -> bytes:
    """In-place patch of mmc@20008000 bus-width 4->1 and max-frequency 200MHz->25MHz inside an FDT blob."""
    buf = bytearray(dtb_bytes)
    # Parse FDT header
    magic, totalsize, off_struct, off_strings, off_rsv, ver, comp, boot_cpu, sz_strings, sz_struct = struct.unpack(">10I", buf[:40])
    assert magic == 0xD00DFEED and totalsize == len(buf), f"{label}: bad FDT header"
    strings = bytes(buf[off_strings : off_strings + sz_strings])

    def get_str(off):
        end = strings.index(b"\x00", off)
        return strings[off:end].decode()

    p = off_struct
    end_struct = off_struct + sz_struct
    stack = []
    patched_bw = 0
    patched_freq = 0
    while p < end_struct:
        tok = struct.unpack(">I", buf[p:p+4])[0]
        p += 4
        if tok == 1:  # FDT_BEGIN_NODE
            nul = buf.index(b"\x00", p)
            name = bytes(buf[p:nul]).decode()
            stack.append(name)
            p = (nul + 4) & ~3
        elif tok == 2:  # FDT_END_NODE
            stack.pop()
        elif tok == 3:  # FDT_PROP
            plen, nameoff = struct.unpack(">II", buf[p:p+8])
            p += 8
            pname = get_str(nameoff)
            if stack and stack[-1].startswith("mmc@20008000"):
                if pname == "bus-width" and plen == 4:
                    old = struct.unpack(">I", buf[p:p+4])[0]
                    assert old == 4, f"{label}: unexpected bus-width {old}"
                    buf[p:p+4] = struct.pack(">I", 1)
                    patched_bw += 1
                elif pname == "max-frequency" and plen == 4:
                    old = struct.unpack(">I", buf[p:p+4])[0]
                    buf[p:p+4] = struct.pack(">I", 25_000_000)
                    patched_freq += 1
                    print(f"  {label}: max-frequency {old} -> 25000000")
            p = (p + plen + 3) & ~3
        elif tok == 4:  # FDT_NOP
            pass
        elif tok == 9:  # FDT_END
            break
        else:
            raise ValueError(f"Unknown FDT token {tok:#x} at {p-4:#x}")

    assert patched_bw == 1, f"{label}: expected 1 bus-width patch, got {patched_bw}"
    # Verify via dtc
    tmp = Path(f"/tmp/{label}_1bit.dtb")
    tmp.write_bytes(buf)
    r = subprocess.run(["dtc", "-I", "dtb", "-O", "dts", str(tmp)], capture_output=True, text=True, check=True)
    assert "bus-width = <0x01>;" in r.stdout, f"{label}: dtc verify failed"
    print(f"  {label}: patched bus-width=1, max-freq=25MHz (dtc verified OK)")
    return bytes(buf)

def patch_hss_payload(p2_bytes: bytes) -> bytearray:
    """Patch U-Boot DTB inside HSS payload and update chunk CRC32 + headerCrc."""
    buf = bytearray(p2_bytes)
    magic, ver, hdr_len, hdr_crc, chunk_off, zi_off = struct.unpack("<IIQI4xQQ", buf[:40])
    assert magic == 0xB007C0DE, f"Bad HSS magic {magic:#x}"
    # Verify original header CRC32 (over sizeof(HSS_BootImage) == chunk_off, headerCrc zeroed)
    hdr_copy = bytearray(buf[:chunk_off])
    hdr_copy[16:20] = b"\x00\x00\x00\x00"
    calc_hdr_crc = zlib.crc32(hdr_copy) & 0xFFFFFFFF
    assert calc_hdr_crc == hdr_crc, f"Orig headerCrc mismatch: calc={calc_hdr_crc:#x} vs stored={hdr_crc:#x} (ver={ver}, chunk_off={chunk_off}, hdr_len={hdr_len})"
    print(f"HSS payload verified: magic={magic:#x}, ver={ver}, hdr_len={hdr_len}, chunk_off={chunk_off:#x}, orig_hdr_crc={hdr_crc:#x}")

    # Find and patch embedded U-Boot DTB
    dtb_off = buf.find(b"\xd0\x0d\xfe\xed")
    assert dtb_off != -1
    dtb_sz = struct.unpack(">I", buf[dtb_off+4:dtb_off+8])[0]
    new_dtb = patch_dtb_1bit(bytes(buf[dtb_off:dtb_off+dtb_sz]), "uboot")
    buf[dtb_off:dtb_off+dtb_sz] = new_dtb

    # Walk chunk descriptors (struct HSS_BootChunkDesc: uint32 owner + pad4 + uint64 load + uint64 exec + uint64 size + uint32 crc32 + pad4 = 40 bytes)
    # Wait: let's inspect chunk_off alignment & find actual chunk table entry matching original CRC!
    # First check original chunk descriptor layout
    orig = p2_bytes
    # Scan for chunks starting at chunk_off
    # sizeof(HSS_BootChunkDesc) on rv64: enum(4)+pad(4)+load(8)+exec(8)+size(8)+crc32(4)+pad(4) = 40 bytes
    pos = chunk_off
    chunk_data_off = hdr_len
    # Find where chunk table ends (size == 0)
    chunks = []
    while True:
        owner, load_a, exec_a, sz, crc = struct.unpack("<I4xQQQI4x", buf[pos:pos+40])
        if sz == 0:
            break
        chunks.append((pos, owner, load_a, exec_a, sz, crc))
        pos += 40
    # Chunk data starts right after chunk table + zi chunk table, actually check bootImageLength or match CRC!
    print(f"Found {len(chunks)} HSS chunk(s):")
    for cpos, owner, load_a, exec_a, sz, crc in chunks:
        # Locate chunk data by matching original CRC32 against orig[hdr_len:]
        # Wait: in HSS, chunk data starts at hdr_len! Let's check!
        c0 = zlib.crc32(orig[hdr_len : hdr_len + sz]) & 0xFFFFFFFF
        assert c0 == crc, f"Chunk CRC mismatch at hdr_len={hdr_len:#x}: calc={c0:#x} vs stored={crc:#x}"
        new_crc = zlib.crc32(buf[hdr_len : hdr_len + sz]) & 0xFFFFFFFF
        struct.pack_into("<I", buf, cpos + 32, new_crc)
        print(f"  Chunk owner={owner} load={load_a:#x} sz={sz} crc {crc:#x} -> {new_crc:#x}")
        hdr_len_next = hdr_len + sz

    # Recompute headerCrc (over chunk_off bytes)
    hdr_copy = bytearray(buf[:chunk_off])
    hdr_copy[16:20] = b"\x00\x00\x00\x00"
    new_hdr_crc = zlib.crc32(hdr_copy) & 0xFFFFFFFF
    struct.pack_into("<I", buf, 16, new_hdr_crc)
    print(f"  Updated HSS headerCrc {hdr_crc:#x} -> {new_hdr_crc:#x}")
    return buf

def build_minimal_gpt_uboot(payload: bytes) -> bytes:
    """Create minimal GPT disk image (LBA 0..33 + payload at LBA 34) for HSS YMODEM -> MMC Write."""
    # Trim trailing zero padding to 512-byte boundary (+ 4KB safety)
    payload_len = ((len(payload.rstrip(b"\x00")) + 4095) // 512) * 512
    payload_trimmed = payload[:payload_len]
    start_lba = 34
    end_lba = start_lba + (payload_len // 512) - 1
    # Use a 16 MB virtual disk size for backup LBA (HSS only reads primary GPT at LBA 1)
    total_lbas = 32768

    # Protective MBR (LBA 0)
    mbr = bytearray(512)
    mbr[446:462] = struct.pack("<B3sB3sII", 0x00, b"\x00\x02\x00", 0xEE, b"\xff\xff\xff", 1, total_lbas - 1)
    mbr[510:512] = b"\x55\xAA"

    # Partition entry 1 (LBA 2..33, 128 entries * 128 bytes = 16384 bytes)
    parts = bytearray(128 * 128)
    # HSS Payload Type GUID: 21686148-6449-6e6f-744e-656564454649 (mixed endian)
    type_guid = bytes.fromhex("4861682149646f6e744e656564454649")
    uniq_guid = bytes.fromhex("11223344556677889900aabbccddeeff")
    name_utf16 = "primary".encode("utf-16le").ljust(72, b"\x00")
    parts[0:128] = struct.pack("<16s16sQQQ72s", type_guid, uniq_guid, start_lba, end_lba, 0, name_utf16)
    parts_crc = zlib.crc32(parts) & 0xFFFFFFFF

    # GPT Header (LBA 1)
    gpt = bytearray(512)
    disk_guid = bytes.fromhex("aabbccddeeff00112233445566778899")
    struct.pack_into("<8sIIIIQQQQ16sQIII", gpt, 0,
        b"EFI PART", 0x00010000, 92, 0, 0,
        1, total_lbas - 1, 34, total_lbas - 34,
        disk_guid, 2, 128, 128, parts_crc)
    gpt_crc = zlib.crc32(gpt[:92]) & 0xFFFFFFFF
    struct.pack_into("<I", gpt, 16, gpt_crc)

    img = bytes(mbr) + bytes(gpt) + bytes(parts) + payload_trimmed
    print(f"Built minimal GPT+U-Boot image: {len(img)} bytes ({len(img)/1024:.1f} KiB), payload LBA {start_lba}..{end_lba}")
    return img

print("Reading source .wic ...")
wic = bytearray(WIC_IN.read_bytes())

# 1. Patch Part 2 (U-Boot HSS payload at LBA 139264, 8 MiB)
p2_off = 139264 * 512
p2_sz = 8 * 1024 * 1024
new_p2 = patch_hss_payload(bytes(wic[p2_off : p2_off + p2_sz]))
wic[p2_off : p2_off + p2_sz] = new_p2

# Save minimal GPT+U-Boot for YMODEM
uboot_gpt = build_minimal_gpt_uboot(bytes(new_p2))
(OUT_DIR / "uboot_1bit_gpt.bin").write_bytes(uboot_gpt)

# 2. Patch Part 1 (fitImage Linux DTB at boot_off + 0x55eed0, size 20028)
boot_off = 8192 * 512
fit_off = boot_off + 0x25000
fit_sz = 5502204
linux_dtb_off = boot_off + 0x55eed0
linux_dtb_sz = 20028

orig_linux_dtb = bytes(wic[linux_dtb_off : linux_dtb_off + linux_dtb_sz])
orig_sha = hashlib.sha256(orig_linux_dtb).digest()
print("Orig Linux DTB sha256:", orig_sha.hex())
fit_slice = wic[fit_off : fit_off + fit_sz]
sha_pos = fit_slice.find(orig_sha)
assert sha_pos != -1, "Could not find Linux DTB sha256 inside fitImage!"
assert fit_slice.find(orig_sha, sha_pos + 1) == -1, "Duplicate sha256 match!"

new_linux_dtb = patch_dtb_1bit(orig_linux_dtb, "linux")
new_sha = hashlib.sha256(new_linux_dtb).digest()
print("New  Linux DTB sha256:", new_sha.hex())
wic[linux_dtb_off : linux_dtb_off + linux_dtb_sz] = new_linux_dtb
wic[fit_off + sha_pos : fit_off + sha_pos + 32] = new_sha

# Verify patched fitImage contains updated sha256 word0 via dtc
Path("/tmp/fit_patched.itb").write_bytes(wic[fit_off : fit_off + fit_sz])
r = subprocess.run(["dtc", "-I", "dtb", "-O", "dts", "/tmp/fit_patched.itb"], capture_output=True, text=True, check=True)
w0 = f"0x{new_sha[:4].hex()}"
assert w0 in r.stdout, f"dtc did not show updated sha256 word {w0}!"
print("Patched fitImage verified OK with dtc!")

# 3. Compress patched .wic -> disco_1bit.wic.gz
gz_out = OUT_DIR / "disco_1bit.wic.gz"
print(f"Compressing patched .wic ({len(wic)/1048576:.1f} MiB) -> {gz_out} ...")
with gzip.open(gz_out, "wb", compresslevel=6) as f:
    f.write(wic)
print(f"DONE! {gz_out.name}: {gz_out.stat().st_size / 1048576:.1f} MiB")
