"""Menu shown when main.py runs without a command: few words, UART 12 Mbaud, round after round.

It runs --mono unless started with --no-mono: key, IV and AAD are asked once, in the first round, and
every later round of camera, image or raw reuses them.

Each round asks only what that mode needs, builds the same command line you could type, and runs
it. `--advanced` adds the other links, the simulators and the extra options, as on the command line.
"""

import os
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple

from .links import LINKS

DEFAULTS = {"size": "640x480", "quality": "70", "fps": "0"}
RULE_WIDTH = 56
_LABEL_WIDTH = 22
_VT_READY = False


def _is_tty() -> bool:
    global _VT_READY
    if not sys.stdout.isatty():
        return False
    if not _VT_READY:
        _VT_READY = os.system("") == 0
    return _VT_READY


def _style(text: str, code: str) -> str:
    return f"\x1b[{code}m{text}\x1b[0m" if _is_tty() else text


def question(label: str) -> str:
    """One indented question; `[x]` in a label is what Enter takes."""
    return f"  {label:<{_LABEL_WIDTH}} › "


PROMPTS = {
    "pick": "  › ",
    "link": question("Đường truyền [1]"),
    "link_choices": "  1 UART 12M · 2 FX2LP · 3 SPI 30M · 4 FIFO sync · 5 FIFO async · 6 SoC IP · 7 SoC RISC-V",
    "run_on": question("Chạy 1 FPGA · 2 Sim [1]"),
    "run_on_advanced": "  Chạy 1 FPGA · 2 Sim · 3 Emu{rtl} [1] › ",
    "size": question(f"Kích thước [{DEFAULTS['size']}]"),
    "quality": question(f"Chất lượng [{DEFAULTS['quality']}]"),
    "fpga": question("FPGA giải mã [y/N]"),
    "fps": question("FPS tối đa [0]"),
    "codec": question("Codec 1 H.264 · 2 JPEG [1]"),
    "source": question("Video [camera]"),
    "tamper": question("Lật bit / N khung [0]"),
    "image": question("Ảnh / thư mục"),
    "image_size": question("Kích thước [gốc]"),
    "raw": question("File hoặc hex"),
    "tag": question("Tag [mã hoá]"),
    "aes": question("AES 1 128 · 2 256 [2]"),
    "key": question("Key (hex)"),
    "iv": question("IV (hex)"),
    "trng": "  · Key và IV: TRNG phần cứng của kit, mới mỗi lần chạy",
    "trng_mono": "  · Key: TRNG của kit, đọc một lần rồi giữ cả phiên (mono); IV: TRNG, mới mỗi lần chạy",
    "aad": question("AAD [trống]"),
    "port": question("Cổng COM"),
    "again": "  Enter để tiếp tục ",
    "mono_kept": "  · Giữ Key, IV, AAD (mono)",
}
MODES = (("camera", "Camera"), ("image", "Ảnh"), ("raw", "Raw text"), ("showcase", "Showcase"))
ADVANCED_MODES = (("selftest", "Self-test NIST"),)
EXIT_LABEL = "Thoát"
LINK_ORDER = ("uart12m", "fx2", "spi30", "ft245", "ft245a", "soc", "socsw")
SIM_ORDER = ("", "model", "emu", "rtl")
_HEX = re.compile(r"^[0-9a-fA-F]+$")
_SIZE = re.compile(r"^\d{1,5}x\d{1,5}$", re.IGNORECASE)
_APP_ROOT = Path(__file__).resolve().parents[1]
_CASE_FIELDS = {"op", "data", "tag", "key", "iv", "aad"}
_CASE_REQUIRED = {"data", "key", "iv"}

Ask = Callable[[str], str]


@dataclass
class Session:
    advanced: bool = False
    link: str = "uart12m"
    port: Optional[str] = None  # Channel D of the kit, found or typed once per session
    found: bool = False
    used: Set[Tuple[str, str]] = field(default_factory=set)  # (key, first 8 bytes of IV): the counter is the rest
    mono: bool = False
    mono_secrets: Optional[List[str]] = None  # Key, IV, AAD: asked in the first round of any mode, kept
    trng_secrets: Optional[List[str]] = None  # soc, socsw --mono: TRNG key and AAD of the first round, kept
    rounds: int = 0


def find_kit_port() -> Optional[str]:
    """Channel D of the Discovery Kit, or None when it is not plugged in or pyserial is missing."""
    try:
        from serial.tools import list_ports
    except ImportError:
        return None
    from .uart_client import KIT_UART_CHANNEL, KIT_USB_ID
    for port in list_ports.comports():
        if (port.vid, port.pid) == KIT_USB_ID and (port.serial_number or "").endswith(KIT_UART_CHANNEL):
            return port.device
    return None


def clean_hex(text: str) -> str:
    return text.replace(" ", "").replace(":", "").lower()


def ask_until(ask: Ask, prompt: str, check: Callable[[str], Optional[str]], default: str = "") -> str:
    """Asks until `check` returns no complaint; Enter takes `default`."""
    while True:
        answer = ask(prompt).strip() or default
        complaint = check(answer)
        if complaint is None:
            return answer
        print(_style(f"  ! {complaint}", "91"))


def ask_number(ask: Ask, prompt: str, count: int, default: str = "1") -> int:
    answer = ask_until(ask, prompt, lambda a: None if a.isdigit() and 1 <= int(a) <= count
                       else f"Nhập số từ 1 đến {count}", default)
    return int(answer)


def ask_yes(ask: Ask, prompt: str) -> bool:
    return ask_until(ask, prompt, lambda a: None if a.lower() in ("y", "n") else "Nhập y hoặc n", "n").lower() == "y"


def hex_check(sizes: Sequence[int], name: str, optional: bool = False) -> Callable[[str], Optional[str]]:
    def check(answer: str) -> Optional[str]:
        text = clean_hex(answer)
        if not text:
            return None if optional else "Giá trị này là bắt buộc"
        if not _HEX.match(text) or len(text) % 2:
            return f"{name} phải là hex"
        if len(text) // 2 not in sizes:
            return f"{name} phải {' hoặc '.join(map(str, sizes))} byte, đang có {len(text) // 2}"
        return None
    return check


def size_check(answer: str) -> Optional[str]:
    return None if _SIZE.match(answer) else "Nhập dạng WxH, ví dụ 640x480"


def fps_check(answer: str) -> Optional[str]:
    try:
        return None if float(answer) >= 0 else "fps không được âm"
    except ValueError:
        return "Nhập một số"


def quality_check(answer: str) -> Optional[str]:
    return None if answer.isdigit() and 1 <= int(answer) <= 100 else "Nhập số từ 1 đến 100"


def header(session: Session) -> str:
    preset = LINKS[session.link]
    parts = [_style("AES-GCM", "1;97"), preset.label]
    if preset.transport == "uart":
        port_text = session.port if session.found else (session.port or "chưa thấy kit")
        parts.append(_style(port_text, "92" if session.found else "93"))
    if session.mono:
        parts.append(_style("mono", "96"))
    if session.advanced:
        parts.append(_style("mở rộng", "93"))
    title = " · ".join(parts)
    rule = _style("─" * RULE_WIDTH, "90")
    return f"  {title}\n  {rule}"


def menu_items(session: Session) -> List[Tuple[str, str]]:
    return list(MODES) + (list(ADVANCED_MODES) if session.advanced else [])


def ask_mode(ask: Ask, session: Session) -> Optional[str]:
    items = menu_items(session)
    for number, (_, label) in enumerate(items, 1):
        print(f"  {_style(str(number), '96')}  {label}")
    print(f"  {_style('0', '90')}  {_style(EXIT_LABEL, '90')}")
    choices = {str(number): mode for number, (mode, _) in enumerate(items, 1)}
    answer = ask_until(ask, PROMPTS["pick"], lambda a: None if a in choices or a == "0" else "Chọn một số trong menu")
    return choices.get(answer)


def ask_sim(ask: Ask, session: Session, mode: str) -> str:
    if not session.advanced:
        return SIM_ORDER[ask_number(ask, PROMPTS["run_on"], 2) - 1]
    rtl = mode not in ("camera", "showcase")  # Both need real time
    prompt = PROMPTS["run_on_advanced"].format(rtl=" · 4 RTL" if rtl else "")
    return SIM_ORDER[ask_number(ask, prompt, 4 if rtl else 3) - 1]


def link_arguments(ask: Ask, session: Session, sim: str) -> List[str]:
    arguments = ["--link", session.link] + (["--sim", sim] if sim else [])
    preset = LINKS[session.link]
    if preset.transport == "uart" and not sim:
        if session.port is None:
            session.port = ask_until(ask, PROMPTS["port"],
                                     lambda a: None if re.match(r"^(com\d+|/dev/\S+)$", a, re.IGNORECASE)
                                     else "Nhập dạng COMx, ví dụ COM12").upper().replace("/DEV/", "/dev/")
        arguments += ["-p", session.port]
    return arguments


def camera_arguments(ask: Ask, session: Session) -> List[str]:
    arguments = []
    size = ask_until(ask, PROMPTS["size"], size_check, DEFAULTS["size"])
    quality = ask_until(ask, PROMPTS["quality"], quality_check, DEFAULTS["quality"])
    arguments += ["--size", size] if size != DEFAULTS["size"] else []
    arguments += ["--quality", quality] if quality != DEFAULTS["quality"] else []
    arguments += ["--fpga-decrypt"] if ask_yes(ask, PROMPTS["fpga"]) else []
    fps = ask_until(ask, PROMPTS["fps"], fps_check, DEFAULTS["fps"])
    arguments += ["--fps", fps] if float(fps) > 0 else []
    if session.advanced:
        arguments += ["--codec", "jpeg"] if ask_number(ask, PROMPTS["codec"], 2) == 2 else []
        video = ask(PROMPTS["source"]).strip()
        arguments += ["--source", video, "--realtime", "--loop"] if video else []
        tamper = ask_until(ask, PROMPTS["tamper"], lambda a: None if a.isdigit() else "Nhập số từ 0", "0")
        arguments += ["--tamper-every", tamper] if int(tamper) else []
    return arguments


def image_arguments(ask: Ask) -> List[str]:
    path = ask(PROMPTS["image"]).strip()
    size = ask_until(ask, PROMPTS["image_size"], lambda a: None if not a else size_check(a))
    return ([path] if path else []) + (["--size", size] if size else [])


def mono_arguments(ask: Ask, session: Session) -> List[str]:
    """Key, IV and AAD once per session: every later round, of any mode, reuses them."""
    if session.mono_secrets is None:
        key = clean_hex(ask_until(ask, PROMPTS["key"], hex_check((16, 32), "Cipherkey")))
        iv = clean_hex(ask_until(ask, PROMPTS["iv"], hex_check((12,), "IV")))
        aad = clean_hex(ask_until(ask, PROMPTS["aad"], hex_check(range(1, 241), "AAD", optional=True)))
        session.mono_secrets = ["--key", key, "--iv", iv] + (["--aad", aad] if aad else [])
    else:
        print(_style(PROMPTS["mono_kept"], "90"))
    return ["--mono", *session.mono_secrets]


def trng_mono_arguments(ask: Ask, session: Session) -> List[str]:
    """soc, socsw --mono: one TRNG key and AAD for the whole session, so the IP keeps its expanded key.
    The IV is never kept: main.py reads a new one from the TRNG every run."""
    print(_style(PROMPTS["trng_mono"], "90"))
    if session.trng_secrets is None:
        aad = clean_hex(ask_until(ask, PROMPTS["aad"], hex_check(range(1, 241), "AAD", optional=True)))
        from . import links, soc_link
        stamp, started = time.strftime("%H:%M:%S"), time.perf_counter()
        try:
            key = soc_link.trng(links.Options().soc_host, 16)
        except OSError as error:  # main.py then reads key and IV itself and reports the error in its log
            print(_style(f"  [!] Không đọc được TRNG: {error}", "91"))
            return ["--aad", aad] if aad else []
        took = (time.perf_counter() - started) * 1000
        session.trng_secrets = ["--trng-key", key.hex(), "--trng-key-note",
                                f"đọc 16 B ở vòng {session.rounds} lúc {stamp} ({took:.0f} ms), giữ cho mọi vòng sau (mono)"]
        session.trng_secrets += ["--aad", aad] if aad else []
        print(_style(f"  · Key mới từ TRNG, {took:.0f} ms: giữ cho mọi vòng sau", "90"))
    else:
        print(_style("  · Giữ key TRNG và AAD từ vòng đầu", "90"))
    return session.trng_secrets


def _strip_quotes(text: str) -> str:
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"'):
        return text[1:-1].strip()
    return text


def _resolve_file(answer: str) -> Optional[Path]:
    for candidate in (Path(answer), _APP_ROOT / answer):
        try:
            if candidate.is_file():
                return candidate
        except OSError:
            continue
    return None


def parse_testcase(path: Path) -> Tuple[Optional[List[str]], Optional[str]]:
    """Reads a key=value raw test-case file. Returns (None, None) when `path` is an ordinary data file."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None, None

    fields: Dict[str, str] = {}
    for line in text.splitlines():
        clean = line.split("#", 1)[0].strip()
        if not clean:
            continue
        if "=" not in clean:
            return None, None
        name, value = clean.split("=", 1)
        key_name = name.strip().lower()
        if key_name not in _CASE_FIELDS:
            return None, None
        fields[key_name] = value.strip()

    if not _CASE_REQUIRED.issubset(fields):
        return None, None

    checks = (
        ("data", range(1, 241), "Dữ liệu", False),
        ("key", (16, 32), "Cipherkey", False),
        ("iv", (12,), "IV", False),
        ("aad", range(1, 241), "AAD", True),
        ("tag", (16,), "Tag-Reference", True),
    )
    for field_name, sizes, label, optional in checks:
        complaint = hex_check(sizes, label, optional=optional)(fields.get(field_name, ""))
        if complaint:
            return None, f"{path.name}: {complaint}"

    tag = clean_hex(fields.get("tag", ""))
    op = fields.get("op", "").lower() or ("decrypt" if tag else "encrypt")
    if op not in ("encrypt", "decrypt"):
        return None, f"{path.name}: op phải là encrypt hoặc decrypt"
    if op == "decrypt" and not tag:
        return None, f"{path.name}: giải mã cần có tag"
    if op == "encrypt" and tag:
        return None, f"{path.name}: mã hoá không dùng tag"

    args = ["--data", clean_hex(fields["data"])]
    if op == "decrypt":
        args += ["--op", "decrypt", "--tag", tag]
    args += ["--key", clean_hex(fields["key"]), "--iv", clean_hex(fields["iv"])]
    aad = clean_hex(fields.get("aad", ""))
    if aad:
        args += ["--aad", aad]
    return args, None


def raw_arguments(ask: Ask) -> Tuple[List[str], bool]:
    """Returns CLI arguments for `raw` and True when a test-case file already supplied key, IV and AAD."""
    while True:
        answer = _strip_quotes(ask_until(ask, PROMPTS["raw"], lambda a: None if a else "Giá trị này là bắt buộc"))
        data = clean_hex(answer)
        if _HEX.match(data) and len(data) % 2 == 0:
            tag = ask_until(ask, PROMPTS["tag"], hex_check((16,), "Tag-Reference", optional=True))
            return ["--data", data] + (["--op", "decrypt", "--tag", clean_hex(tag)] if tag else []), False
        resolved = _resolve_file(answer)
        if resolved is not None:
            case_args, complaint = parse_testcase(resolved)
            if complaint:
                print(_style(f"  ! {complaint}", "91"))
                continue
            if case_args is not None:
                print(_style(f"  · Nạp test case từ {resolved.name}", "90"))
                return case_args, True
            return ["--file", str(resolved)], False
        return ["--file", answer], False


def secret_arguments(ask: Ask, session: Session) -> Tuple[List[str], Tuple[str, str]]:
    key = clean_hex(ask_until(ask, PROMPTS["key"], hex_check((16, 32), "Cipherkey")))
    while True:
        iv = clean_hex(ask_until(ask, PROMPTS["iv"], hex_check((12,), "IV")))
        if (key, iv[:16]) not in session.used:
            break
        print(_style("  ! IV trùng 8 byte đầu với lần chạy trước cùng key, bộ đếm sẽ lặp. Đổi 8 byte đầu của IV.", "91"))
    aad = clean_hex(ask_until(ask, PROMPTS["aad"], hex_check(range(1, 241), "AAD", optional=True)))
    return ["--key", key, "--iv", iv] + (["--aad", aad] if aad else []), (key, iv[:16])


def ask_round(ask: Ask, session: Session) -> Optional[Tuple[List[str], Optional[Tuple[str, str]]]]:
    """One round: the command line to run and the key + IV it uses, or None to exit."""
    mode = ask_mode(ask, session)
    if mode is None:
        return None
    if mode == "selftest":
        sim = ask_sim(ask, session, mode)
        aes = "128" if ask_number(ask, PROMPTS["aes"], 2, "2") == 1 else "256"
        return ["selftest", "--aes", aes] + link_arguments(ask, session, sim), None
    sim = ask_sim(ask, session, mode)
    if mode == "showcase":  # Its scenes make their own keys
        return ["showcase", *link_arguments(ask, session, sim)], None
    has_secrets = False
    if mode == "camera":
        options = camera_arguments(ask, session)
    elif mode == "image":
        options = image_arguments(ask)
    else:
        options, has_secrets = raw_arguments(ask)
    arguments = [mode, *options, *link_arguments(ask, session, sim)]
    if has_secrets:
        return arguments, None
    if LINKS[session.link].transport == "tcp" and not sim:
        if session.mono:
            return arguments + trng_mono_arguments(ask, session), None
        print(_style(PROMPTS["trng"], "90"))
        aad = clean_hex(ask_until(ask, PROMPTS["aad"], hex_check(range(1, 241), "AAD", optional=True)))
        return arguments + (["--aad", aad] if aad else []), None
    if session.mono:
        return arguments + mono_arguments(ask, session), None
    secrets, pair = secret_arguments(ask, session)
    return arguments + secrets, pair


def run_menu(ask: Ask, execute: Callable[[List[str]], int], advanced: bool = False,
             find_port: Callable[[], Optional[str]] = find_kit_port, mono: bool = False, *,
             link: Optional[str] = None) -> int:
    """Rounds until Exit. Returns the exit code of the last run. `link` skips the link question."""
    session = Session(advanced, mono=mono)
    code = 0
    try:
        if link:
            session.link = link
        elif advanced:
            print(PROMPTS["link_choices"])
            session.link = LINK_ORDER[ask_number(ask, PROMPTS["link"], len(LINK_ORDER)) - 1]
        if LINKS[session.link].transport == "uart":
            session.port = find_port()
            session.found = session.port is not None
        while True:
            print(header(session))
            session.rounds += 1
            chosen = ask_round(ask, session)
            if chosen is None:
                return code
            arguments, pair = chosen
            code = execute(arguments)
            if pair:
                session.used.add(pair)
            ask(PROMPTS["again"])
            print()
    except (EOFError, KeyboardInterrupt):
        print()
        return code
