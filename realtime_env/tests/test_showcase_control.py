import threading

import pytest

cv2 = pytest.importorskip("cv2")
import numpy as np  # noqa: E402

from host import cli, run_log  # noqa: E402
from host.showcase import control, shell  # noqa: E402


class FakeScene:
    def __init__(self, key):
        self.key, self.title, self.keys = key, f"Cảnh {key}", []

    def start(self):
        pass

    def stop(self):
        pass

    def compose(self):
        return np.zeros((10, 10, 3), np.uint8)

    def on_key(self, key):
        self.keys.append(key)
        return f"cảnh {self.key} nhận {key}"


def test_resolve_maps_names_to_keys():
    assert control.resolve("camera flip") == (["1", "f"], None)
    assert control.resolve("Storage SWAP") == (["4", "r"], None)
    assert control.resolve("summary") == (["0"], None)
    assert control.resolve("call")[0] == ["5"]
    assert "Dùng" in control.resolve("camera explode")[1]
    assert "Dùng" in control.resolve("toaster flip")[1]


def test_remote_switches_scene_then_presses_the_key(tmp_path):
    scenes = [FakeScene(str(k)) for k in range(1, 6)]
    window = shell.Shell(scenes, {}, "model")
    window._enter(0)
    log = run_log.start(tmp_path, "showcase", "test")
    try:
        assert window.remote("firmware install", "10.0.0.7:5000") == "cảnh 3 nhận u"
    finally:
        run_log.finish()
    assert window.scene.key == "3" and scenes[2].keys == ["u"]
    assert "10.0.0.7:5000: firmware install -> cảnh 3 nhận u" in log.path.read_text(encoding="utf-8")


def test_a_command_travels_through_the_port_and_back():
    server = control.ControlServer(0)
    window = shell.Shell([FakeScene("1")], {}, "model")
    window._enter(0)
    stop = threading.Event()

    def pump():  # Stands in for the window loop
        while not stop.is_set():
            server.serve_pending(window.remote)
            stop.wait(0.01)

    thread = threading.Thread(target=pump)
    thread.start()
    try:
        assert control.send("camera flip", server.port) == "cảnh 1 nhận f"
        assert "Dùng" in control.send("camera nope", server.port)
    finally:
        stop.set()
        thread.join()
        server.close()


def test_attack_console_prompt_and_missing_showcase():
    out = []
    assert control.attack_console(["camera", "flip"], port=1, write=out.append) == 1
    assert "Không có showcase" in out[-1]
    answers = iter(["help", "quit"])
    assert control.attack_console([], port=1, read=lambda prompt: next(answers), write=out.append) == 0


def test_attack_command_needs_no_advanced(monkeypatch):
    sent = []
    monkeypatch.setattr(control, "send", lambda text, port: sent.append((text, port)) or "ok")
    assert cli.main(["attack", "meter", "cut", "--control-port", "1234"]) == 0
    assert sent == [("meter cut", 1234)]


def test_showcase_opens_and_closes_its_control_port(monkeypatch):
    ran = []
    monkeypatch.setattr(shell.Shell, "run", lambda self: ran.append(self._control))
    assert cli.main(["showcase", "--sim", "model", "--control-port", "0"]) == 0
    assert ran == [None]


def test_an_empty_attack_fails_at_once_instead_of_waiting():
    out = []
    assert control.attack_console([""], port=1, write=out.append) == 2  # Port 1: it never tries to connect
    assert "Lệnh trống" in out[-1]
