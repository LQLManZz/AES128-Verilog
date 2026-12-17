import subprocess, time, serial

PHY = 0x0B

def rd(s, r):
    s.reset_input_buffer()
    s.write(bytes([0x52, PHY, r, 0, 0]))
    d = s.read(2)
    assert len(d) == 2, f"timeout rd({r})"
    return (d[0] << 8) | d[1]

def wr(s, r, v):
    s.reset_input_buffer()
    s.write(bytes([0x57, PHY, r, (v >> 8) & 0xFF, v & 0xFF]))
    assert s.read(2) == b"OK", f"fail wr({r},{v:#x})"

def pins(s, rst, txd):
    s.reset_input_buffer()
    s.write(bytes([0x50, (txd << 1) | rst, 0, 0, 0]))
    assert len(s.read(2)) == 2

def eth():
    p = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "$a = Get-NetAdapter -Name 'Ethernet'; \"$($a.Status) $($a.LinkSpeed)\""],
        capture_output=True, text=True,
    )
    return p.stdout.strip()

def set_mdix(s, mode):
    # mode: 'auto', 'mdi', 'mdix'
    wr(s, 31, 0x0001)
    v19 = rd(s, 19) & ~0x000C
    if mode == "mdi":
        v19 |= 0x0008
    elif mode == "mdix":
        v19 |= 0x000C
    wr(s, 19, v19)
    v19_rb = rd(s, 19)
    wr(s, 31, 0x0000)
    r18 = rd(s, 18)
    if mode == "auto":
        wr(s, 18, r18 & ~0x0020)
    else:
        wr(s, 18, r18 | 0x0020)
    return v19_rb, rd(s, 18)

with serial.Serial("COM28", 115200, timeout=1.0) as s:
    pins(s, 0, 1); time.sleep(0.05); pins(s, 1, 1); time.sleep(0.2)
    # Enable all interrupts in Reg 25 so Reg 26 latches any event
    wr(s, 25, 0xFFFF)
    _ = rd(s, 26)

    # Test A: Forced 10M FD across Auto / MDI / MDI-X
    for md in ("auto", "mdi", "mdix"):
        v19, v18 = set_mdix(s, md)
        wr(s, 0, 0x0100)  # Forced 10M FD
        time.sleep(2.5)
        b1, b2 = rd(s, 1), rd(s, 1)
        istat = rd(s, 26)
        print(f"Forced 10M FD  [{md:4s}] 19E={v19:04X} r18={v18:04X} | BMSR={b1:04X}->{b2:04X} Aux={rd(s,28):04X} ISTAT={istat:04X} | Win={eth()}")

    # Test B: Auto-Neg 10M-only (no 100M/1G), 100M-only (no 1G), and 1G across Auto / MDI / MDI-X
    for label, anar, g1000 in [
        ("ANEG 10M only ", 0x0061, 0x0000),
        ("ANEG 100M only", 0x01E1, 0x0000),
        ("ANEG 10/100/1G", 0x01E1, 0x0300),
    ]:
        for md in ("auto", "mdi", "mdix"):
            v19, v18 = set_mdix(s, md)
            wr(s, 4, anar)
            wr(s, 9, g1000)
            wr(s, 0, 0x1340)  # Enable + Restart ANEG
            time.sleep(2.5)
            b1, b2 = rd(s, 1), rd(s, 1)
            istat = rd(s, 26)
            print(f"{label} [{md:4s}] | BMSR={b1:04X}->{b2:04X} ANLPAR={rd(s,5):04X} ANER={rd(s,6):04X} Aux={rd(s,28):04X} ISTAT={istat:04X} | Win={eth()}")
