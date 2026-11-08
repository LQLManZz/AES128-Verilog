"""Sinh kịch bản, storyboard và phụ đề SRT từ chính dữ liệu cảnh của video."""
import os

import framework as fw
import scenes_a, scenes_b, scenes_c  # noqa: F401
from engine import plain
from story import STORY

OUT = "/home/claude/video/deliver"
os.makedirs(OUT, exist_ok=True)
TOTAL = fw.layout()


def ts(x):
    m, s = divmod(x, 60)
    return f"{int(m):02d}:{s:05.2f}"


def srt_ts(x):
    h, r = divmod(x, 3600)
    m, s = divmod(r, 60)
    ms = int(round((s - int(s)) * 1000))
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{ms:03d}"


# ---------------------------------------------------------------- KICH_BAN.md
lines = ["# Kịch bản lời dẫn — AES-GCM IP Core explainer", "",
         f"Tổng thời lượng: **{ts(TOTAL)}** · {len(fw.SCENES)} cảnh · 1920×1080 · 30 fps · không voice-over.", "",
         "Video không có giọng đọc: toàn bộ lời dẫn hiển thị thành caption động ở cuối màn hình, hiện từng từ.",
         "Thời lượng mỗi caption tính theo tốc độ đọc: `max(3.0 s, 1.1 s + 0.29 s × số từ)` cộng thời gian giữ thêm "
         "ở các cảnh có code/sơ đồ dày.", ""]
cur = None
for i, sc in enumerate(fw.SCENES):
    if sc.section != cur:
        cur = sc.section
        lines += [f"## {fw.SECTIONS[sc.section]}", ""]
    title = sc.title or "(màn hình tiêu đề)"
    lines += [f"### {i:02d} · {title}  `{ts(sc.start)} – {ts(sc.start + sc.D)}`", ""]
    for k, (cap, _) in enumerate(sc.beats):
        lines.append(f"- `{ts(sc.start + sc.B[k])}` {plain(cap)}")
    lines.append("")
open(f"{OUT}/KICH_BAN.md", "w").write("\n".join(lines))

# ---------------------------------------------------------------- STORYBOARD.md
lines = ["# Storyboard từng cảnh", "",
         "Mỗi cảnh: mục tiêu (caption), bố cục hình ảnh, animation và nguồn trong codebase.", ""]
for i, sc in enumerate(fw.SCENES):
    vis, note = STORY[sc.key]
    lines += [f"## {i:02d} · {sc.title or 'Tiêu đề'}", "",
              f"| | |", "|---|---|",
              f"| Thời gian | `{ts(sc.start)}` → `{ts(sc.start + sc.D)}` ({sc.D:.1f} s) |",
              f"| Phần | {fw.SECTIONS[sc.section]} |",
              f"| Nguồn | `{sc.kicker or '—'}` |",
              f"| Hình ảnh & animation | {vis} |",
              f"| Ghi chú thiết kế | {note} |",
              f"| Số beat (caption) | {len(sc.beats)} |", ""]
    for k, (cap, _) in enumerate(sc.beats):
        lines.append(f"{k + 1}. `+{sc.B[k]:.1f}s` {plain(cap)}")
    lines.append("")
open(f"{OUT}/STORYBOARD.md", "w").write("\n".join(lines))

# ---------------------------------------------------------------- SRT (caption track)
srt, n = [], 1
for sc in fw.SCENES:
    for k, (cap, _) in enumerate(sc.beats):
        a = sc.start + sc.B[k] + 0.1
        b = sc.start + (sc.B[k + 1] if k + 1 < len(sc.beats) else sc.D - 0.35)
        srt += [str(n), f"{srt_ts(a)} --> {srt_ts(b)}", plain(cap), ""]
        n += 1
open(f"{OUT}/AES_GCM_explainer_vi.srt", "w").write("\n".join(srt))
print("docs written", OUT, round(TOTAL, 2))
