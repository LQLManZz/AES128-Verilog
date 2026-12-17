import pathlib, re, subprocess, threading, time, serial
from serial.tools import list_ports

base = pathlib.Path(__file__).resolve().parent
t0 = time.time()
r = subprocess.run([
    r"C:\Microchip\Libero_SoC_2026.1\Libero_SoC\Designer\bin\libero.exe",
    f"SCRIPT:{base / 'export_envm.tcl'}",
    f"LOGFILE:{base / 'export_envm.log'}",
])
print(f"Libero export_envm exit={r.returncode} in {time.time() - t0:.1f}s")
job = base / "hss_1bit_envm.job"
if r.returncode != 0 or not job.exists():
    log = base / "export_envm.log"
    if log.exists():
        print("\n".join(log.read_text(errors="replace").splitlines()[-45:]))
    raise SystemExit(1)

ports = {(p.serial_number or "?")[-1]: p.device for p in list_ports.comports() if (p.vid, p.pid) == (0x1514, 0x2008)}
sers = {k: serial.Serial(v, 115200, timeout=0.2) for k, v in ports.items() if k in "BC"}
buf = {k: "" for k in sers}
stop = threading.Event()
def reader():
    while not stop.is_set():
        for k, s in sers.items():
            d = s.read(4096)
            if d:
                buf[k] += d.decode(errors="replace")
th = threading.Thread(target=reader, daemon=True)
th.start()
try:
    t1 = time.time()
    r2 = subprocess.run([
        r"C:\Microchip\Libero_SoC_2026.1\Libero_SoC\Designer\bin\FPExpress.exe",
        f"SCRIPT:{base / 'flash_envm.tcl'}",
    ])
    print(f"FPExpress flash_envm exit={r2.returncode} in {time.time() - t1:.1f}s")
    if r2.returncode == 0:
        deadline = time.time() + 25
        sent = False
        while time.time() < deadline:
            if "Press a key to enter CLI" in buf.get("B", "") and not sent:
                sers["B"].write(b"\r")
                sent = True
            if ">> " in buf.get("B", ""):
                break
            time.sleep(0.3)
        time.sleep(0.5)
        sers["B"].write(b"ymodem\r")
        time.sleep(1.5)
        sers["B"].write(b"2")
        time.sleep(4.0)
        sers["B"].write(b"6")
        time.sleep(0.5)
        sers["B"].write(b"debug hexdump 0x20008200 64\r")
        time.sleep(1.0)
finally:
    stop.set()
    th.join()
    for s in sers.values():
        s.close()

for k in sorted(buf):
    clean = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", buf[k])
    lines = [l for l in clean.splitlines() if l.strip() and not set(l.strip()) <= {" ", "."}]
    print(f"=== CHANNEL {k} ({len(buf[k])} chars) ===")
    print("\n".join(lines[-45:]))
