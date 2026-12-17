import subprocess, time, serial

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

def eth():
    p = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "$a = Get-NetAdapter -Name 'Ethernet'; \"$($a.Status) $($a.LinkSpeed)\""],
        capture_output=True, text=True,
    )
    return p.stdout.strip()

with serial.Serial("COM28", 115200, timeout=1.0) as s:
    pins(s, 0, 1); time.sleep(0.05); pins(s, 1, 1); time.sleep(0.2)
    wr(s, 23, 0x0A20); wr(s, 0, 0x9140); time.sleep(0.3)
    wr(s, 25, 0xFFFF); _ = rd(s, 26)

    for label, bmcr, r18 in [
        ("GMII 10M-HD auto-mdix", 0x0000, 0x0009),
        ("GMII 10M-HD no-mdix  ", 0x0000, 0x0029),
        ("GMII 10M-FD no-mdix  ", 0x0100, 0x0029),
        ("GMII 100M-HD auto    ", 0x2000, 0x0009),
        ("GMII 100M-HD no-mdix ", 0x2000, 0x0029),
    ]:
        wr(s, 18, r18)
        wr(s, 0, bmcr)
        ups = 0; last_b = 0; last_aux = 0; ists = []
        for i in range(25):
            time.sleep(0.1)
            b = rd(s, 1); ist = rd(s, 26); aux = rd(s, 28)
            if b & 4:
                ups += 1
            if ist:
                ists.append(f"{ist:04X}")
            last_b, last_aux = b, aux
        print(f"{label} | up={ups:2d}/25 BMSR={last_b:04X} Aux={last_aux:04X} ists={ists[:6]} | Win={eth()}")
