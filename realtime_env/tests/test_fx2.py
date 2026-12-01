"""FX2LP link: the 8051 program, the loader, and the host side against a fake FX2LP running the model."""

import threading

import pytest

from host import framing, fx2_firmware, fx2_link, gcm_model, links
from host.protocol import parse_packets

KEY = bytes(range(32))
IV = bytes(range(12))


def run_8051(code: bytes, max_steps: int = 10_000):
    """Executes the opcodes assemble() emits; returns the XDATA writes in order, the SFRs, and the loop address."""
    xdata, sfr = [], {}
    pc = dptr = acc = 0
    for _ in range(max_steps):
        op = code[pc]
        if op == 0x90:
            dptr = code[pc + 1] << 8 | code[pc + 2]
            pc += 3
        elif op == 0x74:
            acc = code[pc + 1]
            pc += 2
        elif op == 0xF0:
            xdata.append((dptr, acc))
            pc += 1
        elif op == 0x00:
            pc += 1
        elif op == 0x75:
            sfr[code[pc + 1]] = code[pc + 2]
            pc += 3
        elif op == 0x80:
            target = pc + 2 + (code[pc + 1] - 256 if code[pc + 1] > 127 else code[pc + 1])
            if target == pc:
                return xdata, sfr, pc
            pc = target
        else:
            raise AssertionError(f"unexpected opcode {op:02X} at {pc:04X}")
    raise AssertionError("the program never reached its loop")


def test_firmware_writes_every_register_in_order_then_raises_ready():
    xdata, sfr, loop = run_8051(fx2_firmware.assemble())
    assert xdata == [(register, value) for register, value, _ in fx2_firmware.REGISTER_WRITES]
    assert sfr == {fx2_firmware.IOA: 0x80, fx2_firmware.OEA: 0x80}
    assert loop == len(fx2_firmware.assemble()) - 2


def test_firmware_sets_up_the_slave_fifo_the_rtl_expects():
    writes = dict((register, value) for register, value, _ in fx2_firmware.REGISTER_WRITES)
    assert writes[fx2_firmware.IFCONFIG] == 0x03       # External IFCLK, synchronous, slave FIFO
    assert writes[fx2_firmware.EP2FIFOCFG] == 0x10     # AUTOOUT, 8-bit
    assert writes[fx2_firmware.EP6FIFOCFG] == 0x08     # AUTOIN, 8-bit, no zero-length packets
    assert writes[fx2_firmware.PINFLAGSAB] == 0xE8     # FLAGA = EP2 empty, FLAGB = EP6 full
    assert writes[fx2_firmware.FIFOPINPOLAR] == 0x00   # Active low, as fx2_fifo_link drives them


def test_buffers_are_armed_between_the_two_ep2fifocfg_writes():
    order = [(register, value) for register, value, _ in fx2_firmware.REGISTER_WRITES]
    off = order.index((fx2_firmware.EP2FIFOCFG, 0x00))
    on = order.index((fx2_firmware.EP2FIFOCFG, 0x10))
    assert order[off + 1:on] == [(fx2_firmware.OUTPKTEND, 0x82)] * 2


def test_intel_hex_checksums_and_covers_the_code():
    code = fx2_firmware.assemble()
    lines = fx2_firmware.intel_hex(code).split()
    data = bytearray()
    for line in lines:
        record = bytes.fromhex(line[1:])
        assert sum(record) & 0xFF == 0
        if record[3] == 0:
            data += record[4:-1]
    assert bytes(data) == code and lines[-1] == ":00000001FF"


class FakeTimeout(Exception):
    """Named like pyusb's, which is what fx2_link looks for."""


FakeTimeout.__name__ = "USBTimeoutError"


class FakeFx2:
    """EP2 OUT feeds the software model; its answers wait in EP6 IN, read in USB packets."""

    def __init__(self, leftover: bytes = b""):
        self.calls = []
        self.engine = gcm_model.Engine()
        self.ep6 = bytearray(leftover)
        self.lock = threading.Lock()
        self.cpu_reset = None
        self.ram = bytearray(0x4000)
        self.silent = False
        self._ctx = self  # usb.util.dispose_resources(device), when pyusb is installed, calls device._ctx.dispose

    def dispose(self, device):
        self.calls.append("dispose")

    def set_configuration(self):
        self.calls.append("configuration")

    def set_interface_altsetting(self, interface, alternate):
        self.calls.append(("altsetting", interface, alternate))

    def ctrl_transfer(self, request_type, request, value, index, data, timeout):
        assert (request_type, request, index) == (0x40, fx2_firmware.FIRMWARE_LOAD, 0)
        if value == fx2_firmware.CPUCS:
            self.cpu_reset = data[0]
            self.calls.append(("cpucs", data[0]))
        else:
            assert self.cpu_reset == 1, "code written while the 8051 runs"
            self.ram[value:value + len(data)] = data
        return len(data)

    def write(self, endpoint, data, timeout):
        assert endpoint == fx2_link.EP_OUT
        if not self.silent:
            replies = [r for cmd, payload in parse_packets(bytes(data)) for r in self.engine.answer(cmd, payload)]
            with self.lock:
                for cmd, payload in replies:
                    self.ep6 += bytes([cmd, len(payload)]) + payload
        return len(data)

    def read(self, endpoint, size, timeout):
        assert endpoint == fx2_link.EP_IN
        with self.lock:
            if not self.ep6:
                raise FakeTimeout()
            take = min(size, 512)
            data = bytes(self.ep6[:take])
            del self.ep6[:take]
        return data



def test_open_sets_the_interface_before_loading_the_firmware():
    device = FakeFx2()
    link = fx2_link.Fx2Link(device, timeout=1.0)
    link.close()
    assert device.calls[:4] == ["configuration", ("altsetting", 0, 1), ("cpucs", 1), ("cpucs", 0)]
    code = fx2_firmware.assemble()
    assert bytes(device.ram[:len(code)]) == code


def test_stream_through_the_fx2_matches_the_model():
    device = FakeFx2()
    link = fx2_link.Fx2Link(device, timeout=2.0)
    packets = framing.build_tx(bytes(range(256)) * 20, KEY, IV, aad=bytes(16))
    try:
        responses = links.stream(link, packets, window=32, budget=links.FX2_RX_BUDGET)
    finally:
        link.close()
    assert responses == gcm_model.simulate(packets)


def test_leftover_replies_of_an_earlier_run_are_dropped():
    device = FakeFx2(leftover=b"\x90\x10" + bytes(16))
    link = fx2_link.Fx2Link(device, timeout=2.0)
    packets = framing.build_tx(bytes(32), KEY, IV)
    try:
        assert links.stream(link, packets) == gcm_model.simulate(packets)
    finally:
        link.close()


def test_no_reply_is_a_timeout():
    device = FakeFx2()
    device.silent = True
    link = fx2_link.Fx2Link(device, timeout=0.2)
    link.send_stream(b"\x01\x20" + KEY)
    with pytest.raises(TimeoutError, match="FX2LP"):
        link.receive_packet()
    link.close()


def test_device_id_parses_as_hex():
    assert fx2_link.parse_id("04b4:8613") == (0x04B4, 0x8613)


def test_missing_pyusb_or_device_is_an_os_error(monkeypatch):
    import builtins
    real_import = builtins.__import__

    def no_usb(name, *args, **kwargs):
        if name.startswith("usb"):
            raise ImportError(name)
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_usb)
    with pytest.raises(OSError, match="pyusb"):
        fx2_link.find_device()
