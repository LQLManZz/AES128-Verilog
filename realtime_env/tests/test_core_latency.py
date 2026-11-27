import pytest

from host import core_latency, rtl_sim


def questa_installed():
    try:
        rtl_sim.questa_tool("vsim")
        return True
    except OSError:
        return False


def test_first_case_is_nist_test_case_2():
    case = core_latency.make_cases()[0]
    assert case.newkey and case.key == bytes(16) and case.iv == bytes(12)
    assert case.data == bytes(16) and case.aad == b""


def test_keep_key_cases_reuse_the_previous_key_with_a_new_iv():
    cases = core_latency.make_cases()
    assert len(cases) == len(core_latency.SHAPES)
    for before, after in zip(cases[::2], cases[1::2]):
        assert before.newkey and not after.newkey and after.key == before.key and after.iv != before.iv


def test_stimulus_line_lists_flags_counts_and_hex(tmp_path):
    path = tmp_path / "in.txt"
    core_latency.write_stimulus(path, [core_latency.Case(True, bytes(16), bytes(12), b"", bytes(16))])
    assert path.read_text(encoding="ascii").split() == ["1", "0", "1", "00" * 16, "00" * 12, "00" * 16]


def test_parse_results_reads_clock_tag_and_ciphertext():
    text = f"0 23 {'ab' * 16} {'cd' * 32}\n"
    assert core_latency.parse_results(text) == [(23, bytes([0xAB]) * 16, bytes([0xCD]) * 32)]


@pytest.mark.skipif(not questa_installed(), reason="QuestaSim not installed")
def test_the_core_takes_one_block_per_clock():
    results = core_latency.measure()
    kept = {result["blocks"]: result for result in results if not result["newkey"]}
    assert kept[94]["clocks"] - kept[1]["clocks"] == 93
    assert all(result["overhead"] < 60 for result in results)
