"""The FT232H FIFO links: host side against a fake pyftdi, emulator against the RTL, simulator arguments."""

import enum
import threading
import time

import pytest

from host import emulator, framing, ft245_link, gcm_model, links, rtl_sim
from host.emulator import VirtualClock
from host.protocol import BURST_MESSAGES, build_packet

KEY = bytes(range(32))
IV = bytes(range(12))
PICTURE = bytes(64 * 64 * 3)
# tb_ft245_stream, AES-256, the 64x64 image of the RTL table in INSTRUCTIONS.md
RTL_MS = {"ft245": 1.239, "ft245a": 4.067}


class FakeFtdi:
    """Answers each write with whatever the test queued, like an FPGA behind the FT232H."""

    class BitMode(enum.IntEnum):
        RESET = 0x00
        SYNCFF = 0x40

    def __init__(self, reply: bytes = b""):
        self.calls = []
        self.written = bytearray()
        self._reply = bytearray(reply)
        self._lock = threading.Lock()
        self.closed = False

    def set_latency_timer(self, ms):
        self.calls.append(("latency", ms))

    def read_data_set_chunksize(self, size):
        pass

    def write_data_set_chunksize(self, size):
        pass

    def set_bitmode(self, mask, mode):
        self.calls.append(("bitmode", mode))

    def purge_buffers(self):
        self.calls.append(("purge",))

    def write_data(self, data):
        with self._lock:
            self.written += data
        return len(data)

    def read_data(self, size):
        with self._lock:
            data = bytes(self._reply[:size])
            del self._reply[:size]
        if not data:
            time.sleep(0.001)
        return data

    def queue(self, data: bytes):
        with self._lock:
            self._reply += data

    def close(self):
        self.closed = True


def modes(ftdi):
    return [call[1] for call in ftdi.calls if call[0] == "bitmode"]


@pytest.mark.parametrize("sync, expected", [(True, [0x00, 0x40]), (False, [0x00])])
def test_open_resets_the_fpga_side_then_picks_the_fifo_mode(sync, expected):
    ftdi = FakeFtdi()
    link = ft245_link.Ft245Link(ftdi, sync, timeout=0.2)
    assert modes(ftdi) == expected
    assert ("purge",) in ftdi.calls and ("latency", ft245_link.LATENCY_MS) in ftdi.calls
    link.close()
    assert modes(ftdi)[-1] == 0x00 and ftdi.closed


def test_packets_go_out_and_come_back_whole():
    ftdi = FakeFtdi()
    link = ft245_link.Ft245Link(ftdi, True, timeout=1.0)
    stream = framing.build_tx(bytes(100), KEY, IV)
    answers = gcm_model.simulate(stream)
    try:
        link.send_stream(b"".join(build_packet(cmd, payload) for cmd, payload in stream))
        # The reply arrives in pieces, as USB packets do
        wire = b"".join(build_packet(cmd, payload) for cmd, payload in answers)
        for start in range(0, len(wire), 7):
            ftdi.queue(wire[start:start + 7])
        assert [link.receive_packet() for _ in answers] == answers
        assert bytes(ftdi.written) == b"".join(build_packet(cmd, payload) for cmd, payload in stream)
    finally:
        link.close()


def test_a_silent_fpga_is_a_timeout():
    link = ft245_link.Ft245Link(FakeFtdi(), False, timeout=0.05)
    try:
        with pytest.raises(TimeoutError):
            link.receive_packet()
    finally:
        link.close()


def test_the_stale_replies_of_an_aborted_run_are_dropped():
    ftdi = FakeFtdi(reply=b"\x81\x00" * 10)
    link = ft245_link.Ft245Link(ftdi, True, timeout=0.05)
    try:
        with pytest.raises(TimeoutError):
            link.receive_packet()
    finally:
        link.close()


def test_open_channel_streams_through_ft245_link(monkeypatch):
    opened = {}

    def fake_open(url, sync, timeout):
        opened.update(url=url, sync=sync, timeout=timeout)
        return ft245_link.Ft245Link(FakeFtdi(), sync, timeout)

    monkeypatch.setattr(ft245_link, "open_link", fake_open)
    for link, sync in (("ft245", True), ("ft245a", False)):
        channel = links.open_channel(link, None, links.Options(timeout=0.5), KEY)
        assert opened["sync"] is sync and opened["url"] == links.Options().ftdi_url
        assert "FT232H" in channel.label
        channel.close()


def timed(link, data=PICTURE):
    clock = VirtualClock()
    client = emulator.open_client(link, False, clock)
    responses = links.transfer(client, framing.build_tx(data, KEY, IV), window=BURST_MESSAGES)
    return clock.moment, responses


@pytest.mark.parametrize("link", RTL_MS)
def test_emulator_matches_the_rtl(link):
    moment, responses = timed(link)
    assert moment * 1e3 == pytest.approx(RTL_MS[link], rel=0.10)
    assert responses == gcm_model.simulate(framing.build_tx(PICTURE, KEY, IV))


def test_sync_fifo_beats_the_fx2lp():
    assert timed("ft245")[0] < timed("fx2")[0] < timed("ft245a")[0]


@pytest.mark.parametrize("link, sync", [("ft245", "1"), ("ft245a", "0")])
def test_rtl_runs_the_ft245_bench(monkeypatch, tmp_path, link, sync):
    calls = []

    def fake_run(tool, *args):
        calls.append((tool, args))
        out = next(arg for arg in args if arg.startswith("+out="))[len("+out="):]
        (tmp_path / out).write_text("", encoding="ascii")  # No reply lines: nothing to check
        return "STREAM_DONE elapsed_ns=1000"

    monkeypatch.setattr(rtl_sim, "RUN_ROOT", tmp_path)
    monkeypatch.setattr(rtl_sim, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(rtl_sim, "_compile", lambda key_bits: "work")
    monkeypatch.setattr(rtl_sim, "_run", fake_run)
    packets = framing.build_tx(bytes(16), KEY, IV)
    config = links.RtlChannel(links.LINKS[link], BURST_MESSAGES)._config
    rtl_sim.run_stream(packets, "run", config)
    tool, args = calls[-1]
    assert tool == "vsim" and rtl_sim.FT245_TESTBENCH in args and f"-gSYNC_FIFO={sync}" in args
    assert "FT245" in config.describe()
