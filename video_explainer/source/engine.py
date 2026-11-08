"""Design system + drawing primitives for the AES-GCM explainer (Skia, 1920x1080, 30 fps)."""
import math
import re
import numpy as np
import skia

W, H, FPS = 1920, 1080, 30

# ---------------------------------------------------------------- palette
HEX = dict(
    bg=0x151827, text=0xF2F3F7, yellow=0xFFD43B, cyan=0x20D9E8, green=0x55E6A5,
    red=0xF07178, muted=0x9299AD, card=0x1C2038, card2=0x232842, line=0x2C3252,
)


def col(name_or_hex, a=1.0):
    h = HEX[name_or_hex] if isinstance(name_or_hex, str) else name_or_hex
    a = max(0.0, min(1.0, a))
    return skia.Color((h >> 16) & 255, (h >> 8) & 255, h & 255, int(round(a * 255)))


# ---------------------------------------------------------------- fonts
_INTER = "/usr/share/fonts/opentype/inter/Inter-{}.otf"
_JB = "/home/claude/fonts/jb/fonts/ttf/JetBrainsMono-{}.ttf"
_TF = {}


def tf(weight="Bold", mono=False):
    key = (weight, mono)
    if key not in _TF:
        _TF[key] = skia.Typeface.MakeFromFile((_JB if mono else _INTER).format(weight))
    return _TF[key]


_FONTS = {}


def font(size, weight="Bold", mono=False):
    key = (size, weight, mono)
    if key not in _FONTS:
        f = skia.Font(tf(weight, mono), size)
        f.setEdging(skia.Font.Edging.kAntiAlias)
        f.setSubpixel(True)
        _FONTS[key] = f
    return _FONTS[key]


_DVF = {}


def _dv(size, weight, mono):
    bold = weight in ("Bold", "Black", "ExtraBold", "SemiBold")
    key = (size, bold, mono)
    if key not in _DVF:
        name = ("DejaVuSansMono" if mono else "DejaVuSans") + ("-Bold" if bold else "")
        f = skia.Font(skia.Typeface.MakeFromFile(f"/usr/share/fonts/truetype/dejavu/{name}.ttf"), size * 0.92)
        f.setEdging(skia.Font.Edging.kAntiAlias)
        f.setSubpixel(True)
        _DVF[key] = f
    return _DVF[key]


_SEG = {}


def segs(s, size, weight="Bold", mono=False):
    """Splits s into (text, font) runs, falling back to DejaVu for missing glyphs and Inter's oversized ⊕."""
    key = (s, size, weight, mono)
    r = _SEG.get(key)
    if r is None:
        f = font(size, weight, mono)
        t = f.getTypeface()
        r, cur, curfb = [], "", False
        for ch in s:
            fb = (ch == "⊕" and not mono) or (ch > "~" and t.unicharToGlyph(ord(ch)) == 0)
            if cur and fb != curfb:
                r.append((cur, _dv(size, weight, mono) if curfb else f))
                cur = ""
            cur += ch
            curfb = fb
        if cur:
            r.append((cur, _dv(size, weight, mono) if curfb else f))
        _SEG[key] = r
    return r


def ds(c, s, x, y, size, weight, mono, p):
    """drawString with glyph fallback; returns advance."""
    x0 = x
    for part, f in segs(s, size, weight, mono):
        c.drawString(part, x, y, f, p)
        x += f.measureText(part)
    return x - x0


def tw(s, size, weight="Bold", mono=False):
    return sum(f.measureText(p) for p, f in segs(s, size, weight, mono))


# ---------------------------------------------------------------- easing
def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def ease_out(x):
    x = clamp(x)
    return 1 - (1 - x) ** 3


def ease_in_out(x):
    x = clamp(x)
    return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


def back_out(x):
    x = clamp(x)
    c1 = 1.4
    return 1 + (c1 + 1) * (x - 1) ** 3 + c1 * (x - 1) ** 2


def ap(t, start, dur=0.5, fn=ease_out):
    """Eased progress of an animation that starts at `start` and lasts `dur`."""
    if dur <= 0:
        return 1.0 if t >= start else 0.0
    return fn((t - start) / dur)


def lerp(a, b, x):
    return a + (b - a) * x


def pulse(t, period=1.6):
    return 0.5 + 0.5 * math.sin(2 * math.pi * t / period)


# ---------------------------------------------------------------- paints
def paint(color, stroke=0, aa=True, blur=0):
    p = skia.Paint(Color=color, AntiAlias=aa)
    if stroke:
        p.setStyle(skia.Paint.kStroke_Style)
        p.setStrokeWidth(stroke)
        p.setStrokeCap(skia.Paint.kRound_Cap)
        p.setStrokeJoin(skia.Paint.kRound_Join)
    if blur:
        p.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, blur))
    return p


# ---------------------------------------------------------------- background
_BG = None


def _make_bg():
    surf = skia.Surface(W, H)
    c = surf.getCanvas()
    c.clear(col("bg"))
    minor, major = paint(col(0xFFFFFF, 0.028), 1), paint(col(0xFFFFFF, 0.05), 1)
    for x in range(0, W + 1, 40):
        c.drawLine(x + 0.5, 0, x + 0.5, H, major if x % 200 == 0 else minor)
    for y in range(20, H + 1, 40):
        c.drawLine(0, y + 0.5, W, y + 0.5, major if (y - 20) % 200 == 0 else minor)
    # vignette
    p = skia.Paint(Shader=skia.GradientShader.MakeRadial(
        (W / 2, H / 2), W * 0.75, [col("bg", 0.0), col(0x0B0D18, 0.75)], [0.45, 1.0]))
    c.drawRect(skia.Rect(0, 0, W, H), p)
    return surf.makeImageSnapshot()


def background(c, gt):
    """gt = global time, so the ambience continues across scene files."""
    global _BG
    if _BG is None:
        _BG = _make_bg()
    c.drawImage(_BG, 0, 0)
    for cx, cy, r, h, a, ph in ((0.18, 0.22, 700, 0x20D9E8, 0.07, 0), (0.85, 0.75, 650, 0x5A4FD0, 0.08, 2.1),
                                (0.7, 0.15, 500, 0x55E6A5, 0.035, 4.0)):
        x = W * cx + 60 * math.sin(gt / 9 + ph)
        y = H * cy + 40 * math.cos(gt / 11 + ph)
        p = skia.Paint(Shader=skia.GradientShader.MakeRadial((x, y), r, [col(h, a), col(h, 0)]))
        c.drawCircle(x, y, r, p)


# ---------------------------------------------------------------- rich text
MARK = {"y": "yellow", "c": "cyan", "g": "green", "r": "red", "m": "muted", "w": "text"}
_TOKEN = re.compile(r"\{([ycgrmw]):([^{}]*)\}")


def runs(s, base="text"):
    """'a {y:b} c' -> [(text, colorname)]."""
    out, pos = [], 0
    for m in _TOKEN.finditer(s):
        if m.start() > pos:
            out.append((s[pos:m.start()], base))
        out.append((m.group(2), MARK[m.group(1)]))
        pos = m.end()
    if pos < len(s):
        out.append((s[pos:], base))
    return out


def plain(s):
    return _TOKEN.sub(lambda m: m.group(2), s)


def words(s, base="text"):
    """Splits rich text into (word_with_trailing_space, color) units."""
    out = []
    for text, cname in runs(s, base):
        for piece in re.findall(r"\S+\s*|\s+", text):
            out.append((piece, cname))
    return out


def text(c, s, x, y, size, color="text", weight="Bold", mono=False, alpha=1.0, align="left", rich=True):
    """Draws (rich) text, baseline at y. Returns width."""
    parts = runs(s, color) if rich else [(s, color)]
    total = sum(tw(p, size, weight, mono) for p, _ in parts)
    if align == "center":
        x -= total / 2
    elif align == "right":
        x -= total
    for p, cn in parts:
        x += ds(c, p, x, y, size, weight, mono, paint(col(cn, alpha)))
    return total


def wrap(s, size, maxw, weight="Bold", mono=False):
    """Wraps rich text into lines of word units."""
    lines, cur, curw = [], [], 0.0
    for wd, cn in words(s):
        ww = tw(wd, size, weight, mono)
        if cur and curw + tw(wd.rstrip(), size, weight, mono) > maxw:
            lines.append(cur)
            cur, curw = [], 0.0
            if not wd.strip():
                continue
        cur.append((wd, cn))
        curw += ww
    if cur:
        lines.append(cur)
    return lines


def para(c, s, x, y, size, maxw, color="text", weight="SemiBold", alpha=1.0, lh=1.35, mono=False):
    lines = wrap(s, size, maxw, weight, mono)
    for i, ln in enumerate(lines):
        xx = x
        for wd, cn in ln:
            cname = color if cn == "text" else cn
            xx += ds(c, wd, xx, y + i * size * lh, size, weight, mono, paint(col(cname, alpha)))
    return len(lines) * size * lh


# ---------------------------------------------------------------- shapes
def rrect(x, y, w, h, r=14):
    return skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(x, y, w, h), r, r)


def card(c, x, y, w, h, accent="cyan", alpha=1.0, glow=0.0, fill="card", r=14, border=2.0):
    if alpha <= 0:
        return
    rr = rrect(x, y, w, h, r)
    if glow > 0:
        c.drawRRect(rr, paint(col(accent, 0.55 * glow * alpha), 6, blur=14))
    c.drawRRect(rr, paint(col(fill, 0.94 * alpha)))
    c.drawRRect(rr, paint(col(accent, 0.75 * alpha), border))


def chip(c, s, x, y, size=22, color="cyan", alpha=1.0, mono=True, fill=None, align="left"):
    """Small pill label; (x,y) is the top-left (or top-center). Returns (w,h)."""
    w = tw(plain(s), size, "SemiBold" if mono else "Bold", mono) + size * 1.1
    h = size * 1.7
    if align == "center":
        x -= w / 2
    rr = rrect(x, y, w, h, h / 2)
    c.drawRRect(rr, paint(col(fill or color, (0.16 if not fill else 0.95) * alpha)))
    c.drawRRect(rr, paint(col(color, 0.8 * alpha), 1.5))
    text(c, s, x + size * 0.55, y + h * 0.69, size, "text" if fill is None else "bg",
         "SemiBold" if mono else "Bold", mono, alpha)
    return w, h


def glow_dot(c, x, y, r, color, alpha=1.0):
    c.drawCircle(x, y, r * 2.4, paint(col(color, 0.35 * alpha), blur=r * 1.6))
    c.drawCircle(x, y, r, paint(col(color, alpha)))


# ---------------------------------------------------------------- paths / arrows
def poly_len(pts):
    return sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))


def poly_at(pts, d):
    """Point and direction at distance d along a polyline."""
    for i in range(len(pts) - 1):
        seg = math.dist(pts[i], pts[i + 1])
        if d <= seg or i == len(pts) - 2:
            k = 0 if seg == 0 else clamp(d / seg)
            (x0, y0), (x1, y1) = pts[i], pts[i + 1]
            return (x0 + (x1 - x0) * k, y0 + (y1 - y0) * k), math.atan2(y1 - y0, x1 - x0)
        d -= seg
    return pts[-1], 0.0


def poly_partial(pts, frac):
    total = poly_len(pts) * clamp(frac)
    out, acc = [pts[0]], 0.0
    for i in range(len(pts) - 1):
        seg = math.dist(pts[i], pts[i + 1])
        if acc + seg >= total:
            k = 0 if seg == 0 else (total - acc) / seg
            (x0, y0), (x1, y1) = pts[i], pts[i + 1]
            out.append((x0 + (x1 - x0) * k, y0 + (y1 - y0) * k))
            return out
        out.append(pts[i + 1])
        acc += seg
    return out


def arrow(c, pts, color="muted", prog=1.0, width=3, alpha=1.0, head=13, dashed=False):
    if prog <= 0 or alpha <= 0:
        return
    pts = [tuple(p) for p in pts]
    part = poly_partial(pts, prog)
    path = skia.Path()
    path.moveTo(*part[0])
    for p in part[1:]:
        path.lineTo(*p)
    pt = paint(col(color, alpha), width)
    if dashed:
        pt.setPathEffect(skia.DashPathEffect.Make([10, 8], 0))
    c.drawPath(path, pt)
    if prog > 0.97 and head:
        (x, y), ang = poly_at(pts, poly_len(pts))
        hp = skia.Path()
        hp.moveTo(x, y)
        hp.lineTo(x - head * math.cos(ang - 0.45), y - head * math.sin(ang - 0.45))
        hp.lineTo(x - head * math.cos(ang + 0.45), y - head * math.sin(ang + 0.45))
        hp.close()
        c.drawPath(hp, paint(col(color, alpha)))


def flow(c, pts, t, color="cyan", alpha=1.0, speed=220, gap=90, r=4):
    """Dots travelling along a path: shows data moving."""
    if alpha <= 0:
        return
    L = poly_len(pts)
    off = (t * speed) % gap
    d = off
    while d < L - 6:
        (x, y), _ = poly_at(pts, d)
        fade = clamp(d / 30) * clamp((L - d) / 30)
        glow_dot(c, x, y, r, color, alpha * fade)
        d += gap


def packet(c, pts, k, label, color="yellow", alpha=1.0, size=18):
    """A labelled token at fraction k along a path."""
    if alpha <= 0 or k < 0 or k > 1:
        return
    (x, y), _ = poly_at(pts, poly_len(pts) * k)
    w = tw(label, size, "SemiBold", True) + 18
    rr = rrect(x - w / 2, y - 15, w, 30, 8)
    c.drawRRect(rr, paint(col(color, 0.4 * alpha), 4, blur=8))
    c.drawRRect(rr, paint(col(color, 0.95 * alpha)))
    text(c, label, x, y + 6, size, "bg", "Bold", True, alpha, "center")


# ---------------------------------------------------------------- composite widgets
def node(c, x, y, w, h, title, sub="", accent="cyan", alpha=1.0, glow=0.0, tsize=26, ssize=19,
         mono_title=False, fill="card"):
    card(c, x, y, w, h, accent, alpha, glow, fill)
    if sub:
        text(c, title, x + w / 2, y + h / 2 - 4, tsize, "text", "Bold", mono_title, alpha, "center")
        text(c, sub, x + w / 2, y + h / 2 + ssize + 6, ssize, "muted", "Medium", False, alpha, "center")
    else:
        text(c, title, x + w / 2, y + h / 2 + tsize * 0.36, tsize, "text", "Bold", mono_title, alpha, "center")


# ---- syntax highlighting
SV_KW = set("""module endmodule input output logic assign always_ff always_comb always if else begin end case endcase
default posedge negedge or parameter int typedef enum genvar generate endgenerate for wire""".split())
PY_KW = set("""def return if else elif for in while import from raise class not and or None True False with
try except as lambda yield""".split())
_TOK = re.compile(r"(//.*|#.*|\"[^\"]*\"|'[^']*'|\b\d+'[bdh][0-9a-fA-F_]+\b|0x[0-9A-Fa-f_]+|\b\d+(\.\d+)?\b|[A-Za-z_]\w*|\s+|.)")


def highlight(line, lang):
    out = []
    kw = SV_KW if lang == "sv" else PY_KW
    prev = ""
    for m in _TOK.finditer(line):
        s = m.group(0)
        if (lang == "sv" and s.startswith("//")) or (lang == "py" and s.startswith("#")):
            out.append((s, "muted"))
        elif s[0] in "\"'" and len(s) > 1:
            out.append((s, "green"))
        elif re.match(r"^(\d|0x)", s):
            out.append((s, "yellow"))
        elif s in kw:
            out.append((s, "cyan"))
        elif re.match(r"^[A-Za-z_]\w*$", s) and prev == "def":
            out.append((s, "yellow"))
        elif re.match(r"^[A-Za-z_]\w*$", s) and line[m.end():m.end() + 1] == "(":
            out.append((s, "green"))
        else:
            out.append((s, "text"))
        if s.strip():
            prev = s
    return out


def code(c, x, y, w, lines, lang="sv", t=10.0, start=0.0, fname="", size=22, alpha=1.0,
         hl=None, hl_alpha=0.0, hl_color="yellow", accent="cyan", lh=1.55, stagger=0.05, glow=0.0):
    """Code window. hl = (first, last) line indexes (0-based) to highlight."""
    lh_px = size * lh
    top = 46
    h = top + len(lines) * lh_px + 22
    card(c, x, y, w, h, accent, alpha, glow, fill=0x111425)
    for i, cc in enumerate((0xF07178, 0xFFD43B, 0x55E6A5)):
        c.drawCircle(x + 24 + i * 20, y + 23, 6, paint(col(cc, 0.85 * alpha)))
    if fname:
        text(c, fname, x + w - 20, y + 30, 18, "muted", "Medium", True, alpha, "right")
    c.drawLine(x, y + top - 4, x + w, y + top - 4, paint(col("line", alpha), 1))
    f = font(size, "Regular", True)
    if hl and hl_alpha > 0:
        a, b = hl
        ry = y + top + 4 + a * lh_px
        rr = skia.Rect.MakeXYWH(x + 6, ry, w - 12, (b - a + 1) * lh_px)
        c.drawRect(rr, paint(col(hl_color, 0.13 * hl_alpha * alpha)))
        c.drawRect(skia.Rect.MakeXYWH(x + 6, ry, 4, (b - a + 1) * lh_px), paint(col(hl_color, hl_alpha * alpha)))
    for i, ln in enumerate(lines):
        la = alpha * ap(t, start + i * stagger, 0.3)
        if la <= 0:
            continue
        dim = 1.0
        if hl and hl_alpha > 0 and not (hl[0] <= i <= hl[1]):
            dim = 1 - 0.55 * hl_alpha
        by = y + top + 4 + i * lh_px + lh_px * 0.72
        text(c, f"{i + 1:>2}", x + 18, by, size - 4, "muted", "Regular", True, la * 0.6, rich=False)
        xx = x + 62 + (1 - ease_out(clamp((t - start - i * stagger) / 0.3))) * 14
        for s, cn in highlight(ln, lang):
            xx += ds(c, s, xx, by, size, "Regular", True, paint(col(cn, la * dim)))
    return h


def table(c, x, y, colw, rows, t, start, rowh=52, size=22, alpha=1.0, header_color="cyan",
          stagger=0.12, mono_cols=(), hl_row=None, hl_alpha=0.0):
    """rows[0] is the header. Returns height."""
    W_ = sum(colw)
    for r, row in enumerate(rows):
        ra = alpha * ap(t, start + r * stagger, 0.35)
        if ra <= 0:
            continue
        ry = y + r * rowh
        if r == 0:
            c.drawRRect(rrect(x, ry, W_, rowh - 6, 8), paint(col(header_color, 0.14 * ra)))
        elif hl_row == r and hl_alpha > 0:
            c.drawRRect(rrect(x, ry, W_, rowh - 6, 8), paint(col("yellow", 0.14 * ra * hl_alpha)))
        else:
            c.drawLine(x, ry + rowh - 3, x + W_, ry + rowh - 3, paint(col("line", ra), 1))
        xx = x
        for k, cell in enumerate(row):
            mono = k in mono_cols and r > 0
            cn = header_color if r == 0 else "text"
            text(c, cell, xx + 16, ry + rowh / 2 + size * 0.28, size if r else size - 2, cn,
                 "Bold" if r == 0 else ("Medium" if mono else "SemiBold"), mono, ra)
            xx += colw[k]
    return len(rows) * rowh


def bitbar(c, x, y, fields, scale, t, start, h=58, alpha=1.0, size=20, stagger=0.15):
    """fields = [(label, bits, color)]; draws a horizontal bit-field bar."""
    xx = x
    for i, fld in enumerate(fields):
        lab, bits, cn = fld[:3]
        a = alpha * ap(t, start + i * stagger, 0.4)
        w = (fld[3] if len(fld) > 3 else bits) * scale
        if a > 0:
            card(c, xx, y, w - 4, h, cn, a, 0, fill=0x161A2E, r=8)
            text(c, lab, xx + (w - 4) / 2, y + h / 2 + size * 0.36, size, "text", "Bold", True, a, "center")
            sub = fld[4] if len(fld) > 4 else f"{bits} bit"
            text(c, sub, xx + (w - 4) / 2, y + h + 26, 17, cn, "Medium", True, a * 0.9, "center")
        xx += w
    return xx - x
