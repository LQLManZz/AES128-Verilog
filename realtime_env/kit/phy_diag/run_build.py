import pathlib, subprocess, time

base = pathlib.Path(__file__).resolve().parent
t0 = time.time()
r = subprocess.run([
    r"C:\Microchip\Libero_SoC_2026.1\Libero_SoC\Designer\bin\libero.exe",
    f"SCRIPT:{base / 'build_phy_diag.tcl'}",
    f"LOGFILE:{base / 'build.log'}",
])
print(f"Libero exit={r.returncode} in {time.time() - t0:.1f}s")
job = base / "phy_diag_top.job"
if r.returncode == 0 and job.exists():
    t1 = time.time()
    r2 = subprocess.run([
        r"C:\Microchip\Libero_SoC_2026.1\Libero_SoC\Designer\bin\FPExpress.exe",
        f"SCRIPT:{base / 'flash_phy_diag.tcl'}",
    ])
    print(f"FPExpress exit={r2.returncode} in {time.time() - t1:.1f}s")
else:
    log = base / "build.log"
    if log.exists():
        print("\n".join(log.read_text(errors="replace").splitlines()[-50:]))
