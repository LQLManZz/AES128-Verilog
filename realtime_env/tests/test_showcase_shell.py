import pytest

cv2 = pytest.importorskip("cv2")
import numpy as np  # noqa: E402

from host.showcase import shell  # noqa: E402


class FakeScene:
    def __init__(self, key, fail=None):
        self.key, self.title, self.fail = key, f"Cảnh {key}", fail
        self.log, self.keys = [], []

    def start(self):
        self.log.append("start")

    def stop(self):
        self.log.append("stop")

    def compose(self):
        if self.fail:
            raise self.fail
        return np.zeros((100, 200, 3), np.uint8)

    def on_key(self, key):
        self.keys.append(key)
        return f"đã nhận {key}"


class FakeWindow:
    def __init__(self, monkeypatch, keys):
        self.keys, self.shown, self.closed = list(keys), 0, False
        for name, action in (("namedWindow", lambda *_: None), ("resizeWindow", lambda *_: None),
                             ("imshow", self.imshow), ("waitKey", self.wait), ("destroyAllWindows", self.close),
                             ("getWindowProperty", lambda *_: 1)):
            monkeypatch.setattr(shell.cv2, name, action)

    def imshow(self, *_):
        self.shown += 1

    def wait(self, _):
        return self.keys.pop(0) if self.keys else ord("q")

    def close(self):
        self.closed = True


def run_keys(monkeypatch, scenes, keys, screens=None):
    window = FakeWindow(monkeypatch, [ord(key) if isinstance(key, str) else key for key in keys])
    shell.Shell(scenes, screens or {}, "software model").run()
    return window


def test_number_keys_switch_scenes_and_stop_the_previous_one(monkeypatch):
    first, second = FakeScene("1"), FakeScene("2")
    run_keys(monkeypatch, [first, second], ["2", "1", "q"])
    assert first.log == ["start", "stop", "start", "stop"] and second.log == ["start", "stop"]


def test_letters_go_to_the_current_scene_in_lower_case(monkeypatch):
    scene = FakeScene("1")
    run_keys(monkeypatch, [scene], ["F", "r", "q"])
    assert scene.keys == ["f", "r"]


def test_zero_and_t_show_the_screens(monkeypatch):
    shown = []
    screens = {"0": lambda: shown.append("0") or np.zeros((50, 50, 3), np.uint8),
               "t": lambda: shown.append("t") or np.zeros((50, 50, 3), np.uint8)}
    run_keys(monkeypatch, [FakeScene("1")], ["0", "t", "q"], screens)
    assert "0" in shown and "t" in shown


def test_a_scene_error_is_shown_not_raised(monkeypatch):
    broken, healthy = FakeScene("1", fail=TimeoutError("kit không trả lời")), FakeScene("2")
    run_keys(monkeypatch, [broken, healthy], [-1, "2", "q"])
    assert healthy.log == ["start", "stop"]


def test_a_scene_error_resets_the_link_after_the_scene_stopped(monkeypatch):
    broken = FakeScene("1", fail=TimeoutError("kit không trả lời"))
    window = FakeWindow(monkeypatch, [-1, ord("q")])
    shell.Shell([broken], {}, "kit", on_error=lambda: broken.log.append("reset")).run()
    assert broken.log == ["start", "stop", "reset"] and window.closed


def test_a_failing_reset_is_named_in_the_footer(monkeypatch):
    def reset():
        raise OSError("cổng đã đóng")

    FakeWindow(monkeypatch, [])
    window = shell.Shell([FakeScene("1", fail=TimeoutError("kit không trả lời"))], {}, "kit", on_error=reset)
    window._enter(0)
    window.compose()
    assert "kit không trả lời" in window._error and "resync: cổng đã đóng" in window._error


def test_on_exit_runs_once_when_the_window_closes(monkeypatch):
    exits = []
    window = FakeWindow(monkeypatch, [ord("q")])
    shell.Shell([FakeScene("1")], {}, "kit", on_exit=lambda: exits.append(1)).run()
    assert exits == [1] and window.closed


def test_escape_quits_and_closes_the_window(monkeypatch):
    scene = FakeScene("1")
    window = run_keys(monkeypatch, [scene], [27])
    assert window.closed and scene.log == ["start", "stop"]


class FailingScene(FakeScene):
    def __init__(self, key, start=None, key_error=None, stop=None, **kwargs):
        super().__init__(key, **kwargs)
        self.start_error, self.key_error, self.stop_error = start, key_error, stop

    def start(self):
        super().start()
        if self.start_error:
            raise self.start_error

    def stop(self):
        super().stop()
        if self.stop_error:
            raise self.stop_error

    def on_key(self, key):
        if self.key_error:
            raise self.key_error
        return super().on_key(key)


def footer_text(scene_shell):
    return " ".join(part[1] for part in scene_shell._strips["footer"][0])


def test_a_scene_that_fails_to_start_is_stopped_and_named_in_the_footer(monkeypatch):
    broken, healthy = FailingScene("1", start=OSError("không mở được kit")), FakeScene("2")
    scenes = [broken, healthy]
    FakeWindow(monkeypatch, [])
    window = shell.Shell(scenes, {}, "software model")
    window._enter(0)
    window.compose()
    assert broken.log == ["start", "stop"] and "[!] không mở được kit" in footer_text(window)
    window.handle(ord("2"))
    assert healthy.log == ["start"] and broken.log == ["start", "stop"]


def test_a_compose_error_stops_the_scene_and_is_named_in_the_footer(monkeypatch):
    broken = FakeScene("1", fail=TimeoutError("kit không trả lời"))
    FakeWindow(monkeypatch, [])
    window = shell.Shell([broken], {}, "software model")
    window._enter(0)
    window.compose()
    window.compose()
    assert broken.log == ["start", "stop"] and "[!] kit không trả lời" in footer_text(window)


def test_an_on_key_error_stops_the_scene_and_the_window_stays_usable(monkeypatch):
    broken, healthy = FailingScene("1", key_error=ValueError("lệnh sai")), FakeScene("2")
    window = run_keys(monkeypatch, [broken, healthy], ["x", "2", "q"])
    assert broken.log == ["start", "stop"] and healthy.log == ["start", "stop"] and window.closed


def test_the_scene_is_stopped_when_the_user_quits(monkeypatch):
    scene = FakeScene("1")
    run_keys(monkeypatch, [scene], ["a", "q"])
    assert scene.log == ["start", "stop"]


def test_the_window_is_destroyed_even_if_stop_raises_something_unexpected(monkeypatch):
    scene = FailingScene("1", stop=RuntimeError("boom"))
    window = FakeWindow(monkeypatch, [ord("q")])
    with pytest.raises(RuntimeError):
        shell.Shell([scene], {}, "software model").run()
    assert window.closed


def test_showcase_cli_starts_at_requested_scene_and_shows_link(monkeypatch):
    from host.cli import main

    ran = []

    def fake_run(self):
        ran.append((len(self.scenes), self._initial, self.scene.title, self._subtitle))

    monkeypatch.setattr(shell.Shell, "run", fake_run)
    assert main(["showcase", "camera", "--sim", "model"]) == 0
    assert main(["--advanced", "showcase", "--scene", "stresstest", "--link", "spi30", "--sim", "model"]) == 0
    assert ran == [
        (2, 0, "Camera gia đình", "uart12m · SIM (model)"),
        (2, 1, "Stresstest", "spi30 · SIM (model)"),
    ]
