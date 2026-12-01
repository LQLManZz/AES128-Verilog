"""Talks to the FPGA through an FT232H in FT245 FIFO mode: synchronous (60 MHz CLKOUT, rtl
ft245_sync_link.sv) or asynchronous (rtl ft245_async_link.sv). Same packets as every other link.

Both modes need the FT232H EEPROM set to "245 FIFO" and ACBUS5/6 left tristate (FT_PROG), and on
Windows the WinUSB driver (Zadig), as for spi30. See docs/ft232h_interfaces.md.
"""

import os
import threading
import time
from typing import Optional, Tuple

READ_BYTES = 1 << 16
CHUNK_BYTES = 1 << 16
LATENCY_MS = 1          # Short packets the FPGA did not flush with SIWU# wait at most this long
SETTLE_S = 0.02         # Sync: the CLKOUT watchdog resets the engine. Async: its parser times out (10 ms)
DRAIN_READS = 20
DRIVER_HINT = "Cắm FT232H, rồi dùng Zadig cài WinUSB cho nó (0403:6014): driver COM của FTDI giữ nó khỏi libusb"


class Ft245Link:
    """Packet stream with the methods of the UART client. A thread keeps reading the FT232H.

    Both directions stop in hardware when full (RXF#/TXE# and USB NAK), so nothing is lost when the
    host is late; the thread only keeps the FPGA from waiting on a full FT232H TX buffer.
    """

    def __init__(self, ftdi, sync: bool, timeout: float = 3.0):
        self._ftdi = ftdi
        self._timeout = timeout
        self._pending = bytearray()
        self._lock = threading.Condition()
        self._error: Optional[BaseException] = None
        self._stop = threading.Event()

        mode = type(ftdi).BitMode
        ftdi.set_latency_timer(max(LATENCY_MS, getattr(type(ftdi), "LATENCY_MIN", LATENCY_MS)))
        ftdi.read_data_set_chunksize(CHUNK_BYTES)
        ftdi.write_data_set_chunksize(CHUNK_BYTES)
        # RESET leaves the EEPROM mode, asynchronous FIFO; CLKOUT stops and the FPGA resets its engine
        ftdi.set_bitmode(0xFF, mode.RESET)
        time.sleep(SETTLE_S)
        ftdi.purge_buffers()
        if sync:
            ftdi.set_bitmode(0xFF, mode.SYNCFF)
        time.sleep(SETTLE_S)
        self._drain()
        self._reader = threading.Thread(target=self._read_loop, name="ft245-read", daemon=True)
        self._reader.start()

    def _drain(self) -> None:
        """Drops what an earlier run left on the way back."""
        for _ in range(DRAIN_READS):
            if not self._ftdi.read_data(READ_BYTES):
                return

    def _read_loop(self) -> None:
        while not self._stop.is_set():
            try:
                data = self._ftdi.read_data(READ_BYTES)
            except Exception as error:  # noqa: BLE001 - pyftdi raises FtdiError and USBError
                with self._lock:
                    self._error = error
                    self._lock.notify_all()
                return
            if data:
                with self._lock:
                    self._pending += data
                    self._lock.notify_all()

    def send_stream(self, data: bytes) -> None:
        deadline = time.monotonic() + self._timeout
        sent = 0
        while sent < len(data):
            try:
                sent += self._ftdi.write_data(data[sent:sent + CHUNK_BYTES])
            except Exception as error:  # noqa: BLE001
                raise OSError(f"FT232H write failed: {error}") from error
            if time.monotonic() > deadline and sent < len(data):
                raise TimeoutError(f"FT232H took {sent} of {len(data)} bytes in {self._timeout} s: "
                                   "is the FPGA programmed with the FT245 bitstream of this mode?")

    def _take(self, count: int) -> bytes:
        deadline = time.monotonic() + self._timeout
        with self._lock:
            while len(self._pending) < count:
                if self._error:
                    raise OSError(f"FT232H read failed: {self._error}")
                left = deadline - time.monotonic()
                if left <= 0:
                    raise TimeoutError(f"No reply from the FPGA through the FT232H within {self._timeout} s")
                self._lock.wait(left)
            data = bytes(self._pending[:count])
            del self._pending[:count]
            return data

    def receive_packet(self) -> Tuple[int, bytes]:
        cmd, length = self._take(2)
        return cmd, self._take(length)

    def close(self) -> None:
        self._stop.set()
        self._reader.join(1.0)
        try:
            self._ftdi.set_bitmode(0xFF, type(self._ftdi).BitMode.RESET)
        finally:
            self._ftdi.close()


def use_bundled_libusb() -> None:
    """pyftdi asks pyusb for libusb-1.0.dll by name, which Windows does not have: point it at libusb-package's."""
    try:
        import libusb_package
    except ImportError:
        return
    path = libusb_package.get_library_path()
    if path and str(path.parent) not in os.environ.get("PATH", "").split(os.pathsep):
        os.environ["PATH"] = str(path.parent) + os.pathsep + os.environ.get("PATH", "")


def open_link(url: str = "ftdi://ftdi:232h/1", sync: bool = True, timeout: float = 3.0) -> Ft245Link:
    try:
        from pyftdi.ftdi import Ftdi
    except ImportError as error:
        raise OSError("pyftdi is not installed: pip install pyftdi") from error
    from pyftdi.usbtools import UsbToolsError
    use_bundled_libusb()
    ftdi = Ftdi()
    try:
        ftdi.open_from_url(url)
    except UsbToolsError as error:  # Not an OSError: the CLI would print a traceback
        raise OSError(f"{error}. {DRIVER_HINT}") from error
    try:
        return Ft245Link(ftdi, sync, timeout)
    except BaseException:
        ftdi.close()
        raise
