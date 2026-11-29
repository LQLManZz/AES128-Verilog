import numpy as np
import pytest

from host import links, run_log
from host.showcase import frame, metrics, scene_storage
from host.showcase.shell import SCENE_HEIGHT, WIDTH


@pytest.fixture
def scene(tmp_path):
    made = scene_storage.StorageScene(links.ModelChannel(), metrics.Counters(), folder=tmp_path / "sdcard")
    for _ in range(3):
        for _ in range(2):
            made.grab()
        made.close_segment()
    return made


def test_records_round_trip_through_a_file():
    header = frame.Header(frame.RECORDER, 7, 20, frame.KIND_SEGMENT)
    sealed = frame.seal_soft(bytes(16), header, b"x" * 20, frame.SegmentInfo(1, 0, 1, 5).pack())
    again, = frame.read_records(sealed.to_bytes(), 16)
    assert again == sealed
    with pytest.raises(ValueError):
        frame.read_records(sealed.to_bytes()[:-1], 16)


def test_seal_ip_many_matches_the_standard_library():
    key = bytes(range(16))
    items = [(frame.Header(frame.RECORDER, n, 17, frame.KIND_SEGMENT), bytes([n]) * 17, b"") for n in (1, 2)]
    sealed = frame.seal_ip_many(links.ModelChannel(), key, items)
    assert [frame.open_soft(key, s) for s in sealed] == [payload for _, payload, _ in items]


def test_frames_pack_and_unpack():
    assert scene_storage.unpack_frames(scene_storage.pack_frames([b"ab", b"", b"cde"])) == [b"ab", b"", b"cde"]


def test_a_clean_card_plays_back(scene):
    verdicts = scene.play()
    assert [v.segment for v in verdicts] == [1, 2, 3] and all(v.ok for v in verdicts)
    assert [p.name for p in scene.files()] == ["seg_000001.bin", "seg_000002.bin", "seg_000003.bin"]
    assert scene._counters.matched == scene._counters.checked > 0
    assert scene._counters.duplicate_ivs == 0


@pytest.mark.parametrize("key, kind, words", [
    ("f", "sd_modified", "TAG FAIL"), ("d", "sd_deleted", "thiếu đoạn"),
    ("r", "sd_reordered", "đổi chỗ"), ("i", "sd_fake", "TAG FAIL")])
def test_every_attack_is_caught_and_counted(scene, key, kind, words):
    reply = scene.on_key(key)
    assert "bị phát hiện" in reply
    assert any(words in v.text for v in scene.verdicts if not v.ok)
    assert scene._counters.blocked_snapshot() == {kind: 1}


def test_deleting_the_first_or_last_segment_shows(scene):
    scene.files()[0].unlink()
    assert not scene.play()[0].ok
    scene.on_key("n")
    for _ in range(2):
        scene.grab()
        scene.close_segment()
    scene.files()[-1].unlink()
    assert any("thiếu đoạn cuối" in v.text for v in scene.play())


def test_attacks_need_three_segments(tmp_path):
    empty = scene_storage.StorageScene(links.ModelChannel(), metrics.Counters(), folder=tmp_path)
    assert "ít nhất 3 đoạn" in empty.on_key("f")


def test_new_card_keeps_the_iv_counter_rising(scene):
    scene.on_key("n")
    assert scene.files() == []
    scene.grab()
    scene.close_segment()
    assert scene._counters.duplicate_ivs == 0 and scene.play()[0].segment == 4


def test_steal_counts_and_draws(scene):
    assert "máy khác" in scene.on_key("s")
    assert scene._counters.blocked_snapshot() == {"sd_stolen": 1}
    assert scene.compose().shape == (SCENE_HEIGHT, WIDTH, 3)


def test_runs_with_its_thread(tmp_path):
    live = scene_storage.StorageScene(links.ModelChannel(), metrics.Counters(), folder=tmp_path, period_s=0.01)
    live.start()
    try:
        import time
        deadline = time.monotonic() + 5
        while not live.files() and time.monotonic() < deadline:
            time.sleep(0.02)
    finally:
        live.stop()
    assert live.files()
    assert isinstance(live.compose(), np.ndarray)


def test_segments_and_attacks_reach_the_log(tmp_path, scene):
    log = run_log.start(tmp_path / "logs", "showcase", "test")
    try:
        scene.grab()
        scene.close_segment()
        scene.on_key("f")
    finally:
        run_log.finish()
    text = log.path.read_text(encoding="utf-8")
    assert "ghi đoạn 4:" in text and "MB/s trên dây" in text and "tx " in text and "chunk" in text
    assert "sd_modified" in text and "IP mở" in text


def test_flip_always_lands_in_ciphertext_and_fake_works_after_it(scene):
    assert "bị phát hiện" in scene.on_key("f")
    assert "bị phát hiện" in scene.on_key("i")
    assert scene._counters.blocked_snapshot() == {"sd_modified": 1, "sd_fake": 1}


def test_loop_recording_keeps_the_newest_segments(scene):
    for _ in range(scene_storage.MAX_SEGMENTS):
        scene.grab()
        scene.close_segment()
    verdicts = scene.play()
    assert len(scene.files()) == scene_storage.MAX_SEGMENTS and all(v.ok for v in verdicts)
    assert verdicts[0].segment == 4  # Segments 1..9 written, the newest 6 kept


def test_new_card_has_a_new_key(scene):
    old = scene.files()[0].read_bytes()
    scene.on_key("n")
    (scene.folder / "seg_000004.bin").write_bytes(old)
    assert "TAG FAIL" in scene.play()[0].text


def test_a_link_error_reaches_the_shell_through_compose(scene):
    scene._failure = TimeoutError("UART")
    with pytest.raises(TimeoutError):
        scene.compose()
