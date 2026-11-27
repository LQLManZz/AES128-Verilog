import pytest

from host.showcase import attacker, metrics, nonce


def test_counter_starts_at_one_and_stops_before_wrapping():
    counter = nonce.Counter()
    assert [counter.next(), counter.next()] == [1, 2] and counter.peek == 3
    with pytest.raises(OverflowError):
        nonce.Counter(start=2**32).next()


def test_replay_window_accepts_only_newer_counters_per_device():
    window = nonce.ReplayWindow()
    assert window.check(b"A" * 8, 5)
    window.commit(b"A" * 8, 5)
    assert not window.check(b"A" * 8, 5) and not window.check(b"A" * 8, 4) and window.check(b"A" * 8, 6)
    assert window.check(b"B" * 8, 1)


def test_flip_bit_changes_exactly_one_bit():
    assert attacker.flip_bit(bytes(4), 9) == bytes([0, 2, 0, 0])


def test_recorder_returns_the_newest_item_old_enough():
    recorder = attacker.Recorder(capacity=3)
    for moment in (0.0, 1.0, 2.0, 6.0):
        recorder.add(moment, now=moment)
    assert recorder.older_than(5.0, now=7.0) == 2.0
    assert recorder.older_than(10.0, now=7.0) is None


def test_attack_queue_keeps_one_request_per_kind():
    queue = attacker.AttackQueue()
    for _ in range(10):
        queue.request("replay")
    queue.request("flip")
    assert [queue.take(), queue.take(), queue.take()] == ["replay", "flip", None]


def test_counters_count_blocked_attacks_and_repeated_ivs():
    counters = metrics.Counters()
    counters.block("flip")
    counters.block("flip")
    counters.block("replay")
    for iv in (b"a" * 12, b"b" * 12, b"a" * 12):
        counters.record_iv(iv)
    assert counters.blocked == {"flip": 2, "replay": 1} and counters.total_blocked == 3
    assert counters.duplicate_ivs == 1


def test_counters_hand_readers_a_copy_of_the_blocked_counts():
    counters = metrics.Counters()
    counters.block("flip")
    snapshot = counters.blocked_snapshot()
    counters.block("flip")
    assert snapshot == {"flip": 1} and counters.blocked_snapshot() == {"flip": 2}


def test_counters_add_ip_checked_and_matched_messages_together():
    counters = metrics.Counters()
    counters.add_messages(ip=3, checked=2, matched=2)
    counters.add_messages(ip=1)
    counters.add_messages(checked=1)
    assert (counters.ip_messages, counters.checked, counters.matched) == (4, 3, 2)


def test_percent_of_capacity():
    assert metrics.percent_of(600_000, metrics.UART_BYTES_PER_S) == pytest.approx(50.0)
    assert metrics.percent_of(8e6, metrics.CORE_BYTES_PER_S) == pytest.approx(1.0)


def test_measurements_merge_and_survive_a_broken_file(tmp_path):
    path = tmp_path / "showcase" / "measurements.json"
    assert metrics.load_measurements(path) == {}
    metrics.save_measurement("m1", [1, 2], path)
    metrics.save_measurement("m2", {"tool": "openssl"}, path)
    assert metrics.load_measurements(path) == {"m1": [1, 2], "m2": {"tool": "openssl"}}
    path.write_text("{broken", encoding="utf-8")
    assert metrics.load_measurements(path) == {}
