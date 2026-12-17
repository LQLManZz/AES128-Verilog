import re, sys, time, serial

def clean(s):
    return re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", s)

def run_stream(ser, cmd, timeout=300, fail_on=None):
    ser.reset_input_buffer()
    ser.write((cmd + "\r").encode())
    buf = ""
    t0 = time.time()
    last_print = t0
    while time.time() - t0 < timeout:
        d = ser.read(4096)
        if d:
            s = d.decode(errors="replace")
            buf += s
            now = time.time()
            if "\n" in s or now - last_print > 5.0:
                # Print compact progress
                tail = clean(s).replace("\r", " ")
                if tail.strip():
                    print(tail[-160:], flush=True)
                    last_print = now
            if fail_on and any(tok in buf for tok in fail_on):
                print(f"[FAIL-FAST] Saw error token in output", flush=True)
                ser.write(b"\x03")
                time.sleep(0.5)
                return False, buf
            if "RISC-V #" in buf[-40:]:
                return True, buf
        else:
            time.sleep(0.1)
    return False, buf

with serial.Serial("COM27", 115200, timeout=0.2) as ser:
    ser.write(b"\r")
    time.sleep(0.5)
    ser.read(4096)

    for c in [
        "setenv ipaddr 169.254.36.90",
        "setenv netmask 255.255.0.0",
        "setenv serverip 169.254.36.89",
        "setenv ethact ethernet@20110000",
        "setenv tftpblocksize 1468",
    ]:
        run_stream(ser, c, timeout=3)

    print("=== Starting TFTP download of disco_1bit.wic.gz (177 MiB) ===", flush=True)
    ok, out = run_stream(ser, "tftpboot 0x90000000 disco_1bit.wic.gz", timeout=300, fail_on=["T T T T", "Retry count exceeded", "TFTP error"])
    print("=== TFTP result ===", ok, flush=True)
    print(clean(out)[-600:], flush=True)
    if not ok or "Bytes transferred" not in out:
        sys.exit(2)

    print("=== Starting gzwrite mmc 0 0x90000000 $filesize (729 MiB -> 1-bit SD) ===", flush=True)
    t_gz = time.time()
    ok2, out2 = run_stream(ser, "gzwrite mmc 0 0x90000000 $filesize", timeout=900)
    print(f"=== gzwrite finished in {time.time()-t_gz:.1f}s, ok={ok2} ===", flush=True)
    print(clean(out2)[-1000:], flush=True)
    if not ok2 or "764624896" not in out2:
        sys.exit(3)
