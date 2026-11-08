"""Every mode logs each tag beside the tag it should equal, not only PASS or FAIL."""

import pytest

from host import framing, gcm_model, links, run_log, tagcheck
from host.cli import main
from host.image_io import make_sample

KEY = "feffe9928665731c6d6a8f9467308308"
IV = "cafebabefacedbaddecaf888"


def log_text(folder):
    return next(folder.glob("*.log")).read_text(encoding="utf-8")


def tag_rows(text):
    return [line for line in text.splitlines() if " TAG " in line[:20] and ("KHỚP" in line or "LỆCH" in line)]


def test_raw_encrypt_logs_the_ip_tag_beside_the_model(logs_in_tmp, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert main(["raw", "--sim", "model", "--data", "00" * 16, "--key", KEY, "--iv", IV]) == 0
    text = log_text(logs_in_tmp)
    tag = gcm_model.run_message(bytes.fromhex(KEY), bytes.fromhex(IV), b"", bytes(16))[1].hex()
    assert tagcheck.ENCRYPT_HEADER in text
    assert [row.count(tag) for row in tag_rows(text)] == [2] and tag_rows(text)[0].endswith("KHỚP")


def test_raw_decrypt_with_a_wrong_tag_shows_both_tags(logs_in_tmp, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert main(["raw", "--sim", "model", "--data", "00" * 16, "--op", "decrypt", "--tag", "00" * 16,
                 "--key", KEY, "--iv", IV]) == 1
    row = tag_rows(log_text(logs_in_tmp))[0]
    assert "00" * 16 in row and "FAIL" in row and row.endswith("LỆCH")
    assert tagcheck.DECRYPT_HEADER in log_text(logs_in_tmp)


def test_image_logs_both_directions_for_every_chunk(logs_in_tmp, tmp_path):
    make_sample(tmp_path / "a.png", (32, 24))
    assert main(["--advanced", "image", str(tmp_path / "a.png"), "--sim", "model", "--output-dir", str(tmp_path / "o"),
                 "--key", KEY, "--iv", IV, "--tamper-chunk", "2"]) == 1
    rows = tag_rows(log_text(logs_in_tmp))
    chunks = framing.chunk_count(32 * 24 * 3)
    assert len(rows) == 2 * chunks
    assert sum(row.endswith("LỆCH") for row in rows) == 1  # Only the decrypt of the flipped chunk


def test_camera_logs_the_tags_of_every_frame(logs_in_tmp, tmp_path):
    cv2 = pytest.importorskip("cv2")
    import numpy as np

    video = tmp_path / "clip.avi"
    writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"MJPG"), 10, (64, 48))
    for index in range(3):
        writer.write(np.full((48, 64, 3), index * 60, dtype=np.uint8))
    writer.release()
    assert main(["--advanced", "camera", "--sim", "model", "--source", str(video), "--size", "64x48", "--no-window",
                 "--fpga-decrypt", "--key", KEY, "--iv", IV]) == 0
    text = log_text(logs_in_tmp)
    rows = tag_rows(text)
    assert {row.split()[2].split("/")[0] for row in rows} == {"1", "2", "3"}
    assert all(row.endswith("KHỚP") for row in rows)
    assert text.count(tagcheck.ENCRYPT_HEADER) == 1 and text.count(tagcheck.DECRYPT_HEADER) == 1


def test_selftest_logs_the_nist_tags(logs_in_tmp):
    assert main(["--advanced", "selftest", "--sim", "model", "--aes", "128"]) == 0
    text = log_text(logs_in_tmp)
    assert "TAG-REF (NIST)" in text and text.count("ab6e47d42cec13bdf53a67b21257bddf") >= 4


def test_a_board_tag_that_differs_from_the_model_is_marked(tmp_path):
    packets = framing.build_tx(bytes(32), bytes(16), bytes(12))
    key, messages = framing.split_tx(packets)
    replies = framing.split_rx(gcm_model.simulate(packets))
    replies[0] = replies[0]._replace(tag=bytes(16))
    run_log.start(tmp_path, "raw", "uart12m")
    tagcheck.log_encrypt("x", key, messages, replies)
    run_log.finish()
    rows = tag_rows(next(tmp_path.glob("*.log")).read_text(encoding="utf-8"))
    assert rows[0].endswith("LỆCH") and "00" * 16 in rows[0]
