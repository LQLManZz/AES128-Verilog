import struct

import pytest

from host import gcm_model, links, protocol, run_log
from host.showcase import metrics, scene_meter


def make():
    counters = metrics.Counters()
    return scene_meter.MeterScene(links.ModelChannel(), counters), counters


def test_a_reading_sealed_by_the_ip_reaches_the_head_end():
    scene, counters = make()
    assert scene.tick() == "Head-end nhận 0.25 kWh"
    assert scene.readings[-1][1] == pytest.approx(0.25) and counters.ip_messages >= 1


def test_a_tampered_reading_is_refused():
    scene, counters = make()
    assert scene.on_key("f") == "Kẻ tấn công sẽ sửa chỉ số kế tiếp"
    assert scene.tick() == "Head-end từ chối: chỉ số bị sửa"
    assert scene.readings == [] and counters.blocked == {"tamper_reading": 1}


def test_cut_and_restore_switch_the_power():
    scene, _ = make()
    assert scene.command(scene_meter.CUT) == "Đã cắt điện" and not scene.power_on
    assert scene.command(scene_meter.RESTORE) == "Đã đóng điện" and scene.power_on


def test_no_energy_is_counted_while_the_power_is_cut():
    scene, _ = make()
    scene.command(scene_meter.CUT)
    scene.tick()
    assert scene.kwh == 0


def test_a_replayed_cut_is_refused_after_the_power_is_back():
    scene, counters = make()
    scene.on_key("c")
    scene.on_key("d")
    assert scene.on_key("r") == "IP xác thực đúng nhưng bộ đếm cũ: bỏ lệnh phát lại"
    assert scene.power_on and counters.blocked == {"replay_command": 1}


def test_replay_without_a_captured_cut_is_explained():
    scene, _ = make()
    assert scene.on_key("r") == "Chưa bắt được lệnh cắt điện nào để phát lại"


def test_commands_are_verified_by_the_ip(monkeypatch):
    decrypts = []
    real = gcm_model.simulate

    def recording(packets):
        decrypts.extend(cmd for cmd, _ in packets if cmd == protocol.CMD_START_DECRYPT)
        return real(packets)

    monkeypatch.setattr(gcm_model, "simulate", recording)
    scene, _ = make()
    scene.command(scene_meter.CUT)
    assert len(decrypts) == 1


def test_compose_ticks_on_the_clock():
    moment = [0.0]
    scene = scene_meter.MeterScene(links.ModelChannel(), metrics.Counters(), clock=lambda: moment[0])
    scene.start()
    scene.compose()
    moment[0] = 1.0
    assert scene.compose().ndim == 3 and len(scene.readings) == 1
    scene.stop()


def test_the_screen_is_as_wide_as_the_shell_and_redraws_after_a_change():
    scene, _ = make()
    first = scene.compose()
    assert first.shape[1] == 1472 and first.shape[2] == 3
    scene.on_key("c")
    assert (scene.compose() != first).any()


def test_every_reading_gets_a_fresh_iv_and_the_ip_counts_each_message():
    scene, counters = make()
    for _ in range(3):
        scene.tick()
    scene.command(scene_meter.CUT)
    assert counters.duplicate_ivs == 0 and counters.ip_messages == 4
    assert [counter for counter, _ in scene.readings] == [1, 2, 3]


def test_a_forged_cut_is_refused_by_the_ip():
    scene, counters = make()
    assert scene.on_key("i") == "IP từ chối lệnh giả"
    assert scene.power_on and counters.blocked == {"forge_command": 1}
    assert scene.on_key("c") == "Đã cắt điện" and not scene.power_on


def test_a_forged_tag_the_ip_accepts_is_a_warning_not_a_block(monkeypatch):
    scene, counters = make()
    accepted = struct.pack(">BI", scene_meter.CUT, 0)
    monkeypatch.setattr(scene_meter.frame, "open_ip", lambda channel, key, sealed: accepted)
    assert scene.on_key("i") == "CẢNH BÁO: IP chấp nhận tag ngẫu nhiên"
    assert scene.power_on and counters.blocked == {}


def test_only_messages_both_ends_handled_count_as_checked_and_they_all_match():
    scene, counters = make()
    scene.tick()
    scene.on_key("f")
    scene.tick()  # Tampered on purpose: not a check of the IP against the library
    scene.on_key("c")
    scene.on_key("d")
    scene.on_key("r")  # A genuine CUT, sealed by the library: the IP verifies it
    scene.on_key("i")  # Made up without the key: no check
    assert counters.ip_messages == 6
    assert (counters.checked, counters.matched) == (4, 4)


def test_readings_commands_and_attacks_go_to_the_run_log(tmp_path):
    scene, _ = make()
    run_log.start(tmp_path, "showcase", "uart12m")
    try:
        scene.tick()
        scene.on_key("f")
        scene.tick()
        scene.on_key("c")
        scene.on_key("r")
        scene.on_key("i")
    finally:
        run_log.finish()
    text = next(tmp_path.glob("*.log")).read_text(encoding="utf-8")
    iv = (scene_meter.frame.METER + (1).to_bytes(4, "big")).hex()
    assert f"chỉ số #1 IV {iv}: head-end nhận 0,25 kWh" in text
    assert "chỉ số #2 IV" in text and "head-end từ chối (bị sửa)" in text
    assert "lệnh CẮT #1 IV" in text and "IP xác thực, công tơ thực hiện" in text
    assert "phát lại lệnh #1 IV" in text and "công tơ từ chối (bộ đếm cũ)" in text
    assert "lệnh giả #2 IV" in text and "IP từ chối (tag sai)" in text


def test_the_energy_is_labelled_simulated_and_the_head_end_runs_on_the_pc(monkeypatch):
    scene, _ = make()
    texts = []
    original = scene_meter.ImageDraw.ImageDraw.text

    def record(self, position, text, *args, **kwargs):
        texts.append(text)
        return original(self, position, text, *args, **kwargs)

    monkeypatch.setattr(scene_meter.ImageDraw.ImageDraw, "text", record)
    scene.compose()
    assert "Điện tiêu thụ [giả lập]" in texts
    assert any(text.startswith("5 chỉ số cuối, mở bằng thư viện chuẩn [PC]") for text in texts)
