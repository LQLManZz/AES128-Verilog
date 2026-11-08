"""Render stills or scene files.  python render.py still <key> <t>...  |  python render.py scenes i j ..."""
import os
import subprocess
import sys
import time

import numpy as np
import skia

import framework as fw
from engine import W, H, FPS
import scenes_a  # noqa: F401  (registers scenes)
try:
    import scenes_b  # noqa: F401
    import scenes_c  # noqa: F401
except ImportError:
    pass

TOTAL = fw.layout()
OUT = "/home/claude/video/out"
os.makedirs(OUT, exist_ok=True)


def prev_section(i):
    return fw.SCENES[i - 1].section if i else -1


def frame(i, t, arr=None):
    sc = fw.SCENES[i]
    if arr is None:
        arr = np.zeros((H, W, 4), np.uint8)
    surf = skia.Surface(arr, colorType=skia.kRGBA_8888_ColorType, alphaType=skia.kPremul_AlphaType)
    c = surf.getCanvas()
    fw.compose(c, sc, t, TOTAL, prev_section(i))
    surf.flushAndSubmit()
    return arr


def still(key, ts):
    i = [s.key for s in fw.SCENES].index(key)
    for t in ts:
        t = float(t)
        if t < 0:
            t = fw.SCENES[i].D + t
        arr = frame(i, t)
        path = f"{OUT}/still_{key}_{t:05.2f}.jpg"
        skia.Image.fromarray(arr[:, :, :3].copy(), colorType=skia.kRGB_888x_ColorType) if False else None
        from PIL import Image
        Image.fromarray(arr[:, :, :3]).save(path, quality=90)
        print(path)


def render_scene(i):
    sc = fw.SCENES[i]
    n = int(round(sc.D * FPS))
    tmp = f"{OUT}/{i:02d}_{sc.key}.tmp.mp4"
    final = f"{OUT}/{i:02d}_{sc.key}.mp4"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
           "-pix_fmt", "yuv420p", "-r", str(FPS), tmp]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    arr = np.zeros((H, W, 4), np.uint8)
    t0 = time.time()
    for k in range(n):
        frame(i, k / FPS, arr)
        p.stdin.write(arr.tobytes())
    p.stdin.close()
    if p.wait() == 0:
        os.replace(tmp, final)
    print(f"{final}  {n} frames  {time.time() - t0:.1f}s", flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "still":
        still(sys.argv[2], sys.argv[3:])
    elif sys.argv[1] == "scenes":
        for a in sys.argv[2:]:
            render_scene(int(a))
    elif sys.argv[1] == "info":
        for i, s in enumerate(fw.SCENES):
            print(f"{i:02d} {s.key:18s} start {s.start:7.2f}  dur {s.D:6.2f}")
        print("TOTAL", round(TOTAL, 2), "s")
