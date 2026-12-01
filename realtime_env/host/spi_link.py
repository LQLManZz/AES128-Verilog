"""Plays a TX stream to the FPGA over SPI, through an FT232H (see INSTRUCTIONS.md)."""

from typing import Callable, List, Optional

from .protocol import BURST_MESSAGES, CMD_START_DECRYPT, CMD_START_ENCRYPT

from . import framing, spi_frames, links
from .packet_file import Packet

READ_BYTES = 512
READ_RETRIES = 1000
FULL_DUPLEX_BYTES = 512  # Half of the FT232H's 1 KB buffer towards the PC


class Ft232hLink:
    """One spi_cs_n low period per frame, clocked in full-duplex pieces. pyftdi drives spi_cs_n."""

    def __init__(self, url: str, frequency: int):
        try:
            from pyftdi.spi import SpiController
        except ImportError as error:
            raise OSError("pyftdi is not installed: pip install pyftdi") from error
        from pyftdi.usbtools import UsbToolsError
        from .ft245_link import DRIVER_HINT, use_bundled_libusb
        use_bundled_libusb()
        self._controller = SpiController()
        try:
            self._controller.configure(url)
        except UsbToolsError as error:  # Not an OSError: the CLI would print a traceback
            raise OSError(f"{error}. {DRIVER_HINT}") from error
        self._port = self._controller.get_port(cs=0, freq=frequency, mode=0)

    def exchange(self, frame: bytes) -> bytes:
        # pyftdi writes a whole full-duplex piece before reading it back, and the FT232H holds only
        # 1 KB of replies: pieces that fit, with spi_cs_n held low across them, keep it one frame
        answer = bytearray()
        for start in range(0, len(frame), FULL_DUPLEX_BYTES):
            piece = frame[start:start + FULL_DUPLEX_BYTES]
            answer += self._port.exchange(piece, readlen=len(piece), start=start == 0,
                                          stop=start + len(piece) >= len(frame), duplex=True)
        return bytes(answer)

    def close(self) -> None:
        self._controller.terminate()


def transfer_spi(link, packets: List[Packet], on_chunk: Optional[Callable[[int], None]] = None,
                 window: int = BURST_MESSAGES, retries: int = READ_RETRIES) -> List[Packet]:
    """Sends up to `window` messages per DATA frame, reading replies on the same clocks.

    Each message answers slightly more than it sends, so READ frames collect the rest.
    """
    decoder = spi_frames.MisoDecoder()

    def exchange(frame: bytes) -> None:
        answer = link.exchange(frame)
        spi_frames.check_status(answer[0])
        decoder.feed(answer, skip_status=True)

    def receive() -> Packet:
        for _ in range(retries):
            if decoder.packets:
                return decoder.packets.pop(0)
            exchange(spi_frames.read_frame(READ_BYTES))
        raise TimeoutError(f"No reply after {retries} read frames")

    link.exchange(spi_frames.CLEAR_FRAME)  # Whatever an aborted run left behind
    responses = []
    chunk = 0
    for group in framing.batches(packets, window):
        exchange(spi_frames.data_frame(group))
        responses += links.read_replies(receive, group, chunk, on_chunk)
        chunk += sum(cmd in (CMD_START_ENCRYPT, CMD_START_DECRYPT) for cmd, _ in group)
    return responses
