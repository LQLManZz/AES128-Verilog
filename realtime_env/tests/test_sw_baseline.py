import pytest

from host import sw_baseline

SAMPLE = """type             16 bytes     64 bytes    256 bytes   1024 bytes   8192 bytes  16384 bytes
AES-128-GCM     612345.67k  1702345.12k  3801234.56k  5123456.78k  5634567.89k  5678901.23k
"""


def test_parse_speed_takes_the_largest_block_in_mb_per_s():
    assert sw_baseline.parse_speed(SAMPLE) == pytest.approx(5678.90123, rel=1e-6)


def test_parse_speed_refuses_output_without_the_table():
    with pytest.raises(ValueError):
        sw_baseline.parse_speed("error: unknown cipher")


def test_pycryptodome_fallback_reports_a_positive_rate():
    assert sw_baseline.measure_pycryptodome(False, seconds=0.2) > 0


@pytest.mark.parametrize("no_aesni", [False, True])
def test_openssl_child_env_carries_the_mask_only_when_asked(monkeypatch, no_aesni):
    seen = {}

    def fake_run(cmd, env, **kwargs):
        seen["env"] = env
        return type("Done", (), {"stdout": SAMPLE})()

    monkeypatch.setenv("OPENSSL_ia32cap", "stale")
    monkeypatch.setattr(sw_baseline.subprocess, "run", fake_run)
    sw_baseline.measure_openssl("openssl", no_aesni)
    caps = [v for k, v in seen["env"].items() if k.upper() == "OPENSSL_IA32CAP"]
    assert caps == ([sw_baseline.NO_AESNI_MASK] if no_aesni else [])


def test_cli_prints_n_a_for_an_unavailable_rate(monkeypatch, capsys):
    monkeypatch.setattr(sw_baseline, "measure", lambda: {
        "tool": "pycryptodome", "aesni_on_MBps": 900.0, "aesni_off_MBps": float("nan"),
        "aesni_off_effective": False})
    sw_baseline.main()
    out = capsys.readouterr().out
    assert "nan" not in out and "n/a" in out
