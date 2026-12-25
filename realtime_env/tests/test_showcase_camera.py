import time

import pytest

cv2 = pytest.importorskip("cv2")
import numpy as np  # noqa: E402

from host import gcm_model, links, protocol, run_log  # noqa: E402
from host.showcase import metrics, scene_camera, scene_firmware, scene_meter  # noqa: E402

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
        assert counters.matched == counters.checked > 0 and counters.duplicate_ivs == 0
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


def test_one_set_of_counters_for_all_scenes_keeps_every_checked_message_matched(video):
    counters = metrics.Counters()
    scene = make_scene(video, counters)
    scene.start()
    try:
        scene.on_key("e")
        wait_until(lambda: scene.stats.frames >= 2)
        scene.on_key("f")
        wait_until(lambda: counters.total_blocked >= 1)
    finally:
        scene.stop()
    meter = scene_meter.MeterScene(links.ModelChannel(), counters)
    meter.tick()
    meter.on_key("f")
    meter.tick()
    meter.on_key("c")
    meter.on_key("r")
    meter.on_key("i")
    firmware = scene_firmware.FirmwareScene(links.ModelChannel(), counters, image_bytes=2400)
    for key in "furi":
        firmware.on_key(key)
    assert counters.checked > 0 and counters.matched == counters.checked
    assert counters.ip_messages > counters.checked  # Decrypts and attacked messages are not checks


def test_the_ip_decrypts_are_counted_as_well(video):
    counters = metrics.Counters()
    scene = make_scene(video, counters)
    scene.start()
    try:
        scene.on_key("e")
        wait_until(lambda: scene.stats.frames >= 2)
    finally:
        scene.stop()
    assert counters.ip_messages == 2 * counters.checked  # Each message: encrypted, then decrypted, by the IP


def test_projector_palette_tokens_in_camera_view():
    from host import camera_view
    assert camera_view._BACKGROUND == (13, 9, 7)      # #07090D BGR
    assert camera_view._CARD == (32, 21, 16)          # #101520 BGR
    assert camera_view._SURFACE == (51, 34, 26)       # #1A2233 BGR
    assert camera_view._DIVIDER == (85, 65, 51)       # #334155 BGR
    assert camera_view._TEXT == (255, 255, 255)       # #FFFFFF BGR
    assert camera_view._MUTED == (225, 213, 203)      # #CBD5E1 BGR
    assert camera_view._BAD == (82, 82, 255)          # #FF5252 BGR


def test_camera_scene_labels_hints_and_soc_strip(video):
    counters = metrics.Counters()
    counters.checked = counters.matched = 100
    scene = scene_camera.CameraScene(str(video), 0, SIZE, links.ModelChannel(), counters, link="soc")
    scene._origin = "[kit]"
    assert scene_camera._LABELS == ("Camera", "Đám mây", "Sau giải mã")
    assert scene.hints == "E: E2EE · F: Lật bit · R: Phát lại · I: Giả · 1-2: Cảnh · Q: Thoát"
    text = scene._numbers()
    assert "SoC LAN · Key: TRNG" in text
    assert "Chặn: 0" in text
    assert "Tag GCM: 100/100 (100%)" in text
    assert "Link " not in text


def test_camera_scene_non_soc_strip_shows_link_without_trng(video):
    counters = metrics.Counters()
    counters.checked = 1000
    counters.matched = 999
    scene = scene_camera.CameraScene(str(video), 0, SIZE, links.ModelChannel(), counters, link="uart12m")
    text = scene._numbers()
    assert "SIM" in text and "Key: TRNG" not in text
    assert "Tag GCM: 999/1000 (99%)" in text


def test_attack_verdicts_go_to_the_run_log(video, tmp_path):
    counters = metrics.Counters()
    scene = make_scene(video, counters)
    run_log.start(tmp_path, "showcase", "uart12m")
    scene.start()
    try:
        scene.on_key("e")
        wait_until(lambda: scene.stats.frames >= 2)
        for key in "fri":
            scene.on_key(key)
        wait_until(lambda: counters.total_blocked >= 3)
    finally:
        scene.stop()
        run_log.finish()
    text = next(tmp_path.glob("*.log")).read_text(encoding="utf-8")
    assert "Lật 1 bit: TAG FAIL (IP từ chối)" in text and "Khung giả: TAG FAIL (IP từ chối)" in text
    assert "Phát lại khung cũ: BỊ CHẶN (tag đúng, bộ đếm cũ)" in text and "đã dùng, bỏ khung" in text


def test_attacks_from_the_relay_machine_are_blocked(video):
    from host.showcase import relay
    server = relay.RelayServer(relay.Relay(lambda line: None, clock=lambda: 0.0), "127.0.0.1", 0)
    wire = relay.RelayWire("127.0.0.1", server.port)
    counters = metrics.Counters()
    scene = scene_camera.CameraScene(str(video), 0, SIZE, links.ModelChannel(), counters, codec="jpeg", wire=wire)
    scene.start()
    try:
        scene.on_key("e")
        wait_until(lambda: scene.stats.frames >= 2)
        for attack, kind in (("flip", "net_modified"), ("drop", "net_dropped"), ("inject", "net_forged"),
                             ("replay", "net_replay")):
            server.relay.request(attack, "camera")
            wait_until(lambda: counters.blocked.get(kind, 0) >= 1)
        assert set(counters.blocked) == {"net_modified", "net_dropped", "net_forged", "net_replay"}
        assert f"máy giữa {sum(counters.blocked.values())}" in scene._numbers()  # The strip shows them too
        assert counters.matched == counters.checked > 0 and counters.duplicate_ivs == 0
        wait_until(lambda: scene.stats.frames >= scene.stats.failed + 4)  # Genuine frames still show after the attacks
    finally:
        scene.stop()
        wire.close()
        server.close()


def test_soc_link_camera_uses_16k_lan_chunks_and_blocks_attacks(video):
    counters = metrics.Counters()
    scene = scene_camera.CameraScene(str(video), 0, SIZE, links.ModelChannel(), counters, codec="jpeg",
                                     replay_after_s=0.0, link="soc")
    scene.start()
    try:
        scene.on_key("e")
        wait_until(lambda: scene.stats.frames >= 4)
        # 16 KiB chunks mean each JPEG frame is only 1-3 GCM messages instead of dozens of 240 B chunks
        assert counters.checked <= scene.stats.frames * 3
        assert counters.matched == counters.checked > 0
        for key in "fri":
            scene.on_key(key)
        wait_until(lambda: counters.total_blocked >= 3)
        assert counters.blocked["flip"] >= 1 and counters.blocked["replay"] >= 1 and counters.blocked["inject"] >= 1
    finally:
        scene.stop()


def test_full_hd_16_9_panel_matches_shell_width_and_zero_preroll_on_soc(video):
    from host.camera_view import panel_size
    from host.showcase import shell

    assert panel_size((640, 480)) == (480, 360)
    assert panel_size((1920, 1080)) == (624, 351)
    counters = metrics.Counters()
    scene = scene_camera.CameraScene(str(video), 0, (1920, 1080), links.ModelChannel(), counters,
                                     codec="jpeg", link="soc")
    scene.start()
    try:
        plain = scene.compose()
        assert plain.shape[1] == 3 * 624 + 4 * 8  # 1904 px native full-width on 1920x1080
        scene.on_key("e")
        assert scene._stream.preroll == 0
        assert scene._view._playback._period == 0.0
        wait_until(lambda: scene.stats.frames >= 2)
        enc = scene.compose()
        assert enc.shape == plain.shape
    finally:
        scene.stop()
