"""Phần 3: thiết kế từng module."""
import math
import random

import skia

from engine import *
from framework import scene


def xor(c, x, y, a, r=24, color="yellow"):
    if a <= 0:
        return
    c.drawCircle(x, y, r, paint(col("card", a)))
    c.drawCircle(x, y, r, paint(col(color, a), 3))
    c.drawLine(x - r * 0.55, y, x + r * 0.55, y, paint(col(color, a), 3))
    c.drawLine(x, y - r * 0.55, x, y + r * 0.55, paint(col(color, a), 3))


def box(c, x, y, w, h, s, a, cn="cyan", size=21, glow=0.0, mono=True, fill=0x161A2E, sub=""):
    card(c, x, y, w, h, cn, a, glow, fill=fill, r=10)
    if sub:
        text(c, s, x + w / 2, y + h / 2 - 2, size, "text", "Bold", mono, a, "center")
        text(c, sub, x + w / 2, y + h / 2 + 22, 16, "muted", "Medium", False, a, "center")
    else:
        text(c, s, x + w / 2, y + h / 2 + size * 0.36, size, "text", "Bold", mono, a, "center")


# =====================================================================================  S10 KEY EXPANSION
_KE_CODE = [
    "assign next_key[127:96] = after_GFunction ^ current_key[127:96];",
    "assign next_key[95:64]  = next_key[127:96] ^ current_key[95:64];",
    "assign next_key[63:32]  = next_key[95:64]  ^ current_key[63:32];",
    "assign next_key[31:0]   = next_key[63:32]  ^ current_key[31:0];",
    "",
    "// Counter.sv",
    "end else if (expansion_en) begin",
    "  if (round_index == 4'd9) begin",
    "    round_index      <= 4'd0;",
    "    expansion_finish <= 1'b1;",
    "  end else round_index <= round_index + 1'b1;",
]


@scene("s10_keyexp", 3, "KeyExpansion: sinh round key", "RTL/AES-CTR/Key_Expansion/KeyExpansion.sv", beats=[
    "{y:KeyExpansion} sinh các round key từ cipher key — {c:mỗi chu kỳ một khóa}.",
    "Word cuối w3 đi qua {c:GFunction}: RotWord → SubWord → AddRcon (hằng số vòng).",
    ("4 word mới tạo bằng {y:chuỗi XOR nối tiếp} — đúng bốn dòng assign trong RTL.", 1.5),
    ("Bộ đếm {y:round_index} chạy 0 → 9, ghi round_key[1..10], rồi bật {g:expansion_finish}.", 1.0),
    "Bản 256 bit: 15 round key, xen kẽ GFunction và {c:chỉ SubWord}, mất {y:13 chu kỳ}.",
])
def s10(c, t, B, D):
    a = ap(t, B[0], 0.5)
    xs = [130, 310, 490, 670]
    text(c, "current_key (128 bit)", 130, 236, 18, "muted", "SemiBold", True, a)
    for i, x in enumerate(xs):
        box(c, x, 250, 160, 60, f"w{i}", a, "yellow")
    # GFunction
    g = ap(t, B[1], 0.5)
    arrow(c, [(830, 280), (868, 280)], "cyan", g, 3, g, head=10)
    card(c, 870, 238, 130, 262, "cyan", g, 0.5 * g * (1 - ap(t, B[2], 0.4)), r=12)
    text(c, "GFunction", 935, 230, 17, "cyan", "Bold", True, g, "center")
    for k, s in enumerate(("RotWord", "SubWord", "AddRcon")):
        sa = ap(t, B[1] + 0.3 + k * 0.35, 0.4)
        box(c, 882, 252 + k * 80, 106, 56, s, sa, "cyan", 16)
        if k < 2:
            arrow(c, [(935, 308 + k * 80), (935, 330 + k * 80)], "muted", sa, 2, sa, head=7)
    # xor chain
    x_ = ap(t, B[2], 0.5)
    yx = 600
    arrow(c, [(935, 500), (935, 545), (100, 545), (100, yx), (186, yx)], "cyan", x_, 2.5, x_, head=9)
    text(c, "g", 960, 535, 20, "cyan", "Bold", True, x_)
    for i, x in enumerate(xs):
        s = ap(t, B[2] + 0.2 + i * 0.4, 0.4)
        cx = x + 80
        arrow(c, [(cx, 310), (cx, yx - 26)], "yellow", s, 2, s * 0.8, head=8)
        xor(c, cx, yx, s)
        if i < 3:
            arrow(c, [(cx, yx + 24), (cx, yx + 50), (cx + 120, yx + 50), (cx + 120, yx), (xs[i + 1] + 80 - 26, yx)],
                  "green", ap(t, B[2] + 0.4 + i * 0.4, 0.4), 2, s * 0.8, head=8)
        arrow(c, [(cx, yx + 24), (cx, 690)], "green", s, 2, s, head=8)
        box(c, x, 694, 160, 56, f"w{i + 4}", s, "green", glow=0.5 * s * (1 - ap(t, B[3], 0.4)))
    text(c, "next_key → round_key[i+1]", 130, 782, 18, "muted", "SemiBold", True, x_)
    # code
    ca = ap(t, B[2] - 0.2, 0.5)
    hl = (0, 3) if t < B[3] else (6, 10)
    hla = ap(t, B[2] + 0.4, 0.4) * (1 - ap(t, B[4], 0.4))
    code(c, 1040, 236, 784, _KE_CODE, "sv", t, B[2] - 0.2, "KeyExpansion.sv", 17, ca, hl=hl, hl_alpha=hla,
         stagger=0.06)
    # round key array
    r = ap(t, B[3], 0.5)
    if r > 0:
        T = B[3] + 0.6
        idx = int(clamp((t - T) / 0.35, 0, 11))
        text(c, "round_key[0..10]", 1040, 666, 18, "muted", "SemiBold", True, r)
        for k in range(11):
            on = k < idx or k == 0
            x = 1040 + k * 71
            card(c, x, 680, 63, 56, "green" if on else "line", r, 0.6 * r if k == idx - 1 else 0, fill=0x161A2E, r=8)
            text(c, str(k), x + 31, 716, 20, "green" if on else "muted", "Bold", True, r, "center")
        fin = idx >= 11
        text(c, f"round_index = {min(max(idx - 1, 0), 9)}", 1040, 776, 20, "yellow", "SemiBold", True, r)
        chip(c, "expansion_finish = 1", 1420, 754, 18, "green", r * (1.0 if fin else 0.15), fill="green" if fin else None)
    v = ap(t, B[4], 0.5)
    if v > 0:
        card(c, 1040, 806, 784, 70, "cyan", v, 0.3 * v)
        text(c, "KeyExpansion_256: round_key[0..14] · sub_only khi round_index lẻ · 13 chu kỳ", 1432, 849, 19,
             "text", "Medium", True, v, "center")


# =====================================================================================  S11 SBOX
@scene("s11_sbox", 3, "S-Box bằng mạch tổ hợp", "RTL/AES-CTR/SBox/  ·  MultiplicativeInv.sv + AffineTransform.sv", beats=[
    "{y:S-Box} không dùng bảng tra 256 ô mà được xây bằng {c:mạch tổ hợp}.",
    "S-Box(x) = {y:Affine}( {c:x⁻¹} trong GF(2⁸) ) — đúng định nghĩa toán học của AES.",
    ("Nghịch đảo 8 bit được hạ xuống {c:trường hợp thành GF(((2²)²)²)}: chỉ còn các phép toán 4 bit.", 1.5),
    "Chuỗi Imp → S, C, X, Inv → ImpInv cho {g:ít cổng logic hơn}, góp phần giảm diện tích chip.",
])
def s11(c, t, B, D):
    a0 = ap(t, B[0], 0.5)
    # LUT vs logic
    card(c, 96, 240, 520, 150, "red", a0 * 0.9, 0)
    text(c, "Bảng tra 256 × 8 bit", 356, 300, 28, "text", "Bold", False, a0, "center")
    text(c, "mỗi S-Box một ROM", 356, 340, 20, "muted", "Medium", False, a0, "center")
    k = ap(t, B[0] + 1.0, 0.5)
    if k > 0:
        c.drawLine(130, 360, 130 + 450 * k, 268, paint(col("red", a0), 5))
    card(c, 660, 240, 520, 150, "green", a0, 0.4 * a0)
    text(c, "Mạch tổ hợp XOR / AND", 920, 300, 28, "green", "Bold", False, a0, "center")
    text(c, "SBox.sv = MultiplicativeInv → AffineTransform", 920, 340, 17, "muted", "Medium", True, a0, "center")
    # field tower
    f = ap(t, B[2], 0.5)
    xx = 1224
    for i, (s, cn) in enumerate((("GF(2⁸)", "yellow"), ("GF((2⁴)²)", "cyan"), ("GF(((2²)²)²)", "green"))):
        fa = ap(t, B[2] + i * 0.35, 0.4)
        w_, _ = chip(c, s, xx, 250, 21, cn, fa, mono=True)
        xx += w_
        if i < 2:
            text(c, "→", xx + 14, 280, 22, "muted", "Bold", False, fa, "center")
            xx += 28
    text(c, "phần tử 8 bit = s·x + t  (s, t: 4 bit)", 1224, 345, 19, "text", "Medium", False, f)
    text(c, "đa thức tạo trường: x² + x + λ,  λ = 1100₂", 1224, 378, 19, "muted", "Medium", False, f)
    # pipeline diagram
    a1 = ap(t, B[1], 0.5)
    y = 520
    box(c, 96, y - 32, 120, 64, "byte_in", a1, "yellow", 18)
    arrow(c, [(216, y), (256, y)], "muted", a1, 2, a1, head=8)
    # MultiplicativeInv frame
    card(c, 258, 404, 1180, 326, "cyan", a1 * 0.9, 0.0, fill=0x141729)
    text(c, "MultiplicativeInv  ·  x⁻¹ trong GF(2⁸)", 280, 436, 19, "cyan", "Bold", False, a1)
    a2 = ap(t, B[2] + 0.6, 0.5)
    box(c, 280, y - 32, 110, 64, "Imp", a2, "cyan", 20, sub="")
    text(c, "đổi trường", 335, y + 56, 15, "muted", "Medium", False, a2, "center")
    # split hi / lo
    arrow(c, [(390, y - 14), (440, y - 14), (440, 560 - 70), (468, 490)], "yellow", a2, 2, a2, head=7)
    arrow(c, [(390, y + 14), (440, y + 14), (440, 640), (468, 640)], "green", a2, 2, a2, head=7)
    text(c, "aH", 400, 498, 16, "yellow", "Bold", True, a2)
    text(c, "aL", 400, 556, 16, "green", "Bold", True, a2)
    a3 = ap(t, B[2] + 1.2, 0.5)
    box(c, 470, 462, 80, 56, "S", a3, "yellow", 22, sub="")
    box(c, 580, 462, 80, 56, "C", a3, "yellow", 22, sub="")
    arrow(c, [(550, 490), (578, 490)], "muted", a3, 2, a3, head=7)
    text(c, "x²", 510, 538, 15, "muted", "Medium", True, a3, "center")
    text(c, "×λ", 620, 538, 15, "muted", "Medium", True, a3, "center")
    box(c, 470, 612, 190, 56, "X(aL, aH⊕aL)", a3, "green", 17)
    xor(c, 720, 560, a3, 20)
    arrow(c, [(660, 490), (720, 490), (720, 538)], "muted", a3, 2, a3, head=7)
    arrow(c, [(660, 640), (720, 640), (720, 582)], "muted", a3, 2, a3, head=7)
    a4 = ap(t, B[2] + 1.8, 0.5)
    arrow(c, [(742, 560), (780, 560)], "muted", a4, 2, a4, head=8)
    box(c, 782, 528, 130, 64, "Inv", a4, "cyan", 22, sub="")
    text(c, "nghịch đảo 4 bit", 847, 612, 15, "muted", "Medium", False, a4, "center")
    arrow(c, [(912, 560), (950, 560), (950, 490), (980, 490)], "muted", a4, 2, a4, head=7)
    arrow(c, [(950, 560), (950, 640), (980, 640)], "muted", a4, 2, a4, head=7)
    box(c, 982, 462, 150, 56, "X(·, aH)", a4, "yellow", 17)
    box(c, 982, 612, 150, 56, "X(·, aH⊕aL)", a4, "green", 17)
    arrow(c, [(1132, 490), (1170, 490), (1170, y - 14), (1210, y - 14)], "muted", a4, 2, a4, head=7)
    arrow(c, [(1132, 640), (1170, 640), (1170, y + 14), (1210, y + 14)], "muted", a4, 2, a4, head=7)
    box(c, 1212, y - 32, 140, 64, "ImpInv", a4, "cyan", 20)
    arrow(c, [(1352, y), (1470, y)], "muted", a1, 2, a1, head=8)
    box(c, 1472, y - 32, 150, 64, "Affine", a1, "yellow", 20)
    text(c, "AffineTransform", 1547, y + 56, 15, "muted", "Medium", True, a1, "center")
    arrow(c, [(1622, y), (1660, y)], "muted", a1, 2, a1, head=8)
    box(c, 1662, y - 32, 160, 64, "byte_out", a1, "green", 18)
    g = ap(t, B[3], 0.5)
    if g > 0:
        text(c, "Module con trong MultiplicativeInv.sv:  Imp · ModuleS · ModuleC · ModuleX ×3 · Inv · ImpInv",
             W / 2, 790, 21, "text", "Medium", True, g, "center")
        text(c, "S-Box dùng trong SubBytes (16 cái mỗi vòng) và SubWord của KeyExpansion (4 cái)", W / 2, 830, 20,
             "muted", "Medium", False, g, "center")


# =====================================================================================  S12 PIPELINE
_STAGES = ["first", "R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "R9", "last", "reg11"]


@scene("s12_pipeline", 3, "AES_encryption: pipeline 12 tầng", "RTL/AES-CTR/AES_encryption/", beats=[
    "{y:AES_encryption} trải các vòng AES thành {c:12 tầng thanh ghi} nối tiếp.",
    "Mỗi tầng {c:AES_round}: thanh ghi → SubBytes → ShiftRows → MixColumns → AddRoundKey(round_key[i]).",
    ("Mỗi chu kỳ một khối mới vào, khối cũ tiến một tầng → {y:1 khối/chu kỳ} sau 12 chu kỳ trễ.", 1.5),
    "Vòng cuối bỏ MixColumns; {g:AES_finish} = 1 khi không tầng nào còn dữ liệu hợp lệ.",
    "Khi khối keystream tới tầng 10, {c:data_req} lấy plaintext tương ứng ra khỏi FIFO.",
])
def s12(c, t, B, D):
    a = ap(t, B[0], 0.5)
    x0, y0, sw, gap = 110, 270, 128, 12
    cyc = 0.45
    T = B[2]
    for i, s in enumerate(_STAGES):
        sa = ap(t, B[0] + 0.1 + i * 0.06, 0.4)
        x = x0 + i * (sw + gap)
        cn = "yellow" if s in ("first", "last") else ("green" if s == "reg11" else "cyan")
        hot = 0.0
        if t > T:
            n = (t - T) / cyc
            hot = 1.0 if (n - i) >= 0 and (n - i) < 14 and int(n - i) % 1 == 0 and n - i < 10 + 4 else 0.0
        card(c, x, y0, sw, 110, cn, sa, 0, fill=0x161A2E, r=10)
        text(c, s, x + sw / 2, y0 + 48, 22, "text", "Bold", True, sa, "center")
        rk = {"first": "rk[0]", "last": "rk[10]", "reg11": "out"}.get(s, f"rk[{i}]")
        text(c, rk, x + sw / 2, y0 + 82, 17, cn, "Medium", True, sa, "center")
        if i < 11:
            arrow(c, [(x + sw, y0 + 55), (x + sw + gap, y0 + 55)], "muted", sa, 2, sa, head=6)
    # blocks flowing
    if t > T:
        n = (t - T) / cyc
        for b in range(int(n) + 1):
            stage = n - b
            if 0 <= stage < 12.9:
                si = min(int(stage), 11)
                frac = ease_in_out(clamp((stage - si) * 3))
                x = x0 + si * (sw + gap) + frac * (sw + gap) * (1 if si < 11 else 0)
                if b > 17:
                    continue
                lab, cn = ("H", "yellow") if b == 0 else (("E", "green") if b == 17 else (f"KS{b}", "cyan"))
                c.drawRRect(rrect(x + 14, y0 - 46, sw - 28, 34, 8), paint(col(cn, 0.95 * a)))
                text(c, lab, x + sw / 2, y0 - 22, 18, "bg", "Bold", True, a, "center")
        text(c, f"chu kỳ {min(int(n), 40)}", 1810, y0 - 60, 20, "yellow", "SemiBold", True, a, "right")
        text(c, "khối 0 → H  ·  bộ đếm → KS (keystream)  ·  J0 → E", 110, y0 - 60, 18, "muted", "Medium", True, a)
    # zoom of AES_round
    z = ap(t, B[1], 0.5)
    if z > 0:
        bx = x0 + 3 * (sw + gap)
        arrow(c, [(bx + sw / 2, y0 + 110), (bx + sw / 2, 440)], "cyan", z, 2, z, dashed=True, head=8)
        card(c, 110, 444, 1690, 160, "cyan", z, 0.3 * z, fill=0x141729)
        text(c, "AES_round.sv", 140, 478, 20, "cyan", "Bold", True, z)
        parts = [("AES_register", "line"), ("SubBytes", "yellow"), ("ShiftRows", "cyan"), ("MixColumns", "green"),
                 ("AddRoundKeys", "yellow")]
        for k, (s, cn) in enumerate(parts):
            pa = ap(t, B[1] + 0.3 + k * 0.25, 0.4)
            x = 150 + k * 330
            box(c, x, 500, 260, 70, s, pa, cn, 22)
            if k < 4:
                arrow(c, [(x + 260, 535), (x + 328, 535)], "muted", pa, 2, pa, head=8)
        text(c, "← round_key[i]", 1490, 596, 17, "yellow", "Medium", True, ap(t, B[1] + 1.5, 0.4))
    f = ap(t, B[3], 0.5)
    if f > 0:
        card(c, 110, 640, 820, 200, "green", f, 0)
        text(c, "AES_last_round: không có MixColumns", 140, 688, 22, "text", "Bold", False, f)
        code(c, 130, 708, 780, ["assign AES_finish = ~(valid[0] | valid[1] | ... | valid[11]);"], "sv", t, B[3] + 0.3,
             "", 17, f, accent="green")
    d = ap(t, B[4], 0.5)
    if d > 0:
        card(c, 980, 640, 820, 200, "cyan", d, 0.3 * d)
        text(c, "data_req: đồng bộ keystream với FIFO", 1010, 688, 22, "text", "Bold", False, d)
        code(c, 1000, 708, 780, ["assign data_req = (data_type[10] == 2'b10);"], "sv", t, B[4] + 0.3, "", 17, d)


# =====================================================================================  S13 COUNTER + FIFO
@scene("s13_counter", 3, "Sinh bộ đếm, J0 và FIFO dữ liệu", "RTL/AES-CTR/counter_generator/  ·  FIFO/", beats=[
    "{y:counter_generator} ghép khối bộ đếm = {c:IV ‖ (CTR + 1)}.",
    "Khi CTR = 0, khối đó chính là {y:J0 = IV ‖ 1}: được chốt vào J0_register để cuối phiên tính E.",
    "CTR tăng mỗi khi nạp dữ liệu; chạm {r:0xFFFFFFFF} thì báo CTR_counter_overflow và CU ngừng nhận.",
    "Plaintext chờ trong {c:FIFO 16 × 129 bit}: 128 bit dữ liệu + 1 cờ {y:last}.",
    ("Keystream ra khỏi pipeline đúng lúc plaintext ra khỏi FIFO: {g:data_out = P ⊕ keystream}.", 0.8),
])
def s13(c, t, B, D):
    a = ap(t, B[0], 0.5)
    text(c, "counter_block", 96, 244, 20, "muted", "SemiBold", True, a)
    bitbar(c, 96, 260, [("IV (từ IV_register)", 96, "cyan"), ("CTR + 1", 32, "yellow")], 6.4, t, B[0] + 0.2)
    code(c, 96, 380, 820, ["assign counter_block = {IV_out, CTR_counter + 32'b1};"], "sv", t, B[0] + 0.6,
         "counter_block_generator.sv", 18, a)
    # CTR ticking
    j = ap(t, B[1], 0.5)
    if j > 0:
        card(c, 96, 500, 820, 150, "yellow", j, 0.4 * j * (1 - ap(t, B[2], 0.4)))
        text(c, "CTR_counter = 0  →  counter_block = IV ‖ 00000001 = J0", 126, 550, 21, "text", "SemiBold", True, j)
        text(c, "J0_register: if (CTR_counter == 32'b0) J0 <= counter_block;", 126, 592, 18, "muted", "Medium", True, j)
        text(c, "data_type 11 → output_unit đưa J0 vào pipeline → E = AES(J0)", 126, 628, 18, "muted", "Medium", True, j)
    o = ap(t, B[2], 0.5)
    if o > 0:
        card(c, 96, 680, 820, 150, "red", o, 0.3 * o)
        n = int(clamp((t - B[2]) / 2.5) * 6)
        vals = ["00000001", "00000002", "00000003", "…", "fffffffe", "ffffffff"]
        text(c, "CTR_counter: " + vals[min(n, 5)], 126, 730, 24, "red" if n >= 5 else "text", "SemiBold", True, o,
             rich=False)
        text(c, "assign CTR_counter_overflow = (CTR_counter == 32'hff_ff_ff_ff);", 126, 774, 17, "muted", "Medium",
             True, o)
        text(c, "→ CU hạ data_ready trong LOAD_DATA", 126, 806, 17, "red", "Medium", False, o)
    # FIFO
    f = ap(t, B[3], 0.5)
    if f > 0:
        fx, fy = 1000, 250
        card(c, fx, fy, 380, 600, "cyan", f, 0.2 * f, fill=0x141729)
        text(c, "FIFO  DEPTH = 16", fx + 190, fy - 12, 18, "cyan", "Bold", True, f, "center")
        fill_n = int(clamp((t - B[3] - 0.3) / 1.8) * 6)
        drain = int(clamp((t - B[4] - 0.5) / 2.0) * 6)
        for k in range(16):
            yy = fy + 14 + k * 36
            occ = drain <= k < fill_n
            c.drawRRect(rrect(fx + 14, yy, 352, 30, 6), paint(col("cyan" if occ else "line", (0.6 if occ else 0.5) * f)))
            if occ:
                text(c, f"P{k + 1}", fx + 34, yy + 22, 16, "bg", "Bold", True, f)
                lastflag = "1" if k == 5 else "0"
                text(c, f"last={lastflag}", fx + 350, yy + 22, 15, "bg", "Bold", True, f, "right")
        text(c, "{data_in_last, data_in} = 129 bit", fx + 190, fy + 630, 17, "muted", "Medium", True, f, "center")
    g = ap(t, B[4], 0.5)
    if g > 0:
        xor(c, 1530, 500, g, 30)
        arrow(c, [(1380, 500), (1498, 500)], "text", g, 3, g)
        text(c, "P (FIFO)", 1400, 486, 17, "text", "SemiBold", True, g)
        arrow(c, [(1530, 330), (1530, 468)], "cyan", g, 3, g)
        box(c, 1440, 264, 180, 64, "keystream", g, "cyan", 18, sub="")
        arrow(c, [(1530, 532), (1530, 620)], "green", g, 3, g)
        box(c, 1430, 624, 200, 70, "data_out", g, "green", 22, glow=0.5 * g)
        text(c, "data_req = 1 → r_en FIFO", 1530, 740, 17, "muted", "Medium", True, g, "center")
        if g > 0.9:
            flow(c, [(1530, 330), (1530, 466)], t, "cyan", 1, 120, 50, 3.5)
            flow(c, [(1380, 500), (1496, 500)], t, "yellow", 1, 120, 50, 3.5)


# =====================================================================================  S14 GF MULT
@scene("s14_gfmul", 3, "Bộ nhân GF(2¹²⁸) kiểu Karatsuba", "RTL/GCM-GHASH/GF128bitMultiply.sv", beats=[
    "Trái tim của GHASH: nhân 128 × 128 bit trong GF(2¹²⁸) — {y:mạch tổ hợp, xong trong 1 chu kỳ}.",
    ("{c:Karatsuba}: tách mỗi số thành nửa cao/thấp, chỉ cần {y:3} phép nhân nửa kích thước thay vì 4.", 1.0),
    ("Đệ quy X128 → X64 → X32 → X16 → X8: còn {y:81} bộ nhân 8 bit thay vì {r:256}.", 1.0),
    "Tích 256 bit được {g:ReductionBlock} rút gọn theo P(x) = x¹²⁸ + x⁷ + x² + x + 1.",
    "GHASH.sv đảo thứ tự bit trước và sau bộ nhân để khớp {c:quy ước bit của NIST}.",
])
def s14(c, t, B, D):
    a = ap(t, B[0], 0.5)
    k = ap(t, B[1], 0.5)
    card(c, 96, 236, 900, 250, "cyan", max(a * 0.6, k), 0.3 * k * (1 - ap(t, B[2], 0.4)))
    text(c, "a · b  với  a = a₁·x⁶⁴ ⊕ a₀ ,  b = b₁·x⁶⁴ ⊕ b₀", 126, 290, 22, "text", "SemiBold", True, max(a, k))
    for i, (s, cn) in enumerate((("P1 = a₁ · b₁", "yellow"), ("P0 = a₀ · b₀", "green"),
                                 ("P2 = (a₁ ⊕ a₀) · (b₁ ⊕ b₀)", "cyan"))):
        text(c, s, 126, 340 + i * 38, 22, cn, "SemiBold", True, ap(t, B[1] + 0.3 + i * 0.3, 0.4))
    text(c, "a·b = P1·x¹²⁸ ⊕ (P1⊕P0⊕P2)·x⁶⁴ ⊕ P0", 126, 466, 22, "text", "Bold", True, ap(t, B[1] + 1.4, 0.4))
    # reduction
    r = ap(t, B[3], 0.5)
    card(c, 1030, 236, 794, 250, "green", max(a * 0.4, r), 0.3 * r)
    text(c, "ReductionBlock", 1060, 282, 24, "green", "Bold", True, max(a * 0.5, r))
    bitbar(c, 1060, 310, [("tích 256 bit", 256, "yellow")], 2.6, t, B[3] + 0.2, h=48, size=18)
    text(c, "mod  x¹²⁸ + x⁷ + x² + x + 1", 1060, 420, 22, "text", "SemiBold", True, r)
    bitbar(c, 1460, 380, [("128 bit", 128, "green")], 2.6, t, B[3] + 0.9, h=48, size=18) if r > 0 else None
    # pyramid
    p = ap(t, B[2], 0.5)
    levels = [("X128", 1, "yellow"), ("X64", 3, "cyan"), ("X32", 9, "cyan"), ("X16", 27, "cyan"), ("X8", 81, "green")]
    y = 548
    for li, (name, n, cn) in enumerate(levels):
        la = ap(t, B[2] + 0.1 + li * 0.45, 0.5) if li else max(a, p)
        if la <= 0:
            continue
        size = [120, 70, 44, 26, 15][li]
        g = [0, 30, 14, 8, 4][li]
        total = n * size + (n - 1) * g
        x0 = W / 2 - total / 2 + 60
        for q in range(n):
            qa = la * ap(t, B[2] + li * 0.45 + q * 0.01, 0.3) if li else la
            c.drawRRect(rrect(x0 + q * (size + g), y + li * 62, size, 40, 5), paint(col(cn, 0.85 * qa)))
        text(c, f"{name} × {n}", 220, y + li * 62 + 28, 20, cn, "Bold", True, la, "right")
    if p > 0:
        text(c, "81 vs 256 bộ nhân 8 bit", 1824, 870, 20, "yellow", "Bold", True, ap(t, B[2] + 2.5, 0.4), "right")
    b = ap(t, B[4], 0.5)
    if b > 0:
        chip(c, "H_nist[i] = H_reg[127 − i]  ·  bit reverse", 1824 - 470, 236 - 50 + 0, 18, "cyan", b)


# =====================================================================================  S15 GHASH
_GH_CODE = [
    "assign ghash_en = (load_AAD ^ load_CT ^ length_block_valid)",
    "                  & !ghash_finish;",
    "assign multiply_in = ghash_out ^ data_in;",
    "",
    "always_ff @(posedge clk, posedge finish_reset)",
    "  if (finish_reset)  ghash_out <= 128'h0;",
    "  else if (ghash_en) ghash_out <= multiply_out;",
]


@scene("s15_ghash_rtl", 3, "GHASH.sv và LengthBlockCounter.sv", "RTL/GCM-GHASH/", beats=[
    "{y:GHASH.sv}: một thanh ghi tích lũy {c:ghash_out} và một bộ nhân, cập nhật mỗi chu kỳ.",
    "MUX chọn đầu vào theo thứ tự: {y:AAD} → {g:CT} → {c:khối độ dài}.",
    ("{y:LengthBlockCounter} cộng 16 cho mỗi khối (đếm byte), ghép thêm 3 bit 0 để đổi ra số bit.", 0.8),
    "Nạp xong khối độ dài → {g:ghash_finish} = 1, kết quả sẵn sàng cho Tag.",
])
def s15(c, t, B, D):
    a = ap(t, B[0], 0.5)
    # loop diagram
    m = ap(t, B[1], 0.5)
    card(c, 120, 260, 150, 240, "yellow", max(a * 0.4, m), 0, r=12)
    text(c, "MUX", 195, 290, 20, "yellow", "Bold", True, max(a * 0.5, m), "center")
    seq = [("AAD", "yellow"), ("CT", "green"), ("length", "cyan")]
    T = B[1] + 0.5
    cur = int(clamp((t - T) / 1.2, 0, 2.99)) if t > T else -1
    for i, (s, cn) in enumerate(seq):
        on = cur == i
        c.drawRRect(rrect(135, 310 + i * 60, 120, 46, 8), paint(col(cn, (0.9 if on else 0.2) * m)))
        text(c, s, 195, 340 + i * 60, 18, "bg" if on else cn, "Bold", True, m, "center")
    arrow(c, [(270, 380), (360, 380)], "muted", a, 3, a)
    xor(c, 388, 380, a, 26)
    arrow(c, [(414, 380), (490, 380)], "muted", a, 3, a)
    box(c, 492, 330, 250, 100, "GF128bitMultiply", a, "cyan", 19, glow=0.3 * a * pulse(t), sub="× H")
    arrow(c, [(742, 380), (810, 380)], "muted", a, 3, a)
    box(c, 812, 340, 180, 80, "ghash_out", a, "green", 20, glow=0.4 * a)
    arrow(c, [(902, 420), (902, 470), (388, 470), (388, 408)], "green", a, 3, a)
    text(c, "phản hồi", 640, 494, 16, "muted", "Medium", False, a, "center")
    if a > 0.9:
        flow(c, [(902, 422), (902, 470), (388, 470), (388, 410)], t, "green", 0.9, 160, 70, 3.5)
    # code
    code(c, 1030, 236, 794, _GH_CODE, "sv", t, B[0] + 0.3, "GHASH.sv", 17, a,
         hl=(0, 2) if t < B[3] else (4, 6), hl_alpha=ap(t, B[1], 0.4))
    # length block
    l = ap(t, B[2], 0.5)
    if l > 0:
        card(c, 120, 560, 1704, 300, "cyan", l, 0.2 * l, fill=0x141729)
        text(c, "LengthBlockCounter.sv", 150, 600, 22, "cyan", "Bold", True, l)
        nA = min(2, int(clamp((t - B[2] - 0.5) / 1.4) * 3))
        nC = min(3, int(clamp((t - B[2] - 1.2) / 1.6) * 4))
        text(c, f"AAD_cnt = {16 * nA:>3}   (byte)", 150, 650, 22, "yellow", "SemiBold", True, l, rich=False)
        text(c, f"CT_cnt  = {16 * nC:>3}   (byte)", 150, 690, 22, "green", "SemiBold", True, l, rich=False)
        text(c, "+16 mỗi lần load_AAD / load_CT", 600, 670, 18, "muted", "Medium", True, l)
        bitbar(c, 150, 726, [("AAD_cnt", 61, "yellow"), ("000", 3, "muted", 12), ("CT_cnt", 61, "green"),
                              ("000", 3, "muted", 12)], 5.6, t, B[2] + 0.8, h=50, size=17)
        text(c, "= len(A) ‖ len(C) tính bằng bit (×8)", 1000, 690, 20, "text", "SemiBold", True, ap(t, B[2] + 1.6, 0.4))
    g = ap(t, B[3], 0.5)
    if g > 0:
        chip(c, "length_block_valid ← CT_last  →  ghash_finish = 1", 1000, 590, 19, "green", g, fill="green")


# =====================================================================================  S16 TAG PROCESSING
@scene("s16_tagproc", 3, "TagProcessing: Tag và verify_pass", "RTL/GCM-GHASH/TagProcessing.sv", beats=[
    "{y:TagProcessing} giữ ba thanh ghi: {c:H_reg}, {c:E_reg} và {c:tag_ref_reg}.",
    "H_reg chỉ bị xóa khi {y:nạp khóa mới} — H được giữ lại giữa các thông điệp (Key Reuse).",
    ("{g:Tag = ghash_out ⊕ E_reg}. Khi giải mã: {y:verify_pass} = (Tag == tag_ref).", 0.8),
    "Mã hóa: GHASH nhận CT = P ⊕ keystream. Giải mã: CT {c:chính là dữ liệu vào}.",
])
def s16(c, t, B, D):
    a = ap(t, B[0], 0.5)
    regs = [("H_reg", "H_reset = ~rst_n | load_key", "yellow"), ("E_reg", "finish_reset", "cyan"),
            ("tag_ref_reg", "finish_reset", "green")]
    for i, (s, rst, cn) in enumerate(regs):
        ra = ap(t, B[0] + 0.2 + i * 0.2, 0.5)
        y = 240 + i * 130
        hot = (i == 0) * ap(t, B[1], 0.4) * (1 - ap(t, B[2], 0.4))
        box(c, 110, y, 300, 80, s, ra, cn, 26, glow=hot, sub="")
        text(c, "reset: " + rst, 110 + 150, y + 104, 16, "yellow" if hot > 0.3 else "muted", "Medium", True, ra, "center")
    t2 = ap(t, B[2], 0.5)
    box(c, 950, 260, 220, 80, "ghash_out", t2, "green", 20)
    xor(c, 1060, 420, t2, 28)
    arrow(c, [(1060, 340), (1060, 390)], "green", t2, 3, t2, head=8)
    arrow(c, [(410, 428), (1030, 428)], "cyan", t2, 3, t2, head=9)
    arrow(c, [(1088, 420), (1190, 420)], "green", t2, 3, t2)
    box(c, 1192, 380, 170, 80, "tag", t2, "green", 24, glow=0.5 * t2)
    # comparator
    box(c, 1440, 470, 120, 80, "==", t2, "yellow", 30)
    arrow(c, [(1277, 460), (1277, 510), (1438, 510)], "muted", t2, 3, t2, head=8)
    arrow(c, [(410, 558), (1360, 558), (1360, 530), (1438, 530)], "muted", t2, 3, t2, head=8)
    arrow(c, [(1560, 510), (1630, 510)], "yellow", t2, 3, t2)
    box(c, 1632, 470, 190, 80, "verify_pass", t2, "yellow", 19, glow=0.4 * t2)
    code(c, 110, 640, 1000, ["assign verify_pass = mode && tag_process_valid && (tag == tag_ref_reg);"], "sv", t,
         B[2] + 0.5, "TagProcessing.sv", 18, t2)
    m = ap(t, B[3], 0.5)
    if m > 0:
        code(c, 1150, 640, 674, ["assign CT = mode ? FIFO_data[127:0]", "            : (FIFO_data[127:0] ^ keystream);"],
             "sv", t, B[3] + 0.2, "AES_CTR.sv", 18, m, accent="yellow")
        text(c, "mode = 0: mã hóa   ·   mode = 1: giải mã", 1487, 810, 19, "muted", "SemiBold", False, m, "center")


# =====================================================================================  S17 CU FSM
_ST = ["IDLE", "KEY_EXPANSION", "WAIT_H_CAL", "WAIT_TAG_REF", "WAIT_AAD", "LOAD_AAD",
       "WAIT_DATA", "LOAD_DATA", "WAIT_PROCESS_FINISH", "VERIFY_PASS", "FINISH"]
_POS = {}
for _i, _s in enumerate(_ST[:6]):
    _POS[_s] = (210 + _i * 300, 360)
for _i, _s in enumerate(_ST[6:]):
    _POS[_s] = (1710 - _i * 300, 620)
_OUTS = {"IDLE": "key_ready = 1  (IV_ready nếu H_loaded)", "KEY_EXPANSION": "expansion_en = 1",
         "WAIT_H_CAL": "IV_ready / tag_ref_ready nếu chưa nạp", "WAIT_TAG_REF": "tag_ref_ready = 1",
         "WAIT_AAD": "AAD_ready = 1", "LOAD_AAD": "AAD_ready = 1", "WAIT_DATA": "data_ready = 1",
         "LOAD_DATA": "data_ready = !CTR_counter_overflow", "WAIT_PROCESS_FINISH": "chờ AES_finish & tag xong",
         "VERIFY_PASS": "verify_done = 1", "FINISH": "finish = 1  →  finish_reset"}
_ENC = ["IDLE", "KEY_EXPANSION", "WAIT_H_CAL", "WAIT_AAD", "LOAD_AAD", "WAIT_DATA", "LOAD_DATA",
        "WAIT_PROCESS_FINISH", "FINISH", "IDLE"]
_DEC = ["IDLE", "KEY_EXPANSION", "WAIT_H_CAL", "WAIT_TAG_REF", "WAIT_AAD", "LOAD_AAD", "WAIT_DATA", "LOAD_DATA",
        "WAIT_PROCESS_FINISH", "VERIFY_PASS", "FINISH", "IDLE"]
_REU = ["IDLE", "WAIT_AAD", "WAIT_DATA", "LOAD_DATA", "WAIT_PROCESS_FINISH", "FINISH", "IDLE"]


def _edge(c, s0, s1, a, cn="muted", w=2.5, route=None):
    (x0, y0), (x1, y1) = _POS[s0], _POS[s1]
    if route:
        pts = route
    elif y0 == y1:
        d = 1 if x1 > x0 else -1
        pts = [(x0 + d * 118, y0), (x1 - d * 118, y1)]
    else:
        pts = [(x0, y0 + 40 * (1 if y1 > y0 else -1)), (x1, y1 - 40 * (1 if y1 > y0 else -1))]
    arrow(c, pts, cn, a, w, a, head=10)


@scene("s17_cu", 3, "CU: máy trạng thái 11 trạng thái", "RTL/CU/CU.sv", beats=[
    "{y:CU.sv} là FSM 11 trạng thái điều khiển toàn bộ một phiên.",
    ("Mã hóa: nạp key → mở rộng khóa → chờ H → AAD → dữ liệu → chờ xử lý xong → {g:FINISH}.", 3.0),
    ("Giải mã (mode = 1): thêm {y:WAIT_TAG_REF} và {y:VERIFY_PASS} để báo kết quả kiểm tra.", 3.0),
    ("Chỉ nạp IV (Key Reuse) → nhảy thẳng từ IDLE; {c:no_AAD} → bỏ qua bước AAD.", 2.5),
    "FINISH phát {y:finish} → finish_reset xóa trạng thái thông điệp, sẵn sàng phiên mới.",
])
def s17(c, t, B, D):
    a = ap(t, B[0], 0.6)
    # which path is active
    path, T0, T1 = None, 0, 0
    for k, p in ((1, _ENC), (2, _DEC), (3, _REU)):
        if B[k] + 0.4 <= t < B[k + 1]:
            path, T0, T1 = p, B[k] + 0.4, B[k + 1] - 0.3
    active, prev = None, None
    if path:
        n = clamp((t - T0) / (T1 - T0)) * (len(path) - 1)
        idx = min(int(n), len(path) - 1)
        active = path[idx]
        prev = path[idx - 1] if idx else None
    if t >= B[4]:
        active = "FINISH" if (t - B[4]) % 3 < 1.8 else "IDLE"
    # edges main
    main = [("IDLE", "KEY_EXPANSION"), ("KEY_EXPANSION", "WAIT_H_CAL"), ("WAIT_H_CAL", "WAIT_TAG_REF"),
            ("WAIT_TAG_REF", "WAIT_AAD"), ("WAIT_AAD", "LOAD_AAD"), ("WAIT_DATA", "LOAD_DATA"),
            ("LOAD_DATA", "WAIT_PROCESS_FINISH"), ("WAIT_PROCESS_FINISH", "VERIFY_PASS"), ("VERIFY_PASS", "FINISH")]
    for s0, s1 in main:
        _edge(c, s0, s1, a)
    _edge(c, "LOAD_AAD", "WAIT_DATA", a, route=[(1710, 398), (1710, 582)])
    _edge(c, "FINISH", "IDLE", a, "green", route=[(392, 620), (210, 620), (210, 398)])
    # skips
    s = a * 0.9
    arrow(c, [(810, 322), (810, 282), (1410, 282), (1410, 322)], "cyan", a, 2, s, head=9, dashed=True)
    text(c, "mode = 0", 1110, 274, 16, "cyan", "SemiBold", True, s, "center")
    arrow(c, [(210, 322), (210, 244), (1450, 244), (1450, 322)], "yellow", a, 2, s, head=9, dashed=True)
    text(c, "chỉ load_IV (Key Reuse)", 830, 236, 16, "yellow", "SemiBold", True, s, "center")
    arrow(c, [(1450, 398), (1600, 570), (1625, 585)], "cyan", a, 2, s, head=9, dashed=True)
    text(c, "no_AAD", 1528, 512, 16, "cyan", "SemiBold", True, s, "right")
    arrow(c, [(1110, 658), (1110, 705), (510, 705), (510, 658)], "cyan", a, 2, s, head=9, dashed=True)
    text(c, "mode = 0", 810, 728, 16, "cyan", "SemiBold", True, s, "center")
    arrow(c, [(850, 398), (850, 460), (545, 565), (528, 580)], "red", a, 2, s * 0.8, head=9, dashed=True)
    text(c, "không có IV", 700, 480, 16, "red", "SemiBold", True, s * 0.8, "right")
    # nodes
    for i, st in enumerate(_ST):
        x, y = _POS[st]
        na = ap(t, B[0] + 0.1 + i * 0.07, 0.4)
        on = st == active
        cn = "yellow" if on else ("green" if st in ("FINISH", "IDLE") else "cyan")
        sz = 17 if len(st) > 14 else 19
        card(c, x - 118, y - 38, 236, 76, cn, na, 1.0 if on else 0, fill=0x3A3420 if on else "card", r=38)
        text(c, st, x, y + 7, sz, "yellow" if on else "text", "Bold", True, na, "center")
    # outputs of active state
    if active:
        card(c, 460, 770, 1000, 76, "yellow", a, 0.3, fill=0x141729)
        text(c, f"{active}:  {_OUTS[active]}", 960, 818, 22, "text", "SemiBold", True, a, "center", rich=False)
