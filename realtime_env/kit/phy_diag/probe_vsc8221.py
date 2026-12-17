import subprocess, time, serial

PHY = 0x0B

def mdio_read(ser, reg, phy=PHY):
    ser.reset_input_buffer()
    ser.write(bytes([0x52, phy, reg, 0, 0]))
    r = ser.read(2)
    assert len(r) == 2, f"timeout reading reg {reg}: got {r!r}"
    return (r[0] << 8) | r[1]

def mdio_write(ser, reg, val, phy=PHY):
    ser.reset_input_buffer()
    ser.write(bytes([0x57, phy, reg, (val >> 8) & 0xFF, val & 0xFF]))
    r = ser.read(2)
    assert r == b"OK", f"write reg {reg} failed: got {r!r}"

def set_pins(ser, resetn, txdis):
    mask = (int(bool(txdis)) << 1) | int(bool(resetn))
    ser.reset_input_buffer()
    ser.write(bytes([0x50, mask, 0, 0, 0]))
    r = ser.read(2)
    assert len(r) == 2 and r[0] == 0x50, f"set_pins failed: {r!r}"
    return r[1]

def win_eth():
    p = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "(Get-NetAdapter -Name 'Ethernet' | Select-Object -ExpandProperty Status) + ' ' + "
         "(Get-NetAdapter -Name 'Ethernet' | Select-Object -ExpandProperty LinkSpeed)"],
        capture_output=True, text=True,
    )
    return p.stdout.strip()

def dump_regs(ser, label):
    print(f"\n=== {label} | Windows Ethernet: {win_eth()} ===")
    regs = {r: mdio_read(ser, r) for r in range(32)}
    # Read BMSR twice (link status is latch-low)
    bmsr2 = mdio_read(ser, 1)
    for row in range(0, 32, 8):
        line = " ".join(f"{r:02d}:{regs[r]:04X}" for r in range(row, row + 8))
        print(" ", line)
    print(f"  BMCR(0)={regs[0]:04X} BMSR(1)={regs[1]:04X}->{bmsr2:04X} (link={bool(bmsr2 & 4)}, aneg_done={bool(bmsr2 & 0x20)})")
    print(f"  ID={regs[2]:04X}:{regs[3]:04X} ANAR(4)={regs[4]:04X} ANLPAR(5)={regs[5]:04X} 1000C(9)={regs[9]:04X} 1000S(10)={regs[10]:04X}")
    print(f"  ExtCtrl1(23)={regs[23]:04X} ExtCtrl2(24)={regs[24]:04X} Aux(28)={regs[28]:04X}")
    return regs, bmsr2

with serial.Serial("COM28", 115200, timeout=1.0) as ser:
    time.sleep(0.2)
    dump_regs(ser, "Default (resetn=1, txdis_sresetn=1)")

    # Test 1: toggle vsc_txdis_sresetn = 0 (TXDIS active-high -> 0 enables TX if in SFP mode!)
    st = set_pins(ser, resetn=1, txdis=0)
    print(f"\nSet pins resetn=1, txdis=0 -> state={st:#x}, waiting 4s...")
    time.sleep(4.0)
    dump_regs(ser, "After txdis_sresetn=0")

    # Test 2: back to txdis_sresetn=1 + hardware reset pulse
    set_pins(ser, resetn=0, txdis=1)
    time.sleep(0.1)
    set_pins(ser, resetn=1, txdis=1)
    time.sleep(0.2)
    # Try explicit VSC8221 SGMII-to-Cat5 init + software reset + auto-neg enable
    # Read ExtCtrl1(23) first, then try clear powerdown & restart ANEG
    ext1 = mdio_read(ser, 23)
    bmcr = mdio_read(ser, 0)
    print(f"\nAfter HW reset (txdis=1): BMCR={bmcr:04X}, ExtCtrl1(23)={ext1:04X}")
    mdio_write(ser, 0, 0x9140)  # Soft reset + Auto-Neg + 1000M FD
    time.sleep(4.0)
    dump_regs(ser, "After BMCR=0x9140 (resetn=1, txdis=1)")

    # Test 3: Also try ExtCtrl1=0xBC21 (SGMII-to-Cat5) + BMCR=0x9140 with txdis=0 and txdis=1
    for txdis in (0, 1):
        set_pins(ser, resetn=1, txdis=txdis)
        time.sleep(0.1)
        mdio_write(ser, 23, 0xBC21)
        mdio_write(ser, 0, 0x9140)
        time.sleep(4.0)
        dump_regs(ser, f"After ExtCtrl1=0xBC21 + BMCR=0x9140 (txdis={txdis})")
