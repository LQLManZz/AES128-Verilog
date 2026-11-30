"""Talks to the FPGA through a CY7C68013A (FX2LP) in slave FIFO mode: EP2 OUT carries the packets in,
EP6 IN brings the replies back. See rtl/common/fx2_fifo_link.sv and host/fx2_firmware.py.

Windows needs the WinUSB driver on the FX2LP (Zadig, VID:PID 04B4:8613), pyusb, and a libusb DLL
(pip install pyusb libusb-package).
"""

import threading
import time
from typing import Optional, Tuple

from . import fx2_firmware

DEFAULT_ID = "04b4:8613"    # FX2LP without firmware: its built-in descriptors
EP_OUT = 0x02
EP_IN = 0x86
INTERFACE, ALT_SETTING = 0, 1  # Bulk EP2/EP6 at 512 B in the default descriptors
READ_BYTES = 1 << 16        # A short packet (PKTEND) ends a read early
WRITE_BYTES = 1 << 16
POLL_MS = 100               # Read timeout of the reader thread: how fast close() takes effect
SETTLE_S = 0.05             # The firmware sets up the FIFOs, then the engine leaves reset
DRAIN_READS = 20


def parse_id(text: str) -> Tuple[int, int]:
    vendor, product = text.split(":")
    return int(vendor, 16), int(product, 16)


def _usb_timeout(error) -> bool:
    # pyusb raises USBTimeoutError (a USBError) from 1.2 on; errno 110 / 10060 before
    return type(error).__name__ == "USBTimeoutError" or getattr(error, "errno", None) in (110, 10060, 116)


def find_device(device_id: str = DEFAULT_ID):
    try:
        import usb.core
    except ImportError as error:
        raise OSError("pyusb is not installed: pip install pyusb libusb-package") from error
    backend = None
    try:
        import libusb_package  # Ships libusb-1.0.dll, which Windows does not have
        backend = libusb_package.get_libusb1_backend()
    except ImportError:
        pass
    vendor, product = parse_id(device_id)
    device = usb.core.find(idVendor=vendor, idProduct=product, backend=backend)
    if device is None:
        raise OSError(f"No FX2LP at {device_id}: plug it in, install WinUSB on it with Zadig, "
                      "and remove the EEPROM jumper if the board renumerates with its own firmware")
    return device


class Fx2Link:
    """Packet stream with the methods of the UART client. A thread keeps fetching EP6 IN.

    Both directions have flow control (the FX2LP NAKs, the FPGA waits), so nothing is lost when the
    host is late; the thread only keeps the engine from waiting on a full EP6.
    """

    def __init__(self, device, timeout: float = 3.0, load_firmware: bool = True):
        self._device = device
        self._timeout = timeout
        self._pending = bytearray()
        self._lock = threading.Condition()
        self._error: Optional[BaseException] = None
        self._stop = threading.Event()

        device.set_configuration()
        device.set_interface_altsetting(INTERFACE, ALT_SETTING)  # Before the firmware: it resets endpoints
        if load_firmware:
            fx2_firmware.load(device)
            time.sleep(SETTLE_S)
        self._drain()
        self._reader = threading.Thread(target=self._read_loop, name="fx2-ep6", daemon=True)
        self._reader.start()

    def _drain(self) -> None:
        """Drops what an earlier run left in EP6."""
        for _ in range(DRAIN_READS):
            try:
                if not self._device.read(EP_IN, READ_BYTES, 10):
                    return
            except Exception as error:  # noqa: BLE001 - pyusb raises USBError subclasses
                if _usb_timeout(error):
                    return
                raise

    def _read_loop(self) -> None:
        while not self._stop.is_set():
            try:
                data = self._device.read(EP_IN, READ_BYTES, POLL_MS)
            except Exception as error:  # noqa: BLE001
                if _usb_timeout(error):
                    continue
                with self._lock:
                    self._error = error
                    self._lock.notify_all()
                return
            if data:
                with self._lock:
                    self._pending += bytes(data)
                    self._lock.notify_all()

    def send_stream(self, data: bytes) -> None:
        timeout_ms = int(self._timeout * 1000)
        for start in range(0, len(data), WRITE_BYTES):
            chunk = data[start:start + WRITE_BYTES]
            try:
                written = self._device.write(EP_OUT, chunk, timeout_ms)
            except Exception as error:  # noqa: BLE001
                if _usb_timeout(error):
                    raise TimeoutError(f"FX2LP EP2 refused data for {self._timeout} s: "
                                       "is the FPGA programmed and the FX2LP firmware running?") from error
                raise
            if written != len(chunk):
                raise OSError(f"FX2LP took {written} of {len(chunk)} bytes")

    def _take(self, count: int) -> bytes:
        deadline = time.monotonic() + self._timeout
        with self._lock:
            while len(self._pending) < count:
                if self._error:
                    raise OSError(f"FX2LP EP6 read failed: {self._error}")
                left = deadline - time.monotonic()
                if left <= 0:
                    raise TimeoutError(f"No reply from the FPGA through the FX2LP within {self._timeout} s")
                self._lock.wait(left)
            data = bytes(self._pending[:count])
            del self._pending[:count]
            return data

    def receive_packet(self) -> Tuple[int, bytes]:
        cmd, length = self._take(2)
        return cmd, self._take(length)

    def close(self) -> None:
        self._stop.set()
        self._reader.join(POLL_MS / 1000 * 5)
        try:
            import usb.util
            usb.util.dispose_resources(self._device)
        except ImportError:
            pass


def open_link(device_id: str = DEFAULT_ID, timeout: float = 3.0) -> Fx2Link:
    return Fx2Link(find_device(device_id), timeout)
