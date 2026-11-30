import pytest

from host import cli, framing, links
from host.showcase import preflight

# Errors exactly as the kit runs of 06/11/2026 logged them
TIMEOUT = "Chunk 0, LOAD_KEY: Timeout waiting for response header (received 0 bytes)"
AES256 = "Chunk 0, LOAD_KEY: expected ACK_KEY, received ERR_LEN_MISMATCH (0xE1) 01"
NO_PORT = ("Cannot open serial port COM12: could not open port 'COM12': "
           "FileNotFoundError(2, 'The system cannot find the file specified.', None, 2)")


class Failing:
    def __init__(self, error):
        self.error, self.closed, self.label = error, False, "kit giả"

    def exchange(self, packets, name="", on_chunk=None):
        raise self.error

    def close(self):
        self.closed = True


def test_a_wrong_tag_means_another_bitstream(monkeypatch):
    monkeypatch.setattr(preflight.framing, "split_rx", lambda responses: [framing.Reply(bytes(16), bytes(16), True)])
    with pytest.raises(ValueError, match="nạp lại aes128_uart_12m_top"):
        preflight.check(links.ModelChannel())


@pytest.mark.parametrize("text, hint", [(TIMEOUT, "bấm reset"), (AES256, "AES-256"), (NO_PORT, "bỏ -p")])
def test_every_failure_met_on_the_kit_gets_a_hint(text, hint):
    explained = preflight.explain(OSError(text))
    assert explained.startswith(text) and hint in explained
    assert preflight.explain(OSError(explained)) == explained  # Explained once only
    assert preflight.explain(ValueError("something new")) == "something new"


def test_the_model_passes_the_check():
    assert "3 vector NIST AES-128 PASS" in preflight.check(links.ModelChannel())


@pytest.mark.parametrize("error, kind", [(TimeoutError(TIMEOUT), TimeoutError), (ValueError(AES256), ValueError),
                                         (OSError(NO_PORT), OSError)])
def test_a_failed_check_keeps_the_kind_and_adds_the_hint(error, kind):
    with pytest.raises(kind) as raised:
        preflight.check(Failing(error))
    assert "→" in str(raised.value)


def test_showcase_on_the_kit_stops_before_the_window_and_closes_the_port(monkeypatch, capsys):
    channel = Failing(ValueError(AES256))
    monkeypatch.setattr(cli.links, "open_channel", lambda *args, **kwargs: channel)
    assert cli.main(["showcase", "--control-port", "0"]) == 1
    assert channel.closed and "Nạp aes128_uart_12m_top" in capsys.readouterr().out


def test_the_window_explains_a_kit_error_too():
    pytest.importorskip("cv2")
    from host.showcase import shell
    window = shell.Shell([shell.Placeholder("1", "Cảnh", "P0")], {}, "kit")
    window._enter(0)
    window._fail(TimeoutError(TIMEOUT))
    assert "bấm reset" in window._error


@pytest.mark.parametrize("text, hint", [("No serial/COM ports found! Please check FPGA USB connection.", "Cắm USB"),
                                        ("could not open port 'COM99': FileNotFoundError", "bỏ -p")])
def test_a_port_that_does_not_open_gets_its_hint_in_the_terminal(monkeypatch, capsys, text, hint):
    def no_port(*args, **kwargs):
        raise OSError(text)
    monkeypatch.setattr(cli.links, "open_channel", no_port)
    assert cli.main(["showcase", "--control-port", "0"]) == 1
    assert hint in capsys.readouterr().out
