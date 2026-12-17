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
    # 1. Clean HW reset
    pins(s, 0, 1); time.sleep(0.05); pins(s, 1, 1); time.sleep(0.2)
    # Check Reg 25 (Interrupt Mask) and Reg 26 (Interrupt Status)
    print(f"After HW reset: Reg25(IMASK)={rd(s,25):04X} Reg26(ISTAT)={rd(s,26):04X} Reg18(BYP)={rd(s,18):04X}")

    # 2. Switch cleanly to GMII->Cat5 (Reg 23 = 0x0A20) + Soft Reset (0x9140)
    wr(s, 23, 0x0A20)
    wr(s, 0, 0x9140)
    time.sleep(0.5)
    print(f"In GMII->Cat5:  r23={rd(s,23):04X} r0={rd(s,0):04X} BMSR={rd(s,1):04X}")

    # 3. Test Internal Loopback at 100M FD (BMCR=0x6100) and 1000M FD (BMCR=0x4140)
    for label, bmcr in [("Loopback 100M FD", 0x6100), ("Loopback 1000M FD", 0x4140), ("Loopback 10M FD", 0x4100)]:
        wr(s, 0, bmcr)
        time.sleep(0.5)
        b1, b2 = rd(s, 1), rd(s, 1)
        print(f"{label:20s} | r0={rd(s,0):04X} BMSR={b1:04X}->{b2:04X} Aux={rd(s,28):04X}")

    # 4. Test Forced Copper modes (NO loopback) on GMII->Cat5 (0x0A20) and Default SGMII->Cat5 (0xAA23)
    for mode_name, r23 in [("GMII->Cat5", 0x0A20), ("Default SGMII", 0xAA23)]:
        wr(s, 23, r23)
        wr(s, 0, 0x9140)  # apply r23 via soft reset
        time.sleep(0.3)
        for spd_name, bmcr in [("Forced 100M FD", 0x2100), ("Forced 10M FD", 0x0100), ("AutoNeg 10/100/1G", 0x1340)]:
            wr(s, 0, bmcr)
            time.sleep(3.0)
            b1, b2 = rd(s, 1), rd(s, 1)
            print(f"{mode_name:14s} {spd_name:18s} | r23={rd(s,23):04X} r0={rd(s,0):04X} BMSR={b1:04X}->{b2:04X} ANLPAR={rd(s,5):04X} Aux={rd(s,28):04X} | Win={eth()}")
