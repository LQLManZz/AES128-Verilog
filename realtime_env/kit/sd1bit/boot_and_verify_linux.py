import re, subprocess, sys, threading, time, serial

def clean(s):
    return re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", s)

ser_b = serial.Serial("COM26", 115200, timeout=0.2)
ser_c = serial.Serial("COM27", 115200, timeout=0.2)

buf_b = []
stop_b = threading.Event()
def drain_b():
    while not stop_b.is_set():
        d = ser_b.read(4096)
        if d:
            buf_b.append(d.decode(errors="replace"))

tb = threading.Thread(target=drain_b, daemon=True)
tb.start()

def read_until(ser, patterns, timeout=90, echo_progress=True):
    buf = ""
    t0 = time.time()
    last_log = t0
    while time.time() - t0 < timeout:
        d = ser.read(4096)
        if d:
            s = d.decode(errors="replace")
            buf += s
            if echo_progress and (time.time() - last_log > 4.0):
                lines = [l for l in clean(buf).splitlines() if l.strip()]
                if lines:
                    print(f"  [{time.time()-t0:4.0f}s] {lines[-1][:110]}", flush=True)
                last_log = time.time()
            for p in patterns:
                if re.search(p, clean(buf)):
                    return p, buf
        else:
            time.sleep(0.1)
    return None, buf

def sh_cmd(ser, cmd, timeout=15):
    marker = f"__DONE_{int(time.time()*1000)%100000}__"
    ser.reset_input_buffer()
    ser.write(f"{cmd}; echo {marker}:$?\n".encode())
    hit, out = read_until(ser, [re.escape(marker) + r":\d+"], timeout=timeout, echo_progress=False)
    print(f"\n$ {cmd}")
    print(clean(out).strip())
    return hit is not None, out

try:
    print("Triggering JTAG cold-reset via FPExpress (13s) to boot Linux from SanDisk 64GB...", flush=True)
    ser_b.reset_input_buffer()
    ser_c.reset_input_buffer()
    fpe = r"C:\Microchip\Libero_SoC_2026.1\Libero_SoC\Designer\bin\FPExpress.exe"
    tcl = r"C:\Users\long5\.gemini\antigravity\brain\556835f1-3d7a-4103-8d6c-f704d86937b7\scratch\sd1bit\flash_envm.tcl"
    r = subprocess.run([fpe, f"SCRIPT:{tcl}"], capture_output=True, text=True)
    print(f"FPExpress exit={r.returncode}", flush=True)
    if r.returncode != 0:
        print(r.stdout[-500:], r.stderr[-500:])
        sys.exit(1)

    hit, boot_log = read_until(ser_c, [r"mpfs-disco-kit login:", r"login:", r"root@mpfs-disco-kit:~#"], timeout=120)
    print(f"=== Boot wait result: hit={hit} ===", flush=True)
    if not hit:
        print("=== COM26 (HSS) ===")
        print(clean("".join(buf_b))[-1500:])
        print("=== COM27 (Linux boot tail) ===")
        print(clean(boot_log)[-3000:])
        sys.exit(2)

    if hit and "login:" in hit:
        print("Logging in as root...", flush=True)
        ser_c.write(b"root\n")
        hit2, login_out = read_until(ser_c, [r"root@.*#", r"Password:"], timeout=15, echo_progress=False)
        if hit2 == r"Password:":
            ser_c.write(b"microchip\n")
            hit2, login_out2 = read_until(ser_c, [r"root@.*#"], timeout=15, echo_progress=False)
            login_out += login_out2
        print("Login output:", clean(login_out).strip()[:300], flush=True)

    # Verify RISC-V, DDR4, SD 1-bit, and bring up Ethernet
    sh_cmd(ser_c, "uname -a")
    sh_cmd(ser_c, "grep -c ^processor /proc/cpuinfo; grep -m1 ^isa /proc/cpuinfo")
    sh_cmd(ser_c, "free -m; df -h /")
    sh_cmd(ser_c, "dmesg | grep -iE 'mmc|sdhci|macb|vsc|phy|eth|link' | tail -n 35")
    sh_cmd(ser_c, "dd if=/dev/urandom of=/dev/shm/t1 bs=1M count=64 2>&1 && cp /dev/shm/t1 /dev/shm/t2 && cmp /dev/shm/t1 /dev/shm/t2 && echo DDR4_64MB_CMP_OK && rm -f /dev/shm/t1 /dev/shm/t2", timeout=30)
    sh_cmd(ser_c, "ip addr flush dev eth0; ip addr add 169.254.36.90/16 dev eth0; ip link set eth0 up; sleep 4; ip -br addr show eth0", timeout=15)
    sh_cmd(ser_c, "echo carrier=$(cat /sys/class/net/eth0/carrier 2>/dev/null) speed=$(cat /sys/class/net/eth0/speed 2>/dev/null) duplex=$(cat /sys/class/net/eth0/duplex 2>/dev/null)")
    sh_cmd(ser_c, "ss -tlnp 2>/dev/null || netstat -tlnp 2>/dev/null")
    sh_cmd(ser_c, "ping -c 3 -W 2 169.254.36.89 || true", timeout=15)
finally:
    stop_b.set()
    tb.join()
    ser_b.close()
    ser_c.close()
