# Production notes — AES-GCM IP Core explainer

## Thông số đầu ra

| Mục | Giá trị |
|---|---|
| File | `AES_GCM_explainer_vi.mp4` |
| Khung hình | 1920 × 1080 (16:9, đã chốt với người dùng vì spec ghi cả "16:9" lẫn "1080×1920") |
| Tốc độ khung | 30 fps |
| Video | H.264 (libx264, CRF 18, preset veryfast, yuv420p) |
| Âm thanh | AAC 192 kbps stereo, chuẩn hoá loudness −20 LUFS |
| Thời lượng | ≈ 12 phút 50 giây, 29 cảnh, 5 phần |
| Lời dẫn | Không voice-over (theo yêu cầu); caption tiếng Việt đốt thẳng vào hình + file `.srt` đi kèm |

## Phạm vi nội dung

- Nguồn: `RTL/` (AES_GCM, AES_256_GCM, AES-CTR, GCM-GHASH, CU, Key_Expansion_256), `realtime_env/` (host Python,
  `rtl/common`, `esp32_bridge`, docs), `README.md`, `demo.md`, ghi chú thiết kế trong `Quang Long/`.
- Loại trừ mọi đường dẫn trong `.gitignore` (`edaplayground/`, `test/`, `AES-GCM-Libero`, log, `*.tcl` ngoài `rtl/common`…).
- RTL chỉ mô tả ở mức kiến trúc/thiết kế; Python được giải thích ở mức cơ bản (đọc từng dòng `build_packet`,
  list comprehension trong `build_tx`, chuỗi gọi pycryptodome).

## Kiểm tra độ chính xác (đối chiếu trực tiếp với mã nguồn)

| Nội dung trên màn hình | Đối chiếu |
|---|---|
| `data_type` 01 → H, 10 → keystream, 11 → E | `AES_CTR.sv`, `type_generator.sv`, `output_unit.sv` |
| counter_block = {IV, CTR+1}; J0 chốt khi CTR = 0 | `counter_block_generator.sv`, `J0_register.sv` |
| KeyExpansion 10 chu kỳ (0→9), bản 256: 13 chu kỳ, sub_only khi round_index lẻ | `Counter.sv`, `Counter_256.sv` |
| Pipeline 12 tầng (first, R1–R9, last, reg11) / 16 tầng | `AES_encryption.sv`, `AES_256_encryption.sv` |
| `AES_finish`, `data_req = (data_type[10] == 2'b10)` | `AES_encryption.sv` |
| FIFO 16 × 129 bit | `AES_CTR.sv` (`FIFO #(.DATA_SIZE(129),.DEPTH(16))`) |
| Karatsuba X128 → X8 (3⁴ = 81 bộ nhân 8 bit), ReductionBlock theo x¹²⁸+x⁷+x²+x+1, đảo bit | `GF128bitMultiply.sv`, `GHASH.sv` |
| length_block = {AAD_cnt, 3'd0, CT_cnt, 3'd0}, +16 mỗi khối | `LengthBlockCounter.sv` |
| H_reg reset bởi `~rst_n \| load_key`; verify_pass = mode && valid && tag == tag_ref | `TagProcessing.sv` |
| CU 11 trạng thái và các nhánh tắt | `CU.sv` |
| RX FIFO 2048 B, Wrapper FSM, UART 120 MHz + toggle synchronizer | `aes_gcm_engine.sv`, `aes_uart_12m_top.sv`, `docs/architecture.md` |
| Opcode 0x01–0x07, 0x81–0x92, 0xE0–0xE2, tối đa 15 khối | `host/protocol.py`, `docs/protocol.md` |
| Cửa sổ 32 message, ngân sách 1900 B cho UART | `host/links.py` (`BURST_MESSAGES`, `UART_RX_BUDGET`) |
| Tốc độ các link 0,17 / 0,91 / 3,16 / 4,22 MB/s | `realtime_env/README.md` |
| JPEG ~36 KB vs H.264 ~3–5 KB, UART bận ~20 % | `realtime_env/README.md` (mục Codec) |
| Số liệu ASIC/FPGA/kiểm chứng | `README.md` |
| Giá trị byte trên màn hình (state AES, ciphertext, tag) | Tính thật từ vector NIST (key `feffe992…`, IV `cafebabe…`) bằng `aes_ref.py` và pycryptodome |

Phần mang tính **minh họa** được ghi rõ ngay trên hình: dòng "LỆCH" trong bảng log ở cảnh gcm_model (giả lập lỗi),
mockup cửa sổ camera (vẽ lại, không phải ảnh chụp), các trích đoạn code có nhãn "(rút gọn)".

## Quyết định thiết kế

- **Một hệ thiết kế cho toàn video**: nền navy `#151827` + lưới 40 px, vignette, 3 quầng sáng trôi rất chậm theo
  thời gian toàn cục (nên liền mạch giữa các file cảnh). Inter cho chữ, JetBrains Mono cho code/tín hiệu.
- **Màu mang nghĩa**: vàng = dữ liệu vào/điểm cần chú ý, cyan = luồng mã hóa/khối xử lý, xanh lá = đầu ra hợp lệ/tag,
  đỏ = lỗi/tấn công, xám = phụ.
- **Caption là lời dẫn**: không có voice-over nên caption hiện từng từ (35 ms/từ, trượt 10 px + fade), từ khoá tô màu,
  bóng mờ tối phía dưới để đọc được trên mọi nền; dải gradient đáy màn hình giữ vùng caption sạch.
  Caption 2 dòng được cân bằng độ dài.
- **Mỗi beat caption kích hoạt đúng một thay đổi hình ảnh** (thẻ sáng lên, mũi tên vẽ ra, highlight dòng code),
  nên người xem luôn biết caption đang nói về phần nào.
- **Chuyển cảnh**: cùng một kiểu cho mọi cảnh — nội dung mờ dần + blur + trượt 18 px, nền và header giữ nguyên;
  không dùng zoom hay preset ngẫu nhiên. Nhãn phần ở header chỉ fade khi đổi phần; thanh tiến trình trên cùng có mốc vàng cho từng phần.
- **Animation giải thích**: ma trận AES chạy đúng 4 phép biến đổi với giá trị thật; token mang nhãn `data_type`
  chạy qua pipeline; FSM có token trạng thái đi theo 3 kịch bản; cửa sổ trượt 32 message được animate.
- **Ký tự đặc biệt**: engine tự chuyển sang DejaVu cho glyph thiếu (⁻ trong JetBrains Mono) và cho ⊕ của Inter (quá to).

## Âm thanh

- Nhạc nền tự tổng hợp (không dùng tài nguyên có bản quyền): pad hợp âm Am9 – Fmaj7 – C(add9) – G6, 84 BPM,
  bass sin, arpeggio pluck thưa, lọc thông thấp; fade in 3 s / fade out 4 s.
- SFX tiết chế: "whoosh" lọc dải ở mỗi lần chuyển cảnh (−24 dB), "tick" rất nhỏ khi caption mới xuất hiện (−30 dB,
  pan trái/phải luân phiên), chime ở đầu và cuối video.

## Quy trình render

1. `render.py still <cảnh> <t>`: kiểm tra khung hình ở thời điểm dày đặc nhất của mỗi cảnh (đã QA tất cả 29 cảnh,
   sửa chồng lấn chữ/mũi tên, glyph thiếu, caption mồ côi).
2. `render.py scenes …`: mỗi cảnh một file MP4 cùng thông số (2 tiến trình song song), ghi tên tạm rồi đổi tên khi ffmpeg thoát 0.
3. `audio.py` → `audio.wav`; ghép bằng concat demuxer `-c copy`, mux âm thanh `-c:v copy`, loudnorm −20 LUFS.
4. `makedocs.py` sinh `KICH_BAN.md`, `STORYBOARD.md`, `.srt` từ chính dữ liệu cảnh nên luôn khớp video.

## Sửa video về sau

- Sửa caption/hình một cảnh: chỉnh `scenes_*.py`, render lại đúng cảnh đó; nếu thời lượng cảnh đổi thì
  chạy lại `audio.py` và `makedocs.py`, rồi ghép lại.
- Đổi nhạc: chỉ cần `audio.py` + mux lại với `-c:v copy`.
