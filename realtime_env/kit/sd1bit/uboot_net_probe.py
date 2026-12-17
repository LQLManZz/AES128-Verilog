import re, time, serial

def clean(s):
    return re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", s)

def run_cmd(ser, cmd, wait=1.5, expect="RISC-V #"):
    ser.reset_input_buffer()
    ser.write((cmd + "\r").encode())
    out = ""
    t0 = time.time()
    while time.time() - t0 < wait:
        d = ser.read(4096)
        if d:
            out += d.decode(errors="replace")
            if expect in out:
                break
        else:
            time.sleep(0.05)
    print(f">>> {cmd}")
    print(clean(out).strip())
    return out

with serial.Serial("COM27", 115200, timeout=0.2) as ser:
    run_cmd(ser, "", wait=1.0)
    run_cmd(ser, "mmc dev 0", wait=2.0)
    run_cmd(ser, "mmc info", wait=2.0)
    run_cmd(ser, "bdinfo", wait=2.0)
    run_cmd(ser, "setenv ipaddr 169.254.36.90", wait=1.0)
    run_cmd(ser, "setenv netmask 255.255.0.0", wait=1.0)
    run_cmd(ser, "setenv serverip 169.254.36.89", wait=1.0)
    run_cmd(ser, "setenv ethact ethernet@20110000", wait=1.0)
    run_cmd(ser, "ping 169.254.36.89", wait=12.0)
    run_cmd(ser, "mdio list", wait=1.5)
    run_cmd(ser, "mii read b 0", wait=1.0)
    run_cmd(ser, "mii read b 1", wait=1.0)
    run_cmd(ser, "mii read b 17", wait=1.0)
