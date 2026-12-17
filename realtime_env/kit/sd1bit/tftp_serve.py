"""Minimal RFC 1350 + RFC 2348 (blksize) + RFC 2349 (tsize) + 16-bit wraparound TFTP server."""
import pathlib, socket, struct, sys, time

ROOT = pathlib.Path(sys.argv[1]).resolve()
BIND_IP = sys.argv[2] if len(sys.argv) > 2 else "0.0.0.0"
PORT = int(sys.argv[3]) if len(sys.argv) > 3 else 69

def serve_file(client_addr, filename, opts):
    path = (ROOT / pathlib.Path(filename).name).resolve()
    if not path.exists():
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.sendto(struct.pack("!HH", 5, 1) + b"File not found\x00", client_addr)
        sock.close()
        return
    data = path.read_bytes()
    blksize = min(int(opts.get("blksize", 512)), 1468)
    tsize = len(data)
    print(f"[TFTP] Serving {path.name} ({tsize} bytes, blksize={blksize}) to {client_addr}", flush=True)

    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind((BIND_IP, 0))
    s.settimeout(3.0)
    # Send OACK if options requested
    if opts:
        oack = bytearray(struct.pack("!H", 6))
        if "blksize" in opts:
            oack += b"blksize\x00" + str(blksize).encode() + b"\x00"
        if "tsize" in opts:
            oack += b"tsize\x00" + str(tsize).encode() + b"\x00"
        if "timeout" in opts:
            oack += b"timeout\x00" + opts["timeout"].encode() + b"\x00"
        for _ in range(5):
            s.sendto(oack, client_addr)
            try:
                pkt, addr = s.recvfrom(512)
                if addr == client_addr and struct.unpack("!HH", pkt[:4]) == (4, 0):
                    break
            except socket.timeout:
                continue

    t0 = time.time()
    total_blks = (tsize // blksize) + 1
    for idx in range(total_blks):
        blk16 = (idx + 1) & 0xFFFF
        chunk = data[idx * blksize : (idx + 1) * blksize]
        frame = struct.pack("!HH", 3, blk16) + chunk
        for attempt in range(8):
            s.sendto(frame, client_addr)
            try:
                while True:
                    pkt, addr = s.recvfrom(512)
                    if addr != client_addr:
                        continue
                    op, ack_blk = struct.unpack("!HH", pkt[:4])
                    if op == 4 and ack_blk == blk16:
                        break
                    if op == 5:
                        print(f"[TFTP] Client error: {pkt[4:]}", flush=True)
                        s.close()
                        return
                break
            except socket.timeout:
                if attempt == 7:
                    print(f"[TFTP] Timeout at block {idx+1}", flush=True)
                    s.close()
                    return
        if (idx + 1) % 10000 == 0 or (idx + 1) == total_blks:
            dt = max(time.time() - t0, 0.01)
            mb = ((idx + 1) * blksize) / 1048576
            print(f"[TFTP] {idx+1}/{total_blks} ({mb:.1f} MiB, {mb/dt:.1f} MiB/s)", flush=True)
    print(f"[TFTP] Completed {path.name} in {time.time() - t0:.1f}s!", flush=True)
    s.close()

srv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind((BIND_IP, PORT))
print(f"[TFTP] Listening on {BIND_IP}:{PORT}, serving {ROOT}", flush=True)
while True:
    pkt, addr = srv.recvfrom(1500)
    op = struct.unpack("!H", pkt[:2])[0]
    if op == 1:  # RRQ
        parts = pkt[2:].split(b"\x00")
        fname = parts[0].decode(errors="replace")
        opts = {}
        i = 2
        while i + 1 < len(parts) and parts[i]:
            opts[parts[i].decode().lower()] = parts[i + 1].decode()
            i += 2
        serve_file(addr, fname, opts)
