import os
import time

import pytest

cv2 = pytest.importorskip("cv2")
import numpy as np  # noqa: E402

from host import run_log  # noqa: E402
from host.showcase import race_viewer, scene_race  # noqa: E402
from tests.test_race_client import mock_race_server  # noqa: E402


def test_zoom_state_clamps_zoom_and_pan_within_bounds():
    z = race_viewer.ZoomState()
    z.zoom_at(0.1, 0.5, 0.5)
    assert z.zoom == 1.0
    z.zoom_at(50.0, 0.2, 0.8)
    assert z.zoom == 16.0
    z.pan(5.0, -5.0)
    x0, y0, x1, y1 = z.crop_rect(1000, 800)
    assert 0 <= x0 < x1 <= 1000 and 0 <= y0 < y1 <= 800
    z.reset()
    assert (z.zoom, z.cx, z.cy) == (1.0, 0.5, 0.5)


def test_zoom_at_preserves_anchor_point_under_cursor():
    z = race_viewer.ZoomState()
    rx, ry = 0.25, 0.75
    old_wx = z.cx + (rx - 0.5) / z.zoom
    old_wy = z.cy + (ry - 0.5) / z.zoom
    z.zoom_at(2.0, rx, ry)
    new_wx = z.cx + (rx - 0.5) / z.zoom
    new_wy = z.cy + (ry - 0.5) / z.zoom
    assert new_wx == pytest.approx(old_wx, abs=1e-6)
    assert new_wy == pytest.approx(old_wy, abs=1e-6)


def test_compose_popup_renders_three_synced_panels_without_sha256():
    img = np.full((300, 400, 3), (80, 180, 220), dtype=np.uint8)
    cipher = race_viewer.cipher_bytes_to_bgr(os.urandom(128 * 1024), (300, 400))
    status_line = race_viewer.popup_status_text(4038, 4038, 0, 2.5)
    assert "Tag GCM: 4038/4038 (100%)" in status_line
    assert "Giải mã khớp gốc (0 lỗi)" in status_line
    assert "SHA" not in status_line
    frame = race_viewer.compose_popup(img, cipher, img, race_viewer.ZoomState(2.5, 0.4, 0.6),
                                      4038, 4038, 0, "Van Gogh")
    assert frame.ndim == 3 and frame.shape[2] == 3 and frame.shape[1] >= 1200


def test_compose_popup_flags_tag_or_byte_errors():
    status = race_viewer.popup_status_text(4037, 4038, 12, 1.0)
    assert "4037/4038" in status and "12" in status and "0 lỗi" not in status


def test_race_scene_sim_mode_shows_guard_card_and_blocks_run():
    scene = scene_race.RaceScene("169.254.36.90", sim="model")
    scene.start()
    try:
        img = scene.compose()
        assert img.shape == (504, 1472, 3)
        msg = scene.on_key(" ")
        assert "LAN 1 Gbps" in (msg or "")
    finally:
        scene.stop()


def test_race_scene_key_v_before_finish_returns_short_hint():
    scene = scene_race.RaceScene("127.0.0.1", race_port=59999, sim=None)
    scene.start()
    try:
        msg = scene.on_key("v") or ""
        assert "Chưa có" in msg
    finally:
        scene.stop()


def test_race_scene_size_keys_switch_64_128_256_when_idle():
    scene = scene_race.RaceScene("127.0.0.1", race_port=59999, sim=None)
    assert scene.size_mib == 256
    scene.on_key("s")
    assert scene.size_mib == 64
    scene.on_key("m")
    assert scene.size_mib == 128
    scene.on_key("l")
    assert scene.size_mib == 256


def test_race_scene_unreachable_server_reports_error_without_crashing(tmp_path):
    p = tmp_path / "tiny.bin"
    p.write_bytes(os.urandom(65536))
    scene = scene_race.RaceScene("127.0.0.1", race_port=1, sim=None, race_file=p)
    scene.start()
    try:
        scene.on_key(" ")
        deadline = time.monotonic() + 5.0
        while scene.is_running and time.monotonic() < deadline:
            time.sleep(0.05)
        assert not scene.is_running
        assert "127.0.0.1:1" in scene.last_error
        assert scene.compose().shape == (504, 1472, 3)
    finally:
        scene.stop()


def test_race_scene_runs_two_stages_end_to_end_and_logs_results(tmp_path, monkeypatch):
    p = tmp_path / "img.png"
    cv2.imwrite(str(p), np.full((64, 64, 3), (40, 180, 220), dtype=np.uint8))
    run_log.start(tmp_path, "showcase", "soc")
    opened = []
    monkeypatch.setattr(race_viewer, "show_popup", lambda *args, **kwargs: opened.append(args))
    with mock_race_server() as port:
        scene = scene_race.RaceScene("127.0.0.1", race_port=port, sim=None, race_file=p)
        scene.start()
        try:
            scene.on_key(" ")
            deadline = time.monotonic() + 5.0
            while scene.is_running and time.monotonic() < deadline:
                time.sleep(0.05)
            assert not scene.is_running and not scene.last_error
            assert scene.results[0] is not None and scene.results[1] is not None
            assert scene.results[1].tag_pass == scene.results[1].total_chunks
            assert scene.results[1].byte_errors == 0
            assert scene.compose().shape == (504, 1472, 3)
            scene.on_key("v")
            assert len(opened) == 1
        finally:
            scene.stop()
            run_log.finish()
    log_text = next(tmp_path.glob("*.log")).read_text(encoding="utf-8")
    assert "EVENT   race" in log_text


def test_gcm_pct_never_rounds_up_to_100_on_partial_pass():
    status = race_viewer.popup_status_text(4037, 4038, 0, 1.0)
    assert "(99%)" in status and "(100%)" not in status
    assert scene_race._fmt_ms(0.21) == "0,21 ms"
    assert scene_race._fmt_ms(13.8) == "13,8 ms"


def test_race_scene_start_does_not_clear_previous_run_stop_event(tmp_path):
    p = tmp_path / "slow.bin"
    p.write_bytes(os.urandom(65536 * 6))
    with mock_race_server(delay_s=0.05) as port:
        scene = scene_race.RaceScene("127.0.0.1", race_port=port, sim=None, race_file=p)
        scene.start()
        scene.on_key(" ")
        first_ev = scene._stop_event
        scene.stop()
        scene.start()
        assert first_ev.is_set()
        assert scene._stop_event is not first_ev
        scene.stop()


def test_race_scene_flags_failure_on_tag_or_byte_mismatch(tmp_path):
    p = tmp_path / "tamper.bin"
    p.write_bytes(os.urandom(65536 * 2))
    with mock_race_server(corrupt_seq=0) as port:
        scene = scene_race.RaceScene("127.0.0.1", race_port=port, sim=None, race_file=p)
        scene.start()
        try:
            scene.on_key(" ")
            deadline = time.monotonic() + 5.0
            while scene.is_running and time.monotonic() < deadline:
                time.sleep(0.05)
            assert scene.results[1] is not None and scene.results[1].tag_fail == 1
            assert scene.has_verification_failure() is True
            assert scene.compose().shape == (504, 1472, 3)
        finally:
            scene.stop()


def test_race_scene_key_d_toggles_oneway_mode_and_runs_end_to_end(tmp_path):
    p = tmp_path / "ow.bin"
    p.write_bytes(os.urandom(65536 * 2))
    run_log.start(tmp_path, "showcase", "soc")
    with mock_race_server() as port:
        scene = scene_race.RaceScene("127.0.0.1", race_port=port, sim=None, race_file=p)
        scene.start()
        try:
            assert scene.oneway is False
            msg = scene.on_key("d") or ""
            assert scene.oneway is True and "1 chiều" in msg
            scene.on_key(" ")
            deadline = time.monotonic() + 5.0
            while scene.is_running and time.monotonic() < deadline:
                time.sleep(0.05)
            assert not scene.is_running and not scene.last_error
            assert scene.results[0] is not None and scene.results[1] is not None
            assert scene.results[0].oneway is True and scene.results[1].oneway is True
            assert scene.results[1].tag_pass == 2 and scene.results[1].tag_fail == 0
            assert scene.compose().shape == (504, 1472, 3)
            assert "1 chiều" in (scene.on_key("v") or "")
            assert "2 chiều" in (scene.on_key("d") or "") and scene.oneway is False
        finally:
            scene.stop()
            run_log.finish()
    log_text = next(tmp_path.glob("*.log")).read_text(encoding="utf-8")
    assert "Mbps 1ch" in log_text
