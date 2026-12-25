import pytest

from host import cli, links, run_log
from host.showcase import frame, metrics, relay, scene_call, scene_firmware, scene_meter


@pytest.fixture
def net():
    """A relay machine on an ephemeral port of this PC, and the showcase's wire to it."""
    lines = []
    server = relay.RelayServer(relay.Relay(lines.append, clock=lambda: 0.0), "127.0.0.1", 0)
    wire = relay.RelayWire("127.0.0.1", server.port)
    yield server.relay, wire, lines
    wire.close()
    server.close()


def record(counter, body=b"\x11" * 32):
    return bytes([0x30]) + b"DEV-0001" + counter.to_bytes(4, "big") + b"\x00\x20\x01" + body


def test_the_relay_forwards_untouched_and_applies_each_attack_once():
    lines = []
    middle = relay.Relay(lines.append, clock=lambda: 0.0)
    batch = [record(1), record(2), record(3)]
    assert middle.forward("call", batch) == [batch]
    middle.request("flip")
    flipped, = middle.forward("call", batch)
    assert flipped[0] != batch[0] and flipped[0][:16] == batch[0][:16] and flipped[1:] == batch[1:]
    middle.request("drop", "call")
    assert middle.forward("call", batch) == [[batch[0], batch[2]]]
    middle.request("replay", "call")
    assert middle.forward("call", [record(4)])[1] == batch  # The oldest it kept
    middle.request("inject")
    forwarded, forged = middle.forward("call", [record(5)])
    assert relay.counter_of(forged[0]) == 1005 and forged[0][:9] == record(5)[:9] and len(forged[0]) == len(record(5))
    assert middle.forward("call", batch) == [batch] and middle.forwarded == 14
    assert sum(line.startswith("[tấn công]") for line in lines) == 4


def test_an_attack_waits_for_its_topic_and_a_replay_for_history():
    middle = relay.Relay(lambda line: None, clock=lambda: 0.0)
    middle.request("flip", "firmware")
    assert middle.forward("call", [record(1)]) == [[record(1)]]
    middle.request("replay", "meter-up")
    assert middle.forward("meter-up", [record(1)]) == [[record(1)]]  # Nothing seen yet: waits for the next batch
    assert len(middle.forward("meter-up", [record(2)])) == 2
    assert middle.forward("firmware", [record(1)])[0][0] != record(1)
    with pytest.raises(ValueError):
        middle.request("explode")


def test_the_relay_console():
    middle = relay.Relay(lambda line: None)
    server = type("Server", (), {"relay": middle})()
    out = []
    answers = iter(["", "help", "quiet", "flip call", "nope", "quit"])
    assert relay.relay_console(server, read=lambda prompt: next(answers), write=out.append) == 0
    assert not middle.verbose and "Chờ batch call để flip" in out and any("nope" in line for line in out)


def test_parse_address():
    assert relay.parse_address("10.0.0.5") == ("10.0.0.5", relay.DEFAULT_PORT)
    assert relay.parse_address("10.0.0.5:1234") == ("10.0.0.5", 1234)


def test_batches_cross_a_real_socket(net):
    middle, wire, lines = net
    assert wire.carry("call", [record(1), record(2)]) == [[record(1), record(2)]]
    assert wire.carry("call", []) == [[]]
    assert middle.forwarded == 2 and any(line.startswith("[+]") for line in lines)


def test_deliver_tells_what_arrived_from_where(net):
    middle, wire, _ = net
    key = bytes(range(16))
    sent = [frame.seal_soft(key, frame.Header(frame.PHONE, k, 16, frame.KIND_VOICE), bytes(16)) for k in (1, 2, 3)]
    assert relay.deliver(relay.LocalWire(), "call", sent) == ([(0, None, s) for s in sent], 0)
    middle.request("flip")
    arrived, lost = relay.deliver(wire, "call", sent)
    assert [origin for _, origin, _ in arrived] == [relay.MODIFIED, None, None] and lost == 0
    middle.request("drop")
    arrived, lost = relay.deliver(wire, "call", sent)
    assert len(arrived) == 2 and lost == 1
    middle.request("inject")
    arrived, _ = relay.deliver(wire, "call", sent)
    assert [(group, origin) for group, origin, _ in arrived][3:] == [(1, relay.ADDED)] * 3


def test_a_dead_relay_fails_like_a_dead_link_and_the_next_batch_reconnects(net):
    _, wire, _ = net
    with pytest.raises(OSError):
        relay.RelayWire("127.0.0.1", 1, timeout=0.5).carry("call", [record(1)])
    wire.carry("call", [record(1)])
    wire._connection.close()
    with pytest.raises(OSError):
        wire.carry("call", [record(2)])
    assert wire.carry("call", [record(3)]) == [[record(3)]]


# The scenes, through the relay

def test_call_through_the_relay(net):
    middle, wire, _ = net
    counters = metrics.Counters()
    scene = scene_call.CallScene(links.ModelChannel(), counters, speaker=False, wire=wire)
    assert scene.step().heard == 4
    for attack in ("flip", "drop", "inject"):
        middle.request(attack)
        scene.step()
    for _ in range(3):
        scene.step()
    middle.request("replay")
    scene.step()
    assert counters.blocked_snapshot() == {"net_modified": 1, "net_dropped": 1, "net_forged": 4, "net_replay": 4}
    assert counters.duplicate_ivs == 0


def test_firmware_through_the_relay(net):
    middle, wire, _ = net
    counters = metrics.Counters()
    scene = scene_firmware.FirmwareScene(links.ModelChannel(), counters, image_bytes=2400, wire=wire)
    middle.request("flip")
    assert "IP từ chối" in scene.on_key("u") and scene.installed == scene_firmware.OLD
    middle.request("drop")
    scene.on_key("u")
    assert scene.installed == scene_firmware.OLD
    assert scene.on_key("u") == "Đã cài 1.2.0"
    middle.request("inject")
    scene.on_key("u")
    middle.request("replay")
    scene.on_key("u")
    assert counters.blocked_snapshot() == {"net_modified": 1, "net_dropped": 1, "net_forged": 1, "net_replay": 1}
    assert scene.installed == scene_firmware.NEW


def test_meter_through_the_relay(net, tmp_path):
    middle, wire, _ = net
    counters = metrics.Counters()
    scene = scene_meter.MeterScene(links.ModelChannel(), counters, wire=wire)
    log = run_log.start(tmp_path, "showcase", "test")
    try:
        assert scene.tick() == "Head-end nhận 0.25 kWh"
        middle.request("flip", "meter-up")
        assert scene.tick() == "Head-end từ chối: chỉ số bị sửa"
        middle.request("drop", "meter-up")
        scene.tick()
        middle.request("replay", "meter-up")
        scene.tick()
        middle.request("inject", "meter-down")
        assert scene.command(scene_meter.CUT) == "Đã cắt điện"
        middle.request("replay", "meter-down")
        assert scene.command(scene_meter.RESTORE) == "Đã đóng điện" and scene.power_on
    finally:
        run_log.finish()
    assert counters.blocked_snapshot() == {"net_modified": 1, "net_dropped": 1, "net_replay": 2, "net_forged": 1}
    assert "net_replay" in log.path.read_text(encoding="utf-8")


def test_showcase_gives_the_relay_to_every_scene_that_crosses_the_middle(monkeypatch, net):
    pytest.importorskip("cv2")
    from host.showcase import shell
    seen = []
    monkeypatch.setattr(shell.Shell, "run", lambda self: seen.extend(
        getattr(getattr(scene, "_net", None), "label", None) for scene in self.scenes))
    port = net[1]._address[1]
    assert cli.main(["showcase", "--sim", "model", "--control-port", "0", "--relay", f"127.0.0.1:{port}"]) == 0
    label = f"qua máy chuyển tiếp 127.0.0.1:{port}"
    assert seen == [label, None]  # Camera crosses the relay; Stresstest talks directly to kit 1 Gbps race_server
    assert cli.main(["showcase", "--sim", "model", "--control-port", "0", "--relay", "127.0.0.1:nope"]) == 1


def test_replay_takes_the_newest_batch_old_enough_and_forgets_a_previous_session(net):
    middle, wire, _ = net
    now = [0.0]
    middle._clock = lambda: now[0]
    for counter in range(1, 6):
        now[0] = counter
        wire.carry("call", [record(counter)])
    middle.request("replay")
    assert wire.carry("call", [record(6)])[1] == [record(3)]  # Sent at t=3, 2 s before t=5
    wire.close()  # The showcase restarts: new keys, so nothing it sent before can be replayed
    middle.request("replay")
    assert wire.carry("call", [record(1)]) == [[record(1)]]
    assert wire.carry("call", [record(2)])[1] == [record(1)]


def test_a_copy_inside_the_forwarded_batch_is_not_genuine(net):
    key = bytes(range(16))
    sent = [frame.seal_soft(key, frame.Header(frame.PHONE, k, 16, frame.KIND_VOICE), bytes(16)) for k in (1, 2)]

    class Doubler:
        def carry(self, topic, records):
            return [records + [records[0]]]

    arrived, lost = relay.deliver(Doubler(), "call", sent)
    assert [origin for _, origin, _ in arrived] == [None, None, relay.ADDED] and lost == 0
    counters = metrics.Counters()
    scene = scene_call.CallScene(links.ModelChannel(), counters, speaker=False, wire=Doubler())
    result = scene.step()
    assert (result.heard, result.blocked) == (4, 1) and counters.blocked_snapshot() == {"net_replay": 1}


def test_a_command_lost_on_the_way_is_not_called_forged(net):
    middle, wire, _ = net
    scene = scene_meter.MeterScene(links.ModelChannel(), metrics.Counters(), wire=wire)
    middle.request("drop", "meter-down")
    assert scene.command(scene_meter.CUT) == "Lệnh mất trên đường: công tơ không nhận được" and scene.power_on


def test_parse_address_takes_ipv6_and_refuses_a_bad_port():
    assert relay.parse_address("[::1]:5000") == ("::1", 5000)
    assert relay.parse_address("[::1]") == ("::1", relay.DEFAULT_PORT)
    with pytest.raises(ValueError):
        relay.parse_address("host:abc")


def test_relay_command_needs_no_advanced(monkeypatch, tmp_path):
    monkeypatch.setenv(cli.LOG_DIR_ENV, str(tmp_path))
    monkeypatch.setattr(relay, "relay_console", lambda server: 0)
    assert cli.main(["relay", "--listen", "127.0.0.1:0"]) == 0
    assert any(tmp_path.rglob("*relay*"))


def test_a_mistyped_topic_is_refused_and_a_replay_with_no_history_says_it_waits():
    lines = []
    middle = relay.Relay(lines.append, clock=lambda: 0.0)
    with pytest.raises(ValueError, match="nowhere"):
        middle.request("flip", "nowhere")
    middle.request("replay", "call")
    middle.forward("call", [record(1)])
    assert any("chưa có batch cũ" in line for line in lines)


def test_a_relay_that_goes_away_mid_session_is_named_in_the_error(net):
    _, wire, _ = net
    wire.carry("call", [record(1)])
    wire._connection.close()
    with pytest.raises(OSError, match="Mất kết nối tới máy chuyển tiếp 127.0.0.1"):
        wire.carry("call", [record(2)])
    with pytest.raises(OSError, match="Không nối được máy chuyển tiếp"):
        relay.RelayWire("127.0.0.1", 1, timeout=0.5).carry("call", [record(1)])
