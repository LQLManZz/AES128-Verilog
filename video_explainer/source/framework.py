"""Scene registry, timing from caption reading speed, and frame composition."""
import re
from dataclasses import dataclass, field
from typing import Callable, List

import skia

from engine import (W, H, FPS, ap, background, clamp, col, ease_in_out, ease_out, font, paint, plain, text,
                    wrap, tw, ds)

SECTIONS = {
    0: "MỞ ĐẦU",
    1: "PHẦN 1 · AES-GCM CƠ BẢN",
    2: "PHẦN 2 · KIẾN TRÚC TỔNG THỂ",
    3: "PHẦN 3 · THIẾT KẾ TỪNG MODULE",
    4: "PHẦN 4 · REALTIME_ENV: PYTHON ↔ FPGA",
    5: "TỔNG KẾT",
}

CAP_SIZE = 38
CAP_MAXW = 1560


@dataclass
class Scene:
    key: str
    section: int
    title: str
    kicker: str
    beats: List[tuple]
    fn: Callable
    lead: float = 0.9
    tail: float = 1.1
    B: List[float] = field(default_factory=list)
    D: float = 0.0
    start: float = 0.0  # global

    def timing(self):
        t = self.lead
        self.B = []
        for cap, extra in self.beats:
            self.B.append(t)
            t += read_time(cap) + extra
        self.B.append(t)  # end of last beat
        self.D = t + self.tail
        return self.D


def read_time(cap):
    n = len(re.findall(r"\S+", plain(cap)))
    return max(3.0, 1.1 + 0.29 * n)


SCENES: List[Scene] = []


def scene(key, section, title, kicker="", beats=(), lead=0.9, tail=1.1):
    norm = [(b, 0.0) if isinstance(b, str) else (b[0], b[1]) for b in beats]

    def deco(fn):
        SCENES.append(Scene(key, section, title, kicker, norm, fn, lead, tail))
        return fn
    return deco


def layout():
    g = 0.0
    for s in SCENES:
        s.timing()
        s.start = g
        g += s.D
    return g


# ---------------------------------------------------------------- chrome
def header(c, sc, t, total, prev_section):
    # progress line across the whole video
    gt = sc.start + t
    c.drawRect(skia.Rect.MakeXYWH(0, 0, W, 4), paint(col("line", 0.9)))
    c.drawRect(skia.Rect.MakeXYWH(0, 0, W * gt / total, 4), paint(col("cyan", 0.9)))
    # section ticks
    for s in SCENES:
        if s.section != prev_of(s):
            x = W * s.start / total
            c.drawRect(skia.Rect.MakeXYWH(x - 1, 0, 3, 8), paint(col("yellow", 0.9)))
    a = 1.0 if sc.section == prev_section else ap(t, 0.0, 0.7)
    if sc.section > 0:
        c.drawCircle(104, 50, 5, paint(col("yellow", a)))
        text(c, SECTIONS[sc.section], 120, 57, 19, "muted", "Bold", False, a)
    text(c, "AES-GCM IP CORE  ·  VLATsemi", W - 96, 57, 18, "muted", "SemiBold", False, 0.75, "right")


def prev_of(s):
    i = SCENES.index(s)
    return SCENES[i - 1].section if i else -1


def title_block(c, sc, t):
    if sc.kicker:
        a = ap(t, 0.05, 0.5)
        text(c, sc.kicker, 96 + 20 * (1 - a), 112, 22, "cyan", "Medium", True, a)
    if sc.title:
        a = ap(t, 0.15, 0.55)
        text(c, sc.title, 96 + 30 * (1 - a), 168, 50, "text", "Bold", False, a)
        # accent underline grows
        w = 120 * ap(t, 0.4, 0.6)
        c.drawRect(skia.Rect.MakeXYWH(96, 186, w, 4), paint(col("yellow", a)))


def caption(c, sc, t):
    for i, (cap, _) in enumerate(sc.beats):
        b0, b1 = sc.B[i], sc.B[i + 1]
        if i == len(sc.beats) - 1:
            b1 = sc.D - 0.35
        if not (b0 - 0.01 <= t < b1 + 0.3):
            continue
        out = 1 - ap(t, b1 - 0.05, 0.3, ease_in_out)
        lines = wrap(cap, CAP_SIZE, CAP_MAXW, "SemiBold")
        if len(lines) > 1:  # balance the lines
            total = tw(plain(cap), CAP_SIZE, "SemiBold")
            target = total / len(lines) + 40
            for _ in range(8):
                l2 = wrap(cap, CAP_SIZE, target, "SemiBold")
                if len(l2) <= len(lines):
                    lines = l2
                    break
                target += 40
        lh = CAP_SIZE * 1.32
        base = 1000 - (len(lines) - 1) * lh / 2 + 10
        # band
        if i == 0 or True:
            band = skia.Paint(Shader=skia.GradientShader.MakeLinear(
                [(0, 900), (0, 1080)], [col(0x0B0D18, 0.0), col(0x0B0D18, 0.82)]))
            c.drawRect(skia.Rect.MakeXYWH(0, 900, W, 180), band)
        k = 0
        for li, ln in enumerate(lines):
            lw = sum(tw(wd, CAP_SIZE, "SemiBold") for wd, _ in ln) - (tw(ln[-1][0], CAP_SIZE, "SemiBold") - tw(ln[-1][0].rstrip(), CAP_SIZE, "SemiBold"))
            x = W / 2 - lw / 2
            y = base + li * lh
            for wd, cn in ln:
                a = ap(t, b0 + 0.1 + k * 0.035, 0.3) * out
                k += 1
                if a > 0:
                    dy = 10 * (1 - a)
                    ds(c, wd, x + 2, y + dy + 3, CAP_SIZE, "SemiBold", False, paint(col(0x05060C, 0.85 * a), blur=4))
                    ds(c, wd, x, y + dy, CAP_SIZE, "SemiBold", False, paint(col(cn, a)))
                x += tw(wd, CAP_SIZE, "SemiBold")


def compose(c, sc, t, total, prev_section):
    background(c, sc.start + t)
    header(c, sc, t, total, prev_section)
    env_in = ap(t, 0.0, 0.55, ease_in_out)
    env_out = 1 - ap(t, sc.D - 0.6, 0.6, ease_in_out)
    env = min(env_in, env_out)
    if env <= 0.001:
        caption(c, sc, t)
        return
    lp = skia.Paint()
    lp.setAlphaf(env)
    if env < 0.999:
        lp.setImageFilter(skia.ImageFilters.Blur(10 * (1 - env), 10 * (1 - env)))
    c.saveLayer(None, lp)
    c.translate(0, 18 * (1 - env_in) - 18 * (1 - env_out))
    title_block(c, sc, t)
    sc.fn(c, t, sc.B, sc.D)
    c.restore()
    caption(c, sc, t)
