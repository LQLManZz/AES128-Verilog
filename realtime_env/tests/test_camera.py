"""Runs the camera loop on a short video file against the software model."""

import dataclasses
import time

import pytest

cv2 = pytest.importorskip("cv2")
import numpy as np  # noqa: E402

from host import camera, framing, gcm_model, links  # noqa: E402
from host.cli import main  # noqa: E402

KEY = bytes(range(32))
IV = bytes(range(12))
AAD = bytes(16)
SIZE = (64, 48)


@pytest.fixture
def video(tmp_path):
    path = tmp_path / "clip.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, SIZE)
    assert writer.isOpened()
    for index in range(6):
        writer.write(np.full((SIZE[1], SIZE[0], 3), index * 40, dtype=np.uint8))
    writer.release()
    return path


def run(video, *options):
    return main(["--advanced", "camera", "--link", "fx2", "--sim", "model", "--key", KEY.hex(), "--iv", IV.hex(),
                 "--aad", AAD.hex(), "--source", str(video), "--size", "64x48", "--no-window", *options])


def test_default_decrypts_on_the_pc(video, capsys):
    assert run(video) == 0
    text = capsys.readouterr().out
    assert "6 khung, 0 khung lỗi tag" in text and "Software model mã hoá, PC giải mã" in text


def test_fpga_decrypt_goes_through_the_link_twice(video, capsys, monkeypatch):
    exchanges = []
    real = gcm_model.simulate

    def counted(packets):
        exchanges.append(packets)
        return real(packets)

    monkeypatch.setattr(gcm_model, "simulate", counted)
    assert run(video, "--fpga-decrypt") == 0
    assert len(exchanges) == 12
    assert "Software model mã hoá, Software model giải mã" in capsys.readouterr().out


def test_frames_limit_stops_early(video, capsys):
    assert run(video, "--frames", "2") == 0
    assert "2 khung," in capsys.readouterr().out


def test_ivs_never_repeat_across_frames(video, monkeypatch):
    seen = []
    real = gcm_model.simulate

    def recording(packets):
        seen.extend(payload for cmd, payload in packets if cmd == 0x02)
        return real(packets)

    monkeypatch.setattr(gcm_model, "simulate", recording)
    assert run(video) == 0
    assert len(seen) == len(set(seen)) > 6


def test_missing_video_is_reported(tmp_path, capsys):
    assert run(tmp_path / "none.avi") == 1
    assert "Cannot open" in capsys.readouterr().out


def test_tag_that_does_not_match_is_refused():
    packets = framing.build_tx(bytes(100), KEY, IV)
    key, messages = framing.split_tx(packets)
    replies = framing.split_rx(gcm_model.simulate(packets))
    assert camera.decrypt_on_pc(key, messages, replies) == [bytes(112)]  # 100 bytes, padded
    with pytest.raises(framing.TagMismatch):
        camera.decrypt_on_pc(key, messages, [replies[0]._replace(tag=bytes(16))])


def test_compress_gives_a_jpeg():
    frame = np.zeros((48, 64, 3), dtype=np.uint8)
    assert camera.compress(frame, (32, 24), 50)[:2] == b"\xff\xd8"


def process(video, fpga_decrypt=False, tamper_every=0):
    class Args:
        size, quality, frames, buffer_frames = SIZE, 50, 0, 0

    class Secrets:
        key, iv, aad = KEY, IV, AAD

    Args.fpga_decrypt, Args.tamper_every = fpga_decrypt, tamper_every
    results = []
    stats = camera.Stats()
    source = camera.open_source(str(video), 0)
    camera.process_frames(Args, Secrets, links.ModelChannel(), source, stats, results.append)
    source.close()
    return results, stats


def test_decrypt_on_the_fpga_counts_both_trips(video):
    assert process(video, fpga_decrypt=True)[1].wire_bytes > 1.5 * process(video)[1].wire_bytes


def test_tamper_every_fails_only_those_frames(video, capsys):
    assert run(video, "--tamper-every", "3") == 1
    assert "6 khung, 2 khung lỗi tag" in capsys.readouterr().out


def test_tamper_every_also_fails_in_the_ip(video, capsys):
    assert run(video, "--tamper-every", "3", "--fpga-decrypt") == 1
    assert "6 khung, 2 khung lỗi tag" in capsys.readouterr().out


def test_failed_frame_publishes_no_plaintext(video):
    results = process(video, tamper_every=2)[0]
    assert [result.plain is None for result in results] == [False, True] * 3
    assert all(result.cipher for result in results)
    assert results[0].plain[:2] == b"\xff\xd8"


def test_emu_runs_the_camera_on_the_link_schedule(video, capsys):
    assert main(["--advanced", "camera", "--link", "uart12m", "--sim", "emu", "--key", KEY.hex(), "--iv", IV.hex(),
                 "--source", str(video), "--size", "64x48", "--no-window"]) == 0
    text = capsys.readouterr().out
    assert "giả lập theo số đo, không phải phần cứng" in text and "6 khung, 0 khung lỗi tag" in text


def test_realtime_needs_a_video(capsys):
    assert main(["--advanced", "camera", "--link", "fx2", "--sim", "emu", "--key", KEY.hex(), "--iv", IV.hex(), "--realtime"]) == 1
    assert "--source" in capsys.readouterr().out


def test_loop_without_window_needs_a_frame_limit(video, capsys):
    assert run(video, "--loop") == 1
    assert "--frames" in capsys.readouterr().out


def test_loop_restarts_the_video(video, capsys):
    assert run(video, "--loop", "--frames", "15") == 0
    assert "15 khung," in capsys.readouterr().out


def test_realtime_source_drops_frames_a_slow_link_cannot_take(video):
    source = camera.open_source(str(video), 0, realtime=True)
    frames = 0
    while source.read() is not None:
        frames += 1
        time.sleep(0.25)  # The clip runs at 10 fps
    source.close()
    assert source.dropped >= 2 and frames + source.dropped == 6


def test_peek_leaves_the_frame_for_read():
    class Capture:
        frames = [np.full((2, 2, 3), 7, dtype=np.uint8)]

        def read(self):
            return (True, self.frames.pop(0)) if self.frames else (False, None)

        def release(self):
            pass

    source = camera.LiveSource(Capture())
    source._thread.join(timeout=2.0)
    assert source.peek()[0, 0, 0] == 7
    assert source.read()[0, 0, 0] == 7
    assert source.peek()[0, 0, 0] == 7
    source.close()


def test_live_source_keeps_only_the_newest_frame():
    class Capture:
        def __init__(self):
            self.frames = [np.full((2, 2, 3), value, dtype=np.uint8) for value in range(3)]

        def read(self):
            return (True, self.frames.pop(0)) if self.frames else (False, None)

        def release(self):
            pass

    source = camera.LiveSource(Capture())
    source._thread.join(timeout=2.0)
    assert source.read()[0, 0, 0] == 2
    assert source.dropped == 2
    source.close()


class FastCamera:
    def read(self):
        time.sleep(0.001)
        return True, np.zeros((2, 2, 3), dtype=np.uint8)

    def release(self):
        pass


def test_fps_limit_spaces_the_frames_and_counts_no_drop():
    source = camera.LiveSource(FastCamera(), 100, limit=50)
    started = time.perf_counter()
    for _ in range(6):
        source.read()
    assert time.perf_counter() - started >= 5 / 50
    assert source.fps == 50
    assert source.dropped == 0
    source.close()


def test_fps_limit_never_raises_the_rate_of_the_camera():
    source = camera.LiveSource(FastCamera(), 30, limit=60)
    assert source.fps == 30
    source.close()
    source = camera.LiveSource(FastCamera(), 30, limit=10)
    assert source.fps == 10
    source.close()


@pytest.mark.parametrize("extra, message", ((["--fps", "-1"], "--fps"), (["--fps", "10", "--source", "clip.avi"], "--realtime")))
def test_fps_limit_needs_a_live_source(extra, message, capsys):
    arguments = ["camera", "--link", "fx2", "--sim", "model", "--key", "00" * 32, "--iv", "00" * 12, *extra]
    assert main(["--advanced", *arguments]) == 1
    assert message in capsys.readouterr().out


class Options:
    sim, source, realtime, fpga_decrypt = None, None, False, False


def options(**values):
    return type("Options", (Options,), values)


def test_the_label_names_the_fpga_only_on_hardware():
    assert camera.describe_work(options()) == "FPGA mã hoá, PC giải mã"
    assert camera.describe_work(options(fpga_decrypt=True)) == "FPGA mã hoá, FPGA giải mã"
    assert camera.describe_work(options(sim="emu")) == "Software model mã hoá, PC giải mã"
    assert camera.describe_work(options(sim="model", fpga_decrypt=True)) == "Software model mã hoá, Software model giải mã"


def test_the_left_panel_names_its_source():
    assert camera.source_name(options()) == "Camera trực tiếp"
    assert camera.source_name(options(source="clip.avi", realtime=True)) == "Video thời gian thực"
    assert camera.source_name(options(source="clip.avi")) == "Video từng khung"


@pytest.fixture
def clock(monkeypatch):
    moment = [1000.0]
    monkeypatch.setattr(camera.time, "perf_counter", lambda: moment[0])
    return moment


def test_recent_forgets_frames_older_than_the_window(clock):
    stats = camera.Stats(started=clock[0])
    stats.record(500.0)
    clock[0] += 10.0
    stats.record(20.0)
    assert stats.recent(3.0) == (1 / 3.0, 20.0, 0.0)


def test_recent_divides_by_the_time_run_so_far_at_the_start(clock):
    stats = camera.Stats(started=clock[0])
    clock[0] += 1.0
    stats.record(20.0)
    stats.record(20.0)
    assert stats.recent(3.0).fps == 2.0


def test_a_slow_patch_shows_in_recent_but_hardly_in_the_whole_run(clock):
    stats = camera.Stats(started=clock[0])
    for _ in range(600):
        clock[0] += 0.02
        stats.record(20.0)
        stats.frames += 1
    for _ in range(8):
        clock[0] += 0.5
        stats.record(500.0)
        stats.frames += 1
    assert stats.recent(3.0).fps < 2.5 and stats.recent(3.0).rtt_p95 == 500.0
    assert stats.fps > 30.0 and stats.rtt_percentile(95) == 20.0


def test_rate_stops_with_the_last_frame_not_with_the_window(clock):
    stats = camera.Stats(started=clock[0])
    clock[0] += 2.0
    stats.frames = 10
    stats.ended = clock[0]
    clock[0] += 60.0
    assert stats.fps == 5.0


def test_no_frame_in_the_window_gives_no_delay(clock):
    stats = camera.Stats(started=clock[0])
    stats.record(20.0)
    clock[0] += 10.0
    assert stats.recent(3.0) == (0.0, None, 0.0)


def process_hooked(video, tap=None, accept=None):
    class Args:
        size, quality, frames, buffer_frames, fpga_decrypt, tamper_every = SIZE, 50, 0, 0, True, 0

    class Secrets:
        key, iv, aad = KEY, IV, AAD

    results, stats = [], camera.Stats()
    source = camera.open_source(str(video), 0)
    stream = camera.process_frames(Args, Secrets, links.ModelChannel(), source, stats, results.append,
                                   tap=tap, accept=accept)
    source.close()
    return results, stats, stream


def test_a_forged_frame_from_the_tap_is_refused_by_the_ip(video):
    def tap(encrypted):
        forged = dataclasses.replace(encrypted, attack="Khung giả",
                                     replies=[reply._replace(tag=bytes(16)) for reply in encrypted.replies])
        return [forged, encrypted]

    results, stats, _ = process_hooked(video, tap=tap)
    forged = [result for result in results if result.reason == "Khung giả"]
    assert len(forged) == 6 and all(result.plain is None and not result.refused_by_counter for result in forged)
    assert stats.failed == 6 and stats.frames == 12


def test_a_replayed_frame_passes_the_tag_but_is_refused_by_accept(video):
    seen = []

    def tap(encrypted):
        seen.append(encrypted)
        return [encrypted] + ([dataclasses.replace(seen[0], attack="Phát lại khung cũ")] if len(seen) == 3 else [])

    newest = [0]

    def accept(encrypted):
        counter = int.from_bytes(encrypted.messages[0].iv[8:], "big")
        if counter <= newest[0]:
            return "Phát lại khung cũ"
        newest[0] = counter
        return None

    results, stats, _ = process_hooked(video, tap=tap, accept=accept)
    assert stats.refused == 1 and stats.failed == 0 and stats.frames == 6
    assert [result.reason for result in results if result.plain is None] == ["Phát lại khung cũ"]
    assert [result.refused_by_counter for result in results if result.plain is None] == [True]


def test_next_iv_follows_the_chunks_sent(video):
    _, _, stream = process_hooked(video)
    assert stream.next_iv[:8] == IV[:8]
    assert int.from_bytes(stream.next_iv[8:], "big") > int.from_bytes(IV[8:], "big") + 5


def test_a_copy_from_the_tap_keeps_its_own_wire_and_decrypted_lists(video):
    originals = []

    def tap(encrypted):
        originals.append(encrypted)
        forged = dataclasses.replace(encrypted, attack="Khung giả",
                                     replies=[reply._replace(tag=bytes(16)) for reply in encrypted.replies])
        return [forged, encrypted]

    process_hooked(video, tap=tap)
    assert originals and all(len(original.decrypted) == len(original.replies) for original in originals)


def test_url_password_is_hidden():
    url = "rtsp://admin:L2B7KQ@192.168.5.142:554/cam/realmonitor?channel=1&subtype=1"
    assert camera.shown(url) == "rtsp://admin:***@192.168.5.142:554/cam/realmonitor?channel=1&subtype=1"
    assert camera.shown("rtsp://192.168.5.142/live") == "rtsp://192.168.5.142/live"
    assert camera.shown("clip.mp4") == "clip.mp4" and camera.shown(None) is None


def test_network_stream_is_a_live_camera(video):
    import functools
    import http.server
    import threading

    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(video.parent))
    handler.log_message = lambda *args: None
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}/{video.name}"
        assert camera.is_stream(url) and not camera.is_stream(str(video))
        source = camera.open_source(url, 0, realtime=True, loop=True)
        assert source.live and source.read() is not None  # Read as it comes, never rewound
        source.close()
    finally:
        server.shutdown()


class DroppingStream:
    """One connection to an IP camera: the reads it was given, then nothing, as when WiFi drops."""

    def __init__(self, reads):
        self._reads = list(reads)
        self.released = 0

    def read(self):
        return self._reads.pop(0) if self._reads else (False, None)

    def release(self):
        self.released += 1


def test_stream_reconnects_after_a_drop(monkeypatch):
    frame = np.full((2, 2, 3), 9, dtype=np.uint8)
    first = DroppingStream([(True, frame), (False, None)])
    second = DroppingStream([(True, frame)])
    opened = []
    monkeypatch.setattr(camera, "_RECONNECT_S", 0.01)
    monkeypatch.setattr(camera, "open_capture", lambda url: opened.append(url) or second)
    capture = camera.StreamCapture("rtsp://admin:x@cam/live", first)
    assert capture.read()[0]
    assert capture.read()[0] and capture.lost == 1 and not capture.down
    assert opened == ["rtsp://admin:x@cam/live"] and first.released == 1


def test_stream_stops_while_reconnecting(monkeypatch):
    monkeypatch.setattr(camera, "open_capture", lambda url: DroppingStream([]))  # The camera stays away
    capture = camera.StreamCapture("rtsp://cam/live", DroppingStream([]))
    source = camera.LiveSource(capture)
    deadline = time.perf_counter() + 2.0
    while not source.reconnecting and time.perf_counter() < deadline:
        time.sleep(0.01)
    assert source.reconnecting
    started = time.perf_counter()
    source.close()
    assert time.perf_counter() - started < 0.5 and not source._thread.is_alive()


def test_unreachable_stream_says_to_check_the_network():
    started = time.perf_counter()
    with pytest.raises(OSError) as error:
        camera.open_source("rtsp://admin:L2B7KQ@127.0.0.1:9/cam/realmonitor?channel=1&subtype=1", 0)
    assert "camera's network" in str(error.value) and "L2B7KQ" not in str(error.value)
    assert time.perf_counter() - started < 10  # Gives up within the stream timeout, not OpenCV's 30 s
