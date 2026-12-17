import time, serial

PHY = 0x0B

def rd(s, r):
    s.reset_input_buffer()
    s.write(bytes([0x52, PHY, r, 0, 0]))
    d = s.read(2)
    return (d[0] << 8) | d[1]

def wr(s, r, v):
    s.reset_input_buffer()
    s.write(bytes([0x57, PHY, r, (v >> 8) & 0xFF, v & 0xFF]))
    assert s.read(2) == b"OK"

def pins(s, rst, txd):
    s.reset_input_buffer()
    s.write(bytes([0x50, (txd << 1) | rst, 0, 0, 0]))
    assert len(s.read(2)) == 2

def wait_link(s, label, secs=5.0):
    t0 = time.time()
    up_at = None
    while time.time() - t0 < secs:
        b1, b2 = rd(s, 1), rd(s, 1)
        if b2 & 4:
            up_at = time.time() - t0
            break
        time.sleep(0.2)
    b1, b2 = rd(s, 1), rd(s, 1)
    print(f"{label:28s} | up_at={up_at if up_at is not None else '-':>5} | "
          f"R0={rd(s,0):04X} BMSR={b1:04X}->{b2:04X} LPA={rd(s,5):04X} 1GS={rd(s,10):04X} "
          f"R23={rd(s,23):04X} Aux={rd(s,28):04X} RXE={rd(s,19):04X} DIS={rd(s,21):04X}")

with serial.Serial("COM28", 115200, timeout=1.0) as s:
    # 1. Default R23=AA23 + Forced 100M HD (does SGMII default also lock at 100M?)
    pins(s, 0, 1); time.sleep(0.05); pins(s, 1, 1); time.sleep(0.2)
    wr(s, 0, 0x2000)
    wait_link(s, "Default AA23 Forced 100M HD", 5.0)

    # 2. Default R23=AA23 + Forced 100M FD
    wr(s, 0, 0x2100)
    wait_link(s, "Default AA23 Forced 100M FD", 5.0)

    # 3. Default R23=AA23 + Forced 10M HD
    wr(s, 0, 0x0000)
    wait_link(s, "Default AA23 Forced 10M HD", 5.0)

    # 4. Default R23=AA23 + ANEG 10/100 only (no 1000BASE-T: R9=0x0000!)
    wr(s, 4, 0x01E1)
    wr(s, 9, 0x0000)
    wr(s, 0, 0x1300)
    wait_link(s, "Default AA23 ANEG 10/100", 6.0)

    # 5. GMII R23=0A20 + ANEG 10/100 only (no 1000BASE-T: R9=0x0000!)
    wr(s, 23, 0x0A20); wr(s, 0, 0x9140); time.sleep(0.2)
    wr(s, 4, 0x01E1); wr(s, 9, 0x0000); wr(s, 0, 0x1300)
    wait_link(s, "GMII 0A21 ANEG 10/100", 6.0)

    # 6. GMII R23=0A20 + ANEG 10/100/1G (R9=0x0300)
    wr(s, 4, 0x01E1); wr(s, 9, 0x0300); wr(s, 0, 0x1340)
    wait_link(s, "GMII 0A21 ANEG 10/100/1G", 6.0)

    # 7. Default R23=AA23 + R23=BA20 (SGMII no C37 ANEG) + ANEG 10/100/1G
    wr(s, 23, 0xBA20); wr(s, 0, 0x9140); time.sleep(0.2)
    wr(s, 4, 0x01E1); wr(s, 9, 0x0300); wr(s, 0, 0x1340)
    wait_link(s, "SGMII BA21 ANEG 10/100/1G", 6.0)
