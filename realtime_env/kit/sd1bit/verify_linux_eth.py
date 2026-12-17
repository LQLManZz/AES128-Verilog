import re, time, serial

def clean(s):
    return re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", s)

def sh(ser, cmd, timeout=15):
    marker = f"__M{int(time.time()*1000)%100000}__"
    ser.reset_input_buffer()
    ser.write(f"{cmd}; echo {marker}:$?\n".encode())
    buf = ""
    t0 = time.time()
    while time.time() - t0 < timeout:
        d = ser.read(4096)
        if d:
            buf += d.decode(errors="replace")
            if re.search(re.escape(marker) + r":\d+", clean(buf)):
                break
        else:
            time.sleep(0.05)
    print(f"$ {cmd}\n{clean(buf).strip()}\n")
    return buf

with serial.Serial("COM27", 115200, timeout=0.2) as ser:
    sh(ser, "ip -br addr show end0")
    sh(ser, "ip addr flush dev end0; ip addr add 169.254.36.90/16 dev end0; ip link set end0 up; sleep 1; ip -br addr show end0")
    sh(ser, "echo carrier=$(cat /sys/class/net/end0/carrier) speed=$(cat /sys/class/net/end0/speed) duplex=$(cat /sys/class/net/end0/duplex)")
    sh(ser, "cat /sys/kernel/debug/mmc0/ios 2>/dev/null || true")
    # Also persist a systemd-networkd link-local/static fallback? No, don't modify rootfs unless needed; test ping & SSH first
    sh(ser, "dd if=/dev/zero of=/root/.sd_bench bs=1M count=16 conv=fsync 2>&1; dd if=/root/.sd_bench of=/dev/null bs=1M 2>&1; rm -f /root/.sd_bench", timeout=30)
    sh(ser, "ping -c 3 -W 2 169.254.36.89 || true", timeout=15)
