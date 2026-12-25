"""Command line of realtime_env: UART 12 Mbaud by default, everything else behind --advanced."""

import argparse
import os
import platform
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

from . import codec, console, framing, gcm_model, image_io, links, menu, packet_file, run_log, selftest, tagcheck
from .packet_file import Packet
from .protocol import (
    BURST_MESSAGES, CMD_LOAD_AAD, CMD_LOAD_IV, CMD_LOAD_KEY, CMD_LOAD_PLAINTEXT, CMD_LOAD_TAG_REF,
    CMD_START_DECRYPT, CMD_START_ENCRYPT, MAX_DATA_BLOCKS, MAX_DATA_BYTES, MAX_LAN_BLOCKS,
)

APP_ROOT = Path(__file__).resolve().parents[1]
KEY_SIZES = (16, 32)
TAG_BYTES = 16
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff", ".gif"}
IV_WARNING = "[!] Mỗi cặp key + IV chỉ dùng một lần: lặp lại sẽ phá an toàn GCM. Hãy đổi IV sau mỗi lần chạy."
ADVANCED = "--advanced"
MONO = "--mono"  # Key, IV and AAD stay the same from image to image and run to run. The menu's default
NO_MONO = "--no-mono"  # Menu only: asks key, IV and AAD every round and refuses a reused IV, as before
DEFAULT_LINK = "uart12m"
DEFAULT_QUALITY = 70
LOG_DIR_ENV = "REALTIME_ENV_LOG_DIR"  # Tests point this at a temporary folder
LOCKED_COMMANDS = ("selftest", "sample")
# Everything the plain menu can ask for. Any other option needs --advanced
OPEN_OPTIONS = {"--link", "--sim", "--key", "--iv", "--aad", "-p", "--port", "--size", "--quality",
                "--fpga-decrypt", "--fps", "--data", "--file", "--op", "--tag", "--control-port",
                "--relay", "--listen", "--scene"}
OPEN_SIMS = (None, "model")
LOGGED_COMMANDS = ("raw", "image", "camera", "showcase", "selftest")


@dataclass
class Secrets:
    """Key, IV and AAD exactly as the user gave them, after block padding."""
    key: bytes
    iv: bytes
    aad: bytes


def parse_size(text: str) -> Tuple[int, int]:
    try:
        width, height = (int(part) for part in text.lower().split("x"))
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected WIDTHxHEIGHT, got {text!r}")
    if not (0 < width < 65536 and 0 < height < 65536):
        raise argparse.ArgumentTypeError(f"size out of range: {text!r}")
    return width, height


def parse_hex(text: str, name: str, sizes: Optional[Iterable[int]] = None) -> bytes:
    cleaned = text.replace(" ", "").replace(":", "").replace("0x", "")
    try:
        data = bytes.fromhex(cleaned)
    except ValueError:
        raise ValueError(f"{name} is not valid hex: {text!r}") from None
    if sizes is not None and len(data) not in tuple(sizes):
        wanted = " or ".join(map(str, sizes))
        raise ValueError(f"{name} must be {wanted} bytes, got {len(data)}")
    return data


LAN_CHUNK_BLOCKS = MAX_LAN_BLOCKS  # soc, socsw: 64 KiB per GCM message over 0xB0 bulk binary framing


def lan_link(args: argparse.Namespace) -> bool:
    return links.LINKS[args.link].transport == "tcp"


def on_kit(args: argparse.Namespace) -> bool:
    """soc, socsw on the kit: its hardware TRNG makes every key and IV, nobody types them."""
    return links.LINKS[args.link].transport == "tcp" and not getattr(args, "sim", None)


def read_secrets(args: argparse.Namespace, report: console.Report, warn: bool = True) -> Secrets:
    if on_kit(args) and not (args.key and args.iv):
        if args.key or args.iv:
            raise ValueError(f"{args.link}: phải truyền đủ cả --key và --iv để ghi đè TRNG, hoặc bỏ cả hai để lấy từ TRNG của kit")
        from . import soc_link
        kept = getattr(args, "trng_key", None)  # menu --mono: the key it read from the TRNG in its first round
        size = framing.IV_BYTES if kept else 16 + framing.IV_BYTES  # AES-128, as the IP
        stamp, started = time.strftime("%Y-%m-%d %H:%M:%S"), time.perf_counter()
        fresh = soc_link.trng(args.soc_host, size)
        took = run_log.elapsed_ms(started)
        key, iv = (parse_hex(kept, "Key", (16,)), fresh) if kept else (fresh[:16], fresh[16:])
        key_from = f"TRNG, {args.trng_key_note}" if kept else "TRNG, đọc trong lần chạy này"
        report.line(f"[+] {'Key giữ (mono), IV mới' if kept else 'Key và IV mới'} từ TRNG của kit: "
                    f"{size} B trong {took:.0f} ms", "pass")
        run_log.info("trng", f"Đọc {size} B từ TRNG ({args.soc_host}:{soc_link.TRNG_PORT}) lúc {stamp}, {took:.0f} ms")
        run_log.info("trng", f"KEY {key.hex()}: {key_from}")
        run_log.info("trng", f"IV {iv.hex()}: TRNG, đọc trong lần chạy này")
        warn = False
    else:
        if getattr(args, "trng_key", None) and not on_kit(args):
            raise ValueError(f"{args.link}: --trng-key chỉ dùng cho soc, socsw")
        if not args.key or not args.iv:
            raise ValueError(f"{args.link} needs --key and --iv")
        key = parse_hex(args.key, "Key", KEY_SIZES)
        iv = parse_hex(args.iv, "IV", (framing.IV_BYTES,))
        if on_kit(args):
            report.line("[+] Dùng Key và IV do người dùng cung cấp (ghi đè TRNG)", "dim")
            run_log.info("trng", f"Ghi đè TRNG: KEY {key.hex()}, IV {iv.hex()} (người dùng cung cấp)")
            warn = False
    aad = parse_hex(args.aad, "AAD")
    if len(aad) > MAX_DATA_BYTES:
        raise ValueError(f"AAD must be at most {MAX_DATA_BYTES} bytes, got {len(aad)}")
    padded = framing.zero_pad(aad)
    if padded != aad:
        report.line(f"[!] AAD được đệm 0 từ {len(aad)} lên {len(padded)} byte: tag khác tag của AAD gốc.", "fail")
    if warn:
        report.line(IV_WARNING, "fail")
    else:
        run_log.info("iv", IV_WARNING)
    return Secrets(key, iv, padded)


def short_path(path: Path) -> str:
    """Relative to realtime_env/ when inside it, so the console line fits."""
    try:
        return str(path.resolve().relative_to(APP_ROOT))
    except ValueError:
        return str(path)


def link_options(args: argparse.Namespace) -> links.Options:
    return links.Options(args.window, args.port, args.timeout, args.ftdi_url, args.fx2_id, args.soc_host)


def answer_stream(packets: List[Packet], name: str, channel, report: console.Report,
                  check: bool = True) -> List[Packet]:
    """Runs a stream through the channel, reporting the speed and, with `check`, raising if the model disagrees."""
    report.field("Nguồn", channel.label, "dim")
    result = channel.exchange(packets, name)
    payload = sum(len(message.data) for message in framing.split_tx(packets)[1])
    note = f"{result.note}, " if result.note else ""
    rate = payload / max(result.elapsed_s, 1e-9) / 1e6
    report.field("Truyền", f"{note}{result.elapsed_s * 1e3:.2f} ms, {rate:.2f} MB/s payload")
    run_log.event("link", f"{name}: {len(packets)} gói, tx {framing.wire_bytes(packets)} B, "
                          f"rx {framing.wire_bytes(result.responses)} B, {result.elapsed_s * 1e3:.2f} ms, "
                          f"{rate:.3f} MB/s payload")
    if check and not channel.is_model:
        differences = links.compare_with_model(packets, result.responses)
        if differences:
            for line in differences[:links.MAX_REPORTED_DIFFERENCES]:
                report.line(f"[!] {line}", "fail")
            raise ValueError(f"Link answer differs from the software model in {len(differences)} check(s)")
    return result.responses


def report_overhead(packets: List[Packet], responses: List[Packet], data_bytes: int, report: console.Report) -> None:
    sent, received = framing.wire_bytes(packets), framing.wire_bytes(responses)
    extra = (sent + received) / (2 * data_bytes) - 1
    report.field("Đường dây", f"{sent} B đi, {received} B về, overhead {extra * 100:.1f}%")


def decrypt_and_verify(key: bytes, messages: List[framing.Message], encrypted: List[framing.Reply], folder: Path,
                       channel, report: console.Report, tables: bool = True) -> List[framing.Reply]:
    """`tables=False` prints only the chunks that failed; the log always gets every chunk."""
    """Runs the ciphertext through START_DECRYPT and raises unless the IP verifies every tag."""
    expected_tags = [reply.tag for reply in encrypted]
    decrypt_tx = framing.build_decrypt_tx(key, messages, [reply.data for reply in encrypted], expected_tags)
    packet_file.write_stream(decrypt_tx, folder / "tx_dec", "START_DECRYPT stream")

    report.section("DECRYPT", "xác thực tag ngay trong IP")
    responses = answer_stream(decrypt_tx, f"{folder.name}_dec", channel, report)
    packet_file.write_stream(responses, folder / "rx_dec", "IP responses to tx_dec")
    decrypted = framing.split_rx(responses)

    rows = []
    failed = []
    for index, (want, reply) in enumerate(zip(expected_tags, decrypted)):
        passed = bool(reply.verified) and want == reply.tag
        failed += [] if passed else [index]
        note = "PASS" if passed else "FAIL, IP không xuất plaintext"
        rows.append((f"{index:<6} {want.hex():<33} {reply.tag.hex():<33} {note}", "pass" if passed else "fail"))
    header = f"{'chunk':<6} {'TAG-REF':<33} {'TAG tính được':<33} VERIFY"
    tagcheck.log_decrypt("DECRYPT", expected_tags, decrypted)
    verdict = f"{sum(bool(reply.verified) for reply in decrypted)}/{len(decrypted)} PASS"
    run_log.event("verify", verdict)
    if tables:
        report.chunk_table(header, rows, failed)
        report.field("VERIFY", verdict, "fail" if failed else "pass")
    elif failed:
        report.line(f" {header}", "dim")
        for index in failed:
            report.line(f" {rows[index][0]}", "fail")
    framing.check_replies(expected_tags, decrypted)
    return decrypted


def report_secrets(secrets: Secrets, report: console.Report, mono: bool = False) -> None:
    report.field("KEY", console.grouped(secrets.key))
    report.field("IV", console.grouped(secrets.iv))
    report.field("AAD", console.grouped(secrets.aad) if secrets.aad else "(không có)")
    if mono:
        report.field("Chế độ", "--mono, key, IV và AAD cố định", "dim")


def encrypt_rows(messages: List[framing.Message], replies: List[framing.Reply]) -> List[Tuple[str, str]]:
    return [(f"{index:<6} {message.iv.hex():<26} {f'{len(message.aad)} B' if message.aad else '-':<5} {reply.tag.hex()}", "")
            for index, (message, reply) in enumerate(zip(messages, replies))]


def run_image(image: Path, args: argparse.Namespace, secrets: Secrets, channel, report: console.Report) -> None:
    """ENCODE, send, DECODE and DECRYPT one image. Raises unless every pixel comes back."""
    picture = image_io.load_image(image, args.size, args.fit, args.gray)
    width, height = picture.size
    channels = len(picture.getbands())
    pixels = picture.tobytes()
    folder = args.output_dir / image.name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "decrypted.png").unlink(missing_ok=True)  # A failed run must not leave an older image behind
    picture.save(folder / "preview.png")
    mono = getattr(args, "mono", False)

    packets = framing.build_tx(pixels, secrets.key, secrets.iv, secrets.aad, args.chunk_blocks, lan_link(args))
    key, messages = framing.split_tx(packets)
    layout = framing.Layout(len(pixels), len(messages), args.chunk_blocks, width, height, channels)
    layout.save(folder / "session.json")
    depth = f"{'RGB' if channels == 3 else 'gray'}8"
    packet_file.write_stream(packets, folder / "tx", f"{image.name} | {width}x{height} {depth} | {layout.chunks} chunks")

    report.section("ENCODE", image.name)
    report.field("Ảnh", f"{width}x{height} {depth}, {len(pixels)} B")
    run_log.info("image", f"{image.name}: sha256 {console.digest(pixels)}")
    report.field("AES", f"AES-{len(key) * 8}-GCM, {layout.chunks} chunk, {layout.chunk_blocks} block/chunk")
    report_secrets(secrets, report, mono)

    report.section("SIMULATE" if args.sim else "SEND", "mã hoá")
    responses = answer_stream(packets, f"{folder.name}_enc", channel, report)
    report_overhead(packets, responses, len(pixels), report)
    if args.tamper_chunk is not None:
        responses = framing.flip_ciphertext(responses, args.tamper_chunk)
        report.line(f"[!] Cố ý lật 1 bit ciphertext của chunk {args.tamper_chunk} trước khi giải mã", "fail")
    packet_file.write_stream(responses, folder / "rx", "IP responses to tx")
    encrypted = framing.split_rx(responses)
    tagcheck.log_encrypt("ENCRYPT", key, messages, encrypted)

    report.section("DECODE", "ảnh mã")
    cipher = framing.join_chunks(layout, [reply.data for reply in encrypted])
    image_io.save_image(cipher, width, height, channels, folder / "cipher.png")
    report.field("Ảnh", short_path(folder / "cipher.png"))
    run_log.info("image", f"cipher.png: sha256 {console.digest(cipher)}")
    report.pictures([("preview.png (ảnh gốc)", folder / "preview.png"), ("cipher.png (ảnh mã)", folder / "cipher.png")])

    decrypted = decrypt_and_verify(key, messages, encrypted, folder, channel, report, tables=False)
    restored = framing.join_chunks(layout, [reply.data for reply in decrypted])
    image_io.save_image(restored, width, height, channels, folder / "decrypted.png")
    report.pictures([("decrypted.png (ảnh giải mã)", folder / "decrypted.png")])
    if restored != pixels:
        raise ValueError("decrypted image differs from preview.png")
    run_log.event("image", f"{image.name}: round trip OK, {layout.chunks} tag verified")


def image_paths(sources: List[Path]) -> List[Path]:
    paths = []
    for source in sources:
        if source.is_dir():
            paths += sorted(p for p in source.iterdir() if p.suffix.lower() in IMAGE_SUFFIXES)
        else:
            paths.append(source)
    return paths


def image_mode(args: argparse.Namespace) -> int:
    images = image_paths(args.images or [APP_ROOT / "input"])
    if not images:
        print("[!] No images to process")
        return 1

    args.output_dir.mkdir(parents=True, exist_ok=True)
    first = console.Report(args.show_chunks)
    secrets = read_secrets(args, first, warn=False)
    channel = links.open_channel(args.link, args.sim, link_options(args), secrets.key)
    suffix = "_tamper" if args.tamper_chunk is not None else ""
    failed = 0
    iv = secrets.iv
    shown = []
    try:
        for index, image in enumerate(images):
            report = first if index == 0 else console.Report(args.show_chunks)
            current = Secrets(secrets.key, iv, secrets.aad)
            folder = args.output_dir / image.name
            try:
                run_image(image, args, current, channel, report)
                chunks = framing.Layout.load(folder / "session.json").chunks
                verdict, passed = f"PASS, {chunks}/{chunks} tag", True   
                if not getattr(args, "mono", False):  # --mono restarts every image at the same IV, on purpose
                    iv = framing.advance_iv(iv, chunks)  # Several images under one key must not share an IV
            except (ValueError, OSError, TimeoutError) as error:
                report.line(f"[!] {image.name}: {error}", "fail")
                failed += 1
                verdict, passed = str(error), False
            if folder.is_dir():
                report.save_png(folder / f"console_{args.sim or args.link}{suffix}.png")
                shown.append((image.name, folder, image_detail(folder, secrets.key), verdict, passed))
    finally:
        channel.close()
    if shown and not args.no_window and sys.stdout.isatty():  # Tests and pipes get no window
        show_images(shown)
    return 1 if failed else 0


def image_detail(folder: Path, key: bytes) -> str:
    try:
        layout = framing.Layout.load(folder / "session.json")
    except (OSError, ValueError):
        return "?"
    depth = "RGB8" if layout.channels == 3 else "gray8"
    return f"{layout.width}x{layout.height} {depth} | AES-{len(key) * 8}-GCM, {layout.chunks} chunk"


def show_images(shown: List[Tuple[str, Path, str, str, bool]]) -> None:
    """The three-panel window, after the link is closed so it never slows a run."""
    try:
        from . import image_view  # Needs OpenCV, which only the windows use
    except ImportError as error:
        print(f"[!] Không mở được window ảnh: {error}")
        return
    image_view.show([image_view.Shown(*item) for item in shown])


def raw_packets(secrets: Secrets, data: bytes, tag: bytes, decrypt: bool) -> List[Packet]:
    packets = [(CMD_LOAD_KEY, secrets.key), (CMD_LOAD_IV, secrets.iv)]
    if secrets.aad:
        packets.append((CMD_LOAD_AAD, secrets.aad))
    packets.append((CMD_LOAD_PLAINTEXT, data))
    if decrypt:
        packets.append((CMD_LOAD_TAG_REF, tag))
    packets.append((CMD_START_DECRYPT if decrypt else CMD_START_ENCRYPT, b""))
    return packets


def raw_message(args: argparse.Namespace, secrets: Secrets, channel, report: console.Report) -> int:
    """Sends exactly one GCM message built from the values on the command line."""
    data = parse_hex(args.data, "Data")
    if not data or len(data) > MAX_DATA_BYTES:
        raise ValueError(f"Data must be 1..{MAX_DATA_BYTES} bytes for one message, got {len(data)}: use --file for more")
    padded = framing.zero_pad(data)
    if padded != data:
        report.line(f"[!] Dữ liệu được đệm 0 từ {len(data)} lên {len(padded)} byte: tag khác tag của dữ liệu gốc.", "fail")
    decrypt = args.op == "decrypt"
    if decrypt and args.tag is None:
        raise ValueError("Decrypt needs --tag, the expected tag")
    if decrypt and on_kit(args) and not (args.key and args.iv):
        raise ValueError(f"{args.link}: mỗi lần chạy có key mới từ TRNG, truyền đủ --key và --iv hoặc dùng --file để mã hoá rồi giải mã cùng key")
    tag = parse_hex(args.tag, "Tag", (TAG_BYTES,)) if decrypt else b""

    report.section("RAW", args.op)
    report_secrets(secrets, report, getattr(args, "mono", False))
    report.field("Dữ liệu", console.grouped(padded))
    if decrypt:
        report.field("TAG-REF", tag.hex())
    packets = raw_packets(secrets, padded, tag, decrypt)
    reply = framing.split_rx(answer_stream(packets, "raw", channel, report, check=False))[0]
    if decrypt:
        tagcheck.log_decrypt("RAW decrypt", [tag], [reply])
    else:
        tagcheck.log_encrypt("RAW encrypt", secrets.key, framing.split_tx(packets)[1], [reply])
    report.field("Kết quả", console.grouped(reply.data) if reply.data else "(IP không xuất dữ liệu)")
    report.field("TAG", reply.tag.hex())
    if decrypt:
        report.field("VERIFY", "PASS" if reply.verified else "FAIL", "pass" if reply.verified else "fail")
    matched = report_golden(packets, reply, channel, report)
    return 0 if matched and (reply.verified or not decrypt) else 1


def report_golden(packets: List[Packet], reply: framing.Reply, channel, report: console.Report) -> bool:
    """Puts the golden model's answer under the link's, field by field. True when every field matches."""
    golden = framing.split_rx(gcm_model.simulate(packets))[0]
    report.section("GOLDEN", "gcm_model, NIST SP 800-38D")
    report.field("Kết quả", console.grouped(golden.data) if golden.data else "(model không xuất dữ liệu)")
    report.field("TAG", golden.tag.hex())
    checks = [("data", reply.data == golden.data), ("tag", reply.tag == golden.tag)]
    if golden.verified is not None:
        checks.append(("verify", reply.verified == golden.verified))
    differs = [name for name, same in checks if not same]
    verdict = "MATCH" if not differs else f"MISMATCH ({', '.join(differs)})"
    report.field("ĐỐI CHIẾU", " ".join(f"{name} {'OK' if same else 'SAI'}" for name, same in checks) + f" > {verdict}",
                 "fail" if differs else "pass")
    run_log.event("golden", f"raw: {verdict}")
    return not differs


def raw_file(args: argparse.Namespace, secrets: Secrets, channel, report: console.Report) -> int:
    """Encrypts and decrypts any binary file, and compares every byte."""
    path = Path(args.file)
    data = path.read_bytes()
    folder = args.output_dir / path.name
    folder.mkdir(parents=True, exist_ok=True)
    result = folder / f"decrypted{path.suffix}"
    result.unlink(missing_ok=True)  # A failed run must not leave an older file behind

    packets = framing.build_tx(data, secrets.key, secrets.iv, secrets.aad, args.chunk_blocks, lan_link(args))
    key, messages = framing.split_tx(packets)
    layout = framing.Layout(len(data), len(messages), args.chunk_blocks)
    layout.save(folder / "session.json")
    packet_file.write_stream(packets, folder / "tx", f"{path.name} | {layout.chunks} chunks")

    report.section("ENCODE", path.name)
    report.field("File", f"{len(data)} B, sha256 {console.digest(data)}, {layout.chunks} chunk")
    report_secrets(secrets, report, getattr(args, "mono", False))

    report.section("SIMULATE" if args.sim else "SEND", "mã hoá")
    responses = answer_stream(packets, f"{folder.name}_enc", channel, report)
    report_overhead(packets, responses, len(data), report)
    if args.tamper_chunk is not None:
        responses = framing.flip_ciphertext(responses, args.tamper_chunk)
        report.line(f"[!] Cố ý lật 1 bit ciphertext của chunk {args.tamper_chunk} trước khi giải mã", "fail")
    packet_file.write_stream(responses, folder / "rx", "IP responses to tx")
    encrypted = framing.split_rx(responses)
    header = f"{'chunk':<6} {'IV':<26} {'AAD':<5} TAG"
    rows = encrypt_rows(messages, encrypted)
    tagcheck.log_encrypt("ENCRYPT", key, messages, encrypted)
    report.chunk_table(header, rows)

    decrypted = decrypt_and_verify(key, messages, encrypted, folder, channel, report)
    restored = framing.join_chunks(layout, [reply.data for reply in decrypted])
    if restored != data:
        raise ValueError("Decrypted file differs from the original")
    result.write_bytes(restored)
    report.line(f"[+] {result}: khớp từng byte, all {layout.chunks} tags verified", "pass")
    return 0


def raw_mode(args: argparse.Namespace) -> int:
    if bool(args.data) == bool(args.file):
        raise ValueError("Give exactly one of --data and --file")
    report = console.Report(args.show_chunks)
    secrets = read_secrets(args, report)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    channel = links.open_channel(args.link, args.sim, link_options(args), secrets.key)
    try:
        return (raw_file if args.file else raw_message)(args, secrets, channel, report)
    finally:
        channel.close()


def camera_mode(args: argparse.Namespace) -> int:
    from . import camera  # Needs OpenCV, the other modes do not

    if args.sim == "rtl":
        raise ValueError("Camera needs real time: use --sim emu or model, or no --sim for the hardware")
    if (args.realtime or args.loop) and not args.source:
        raise ValueError("--realtime and --loop replay a video: give --source")
    if args.loop and args.no_window and not args.frames:
        raise ValueError("--loop with --no-window would never end: give --frames")
    if args.fps < 0:
        raise ValueError("--fps cannot be negative")
    if args.fps and args.source and not args.realtime and not camera.is_stream(args.source):
        raise ValueError("--fps limits a live source: add --realtime to replay the video")
    report = console.Report()
    secrets = read_secrets(args, report)
    channel = links.open_channel(args.link, args.sim, link_options(args), secrets.key)
    try:
        return camera.run(args, secrets, channel, report)
    finally:
        channel.close()


SHOWCASE_SCENES = (("1", "Camera gia đình", "P0"), ("2", "Stresstest", "P0"))
SHOWCASE_SCENE_MAP = {"1": 0, "camera": 0, "2": 1, "stresstest": 1, "race": 1}
DEFAULT_RACE_FILE = APP_ROOT / "input" / "Vincent van Gogh - De slaapkamer - Google Art Project.jpg"


def _showcase_subtitle(args: argparse.Namespace, channel) -> str:
    if args.sim is None:
        port = getattr(getattr(channel, "_client", None), "port", None)
        return f"{args.link} · {port} · FPGA" if port else f"{args.link} · FPGA"
    if args.sim == "model":
        return f"{args.link} · SIM (model)"
    if args.sim == "emu":
        return f"{args.link} · EMU"
    return f"{args.link} · {channel.label}"


def build_showcase(args: argparse.Namespace, channel, control=None, wire=None):
    """The two showcase scenes in the order of keys 1-2 (Camera, Stresstest). Opens no device: a scene opens its own in start().

    `wire`: the relay machine that traffic crossing the untrusted middle goes through (None: stays in this PC)."""
    from .showcase import metrics, scene_camera, scene_race, screens, shell  # OpenCV

    counters = metrics.Counters()
    explicit_race = getattr(args, "race_file", None)
    if explicit_race:
        race_file = Path(explicit_race)
    elif args.sim is None and DEFAULT_RACE_FILE.is_file():
        race_file = DEFAULT_RACE_FILE
    else:
        race_file = None
    scenes = [
        scene_camera.CameraScene(args.source, args.camera_index, args.size, channel, counters, wire=wire,
                                 link=args.link),
        scene_race.RaceScene(args.soc_host, getattr(args, "race_port", 5005), sim=args.sim, race_file=race_file),
    ]
    size = (shell.WIDTH, shell.SCENE_HEIGHT)
    source = "kit" if args.sim is None else "giả lập"
    chosen = getattr(args, "scene_opt", None) or getattr(args, "scene", None)
    initial = SHOWCASE_SCENE_MAP.get(chosen, 0)

    def log_summary() -> None:  # So the summary screen can be checked against the events in the log
        for line in screens.summary_lines(counters, source):
            if line:
                run_log.info("summary", line)

    return shell.Shell(scenes, {
        "0": lambda: screens.draw_lines("Tổng kết", screens.summary_lines(counters, source), size),
        "t": lambda: screens.draw_lines("Phụ lục kỹ thuật", screens.appendix_lines(metrics.load_measurements()), size),
    }, _showcase_subtitle(args, channel), on_error=channel.reset, on_exit=log_summary, control=control,
        initial=initial)


def showcase_mode(args: argparse.Namespace) -> int:
    if args.sim == "rtl":
        raise ValueError("Showcase cần thời gian thực: dùng --sim emu hoặc model")
    from .showcase import preflight
    try:
        channel = links.open_channel(args.link, args.sim, link_options(args), bytes(16))  # 16 B picks AES-128
    except (OSError, ValueError) as error:  # No port, wrong port: the same hint the preflight gives
        hinted = preflight.explain(error)
        if hinted == str(error):
            raise
        raise type(error)(hinted) from error
    if args.sim is None:  # On the kit: the failures met in past runs show here, before the window opens
        try:
            print(f"[+] {preflight.check(channel)}")
        except BaseException:
            channel.close()
            raise
    control = open_control(args.control_port)
    wire = None
    try:
        wire = open_relay(args.relay)
        build_showcase(args, channel, control, wire).run()
    finally:
        channel.close()
        if control is not None:
            control.close()
        if wire is not None:
            wire.close()
    return 0


def open_relay(address: Optional[str]):
    """Level 2: the relay machine in the middle. Connects on the first batch, so a relay started late still works."""
    if not address:
        return None
    from .showcase import relay
    wire = relay.RelayWire(*relay.parse_address(address))
    print(f"[+] Dữ liệu qua vùng giữa đi {wire.label}")
    run_log.info("relay", wire.label)
    return wire


def open_control(port: int):
    """The control port for remote attacks (127.0.0.1 only: SSH brings the remote person in). None when off."""
    from .showcase import control
    if not port:
        return None
    try:
        server = control.ControlServer(port)
    except OSError as error:  # Another showcase holds the port: the window still runs, without remote attacks
        print(f"[!] Không mở được cổng điều khiển {port}: {error}")
        run_log.event("remote", f"không mở được cổng {port}: {error}")
        return None
    print(f"[+] Tấn công từ xa: ssh vào máy này rồi chạy  python realtime_env/main.py attack  (cổng {server.port})")
    run_log.info("remote", f"cổng điều khiển 127.0.0.1:{server.port}")
    return server


def attack_mode(args: argparse.Namespace) -> int:
    from .showcase import control
    return control.attack_console(args.words, args.control_port)


def relay_mode(args: argparse.Namespace) -> int:
    """The machine in the middle: forwards the showcase's traffic and applies the attacks typed here."""
    from .showcase import relay
    host, port = relay.parse_address(args.listen)
    log = run_log.start(log_dir(), "relay", "net")
    print(f"[log] {log.path}")

    def say(line: str) -> None:
        print(line)
        run_log.event("relay", line)

    try:
        server = relay.RelayServer(relay.Relay(say), host, port)
    except OSError as error:
        run_log.finish()
        raise OSError(f"Không mở được cổng {host}:{port}: {error}") from error
    run_log.info("relay", f"nghe ở {host}:{server.port}")
    print(f"[+] Máy chuyển tiếp nghe ở {host}:{server.port}. Trên máy demo: showcase --relay <IP máy này>:{server.port}")
    try:
        return relay.relay_console(server)
    finally:
        server.close()
        run_log.info("relay", f"đã chuyển {server.relay.forwarded} gói")
        run_log.finish()


def selftest_mode(args: argparse.Namespace) -> int:
    key_bytes = args.aes // 8
    report = console.Report()
    channel = links.open_channel(args.link, args.sim, link_options(args), bytes(key_bytes))
    try:
        return selftest.run(channel, key_bytes, report)
    finally:
        channel.close()


def add_link_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--link", choices=list(links.LINKS), default=DEFAULT_LINK,
                        help=f"Link to the IP (default: {DEFAULT_LINK}; others need {ADVANCED})")
    parser.add_argument("--sim", choices=["model", "rtl", "emu"],
                        help=f"Replace the hardware: software model, QuestaSim, or the model on the measured timing "
                             f"of the link (rtl and emu need {ADVANCED})")
    parser.add_argument("--window", type=int, default=BURST_MESSAGES,
                        help=f"Messages sent before reading their replies, 1 = stop-and-wait (default: {BURST_MESSAGES})")
    parser.add_argument("-p", "--port", help="Serial port for uart12m (default: auto-detect)")
    parser.add_argument("-t", "--timeout", type=float, default=3.0, help="Reply timeout in seconds (default: 3.0)")
    parser.add_argument("--ftdi-url", default="ftdi://ftdi:232h/1", help="pyftdi URL for spi30, ft245, ft245a (default: ftdi://ftdi:232h/1)")
    parser.add_argument("--fx2-id", default="04b4:8613",
                        help="VID:PID of the FX2LP for fx2 (default: 04b4:8613, the chip without firmware)")
    parser.add_argument("--soc-host", default="169.254.36.90", help="Kit address for soc, socsw (default: 169.254.36.90)")


def add_common_options(parser: argparse.ArgumentParser) -> None:
    add_link_options(parser)
    parser.add_argument("--key", help="Key in hex, 16 or 32 bytes: picks AES-128 or AES-256. Not for soc, socsw: the kit's TRNG makes it")
    parser.add_argument("--iv", help="IV in hex, 12 bytes. Use a new one for every run. Not for soc, socsw: the kit's TRNG makes it")
    parser.add_argument("--aad", default="", help="AAD in hex, up to 240 bytes (default: none)")
    # Menu only (--mono on soc, socsw): a key it read from the kit's TRNG earlier, and where it came from
    parser.add_argument("--trng-key", help=argparse.SUPPRESS)
    parser.add_argument("--trng-key-note", default="", help=argparse.SUPPRESS)


def add_output_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--chunk-blocks", type=int, metavar=f"1..{MAX_DATA_BLOCKS}",
                        help=f"16-byte blocks per GCM message (default: {MAX_DATA_BLOCKS}; soc, socsw: up to "
                             f"{MAX_LAN_BLOCKS}, default {LAN_CHUNK_BLOCKS})")
    parser.add_argument("--tamper-chunk", type=int, metavar="N", help="Flip a ciphertext bit in chunk N before decrypting")
    parser.add_argument("--show-chunks", type=int, default=3, help="First and last chunks to print (default: 3)")
    parser.add_argument("--output-dir", type=Path, default=APP_ROOT / "output", help="Output folder (default: output/)")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="main.py", description=f"AES-GCM IP over UART 12 Mbaud. No command: menu. {ADVANCED} unlocks the other "
                                    f"links, simulators and options, in the menu and here.")
    parser.add_argument(ADVANCED, action="store_true", help="Unlock every link, simulator, option and command")
    parser.add_argument(MONO, action="store_true",
                        help="raw, image, camera: every image and every round of the menu keeps the same key, IV and "
                             "AAD. Repeats the IV, so for demos only. On by default in the menu")
    parser.add_argument(NO_MONO, action="store_true", help="Menu only: ask key, IV and AAD every round")
    commands = parser.add_subparsers(dest="command")

    raw_cmd = commands.add_parser("raw", help="One message from your own values, or one binary file")
    add_common_options(raw_cmd)
    add_output_options(raw_cmd)
    raw_cmd.add_argument("--data", help=f"Data in hex, up to {MAX_DATA_BYTES} bytes: one GCM message")
    raw_cmd.add_argument("--file", help="Any file: chunked, encrypted, decrypted and compared byte for byte")
    raw_cmd.add_argument("--op", choices=["encrypt", "decrypt"], default="encrypt", help="For --data (default: encrypt)")
    raw_cmd.add_argument("--tag", help="Expected tag in hex, for --op decrypt")

    image_cmd = commands.add_parser("image", help="Encrypt and decrypt images, with console evidence")
    image_cmd.add_argument("images", nargs="*", type=Path, help="Image files or folders (default: input/)")
    add_common_options(image_cmd)
    add_output_options(image_cmd)
    image_cmd.add_argument("--size", type=parse_size, default=None,
                           help="Size WIDTHxHEIGHT (default: the size of each image)")
    image_cmd.add_argument("--fit", choices=["crop", "pad"], default="crop", help="Match the aspect ratio (default: crop)")
    image_cmd.add_argument("--gray", action="store_true", help="Force one channel (default: keep color as RGB)")
    image_cmd.add_argument("--no-window", action="store_true",
                           help="Do not open the window of original, cipher and decrypted images")

    camera_cmd = commands.add_parser("camera", help="Realtime: the PC compresses JPEG, the IP encrypts")
    add_common_options(camera_cmd)
    camera_cmd.add_argument("--size", type=parse_size, default=(640, 480), help="Frame size WIDTHxHEIGHT (default: 640x480)")
    camera_cmd.add_argument("--quality", type=int, default=DEFAULT_QUALITY,
                            help=f"Quality 1..100, CRF 51-0.4q for H.264 (default: {DEFAULT_QUALITY}, CRF 23)")
    camera_cmd.add_argument("--codec", choices=codec.CODECS, default="h264",
                            help="Frame codec: h264 sends 5-10x fewer bytes, jpeg keeps every frame on its own (default: h264)")
    camera_cmd.add_argument("--fpga-decrypt", action="store_true", help="Decrypt and verify in the IP too: about half the frame rate")
    camera_cmd.add_argument("--source", help="Video file instead of the camera")
    camera_cmd.add_argument("--camera-index", type=int, default=0, help="Camera number (default: 0)")
    camera_cmd.add_argument("--frames", type=int, default=0, help="Stop after N frames (default: until q or end of file)")
    camera_cmd.add_argument("--no-window", action="store_true", help="Do not open a window")
    camera_cmd.add_argument("--realtime", action="store_true", help="Play --source at its own frame rate, dropping late frames as a camera does")
    camera_cmd.add_argument("--loop", action="store_true", help="Restart --source when it ends")
    camera_cmd.add_argument("--tamper-every", type=int, default=0, metavar="N", help="Flip a ciphertext bit in every Nth frame before decrypting")
    camera_cmd.add_argument("--fps", type=float, default=0.0, metavar="N",
                            help="Live source: send at most N frames per second (default: all the camera gives)")

    showcase_cmd = commands.add_parser("showcase", help="Demo window: Camera gia đình (1) and Stresstest (2)")
    showcase_cmd.add_argument("scene", nargs="?", choices=list(SHOWCASE_SCENE_MAP), default=None,
                              help="Optional starting scene: camera|stresstest|race or 1..2")
    showcase_cmd.add_argument("--scene", dest="scene_opt", choices=list(SHOWCASE_SCENE_MAP), default=None,
                              help="Starting scene (same as positional scene)")
    add_link_options(showcase_cmd)
    showcase_cmd.add_argument("--source", help="Video file instead of the camera")
    showcase_cmd.add_argument("--camera-index", type=int, default=0, help="Camera number (default: 0)")
    showcase_cmd.add_argument("--size", type=parse_size, default=(640, 480), help="Frame size WIDTHxHEIGHT (default: 640x480)")
    showcase_cmd.add_argument("--race-file", help="Optional real file/image for Stresstest scene (auto-sized)")
    showcase_cmd.add_argument("--race-port", type=int, default=5005, help="TCP port of kit race_server (default: 5005)")
    showcase_cmd.add_argument("--audio", help="16-bit PCM WAV (kept for compatibility)")
    showcase_cmd.add_argument("--control-port", type=int, default=47800,
                              help="127.0.0.1 port for remote attacks over SSH (default: 47800, 0: off)")
    showcase_cmd.add_argument("--relay", metavar="HOST[:PORT]",
                              help="Send traffic that crosses the middle through a relay machine (port 47900)")

    attack_cmd = commands.add_parser("attack", help="Send an attack to the running showcase (run it over SSH)")
    attack_cmd.add_argument("words", nargs="*", help="SCENE ACTION, e.g. camera flip; nothing: a prompt")
    attack_cmd.add_argument("--control-port", type=int, default=47800, help="The showcase's control port")

    relay_cmd = commands.add_parser("relay", help="Be the machine in the middle for showcase --relay")
    relay_cmd.add_argument("--listen", default="0.0.0.0:47900", metavar="HOST:PORT",
                           help="Address to listen on (default: 0.0.0.0:47900)")

    selftest_cmd = commands.add_parser("selftest", help="NIST vectors through the link")
    add_link_options(selftest_cmd)
    selftest_cmd.add_argument("--aes", type=int, choices=(128, 256), default=256, help="Key size (default: 256)")

    sample_cmd = commands.add_parser("sample", help="Write a color test image")
    sample_cmd.add_argument("-o", "--output", type=Path, default=APP_ROOT / "input" / "color_test.png")
    sample_cmd.add_argument("--size", type=parse_size, default=(256, 256), help="Image size WIDTHxHEIGHT (default: 256x256)")

    return parser


def locked_by(args: argparse.Namespace, argv: List[str]) -> Optional[str]:
    """Names what in this command line needs --advanced, or returns None."""
    if args.command in LOCKED_COMMANDS:
        return f"Lệnh {args.command}"
    for token in argv:
        option = token.split("=", 1)[0]
        if option.startswith("-") and option not in OPEN_OPTIONS and not option.lstrip("-").replace(".", "").isdigit():
            return option
    if getattr(args, "link", DEFAULT_LINK) != DEFAULT_LINK:
        return f"--link {args.link}"
    if getattr(args, "sim", None) not in OPEN_SIMS:
        return f"--sim {args.sim}"
    if args.command == "camera" and args.codec != "h264":
        return f"--codec {args.codec}"
    return None


def log_dir() -> Path:
    return Path(os.environ.get(LOG_DIR_ENV) or APP_ROOT / "logs")


def describe_run(args: argparse.Namespace) -> str:
    values = {name: (str(value) if isinstance(value, Path) else value) for name, value in vars(args).items()
              if name != "command" and value not in (None, False, "")}
    return ", ".join(f"{name}={value}" for name, value in values.items())


def start_log(args: argparse.Namespace, argv: List[str]) -> None:
    columns = run_log.FRAME_COLUMNS if args.command in ("camera", "showcase") else None
    log = run_log.start(log_dir(), args.command, getattr(args, "link", DEFAULT_LINK), columns)
    preset = links.LINKS[args.link]
    if preset.baud:
        speed = f"{preset.baud} baud"
    elif preset.sclk_mhz:
        speed = f"SCLK {preset.sclk_mhz} MHz"
    elif preset.transport in ("ft245", "ft245a"):
        speed = f"USB 2.0, {args.ftdi_url}"
    elif preset.transport == "tcp":
        speed = f"Ethernet, {args.soc_host}:{preset.tcp_port}"
    else:
        speed = f"USB 2.0, {args.fx2_id}"
    run_log.info("start", "main.py " + " ".join(argv))
    run_log.info("link", f"{args.link}: {preset.label}, {speed}, chạy trên {args.sim or 'phần cứng'}")
    run_log.info("args", describe_run(args))
    run_log.info("host", f"Python {platform.python_version()}, {platform.platform()}")
    print(f"[log] {log.path}")


def dispatch(args: argparse.Namespace) -> int:
    if args.command == "raw":
        return raw_mode(args)
    if args.command == "image":
        return image_mode(args)
    if args.command == "camera":
        return camera_mode(args)
    if args.command == "showcase":
        return showcase_mode(args)
    if args.command == "selftest":
        return selftest_mode(args)
    if args.command == "attack":
        return attack_mode(args)
    if args.command == "relay":
        return relay_mode(args)
    image_io.make_sample(args.output, args.size)
    print(f"[+] {args.output}")
    return 0


def run_command(argv: List[str], advanced: bool, mono: bool = False) -> int:
    """Runs one command line, logging it. --advanced and --mono may stand anywhere in `argv`."""
    advanced = advanced or ADVANCED in argv
    mono = mono or MONO in argv
    argv = [token for token in argv if token not in (ADVANCED, MONO)]
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as stop:  # argparse has printed why
        return int(stop.code or 0)
    reason = None if advanced else locked_by(args, argv)
    if reason:
        print(f"[!] {reason} cần {ADVANCED}: python main.py {ADVANCED} ...")
        return 2
    if mono and args.command not in ("raw", "image", "camera"):
        print(f"[!] {MONO} chỉ dùng cho raw, image và camera")
        return 2
    args.mono = mono
    if hasattr(args, "chunk_blocks") and args.chunk_blocks is None:
        args.chunk_blocks = LAN_CHUNK_BLOCKS if lan_link(args) else MAX_DATA_BLOCKS
    logged = args.command in LOGGED_COMMANDS
    code = 1
    try:
        if logged:
            start_log(args, ([ADVANCED] if advanced else []) + ([MONO] if mono else []) + argv)
        code = dispatch(args)
    except (ValueError, OSError, TimeoutError) as error:
        print(f"[!] {error}")
        run_log.error("run", error)
    except KeyboardInterrupt:
        print("[!] Đã dừng")
        run_log.event("stop", "Ctrl+C")
    finally:
        if logged:
            run_log.info("end", f"mã thoát {code}")
            run_log.finish()
    return code


def menu_link(rest: List[str]) -> Tuple[Optional[str], List[str]]:
    """`--link X` alone opens the menu on that link: returns X and what is left, or (None, rest) untouched."""
    if len(rest) == 2 and rest[0] == "--link":
        return rest[1], []
    if len(rest) == 1 and rest[0].startswith("--link="):
        return rest[0].split("=", 1)[1], []
    return None, rest


def main(argv: Optional[List[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    argv = sys.argv[1:] if argv is None else argv
    advanced, mono = ADVANCED in argv, MONO in argv
    rest = [token for token in argv if token not in (ADVANCED, MONO, NO_MONO)]
    link, left = menu_link(rest)
    if not left:  # The menu runs --mono unless told otherwise
        if link not in (None, *links.LINKS):
            print(f"[!] --link phải là một trong: {', '.join(links.LINKS)}")
            return 2
        if link not in (None, DEFAULT_LINK) and not advanced:
            print(f"[!] --link {link} cần {ADVANCED}: python main.py {ADVANCED} --link {link}")
            return 2
        return menu.run_menu(input, lambda arguments: run_command(arguments, advanced), advanced,
                             mono=NO_MONO not in argv, link=link)
    if NO_MONO in argv:
        print(f"[!] {NO_MONO} chỉ dùng cho menu: dòng lệnh vốn không có --mono")
        return 2
    return run_command(rest, advanced, mono)
