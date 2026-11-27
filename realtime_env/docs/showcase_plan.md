# Showcase AES-128-GCM: kế hoạch triển khai P0 và P1

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Thêm lệnh `showcase`: một cửa sổ OpenCV cho người xem thấy IP AES-128-GCM chặn tấn công trên camera, công tơ và bản cập nhật firmware, kèm màn tổng kết và màn phụ lục số đo.

**Architecture:**
- Gói mới `realtime_env/host/showcase/` tái dùng pipeline camera, `framing`, `links` và `gcm_model`.
- IP, qua `channel.exchange`, làm mọi việc mã hóa và xác thực ở phía thiết bị. pycryptodome đóng vai bên kia (head-end, hãng firmware) để chứng minh tương thích chuẩn.
- RTL của IP giữ nguyên; chỉ thêm testbench `tb_core_latency` để đo M1.

**Tech Stack:** Python 3 với OpenCV, Pillow, NumPy, pycryptodome (đã có trong `requirements.txt`), pytest; QuestaSim của Libero SoC 2026.1; SystemVerilog.

**Spec:** [showcase_design.md](showcase_design.md)

**Phạm vi:** P0 là Task 1–9, phải xong trước 04/12/2026. P1 là Task 10–12. Task 13 là tổng duyệt trên kit. P2 và P3 sẽ có kế hoạch riêng sau 04/12.

## Global Constraints

- **RTL:** không sửa file nào trong `RTL/`; chỉ thêm testbench mới vào `realtime_env/rtl/aes128/`.
- **Message gửi IP:** AAD 16 hoặc 32 B; payload đệm 0 tới bội số 16 B, tối đa 240 B (15 block).
- **Khung chung (AAD 16 B):**
  - byte 0: SC `0x30`;
  - byte 1–8: mã thiết bị;
  - byte 9–12: bộ đếm, big-endian;
  - byte 13–14: độ dài thật, big-endian;
  - byte 15: loại tin (1 video, 2 chỉ số, 3 lệnh, 4 firmware).
- **IV:** mã thiết bị 8 B nối bộ đếm 4 B big-endian. Mã thiết bị: `CAM-0001`, `MTR-0001`, `HES-0001`, `VND-0001`.
- **Key và bộ đếm:**
  - Mỗi cảnh một key `os.urandom(16)` tạo lúc mở showcase.
  - Bộ đếm bắt đầu từ 1 và chỉ tăng trong một lần chạy. Không dùng `--mono`.
  - Bên nhận chỉ ghi nhận bộ đếm sau khi tag đúng.
- **Phụ thuộc:** không thêm thư viện vào `requirements.txt`.
- **Chữ trên màn hình:**
  - Bằng tiếng Việt.
  - Dùng "Công ty điện lực", không dùng thương hiệu EVN.
  - Tiền điện ghi "giá minh họa 2 500 đ/kWh".
- **Nhãn nguồn:** mỗi số liệu trên màn hình có nhãn [kit], [giả lập], [RTL], [thiết kế], [PC], [ngoài] hoặc [ước tính].
- **`showcase` và `--sim`:**
  - Chạy với phần cứng, `--sim model` và `--sim emu`.
  - Từ chối `--sim rtl` với thông báo `Showcase cần thời gian thực: dùng --sim emu hoặc model`.
- **Commit:** không tự commit; mỗi bước "Commit" chỉ làm khi người dùng cho phép.
- **Chạy test:** từ gốc repo, bằng `python -m pytest realtime_env/tests -q`.

## Review Focus

1. **Nơi demo không có webcam:** showcase phải chạy được với `--advanced --source clip.mp4`, video lặp như camera. Test ở Task 5: `test_scene_runs_from_a_video_file`.
2. **Rút cáp kit giữa chừng** (`TimeoutError`, `OSError`): shell không văng ra. Nó hiện lỗi trong cửa sổ, vẫn chuyển cảnh và thoát được. Test ở Task 4: `test_a_scene_error_is_shown_not_raised`.
3. **Người trình bày bấm phím tấn công liên tục:** mỗi loại tấn công chỉ chờ một lần, không dồn hàng chục gói. Test ở Task 2: `test_attack_queue_keeps_one_request_per_kind`.
4. **Bấm R khi chưa có gì để phát lại:** báo rõ, không lỗi. Test ở Task 5 và Task 6.
5. **Tắt bật E2EE hoặc chuyển cảnh giữa lúc đang truyền:** luồng camera dừng sạch, IV vẫn tăng và không lặp. Test ở Task 5 (`test_ivs_keep_rising_after_turning_e2ee_off_and_on`) và Task 4.

---

### Task 1: Khung tin và niêm phong (P0, 28/11)

**Files:**
- Create: `realtime_env/host/showcase/__init__.py` (rỗng)
- Create: `realtime_env/host/showcase/frame.py`
- Test: `realtime_env/tests/test_showcase_frame.py`

**Interfaces:**
- **Consumes:**
  - `framing.build_tx`, `framing.build_decrypt_tx`, `framing.split_rx`, `framing.Message`.
  - `gcm_model.run_message`, `gcm_model.open_message`.
  - `channel.exchange(packets, name="", on_chunk=None) -> links.Exchange`.
  - `protocol.CMD_START_DECRYPT`.
- **Produces:**
  - **Hằng:** `SC = 0x30`, `KIND_VIDEO = 1`, `KIND_READING = 2`, `KIND_COMMAND = 3`, `KIND_FIRMWARE = 4`, `CAMERA = b"CAM-0001"`, `METER = b"MTR-0001"`, `HEADEND = b"HES-0001"`, `VENDOR = b"VND-0001"`, `MAX_PAYLOAD = 240`.
  - **`Header`:** `@dataclass(frozen=True) Header(device: bytes, counter: int, length: int, kind: int, sc: int = SC)`.
    - `.pack() -> bytes` cho đúng 16 B.
    - `Header.unpack(aad: bytes) -> Header`.
    - `.iv -> bytes` cho 12 B.
    - Hợp lệ khi `len(device) == 8`, `0 <= counter < 2**32` và `0 <= length <= MAX_PAYLOAD`.
  - **`FirmwareInfo`:** `@dataclass(frozen=True) FirmwareInfo(model: int, version: int, index: int, total: int)`.
    - `.pack() -> bytes`: 16 B, bốn trường 4 B big-endian.
    - `FirmwareInfo.unpack(block: bytes) -> FirmwareInfo`.
  - **`Sealed`:** `@dataclass(frozen=True) Sealed(header: Header, ciphertext: bytes, tag: bytes, extra_aad: bytes = b"")`; `.aad -> bytes` trả `header.pack() + extra_aad`.
  - **`unpad(header: Header, plain: bytes) -> bytes`:** cắt về `header.length`; ném `ValueError` khi phần đệm khác 0 hoặc độ dài sai.
  - **Niêm phong bằng thư viện chuẩn:**
    - `seal_soft(key: bytes, header: Header, payload: bytes, extra_aad: bytes = b"") -> Sealed`. Ném `ValueError` khi `header.length != len(payload)`, khi payload rỗng hoặc dài hơn 240 B.
    - `open_soft(key: bytes, sealed: Sealed) -> Optional[bytes]`: None khi tag sai.
  - **Niêm phong bằng IP:**
    - `seal_ip(channel, key: bytes, header: Header, payload: bytes, extra_aad: bytes = b"") -> Sealed`: kiểm tra như `seal_soft`, rồi một lần `exchange` qua `framing.build_tx`.
    - `open_ip_many(channel, key: bytes, sealed: List[Sealed], on_chunk=None) -> List[Optional[bytes]]`: một lần `exchange` cho mọi gói, qua `framing.build_decrypt_tx`; None ở gói IP trả `VERIFY_FAIL`.
    - `open_ip(channel, key: bytes, sealed: Sealed) -> Optional[bytes]`: trả `open_ip_many(channel, key, [sealed])[0]`.

- [ ] **Step 1: Write the failing tests** in `realtime_env/tests/test_showcase_frame.py`

```python
import dataclasses

import pytest

from host import links
from host.showcase import frame

KEY = bytes(range(16))


def reading(counter=7, payload=b"123456789"):
    return frame.Header(frame.METER, counter, len(payload), frame.KIND_READING), payload


def test_header_packs_to_16_bytes_and_back():
    header, _ = reading()
    aad = header.pack()
    assert len(aad) == 16 and aad[0] == 0x30 and aad[1:9] == b"MTR-0001"
    assert aad[9:13] == (7).to_bytes(4, "big") and aad[13:15] == (9).to_bytes(2, "big") and aad[15] == 2
    assert frame.Header.unpack(aad) == header


def test_iv_is_the_device_then_the_counter():
    assert frame.Header(frame.METER, 258, 1, frame.KIND_COMMAND).iv == b"MTR-0001" + bytes([0, 0, 1, 2])


def test_unpad_keeps_the_real_length_and_refuses_dirty_padding():
    header = frame.Header(frame.METER, 1, 3, frame.KIND_READING)
    assert frame.unpad(header, b"abc" + bytes(13)) == b"abc"
    with pytest.raises(ValueError):
        frame.unpad(header, b"abc\x01" + bytes(12))


def test_the_ip_seals_exactly_what_the_standard_library_seals():
    header, payload = reading()
    soft = frame.seal_soft(KEY, header, payload)
    ip = frame.seal_ip(links.ModelChannel(), KEY, header, payload)
    assert (ip.ciphertext, ip.tag) == (soft.ciphertext, soft.tag)
    assert len(soft.ciphertext) == 16 and frame.open_soft(KEY, ip) == payload


def test_the_ip_opens_what_the_standard_library_sealed_and_refuses_one_flipped_bit():
    payload = b"\x01abcd"
    sealed = frame.seal_soft(KEY, frame.Header(frame.HEADEND, 5, len(payload), frame.KIND_COMMAND), payload)
    assert frame.open_ip(links.ModelChannel(), KEY, sealed) == payload
    flipped = dataclasses.replace(sealed, ciphertext=bytes([sealed.ciphertext[0] ^ 1]) + sealed.ciphertext[1:])
    assert frame.open_ip(links.ModelChannel(), KEY, flipped) is None


def test_open_ip_many_answers_every_message_in_one_exchange(monkeypatch):
    channel = links.ModelChannel()
    calls = []
    real = channel.exchange
    monkeypatch.setattr(channel, "exchange",
                        lambda packets, name="", on_chunk=None: calls.append(name) or real(packets, name))
    sealed = [frame.seal_soft(KEY, *reading(counter)) for counter in (1, 2, 3)]
    sealed[1] = dataclasses.replace(sealed[1], tag=bytes(16))
    assert frame.open_ip_many(channel, KEY, sealed) == [b"123456789", None, b"123456789"]
    assert len(calls) == 1


def test_firmware_info_travels_as_a_second_aad_block():
    info = frame.FirmwareInfo(model=1, version=0x010200, index=3, total=10)
    sealed = frame.seal_soft(KEY, frame.Header(frame.VENDOR, 4, 240, frame.KIND_FIRMWARE), bytes(240), info.pack())
    assert len(sealed.aad) == 32 and frame.FirmwareInfo.unpack(sealed.aad[16:]) == info
    assert frame.open_ip(links.ModelChannel(), KEY, sealed) == bytes(240)


def test_payload_longer_than_240_bytes_or_unlike_its_header_is_refused():
    with pytest.raises(ValueError):
        frame.seal_soft(KEY, frame.Header(frame.METER, 1, 240, frame.KIND_READING), bytes(241))
    with pytest.raises(ValueError):
        frame.seal_soft(KEY, frame.Header(frame.METER, 1, 3, frame.KIND_READING), b"abcd")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest realtime_env/tests/test_showcase_frame.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'host.showcase'`

- [ ] **Step 3: Implement `realtime_env/host/showcase/frame.py`**

`Header.pack` dùng `struct.pack(">B8sIHB", sc, device, counter, length, kind)`. `seal_ip` gửi payload chưa đệm vào `framing.build_tx(payload, key, header.iv, aad)`, vì hàm này tự đệm. `open_ip_many` tạo `framing.Message(s.header.iv, s.aad, s.ciphertext, CMD_START_DECRYPT, s.tag)` cho từng gói, rồi đọc `reply.verified` sau `framing.split_rx`.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest realtime_env/tests/test_showcase_frame.py -q`
Expected: 8 passed

- [ ] **Step 5: Commit (chỉ khi người dùng cho phép)**

```bash
git add realtime_env/host/showcase/__init__.py realtime_env/host/showcase/frame.py realtime_env/tests/test_showcase_frame.py
git commit -m "Add the showcase frame: 16-byte AAD header, IP and software sealing"
```

### Task 2: Bộ đếm, chống phát lại, kẻ tấn công, số đo (P0, 28/11)

**Files:**
- Create: `realtime_env/host/showcase/nonce.py`, `realtime_env/host/showcase/attacker.py`, `realtime_env/host/showcase/metrics.py`
- Test: `realtime_env/tests/test_showcase_support.py`

**Interfaces:**
- **Consumes:** không có.
- **Produces:**
  - **`nonce.Counter(start: int = 1)`:**
    - `.next() -> int`: ném `OverflowError` khi giá trị sắp cấp lớn hơn `2**32 - 1`.
    - `.peek -> int`: giá trị sẽ cấp tiếp.
  - **`nonce.ReplayWindow()`:**
    - `.check(device: bytes, counter: int) -> bool`: True khi lớn hơn bộ đếm đã ghi của thiết bị đó.
    - `.commit(device: bytes, counter: int) -> None`.
  - **`attacker`:**
    - `flip_bit(data: bytes, bit: int = 0) -> bytes`.
    - `random_like(data: bytes) -> bytes`: `os.urandom(len(data))`.
    - `Recorder(capacity: int = 300)` với `.add(item, now: float)` và `.older_than(seconds: float, now: float)`. Hàm sau trả mục mới nhất có tuổi từ `seconds` trở lên, hoặc None.
    - `AttackQueue()` với `.request(kind: str) -> None` và `.take() -> Optional[str]`. An toàn giữa các thread bằng `threading.Lock`; mỗi loại chờ tối đa một lần; lấy ra theo thứ tự yêu cầu.
  - **`metrics`, hằng:** `UART_BYTES_PER_S = 1.2e6`, `CORE_BYTES_PER_S = 800e6`, `MEASUREMENTS = Path(__file__).resolve().parents[2] / "output" / "showcase" / "measurements.json"`. Không import `host.cli`, vì `cli` import gói `showcase` và sẽ thành import vòng.
  - **`metrics`, hàm:**
    - `percent_of(bytes_per_s: float, capacity: float) -> float`.
    - `load_measurements(path: Path = MEASUREMENTS) -> dict`: trả `{}` khi thiếu file hoặc JSON hỏng.
    - `save_measurement(name: str, value, path: Path = MEASUREMENTS) -> None`: gộp vào file có sẵn và tạo thư mục nếu thiếu.
  - **`metrics.Counters`** (dataclass):
    - Trường: `blocked: Dict[str, int]`, `ip_messages: int = 0`, `standard_matches: int = 0`, `plaintext_to_cloud: int = 0`, `duplicate_ivs: int = 0`.
    - `.block(kind: str)`, `.total_blocked -> int`.
    - `.record_iv(iv: bytes) -> None`: tăng `duplicate_ivs` khi IV đã gặp.
  - **Loại tấn công:** `flip`, `replay`, `inject`, `tamper_reading`, `replay_command`, `forge_command`, `fw_modified`, `fw_downgrade`, `fw_fake`.

- [ ] **Step 1: Write the failing tests** in `realtime_env/tests/test_showcase_support.py`

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest realtime_env/tests/test_showcase_support.py -q`
Expected: FAIL with `ImportError: cannot import name 'attacker'`

- [ ] **Step 3: Implement `nonce.py`, `attacker.py`, `metrics.py` with the signatures above**

`Recorder` dùng `collections.deque(maxlen=capacity)` chứa cặp `(now, item)`. `AttackQueue` giữ một `list` các loại đang chờ.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest realtime_env/tests/test_showcase_support.py -q`
Expected: 8 passed

- [ ] **Step 5: Commit (chỉ khi người dùng cho phép)**

```bash
git add realtime_env/host/showcase/nonce.py realtime_env/host/showcase/attacker.py realtime_env/host/showcase/metrics.py realtime_env/tests/test_showcase_support.py
git commit -m "Add showcase counters, replay window, attacker tools and metrics"
```

### Task 3: Móc tấn công vào pipeline camera (P0, 29/11)

**Files:**
- Modify: `realtime_env/host/camera.py`:
  - `Encrypted`, dòng 243–252;
  - `Stats`, dòng 152–198;
  - `FrameStream.__init__`, `_link_stage` và `_decrypt_stage`, dòng 263–375;
  - `process_frames`, dòng 437–444.
- Modify: `realtime_env/host/camera_view.py`:
  - `FrameResult`, dòng 50–58;
  - `View.__init__`, `_take_results`, `_third_panel` và `_draw_text`.
- Test: `realtime_env/tests/test_camera.py`, `realtime_env/tests/test_camera_view.py` (thêm test)

**Interfaces:**
- **Consumes:** không có gì mới.
- **Produces:**
  - **Trường mới:**
    - `camera.Encrypted.attack: str = ""`: nhãn tấn công hiện trên màn hình.
    - `camera.Stats.refused: int = 0`: số khung đúng tag nhưng bị `accept` từ chối.
  - **`camera.FrameStream(args, secrets, channel, source, stats, publish, tap=None, accept=None)`:**
    - `tap: Callable[[Encrypted], List[Encrypted]]` được gọi ngay sau khi IP mã hóa xong một khung, sau dòng `tamper_every`, trước khi IP giải mã. Mọi phần tử nó trả về đều đi tiếp, theo đúng thứ tự.
    - `accept: Callable[[Encrypted], Optional[str]]` được gọi sau khi khung qua kiểm tag. Nó trả lý do từ chối, hoặc None.
  - **`camera.FrameStream.next_iv: bytes`:** IV của khung kế tiếp. Ban đầu là `secrets.iv`; cập nhật ngay sau `framing.advance_iv`.
  - **`camera.process_frames(..., publish, tap=None, accept=None)`:** chuyển tiếp hai móc và trả về stream như hiện nay.
  - **`camera_view.FrameResult.reason: str = ""`.**
  - **`camera_view.View(title, badge, frame_size, source_name, period_s=0.0, labels=None)`:**
    - `labels: Optional[Tuple[str, str, str]]` thay phần đầu của ba dòng chú thích.
    - `View._captions(dropped: int) -> Tuple[str, str, str]` tách ra từ `_draw_text`.
  - **Khung bị chặn:** khung có `reason` hiện chữ lớn `BỊ CHẶN` và dòng `Khung {n}: {reason}`.
- **Hành vi khung bị `accept` từ chối:**
  - Không giải nén, không yêu cầu khung I, không tăng `stats.frames`.
  - Tăng `stats.refused` và ghi `run_log.event("refused", reason)`.
  - Publish `FrameResult(stats.frames, cipher, None, frame.captured_at, None, frame.key_frame, reason=reason)`.
- **Hành vi khung có `attack` mà tag sai:** đi đúng đường `TAG FAIL` hiện nay, kèm `reason=encrypted.attack`.

- [ ] **Step 1: Write the failing tests** (thêm vào `realtime_env/tests/test_camera.py`)

```python
import dataclasses


def process_hooked(video, tap=None, accept=None):
    class Args:
        size, quality, frames, buffer_frames, fpga_decrypt, tamper_every = SIZE, 50, 0, 0, True, 0

    class Secrets:
        key, iv, aad = KEY, IV, AAD

    results, stats = [], camera.Stats()
    source = camera.open_source(str(video), 0)
    stream = camera.process_frames(Args, Secrets, links.ModelChannel(), source, stats, results.append,
                                   tap=tap, accept=accept)
    source.close()
    return results, stats, stream


def test_a_forged_frame_from_the_tap_is_refused_by_the_ip(video):
    def tap(encrypted):
        forged = dataclasses.replace(encrypted, attack="Khung giả",
                                     replies=[reply._replace(tag=bytes(16)) for reply in encrypted.replies])
        return [forged, encrypted]

    results, stats, _ = process_hooked(video, tap=tap)
    forged = [result for result in results if result.reason == "Khung giả"]
    assert len(forged) == 6 and all(result.plain is None for result in forged)
    assert stats.failed == 6 and stats.frames == 12


def test_a_replayed_frame_passes_the_tag_but_is_refused_by_accept(video):
    seen = []

    def tap(encrypted):
        seen.append(encrypted)
        return [encrypted] + ([dataclasses.replace(seen[0], attack="Phát lại khung cũ")] if len(seen) == 3 else [])

    newest = [0]

    def accept(encrypted):
        counter = int.from_bytes(encrypted.messages[0].iv[8:], "big")
        if counter <= newest[0]:
            return "Phát lại khung cũ"
        newest[0] = counter
        return None

    results, stats, _ = process_hooked(video, tap=tap, accept=accept)
    assert stats.refused == 1 and stats.failed == 0 and stats.frames == 6
    assert [result.reason for result in results if result.plain is None] == ["Phát lại khung cũ"]


def test_next_iv_follows_the_chunks_sent(video):
    _, _, stream = process_hooked(video)
    assert stream.next_iv[:8] == IV[:8]
    assert int.from_bytes(stream.next_iv[8:], "big") > int.from_bytes(IV[8:], "big") + 5
```

Thêm vào `realtime_env/tests/test_camera_view.py`:

```python
def test_a_refused_frame_names_its_reason(view, stats):
    view.publish(FrameResult(1, bytes(64), None, reason="Phát lại khung cũ"))
    view.compose(None, stats, 0)
    assert (third_panel(view) == camera_view._FAIL_PANEL).all(axis=2).mean() > 0.5
    assert view._failed_reason == "Phát lại khung cũ"


def test_labels_replace_the_three_captions():
    view = View("t", "b", SIZE, "nguồn", labels=("Camera trong nhà", "Đám mây thấy", "App chủ nhà"))
    first, second, third = view._captions(0)
    assert first.startswith("Camera trong nhà") and second.startswith("Đám mây thấy")
    assert third.startswith("App chủ nhà")
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest realtime_env/tests/test_camera.py realtime_env/tests/test_camera_view.py -q`
Expected: FAIL. `process_frames()` báo `unexpected keyword argument 'tap'`, và `FrameResult` báo `unexpected keyword argument 'reason'`.

- [ ] **Step 3: Implement the hooks with the interfaces above**

Trong `_link_stage`, thay `self._returned.put(encrypted)` cùng khối `fpga_decrypt` phía trên nó bằng vòng `for item in (self._tap(encrypted) if self._tap else [encrypted]):`. Mỗi `item` đi qua khối `fpga_decrypt` và `self._returned.put(item)`.

- [ ] **Step 4: Run the whole suite**

Run: `python -m pytest realtime_env/tests -q`
Expected: mọi test cũ và 5 test mới đều PASS.

- [ ] **Step 5: Commit (chỉ khi người dùng cho phép)**

```bash
git add realtime_env/host/camera.py realtime_env/host/camera_view.py realtime_env/tests/test_camera.py realtime_env/tests/test_camera_view.py
git commit -m "Let the camera pipeline take attack hooks and name refused frames"
```

### Task 4: Cửa sổ chuyển cảnh, lệnh `showcase`, mục menu (P0, 28/11)

**Files:**
- Create: `realtime_env/host/showcase/shell.py`
- Modify: `realtime_env/host/cli.py`: `build_parser`, `dispatch`, `LOGGED_COMMANDS`; thêm `showcase_mode`, `build_showcase`.
- Modify: `realtime_env/host/menu.py`: `MODES`, `ask_sim`, `ask_round`.
- Test: tạo `realtime_env/tests/test_showcase_shell.py`; thêm test vào `realtime_env/tests/test_cli.py` và `realtime_env/tests/test_menu.py`.

**Interfaces:**
- **Consumes:** `links.open_channel`, `cli.link_options`, `cli.parse_size`, `camera_view.load_font` cùng các màu `_BACKGROUND`, `_CARD`, `_TEXT`, `_MUTED`, `_WARN`, `_BAD`.
- **Produces:**
  - **`shell.WINDOW = "AES-128-GCM showcase"`.**
  - **Một cảnh** (duck typing) có:
    - thuộc tính `key: str` và `title: str`;
    - `start() -> None`, `stop() -> None`;
    - `compose() -> np.ndarray` (ảnh BGR);
    - `on_key(key: str) -> Optional[str]` (dòng thông báo).
  - **`shell.Placeholder(key: str, title: str, priority: str)`:** cảnh chưa làm, vẽ dòng `Sắp có ({priority})`.
  - **`shell.Shell(scenes: List, screens: Dict[str, Callable[[], np.ndarray]], subtitle: str)`:**
    - Thuộc tính `.scenes`; `.compose() -> np.ndarray`.
    - `.handle(key: int) -> bool`: False nghĩa là thoát.
    - `.run() -> None`: vòng `cv2.imshow` và `cv2.waitKey(30)` như `View.run`; bắt đầu ở cảnh đầu tiên; khi thoát thì dừng cảnh hiện tại và gọi `cv2.destroyAllWindows()`.
  - **Phím của shell:**
    - `1`–`5`: chọn cảnh theo `scene.key`, dừng cảnh cũ rồi chạy cảnh mới.
    - `0`: mở `screens["0"]`; `t` hoặc `T`: mở `screens["t"]`.
    - `q` hoặc Esc: thoát.
    - Phím khác: gửi `chr(key).lower()` cho cảnh hiện tại. Dòng thông báo trả về hiện ở chân cửa sổ trong 3 giây.
  - **Lỗi trong cảnh:** shell bắt `OSError`, `TimeoutError`, `ValueError` từ `start`, `compose` và `on_key`. Nó hiện `[!] {lỗi}` ở chân cửa sổ, dừng cảnh đó, nhưng vẫn chuyển cảnh và thoát được.
  - **`cli.build_showcase(args, channel) -> shell.Shell`:** tạo `metrics.Counters()` và năm cảnh theo thứ tự phím 1–5. Ở task này cả năm cảnh là `Placeholder` (P0, P0, P1, P2, P2) và chưa có màn nào; Task 5, 6, 8 và 10 thay dần.
  - **`cli.showcase_mode(args) -> int`:**
    - Từ chối `--sim rtl` (Global Constraints).
    - Mở channel với `bytes(16)` để UART client chọn AES-128.
    - `build_showcase(...).run()`, đóng channel, trả 0.
  - **Subparser `showcase`:** `add_link_options`, `--source`, `--camera-index` (mặc định 0), `--size` (mặc định 640x480). Thêm `"showcase"` vào `LOGGED_COMMANDS`. Trong `start_log`, dùng `run_log.FRAME_COLUMNS` cho cả `camera` lẫn `showcase`, vì cảnh camera ghi dòng `FRAME` qua cùng `FrameStream`.
  - **Menu:**
    - `menu.MODES` thêm `("showcase", "Showcase")` sau `Raw text`.
    - `menu.ask_round` trả `(["showcase", *link_arguments(...)], None)` và không hỏi key, IV, AAD, kể cả khi bật `--mono`.
    - `menu.ask_sim` không đưa lựa chọn RTL cho `showcase`.

- [ ] **Step 1: Write the failing tests** in `realtime_env/tests/test_showcase_shell.py`

```python
import pytest

cv2 = pytest.importorskip("cv2")
import numpy as np  # noqa: E402

from host.showcase import shell  # noqa: E402


class FakeScene:
    def __init__(self, key, fail=None):
        self.key, self.title, self.fail = key, f"Cảnh {key}", fail
        self.log, self.keys = [], []

    def start(self):
        self.log.append("start")

    def stop(self):
        self.log.append("stop")

    def compose(self):
        if self.fail:
            raise self.fail
        return np.zeros((100, 200, 3), np.uint8)

    def on_key(self, key):
        self.keys.append(key)
        return f"đã nhận {key}"


class FakeWindow:
    def __init__(self, monkeypatch, keys):
        self.keys, self.shown, self.closed = list(keys), 0, False
        for name, action in (("namedWindow", lambda *_: None), ("resizeWindow", lambda *_: None),
                             ("imshow", self.imshow), ("waitKey", self.wait), ("destroyAllWindows", self.close),
                             ("getWindowProperty", lambda *_: 1)):
            monkeypatch.setattr(shell.cv2, name, action)

    def imshow(self, *_):
        self.shown += 1

    def wait(self, _):
        return self.keys.pop(0) if self.keys else ord("q")

    def close(self):
        self.closed = True


def run_keys(monkeypatch, scenes, keys, screens=None):
    window = FakeWindow(monkeypatch, [ord(key) if isinstance(key, str) else key for key in keys])
    shell.Shell(scenes, screens or {}, "software model").run()
    return window


def test_number_keys_switch_scenes_and_stop_the_previous_one(monkeypatch):
    first, second = FakeScene("1"), FakeScene("2")
    run_keys(monkeypatch, [first, second], ["2", "1", "q"])
    assert first.log == ["start", "stop", "start", "stop"] and second.log == ["start", "stop"]


def test_letters_go_to_the_current_scene_in_lower_case(monkeypatch):
    scene = FakeScene("1")
    run_keys(monkeypatch, [scene], ["F", "r", "q"])
    assert scene.keys == ["f", "r"]


def test_zero_and_t_show_the_screens(monkeypatch):
    shown = []
    screens = {"0": lambda: shown.append("0") or np.zeros((50, 50, 3), np.uint8),
               "t": lambda: shown.append("t") or np.zeros((50, 50, 3), np.uint8)}
    run_keys(monkeypatch, [FakeScene("1")], ["0", "t", "q"], screens)
    assert "0" in shown and "t" in shown


def test_a_scene_error_is_shown_not_raised(monkeypatch):
    broken, healthy = FakeScene("1", fail=TimeoutError("kit không trả lời")), FakeScene("2")
    run_keys(monkeypatch, [broken, healthy], [-1, "2", "q"])
    assert healthy.log == ["start", "stop"]


def test_escape_quits_and_closes_the_window(monkeypatch):
    scene = FakeScene("1")
    window = run_keys(monkeypatch, [scene], [27])
    assert window.closed and scene.log == ["start", "stop"]
```

Thêm vào `realtime_env/tests/test_cli.py`:

```python
def test_showcase_refuses_rtl(capsys):
    assert main(["--advanced", "showcase", "--sim", "rtl"]) == 1
    assert "Showcase cần thời gian thực" in capsys.readouterr().out


def test_showcase_opens_five_scenes_on_the_model(monkeypatch):
    from host.showcase import shell
    ran = []
    monkeypatch.setattr(shell.Shell, "run", lambda self: ran.append(self))
    assert main(["showcase", "--sim", "model"]) == 0
    assert [scene.key for scene in ran[0].scenes] == ["1", "2", "3", "4", "5"]
```

Thêm vào `realtime_env/tests/test_menu.py`:

```python
def test_showcase_asks_no_key():
    session = menu.Session(False)
    session.port = "COM12"
    answers = iter(["4", "1"])
    assert menu.ask_round(lambda prompt: next(answers), session) == (
        ["showcase", "--link", "uart12m", "-p", "COM12"], None)
```

Trong `test_menu.py`, sửa các test cũ theo menu mới:
- Dòng `" 1 Camera   2 Img   3 Raw text   0 Exit"` đổi thành `" 1 Camera   2 Img   3 Raw text   4 Showcase   0 Exit"`.
- Self-test ở chế độ mở rộng giờ là phím `5`: sửa các test chọn nó bằng `"4"`, khoảng dòng 99–109.

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest realtime_env/tests/test_showcase_shell.py realtime_env/tests/test_cli.py realtime_env/tests/test_menu.py -q`
Expected: FAIL with `ImportError: cannot import name 'shell'`; các test menu và cli mới cũng FAIL.

- [ ] **Step 3: Implement `shell.py`, the `showcase` command and the menu entry with the interfaces above**

Cửa sổ có ba phần xếp dọc:
- Thanh tiêu đề cao 44 px: `Cảnh {key}/5: {title}` bên trái, `subtitle` bên phải.
- Ảnh của cảnh, thu theo chiều rộng 1 472 px (bằng `View` 640×480).
- Chân cao 40 px: gợi ý phím, rồi dòng thông báo hoặc lỗi.

- [ ] **Step 4: Run the whole suite**

Run: `python -m pytest realtime_env/tests -q`
Expected: mọi test PASS.

- [ ] **Step 5: Commit (chỉ khi người dùng cho phép)**

```bash
git add realtime_env/host/showcase/shell.py realtime_env/host/cli.py realtime_env/host/menu.py realtime_env/tests/test_showcase_shell.py realtime_env/tests/test_cli.py realtime_env/tests/test_menu.py
git commit -m "Add the showcase window, command and menu entry"
```

### Task 5: Cảnh camera (P0, 29–30/11)

**Files:**
- Create: `realtime_env/host/showcase/scene_camera.py`
- Modify: `realtime_env/host/cli.py` (`build_showcase`: cảnh `1`)
- Test: `realtime_env/tests/test_showcase_camera.py`

**Interfaces:**
- **Consumes:**
  - Task 1: `frame.Header`, `frame.CAMERA`, `frame.KIND_VIDEO`.
  - Task 2: `nonce.ReplayWindow`, `attacker.flip_bit`, `attacker.random_like`, `attacker.Recorder`, `attacker.AttackQueue`, `metrics.Counters`, `metrics.percent_of`, `metrics.UART_BYTES_PER_S`, `metrics.CORE_BYTES_PER_S`.
  - Task 3: `camera.FrameStream(..., tap, accept)`, `FrameStream.next_iv`, `Encrypted.attack`, `FrameResult.reason`, `View(..., labels)`.
  - Có sẵn: `camera.open_source`, `camera.Stats`, `camera.BUFFER_FRAMES`, `gcm_model.run_message`.
- **Produces:** `scene_camera.CameraScene(source: Optional[str], camera_index: int, size: Tuple[int, int], channel, counters: metrics.Counters, codec: str = "h264", replay_after_s: float = 5.0, key: Optional[bytes] = None)`.
  - **Thuộc tính:** `key = "1"`, `title = "Camera gia đình"`, `.encrypted: bool` (False lúc bắt đầu), `.stats: camera.Stats`.
  - **Nguồn hình:** `camera.open_source(source, camera_index, realtime=bool(source), loop=bool(source))`, mở trong `start()` và đóng trong `stop()`.
  - **IV:** khởi đầu `frame.CAMERA + (1).to_bytes(4, "big")`. Khi tắt E2EE, giữ `stream.next_iv` để lần bật sau đi tiếp.
  - **AAD:** `frame.Header(frame.CAMERA, 0, 0, frame.KIND_VIDEO).pack()`.
  - **`FrameStream`:**
    - Nhận `types.SimpleNamespace(size=size, quality=70, codec=codec, frames=0, buffer_frames=camera.BUFFER_FRAMES, fpga_decrypt=True, tamper_every=0)`.
    - `publish` là hàm của cảnh: chuyển cho `View` và đếm `counters.block("flip" | "replay" | "inject")` theo `result.reason` khi `result.plain is None`. Bảng nhãn: "Lật 1 bit" → flip, "Phát lại khung cũ" → replay, "Khung giả" → inject.
  - **`on_key(key)`:**

| Trường hợp | Trả về |
|---|---|
| `e`, khi bật | `"E2EE bật: đám mây chỉ thấy ciphertext"` |
| `e`, khi tắt | `"E2EE tắt: đám mây thấy video rõ"` |
| `f`, `r`, `i` khi đang tắt E2EE | `"Bật E2EE trước (phím E)"` |
| `r` khi `Recorder` chưa có khung cũ đủ `replay_after_s` | `"Chưa có khung cũ để phát lại"` |
| `f`, `r`, `i` hợp lệ | `"Đã gửi: lật 1 bit"`, `"Đã gửi: phát lại khung cũ"`, `"Đã gửi: khung giả"` |

  - **`tap(encrypted)`, theo đúng thứ tự:**
    1. So tag của IP với `gcm_model.run_message` cho từng message, cộng `counters.standard_matches`.
    2. `counters.ip_messages += len(messages)`; `counters.record_iv(iv)` cho từng message.
    3. Lấy khung cũ từ `Recorder` (trước khi thêm khung hiện tại), thêm khung hiện tại vào `Recorder`, rồi áp tấn công đang chờ:
       - flip: một phần tử, là bản sao khung hiện tại có bit 0 của ciphertext chunk 0 bị lật, `attack="Lật 1 bit"`. Khung thật bị hỏng nên mất;
       - replay: `[khung cũ, attack="Phát lại khung cũ"; khung hiện tại]`;
       - inject: `[bản sao khung hiện tại với dữ liệu và tag ngẫu nhiên, attack="Khung giả"; khung hiện tại]`.
  - **`accept(encrypted)`:** dùng `ReplayWindow` với `frame.CAMERA` và bộ đếm trong `messages[0].iv[8:]`. Bộ đếm cũ thì trả `"Phát lại khung cũ"`; mới thì `commit` rồi trả None.
  - **`compose()`:**
    - Khi E2EE bật: `View(..., labels=("Camera trong nhà", "Đám mây, kẻ nghe lén thấy", "App chủ nhà: IP giải mã và xác thực")).compose(...)`, cộng một dải cao 40 px ghi:
      - link %, nhãn `[kit]` khi chạy phần cứng và `[giả lập]` khi có `--sim`;
      - phần trăm lõi IP `[thiết kế]`;
      - số tấn công bị chặn theo loại;
      - số message khớp chuẩn.
    - Khi E2EE tắt: ba ô từ `source.peek()`; ô giữa viền đỏ, ghi `"Đám mây, kẻ nghe lén thấy: video rõ"`.

- [ ] **Step 1: Write the failing tests** in `realtime_env/tests/test_showcase_camera.py`

```python
import time

import pytest

cv2 = pytest.importorskip("cv2")
import numpy as np  # noqa: E402

from host import gcm_model, links, protocol  # noqa: E402
from host.showcase import metrics, scene_camera  # noqa: E402

SIZE = (64, 48)


@pytest.fixture
def video(tmp_path):
    path = tmp_path / "clip.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, SIZE)
    for index in range(6):
        writer.write(np.full((SIZE[1], SIZE[0], 3), index * 40, dtype=np.uint8))
    writer.release()
    return path


def make_scene(video, counters=None, replay_after_s=0.0):
    return scene_camera.CameraScene(str(video), 0, SIZE, links.ModelChannel(), counters or metrics.Counters(),
                                    codec="jpeg", replay_after_s=replay_after_s)


def wait_until(condition, seconds=10.0):
    deadline = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.05)


def test_scene_runs_from_a_video_file(video):
    scene = make_scene(video)
    scene.start()
    try:
        assert not scene.encrypted and scene.compose().ndim == 3
        assert scene.on_key("e") == "E2EE bật: đám mây chỉ thấy ciphertext"
        wait_until(lambda: scene.stats.frames >= 2)
        assert scene.compose().ndim == 3
    finally:
        scene.stop()


def test_attack_keys_need_e2ee(video):
    scene = make_scene(video)
    scene.start()
    try:
        assert scene.on_key("f") == "Bật E2EE trước (phím E)"
    finally:
        scene.stop()


def test_attacks_are_blocked_and_counted(video):
    counters = metrics.Counters()
    scene = make_scene(video, counters)
    scene.start()
    try:
        scene.on_key("e")
        wait_until(lambda: scene.stats.frames >= 2)
        assert [scene.on_key(key) for key in "fri"] == [
            "Đã gửi: lật 1 bit", "Đã gửi: phát lại khung cũ", "Đã gửi: khung giả"]
        wait_until(lambda: counters.total_blocked >= 3)
        assert counters.blocked == {"flip": 1, "replay": 1, "inject": 1}
        assert counters.standard_matches > 0 and counters.duplicate_ivs == 0
    finally:
        scene.stop()


def test_replay_before_any_old_frame_is_explained(video):
    scene = make_scene(video, replay_after_s=3600)
    scene.start()
    try:
        scene.on_key("e")
        assert scene.on_key("r") == "Chưa có khung cũ để phát lại"
    finally:
        scene.stop()


def test_ivs_keep_rising_after_turning_e2ee_off_and_on(video, monkeypatch):
    sent = []
    real = gcm_model.simulate

    def recording(packets):
        if any(cmd == protocol.CMD_START_ENCRYPT for cmd, _ in packets):
            sent.extend(payload for cmd, payload in packets if cmd == protocol.CMD_LOAD_IV)
        return real(packets)

    monkeypatch.setattr(gcm_model, "simulate", recording)
    scene = make_scene(video)
    scene.start()
    try:
        scene.on_key("e")
        wait_until(lambda: len(sent) >= 2)
        scene.on_key("e")
        before = len(sent)
        scene.on_key("e")
        wait_until(lambda: len(sent) >= before + 2)
    finally:
        scene.stop()
    counters = [int.from_bytes(iv[8:], "big") for iv in sent]
    assert counters == sorted(counters) and len(set(sent)) == len(sent)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest realtime_env/tests/test_showcase_camera.py -q`
Expected: FAIL with `ImportError: cannot import name 'scene_camera'`

- [ ] **Step 3: Implement `scene_camera.py` and use it for key `1` in `cli.build_showcase`**

`CameraScene` nhận `args.source`, `args.camera_index` và `args.size`; codec giữ mặc định `"h264"`. `FrameStream` tự chuyển sang JPEG khi thiếu PyAV.

- [ ] **Step 4: Run the whole suite**

Run: `python -m pytest realtime_env/tests -q`
Expected: mọi test PASS.

- [ ] **Step 5: Try it without the kit**

Run: `python realtime_env/main.py --advanced showcase --sim emu --source <video>`

Expected:
- E bật ciphertext ở khung giữa.
- F, R, I mỗi phím hiện một khung bị chặn.
- Dải số đo cộng đúng 1 cho mỗi loại.

- [ ] **Step 6: Commit (chỉ khi người dùng cho phép)**

```bash
git add realtime_env/host/showcase/scene_camera.py realtime_env/host/cli.py realtime_env/tests/test_showcase_camera.py
git commit -m "Add the home camera scene with flip, replay and inject attacks"
```

### Task 6: Cảnh công tơ (P0, 30/11–01/12)

**Files:**
- Create: `realtime_env/host/showcase/scene_meter.py`
- Modify: `realtime_env/host/cli.py` (`build_showcase`: cảnh `2`)
- Test: `realtime_env/tests/test_showcase_meter.py`

**Interfaces:**
- **Consumes:**
  - Task 1: `frame.Header`, `frame.METER`, `frame.HEADEND`, `frame.KIND_READING`, `frame.KIND_COMMAND`, `frame.seal_ip`, `frame.seal_soft`, `frame.open_soft`, `frame.open_ip`.
  - Task 2: `nonce.Counter`, `nonce.ReplayWindow`, `attacker.flip_bit`, `metrics.Counters`.
- **Produces:** `scene_meter.MeterScene(channel, counters: metrics.Counters, clock=time.monotonic, key: Optional[bytes] = None)`.
  - **Thuộc tính:** `key = "2"`, `title = "Công tơ điện"`, `.power_on: bool` (True lúc đầu), `.kwh: float`, `.readings: List[Tuple[int, float]]` (bộ đếm, kWh head-end đã nhận).
  - **Hằng:** `TICK_S = 1.0`, `KWH_PER_TICK = 0.25`, `TARIFF_VND = 2500`, `CUT = 0x01`, `RESTORE = 0x02`.
  - **Payload:**
    - Chỉ số: `struct.pack(">IIB", round(kwh * 1000), giây_từ_lúc_mở, power_on)`, 9 B.
    - Lệnh: `struct.pack(">BI", code, giây_từ_lúc_mở)`, 5 B.
  - **`tick() -> str`:**
    - Chỉ cộng `KWH_PER_TICK` khi đang có điện.
    - IP niêm phong bằng `seal_ip`; nếu đang chờ tấn công `f` thì lật bit 0 của ciphertext.
    - Head-end mở bằng `open_soft`, rồi trả về:

| Kết quả | Trả về |
|---|---|
| Đúng | `f"Head-end nhận {kwh:.2f} kWh"` |
| Sai | `"Head-end từ chối: chỉ số bị sửa"` và `counters.block("tamper_reading")` |

  - **`command(code: int) -> str`:**
    - Head-end niêm phong bằng `seal_soft`; lệnh `CUT` nào cũng được lưu để kẻ tấn công phát lại.
    - Công tơ mở bằng `open_ip`, rồi kiểm `ReplayWindow` cho `frame.HEADEND`. Trả về:

| Kết quả | Trả về |
|---|---|
| Lệnh cắt | `"Đã cắt điện"` |
| Lệnh đóng | `"Đã đóng điện"` |
| IP từ chối | `"IP từ chối lệnh giả"` |

  - **`on_key(key)`:**
    - `c`: `command(CUT)`; `d`: `command(RESTORE)`.
    - `f`: trả `"Kẻ tấn công sẽ sửa chỉ số kế tiếp"`.
    - `r` khi chưa bắt được lệnh cắt nào: `"Chưa bắt được lệnh cắt điện nào để phát lại"`.
    - `r` khi có: `"IP xác thực đúng nhưng bộ đếm cũ: bỏ lệnh phát lại"`, kèm `counters.block("replay_command")`.
    - `i` thuộc Task 11.
  - **`compose()`:** gọi `tick()` khi đã qua `TICK_S` kể từ lần trước. Vẽ ba thẻ, mỗi thẻ rộng khoảng 480 px:
    - "Công tơ nhà bạn": kWh và hình nhà (vàng khi có điện, xám khi mất điện).
    - "Đường truyền": 8 gói cuối dạng hex; gói bị tấn công màu đỏ.
    - "Công ty điện lực (head-end)": 5 chỉ số cuối, tiền điện, dòng "giá minh họa 2 500 đ/kWh".
  - **Đếm:** `counters.ip_messages` cộng 1 cho mỗi lần `seal_ip` và `open_ip`. `counters.record_iv` cho mọi IV mà IP mã hóa.

- [ ] **Step 1: Write the failing tests** in `realtime_env/tests/test_showcase_meter.py`

```python
import pytest

from host import gcm_model, links, protocol
from host.showcase import metrics, scene_meter


def make():
    counters = metrics.Counters()
    return scene_meter.MeterScene(links.ModelChannel(), counters), counters


def test_a_reading_sealed_by_the_ip_reaches_the_head_end():
    scene, counters = make()
    assert scene.tick() == "Head-end nhận 0.25 kWh"
    assert scene.readings[-1][1] == pytest.approx(0.25) and counters.ip_messages >= 1


def test_a_tampered_reading_is_refused():
    scene, counters = make()
    assert scene.on_key("f") == "Kẻ tấn công sẽ sửa chỉ số kế tiếp"
    assert scene.tick() == "Head-end từ chối: chỉ số bị sửa"
    assert scene.readings == [] and counters.blocked == {"tamper_reading": 1}


def test_cut_and_restore_switch_the_power():
    scene, _ = make()
    assert scene.command(scene_meter.CUT) == "Đã cắt điện" and not scene.power_on
    assert scene.command(scene_meter.RESTORE) == "Đã đóng điện" and scene.power_on


def test_no_energy_is_counted_while_the_power_is_cut():
    scene, _ = make()
    scene.command(scene_meter.CUT)
    scene.tick()
    assert scene.kwh == 0


def test_a_replayed_cut_is_refused_after_the_power_is_back():
    scene, counters = make()
    scene.on_key("c")
    scene.on_key("d")
    assert scene.on_key("r") == "IP xác thực đúng nhưng bộ đếm cũ: bỏ lệnh phát lại"
    assert scene.power_on and counters.blocked == {"replay_command": 1}


def test_replay_without_a_captured_cut_is_explained():
    scene, _ = make()
    assert scene.on_key("r") == "Chưa bắt được lệnh cắt điện nào để phát lại"


def test_commands_are_verified_by_the_ip(monkeypatch):
    decrypts = []
    real = gcm_model.simulate

    def recording(packets):
        decrypts.extend(cmd for cmd, _ in packets if cmd == protocol.CMD_START_DECRYPT)
        return real(packets)

    monkeypatch.setattr(gcm_model, "simulate", recording)
    scene, _ = make()
    scene.command(scene_meter.CUT)
    assert len(decrypts) == 1


def test_compose_ticks_on_the_clock():
    moment = [0.0]
    scene = scene_meter.MeterScene(links.ModelChannel(), metrics.Counters(), clock=lambda: moment[0])
    scene.start()
    scene.compose()
    moment[0] = 1.0
    assert scene.compose().ndim == 3 and len(scene.readings) == 1
    scene.stop()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest realtime_env/tests/test_showcase_meter.py -q`
Expected: FAIL with `ImportError: cannot import name 'scene_meter'`

- [ ] **Step 3: Implement `scene_meter.py` and use it for key `2` in `cli.build_showcase`**

- [ ] **Step 4: Run the whole suite**

Run: `python -m pytest realtime_env/tests -q`
Expected: mọi test PASS.

- [ ] **Step 5: Commit (chỉ khi người dùng cho phép)**

```bash
git add realtime_env/host/showcase/scene_meter.py realtime_env/host/cli.py realtime_env/tests/test_showcase_meter.py
git commit -m "Add the smart meter scene: IP-sealed readings, IP-verified commands"
```

### Task 7: M1, đếm clock mỗi message trong RTL (P0, 02/12)

**Files:**
- Create: `realtime_env/rtl/aes128/tb_core_latency.sv`
- Create: `realtime_env/host/core_latency.py`
- Test: `realtime_env/tests/test_core_latency.py`

**Interfaces:**
- **Consumes:**
  - `rtl_sim._compile(128)`, `rtl_sim._run`, `rtl_sim.questa_tool`, `rtl_sim.RUN_ROOT`, `rtl_sim.REPO_ROOT`. Cách dùng giống `host/engine_ceiling.py`.
  - `gcm_model.run_message`; `metrics.save_measurement`.
- **Produces:**
  - **`core_latency.Case`:** dataclass `Case(newkey: bool, key: bytes, iv: bytes, aad: bytes, data: bytes)`.
  - **`core_latency.SHAPES`:** `[(True, 0, 1), (False, 0, 1), (True, 1, 7), (False, 1, 7), (True, 1, 8), (False, 1, 8), (True, 1, 15), (False, 1, 15), (True, 0, 94), (False, 0, 94)]`, theo dạng (đổi key, số block AAD, số block dữ liệu).
  - **`core_latency.make_cases(seed: int = 1) -> List[Case]`:**
    - Case 0 là NIST GCM Test Case 2: key 16 byte 0, IV 12 byte 0, dữ liệu 16 byte 0, không AAD.
    - Mỗi case "giữ key" dùng key của case liền trước và một IV khác.
  - **`core_latency.write_stimulus(path: Path, cases: List[Case]) -> None`:** mỗi case một dòng, các trường cách nhau một dấu cách: `<0|1> <số block AAD> <số block dữ liệu> <key hex> <iv hex> <từng block AAD hex> <từng block dữ liệu hex>`.
  - **`core_latency.parse_results(text: str) -> List[Tuple[int, bytes, bytes]]`:** mỗi dòng `<case> <clock> <tag hex> <ciphertext hex>` cho bộ (clock, tag, ciphertext).
  - **`core_latency.measure(cases: Optional[List[Case]] = None) -> List[dict]`:**
    - Mỗi dict: `{"case", "newkey", "aad", "blocks", "clocks", "overhead"}`, với `overhead = clocks - aad - blocks`.
    - Ném `AssertionError` khi tag hoặc ciphertext khác `gcm_model.run_message`.
    - Ném `AssertionError` khi case 0 khác NIST TC2: ciphertext `0388dace60b6a392f328c2b971b2fe78`, tag `ab6e47d42cec13bdf53a67b21257bddf`.
  - **CLI:** `python -m host.core_latency`, chạy trong `realtime_env/`. In bảng gồm case, đổi key, AAD, block, clock, phần thêm. Kết quả lưu bằng `metrics.save_measurement("m1", results)`.
- **Testbench `tb_core_latency`:**
  - **Tham số chạy:** `+stim=<path>`, `+out=<path>`. Chu kỳ 20 ns; giữ reset 5 chu kỳ.
  - **Trình tự bắt tay:** mỗi case lặp đúng trình tự của `aes_gcm_engine.sv`, các trạng thái `WRAP_START_KEY_IV` → `WRAP_WAIT_AAD_READY` → `WRAP_STREAM_AAD` hoặc `WRAP_HOLD_AAD_LAST` → `WRAP_WAIT_DATA_READY` → `WRAP_STREAM_PT` hoặc `WRAP_HOLD_PT_LAST` (dòng 547–640).
    - Khác duy nhất: case "giữ key" chỉ kéo `load_IV`, không kéo `load_key`.
    - Không có AAD thì kéo `no_AAD`.
  - **Đếm clock:** từ cạnh lên có `load_IV = 1` tới cạnh lên đầu tiên thấy `tag_valid = 1`. Thu `data_out` ở mỗi chu kỳ `data_valid = 1`.
  - **Giữa hai case:** chờ `finish`, thêm 1 chu kỳ rồi mới sang case kế.
  - **In ra:** mỗi case một dòng `CORE_LAT case=%0d newkey=%0d aad=%0d blocks=%0d clocks=%0d`; cuối cùng `CORE_LAT_DONE cases=%0d`. Dòng kết quả ghi vào `+out`.
  - **Bộ nhớ:** mảng AAD và dữ liệu chứa tối đa 128 block.

- [ ] **Step 1: Write the failing tests** in `realtime_env/tests/test_core_latency.py`

```python
import pytest

from host import core_latency, rtl_sim


def questa_installed():
    try:
        rtl_sim.questa_tool("vsim")
        return True
    except OSError:
        return False


def test_first_case_is_nist_test_case_2():
    case = core_latency.make_cases()[0]
    assert case.newkey and case.key == bytes(16) and case.iv == bytes(12)
    assert case.data == bytes(16) and case.aad == b""


def test_keep_key_cases_reuse_the_previous_key_with_a_new_iv():
    cases = core_latency.make_cases()
    assert len(cases) == len(core_latency.SHAPES)
    for before, after in zip(cases[::2], cases[1::2]):
        assert before.newkey and not after.newkey and after.key == before.key and after.iv != before.iv


def test_stimulus_line_lists_flags_counts_and_hex(tmp_path):
    path = tmp_path / "in.txt"
    core_latency.write_stimulus(path, [core_latency.Case(True, bytes(16), bytes(12), b"", bytes(16))])
    assert path.read_text(encoding="ascii").split() == ["1", "0", "1", "00" * 16, "00" * 12, "00" * 16]


def test_parse_results_reads_clock_tag_and_ciphertext():
    text = f"0 23 {'ab' * 16} {'cd' * 32}\n"
    assert core_latency.parse_results(text) == [(23, bytes([0xAB]) * 16, bytes([0xCD]) * 32)]


@pytest.mark.skipif(not questa_installed(), reason="QuestaSim not installed")
def test_the_core_takes_one_block_per_clock():
    results = core_latency.measure()
    kept = {result["blocks"]: result for result in results if not result["newkey"]}
    assert kept[94]["clocks"] - kept[1]["clocks"] == 93
    assert all(result["overhead"] < 60 for result in results)
```

Nếu test cuối đỏ trên máy có QuestaSim, sửa con số "1 block mỗi clock" trong `showcase_design.md` theo số đo. Không sửa test để nó xanh.

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest realtime_env/tests/test_core_latency.py -q`
Expected: FAIL with `ImportError: cannot import name 'core_latency'`

- [ ] **Step 3: Implement `core_latency.py` and `tb_core_latency.sv` with the interfaces above**

- [ ] **Step 4: Run the tests and the measurement**

Run: `python -m pytest realtime_env/tests/test_core_latency.py -q`
Expected: 5 passed, hoặc 4 passed và 1 skipped trên máy không có QuestaSim.

Run: `cd realtime_env && python -m host.core_latency`
Expected: bảng 10 dòng; `output/showcase/measurements.json` có khóa `m1`.

- [ ] **Step 5: Commit (chỉ khi người dùng cho phép)**

```bash
git add realtime_env/rtl/aes128/tb_core_latency.sv realtime_env/host/core_latency.py realtime_env/tests/test_core_latency.py
git commit -m "Measure clocks per GCM message on the AES-128 core in QuestaSim"
```

### Task 8: Màn tổng kết và phụ lục (P0, 02/12)

**Files:**
- Create: `realtime_env/host/showcase/screens.py`
- Modify: `realtime_env/host/cli.py` (`build_showcase`: screens `0` và `t`)
- Test: `realtime_env/tests/test_showcase_screens.py`

**Interfaces:**
- **Consumes:** `metrics.Counters`, `metrics.load_measurements`, `camera_view.load_font` cùng bảng màu.
- **Produces:**
  - **`screens.IP_PROFILE: List[Tuple[str, str, str]]`:** (tên, giá trị, nhãn), giá trị đúng Phụ lục B của spec.
  - **`screens.STANDARDS`:** `["TLS 1.3 (RFC 8446 §9.1)", "QUIC (RFC 9001 §5)", "MLS/RCS (RFC 9420 §17.1)", "SRTP (RFC 7714)", "MACsec (IEEE 802.1AE)", "DLMS Suite 0"]`.
  - **`screens.LIMITS`:** 5 dòng giới hạn ở §4.4 của spec. Có câu "engine 8,66 MB/s, bộ tăng tốc của SAME54 14,47 MB/s".
  - **`screens.summary_lines(counters) -> List[str]`:** có dòng `f"Tấn công bị chặn: {counters.total_blocked}"`, dòng `f"IV lặp: {counters.duplicate_ivs}"` và một dòng cho mỗi loại tấn công.
  - **`screens.appendix_lines(measurements: dict) -> List[str]`:**

| Trường hợp | Dòng |
|---|---|
| Thiếu `m1` | `"M1: chưa đo, chạy python -m host.core_latency"` |
| Có `m1`, mỗi case | `f"{blocks} block, {'đổi key' if newkey else 'giữ key'}: {clocks} clock (thêm {overhead}) [RTL]"` |
| Thiếu `m2` | `"M2: chưa đo, chạy python -m host.sw_baseline"` |
| Có `m2` | `f"PC bật AES-NI {on:.0f} MB/s, tắt {off:.0f} MB/s [PC]"` |

  - **`screens.draw_lines(title: str, lines: List[str], size: Tuple[int, int]) -> np.ndarray`.**
  - **`cli.build_showcase`:** `screens={"0": lambda: draw_lines("Tổng kết", summary_lines(counters), size), "t": lambda: draw_lines("Phụ lục kỹ thuật", appendix_lines(metrics.load_measurements()), size)}`, với `size = (1472, 504)`.

- [ ] **Step 1: Write the failing tests** in `realtime_env/tests/test_showcase_screens.py`

```python
import pytest

pytest.importorskip("cv2")

from host.showcase import metrics, screens  # noqa: E402


def test_appendix_says_what_is_not_measured_yet():
    lines = screens.appendix_lines({})
    assert "M1: chưa đo, chạy python -m host.core_latency" in lines
    assert "M2: chưa đo, chạy python -m host.sw_baseline" in lines


def test_appendix_lists_each_m1_case():
    m1 = [{"case": 9, "newkey": False, "aad": 0, "blocks": 94, "clocks": 114, "overhead": 20}]
    assert "94 block, giữ key: 114 clock (thêm 20) [RTL]" in screens.appendix_lines({"m1": m1})


def test_appendix_answers_the_hard_question():
    assert any("14,47 MB/s" in line for line in screens.appendix_lines({}))


def test_summary_counts_blocked_attacks_and_repeated_ivs():
    counters = metrics.Counters()
    counters.block("flip")
    counters.block("replay_command")
    lines = screens.summary_lines(counters)
    assert "Tấn công bị chặn: 2" in lines and "IV lặp: 0" in lines


def test_screens_draw_at_the_requested_size():
    assert screens.draw_lines("Phụ lục", ["dòng 1"], (640, 360)).shape == (360, 640, 3)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest realtime_env/tests/test_showcase_screens.py -q`
Expected: FAIL with `ImportError: cannot import name 'screens'`

- [ ] **Step 3: Implement `screens.py` and wire screens `0` and `t` in `cli.build_showcase`**

- [ ] **Step 4: Run the whole suite**

Run: `python -m pytest realtime_env/tests -q`
Expected: mọi test PASS.

- [ ] **Step 5: Commit (chỉ khi người dùng cho phép)**

```bash
git add realtime_env/host/showcase/screens.py realtime_env/host/cli.py realtime_env/tests/test_showcase_screens.py
git commit -m "Add the showcase summary and technical appendix screens"
```

### Task 9: Kịch bản thuyết trình và bảng số liệu (P0, 04/12)

**Files:**
- Create: `realtime_env/docs/showcase.md`
- Modify: `realtime_env/README.md` (thêm mục "Showcase" ngay sau "Cách chạy")

**Nội dung `showcase.md`:**
- **Cách chạy:** `python realtime_env/main.py showcase`; menu "4 Showcase"; `--advanced --source <video>` khi không có webcam; bảng phím.
- **Kịch bản theo phút:**

| Phần | Thời lượng |
|---|---|
| Mở đầu | 30 s |
| Camera | 3 phút |
| Công tơ | 2–3 phút |
| Firmware, nếu Task 10 xong | 1–2 phút |
| Tổng kết | 30 s |
| Phụ lục, khi hội đồng hỏi | — |

- **Mỗi câu có con số:** ghi số dòng tương ứng trong Phụ lục C của `showcase_design.md`.
- **Câu trả lời cho câu hỏi khó:** chép từ §4.4 của spec.
- **Số đo trên kit:** fps, trễ p95, link %; điền sau Task 13.

- [ ] **Step 1: Write `showcase.md` and the README section**
- [ ] **Step 2: Check every number in `showcase.md` against Phụ lục C**

Đối chiếu tay. Expected: không có con số nào thiếu dòng nguồn.

- [ ] **Step 3: Commit (chỉ khi người dùng cho phép)**

```bash
git add realtime_env/docs/showcase.md realtime_env/README.md
git commit -m "Add the showcase talk script and fact sheet"
```

### Task 10: Cảnh cập nhật firmware (P1, 03–04/12)

**Files:**
- Create: `realtime_env/host/showcase/scene_firmware.py`
- Modify: `realtime_env/host/cli.py` (`build_showcase`: thay Placeholder `3`)
- Test: `realtime_env/tests/test_showcase_firmware.py`

**Interfaces:**
- **Consumes:**
  - Task 1: `frame.Header`, `frame.FirmwareInfo`, `frame.VENDOR`, `frame.KIND_FIRMWARE`, `frame.seal_soft`, `frame.open_ip_many`, `frame.Sealed`.
  - Task 2: `nonce.Counter`, `attacker.flip_bit`, `attacker.random_like`, `metrics.Counters`.
- **Produces:** `scene_firmware.FirmwareScene(channel, counters, image_bytes: int = 256 * 1024, key: Optional[bytes] = None)`.
  - **Thuộc tính và hằng:** `key = "3"`, `title = "Cập nhật firmware"`, `MODEL = 1`, `OLD = 0x010100`, `NEW = 0x010200`. `.installed: int` bắt đầu bằng `OLD`.
  - **Hàm:**
    - `version_text(version: int) -> str`: `0x010200` thành `"1.2.0"`.
    - `.package(version: int) -> List[frame.Sealed]`: hãng niêm phong bằng `seal_soft`, chunk 240 B, AAD là `Header` cộng `FirmwareInfo`, bộ đếm `VENDOR` chỉ tăng.
    - `.install(package: List[frame.Sealed]) -> str`.
  - **Luật cài**, theo đúng thứ tự:
    1. `open_ip_many` không trả None ở chunk nào. Nếu có, trả `f"IP từ chối chunk {k}: giữ {version_text(installed)}"`.
    2. `FirmwareInfo.index` chạy từ 0 tới `total - 1` liên tục, cùng `version` và `model == MODEL`.
    3. `version > installed`. Nếu không, trả `"Tag hợp lệ nhưng phiên bản cũ hơn: từ chối hạ cấp"`.
    4. Thành công trả `f"Đã cài {version_text(version)}"`.
  - **`on_key(key)`:**

| Phím | Việc | Kết quả |
|---|---|---|
| `u` | Cài gói `NEW` | Thành công |
| `f` | Gói `NEW` có 1 byte bị lật ở chunk `total // 2` | `counters.block("fw_modified")` |
| `r` | Gửi lại gói `OLD` đã niêm phong lúc mở cảnh | `counters.block("fw_downgrade")` |
| `i` | Dữ liệu và tag ngẫu nhiên | Trả `"IP từ chối firmware giả ở chunk 0"`, `counters.block("fw_fake")` |

  - **`compose()`:** thanh tiến trình theo `on_chunk`, phiên bản đang chạy, dòng kết quả cuối.

- [ ] **Step 1: Write the failing tests** in `realtime_env/tests/test_showcase_firmware.py`

```python
from host import links
from host.showcase import frame, metrics, scene_firmware


def make():
    counters = metrics.Counters()
    return scene_firmware.FirmwareScene(links.ModelChannel(), counters, image_bytes=2400), counters


def test_genuine_update_installs():
    scene, _ = make()
    assert scene.on_key("u") == "Đã cài 1.2.0" and scene.installed == scene_firmware.NEW


def test_a_modified_byte_is_refused_at_its_chunk():
    scene, counters = make()
    assert scene.on_key("f") == "IP từ chối chunk 5: giữ 1.1.0"
    assert scene.installed == scene_firmware.OLD and counters.blocked == {"fw_modified": 1}


def test_a_downgrade_is_refused_although_every_tag_passes():
    scene, counters = make()
    scene.on_key("u")
    assert scene.on_key("r") == "Tag hợp lệ nhưng phiên bản cũ hơn: từ chối hạ cấp"
    assert scene.installed == scene_firmware.NEW and counters.blocked == {"fw_downgrade": 1}


def test_fake_firmware_is_refused_by_the_ip():
    scene, counters = make()
    assert scene.on_key("i") == "IP từ chối firmware giả ở chunk 0"
    assert counters.blocked == {"fw_fake": 1}


def test_the_package_aad_carries_version_and_index():
    scene, _ = make()
    package = scene.package(scene_firmware.NEW)
    infos = [frame.FirmwareInfo.unpack(sealed.aad[16:]) for sealed in package]
    assert [info.index for info in infos] == list(range(10))
    assert {info.version for info in infos} == {scene_firmware.NEW}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest realtime_env/tests/test_showcase_firmware.py -q`
Expected: FAIL with `ImportError: cannot import name 'scene_firmware'`

- [ ] **Step 3: Implement `scene_firmware.py` and use it for key `3` in `cli.build_showcase`**

- [ ] **Step 4: Run the whole suite**

Run: `python -m pytest realtime_env/tests -q`
Expected: mọi test PASS.

- [ ] **Step 5: Commit (chỉ khi người dùng cho phép)**

```bash
git add realtime_env/host/showcase/scene_firmware.py realtime_env/host/cli.py realtime_env/tests/test_showcase_firmware.py
git commit -m "Add the firmware update scene: modified, downgrade and fake images refused"
```

### Task 11: Công tơ, tấn công giả lệnh (P1, 04/12)

**Files:**
- Modify: `realtime_env/host/showcase/scene_meter.py` (`on_key("i")`)
- Test: `realtime_env/tests/test_showcase_meter.py`

**Interfaces:**
- **Consumes:** Task 6 `MeterScene`; Task 1 `frame.open_ip`; Task 2 `attacker.random_like`.
- **Produces:** `on_key("i")`:
  - Tạo `frame.Sealed` với `Header(frame.HEADEND, bộ đếm head-end kế tiếp, 5, frame.KIND_COMMAND)`, ciphertext 16 B ngẫu nhiên và tag 16 B ngẫu nhiên.
  - Công tơ mở bằng `open_ip`. Kết quả None: `counters.block("forge_command")`, trả `"IP từ chối lệnh giả"`, trạng thái điện giữ nguyên.

- [ ] **Step 1: Write the failing test** (thêm vào `test_showcase_meter.py`)

```python
def test_a_forged_cut_is_refused_by_the_ip():
    scene, counters = make()
    assert scene.on_key("i") == "IP từ chối lệnh giả"
    assert scene.power_on and counters.blocked == {"forge_command": 1}
```

- [ ] **Step 2: Run it to verify it fails**

Run: `python -m pytest realtime_env/tests/test_showcase_meter.py -q`
Expected: FAIL, `on_key("i")` trả None.

- [ ] **Step 3: Implement `on_key("i")` as above**
- [ ] **Step 4: Run the whole suite**

Run: `python -m pytest realtime_env/tests -q`
Expected: mọi test PASS.

- [ ] **Step 5: Commit (chỉ khi người dùng cho phép)**

```bash
git add realtime_env/host/showcase/scene_meter.py realtime_env/tests/test_showcase_meter.py
git commit -m "Show the IP refusing a forged power cut"
```

### Task 12: M2, mã hóa bằng phần mềm trên PC (P1, 04/12)

**Files:**
- Create: `realtime_env/host/sw_baseline.py`
- Test: `realtime_env/tests/test_sw_baseline.py`

**Interfaces:**
- **Consumes:** `metrics.save_measurement`; pycryptodome `Crypto.Cipher.AES`.
- **Produces:**
  - **`NO_AESNI_MASK = "~0x200000200000000"`.**
  - **`find_openssl() -> Optional[str]`:** thử `shutil.which("openssl")`, rồi `C:\Program Files\Git\usr\bin\openssl.exe` nếu file đó có.
  - **`parse_speed(output: str) -> float`:**
    - Đọc dòng bắt đầu bằng `AES-128-GCM` (không phân biệt hoa thường) trong bảng của `openssl speed`.
    - Lấy số cuối dòng, đơn vị nghìn byte mỗi giây, hậu tố `k`, rồi đổi sang MB/s.
    - Ném `ValueError` khi không có dòng đó.
  - **`measure_openssl(openssl: str, no_aesni: bool) -> float`:** chạy `openssl speed -evp aes-128-gcm -seconds 3`; khi `no_aesni`, đặt `OPENSSL_ia32cap=NO_AESNI_MASK` trong biến môi trường.
  - **`measure_pycryptodome(no_aesni: bool, seconds: float = 1.0) -> float`:** mã hóa liên tục các khối 16 KB. Khi `no_aesni`, truyền `use_aesni=False` cho `AES.new`; nếu thư viện ném `TypeError` thì trả `float("nan")`.
  - **`measure() -> dict`:**
    - Trả `{"tool": "openssl" | "pycryptodome", "aesni_on_MBps": ..., "aesni_off_MBps": ...}`.
    - Lưu bằng `metrics.save_measurement("m2", ...)`.
  - **CLI:** `python -m host.sw_baseline` in kết quả.

- [ ] **Step 1: Write the failing tests** in `realtime_env/tests/test_sw_baseline.py`

```python
import pytest

from host import sw_baseline

SAMPLE = """type             16 bytes     64 bytes    256 bytes   1024 bytes   8192 bytes  16384 bytes
AES-128-GCM     612345.67k  1702345.12k  3801234.56k  5123456.78k  5634567.89k  5678901.23k
"""


def test_parse_speed_takes_the_largest_block_in_mb_per_s():
    assert sw_baseline.parse_speed(SAMPLE) == pytest.approx(5678.90123, rel=1e-6)


def test_parse_speed_refuses_output_without_the_table():
    with pytest.raises(ValueError):
        sw_baseline.parse_speed("error: unknown cipher")


def test_pycryptodome_fallback_reports_a_positive_rate():
    assert sw_baseline.measure_pycryptodome(False, seconds=0.2) > 0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest realtime_env/tests/test_sw_baseline.py -q`
Expected: FAIL with `ImportError: cannot import name 'sw_baseline'`

- [ ] **Step 3: Implement `sw_baseline.py` with the interfaces above**
- [ ] **Step 4: Run the tests and one measurement**

Run: `python -m pytest realtime_env/tests/test_sw_baseline.py -q`
Expected: 3 passed

Run: `cd realtime_env && python -m host.sw_baseline`
Expected: hai số MB/s; `output/showcase/measurements.json` có khóa `m2`.

- [ ] **Step 5: Commit (chỉ khi người dùng cho phép)**

```bash
git add realtime_env/host/sw_baseline.py realtime_env/tests/test_sw_baseline.py
git commit -m "Measure software AES-128-GCM on the PC with and without AES-NI"
```

### Task 13: Tổng duyệt trên kit (P0 vào 03/12, cả P1 vào 04/12)

**Không viết code mới.** Ghi kết quả vào mục "Số đo trên kit" của `showcase.md`.

- [ ] **Step 1: Program and self-test**

Nạp `aes128_uart_12m_top` theo mục 3 của `INSTRUCTIONS.md`, rồi chạy:

```bash
python realtime_env/main.py --advanced selftest --aes 128
```

Expected: mọi vector NIST PASS.

- [ ] **Step 2: Cảnh camera**

Chạy `python realtime_env/main.py showcase` hoặc chọn menu "4 Showcase", vào cảnh 1.

| Bước | Đạt khi |
|---|---|
| E, chờ ít nhất 1 000 khung | Thẻ "Tag" báo 0 lỗi |
| F, R, I, mỗi phím một lần | Bộ đếm chặn đúng 1, 1, 1 |

- [ ] **Step 3: Cảnh công tơ**

| Phím | Đạt khi |
|---|---|
| C, D | Trạng thái điện đổi đúng |
| F, R | Bộ đếm chặn đúng |
| I (nếu Task 11 xong) | Bộ đếm chặn đúng |

- [ ] **Step 4: Cảnh firmware (nếu Task 10 xong)**

| Phím | Đạt khi |
|---|---|
| U | Cài 1.2.0 |
| F | Chặn ở chunk giữa |
| R | Từ chối hạ cấp |
| I | Chặn ở chunk 0 |

- [ ] **Step 5: Màn tổng kết và phụ lục**

| Phím | Đạt khi |
|---|---|
| 0 | `IV lặp: 0`; số tấn công bị chặn khớp các bước trên |
| T | M1 và M2 hiện số đo |

- [ ] **Step 6: Ghi số đo**

Ghi fps, trễ p95, link % từ `logs/*_frames.csv` của lần chạy vào `showcase.md`, nhãn [kit].
