import struct

import pytest

from host import gcm_model, links, protocol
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
