import re, threading, time, serial

def clean(s):
    return re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", s)

ser_b = serial.Serial("COM26", 115200, timeout=0.2)
ser_c = serial.Serial("COM27", 115200, timeout=0.2)

buf_b, buf_c = [], []
stop = threading.Event()
got_uboot = threading.Event()

def drain_b():
    while not stop.is_set():
        d = ser_b.read(4096)
        if d:
            buf_b.append(d.decode(errors="replace"))

def drain_c():
    text = ""
    sent_stop = False
    while not stop.is_set():
        d = ser_c.read(4096)
        if d:
            s = d.decode(errors="replace")
            buf_c.append(s)
            text += s
            if "Hit any key to stop autoboot" in text and not sent_stop:
                ser_c.write(b"\r\r\r")
                sent_stop = True
            if "=>" in text[-40:] or "RISC-V #" in text[-40:]:
                got_uboot.set()

tb = threading.Thread(target=drain_b, daemon=True)
tc = threading.Thread(target=drain_c, daemon=True)
tb.start(); tc.start()

try:
    ser_b.write(b"\r")
    time.sleep(0.5)
    # Check if we're at HSS prompt >>
    if ">>" in "".join(buf_b):
        print("Sending 'boot' to HSS on COM26...", flush=True)
        ser_b.write(b"boot\r")
    else:
        print("COM26 not at >>, trying CR on COM27...", flush=True)
        ser_c.write(b"\r")

    t0 = time.time()
    while time.time() - t0 < 20 and not got_uboot.is_set():
        time.sleep(0.2)

    if not got_uboot.is_set():
        # Try sending Enter on COM27 in case it's already at prompt
        ser_c.write(b"\r")
        time.sleep(1.0)

    print("=== HSS (COM26) ===")
    print(clean("".join(buf_b))[-2500:])
    print("=== U-Boot boot (COM27) ===")
    print(clean("".join(buf_c))[-2500:])

    # If at U-Boot prompt, probe mmc, bdinfo, mdio/mii
    if "=>" in clean("".join(buf_c))[-100:]:
        buf_c.clear()
        for cmd in ["mmc dev 0", "mmc info", "bdinfo", "mdio list", "mii info", "mii read b 0", "mii read b 1", "mii read b 17"]:
            ser_c.write((cmd + "\r").encode())
            time.sleep(0.6)
        time.sleep(0.8)
        print("=== U-Boot probe ===")
        print(clean("".join(buf_c)))
finally:
    stop.set()
    tb.join(); tc.join()
    ser_b.close(); ser_c.close()
