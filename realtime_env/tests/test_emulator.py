"""Checks the emulated links: same bytes as the model, and the schedule of the measured links."""

import pytest

from host import emulator, framing, gcm_model, links
from host.emulator import Profile, VirtualClock
from host.protocol import BURST_MESSAGES

KEY = bytes(range(32))
IV = bytes(range(12))
PICTURE = bytes(64 * 64 * 3)  # The size of the RTL table in INSTRUCTIONS.md
RTL_MS = {"spi30": 3.89, "uart12m": 13.52, "fx2": 2.262}


def timed(link, data=PICTURE, host_hop=False, window=BURST_MESSAGES):
    clock = VirtualClock()
    client = emulator.open_client(link, host_hop, clock)
    responses = links.transfer(client, framing.build_tx(data, KEY, IV), window=window)
    return clock.moment, responses


@pytest.mark.parametrize("link", RTL_MS)
def test_schedule_matches_the_rtl_table(link):
    assert timed(link)[0] * 1e3 == pytest.approx(RTL_MS[link], rel=0.10)


@pytest.mark.parametrize("link", RTL_MS)
def test_answers_are_the_software_model_byte_for_byte(link):
    data = bytes(range(256)) * 3
    packets = framing.build_tx(data, KEY, IV)
    assert timed(link, data)[1] == gcm_model.simulate(packets)


def test_key_stays_loaded_across_bursts():
    data = bytes(240 * 3 * BURST_MESSAGES)
    assert timed("fx2", data)[1] == gcm_model.simulate(framing.build_tx(data, KEY, IV))


@pytest.mark.parametrize("link", RTL_MS)
def test_usb_adds_only_its_latency_per_burst(link):
    bursts = 2  # 52 chunks in bursts of 32
    with_usb, without = timed(link, host_hop=True)[0], timed(link, host_hop=False)[0]
    assert with_usb - without == pytest.approx(bursts * emulator.USB_RTT_S, rel=0.01)


def test_fx2_shares_one_rate_between_both_directions():
    packets = framing.build_tx(PICTURE, KEY, IV)
    both_ways = framing.wire_bytes(packets) + framing.wire_bytes(gcm_model.simulate(packets))
    assert timed("fx2")[0] == pytest.approx(both_ways / emulator.FX2_SHARED_RATE, rel=0.01)


def test_full_duplex_links_overlap_the_two_directions():
    packets = framing.build_tx(PICTURE, KEY, IV)
    both_ways = framing.wire_bytes(packets) + framing.wire_bytes(gcm_model.simulate(packets))
    rate = emulator.profile_of("spi30").rate
    assert timed("spi30")[0] < 0.6 * both_ways / rate


def test_fx2_beats_the_other_links():
    assert timed("fx2")[0] < timed("spi30")[0] < timed("uart12m")[0]


def test_every_burst_waits_a_round_trip():
    data = bytes(240 * BURST_MESSAGES)
    client = emulator.EmulatedClient(Profile(1e12, round_trip_s=1e-3), clock=VirtualClock())
    stream = framing.build_tx(data, KEY, IV)
    links.transfer(client, stream, window=8)
    assert client._clock.moment == pytest.approx(4e-3, rel=0.01)


def test_bursts_behind_schedule_are_counted():
    class Slow(VirtualClock):
        def now(self):
            self.moment += 1.0
            return self.moment

    client = emulator.EmulatedClient(Profile(1e12), clock=Slow())
    links.transfer(client, framing.build_tx(bytes(16), KEY, IV))
    assert client.late > 0


def test_channel_says_it_is_not_hardware():
    channel = links.open_channel("fx2", "emu", links.Options(), KEY)
    assert "không phải phần cứng" in channel.label
    assert channel.is_model


def test_channel_answers_through_transfer():
    channel = links.open_channel("fx2", "emu", links.Options(), KEY)
    packets = framing.build_tx(bytes(32), KEY, IV)
    assert channel.exchange(packets).responses == gcm_model.simulate(packets)


def test_no_pending_reply_is_a_timeout():
    with pytest.raises(TimeoutError):
        emulator.EmulatedClient(Profile(1e6), clock=VirtualClock()).receive_packet()


def test_the_remote_model_answers_like_the_local_one():
    client = emulator.open_remote("fx2")
    packets = framing.build_tx(bytes(240 * 40), KEY, IV)
    assert links.transfer(client, packets) == gcm_model.simulate(packets)
    client.close()
