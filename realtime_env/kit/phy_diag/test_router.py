import time, serial
from serial.tools import list_ports

PHY = 0x0B
ports = {(p.serial_number or "?")[-1]: p.device for p in list_ports.comports() if (p.vid, p.pid) == (0x1514, 0x2008)}
print("Kit ports:", ports)
port = ports.get("D")
assert port, "No FlashPro5 channel D found!"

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

def show(s, label):
    b1, b2 = rd(s, 1), rd(s, 1)
    print(f"{label:26s} | R0={rd(s,0):04X} BMSR={b1:04X}->{b2:04X} (link={bool(b2&4)},aneg={bool(b2&0x20)}) "
          f"LPA={rd(s,5):04X} 1GS={rd(s,10):04X} R23={rd(s,23):04X} Aux={rd(s,28):04X} DIS={rd(s,21):04X}")
    return b2

with serial.Serial(port, 115200, timeout=1.0) as s:
    time.sleep(0.2)
    b = show(s, "Power-on default w/router")
    if not (b & 4):
        wr(s, 28, 0x0004)
        wr(s, 0, 0x1340)
        time.sleep(3.5)
        b = show(s, "After R28=0004 + ANEG")
    if not (b & 4):
        wr(s, 23, 0x0A20)
        wr(s, 0, 0x9140)
        time.sleep(0.3)
        wr(s, 28, 0x0004)
        wr(s, 0, 0x1340)
        time.sleep(3.5)
        b = show(s, "GMII R23=0A20 + ANEG")
    if not (b & 4):
        wr(s, 25, 0xFFFF); _ = rd(s, 26)
        wr(s, 0, 0x0000)  # Forced 10M HD
        ups = 0
        for _ in range(20):
            time.sleep(0.1)
            if rd(s, 1) & 4:
                ups += 1
        show(s, f"Forced 10M HD (up={ups}/20)")
        wr(s, 0, 0x2000)  # Forced 100M HD
        ups100 = 0
        for _ in range(20):
            time.sleep(0.1)
            if rd(s, 1) & 4:
                ups100 += 1
        show(s, f"Forced 100M HD (up={ups100}/20)")
