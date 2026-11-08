import pytest

from host import link_predict as lp


def test_fit_line_recovers_a_known_line():
    xs = [1000, 5000, 20000, 80000]
    a, b, r2 = lp.fit_line(xs, [3.0 + x / 800 for x in xs])
    assert a == pytest.approx(3.0)
    assert b == pytest.approx(1 / 800)
    assert r2 == pytest.approx(1.0)


def test_fit_uart_uses_the_larger_direction_and_reports_mb_per_s():
    samples = [lp.Sample("r", tx, tx + 500, 2.0 + (tx + 500) / 900) for tx in (5000, 20000, 60000)]
    fit = lp.fit_uart(samples)
    assert fit.a_ms == pytest.approx(2.0)
    assert fit.rate_mbps == pytest.approx(0.9)


def test_fx2_link_shares_one_rate_between_both_directions():
    # 10 KB out + 10 KB back at 20 MB/s total = 1 ms, plus the fixed part
    assert lp.fx2_link_ms(10_000, 10_000, 20.0, 0.5) == pytest.approx(1.5)


def test_fx2_fixed_part_drops_the_ftdi_timer_but_keeps_a_floor():
    assert lp.fx2_fixed_ms(3.31) == pytest.approx(2.31)
    assert lp.fx2_fixed_ms(0.8) == lp.FX2_FIXED_FLOOR_MS


def test_camera_fps_follows_the_slowest_stage_and_the_source():
    assert lp.camera_fps(5.0, 20.0, 2.0) == pytest.approx(30.0)
    assert lp.camera_fps(5.0, 50.0, 2.0) == pytest.approx(20.0)
    assert lp.camera_fps(5.0, 2.0, 1.0, float("inf")) == pytest.approx(200.0)


def test_is_hardware_reads_the_link_line(tmp_path):
    hw = tmp_path / "a.log"
    hw.write_text("# key\n09:00 INFO    link     uart12m: UART, chạy trên phần cứng\n", encoding="utf-8")
    sim = tmp_path / "b.log"
    sim.write_text("# key\n09:00 INFO    link     uart12m: UART, chạy trên rtl\n", encoding="utf-8")
    assert lp.is_hardware(hw) and not lp.is_hardware(sim)
