import time

import pytest

cv2 = pytest.importorskip("cv2")
import numpy as np  # noqa: E402

from host import gcm_model, links, protocol  # noqa: E402
from host.showcase import metrics, scene_camera  # noqa: E402

SIZE = (64, 48)


@pytest.fixture
def video(tmp_path):
    path = tmp_path / "clip.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, SIZE)
    for index in range(6):
        writer.write(np.full((SIZE[1], SIZE[0], 3), index * 40, dtype=np.uint8))
    writer.release()
    return path


def make_scene(video, counters=None, replay_after_s=0.0):
    return scene_camera.CameraScene(str(video), 0, SIZE, links.ModelChannel(), counters or metrics.Counters(),
                                    codec="jpeg", replay_after_s=replay_after_s)


def wait_until(condition, seconds=10.0):
    deadline = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.05)


def test_scene_runs_from_a_video_file(video):
    scene = make_scene(video)
    scene.start()
    try:
        assert not scene.encrypted and scene.compose().ndim == 3
        assert scene.on_key("e") == "E2EE bật: đám mây chỉ thấy ciphertext"
        wait_until(lambda: scene.stats.frames >= 2)
        assert scene.compose().ndim == 3
    finally:
        scene.stop()


def test_attack_keys_need_e2ee(video):
    scene = make_scene(video)
    scene.start()
    try:
        assert scene.on_key("f") == "Bật E2EE trước (phím E)"
    finally:
        scene.stop()


def test_attacks_are_blocked_and_counted(video):
    counters = metrics.Counters()
    scene = make_scene(video, counters)
    scene.start()
    try:
        scene.on_key("e")
        wait_until(lambda: scene.stats.frames >= 2)
        assert [scene.on_key(key) for key in "fri"] == [
            "Đã gửi: lật 1 bit", "Đã gửi: phát lại khung cũ", "Đã gửi: khung giả"]
        wait_until(lambda: counters.total_blocked >= 3)
        assert counters.blocked == {"flip": 1, "replay": 1, "inject": 1}
        assert counters.standard_matches > 0 and counters.duplicate_ivs == 0
    finally:
        scene.stop()


def test_replay_before_any_old_frame_is_explained(video):
    scene = make_scene(video, replay_after_s=3600)
    scene.start()
    try:
        scene.on_key("e")
        assert scene.on_key("r") == "Chưa có khung cũ để phát lại"
    finally:
        scene.stop()


def test_ivs_keep_rising_after_turning_e2ee_off_and_on(video, monkeypatch):
    sent = []
    real = gcm_model.simulate

    def recording(packets):
        if any(cmd == protocol.CMD_START_ENCRYPT for cmd, _ in packets):
            sent.extend(payload for cmd, payload in packets if cmd == protocol.CMD_LOAD_IV)
        return real(packets)

    monkeypatch.setattr(gcm_model, "simulate", recording)
    scene = make_scene(video)
    scene.start()
    try:
        scene.on_key("e")
        wait_until(lambda: len(sent) >= 2)
        scene.on_key("e")
        before = len(sent)
        scene.on_key("e")
        wait_until(lambda: len(sent) >= before + 2)
    finally:
        scene.stop()
    counters = [int.from_bytes(iv[8:], "big") for iv in sent]
    assert counters == sorted(counters) and len(set(sent)) == len(sent)
