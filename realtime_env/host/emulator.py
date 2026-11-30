"""Stands in for a board: the software model answers, on the schedule of the measured link.

The numbers come from the RTL runs in INSTRUCTIONS.md. On uart12m and spi30 the IP stays ahead of
the link (up to 80 MHz SCLK in simulation), so only the wire counts. On fx2 the engine itself is the
narrow part and handles one direction at a time, so both directions share one rate.
"""

import multiprocessing
import time
from collections import deque
from dataclasses import dataclass
from typing import Deque, Tuple

from . import gcm_model
from .links import LINKS, Preset
from .packet_file import Packet
from .protocol import parse_packets

_KB = 1024
_SPIN_S = 1e-3      # time.sleep overshoots on Windows, so the last millisecond is a busy wait
_LATE_S = 1e-3      # A burst this far behind its schedule counts as late
_REPLY_WAIT_S = 5.0

USB_RTT_S = 1e-3            # Assumed, never measured: the USB hop of every link

# Wire bytes that carry packets, fitted to the 64x64 image times of the RTL table
_EFFICIENCY = {"uart12m": 0.868, "spi30": 0.965}
# fx2: bytes in plus bytes out per second through aes_gcm_engine behind fx2_fifo_link,
# tb_fx2_stream with USB at 40 MB/s: 26 796 B in 2.262 ms for the 64x64 image
FX2_SHARED_RATE = 11.85e6
# ft245 / ft245a: the same, behind ft245_sync_link (engine on CLKOUT, 60 MHz) and ft245_async_link,
# tb_ft245_stream: 26 796 B in 1.239 ms and 4.067 ms for the 64x64 image
FT245_SHARED_RATES = {"ft245": 21.62e6, "ft245a": 6.59e6}


@dataclass(frozen=True)
class Profile:
    """One link as the emulator sees it."""
    rate: float                 # Packet bytes per second: each way, or both together when shared
    round_trip_s: float = 0.0   # Fixed latency of the host hop, once per burst
    shared: bool = False        # One direction at a time (fx2)


def profile_of(link: str, host_hop: bool = True) -> Profile:
    """`host_hop=False` keeps only the part the RTL covers, for checking against the RTL table."""
    preset: Preset = LINKS[link]
    trip = USB_RTT_S if host_hop else 0.0
    if preset.transport == "fx2":
        return Profile(FX2_SHARED_RATE, trip, shared=True)
    if link in FT245_SHARED_RATES:
        return Profile(FT245_SHARED_RATES[link], trip, shared=True)
    wire = preset.baud / 10 if preset.baud else preset.sclk_mhz * 1e6 / 8
    return Profile(wire * _EFFICIENCY[link], trip)


class RealClock:
    def now(self) -> float:
        return time.perf_counter()

    def wait_until(self, moment: float) -> None:
        left = moment - time.perf_counter()
        if left > _SPIN_S:
            time.sleep(left - _SPIN_S)
        while time.perf_counter() < moment:
            time.sleep(0)  # Keeps the window thread running


class VirtualClock:
    """Jumps to each deadline, so the schedule can be checked without the CPU time of the model."""

    def __init__(self):
        self.moment = 0.0

    def now(self) -> float:
        return self.moment

    def wait_until(self, moment: float) -> None:
        self.moment = max(self.moment, moment)


class EmulatedClient:
    """Has the methods of the hardware clients, so links.transfer() drives it unchanged."""

    def __init__(self, profile: Profile, clock=None):
        self._profile = profile
        self._clock = clock or RealClock()
        self._engine = gcm_model.Engine()
        self._replies: Deque[Tuple[float, Packet]] = deque()
        self._up_free = 0.0
        self._down_free = 0.0
        self.late = 0

    @property
    def pending(self) -> int:
        return len(self._replies)

    def send_stream(self, data: bytes) -> None:
        now = self._clock.now()
        trip = self._profile.round_trip_s
        rate = self._profile.rate
        for cmd, payload in parse_packets(data):
            self._up_free = max(now + trip / 2, self._up_free) + (2 + len(payload)) / rate
            for response in self._engine.answer(cmd, payload):
                size = 2 + len(response[1])
                if self._profile.shared:  # The reply holds up the next command
                    self._up_free += size / rate
                    self._down_free = self._up_free
                else:
                    self._down_free = max(self._up_free, self._down_free) + size / rate
                self._replies.append((self._down_free + trip / 2, response))

    def receive_packet(self) -> Packet:
        if not self._replies:
            raise TimeoutError("The emulated IP has no reply pending")
        due, response = self._replies.popleft()
        if not self._replies:  # Only the end of a burst matters, and each wait costs a turn for the GIL
            self.late += self._clock.now() > due + _LATE_S
            self._clock.wait_until(due)
        return response

    def close(self) -> None:
        pass


def open_client(link: str, host_hop: bool = True, clock=None) -> EmulatedClient:
    return EmulatedClient(profile_of(link, host_hop), clock)


def _serve(connection, profile: Profile) -> None:
    client = EmulatedClient(profile)
    connection.send(True)
    while True:
        try:
            data = connection.recv_bytes()
        except EOFError:
            return
        client.send_stream(data)
        replies = [client.receive_packet() for _ in range(client.pending)]
        connection.send((replies, client.late))


class RemoteClient:
    """EmulatedClient in its own process, where the FPGA would be.

    In this process the model would take about 9 ms of GIL per frame from the camera threads,
    which the kit never does, and the frame rate would measure the PC instead of the link.
    """

    def __init__(self, profile: Profile):
        self._connection, far = multiprocessing.Pipe()
        self._process = multiprocessing.get_context("spawn").Process(target=_serve, args=(far, profile), daemon=True)
        self._process.start()
        far.close()
        self._connection.recv()  # Importing takes a while, and must not count as link time
        self._replies: Deque[Packet] = deque()
        self.late = 0

    def send_stream(self, data: bytes) -> None:
        self._connection.send_bytes(data)

    def receive_packet(self) -> Packet:
        if not self._replies:
            if not self._connection.poll(_REPLY_WAIT_S):
                raise TimeoutError("The emulated IP has no reply pending")
            try:
                replies, self.late = self._connection.recv()
            except EOFError as error:
                raise OSError("The emulated IP stopped") from error
            self._replies.extend(replies)
        return self._replies.popleft()

    def close(self) -> None:
        self._connection.close()
        self._process.join(_REPLY_WAIT_S)


def open_remote(link: str) -> RemoteClient:
    return RemoteClient(profile_of(link))
