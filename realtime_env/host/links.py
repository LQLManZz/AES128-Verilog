"""The links to the IP: what each --link means, and one way to exchange packets over any of them."""

import time
from dataclasses import dataclass
from typing import Callable, List, Optional

from . import framing, gcm_model, run_log
from .packet_file import Packet
from .protocol import (
    BURST_MESSAGES, CMD_ACKS, CMD_LOAD_PLAINTEXT, CMD_NAMES, CMD_START_DECRYPT, CMD_START_ENCRYPT, MAX_DATA_BYTES,
    RESP_AUTH_TAG, RESP_CIPHERTEXT, RESP_NAMES, RESP_VERIFY_RESULT, build_packet,
)

_ENCRYPT_RESPONSES = (RESP_CIPHERTEXT, RESP_AUTH_TAG)
_DECRYPT_RESPONSES = (RESP_CIPHERTEXT, RESP_AUTH_TAG, RESP_VERIFY_RESULT)
_REJECTED_RESPONSES = (RESP_AUTH_TAG, RESP_VERIFY_RESULT)  # The IP withheld the plaintext
_RX_BUFFER_BYTES = 1 << 16  # Must hold a whole window of replies while the host is still writing
# The FT4232HL holds 2 KB per channel and has no flow control towards the FPGA: whatever the USB driver
# has not fetched beyond that is lost (CE_OVERRUN). Measured on the kit: a 32-message burst lost 1-2 KB
# in 16 of 40 runs of a 512x512 image, this budget in none of 60, at the same speed
UART_RX_BUDGET = 1900
# The FX2LP and the FPGA both stop the sender when full, and fx2_link fetches EP6 on its own thread
FX2_RX_BUDGET = 1 << 30
FT245_RX_BUDGET = FX2_RX_BUDGET  # Same for the FT232H FIFO modes and ft245_link
# soc, socsw: TCP stops the kit while the PC is still sending, so unread replies must fit the socket buffers
TCP_RX_BUDGET = 1 << 20
_START_REPLY_BYTES = 2 + MAX_DATA_BYTES + 2 + 16 + 2 + 1  # CIPHERTEXT, AUTH_TAG and VERIFY_RESULT at most
MAX_REPORTED_DIFFERENCES = 5


@dataclass(frozen=True)
class Preset:
    """One --link choice."""
    label: str
    transport: str  # "uart", "fx2", "ft232h" (SPI), "ft245" or "ft245a" (FT232H FIFO, sync or async), "tcp" (SoC)
    baud: int = 0
    uart_clk_mhz: float = 0.0  # Non-zero: UART on its own clock, as in aes_uart_12m_top
    sclk_mhz: float = 0.0
    tcp_port: int = 0  # "tcp": port of kit/soc_server on the kit's Linux


LINKS = {
    "uart12m": Preset("UART 12 Mbaud", "uart", baud=12_000_000, uart_clk_mhz=120.0),
    "fx2": Preset("USB 2.0 qua FX2LP (CY7C68013A)", "fx2"),
    "spi30": Preset("SPI 30 MHz qua FT232H", "ft232h", sclk_mhz=30.0),
    "ft245": Preset("USB 2.0 qua FT232H, FIFO đồng bộ 60 MHz", "ft245"),
    "ft245a": Preset("USB 2.0 qua FT232H, FIFO bất đồng bộ", "ft245a"),
    "soc": Preset("SoC: IP AES-GCM qua FIC0, LAN", "tcp", tcp_port=5000),
    "socsw": Preset("SoC: phần mềm trên RISC-V U54 (OpenSSL, golden), LAN", "tcp", tcp_port=5001),
}


@dataclass
class Options:
    """Where the hardware of a link is."""
    window: int = BURST_MESSAGES
    port: Optional[str] = None
    timeout: float = 3.0
    ftdi_url: str = "ftdi://ftdi:232h/1"
    fx2_id: str = "04b4:8613"
    soc_host: str = "169.254.36.90"


@dataclass
class Exchange:
    responses: List[Packet]
    elapsed_s: float
    note: str = ""


def load_client_class() -> type:
    # Imported here because uart_client.py exits when pyserial is missing.
    from .uart_client import AesGcmUartClient
    return AesGcmUartClient


def open_client(key: bytes, port: Optional[str], baud: int, timeout: float):
    variant = "aes128" if len(key) == 16 else "aes256"
    client = load_client_class()(port=port, baudrate=baud, timeout=timeout, variant=variant)
    if hasattr(client.ser, "set_buffer_size"):  # Windows only
        client.ser.set_buffer_size(rx_size=_RX_BUFFER_BYTES)
    run_log.event("port", f"mở {client.port} @ {baud} baud, {variant}, resync xong, timeout {timeout} s")
    return client


def read_reply(receive: Callable[[], Packet], cmd: int) -> List[Packet]:
    """Reads the complete answer to one command through `receive`."""
    if cmd in CMD_ACKS:
        expected = (CMD_ACKS[cmd],)
    else:
        expected = _DECRYPT_RESPONSES if cmd == CMD_START_DECRYPT else _ENCRYPT_RESPONSES

    responses = []
    position = 0
    while position < len(expected):
        got, data = receive()
        if cmd == CMD_START_DECRYPT and not responses and got == RESP_AUTH_TAG:
            expected = _REJECTED_RESPONSES
        if got == RESP_CIPHERTEXT and responses and responses[-1][0] == RESP_CIPHERTEXT:
            responses.append((got, data))  # soc, socsw: a message longer than one packet
            continue
        want = expected[position]
        if got != want:
            raise ValueError(f"expected {RESP_NAMES[want]}, received "
                             f"{RESP_NAMES.get(got, 'UNKNOWN')} (0x{got:02X}) {data.hex()}")
        responses.append((got, data))
        position += 1
    return responses


def read_replies(receive: Callable[[], Packet], group: List[Packet], first_chunk: int = 0,
                 on_chunk: Optional[Callable[[int], None]] = None) -> List[Packet]:
    """Reads the answers to a group of commands, naming the chunk and command that failed."""
    responses = []
    chunk = first_chunk
    for cmd, _ in group:
        try:
            responses += read_reply(receive, cmd)
        except (ValueError, TimeoutError) as error:
            raise type(error)(f"Chunk {chunk}, {CMD_NAMES[cmd]}: {error}") from error
        if cmd in (CMD_START_ENCRYPT, CMD_START_DECRYPT):
            chunk += 1
            if on_chunk:
                on_chunk(chunk)
    return responses


def transfer(client, packets: List[Packet], on_chunk: Optional[Callable[[int], None]] = None,
             window: int = BURST_MESSAGES) -> List[Packet]:
    """Sends up to `window` messages at once, then reads all their answers.

    The RX FIFO of aes_gcm_engine holds what arrives while a message is running, so the
    host has no need to wait for each ACK. A window of 1 is stop-and-wait, for debugging.
    Any client with send_stream() and receive_packet() works: a serial port, the FX2LP or the emulator.
    """
    responses = []
    chunk = 0
    for group in framing.batches(packets, window):
        client.send_stream(b"".join(build_packet(cmd, payload) for cmd, payload in group))
        replies = read_replies(client.receive_packet, group, chunk, on_chunk)
        chunk += sum(cmd in (CMD_START_ENCRYPT, CMD_START_DECRYPT) for cmd, _ in group)
        responses += replies
    return responses


def reply_bytes(packets: List[Packet]) -> int:
    """Most bytes the IP can answer to these packets."""
    # Each LOAD_PLAINTEXT past the first of a message (soc, socsw only) adds one more CIPHERTEXT
    extra = max(0, sum(cmd == CMD_LOAD_PLAINTEXT for cmd, _ in packets)
                - sum(cmd in (CMD_START_ENCRYPT, CMD_START_DECRYPT) for cmd, _ in packets))
    return sum(2 if cmd in CMD_ACKS else _START_REPLY_BYTES for cmd, _ in packets) + extra * (2 + MAX_DATA_BYTES)


def stream(client, packets: List[Packet], on_chunk: Optional[Callable[[int], None]] = None,
           window: int = BURST_MESSAGES, budget: int = UART_RX_BUDGET) -> List[Packet]:
    """Like transfer(), but sends the next message as soon as one is answered, for the UART of the kit.

    At most `window` messages and `budget` bytes of replies are ever unread, so the FT4232HL never
    has to hold more than its buffer while the USB driver is late, and the line still never runs dry.
    """
    units = [[packet] for packet in packets] if window == 1 else list(framing.messages(packets))
    responses = []
    sent = unread = chunk = 0
    for index, unit in enumerate(units):
        burst = []
        while sent < len(units) and (sent == index or (sent - index < window
                                                       and unread + reply_bytes(units[sent]) <= budget)):
            burst += units[sent]
            unread += reply_bytes(units[sent])
            sent += 1
        if burst:
            client.send_stream(b"".join(build_packet(cmd, payload) for cmd, payload in burst))
        responses += read_replies(client.receive_packet, unit, chunk, on_chunk)
        unread -= reply_bytes(unit)
        chunk += sum(cmd in (CMD_START_ENCRYPT, CMD_START_DECRYPT) for cmd, _ in unit)
    return responses


def compare_with_model(packets: List[Packet], responses: List[Packet]) -> List[str]:
    """Lists every chunk where the board and the software model disagree."""
    expected = framing.split_rx(gcm_model.simulate(packets))
    actual = framing.split_rx(responses)
    if len(expected) != len(actual):
        return [f"board answered {len(actual)} chunks, model {len(expected)}"]

    def verdict(reply: framing.Reply) -> str:
        return "PASS" if reply.verified else "FAIL"

    differences = []
    for chunk, (want, got) in enumerate(zip(expected, actual)):
        if got.data != want.data:
            differences.append(f"chunk {chunk}: data differs")
        if got.tag != want.tag:
            differences.append(f"chunk {chunk}: tag differs (board {got.tag.hex()}, model {want.tag.hex()})")
        if got.verified != want.verified:
            differences.append(f"chunk {chunk}: verify differs (board {verdict(got)}, model {verdict(want)})")
    return differences


class ModelChannel:
    label = "software model (gcm_model), không phải RTL"
    is_model = True

    def exchange(self, packets: List[Packet], name: str = "", on_chunk=None) -> Exchange:
        started = time.perf_counter()
        responses = gcm_model.simulate(packets)
        return Exchange(responses, time.perf_counter() - started)

    def reset(self) -> None:
        """Nothing to put back in step: no wire."""

    def close(self) -> None:
        pass


class RtlChannel:
    is_model = False

    def __init__(self, preset: Preset, window: int):
        from . import rtl_sim  # It imports this module
        self._rtl_sim = rtl_sim
        link = {"uart": "uart", "fx2": "fx2", "ft245": "ft245", "ft245a": "ft245a"}.get(preset.transport, "spi")
        self._config = rtl_sim.SimConfig(link, preset.sclk_mhz or rtl_sim.SimConfig.sclk_mhz,
                                         preset.baud or rtl_sim.SimConfig.baud, window, preset.uart_clk_mhz)
        self.label = f"RTL QuestaSim, không phải board | {self._config.describe()}, burst {window} message"

    def exchange(self, packets: List[Packet], name: str = "rtl", on_chunk=None) -> Exchange:
        result = self._rtl_sim.run_stream(packets, name, self._config)
        status = f"STATUS 0x{result.statuses[-1]:02X} | " if result.statuses else ""
        return Exchange(result.responses, result.elapsed_s, f"{status}{result.frames} frame, thời gian mô phỏng")

    def reset(self) -> None:
        """Each run starts a fresh simulation."""

    def close(self) -> None:
        pass


class HardwareChannel:
    """A real board. `send` plays one stream through `client`, which is closed with the channel."""

    is_model = False

    def __init__(self, label: str, client, send: Callable):
        self.label = f"phần cứng | {label}"
        self._client = client
        self._send = send

    def exchange(self, packets: List[Packet], name: str = "", on_chunk=None) -> Exchange:
        started = time.perf_counter()
        responses = self._send(self._client, packets, on_chunk)
        return Exchange(responses, time.perf_counter() - started, "thời gian thật")

    def reset(self) -> None:
        """After a failed exchange: puts the FPGA parser back to idle and drops stale bytes, where the client can."""
        resync = getattr(self._client, "resync_hardware", None)
        if resync is not None:
            resync()
            run_log.event("port", "resync sau lỗi đường truyền")

    def close(self) -> None:
        self._client.close()


class EmulatedChannel:
    """The software model behind the real transfer(), answering on the schedule of the link."""

    is_model = True  # The bytes are the model's, so comparing against it proves nothing

    def __init__(self, preset: Preset, client, window: int):
        self.label = f"giả lập theo số đo, không phải phần cứng | {preset.label}, burst {window} message"
        self._client = client
        self._window = window

    @property
    def late(self) -> int:
        return self._client.late

    def exchange(self, packets: List[Packet], name: str = "", on_chunk=None) -> Exchange:
        started = time.perf_counter()
        responses = transfer(self._client, packets, on_chunk, self._window)
        return Exchange(responses, time.perf_counter() - started, "thời gian giả lập")

    def reset(self) -> None:
        """The emulator answers every exchange in full: nothing to resync."""

    def close(self) -> None:
        self._client.close()


def open_channel(link: str, sim: Optional[str], options: Options, key: bytes):
    """Opens what --link and --sim name. `key` only tells the UART client its key size."""
    preset = LINKS[link]
    window = options.window
    if preset.transport == "tcp" and sim in ("rtl", "emu"):
        raise ValueError(f"{link} chạy trên kit, không có mô phỏng RTL hay emu: bỏ --sim hoặc dùng --sim model")
    if sim == "model":
        return ModelChannel()
    if sim == "rtl":
        return RtlChannel(preset, window)
    if sim == "emu":
        from . import emulator  # It imports this module
        return EmulatedChannel(preset, emulator.open_remote(link), window)

    if preset.transport == "uart":
        client = open_client(key, options.port, preset.baud, options.timeout)
        return HardwareChannel(f"{preset.label}, {client.port}", client,
                               lambda client, packets, on_chunk: stream(client, packets, on_chunk, window))
    if preset.transport == "fx2":
        from . import fx2_link
        client = fx2_link.open_link(options.fx2_id, options.timeout)
        run_log.event("port", f"FX2LP {options.fx2_id}, firmware slave FIFO đã nạp, timeout {options.timeout} s")
        return HardwareChannel(f"{preset.label}, {options.fx2_id}", client,
                               lambda client, packets, on_chunk: stream(client, packets, on_chunk, window,
                                                                        FX2_RX_BUDGET))

    if preset.transport == "tcp":
        from . import soc_link
        client = soc_link.SocLink(options.soc_host, preset.tcp_port, options.timeout)
        run_log.event("port", f"soc_server {client.port}, timeout {options.timeout} s")
        return HardwareChannel(f"{preset.label}, {client.port}", client,
                               lambda client, packets, on_chunk: soc_link.exchange_bulk(client, packets, on_chunk,
                                                                                        window))

    if preset.transport in ("ft245", "ft245a"):
        from . import ft245_link
        sync = preset.transport == "ft245"
        client = ft245_link.open_link(options.ftdi_url, sync, options.timeout)
        run_log.event("port", f"FT232H {options.ftdi_url}, FIFO {'đồng bộ' if sync else 'bất đồng bộ'}, "
                              f"timeout {options.timeout} s")
        return HardwareChannel(f"{preset.label}, {options.ftdi_url}", client,
                               lambda client, packets, on_chunk: stream(client, packets, on_chunk, window,
                                                                        FT245_RX_BUDGET))

    from . import spi_link
    client = spi_link.Ft232hLink(options.ftdi_url, int(preset.sclk_mhz * 1e6))

    def play_spi(ftdi, packets, on_chunk):
        return spi_link.transfer_spi(ftdi, packets, on_chunk, options.window)

    return HardwareChannel(f"{preset.label}, {options.ftdi_url}", client, play_spi)
