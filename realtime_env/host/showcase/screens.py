"""The summary screen (key 0) and the technical appendix (key T): lines of text on a card.

`summary_lines` and `appendix_lines` build the text, `draw_lines` draws it. The shell asks for the image
every frame, so a drawn image is kept and redrawn only when its lines change: Pillow is the slow part.
"""

from functools import lru_cache
from typing import Dict, List, Tuple

import numpy as np
from PIL import Image, ImageDraw

from ..camera_view import _ACCENT, _BACKGROUND, _CARD, _DIVIDER, _GAP, _MUTED, _TEXT, _WARN, load_font
from . import attacker, metrics

SIZE = (1472, 504)  # The showcase window body: shell.WIDTH x shell.SCENE_HEIGHT

# (name, value, label), as Phụ lục B of showcase_design.md
IP_PROFILE: List[Tuple[str, str, str]] = [
    ("Tài nguyên aes128_uart_12m_top", "26 551 4LUT (28,5 % của 93 000 LE), 7 191 DFF, 1 / 308 LSRAM", "[kit]"),
    ("Clock", "50 MHz, slack +9,809 ns, Fmax khoảng 98 MHz", "[kit] / [ước tính]"),
    ("Lõi", "1 block 128 bit mỗi clock, 800 MB/s = 6,4 Gbps", "[thiết kế], M1 xác nhận"),
    ("Engine / uart12m", "8,66 MB/s / 0,823 MB/s, cộng 3,31 ms mỗi lần truyền", "[RTL] / [kit]"),
    ("SAME54 (Cortex-M4F 120 MHz)", "Phần mềm 0,807 MB/s; bộ tăng tốc trên chip 14,471 MB/s", "[ngoài]"),
    ("Xiphera trên PolarFire", "AES-256-GCM tốc độ cao: 44 581 4LUT (biến thể AES-256 của bạn: 33 412, "
                              "tính cả UART). MACsec cho 1 Gbps: 24 402 4LUT", "[ngoài]"),
    ("Chỗ trống trên chính chip", "MPFS095T không có hậu tố S nên không có User Cryptoprocessor", "[ngoài]"),
]

STANDARDS = ["TLS 1.3 (RFC 8446 §9.1)", "QUIC (RFC 9001 §5)", "MLS/RCS (RFC 9420 §17.1)", "SRTP (RFC 7714)",
             "MACsec (IEEE 802.1AE)", "DLMS Suite 0"]

LIMITS = [
    "Độ dài dữ liệu phải là bội số 16 byte (IP chưa hỗ trợ độ dài lẻ)",
    "Wrapper xử lý từng byte: engine 8,66 MB/s, bộ tăng tốc của SAME54 14,47 MB/s [RTL] / [ngoài]",
    "Key demo đi qua cùng UART; sản phẩm thật cần kênh nạp khóa riêng",
    "Chưa có trao đổi khóa (X25519, ML-KEM)",
    "Chưa chống phân tích công suất (DPA); thời gian xử lý cố định nên chống được tấn công timing",
]

KIND_NAMES = {
    "flip": "Lật 1 bit khung camera", "replay": "Phát lại khung camera", "inject": "Chèn khung camera giả",
    "tamper_reading": "Sửa chỉ số công tơ", "replay_command": "Phát lại lệnh", "forge_command": "Giả lệnh",
    "fw_modified": "Firmware bị sửa", "fw_downgrade": "Firmware hạ phiên bản", "fw_fake": "Firmware giả",
    "sd_stolen": "Trộm thẻ nhớ (chỉ thấy nhiễu)", "sd_modified": "Sửa đoạn ghi", "sd_deleted": "Xóa đoạn ghi",
    "sd_reordered": "Đổi chỗ đoạn ghi", "sd_fake": "Đoạn ghi giả",
    "voice_flip": "Lật bit khung thoại", "voice_replay": "Phát lại khung thoại", "voice_fake": "Khung thoại giả",
    "net_modified": "Sửa trên mạng (máy giữa)", "net_replay": "Phát lại từ mạng (máy giữa)",
    "net_forged": "Gói giả từ mạng (máy giữa)", "net_dropped": "Chặn gói trên mạng (máy giữa)",
}

_PAD = 24
_TITLE_SIZE = 26
_FONT_SIZES = (19, 17, 15, 13)  # Largest first: the first that fits the card is used
_COLUMNS = (1, 2)
_LINE_GAP = 6
_COLUMN_GAP = 32
_INDENT = "    "


def summary_lines(counters: metrics.Counters, label: str = "kit") -> List[str]:
    """`label` names where the counts come from: the kit, or a simulation of it."""
    blocked = counters.blocked_snapshot()
    lines = [
        f"Số đếm của lần chạy này [{label}]",
        f"Message IP đã xử lý (mã hóa + giải mã): {counters.ip_messages}",
        f"Tag khớp thư viện chuẩn: {counters.matched}/{counters.checked} message",
        f"Tấn công bị chặn: {counters.total_blocked}",
    ]
    lines += [f"  {KIND_NAMES.get(kind, kind)}: {blocked.get(kind, 0)}" for kind in attacker.KINDS]
    lines += [f"  {KIND_NAMES.get(kind, kind)}: {count}" for kind, count in sorted(blocked.items())
              if kind not in attacker.KINDS]  # Storage, call and relay kinds: only once one happened
    lines += [
        f"IV lặp: {counters.duplicate_ivs}",
        "0 byte plaintext ra đám mây trong chế độ E2EE [thiết kế]",  # True by construction, not counted
        "",
        "Cùng IP này đúng chuẩn của:",
    ]
    return lines + [f"  {standard}" for standard in STANDARDS]


def _m1_lines(m1: list) -> List[str]:
    lines = [f"{case['blocks']} block, {'đổi key' if case['newkey'] else 'giữ key'}: {case['clocks']} clock "
             f"(thêm {case['overhead']}) [RTL]" for case in m1]
    reload_clocks = next((case["overhead"] for case in m1 if case["newkey"]), 33)
    lines.append(f"Engine hiện tại nạp lại key mỗi message (thêm {reload_clocks} clock) và tối đa 15 block; "
                 f"dòng 'giữ key' và 94 block là số của riêng lõi [RTL]")
    return lines


def _m2_line(m2: dict) -> str:
    on, off = m2["aesni_on_MBps"], m2["aesni_off_MBps"]
    if off != off:
        return f"PC bật AES-NI {on:.0f} MB/s, không đo được khi tắt AES-NI [PC]"
    if not m2.get("aesni_off_effective", True):
        return f"PC {on:.0f} MB/s, tắt AES-NI không làm chậm ({off:.0f} MB/s) [PC]"
    return f"PC bật AES-NI {on:.0f} MB/s, tắt {off:.0f} MB/s [PC]"


def appendix_lines(measurements: dict) -> List[str]:
    m1, m2 = measurements.get("m1"), measurements.get("m2")
    lines = [f"{name}: {value} {label}" for name, value, label in IP_PROFILE]
    lines += ["", "M1: số clock mỗi message của lõi AES_GCM, đo bằng tb_core_latency"]
    lines += _m1_lines(m1) if m1 else ["M1: chưa đo, chạy python -m host.core_latency"]
    lines.append(_m2_line(m2) if m2 else "M2: chưa đo, chạy python -m host.sw_baseline")
    return lines + ["", "Giới hạn của IP:"] + LIMITS


@lru_cache(maxsize=None)
def _font(size: int, bold: bool = False):
    return load_font(size, bold=bold)


def _wrap(text: str, font, width: int) -> List[str]:
    """Breaks at spaces so that each row fits `width` pixels; later rows are indented."""
    lead = text[:len(text) - len(text.lstrip())]
    rows, row = [], lead
    for word in text.lstrip().split(" "):
        trial = f"{row} {word}" if row.strip() else f"{row}{word}"
        if row.strip() and font.getlength(trial) > width:
            rows.append(row)
            row = lead + _INDENT + word
        else:
            row = trial
    return rows + [row]


def _layout(lines: List[str], size: Tuple[int, int], top: int):
    """The largest font and the fewest columns for which every line fits. If none does, the smallest font
    and most columns, with the last visible row saying how many rows are hidden."""
    width, height = size
    for font_size in _FONT_SIZES:
        for columns in _COLUMNS:
            font = _font(font_size)
            column_width = (width - 2 * _PAD - _COLUMN_GAP * (columns - 1)) // columns
            rows = [row for line in lines for row in _wrap(line, font, column_width)]
            step = font_size + _LINE_GAP
            per_column = (height - top - _PAD) // step
            capacity = per_column * columns
            if len(rows) <= capacity:
                return font, rows, step, per_column, columns, column_width
    hidden = len(rows) - capacity + 1
    return font, rows[:capacity - 1] + [f"… (còn {hidden} dòng)"], step, per_column, columns, column_width


_drawn: Dict[Tuple[str, Tuple[int, int]], Tuple[tuple, np.ndarray]] = {}  # (title, size) -> (lines, image)


def _row_style(row: str, size: int):
    stripped = row.strip()
    if stripped.endswith(":") or stripped.startswith(("Số đếm", "M1:", "M2:", "Giới hạn")):
        return _font(size, bold=True), _ACCENT
    if row.startswith("  ") and ": " in row:
        tail = stripped.rsplit(": ", 1)[-1]
        if tail.isdigit():
            return _font(size), _WARN if int(tail) > 0 else _MUTED
    return _font(size), _TEXT


def draw_lines(title: str, lines: List[str], size: Tuple[int, int]) -> np.ndarray:
    """A Swiss card of `size` (width, height) with the title and lines, in columns when needed."""
    key = tuple(lines)
    cached = _drawn.get((title, size))
    if cached and cached[0] == key:
        return cached[1]
    width, height = size
    layer = Image.fromarray(np.full((height, width, 3), _BACKGROUND, dtype=np.uint8))
    draw = ImageDraw.Draw(layer)
    draw.rectangle((_GAP, _GAP, width - _GAP - 1, height - _GAP - 1), fill=_CARD, outline=_DIVIDER)
    draw.text((_PAD, _PAD), title, font=_font(_TITLE_SIZE, bold=True), fill=_TEXT)
    top = _PAD + _TITLE_SIZE + 16
    draw.line((_GAP + 1, top - 8, width - _GAP - 1, top - 8), fill=_DIVIDER)
    font, rows, step, per_column, columns, column_width = _layout(lines, size, top)
    row_size = getattr(font, "size", 15)
    if columns == 2:
        mid_x = _PAD + column_width + _COLUMN_GAP // 2
        draw.line((mid_x, top, mid_x, height - _GAP - 10), fill=_DIVIDER)
    for index, row in enumerate(rows):
        column, line = divmod(index, per_column)
        row_font, color = _row_style(row, row_size)
        draw.text((_PAD + column * (column_width + _COLUMN_GAP), top + line * step), row, font=row_font, fill=color)
    image = np.asarray(layer)
    _drawn[(title, size)] = (key, image)
    return image
