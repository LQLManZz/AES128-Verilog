import time
import wave

import numpy as np
import pytest

from host import links, run_log
from host.showcase import metrics, scene_call
from host.showcase.shell import SCENE_HEIGHT, WIDTH


@pytest.fixture
def scene():
    return scene_call.CallScene(links.ModelChannel(), metrics.Counters(), speaker=False)


def test_mulaw_round_trip_stays_close():
    pcm = np.linspace(-30000, 30000, 2001).astype(np.int16)
    back = scene_call.mulaw_decode(scene_call.mulaw_encode(pcm))
    assert len(scene_call.mulaw_encode(pcm)) == len(pcm)
    assert np.all(np.abs(back.astype(int) - pcm) <= np.abs(pcm.astype(int)) // 16 + 8)


def test_mulaw_matches_known_g711_codes():
    assert scene_call.mulaw_encode(np.array([0, -1, 32767, -32768], dtype=np.int16)) == bytes([0xFF, 0x7F, 0x80, 0x00])


def test_load_wav_resamples_to_mono_8k(tmp_path):
    path = tmp_path / "clip.wav"
    with wave.open(str(path), "wb") as clip:
        clip.setnchannels(2)
        clip.setsampwidth(2)
        clip.setframerate(16000)
        clip.writeframes(np.full(3200 * 2, 1000, dtype=np.int16).tobytes())
    audio = scene_call.load_wav(path)
    assert len(audio) == 1600 and np.all(audio[2:-2] == 1000)  # The low-pass softens only the edges


def test_a_clean_batch_is_heard_and_matches_the_library(scene):
    result = scene.step()
    assert (result.sent, result.heard, result.muted, result.blocked) == (4, 4, 0, 0)
    assert scene._counters.matched == scene._counters.checked == 4
    assert scene._counters.duplicate_ivs == 0


def test_flip_mutes_one_frame(scene):
    scene.on_key("f")
    result = scene.step()
    assert (result.heard, result.muted) == (3, 1)
    assert scene._counters.blocked_snapshot() == {"voice_flip": 1}
    assert scene._counters.checked == 3


def test_replay_needs_history_then_is_blocked_by_the_counter(scene):
    assert "Chưa đủ" in scene.on_key("r")
    for _ in range(30):
        scene.step()
    scene.on_key("r")
    result = scene.step()
    assert (result.heard, result.blocked) == (4, 1)
    assert scene._counters.blocked_snapshot() == {"voice_replay": 1}


def test_fake_frame_is_refused_by_the_ip(scene):
    scene.on_key("i")
    result = scene.step()
    assert (result.heard, result.blocked) == (4, 1)
    assert scene._counters.blocked_snapshot() == {"voice_fake": 1}


def test_draws_and_runs_live(scene):
    scene.start()
    try:
        time.sleep(0.4)
        assert scene.compose().shape == (SCENE_HEIGHT, WIDTH, 3)
    finally:
        scene.stop()
    assert scene._totals.sent >= 4


def test_stat_lines_reach_the_log(tmp_path, scene):
    log = run_log.start(tmp_path / "logs", "showcase", "test")
    try:
        scene.on_key("f")
        scene.step()
        scene._log_second()
        scene._log_second()  # A second with no frame still gets a line
    finally:
        run_log.finish()
    text = log.path.read_text(encoding="utf-8")
    assert "STAT    call" in text and "link p95" in text and "câm 1" in text
    assert "voice_flip" in text and "0 khung trong giây vừa qua" in text


def test_a_link_error_reaches_the_shell_through_compose(scene):
    scene._failure = TimeoutError("UART")
    with pytest.raises(TimeoutError):
        scene.compose()
    assert scene.compose().shape == (SCENE_HEIGHT, WIDTH, 3)


def test_a_bad_wav_is_a_value_error(tmp_path):
    path = tmp_path / "bad.wav"
    path.write_bytes(b"not a wav")
    with pytest.raises(ValueError):
        scene_call.load_wav(path)


def test_showcase_builds_the_storage_and_call_scenes_with_a_wav(monkeypatch, tmp_path):
    from host.cli import main
    from host.showcase import scene_storage, shell
    path = tmp_path / "voice.wav"
    with wave.open(str(path), "wb") as clip:
        clip.setnchannels(1)
        clip.setsampwidth(2)
        clip.setframerate(8000)
        clip.writeframes(np.zeros(800, dtype=np.int16).tobytes())
    ran = []
    monkeypatch.setattr(shell.Shell, "run", lambda self: ran.append(self))
    assert main(["showcase", "--sim", "model", "--advanced", "--audio", str(path)]) == 0
    storage, call = ran[0].scenes[3], ran[0].scenes[4]
    assert isinstance(storage, scene_storage.StorageScene) and isinstance(call, scene_call.CallScene)
    assert call._audio_name == "file WAV"
