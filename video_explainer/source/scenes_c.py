"""Phần 4: realtime_env (Python ↔ FPGA) + tổng kết."""
import math
import random

import numpy as np
import skia

from engine import *
from framework import scene
from scenes_b import box, xor


# =====================================================================================  S18 OVERVIEW
_MENU = [
    "AES-GCM | UART 12 Mbaud | COM12 (kênh D)",
    " 1 Camera   2 Img   3 Raw text   0 Exit",
    "> 1",
    "Chạy trên [1 FPGA, 2 Sim] (1):",
    "Độ phân giải WxH (640x480):",
    "Chất lượng 1..100 (70):",
    "Cipherkey hex:",
    "IV hex:",
]
_LINKS = [("uart12m", "UART 12 Mbaud", "USB-C J4 · FT4232HL kênh D", "0,91 MB/s", "yellow"),
          ("uart2m", "UART 2 Mbaud", "adapter USB-UART ở J6", "0,17 MB/s", "muted"),
          ("spi30", "SPI 30 MHz", "FT232H ở J5", "3,16 MB/s", "cyan"),
          ("spi40", "SPI 40 MHz", "ESP32-S3 ở J5, PC qua Wi-Fi", "4,22 MB/s", "green")]


@scene("s18_env", 4, "realtime_env: chạy IP trên kit thật", "realtime_env/main.py", beats=[
    "{y:realtime_env} đưa IP lên kit {c:PolarFire SoC Discovery} và điều khiển từ PC bằng Python.",
    "Một điểm vào duy nhất: {y:python main.py} — menu chọn Camera, Ảnh hoặc Raw text.",
    ("Bốn đường truyền; mặc định là {c:UART 12 Mbaud} qua cổng USB-C của kit.", 1.0),
    "Chưa có kit? {g:--sim model / rtl / emu}: software model, QuestaSim, hoặc giả lập theo tốc độ đo được.",
])
def s18(c, t, B, D):
    a = ap(t, B[0], 0.5)
    # PC
    card(c, 96, 240, 600, 470, "cyan", a, 0)
    text(c, "PC · Python host", 126, 282, 24, "cyan", "Bold", False, a)
    m = ap(t, B[1], 0.5)
    c.drawRRect(rrect(120, 300, 552, 390, 10), paint(col(0x0C0E18, a)))
    for i, ln in enumerate(_MENU):
        la = ap(t, B[1] + 0.2 + i * 0.18, 0.3)
        text(c, ln, 140, 336 + i * 42, 19, "green" if i == 0 else ("yellow" if ln.startswith(">") else "text"),
             "Regular", True, la, rich=False)
    if m > 0 and (t * 2) % 2 < 1.2:
        c.drawRect(skia.Rect.MakeXYWH(140 + 10.8 * 7, 336 + 7 * 42 - 18, 11, 22), paint(col("text", m)))
    # FPGA
    card(c, 1380, 240, 444, 470, "yellow", a, 0.3 * a)
    text(c, "FPGA · MPFS095T", 1410, 282, 24, "yellow", "Bold", False, a)
    box(c, 1410, 310, 384, 90, "aes_gcm_engine", a, "yellow", 21, sub="parser · FSM · builder")
    box(c, 1410, 430, 384, 90, "AES_GCM / AES_256_GCM", a, "cyan", 21, sub="lõi RTL ở Phần 2–3")
    text(c, "clk 50 MHz · UART 120 MHz", 1602, 570, 18, "muted", "Medium", True, a, "center")
    text(c, "PolarFire SoC Discovery Kit", 1602, 680, 18, "muted", "SemiBold", False, a, "center")
    # links
    for i, (key, name, hw, spd, cn) in enumerate(_LINKS):
        la = ap(t, B[2] + i * 0.3, 0.5)
        y = 290 + i * 104
        on = i == 0
        arrow(c, [(700, y + 62), (1376, y + 62)], cn, la, 4 if on else 2, la * (1 if on else 0.6), head=10)
        if on and la > 0.9:
            flow(c, [(700, y + 62), (1374, y + 62)], t, "yellow", 1, 260, 80, 4)
        chip(c, f"--link {key}", 730, y - 8, 18, cn, la, fill=cn if on else None)
        text(c, name, 940, y + 12, 19, "text", "Bold", False, la)
        text(c, hw, 940, y + 40, 16, "muted", "Medium", False, la)
        text(c, spd, 1350, y + 12, 19, cn, "Bold", True, la, "right")
    s = ap(t, B[3], 0.5)
    if s > 0:
        for i, (k, d) in enumerate((("model", "Software model, không ràng buộc thời gian"),
                                    ("rtl", "QuestaSim chạy RTL thật, đúng tốc độ link"),
                                    ("emu", "Model trả lời theo lịch đo được của link"))):
            ia = ap(t, B[3] + 0.2 + i * 0.25, 0.4)
            x = 96 + i * 580
            card(c, x, 740, 560, 100, "green", ia, 0)
            text(c, f"--sim {k}", x + 28, 782, 24, "green", "Bold", True, ia)
            text(c, d, x + 28, 816, 18, "muted", "Medium", False, ia)


# =====================================================================================  S19 FPGA WRAPPER
@scene("s19_wrapper", 4, "Phía FPGA: aes_gcm_engine", "realtime_env/rtl/common/", beats=[
    "Phía FPGA: {y:aes_gcm_engine} bọc lõi AES_GCM và không phụ thuộc đường truyền (UART hay SPI).",
    ("UART chạy ở {c:120 MHz} từ PLL (10 xung/bit ở 12 Mbaud); lõi ở {y:50 MHz}. Byte qua miền clock bằng {c:toggle synchronizer}.", 1.0),
    "{g:RX FIFO 2048 byte} cho phép PC gửi liền nhiều message mà không phải chờ từng ACK.",
    ("{c:packet_parser} tách gói → FSM nạp Key/IV/AAD/PT vào lõi → {c:packet_builder} đóng gói Ciphertext, Tag, Verify.", 1.0),
])
def s19(c, t, B, D):
    a = ap(t, B[0], 0.5)
    k = ap(t, B[1], 0.5)
    # clock domains
    c.drawRRect(rrect(96, 236, 330, 600, 16), paint(col("cyan", 0.07 * max(k, a * 0.4))))
    c.drawRRect(rrect(96, 236, 330, 600, 16), paint(col("cyan", 0.6 * max(k, a * 0.4)), 1.5))
    text(c, "clk_uart 120 MHz", 261, 268, 19, "cyan", "Bold", True, max(k, a * 0.5), "center")
    c.drawRRect(rrect(450, 236, 1374, 600, 16), paint(col("yellow", 0.05 * max(k, a * 0.4))))
    c.drawRRect(rrect(450, 236, 1374, 600, 16), paint(col("yellow", 0.5 * max(k, a * 0.4)), 1.5))
    text(c, "clk 50 MHz · aes_gcm_engine", 1137, 268, 19, "yellow", "Bold", True, max(k, a * 0.5), "center")
    # RX path (top)
    box(c, 126, 320, 270, 80, "uart_rx", a, "cyan", 22, sub="8N1, lấy mẫu giữa bit")
    box(c, 126, 600, 270, 80, "uart_tx", a, "cyan", 22, sub="8N1")
    box(c, 312, 456, 260, 80, "uart_cdc_link", k, "cyan", 20, sub="toggle synchronizer")
    arrow(c, [(396, 360), (442, 360), (442, 454)], "cyan", k, 2, k, head=8)
    arrow(c, [(442, 538), (442, 640), (398, 640)], "cyan", k, 2, k, head=8)
    f = ap(t, B[2], 0.5)
    box(c, 610, 320, 250, 80, "RX FIFO", max(a * 0.6, f), "green", 22, glow=0.5 * f * (1 - ap(t, B[3], 0.4)),
        sub="byte_fifo · 2048 B")
    arrow(c, [(572, 470), (590, 470), (590, 360), (608, 360)], "muted", a, 2, a, head=8)
    if f > 0:
        n = int(18 + 10 * math.sin(t * 1.3))
        for q in range(24):
            c.drawRect(skia.Rect.MakeXYWH(624 + q * 9.5, 386, 7, 8), paint(col("green" if q < n else "line", f)))
    p = ap(t, B[3], 0.5)
    box(c, 900, 320, 260, 80, "packet_parser", max(a * 0.6, p), "yellow", 21, sub="CMD · LEN · PAYLOAD")
    arrow(c, [(860, 360), (898, 360)], "muted", a, 2, a, head=8)
    # engine FSM
    card(c, 1200, 300, 590, 260, "yellow", max(a * 0.6, p), 0.3 * p, fill=0x141729)
    text(c, "Wrapper FSM", 1230, 338, 20, "yellow", "Bold", True, max(a * 0.6, p))
    states = ["WRAP_IDLE", "START_KEY_IV", "STREAM_AAD", "STREAM_PT", "WAIT_PIPELINE", "SEND_CT", "SEND_TAG",
              "SEND_VERIFY"]
    cur = int((t * 1.6) % len(states)) if p > 0.5 else -1
    for i, s_ in enumerate(states):
        x = 1230 + (i % 2) * 280
        y = 360 + (i // 2) * 46
        on = i == cur
        c.drawRRect(rrect(x, y, 260, 36, 18), paint(col("yellow", (0.9 if on else 0.12) * max(a * 0.6, p))))
        text(c, s_, x + 130, y + 25, 17, "bg" if on else "text", "Bold", True, max(a * 0.6, p), "center")
    arrow(c, [(1160, 360), (1198, 360)], "muted", a, 2, a, head=8)
    box(c, 1340, 640, 330, 90, "AES_GCM", a, "cyan", 24, glow=0.3 * a, sub="hoặc AES_256_GCM (KEY_BITS)")
    arrow(c, [(1450, 560), (1450, 638)], "yellow", a, 3, a, head=9)
    arrow(c, [(1560, 638), (1560, 560)], "green", a, 3, a, head=9)
    box(c, 900, 640, 260, 80, "packet_builder", max(a * 0.6, p), "yellow", 21, sub="0x90 · 0x91 · 0x92")
    arrow(c, [(1340, 685), (1162, 685)], "muted", a, 2, a, head=8)
    arrow(c, [(898, 680), (580, 680), (580, 520), (574, 520)], "muted", a, 2, a, head=8)
    text(c, "led_busy · led_done", 1505, 790, 17, "muted", "Medium", True, a, "center")
    if p > 0.9:
        flow(c, [(860, 360), (898, 360)], t, "yellow", 1, 120, 40, 3)
        flow(c, [(1340, 685), (1164, 685)], t, "green", 1, 120, 50, 3)


# =====================================================================================  S20 PROTOCOL
_CMDS = [["Opcode", "Lệnh (PC → FPGA)", "Payload"], ["0x01", "LOAD_KEY", "16 / 32 B"], ["0x02", "LOAD_IV", "12 B"],
         ["0x03", "LOAD_AAD", "16·M B"], ["0x04", "LOAD_PLAINTEXT", "16·P B"], ["0x05", "START_ENCRYPT", "0"],
         ["0x06", "LOAD_TAG_REF", "16 B"], ["0x07", "START_DECRYPT", "0"]]
_RESP = [["Opcode", "Phản hồi (FPGA → PC)", "Payload"], ["0x81–0x85", "ACK_KEY … ACK_TAG_REF", "0"],
         ["0x90", "CIPHERTEXT", "16·P B"], ["0x91", "AUTH_TAG", "16 B"], ["0x92", "VERIFY_RESULT", "1 B"],
         ["0xE0", "ERR_UNKNOWN_CMD", "1 B"], ["0xE1", "ERR_LEN_MISMATCH", "1 B"], ["0xE2", "ERR_TIMEOUT", "1 B"]]


@scene("s20_protocol", 4, "Giao thức nhị phân", "realtime_env/docs/protocol.md  ·  host/protocol.py", beats=[
    "Giao thức nhị phân đơn giản: {y:[CMD] [LENGTH] [PAYLOAD]}, giá trị mật mã gửi byte cao trước.",
    ("Lệnh từ PC: nạp Key, IV, AAD, Plaintext, Tag tham chiếu, rồi {y:START_ENCRYPT} hoặc {y:START_DECRYPT}.", 1.0),
    ("FPGA trả: ACK, {c:0x90 CIPHERTEXT}, {g:0x91 AUTH_TAG}, {y:0x92 VERIFY_RESULT}, hoặc mã lỗi 0xE0–0xE2.", 1.0),
    "Mỗi message tối đa {y:15 khối = 240 byte}: LENGTH chỉ có 8 bit.",
    "Giải mã sai Tag → FPGA {r:giữ lại plaintext}, chỉ trả AUTH_TAG và VERIFY = 0x00.",
])
def s20(c, t, B, D):
    a = ap(t, B[0], 0.5)
    hi = ap(t, B[3], 0.4) * (1 - ap(t, B[4], 0.4))
    bitbar(c, 360, 236, [("CMD", 8, "yellow", 30, "1 byte"), ("LENGTH", 8, "cyan", 30, "1 byte"),
                         ("PAYLOAD", 64, "green", 64, "LENGTH byte (0 … 255)")], 9.0, t, B[0] + 0.2, h=56, size=20)
    if hi > 0:
        chip(c, "≤ 240 B = 15 × 16", 1060, 300, 18, "yellow", hi, fill="yellow")
    table(c, 96, 360, [150, 420, 280], _CMDS, t, B[1], 52, 21, ap(t, B[1], 0.4), "yellow",
          mono_cols=(0, 1, 2), hl_row=None)
    table(c, 990, 360, [170, 400, 264], _RESP, t, B[2], 52, 21, ap(t, B[2], 0.4), "cyan", mono_cols=(0, 1, 2))
    r = ap(t, B[4], 0.5)
    if r > 0:
        card(c, 96, 790, 1728, 76, "red", r, 0.4 * r, fill=0x2A1820)
        text(c, "START_DECRYPT + tag sai  →  0x91 AUTH_TAG, 0x92 VERIFY_RESULT = 0x00   (không có 0x90 CIPHERTEXT)",
             960, 838, 22, "text", "SemiBold", True, r, "center")


# =====================================================================================  S21 build_packet
_PROTO = [
    "def build_packet(cmd: int, payload: bytes = b\"\") -> bytes:",
    "    length = len(payload)",
    "    if length > 255:",
    "        raise ValueError(\"Payload length exceeds 255 bytes\")",
    "    return bytes([cmd, length]) + payload",
    "",
    "def parse_packets(stream: bytes) -> List[Tuple[int, bytes]]:",
    "    packets = []",
    "    pos = 0",
    "    while pos < len(stream):",
    "        cmd, length = stream[pos], stream[pos + 1]",
    "        payload = stream[pos + 2:pos + 2 + length]",
    "        packets.append((cmd, payload))",
    "        pos += 2 + length",
    "    return packets",
]
_IV = "cafebabefacedbaddecaf888"


@scene("s21_py_protocol", 4, "Python cơ bản: đóng gói một packet", "realtime_env/host/protocol.py", beats=[
    "Bắt đầu với {y:host/protocol.py}: nơi định nghĩa opcode và cách đóng gói.",
    ("{g:build_packet}: bytes([cmd, length]) tạo 2 byte đầu, dấu {y:+} nối thêm payload.", 1.0),
    ("Ví dụ gói LOAD_IV: {y:02} {c:0C} + 12 byte IV.", 1.0),
    ("{g:parse_packets} làm ngược lại: đọc 2 byte đầu, cắt đúng LENGTH byte payload, lặp đến hết luồng.", 1.5),
])
def s21(c, t, B, D):
    a = ap(t, B[0], 0.5)
    hl = (0, 4) if t < B[3] else (9, 13)
    hla = ap(t, B[1], 0.4)
    code(c, 96, 236, 900, _PROTO, "py", t, B[0] + 0.2, "protocol.py (rút gọn)", 19, a, hl=hl, hl_alpha=hla, lh=1.45,
         stagger=0.04)
    # explanation cards
    e = ap(t, B[1], 0.5)
    if e > 0:
        card(c, 1040, 236, 784, 200, "green", e, 0)
        text(c, "Đọc từng dòng", 1070, 276, 22, "green", "Bold", False, e)
        rows = ["len(payload)  → số byte của payload", "bytes([a, b]) → tạo dãy 2 byte từ 2 số",
                "x + y         → nối hai dãy byte", "raise …       → báo lỗi nếu quá 255 byte"]
        for i, r in enumerate(rows):
            text(c, r, 1070, 318 + i * 30, 18, "text", "Medium", True, ap(t, B[1] + 0.3 + i * 0.3, 0.4), rich=False)
    x = ap(t, B[2], 0.5)
    if x > 0:
        text(c, "build_packet(0x02, iv)  →", 1040, 486, 20, "yellow", "SemiBold", True, x)
        bts = ["02", "0c"] + [_IV[i:i + 2] for i in range(0, 24, 2)]
        for i, b in enumerate(bts):
            ba = ap(t, B[2] + 0.3 + i * 0.06, 0.3)
            cn = "yellow" if i == 0 else ("cyan" if i == 1 else "green")
            col_ = i % 7
            row = i // 7
            xx = 1040 + col_ * 108
            yy = 510 + row * 70
            card(c, xx, yy, 96, 56, cn, ba, 0, fill=0x161A2E, r=8)
            text(c, b, xx + 48, yy + 37, 24, cn, "Medium", True, ba, "center", rich=False)
        text(c, "CMD", 1088, 666, 16, "yellow", "Bold", True, x, "center")
        text(c, "LENGTH = 12", 1196, 666, 16, "cyan", "Bold", True, x, "center")
        text(c, "PAYLOAD: 12 byte IV", 1500, 666, 16, "green", "Bold", True, x, "center")
    p = ap(t, B[3], 0.5)
    if p > 0:
        card(c, 1040, 700, 784, 140, "cyan", p, 0.3 * p)
        text(c, "stream[pos : pos + n]  → cắt n byte bắt đầu từ pos", 1070, 748, 18, "text", "Medium", True, p)
        text(c, "pos += 2 + length      → nhảy sang gói kế tiếp", 1070, 784, 18, "text", "Medium", True, p)
        text(c, "kết quả: danh sách (cmd, payload)", 1070, 820, 18, "muted", "Medium", True, p)


# =====================================================================================  S22 build_tx
_BTX = [
    "chunk_bytes = chunk_blocks * BLOCK_BYTES",
    "pieces = [data[i:i + chunk_bytes]",
    "          for i in range(0, len(data), chunk_bytes)]",
    "packets = [(CMD_LOAD_KEY, key)]",
    "for index, piece in enumerate(pieces):",
    "    packets.append((CMD_LOAD_IV, advance_iv(iv, index)))",
    "    if index == 0 and aad:",
    "        packets.append((CMD_LOAD_AAD, aad))",
    "    packets.append((CMD_LOAD_PLAINTEXT, zero_pad(piece)))",
    "    packets.append((CMD_START_ENCRYPT, b\"\"))",
    "return packets",
]


@scene("s22_build_tx", 4, "Chia dữ liệu lớn thành nhiều thông điệp", "realtime_env/host/framing.py · build_tx()", beats=[
    "{y:host/framing.py}: dữ liệu lớn (ảnh, khung video) được chia thành các {c:chunk 240 byte}.",
    "List comprehension cắt dữ liệu: {c:data[i : i + 240]} với i = 0, 240, 480, …",
    "Mỗi chunk là một thông điệp GCM riêng, IV riêng: {y:advance_iv} cộng chỉ số chunk vào 32 bit cuối.",
    "AAD chỉ đi cùng chunk đầu; chunk cuối được {g:zero_pad} cho đủ khối 16 byte.",
    ("Kết quả là danh sách gói: KEY, rồi lặp {c:IV → (AAD) → PLAINTEXT → START_ENCRYPT}.", 1.0),
])
def s22(c, t, B, D):
    a = ap(t, B[0], 0.5)
    # data bar
    text(c, "ảnh 640 × 480 × 3 = 921 600 byte", 96, 250, 20, "text", "SemiBold", True, a)
    W_ = 1728
    c.drawRRect(rrect(96, 266, W_ * ap(t, B[0] + 0.2, 0.8), 50, 8), paint(col("cyan", 0.25 * a)))
    c.drawRRect(rrect(96, 266, W_, 50, 8), paint(col("cyan", 0.8 * a), 1.5))
    s = ap(t, B[1], 0.8)
    n = 24
    for k in range(1, n):
        x = 96 + k * W_ / n
        if s * n > k:
            c.drawLine(x, 262, x, 320, paint(col("yellow", a), 2))
    if s > 0:
        text(c, "… 3 840 chunk", 1824, 250, 18, "yellow", "SemiBold", True, s, "right")
    # code
    hl = [(0, 2), (0, 2), (5, 5), (6, 8), (3, 10)]
    bi = max(i for i in range(5) if t >= B[i]) if t >= B[0] else 0
    code(c, 96, 360, 980, _BTX, "py", t, B[0] + 0.4, "framing.py · build_tx (rút gọn)", 19, a, hl=hl[bi], hl_alpha=ap(t, B[1], 0.4),
         lh=1.45, stagger=0.04)
    # message list
    m = ap(t, B[2], 0.5)
    if m > 0:
        for i in range(4):
            ia = ap(t, B[2] + 0.2 + i * 0.3, 0.4)
            y = 360 + i * 116
            card(c, 1110, y, 714, 100, "yellow" if i == 0 else "cyan", ia, 0, fill="card")
            text(c, f"chunk {i}", 1134, y + 36, 19, "yellow", "Bold", True, ia)
            text(c, f"IV = …decaf{0x888 + i:03x}", 1260, y + 36, 19, "text", "Medium", True, ia, rich=False)
            pk = ["IV"] + (["AAD"] if i == 0 else []) + ["PT 240 B", "START"]
            pa = ap(t, B[4] + i * 0.2, 0.4) if t > B[3] else 0
            aad = ap(t, B[3], 0.4) if i == 0 else 0
            xx = 1134
            for p in pk:
                cn = {"IV": "cyan", "AAD": "yellow", "START": "green"}.get(p, "text")
                al = aad if p == "AAD" else max(pa, 0.0)
                if p == "PT 240 B" and i == 3 and t > B[3]:
                    p = "PT + zero_pad"
                    al = max(al, ap(t, B[3] + 0.6, 0.4))
                w_, _ = chip(c, p, xx, y + 52, 16, cn if cn != "text" else "muted", ia * max(al, 0.0) if al else 0)
                xx += w_ + 10 if al else 0


# =====================================================================================  S23 links / transports
_STREAM = [
    "while sent < len(units) and (sent == index or",
    "        (sent - index < window",
    "         and unread + reply_bytes(units[sent]) <= budget)):",
    "    burst += units[sent]",
    "    unread += reply_bytes(units[sent])",
    "    sent += 1",
    "client.send_stream(b\"\".join(build_packet(c, p) for c, p in burst))",
]


@scene("s23_links", 4, "Gửi theo cửa sổ & thư viện từng đường truyền", "realtime_env/host/links.py", beats=[
    "{y:host/links.py} không gửi một gói rồi đứng chờ: tối đa {c:32 message} được “bay” cùng lúc.",
    ("Riêng UART: phản hồi chưa đọc không vượt {y:1900 byte} — vì FT4232HL chỉ đệm 2 KB và không có flow control.", 1.0),
    ("Mỗi đường truyền một thư viện: {c:pyserial} (UART), {c:pyftdi} (SPI qua FT232H), {c:socket} TCP (ESP32).", 1.5),
    "ESP32-S3 phát Wi-Fi riêng, nhận TCP cổng {y:5001} và đẩy ra {c:SPI 40 MHz} tới FPGA (firmware C, ESP-IDF).",
])
def s23(c, t, B, D):
    a = ap(t, B[0], 0.5)
    # window strip
    text(c, "message đã gửi, chờ phản hồi (window = 32)", 96, 250, 19, "muted", "SemiBold", False, a)
    frac = ease_in_out((t * 2.0) % 1.0)
    c.save()
    c.clipRect(skia.Rect.MakeXYWH(90, 260, 1740, 52))
    for k in range(50):
        x = 96 + (k - frac) * 36
        cn = "green" if k < 8 else ("yellow" if k < 40 else "line")
        if k == 40:
            cn = "yellow" if frac > 0.5 else "line"
        if k == 8:
            cn = "green" if frac > 0.5 else "yellow"
        c.drawRRect(rrect(x, 266, 30, 40, 5), paint(col(cn, (0.8 if cn != "line" else 0.6) * a)))
    c.restore()
    text(c, "đã có phản hồi", 96, 336, 15, "green", "SemiBold", False, a)
    text(c, "32 message đang bay", 96 + 24 * 36, 336, 15, "yellow", "SemiBold", False, a, "center")
    text(c, "chờ gửi", 96 + 44 * 36, 336, 15, "muted", "SemiBold", False, a, "center")
    # budget meter
    b = ap(t, B[1], 0.5)
    if b > 0:
        lvl = 0.55 + 0.35 * math.sin(t * 1.7)
        text(c, "phản hồi chưa đọc (UART)", 96, 380, 16, "muted", "SemiBold", False, b)
        c.drawRRect(rrect(300, 362, 900, 24, 12), paint(col("line", b)))
        c.drawRRect(rrect(300, 362, 900 * lvl * (1900 / 2048), 24, 12), paint(col("yellow", 0.85 * b)))
        c.drawLine(300 + 900 * 1900 / 2048, 354, 300 + 900 * 1900 / 2048, 394, paint(col("red", b), 3))
        text(c, "1900 B", 300 + 900 * 1900 / 2048, 414, 16, "red", "Bold", True, b, "center")
        text(c, "đệm FT4232HL: 2 KB", 1220, 381, 17, "muted", "Medium", False, b)
        code(c, 1040, 330 - 10 + 70, 784, _STREAM, "py", t, B[1] + 0.3, "links.py · stream()", 16, b, lh=1.5,
             stagger=0.04) if False else None
    # transports
    tr = [("UART", "pyserial", ["serial.Serial(port, 12_000_000,", "              timeout=timeout)"],
           "tự tìm kênh D của kit qua USB serial", "yellow"),
          ("SPI · FT232H", "pyftdi", ["ctrl = SpiController()", "ctrl.configure(\"ftdi://ftdi:232h/1\")",
                                       "port = ctrl.get_port(cs=0, freq=30e6, mode=0)"], "mỗi frame: exchange() song công",
           "cyan"),
          ("SPI · ESP32-S3", "socket", ["socket.create_connection(", "    (\"192.168.4.1\", 5001))"],
           "lệnh text: PING · INFO · BRIDGE", "green")]
    for i, (name, lib, lines, note, cn) in enumerate(tr):
        ta = ap(t, B[2] + i * 0.4, 0.5)
        x = 96 + i * 586
        card(c, x, 440, 556, 300, cn, ta, 0.3 * ta * (i == 2) * ap(t, B[3], 0.4))
        text(c, name, x + 26, 486, 24, cn, "Bold", False, ta)
        w_ = tw(lib, 17, "SemiBold", True) + 19
        chip(c, lib, x + 556 - 26 - w_, 458, 17, cn, ta, fill=cn)
        for j, ln in enumerate(lines):
            text(c, ln, x + 26, 548 + j * 32, 17, "text", "Regular", True, ta, rich=False)
        text(c, note, x + 26, 714, 17, "muted", "Medium", False, ta)
    e = ap(t, B[3], 0.5)
    if e > 0:
        card(c, 96, 772, 1728, 70, "green", e, 0.2 * e, fill=0x141729)
        text(c, "esp32_bridge/main.c: Wi-Fi AP · TCP 5001 → spi_task (core 1) · SPI2_HOST mode 0 · frame 0xA5 DATA / 0x5A READ / 0xC3 CLEAR",
             960, 816, 18, "text", "Medium", True, e, "center")


# =====================================================================================  S24 gcm_model
_GCM = [
    "from Crypto.Cipher import AES",
    "",
    "def run_message(key, iv, aad, data, decrypt=False):",
    "    cipher = AES.new(key, AES.MODE_GCM, nonce=iv)",
    "    cipher.update(aad)",
    "    if decrypt:",
    "        output = AES.new(key, AES.MODE_CTR, nonce=iv,",
    "                         initial_value=2).decrypt(data)",
    "        cipher.encrypt(output)",
    "    else:",
    "        output = cipher.encrypt(data)",
    "    return output, cipher.digest()",
]


@scene("s24_model", 4, "gcm_model.py: bản sao phần mềm của FPGA", "realtime_env/host/gcm_model.py", beats=[
    "{y:host/gcm_model.py} là bản sao phần mềm của FPGA, dựa trên thư viện {c:pycryptodome}.",
    ("AES.new(key, MODE_GCM, nonce=iv) → update(aad) → encrypt(data) → {g:digest()} ra Tag.", 1.5),
    "Mỗi chunk: Tag của IP đặt cạnh Tag của model → {g:KHỚP} hoặc {r:LỆCH}, ghi đầy đủ vào log.",
    "Class {c:Engine} trả lời từng gói y như FPGA — chính là “board ảo” khi chạy {y:--sim model}.",
])
def s24(c, t, B, D):
    a = ap(t, B[0], 0.5)
    hl = (3, 4) if t < B[1] + 2.5 else (10, 11)
    code(c, 96, 236, 900, _GCM, "py", t, B[0] + 0.2, "gcm_model.py (rút gọn)", 19, a, hl=hl if t < B[2] else (5, 8),
         hl_alpha=ap(t, B[1], 0.4), lh=1.45, stagger=0.04)
    s = ap(t, B[1], 0.5)
    steps = [("AES.new(…MODE_GCM, nonce=iv)", "tạo bộ mã với IV", "cyan"), ("update(aad)", "đưa AAD vào GHASH", "yellow"),
             ("encrypt(data)", "CTR → ciphertext", "cyan"), ("digest()", "Tag 16 byte", "green")]
    for i, (h_, d_, cn) in enumerate(steps):
        sa = ap(t, B[1] + 0.3 + i * 0.5, 0.4)
        y = 236 + i * 92
        card(c, 1040, y, 784, 76, cn, sa, 0)
        text(c, h_, 1066, y + 34, 19, cn, "Bold", True, sa)
        text(c, d_, 1066, y + 62, 17, "muted", "Medium", False, sa)
    k = ap(t, B[2], 0.5)
    if k > 0:
        rows = [["chunk", "TAG (IP)", "TAG-REF (model)", "SO SÁNH"],
                ["0", "4d5c2af3…", "4d5c2af3…", "{g:KHỚP}"], ["1", "b3f49664…", "b3f49664…", "{g:KHỚP}"],
                ["2", "5e0b71a2…", "1c7067d6…", "{r:LỆCH}"]]
        card(c, 1040, 616, 784, 230, "green", k, 0)
        table(c, 1056, 628, [100, 210, 260, 200], rows, t, B[2] + 0.2, 50, 19, k, "green", mono_cols=(0, 1, 2))
        text(c, "minh họa: NIST key/IV, IV tăng theo chunk; dòng 2 giả lập lỗi", 1810, 838, 15, "muted", "Medium", False, k, "right")
    e = ap(t, B[3], 0.5)
    if e > 0:
        chip(c, "class Engine.answer(cmd, payload) → [ACK | CIPHERTEXT, AUTH_TAG, VERIFY]", 96, 820, 18, "cyan", e)


# =====================================================================================  S25 camera
def _scene_img(w, h, t, seed=0):
    """Abstract 'camera' picture drawn with gradients (no real footage)."""
    surf = skia.Surface(int(w), int(h))
    c = surf.getCanvas()
    c.drawPaint(skia.Paint(Shader=skia.GradientShader.MakeLinear([(0, 0), (0, h)], [col(0x2B4A7A), col(0x16233C)])))
    c.drawCircle(w * 0.72, h * 0.3, h * 0.13, paint(col(0xFFD9A0)))
    p = skia.Path()
    p.moveTo(0, h * 0.75); p.lineTo(w * 0.3, h * 0.45); p.lineTo(w * 0.55, h * 0.7); p.lineTo(w * 0.8, h * 0.5)
    p.lineTo(w, h * 0.68); p.lineTo(w, h); p.lineTo(0, h); p.close()
    c.drawPath(p, paint(col(0x2E6B5E)))
    x = (t * 40) % (w + 80) - 40
    c.drawCircle(x, h * 0.8, h * 0.06, paint(col(0xF07178)))
    return surf.makeImageSnapshot()


_NOISE = None


def _noise_img(w, h, t):
    rng = np.random.default_rng(int(t * 10))
    small = rng.integers(0, 255, (int(h) // 6, int(w) // 6, 4), dtype=np.uint8)
    small[..., 3] = 255
    img = skia.Image.fromarray(np.ascontiguousarray(small), colorType=skia.kRGBA_8888_ColorType)
    return img


@scene("s25_camera", 4, "Chế độ camera: mã hóa video thời gian thực", "realtime_env/host/camera.py · codec.py · camera_view.py", beats=[
    "Chế độ {y:camera}: ba thread chạy song song, nối nhau bằng hàng đợi {c:FrameQueue} nằm trong RAM.",
    ("Nén {c:H.264 (PyAV)} → FPGA mã hóa từng chunk → PC giải mã + kiểm Tag ({c:pycryptodome}) → giải nén.", 1.0),
    "H.264 nhỏ hơn JPEG 5–9 lần: ~3–5 KB/khung, nên UART 12 Mbaud chỉ bận ~{g:20%} ở 30 fps.",
    ("Cửa sổ {c:OpenCV}: ảnh gốc · {y:bản mã hiển thị như nhiễu} · ảnh giải mã, kèm fps, độ trễ, thông lượng.", 1.0),
    "Khung lỗi Tag hiện {r:TAG FAIL}, không lộ plaintext; hình chờ tới khung I kế tiếp.",
])
def s25(c, t, B, D):
    a = ap(t, B[0], 0.5)
    lanes = [("Thread 1 · nén", ["cv2.VideoCapture", "H.264 encode (PyAV)"], "yellow"),
             ("Thread 2 · đường truyền", ["framing.build_tx", "FPGA: AES-GCM"], "cyan"),
             ("Thread 3 · giải mã", ["open_message + kiểm Tag", "H.264 decode → View"], "green")]
    for i, (name, steps, cn) in enumerate(lanes):
        la = ap(t, B[0] + 0.2 + i * 0.3, 0.5)
        x = 96 + i * 590
        card(c, x, 236, 540, 190, cn, la, 0.3 * la * pulse(t + i, 2.2))
        text(c, name, x + 24, 274, 22, cn, "Bold", False, la)
        for j, s_ in enumerate(steps):
            sa = ap(t, B[1] + i * 0.4 + j * 0.2, 0.4)
            box(c, x + 24, 296 + j * 62, 492, 50, s_, max(sa, la * 0.4), cn, 18)
        if i < 2:
            arrow(c, [(x + 540, 330), (x + 590, 330)], "muted", la, 3, la, head=9)
            text(c, "queue", x + 565, 318, 14, "muted", "Medium", True, la, "center")
            if la > 0.9:
                flow(c, [(x + 540, 340), (x + 588, 340)], t + i * 0.3, cn, 1, 60, 24, 3)
    # stats
    s = ap(t, B[2], 0.5)
    if s > 0:
        for i, (lab, v, cn) in enumerate((("JPEG q70", 36, "red"), ("H.264 q70", 4, "green"))):
            y = 456 + i * 34
            text(c, lab, 96, y + 18, 17, "text", "SemiBold", True, s)
            c.drawRRect(rrect(220, y + 2, 290 * v / 36 * ap(t, B[2] + 0.2 + i * 0.3, 0.6), 22, 6), paint(col(cn, 0.85 * s)))
            text(c, f"~{v} KB/khung", 230 + 290 * v / 36, y + 18, 16, cn, "Bold", True, s)
        text(c, "đo trên clip 640×480 (README)", 96, 548, 15, "muted", "Medium", False, s)
    # window mockup
    w = ap(t, B[3], 0.5)
    if w > 0:
        x0, y0, pw, ph = 700, 500, 340, 255
        card(c, x0 - 16, y0 - 40, 3 * pw + 2 * 16 + 32, ph + 150, "cyan", w, 0.2 * w, fill=0x0E1120)
        text(c, "AES-GCM realtime", x0, y0 - 14, 16, "muted", "Bold", False, w)
        fail = t > B[4] + 0.6 and (t - B[4]) % 3.0 < 1.6
        img = _scene_img(pw, ph, t)
        labels = ["Camera trực tiếp", "Ciphertext", "Giải mã"]
        for k in range(3):
            x = x0 + k * (pw + 16)
            c.save()
            c.clipRRect(rrect(x, y0, pw, ph, 8))
            if k == 1:
                c.drawImageRect(_noise_img(pw, ph, t), skia.Rect.MakeXYWH(x, y0, pw, ph),
                                skia.SamplingOptions(skia.FilterMode.kNearest))
            elif k == 2 and fail:
                c.drawRect(skia.Rect.MakeXYWH(x, y0, pw, ph), paint(col(0x3A1620)))
                text(c, "TAG FAIL", x + pw / 2, y0 + ph / 2, 34, "red", "Black", False, w, "center")
                text(c, "chờ khung I", x + pw / 2, y0 + ph / 2 + 36, 18, "muted", "SemiBold", False, w, "center")
            else:
                c.drawImage(img, x, y0)
            c.restore()
            text(c, labels[k], x + 8, y0 + ph + 26, 16, "text", "SemiBold", False, w)
        mets = [("Xử lý", "30 fps"), ("Trễ p95", "— ms"), ("Thông lượng", "— MB/s"), ("Tag", "lỗi: " + ("1" if fail else "0"))]
        for k, (l_, v_) in enumerate(mets):
            x = x0 + k * 262
            text(c, l_, x, y0 + ph + 64, 15, "muted", "SemiBold", False, w)
            text(c, v_, x, y0 + ph + 92, 20, "red" if (k == 3 and fail) else "text", "Bold", True, w)
        text(c, "mô phỏng giao diện cửa sổ camera", x0 + 3 * pw + 32, y0 - 14, 14, "muted", "Medium", False, w, "right")


# =====================================================================================  S26 libs
_LIBS = [["Thư viện", "Dùng để làm gì", "Module"],
         ["pyserial", "Cổng COM cho UART 2 / 12 Mbaud", "uart_client.py"],
         ["pyftdi", "SPI 30 MHz qua FT232H", "spi_link.py"],
         ["pycryptodome", "AES-GCM tham chiếu, giải mã trên PC", "gcm_model.py"],
         ["opencv-python", "Camera, cửa sổ hiển thị", "camera.py, camera_view.py"],
         ["Pillow", "Đọc/ghi ảnh, vẽ chữ tiếng Việt", "image_io.py, console.py"],
         ["av (PyAV)", "Nén / giải nén H.264", "codec.py"],
         ["numpy", "Mảng pixel", "camera.py, codec.py"],
         ["pytest", "Kiểm thử tự động", "tests/"]]


@scene("s26_libs", 4, "Tóm tắt thư viện Python", "realtime_env/requirements.txt", beats=[
    ("Tóm tắt các thư viện ngoài mà realtime_env sử dụng.", 2.5),
    ("Cộng với thư viện chuẩn: {c:socket}, {c:threading}, {c:argparse}, {c:subprocess} (gọi QuestaSim), {c:multiprocessing}, {c:hmac}, {c:json}.", 2.0),
])
def s26(c, t, B, D):
    a = ap(t, B[0], 0.5)
    card(c, 96, 230, 1728, 560, "cyan", a, 0)
    table(c, 126, 250, [300, 760, 600], _LIBS, t, B[0] + 0.2, 58, 22, a, "cyan", mono_cols=(0, 2))
    s = ap(t, B[1], 0.5)
    std = ["socket", "threading", "argparse", "subprocess", "multiprocessing", "hmac", "json", "dataclasses"]
    xx = 96
    for i, s_ in enumerate(std):
        sa = ap(t, B[1] + 0.2 + i * 0.1, 0.4)
        w_, _ = chip(c, s_, xx, 818, 19, "yellow", sa)
        xx += w_ + 14


# =====================================================================================  S27 RESULTS
@scene("s27_results", 5, "Kết quả", "README.md", beats=[
    "Kiểm chứng bằng golden model C qua DPI-C: 14 kịch bản, {g:32/32 giao dịch PASS}, coverage 100%.",
    "ASIC Nangate 45 nm: {y:400 MHz} → {y:51,2 Gbps}, diện tích 0,295 mm², DRC/LVS sạch.",
    "FPGA PolarFire MPFS095T: {c:50 MHz}, 35 897 LUT, 8 233 FF — {c:6,4 Gbps}.",
])
def s27(c, t, B, D):
    cards = [
        ("Kiểm chứng", "green", [("32/32", "giao dịch PASS"), ("100%", "functional + FSM coverage"), ("0", "vi phạm SVA")]),
        ("ASIC · Nangate 45 nm", "yellow", [("400 MHz", "Fmax sau layout 401,6"), ("51,2 Gbps", "thông lượng"),
                                           ("0,295 mm²", "die · DRC/LVS 0 lỗi")]),
        ("FPGA · PolarFire SoC", "cyan", [("50 MHz", "MPFS095T"), ("6,4 Gbps", "128 bit × 50 MHz"),
                                          ("35 897 LUT", "8 233 FF")]),
    ]
    for i, (h_, cn, items) in enumerate(cards):
        ca = ap(t, B[i], 0.5)
        x = 96 + i * 586
        card(c, x, 240, 556, 600, cn, ca, 0.5 * ca * (1 - ap(t, B[i + 1], 0.4)) if i + 1 < len(B) else 0)
        text(c, h_, x + 30, 292, 24, cn, "Bold", False, ca)
        for j, (big, small) in enumerate(items):
            ja = ap(t, B[i] + 0.3 + j * 0.25, 0.5)
            y = 380 + j * 150
            text(c, big, x + 30, y, 54, "text", "Black", False, ja)
            text(c, small, x + 30, y + 40, 20, "muted", "Medium", False, ja)


# =====================================================================================  S28 OUTRO
@scene("s28_outro", 5, "", "", beats=[
    "Tóm lại: một lõi AES-GCM pipeline {y:mã hóa và xác thực cùng lúc}, kiểm chứng đầy đủ, chạy thật trên FPGA.",
    "Cộng một môi trường Python đưa {c:ảnh, file, camera} đi qua phần cứng và tự kiểm tra từng Tag.",
], lead=0.6, tail=2.0)
def s28(c, t, B, D):
    steps = [("Thuật toán", "AES · CTR · GHASH", "yellow"), ("RTL", "SystemVerilog", "cyan"),
             ("FPGA", "PolarFire SoC", "green"), ("Python host", "realtime_env", "yellow")]
    for i, (h_, s_, cn) in enumerate(steps):
        a = ap(t, 0.3 + i * 0.4, 0.6, back_out)
        x = 180 + i * 420
        card(c, x, 330, 300, 170, cn, clamp(a), 0.6 * clamp(a) * pulse(t + i * 0.4, 2.4))
        text(c, h_, x + 150, 410, 32, "text", "Bold", False, clamp(a), "center")
        text(c, s_, x + 150, 450, 19, cn, "SemiBold", True, clamp(a), "center")
        if i < 3:
            arrow(c, [(x + 304, 415), (x + 416, 415)], "muted", ap(t, 0.6 + i * 0.4, 0.5), 3, 1.0)
            flow(c, [(x + 306, 415), (x + 414, 415)], t + i * 0.2, cn, ap(t, 1.0 + i * 0.4, 0.5), 90, 36, 3.5)
    e = ap(t, B[1] + 1.0, 0.8)
    f2 = font(64, "Black")
    s = "AES-GCM IP Core"
    w = f2.measureText(s)
    c.drawString(s, W / 2 - w / 2, 650, f2, paint(col("cyan", 0.3 * e), blur=18))
    c.drawString(s, W / 2 - w / 2, 650, f2, paint(col("text", e)))
    text(c, "VLATsemi · Đại học Bách Khoa – Đại học Đà Nẵng", W / 2, 706, 24, "muted", "SemiBold", False, e, "center")
