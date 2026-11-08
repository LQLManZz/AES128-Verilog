"""Mở đầu + Phần 1 (AES-GCM cơ bản) + Phần 2 (kiến trúc tổng thể)."""
import math
import random

import skia

from engine import *
from framework import scene
import aes_ref as A

# =====================================================================================  S00 TITLE
_PT = "d9313225f88406e5a55909c5aff5269a"
_CT = "42831ec2217774244b7221b784d0d49c"


@scene("s00_title", 0, "", "", beats=[
    "Video này giải thích dự án {y:AES-GCM IP Core}: từ thuật toán, thiết kế RTL đến chạy thật trên FPGA.",
    "Video gồm {c:bốn phần}, đi từ thuật toán đến hệ thống chạy thật.",
], lead=1.4, tail=1.0)
def s00(c, t, B, D):
    # scrambling byte row: plaintext -> ciphertext
    f = font(34, "Medium", True)
    x0 = W / 2 - 16 * 58 / 2 + 6
    for i in range(16):
        a = ap(t, 0.2 + i * 0.04, 0.4)
        flip = ap(t, 1.6 + i * 0.07, 0.25)
        pt, ct = _PT[i * 2:i * 2 + 2], _CT[i * 2:i * 2 + 2]
        if 0 < flip < 1:
            s = "%02x" % random.Random(int(t * 30) * 31 + i).randrange(256)
            cn = "yellow"
        else:
            s, cn = (ct, "cyan") if flip >= 1 else (pt, "muted")
        x = x0 + i * 58
        card(c, x - 4, 268, 52, 56, cn, a * 0.9, 0.0, fill=0x161A2E, r=8)
        text(c, s, x + 22, 306, 26, cn, "Medium", True, a, "center", rich=False)
    a = ap(t, 0.2, 0.6)
    text(c, "PLAINTEXT  →  AES-GCM  →  CIPHERTEXT", W / 2, 250, 18, "muted", "SemiBold", True, a, "center")
    # title
    a = ap(t, 0.5, 0.8)
    f2 = font(112, "Black")
    s = "AES-GCM IP Core"
    w = f2.measureText(s)
    c.drawString(s, W / 2 - w / 2, 470 + 20 * (1 - a), f2, paint(col("cyan", 0.35 * a), blur=22))
    c.drawString(s, W / 2 - w / 2, 470 + 20 * (1 - a), f2, paint(col("text", a)))
    a = ap(t, 0.9, 0.7)
    text(c, "Mã hóa + xác thực dữ liệu bằng phần cứng — từ RTL SystemVerilog đến FPGA thời gian thực",
         W / 2, 540, 30, "muted", "Medium", False, a, "center")
    c.drawRect(skia.Rect.MakeXYWH(W / 2 - 160 * a, 572, 320 * a, 4), paint(col("yellow", a)))
    tags = ["AES-128 / AES-256", "NIST SP 800-38D", "PolarFire SoC", "SystemVerilog", "Python host"]
    colors = ["yellow", "cyan", "green", "cyan", "yellow"]
    ws = [tw(s_, 22, "SemiBold", True) + 24 + 26 for s_ in tags]
    x = W / 2 - sum(ws) / 2
    for i, s_ in enumerate(tags):
        a = ap(t, 1.3 + i * 0.12, 0.5, back_out)
        chip(c, s_, x, 630 + 12 * (1 - a), 22, colors[i], clamp(a))
        x += ws[i]
    a = ap(t, 2.0, 0.6)
    text(c, "Nhóm VLATsemi · Trường Đại học Bách Khoa – Đại học Đà Nẵng", W / 2, 760, 24, "text", "SemiBold",
         False, a * 0.85, "center")
    # four parts row (beat 1)
    parts = ["AES-GCM cơ bản", "Kiến trúc tổng thể", "Từng module", "realtime_env"]
    for i, p in enumerate(parts):
        a = ap(t, B[1] + 0.2 + i * 0.15, 0.4)
        x = W / 2 + (i - 1.5) * 330
        text(c, f"0{i + 1}", x, 828, 22, "yellow", "Bold", True, a, "center")
        text(c, p, x, 860, 22, "muted", "SemiBold", False, a, "center")


# =====================================================================================  S01 HOOK
def eye(c, x, y, s, color, alpha):
    p = skia.Path()
    p.moveTo(x - s, y)
    p.quadTo(x, y - s * 0.9, x + s, y)
    p.quadTo(x, y + s * 0.9, x - s, y)
    c.drawPath(p, paint(col(color, alpha), 4))
    c.drawCircle(x, y, s * 0.3, paint(col(color, alpha)))


@scene("s01_hook", 1, "Vì sao cần AES-GCM?", "bài toán", beats=[
    "Gửi dữ liệu qua mạng luôn có {y:hai nỗi lo}.",
    "Thứ nhất: người khác có thể {r:đọc trộm} nội dung.",
    "Thứ hai: gói tin bị {r:sửa} trên đường đi mà bên nhận không hề biết.",
    "{y:AES-GCM} giải quyết cả hai trong một lượt: {c:mã hóa} + {g:xác thực} — gọi là {y:AEAD}.",
])
def s01(c, t, B, D):
    a = ap(t, 0.3, 0.5)
    node(c, 150, 420, 260, 150, "Máy A", "người gửi", "cyan", a)
    node(c, 1510, 420, 260, 150, "Máy B", "người nhận", "cyan", a)
    path = [(410, 495), (1510, 495)]
    arrow(c, path, "muted", ap(t, 0.6, 0.8), 3, a)
    secured = ap(t, B[3], 0.6)
    tampered = ap(t, B[2] + 0.8, 0.3)
    # packet moving (loops)
    k = ((t - 1.0) % 4.0) / 4.0 if t > 1.0 else -1
    if secured > 0.5:
        label, cn = "CIPHERTEXT ‖ TAG", "green"
    elif tampered > 0.5:
        label, cn = "... d4 d4 9d", "red"
    else:
        label, cn = "Plaintext: ... d4 d4 9c", "yellow"
    packet(c, path, k, label, cn, a, 20)
    # threat 1: eavesdropper
    e1 = ap(t, B[1], 0.5)
    if e1 > 0:
        ok = secured
        cn = "green" if ok > 0.5 else "red"
        eye(c, 760, 300, 46, cn, e1)
        arrow(c, [(760, 345), (760, 470)], cn, e1, 2, e1 * 0.8, dashed=True)
        text(c, "Bảo mật · Confidentiality", 760, 238, 24, cn, "Bold", False, e1, "center")
        text(c, "→ thấy toàn byte ngẫu nhiên" if ok > 0.5 else "đọc được nội dung",
             760, 640, 21, "muted", "Medium", False, e1, "center")
    # threat 2: tamper
    e2 = ap(t, B[2], 0.5)
    if e2 > 0:
        ok = secured
        cn = "green" if ok > 0.5 else "red"
        x, y = 1160, 300
        c.save()
        c.translate(x, y)
        c.rotate(-35)
        c.drawRRect(rrect(-12, -55, 24, 90, 5), paint(col(cn, e2), 4))
        p = skia.Path()
        p.moveTo(-12, 35); p.lineTo(0, 60); p.lineTo(12, 35)
        c.drawPath(p, paint(col(cn, e2), 4))
        c.restore()
        arrow(c, [(1160, 360), (1160, 470)], cn, e2, 2, e2 * 0.8, dashed=True)
        text(c, "Toàn vẹn · Integrity", 1160, 238, 24, cn, "Bold", False, e2, "center")
        text(c, "→ Tag sai, bị phát hiện" if ok > 0.5 else "9c → 9d: sửa 1 bit",
             1160, 640, 21, "muted", "Medium", False, e2, "center")
    if secured > 0:
        chip(c, "AEAD = Authenticated Encryption with Associated Data", W / 2, 720, 24, "yellow", secured,
             mono=False, align="center")
        for xx in (760, 1160):
            text(c, "✓", xx + 80, 312, 40, "green", "Bold", False, secured)


# =====================================================================================  S02 PARAMS
_PARAMS = [
    ("Key", "128 / 256 bit", "Khóa bí mật dùng chung. Độ dài chọn AES-128 hay AES-256.", "yellow"),
    ("IV", "96 bit", "Initialization Vector: số dùng một lần cho mỗi thông điệp.", "cyan"),
    ("Block", "128 bit", "Đơn vị xử lý: mỗi khối 16 byte dữ liệu.", "green"),
    ("AAD", "0 … n khối", "Dữ liệu đi kèm: không mã hóa nhưng được bảo vệ chống sửa (vd. header).", "yellow"),
    ("Tag", "128 bit", "Mã xác thực ghép từ AAD + Ciphertext. Lệch 1 bit là Tag khác.", "green"),
]


@scene("s02_params", 1, "Tham số đặc trưng", "AES-GCM · NIST SP 800-38D", beats=[
    "Năm tham số cần nắm trước khi đi vào thiết kế.",
    "{y:Key} 128 hoặc 256 bit: bí mật dùng chung — độ dài quyết định AES-128 hay AES-256.",
    "{c:IV} 96 bit: số dùng một lần cho mỗi thông điệp.",
    "Dữ liệu được xử lý theo {g:khối 128 bit} (16 byte).",
    "{y:AAD}: dữ liệu đi kèm, không bị mã hóa nhưng vẫn được bảo vệ chống sửa — ví dụ header gói tin.",
    "{g:Tag} 128 bit: “con dấu” xác thực gửi kèm bản mã.",
])
def s02(c, t, B, D):
    w, gap = 322, 29
    x0 = (W - (5 * w + 4 * gap)) / 2
    for i, (name, size, desc, cn) in enumerate(_PARAMS):
        a = ap(t, B[0] + 0.3 + i * 0.12, 0.5)
        on = ap(t, B[i + 1], 0.4)
        active = on * (1 - ap(t, B[i + 2], 0.4)) if i + 2 < len(B) else on * (1 - ap(t, D - 1.2, 0.4))
        x = x0 + i * (w + gap)
        y = 300 - 16 * active
        lit = 0.45 + 0.55 * on
        card(c, x, y, w, 340, cn, a * lit, active, fill="card")
        text(c, name, x + 30, y + 92, 58, cn, "Bold", True, a * lit)
        text(c, size, x + 30, y + 146, 26, "text", "SemiBold", True, a * lit)
        c.drawRect(skia.Rect.MakeXYWH(x + 30, y + 170, 60, 3), paint(col(cn, a * lit)))
        para(c, desc, x + 30, y + 222, 23, w - 56, "text", "Medium", a * on, 1.4)
    # bottom equation
    a = ap(t, B[5] + 0.8, 0.6)
    text(c, "Đầu vào: Key, IV, AAD, Plaintext   →   Đầu ra: Ciphertext + Tag", W / 2, 740, 26, "muted",
         "SemiBold", True, a, "center")


# =====================================================================================  S03 AES
_KEY = "feffe9928665731c6d6a8f9467308308"


def _states():
    s0 = A.state_from(_PT)
    s1 = A.sub_bytes(s0)
    s2 = A.shift_rows(s1)
    s3 = A.mix_columns(s2)
    k = A.state_from(_KEY)
    s4 = A.add_key(s3, k)
    return [s0, s1, s2, s3, s4], k


_ST, _K = _states()
_OPS = [("SubBytes", "thay từng byte qua S-Box"), ("ShiftRows", "dịch vòng hàng r sang trái r ô"),
        ("MixColumns", "trộn 4 byte trong mỗi cột"), ("AddRoundKey", "XOR với round key")]


@scene("s03_aes", 1, "AES: mã hóa khối", "FIPS-197", beats=[
    "Nền tảng là {y:AES}: mã hóa từng khối 16 byte, xếp thành ma trận 4 × 4 gọi là {c:state}.",
    ("Mỗi vòng gồm 4 bước: {c:SubBytes}, {c:ShiftRows}, {c:MixColumns}, {c:AddRoundKey}.", 4.5),
    "AES-128 chạy {y:10 vòng}, AES-256 chạy {y:14 vòng}; mỗi vòng dùng một {g:round key} riêng.",
])
def s03(c, t, B, D):
    gx, gy, cs = 250, 270, 112
    a = ap(t, 0.4, 0.5)
    text(c, "state 4 × 4 (byte)", gx + 2 * cs, gy - 22, 20, "muted", "SemiBold", True, a, "center")
    T0, T1 = B[1] + 0.6, B[2] - 0.2
    ph = (T1 - T0) / 4
    k = clamp((t - T0) / ph, 0, 4)
    step = min(int(k), 3)
    frac = k - step if t < T1 else 1.0
    if t < T0:
        step, frac = -1, 0
    for r in range(4):
        for cc in range(4):
            ca = a * ap(t, 0.5 + (r + cc) * 0.05, 0.4)
            x, y = gx + cc * cs, gy + r * cs
            if step < 0:
                v, color, sy = _ST[0][r][cc], "text", 1
                cx = x
            else:
                before, after = _ST[step][r][cc], _ST[step + 1][r][cc]
                cx, sy, color = x, 1, "text"
                v = after if frac >= 1 else before
                if step == 0:  # flip
                    d = clamp(frac * 1.3 - (r * 4 + cc) * 0.015)
                    sy = abs(math.cos(d * math.pi))
                    v = after if d > 0.5 else before
                    color = "yellow" if 0 < d < 1 else "text"
                elif step == 1:  # slide: cell at new col cc came from old col (cc + r) % 4
                    src = (cc + r) % 4
                    e = ease_in_out(clamp(frac * 1.2))
                    sx = gx + src * cs
                    tx = x if src >= cc else x  # wrapping cells travel right
                    cx = lerp(sx, tx, e)
                    v = _ST[2][r][cc]
                    color = "cyan" if r and e < 1 else "text"
                elif step == 2:  # column sweep
                    d = clamp(frac * 1.4 - cc * 0.18)
                    v = after if d > 0.5 else before
                    color = "green" if 0.05 < d < 0.95 else "text"
                elif step == 3:
                    d = clamp(frac * 1.3)
                    v = after if d > 0.6 else before
                    color = "yellow" if 0.3 < d < 0.95 else "text"
            if ca <= 0:
                continue
            c.save()
            c.translate(cx + cs / 2, y + cs / 2)
            c.scale(1, max(sy, 0.02))
            card(c, -cs / 2 + 5, -cs / 2 + 5, cs - 10, cs - 10, color if color != "text" else "line", ca,
                 0.0, fill=0x161A2E, r=10)
            text(c, "%02x" % v, 0, 13, 36, color, "Medium", True, ca, "center", rich=False)
            c.restore()
    # round key overlay during AddRoundKey
    if step == 3 and 0 < frac < 0.75:
        ka = math.sin(clamp(frac / 0.75) * math.pi)
        for r in range(4):
            for cc in range(4):
                text(c, "⊕%02x" % _K[r][cc], gx + cc * cs + cs - 14, gy + r * cs + 30, 18, "yellow", "SemiBold",
                     True, ka, "right", rich=False)
    # op list
    lx, ly = 860, 290
    for i, (name, desc) in enumerate(_OPS):
        ia = ap(t, B[1] + i * 0.15, 0.4)
        active = 1.0 if step == i and t < T1 else 0.0
        y = ly + i * 112
        card(c, lx, y, 560, 92, "yellow" if active else "cyan", ia * (0.55 + 0.45 * (active or (t > T1))),
             active, fill="card")
        text(c, f"{i + 1}", lx + 34, y + 58, 30, "yellow", "Bold", True, ia, "center")
        text(c, name, lx + 70, y + 44, 28, "text", "Bold", True, ia)
        text(c, desc, lx + 70, y + 76, 20, "muted", "Medium", False, ia)
        if i < 3:
            arrow(c, [(lx + 34, y + 92), (lx + 34, y + 112)], "muted", ia, 2, ia, head=8)
    # rounds
    ra = ap(t, B[2], 0.5)
    if ra > 0:
        for j, (lab, n, cn) in enumerate((("AES-128", 10, "cyan"), ("AES-256", 14, "yellow"))):
            y = 290 + j * 210
            text(c, lab, 1480, y + 10, 26, cn, "Bold", True, ra)
            for q in range(n):
                qa = ap(t, B[2] + 0.3 + q * 0.06 + j * 0.3, 0.3)
                xx = 1480 + (q % 7) * 46
                yy = y + 34 + (q // 7) * 46
                c.drawRRect(rrect(xx, yy, 38, 38, 7), paint(col(cn, 0.85 * qa)))
                text(c, str(q + 1), xx + 19, yy + 26, 17, "bg", "Bold", True, qa, "center")
            text(c, f"{n} vòng · {n + 1} round key", 1480, y + 34 + 2 * 46 + 30 + (46 if n > 7 and n > 14 else 0),
                 20, "muted", "SemiBold", False, ra)


# =====================================================================================  S04 CTR
@scene("s04_ctr", 1, "Chế độ CTR: biến AES thành mã dòng", "Confidentiality", beats=[
    "GCM dùng AES ở {c:chế độ CTR (Counter)}: AES không mã hóa trực tiếp dữ liệu.",
    "AES mã hóa các khối bộ đếm {y:IV ‖ counter} để sinh ra {c:keystream}.",
    "Bản mã = Plaintext {y:XOR} keystream. Các khối độc lập nên phần cứng chạy {g:song song} được.",
    "Giải mã chỉ cần XOR lại với đúng keystream đó: {g:cùng một mạch} cho cả hai chiều.",
])
def s04(c, t, B, D):
    xs = [620, 1010, 1400]
    a0 = ap(t, B[0] + 0.2, 0.5)
    # row labels
    for lab, y in (("Bộ đếm", 288), ("AES_K", 418), ("Keystream", 536), ("Plaintext ⊕", 640), ("Ciphertext", 770)):
        text(c, lab, 380, y, 22, "muted", "SemiBold", False, a0, "right")
    for i, x in enumerate(xs):
        la = ap(t, B[1] + i * 0.25, 0.5)
        card(c, x - 150, 252, 300, 60, "yellow", la, 0, fill=0x161A2E, r=10)
        text(c, f"IV ‖ {i + 2:08x}", x, 291, 24, "yellow", "SemiBold", True, la, "center", rich=False)
        arrow(c, [(x, 314), (x, 376)], "muted", la, 3, la)
        node(c, x - 120, 380, 240, 72, "AES_K", "", "cyan", la, glow=0.6 * pulse(t + i * 0.3) * la, mono_title=True)
        arrow(c, [(x, 454), (x, 600)], "cyan", la, 3, la)
        # keystream bytes
        if la > 0:
            rnd = random.Random(i * 7)
            ks = "".join("%02x" % rnd.randrange(256) for _ in range(6)) + "…"
            text(c, ks, x + 14, 536, 20, "cyan", "Medium", True, la, "left", rich=False)
        pa = ap(t, B[2] + i * 0.25, 0.5)
        # xor circle
        c.drawCircle(x, 630, 30, paint(col("card", pa)))
        c.drawCircle(x, 630, 30, paint(col("yellow", pa), 3))
        c.drawLine(x - 16, 630, x + 16, 630, paint(col("yellow", pa), 3))
        c.drawLine(x, 614, x, 646, paint(col("yellow", pa), 3))
        arrow(c, [(x - 150, 630), (x - 34, 630)], "text", pa, 3, pa)
        text(c, f"P{i + 1}", x - 150, 618, 22, "text", "Bold", True, pa)
        arrow(c, [(x, 662), (x, 728)], "green", pa, 3, pa)
        card(c, x - 110, 732, 220, 60, "green", pa, 0.5 * pa, fill=0x161A2E, r=10)
        text(c, f"C{i + 1}", x, 771, 26, "green", "Bold", True, pa, "center")
        if pa > 0.9:
            flow(c, [(x, 454), (x, 598)], t, "cyan", 0.9, 140, 60, 3.5)
    # J0 note
    na = ap(t, B[1] + 1.2, 0.5)
    chip(c, "IV ‖ 00000001 = J0 — dành riêng cho Tag", 1620, 200, 19, "muted", na, align="center")
    # decrypt note
    da = ap(t, B[3], 0.5)
    if da > 0:
        card(c, 1580 - 0, 600, 260, 200, "green", da, 0.4, fill="card")
        text(c, "Giải mã", 1710, 650, 26, "green", "Bold", False, da, "center")
        text(c, "C ⊕ keystream", 1710, 700, 22, "text", "SemiBold", True, da, "center")
        text(c, "= P", 1710, 740, 26, "yellow", "Bold", True, da, "center")
        text(c, "(cùng keystream)", 1710, 776, 18, "muted", "Medium", False, da, "center")


# =====================================================================================  S05 GHASH
@scene("s05_ghash", 1, "GHASH và Authentication Tag", "Integrity · GF(2¹²⁸)", beats=[
    "Phần xác thực dùng hàm băm {y:GHASH}: phép nhân trong trường Galois {c:GF(2¹²⁸)}.",
    "Khóa băm {y:H = AES_K(0¹²⁸)}: mã hóa một khối toàn bit 0.",
    ("Lần lượt nạp AAD, Ciphertext rồi khối độ dài: {c:X ← (X ⊕ khối) · H}.", 2.0),
    "{y:J0 = IV ‖ 0³¹1}, và {g:Tag = GHASH ⊕ AES_K(J0)}.",
    "Bên nhận tính lại Tag: chỉ lệch {r:1 bit} dữ liệu là Tag khác hoàn toàn → phát hiện giả mạo.",
])
def s05(c, t, B, D):
    a = ap(t, B[1], 0.5)
    card(c, 96, 240, 420, 110, "yellow", a, 0.4 * a)
    text(c, "H = AES_K(0¹²⁸)", 306, 290, 30, "yellow", "Bold", True, a, "center")
    text(c, "khóa băm phụ, tính một lần cho mỗi key", 306, 326, 18, "muted", "Medium", False, a, "center")
    # Horner chain
    items = [("A1", "yellow"), ("C1", "green"), ("C2", "green"), ("len", "cyan")]
    T = B[2] + 0.4
    step_dur = (B[3] - T) / 4.3
    x0, y0 = 150, 520
    text(c, "X₀ = 0", x0, y0 + 10, 24, "muted", "Bold", True, ap(t, T - 0.3, 0.4), "center")
    for i, (lab, cn) in enumerate(items):
        s = ap(t, T + i * step_dur, 0.5)
        xc = 330 + i * 300
        if s <= 0:
            continue
        arrow(c, [(xc - 120, y0), (xc - 34, y0)], "muted", s, 3, s)
        c.drawCircle(xc, y0, 30, paint(col("card", s)))
        c.drawCircle(xc, y0, 30, paint(col("yellow", s), 3))
        text(c, "⊕", xc, y0 + 11, 32, "yellow", "Bold", False, s, "center")
        card(c, xc - 52, y0 - 150, 104, 54, cn, s, 0, fill=0x161A2E, r=10)
        text(c, lab, xc, y0 - 114, 24, cn, "Bold", True, s, "center")
        arrow(c, [(xc, y0 - 94), (xc, y0 - 34)], cn, s, 3, s)
        arrow(c, [(xc + 32, y0), (xc + 98, y0)], "muted", s, 3, s)
        card(c, xc + 100, y0 - 30, 70, 60, "cyan", s, 0.4 * s * pulse(t), fill=0x161A2E, r=10)
        text(c, "·H", xc + 135, y0 + 9, 26, "cyan", "Bold", True, s, "center")
    ga = ap(t, T + 4 * step_dur, 0.5)
    if ga > 0:
        arrow(c, [(1403, y0), (1422, y0)], "muted", ga, 3, ga, head=8)
        node(c, 1424, y0 - 40, 220, 80, "GHASH", "", "cyan", ga, mono_title=True)
    text(c, "AAD", 330, y0 + 76, 18, "muted", "Medium", False, ap(t, T, 0.4), "center")
    text(c, "Ciphertext", 780, y0 + 76, 18, "muted", "Medium", False, ap(t, T + step_dur, 0.4), "center")
    text(c, "len(A) ‖ len(C)", 1230, y0 + 76, 18, "muted", "Medium", True, ap(t, T + 3 * step_dur, 0.4), "center")
    # tag
    ta = ap(t, B[3], 0.5)
    if ta > 0:
        card(c, 600, 240, 520, 110, "cyan", ta, 0)
        text(c, "J0 = IV ‖ 0…01", 860, 290, 30, "cyan", "Bold", True, ta, "center")
        text(c, "bộ đếm gốc, chỉ dùng để tạo mặt nạ E", 860, 326, 18, "muted", "Medium", False, ta, "center")
        arrow(c, [(1534, y0 + 40), (1534, 690)], "muted", ta, 3, ta)
        node(c, 1300, 640, 160, 70, "E_K(J0)", "", "cyan", ta, tsize=22, mono_title=True)
        arrow(c, [(1460, 675), (1500, 675)], "muted", ta, 3, ta)
        c.drawCircle(1534, 720, 28, paint(col("card", ta)))
        c.drawCircle(1534, 720, 28, paint(col("yellow", ta), 3))
        text(c, "⊕", 1534, 731, 30, "yellow", "Bold", False, ta, "center")
        arrow(c, [(1562, 720), (1640, 720)], "green", ta, 3, ta)
        card(c, 1644, 685, 180, 70, "green", ta, ta * 0.6)
        text(c, "TAG", 1734, 731, 30, "green", "Bold", True, ta, "center")
    va = ap(t, B[4], 0.5)
    if va > 0:
        card(c, 96, 640, 1100, 200, "red", va, 0.3 * va)
        text(c, "Ví dụ (NIST, AES-128):", 126, 684, 20, "muted", "SemiBold", False, va)
        text(c, "Ciphertext  …b784d0d4{y:9c}  →  tag 803a1770…f13cf41505  {g:verify_pass = 1}", 126, 730, 22,
             "text", "Medium", True, va)
        text(c, "Ciphertext  …b784d0d4{r:9d}  →  tag khác hoàn toàn   {r:verify_pass = 0}", 126, 776, 22,
             "text", "Medium", True, va)
        text(c, "(lấy từ demo.md · TC11/TC12)", 126, 818, 17, "muted", "Medium", False, va)


# =====================================================================================  S06 IV RULE
@scene("s06_iv", 1, "Quy tắc sống còn", "Nonce reuse", beats=[
    "Quy tắc sống còn của GCM: {r:không bao giờ dùng lại cặp Key + IV}.",
    "Lặp IV → cùng keystream → {r:C1 ⊕ C2 = P1 ⊕ P2}: lộ nội dung.",
    "Tệ hơn, có thể giải ra {r:H} và tự ký Tag giả. Vì vậy host Python {g:tăng IV cho từng chunk}.",
])
def s06(c, t, B, D):
    a = ap(t, B[0], 0.5)
    card(c, 360, 250, 1200, 170, "red", a, 0.7 * a * (0.6 + 0.4 * pulse(t, 2.0)))
    c.drawCircle(470, 335, 44, paint(col("red", a), 5))
    text(c, "!", 470, 356, 58, "red", "Black", False, a, "center")
    text(c, "Một cặp (Key, IV) = một thông điệp duy nhất", 545, 325, 38, "text", "Bold", False, a)
    text(c, "IV lặp lại làm sụp cả bảo mật lẫn xác thực", 545, 372, 24, "muted", "Medium", False, a)
    b = ap(t, B[1], 0.5)
    if b > 0:
        card(c, 360, 470, 580, 300, "red", b, 0)
        text(c, "C1 = P1 ⊕ KS", 650, 545, 30, "text", "SemiBold", True, b, "center")
        text(c, "C2 = P2 ⊕ KS", 650, 600, 30, "text", "SemiBold", True, b, "center")
        c.drawRect(skia.Rect.MakeXYWH(450, 630, 400 * ap(t, B[1] + 0.6, 0.5), 3), paint(col("red", b)))
        text(c, "C1 ⊕ C2 = P1 ⊕ P2", 650, 690, 32, "red", "Bold", True, ap(t, B[1] + 0.9, 0.5), "center")
        text(c, "KS triệt tiêu → lộ nội dung", 650, 735, 20, "muted", "Medium", False, ap(t, B[1] + 0.9, 0.5), "center")
    g = ap(t, B[2], 0.5)
    if g > 0:
        card(c, 980, 470, 580, 300, "green", g, 0.3 * g)
        text(c, "Trong realtime_env", 1270, 525, 24, "green", "Bold", False, g, "center")
        for i in range(4):
            ia = ap(t, B[2] + 0.4 + i * 0.25, 0.4)
            text(c, f"chunk {i}:  IV = cafebabefacedbad {0xdecaf888 + i:08x}", 1270, 580 + i * 42, 20,
                 "text", "Medium", True, ia, "center", rich=False)
        text(c, "framing.advance_iv(): 32 bit cuối tăng 1", 1270, 755, 18, "muted", "Medium", True, g, "center")


# =====================================================================================  S07 TOP
def _sub(c, x, y, w, h, s, a, cn="line"):
    card(c, x, y, w, h, cn, a, 0, fill=0x161A2E, r=10)
    text(c, s, x + w / 2, y + h / 2 + 8, 21, "text", "SemiBold", True, a, "center")


@scene("s07_top", 2, "AES_GCM.sv: ba khối lớn", "RTL/AES_GCM.sv", beats=[
    "Top module {y:AES_GCM.sv} ghép ba khối lớn.",
    "{c:AES_CTR}: mở rộng khóa, sinh keystream và mã hóa dữ liệu theo pipeline.",
    "{g:TagProcessing}: tính GHASH, tạo Tag và so sánh khi giải mã.",
    "{y:CU}: máy trạng thái phát các tín hiệu ready và điều phối toàn phiên.",
    ("AES_CTR chuyển cho TagProcessing ba giá trị: {y:H}, {y:E = AES(J0)} và {y:CT}.", 1.0),
])
def s07(c, t, B, D):
    ins = [("cipher_key", "yellow"), ("IV", "cyan"), ("data_in", "text"), ("mode", "muted"),
           ("AAD", "yellow"), ("tag_ref", "green")]
    a = ap(t, B[0], 0.5)
    for i, (s, cn) in enumerate(ins):
        ia = ap(t, B[0] + 0.2 + i * 0.08, 0.4)
        y = 262 + i * 92 if i < 4 else 640 + (i - 4) * 92
        chip(c, s, 110, y, 21, cn if cn != "text" else "muted", ia)
        tx = 450
        arrow(c, [(300, y + 18), (tx, y + 18)], "muted", ia, 2, ia * 0.8, head=9)
    # AES_CTR
    ca = ap(t, B[1], 0.5)
    hi1 = ca * (1 - ap(t, B[2], 0.4))
    card(c, 452, 230, 820, 330, "cyan", max(a * 0.5, ca), hi1)
    text(c, "AES_CTR", 482, 274, 30, "cyan", "Bold", True, max(a * 0.5, ca))
    for (x, y, w, h, s) in ((482, 300, 240, 70, "KeyExpansion"), (742, 300, 250, 70, "counter_generator"),
                            (1012, 300, 230, 70, "FIFO 16×129"), (482, 400, 760, 120, "")):
        _sub(c, x, y, w, h, s, ca)
    if ca > 0:
        for k in range(12):
            xx = 500 + k * 62
            c.drawRRect(rrect(xx, 440, 50, 44, 6), paint(col("cyan", 0.25 * ca)))
            c.drawRRect(rrect(xx, 440, 50, 44, 6), paint(col("cyan", 0.7 * ca), 1.5))
        text(c, "AES_encryption · pipeline 12 tầng", 862, 425, 18, "muted", "SemiBold", True, ca, "center")
        flow(c, [(500, 508), (1230, 508)], t, "cyan", ca * 0.8, 200, 62, 3)
    # Tag processing
    ga = ap(t, B[2], 0.5)
    hi2 = ga * (1 - ap(t, B[3], 0.4))
    card(c, 452, 650, 820, 210, "green", max(a * 0.5, ga), hi2)
    text(c, "TagProcessing", 482, 694, 30, "green", "Bold", True, max(a * 0.5, ga))
    _sub(c, 482, 720, 380, 110, "GHASH · GF128bitMultiply", ga)
    _sub(c, 882, 720, 360, 110, "LengthBlockCounter", ga)
    # CU
    ua = ap(t, B[3], 0.5)
    hi3 = ua * (1 - ap(t, B[4], 0.4))
    card(c, 1380, 230, 440, 230, "yellow", max(a * 0.5, ua), hi3)
    text(c, "CU", 1410, 276, 30, "yellow", "Bold", True, max(a * 0.5, ua))
    text(c, "FSM 11 trạng thái", 1470, 276, 20, "muted", "SemiBold", False, ua)
    for i, s in enumerate(("key_ready  IV_ready", "AAD_ready  data_ready", "expansion_en  finish")):
        text(c, s, 1410, 330 + i * 38, 20, "text", "Medium", True, ua)
    arrow(c, [(1380, 420), (1272, 420)], "yellow", ua, 2, ua, dashed=True, head=9)
    # outputs
    oa = ap(t, B[1] + 0.8, 0.5)
    arrow(c, [(1272, 520), (1380, 520)], "muted", oa, 2, oa, head=9)
    chip(c, "data_out", 1390, 502, 21, "cyan", oa)
    ob = ap(t, B[2] + 0.8, 0.5)
    for i, s in enumerate(("tag", "verify_pass")):
        y = 700 + i * 70
        arrow(c, [(1272, y + 18), (1380, y + 18)], "muted", ob, 2, ob, head=9)
        chip(c, s, 1390, y, 21, "green", ob)
    # H E CT
    ha = ap(t, B[4], 0.5)
    for i, s in enumerate(("H", "E", "CT")):
        x = 640 + i * 230
        arrow(c, [(x, 560), (x, 650)], "yellow", ha, 3, ha)
        if ha > 0.9:
            flow(c, [(x, 562), (x, 648)], t + i * 0.2, "yellow", 1.0, 90, 45, 3.5)
        chip(c, s, x + 16, 588, 20, "yellow", ha, fill="yellow")


# =====================================================================================  S08 SHARED PIPELINE
@scene("s08_types", 2, "Một pipeline, ba nhiệm vụ", "data_type[1:0]", beats=[
    "Điểm then chốt: chỉ {y:một pipeline AES} phục vụ cả ba việc.",
    "Mỗi khối đi kèm nhãn {c:data_type} 2 bit, chạy song song qua từng tầng.",
    ("{y:01}: khối 0 → ra {y:H}.  {c:10}: bộ đếm → ra {c:keystream}.  {g:11}: J0 → ra {g:E}.", 1.5),
    "Ở cuối pipeline, nhãn quyết định kết quả đi về đâu — {g:không cần thêm lõi AES nào}.",
])
def s08(c, t, B, D):
    srcs = [("01", "khối 0¹²⁸", "yellow", 300), ("10", "IV ‖ CTR+1", "cyan", 470), ("11", "J0", "green", 640)]
    dsts = [("H", "→ TagProcessing", "yellow", 300), ("keystream", "→ XOR với plaintext", "cyan", 470),
            ("E", "→ Tag = GHASH ⊕ E", "green", 640)]
    a = ap(t, B[0], 0.5)
    px, pw = 620, 680
    card(c, px, 410, pw, 120, "cyan", a, 0.3 * a)
    for k in range(12):
        xx = px + 18 + k * 55
        c.drawRRect(rrect(xx, 432, 44, 76, 6), paint(col("cyan", 0.15 * a)))
        c.drawRRect(rrect(xx, 432, 44, 76, 6), paint(col("cyan", 0.55 * a), 1.5))
    text(c, "AES_encryption (dùng chung)", px + pw / 2, 395, 20, "muted", "SemiBold", True, a, "center")
    for i, (code_, lab, cn, y) in enumerate(srcs):
        sa = ap(t, B[0] + 0.3 + i * 0.15, 0.5)
        card(c, 120, y - 40, 300, 80, cn, sa, 0, fill="card")
        text(c, lab, 270, y + 9, 24, "text", "SemiBold", True, sa, "center")
        tag_a = ap(t, B[1] + i * 0.2, 0.4)
        chip(c, code_, 380, y - 54, 20, cn, tag_a, fill=cn)
        arrow(c, [(420, y), (520, y), (520, 470), (px, 470)], cn, sa, 2.5, sa * 0.7, head=10)
    for i, (lab, sub, cn, y) in enumerate(dsts):
        da = ap(t, B[2] + i * 0.6, 0.5)
        arrow(c, [(px + pw, 470), (1400, 470), (1400, y), (1480, y)], cn, da, 2.5, da * 0.8, head=10)
        card(c, 1484, y - 40, 330, 80, cn, da, 0.4 * da, fill="card")
        text(c, lab, 1510, y + 2, 26, cn, "Bold", True, da)
        text(c, sub, 1510, y + 28, 17, "muted", "Medium", False, da)
    # tokens moving through pipeline: sequence 01, 10, 10, 10, 11 repeating
    seq = [("01", "yellow"), ("10", "cyan"), ("10", "cyan"), ("10", "cyan"), ("11", "green")]
    if t > B[1]:
        T = t - B[1]
        period = 0.55
        path = [(px + 10, 470), (px + pw - 10, 470)]
        for n in range(40):
            k = (T - n * period) / 4.0
            if 0 <= k <= 1:
                code_, cn = seq[n % len(seq)]
                packet(c, path, k, code_, cn, ap(t, B[1], 0.5), 18)
    # data_type register path note
    na = ap(t, B[3], 0.5)
    text(c, "AES_CTR.sv · case (data_type_out)  01 → H   10 → keystream   11 → E", W / 2, 800, 22, "text", "Medium",
         True, na, "center")


# =====================================================================================  S09 FEATURES
@scene("s09_features", 2, "Thông lượng, Key Reuse, 128 vs 256", "đặc điểm kiến trúc", beats=[
    "Pipeline nhận {y:1 khối 128 bit mỗi chu kỳ clock}.",
    ("{c:finish_reset} xóa trạng thái thông điệp nhưng giữ round key và H → {g:Key Reuse}: đổi IV là chạy tiếp.", 0.6),
    ("Bản 256 bit chỉ thay KeyExpansion_256 và pipeline 14 vòng — {y:giao diện ngoài giữ nguyên}.", 1.0),
])
def s09(c, t, B, D):
    feats = [("1 block / clock", "128 bit mỗi chu kỳ, latency 12 (16) chu kỳ", "yellow"),
             ("Key Reuse", "finish_reset = ~rst_n | finish — không chạm round key, H", "green"),
             ("Một giao diện", "AES_GCM ↔ AES_256_GCM chỉ khác độ rộng cipher_key", "cyan")]
    for i, (h_, s_, cn) in enumerate(feats):
        fa = ap(t, B[i], 0.5)
        y = 250 + i * 190
        card(c, 96, y, 760, 160, cn, fa, 0.5 * fa * (1 - ap(t, B[i + 1], 0.4)))
        text(c, h_, 130, y + 68, 38, cn, "Bold", False, fa)
        text(c, s_, 130, y + 116, 20, "muted", "Medium", True, fa)
    rows = [["", "AES-128-GCM", "AES-256-GCM"], ["Top module", "AES_GCM.sv", "AES_256_GCM.sv"],
            ["Cipher key", "128 bit", "256 bit"], ["Số round key", "11", "15"],
            ["Mở rộng khóa", "10 chu kỳ", "13 chu kỳ"], ["Tầng pipeline", "12", "16"],
            ["IV / Tag / Block", "96 / 128 / 128", "96 / 128 / 128"]]
    ta = ap(t, B[2], 0.5)
    if ta > 0:
        card(c, 920, 250, 900, 540, "cyan", ta, 0)
        table(c, 950, 280, [290, 280, 280], rows, t, B[2] + 0.1, 66, 23, ta, mono_cols=(1, 2))
