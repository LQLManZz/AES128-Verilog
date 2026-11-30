"""Remote attacks, level 1: a second person sends attacks to the running showcase from another machine over SSH.

The showcase listens on 127.0.0.1 only; SSH is what lets a remote person in, with its own login. They run
`python main.py attack camera flip` (or `attack` for a prompt) in their SSH session, the command reaches the
showcase here, and the window does exactly what the scene's key does, so the audience sees the IP or the counter
block an attack typed on another machine. The data itself never leaves the demo PC at this level: the attacker
only drives the attacker already inside the scenes (the cloud or server in the middle). Level 2 is relay.py.

One line per request, one line per reply, UTF-8. This module needs no OpenCV, so `attack` runs anywhere.
"""

import queue
import socket
import threading
from typing import Callable, Dict, List, Optional, Tuple

DEFAULT_PORT = 47800
TIMEOUT_S = 30.0  # A firmware install on the kit takes a few seconds; the reply waits for it

SCENES: Dict[str, str] = {"camera": "1", "meter": "2", "firmware": "3", "storage": "4", "call": "5"}
# Per scene: action name -> the key the scene already handles
ACTIONS: Dict[str, Dict[str, str]] = {
    "camera": {"e2ee": "e", "flip": "f", "replay": "r", "inject": "i"},
    "meter": {"cut": "c", "restore": "d", "flip": "f", "replay": "r", "inject": "i"},
    "firmware": {"install": "u", "flip": "f", "downgrade": "r", "inject": "i"},
    "storage": {"record": "g", "play": "p", "steal": "s", "newcard": "n", "flip": "f", "delete": "d",
                "swap": "r", "inject": "i"},
    "call": {"flip": "f", "replay": "r", "inject": "i", "speaker": "a"},
}
SCREENS = {"summary": "0", "appendix": "t"}


def resolve(text: str) -> Tuple[List[str], Optional[str]]:
    """The keys a command stands for, or an error. `camera flip` -> ['1', 'f']; `summary` -> ['0']."""
    words = text.lower().split()
    if len(words) == 1 and words[0] in SCREENS:
        return [SCREENS[words[0]]], None
    if not words or words[0] not in SCENES:
        return [], f"Cảnh không có: {' '.join(words) or '(trống)'}. Dùng: {', '.join(SCENES)}, summary, appendix"
    scene = words[0]
    if len(words) == 1:
        return [SCENES[scene]], None
    if len(words) != 2 or words[1] not in ACTIONS[scene]:
        return [], f"{scene} không có '{' '.join(words[1:])}'. Dùng: {', '.join(ACTIONS[scene])}"
    return [SCENES[scene], ACTIONS[scene][words[1]]], None


def help_text() -> str:
    lines = ["Lệnh: <cảnh> <hành động>, hoặc summary, appendix, quit"]
    lines += [f"  {scene}: {', '.join(actions)}" for scene, actions in ACTIONS.items()]
    return "\n".join(lines)


class ControlServer:
    """Accepts one line at a time from 127.0.0.1 and queues it for the window's main thread.

    The window calls `serve_pending(run)` each frame; `run(text, peer)` returns the reply sent back."""

    def __init__(self, port: int = DEFAULT_PORT, host: str = "127.0.0.1"):
        self._inbox: "queue.Queue[Tuple[str, str, queue.Queue]]" = queue.Queue()
        self._socket = socket.create_server((host, port))
        self.port = self._socket.getsockname()[1]
        self._running = True
        self._thread = threading.Thread(target=self._accept, daemon=True)
        self._thread.start()

    def _accept(self) -> None:
        while self._running:
            try:
                connection, address = self._socket.accept()
            except OSError:  # Closed
                return
            threading.Thread(target=self._serve, args=(connection, f"{address[0]}:{address[1]}"), daemon=True).start()

    def _serve(self, connection: socket.socket, peer: str) -> None:
        with connection, connection.makefile("rwb") as stream:
            for raw in stream:
                text = raw.decode("utf-8", "replace").strip()
                if not text:
                    continue
                answer: queue.Queue = queue.Queue(maxsize=1)
                self._inbox.put((text, peer, answer))
                try:
                    reply = answer.get(timeout=TIMEOUT_S)
                except queue.Empty:
                    reply = "[!] Cửa sổ showcase không trả lời"
                stream.write((reply.replace("\n", " | ") + "\n").encode("utf-8"))
                stream.flush()

    def serve_pending(self, run: Callable[[str, str], str]) -> None:
        """On the window's thread: answers every queued line."""
        while True:
            try:
                text, peer, answer = self._inbox.get_nowait()
            except queue.Empty:
                return
            try:
                reply = run(text, peer)
            except Exception as error:  # The reply must always go back, or the client waits
                reply = f"[!] {type(error).__name__}: {error}"
            answer.put(reply)

    def close(self) -> None:
        self._running = False
        self._socket.close()


def send(text: str, port: int = DEFAULT_PORT, host: str = "127.0.0.1", timeout: float = TIMEOUT_S + 5) -> str:
    """One command to the showcase; its reply."""
    with socket.create_connection((host, port), timeout=timeout) as connection:
        with connection.makefile("rwb") as stream:
            stream.write((text.strip() + "\n").encode("utf-8"))
            stream.flush()
            return stream.readline().decode("utf-8", "replace").strip()


def attack_console(words: List[str], port: int, read: Callable[[str], str] = input,
                   write: Callable[[str], None] = print) -> int:
    """`attack camera flip` sends one command; `attack` alone opens a prompt until quit."""
    try:
        if words:
            text = " ".join(words).strip()
            if not text:  # The showcase skips empty lines, so the reply would never come
                write(f"[!] Lệnh trống.\n{help_text()}")
                return 2
            write(send(text, port))
            return 0
        write(help_text())
        while True:
            try:
                line = read("attack> ").strip()
            except EOFError:
                return 0
            if line in ("quit", "exit", "q"):
                return 0
            if line in ("help", "?"):
                write(help_text())
            elif line:
                write(send(line, port))
    except ConnectionRefusedError:
        write(f"[!] Không có showcase nào nghe ở 127.0.0.1:{port}. Mở showcase trước (trên máy demo).")
        return 1
