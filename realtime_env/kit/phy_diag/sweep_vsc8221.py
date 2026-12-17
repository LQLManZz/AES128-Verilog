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

with serial.Serial("COM28", 115200, timeout=1.0) as s:
    pins(s, 0, 1)
    time.sleep(0.05)
    pins(s, 1, 1)
    time.sleep(0.15)
    wr(s, 31, 0x0001)
    ext = {r: rd(s, r) for r in range(16, 31)}
    wr(s, 31, 0x0000)
    print("Ext Page 1 (16E..30E):", " ".join(f"{r}E:{v:04X}" for r, v in ext.items()))

    tests = [
        ("GMII->Cat5 (0000)",     0x0A20, 0x9140),
        ("SGMII->Cat5 (1001,00)", 0x9A20, 0x9140),
        ("SGMII->Cat5 (1010,00)", 0xAA20, 0x9140),
        ("SGMII->Cat5 (1011,00)", 0xBA20, 0x9140),
        ("SGMII->Cat5 (1011,01)", 0xBA22, 0x9140),
        ("SGMII->Cat5 (1010,01)", 0xAA22, 0x9140),
        ("Mode 0001",             0x1A20, 0x9140),
        ("Mode 1100",             0xCA20, 0x9140),
        ("Forced 100FD GMII",     0x0A20, 0x2100),
    ]
    for name, r23, bmcr in tests:
        wr(s, 23, r23)
        wr(s, 0, bmcr)
        time.sleep(3.0)
        b1, b2 = rd(s, 1), rd(s, 1)
        r0, r5, r23_rb, r28 = rd(s, 0), rd(s, 5), rd(s, 23), rd(s, 28)
        e = eth()
        print(f"{name:22s} | r23={r23_rb:04X} r0={r0:04X} BMSR={b1:04X}->{b2:04X} ANLPAR={r5:04X} Aux={r28:04X} | Win={e}")
        if (b2 & 4) or "Up" in e:
            print(">>> LINK UP FOUND!! <<<")
            break
