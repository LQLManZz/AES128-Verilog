import pathlib, re, threading, time, serial

def crc16_ccitt(data: bytes) -> int:
    crc = 0
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if (crc & 0x8000) else (crc << 1) & 0xFFFF
    return crc

def ymodem_send(tx_ser: serial.Serial, rx_ser: serial.Serial, data: bytes, filename: str = "uboot.bin"):
    SOH, STX, EOT, ACK, NAK, C = 0x01, 0x02, 0x04, 0x06, 0x15, 0x43

    def wait_byte(targets, timeout=15.0):
        deadline = time.time() + timeout
        seen = bytearray()
        while time.time() < deadline:
            b = rx_ser.read(1)
            if b:
                if b[0] in targets:
                    return b[0]
                seen.append(b[0])
        raise TimeoutError(f"Timeout waiting for {[hex(x) for x in targets]}, saw: {seen[-80:]!r}")

    def send_pkt(blk_num: int, payload: bytes, use_1k: bool):
        hdr = STX if use_1k else SOH
        sz = 1024 if use_1k else 128
        padded = payload.ljust(sz, b"\x00")
        crc = crc16_ccitt(padded)
        pkt = bytes([hdr, blk_num & 0xFF, (0xFF - (blk_num & 0xFF)) & 0xFF]) + padded + bytes([crc >> 8, crc & 0xFF])
        for attempt in range(10):
            tx_ser.write(pkt)
            tx_ser.flush()
            resp = wait_byte({ACK, NAK, C}, timeout=10.0)
            if resp == ACK:
                return
            if resp == C and blk_num == 0 and attempt == 0:
                continue
        raise RuntimeError(f"Block {blk_num} failed after retries")

    # Wait for HSS YMODEM banner to finish ("CTRL-C to cancel)\r\n"), then sync 'C' on COM26
    banner = bytearray()
    t_ban = time.time() + 15.0
    while time.time() < t_ban:
        b = rx_ser.read(1)
        if b:
            banner.append(b[0])
            if b"cancel)\r\n" in banner or b"cancel)\n" in banner:
                break
    wait_byte({C}, timeout=15.0)
    print("  Got sync 'C' on COM26! Streaming 746 blocks...", flush=True)
    meta = filename.encode() + b"\x00" + str(len(data)).encode() + b"\x00"
    send_pkt(0, meta, use_1k=False)

    total_blks = (len(data) + 1023) // 1024
    t0 = time.time()
    for i in range(total_blks):
        chunk = data[i * 1024 : (i + 1) * 1024]
        send_pkt(i + 1, chunk, use_1k=True)
        if (i + 1) % 100 == 0 or (i + 1) == total_blks:
            dt = time.time() - t0
            rate = ((i + 1) * 1024) / max(dt, 0.01) / 1024
            print(f"  YMODEM {i+1}/{total_blks} blocks ({(i+1)*100//total_blks}%, {rate:.1f} KiB/s)", flush=True)

    # End of transfer: HSS ACKs EOT, then expects empty Block 0 -> ACK
    tx_ser.write(bytes([EOT]))
    tx_ser.flush()
    resp = wait_byte({ACK, NAK}, timeout=10.0)
    if resp == NAK:
        tx_ser.write(bytes([EOT]))
        tx_ser.flush()
        wait_byte({ACK}, timeout=10.0)
    send_pkt(0, b"", use_1k=False)
    print(f"YMODEM transfer finished in {time.time() - t0:.1f}s!", flush=True)

base = pathlib.Path(__file__).resolve().parent
img = (base / "uboot_1bit_gpt.bin").read_bytes()
print(f"Loaded {len(img)} bytes from uboot_1bit_gpt.bin", flush=True)

# Open COM27 (Channel C = U-Boot console) in background drain, and COM26 (Channel B = HSS)
ser_c = serial.Serial("COM27", 115200, timeout=0.2)
buf_c = []
stop_c = threading.Event()
uboot_stop = threading.Event()
def drain_c():
    text = ""
    while not stop_c.is_set():
        d = ser_c.read(4096)
        if d:
            s = d.decode(errors="replace")
            buf_c.append(s)
            text += s
            if "Hit any key to stop autoboot" in text and not uboot_stop.is_set():
                ser_c.write(b"\r\r\r")
                uboot_stop.set()

th_c = threading.Thread(target=drain_c, daemon=True)
th_c.start()

try:
    with serial.Serial("COM26", 115200, timeout=0.5) as ser_b:
        ser_b.reset_input_buffer()
        ser_b.write(b"\x03")
        time.sleep(1.5)
        pre = ser_b.read(8192).decode(errors="replace")
        print("Initial COM26 state:", repr(pre[-120:]), flush=True)
        if "Select a number:" not in pre:
            ser_b.write(b"\r")
            time.sleep(0.5)
            pre += ser_b.read(4096).decode(errors="replace")
            if "Select a number:" not in pre:
                ser_b.write(b"ymodem\r")
                time.sleep(1.5)
                pre += ser_b.read(8192).decode(errors="replace")
        print("Menu ready, entering YMODEM Receive (option 3)...", flush=True)
        ser_b.reset_input_buffer()
        ser_b.write(b"3")
        ymodem_send(ser_b, ser_b, img, "uboot_1bit.bin")
        time.sleep(1.5)
        out = ser_b.read(8192).decode(errors="replace")
        print("HSS after YMODEM:", re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", out), flush=True)

        print("Writing to SanDisk 64GB via MMC Write (option 5)...", flush=True)
        ser_b.write(b"5")
        t_w = time.time()
        w_out = ""
        while time.time() - t_w < 60:
            d = ser_b.read(4096).decode(errors="replace")
            if d:
                w_out += d
                if "Select a number:" in w_out:
                    break
            time.sleep(0.2)
        print("HSS after MMC Write:", re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", w_out), flush=True)
        assert "Programming MMC ...  Success" in w_out or "Success" in w_out, "MMC Write failed!"

        print("Quitting utility (6) and rebooting into U-Boot...", flush=True)
        ser_b.write(b"6")
        time.sleep(0.8)
        ser_b.read(4096)
        ser_b.write(b"reset\r")

        # Wait up to 25s for U-Boot prompt on COM27
        t_b = time.time()
        hss_boot = ""
        while time.time() - t_b < 25:
            d = ser_b.read(4096).decode(errors="replace")
            if d:
                hss_boot += d
            if "=>" in "".join(buf_c):
                break
            time.sleep(0.2)
        print("=== HSS boot log (COM26) ===")
        print(re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", hss_boot)[-1500:])
finally:
    stop_c.set()
    th_c.join()
    ser_c.close()

print("=== U-Boot console (COM27) ===")
print(re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", "".join(buf_c))[-2500:])
