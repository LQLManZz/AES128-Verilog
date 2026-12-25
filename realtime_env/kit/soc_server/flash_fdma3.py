# Flash a fabric job, wait for Linux on COM27, log in, set end0 IP.  python flash_fdma3.py <job>
import re, subprocess, sys, time, serial, os
job = sys.argv[1]
S = os.path.dirname(os.path.abspath(__file__))   # flash_job.tcl sits beside this file
ser = serial.Serial("COM27", 115200, timeout=0.2)
def clean(s): return re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", s)
def until(pats, timeout):
    buf, t0 = "", time.time()
    while time.time() - t0 < timeout:
        d = ser.read(4096)
        if d:
            buf += d.decode(errors="replace")
            for p in pats:
                if re.search(p, clean(buf)): return p, buf
    return None, buf
ser.reset_input_buffer()
fpe = r"C:\Microchip\Libero_SoC_2026.1\Libero_SoC\Designer\bin\FPExpress.exe"
r = subprocess.run([fpe, f"SCRIPT:{S}\\flash_job.tcl", f"SCRIPT_ARGS:{job} {S}\\fpexpress"], capture_output=True, text=True)
out = r.stdout + r.stderr
print("FPExpress exit", r.returncode, "PASSED" if "PASSED" in out.upper() else "", flush=True)
print("\n".join(l for l in out.splitlines() if re.search(r"PROGRAM|passed|fail|error|digest", l, re.I))[-1500:])
if r.returncode: sys.exit(1)
hit, log = until([r"login:", r"root@\S*#"], 180)
print("boot:", hit, flush=True)
if not hit: print(clean(log)[-2000:]); sys.exit(2)
if "login" in hit:
    ser.write(b"root\n"); hit, _ = until([r"root@\S*#", r"Password:"], 15)
    if hit == "Password:": ser.write(b"microchip\n"); until([r"root@\S*#"], 15)
ser.write(b"ip addr flush dev end0; ip addr add 169.254.36.90/16 dev end0; ip link set end0 up; sleep 3; ip -br addr show end0; echo __OK__\n")
print(clean(until([r"__OK__\r?\n"], 20)[1])[-300:])
