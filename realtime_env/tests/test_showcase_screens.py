import pytest

pytest.importorskip("cv2")

from host.showcase import attacker, metrics, screens  # noqa: E402


def test_appendix_says_what_is_not_measured_yet():
    lines = screens.appendix_lines({})
    assert "M1: chưa đo, chạy python -m host.core_latency" in lines
    assert "M2: chưa đo, chạy python -m host.sw_baseline" in lines


def test_appendix_lists_each_m1_case():
    m1 = [{"case": 9, "newkey": False, "aad": 0, "blocks": 94, "clocks": 114, "overhead": 20}]
    assert "94 block, giữ key: 114 clock (thêm 20) [RTL]" in screens.appendix_lines({"m1": m1})


def test_appendix_notes_that_the_engine_reloads_the_key_and_stops_at_15_blocks():
    m1 = [{"case": 0, "newkey": True, "aad": 0, "blocks": 1, "clocks": 34, "overhead": 33}]
    note = ("Engine hiện tại nạp lại key mỗi message (thêm 33 clock) và tối đa 15 block; "
            "dòng 'giữ key' và 94 block là số của riêng lõi [RTL]")
    lines = screens.appendix_lines({"m1": m1})
    assert lines.count(note) == 1
    assert lines.index(note) == lines.index("1 block, đổi key: 34 clock (thêm 33) [RTL]") + 1
    assert note not in screens.appendix_lines({})


def test_appendix_lists_m2_when_measured():
    lines = screens.appendix_lines({"m2": {"tool": "openssl", "aesni_on_MBps": 3500.4, "aesni_off_MBps": 812.6}})
    assert "PC bật AES-NI 3500 MB/s, tắt 813 MB/s [PC]" in lines


def test_appendix_m2_says_so_when_the_off_rate_is_unavailable():
    lines = screens.appendix_lines({"m2": {"tool": "pycryptodome", "aesni_on_MBps": 900.4,
                                           "aesni_off_MBps": float("nan")}})
    assert "PC bật AES-NI 900 MB/s, không đo được khi tắt AES-NI [PC]" in lines
    assert not any("nan" in line for line in lines)


def test_appendix_m2_does_not_claim_aesni_off_when_the_mask_changed_nothing():
    lines = screens.appendix_lines({"m2": {"tool": "openssl", "aesni_on_MBps": 3500.4,
                                           "aesni_off_MBps": 3400.0, "aesni_off_effective": False}})
    assert "PC 3500 MB/s, tắt AES-NI không làm chậm (3400 MB/s) [PC]" in lines


def test_appendix_answers_the_hard_question():
    assert any("14,47 MB/s" in line for line in screens.appendix_lines({}))


def test_limits_are_the_approved_five():
    assert screens.LIMITS == [
        "Độ dài dữ liệu phải là bội số 16 byte (IP chưa hỗ trợ độ dài lẻ)",
        "Wrapper xử lý từng byte: engine 8,66 MB/s, bộ tăng tốc của SAME54 14,47 MB/s [RTL] / [ngoài]",
        "Key demo đi qua cùng UART; sản phẩm thật cần kênh nạp khóa riêng",
        "Chưa có trao đổi khóa (X25519, ML-KEM)",
        "Chưa chống phân tích công suất (DPA); thời gian xử lý cố định nên chống được tấn công timing",
    ]
    assert any("engine 8,66 MB/s, bộ tăng tốc của SAME54 14,47 MB/s" in line for line in screens.appendix_lines({}))


def test_appendix_gives_the_ip_profile_with_source_labels():
    lines = screens.appendix_lines({})
    for name, value, label in screens.IP_PROFILE:
        assert f"{name}: {value} {label}" in lines
    assert len(screens.LIMITS) == 5
    assert all(limit in lines for limit in screens.LIMITS)


def test_summary_counts_blocked_attacks_and_repeated_ivs():
    counters = metrics.Counters()
    counters.block("flip")
    counters.block("replay_command")
    lines = screens.summary_lines(counters)
    assert "Tấn công bị chặn: 2" in lines and "IV lặp: 0" in lines


def test_summary_compares_matched_with_checked_not_with_every_ip_message():
    counters = metrics.Counters()
    counters.add_messages(ip=3289, checked=12, matched=12)
    lines = screens.summary_lines(counters)
    assert "Tag khớp thư viện chuẩn: 12/12 message" in lines
    assert "Message IP đã xử lý (mã hóa + giải mã): 3289" in lines


def test_summary_labels_the_plaintext_line_as_true_by_design():
    lines = screens.summary_lines(metrics.Counters())
    assert "0 byte plaintext ra đám mây trong chế độ E2EE [thiết kế]" in lines


def test_summary_has_a_line_per_attack_kind_and_the_standards():
    counters = metrics.Counters()
    counters.block("flip")
    lines = screens.summary_lines(counters)
    for kind in attacker.KINDS:
        assert any(kind in line or screens.KIND_NAMES[kind] in line for line in lines)
    assert any(line.endswith(": 1") and screens.KIND_NAMES["flip"] in line for line in lines)
    assert all(any(standard in line for line in lines) for standard in screens.STANDARDS)


def test_screens_draw_at_the_requested_size():
    assert screens.draw_lines("Phụ lục", ["dòng 1"], (640, 360)).shape == (360, 640, 3)


def test_long_screens_still_fit_the_requested_size():
    lines = [f"dòng {index} " + "x" * 200 for index in range(60)]
    assert screens.draw_lines("Dài", lines, (640, 360)).shape == (360, 640, 3)


def test_draw_lines_redraws_only_when_the_lines_change():
    first = screens.draw_lines("Cache", ["a"], (640, 360))
    assert screens.draw_lines("Cache", ["a"], (640, 360)) is first
    assert screens.draw_lines("Cache", ["b"], (640, 360)) is not first


def _layout_rows(lines, size=(1472, 504)):
    return screens._layout(lines, size, top=screens._PAD + screens._TITLE_SIZE + 16)[1]


def test_rows_that_do_not_fit_end_with_a_count_of_what_is_hidden():
    rows = _layout_rows([f"dòng {index}" for index in range(200)])
    assert rows[-1].startswith("… (còn ") and rows[-1].endswith(" dòng)")
    hidden = int(rows[-1].split()[2])
    assert len(rows) - 1 + hidden == 200
    assert screens.draw_lines("Dài", [f"dòng {index}" for index in range(200)], (1472, 504)).shape == (504, 1472, 3)


def test_the_real_shaped_appendix_fits_without_the_marker():
    m1 = [{"case": index, "newkey": index % 2 == 0, "aad": 1, "blocks": 1, "clocks": 34, "overhead": 33}
          for index in range(10)]
    m2 = {"tool": "openssl", "aesni_on_MBps": 3500.4, "aesni_off_MBps": 812.6}
    lines = screens.appendix_lines({"m1": m1, "m2": m2})
    assert not any(row.startswith("…") for row in _layout_rows(lines))


def test_summary_names_the_relay_storage_and_call_kinds_in_vietnamese():
    counters = metrics.Counters()
    for kind in ("net_dropped", "net_forged", "sd_deleted", "voice_flip"):
        counters.block(kind)
    lines = screens.summary_lines(counters)
    assert "  Chặn gói trên mạng (máy giữa): 1" in lines and "  Gói giả từ mạng (máy giữa): 1" in lines
    assert "  Xóa đoạn ghi: 1" in lines and "  Lật bit khung thoại: 1" in lines
    assert not any(line.strip().startswith(("net_", "sd_", "voice_")) for line in lines)
