# Danh sách asset

Mọi hình ảnh trong video được **vẽ bằng code** (Skia) lúc render — không dùng stock footage, ảnh chụp hay tài nguyên có bản quyền.

## Font

| Font | Dùng cho | Nguồn |
|---|---|---|
| Inter (Medium/SemiBold/Bold/Black) | Tiêu đề, caption, nhãn | SIL OFL |
| JetBrains Mono (Regular/Medium/SemiBold/Bold) | Code, tên tín hiệu, giá trị hex | SIL OFL, GitHub JetBrains/JetBrainsMono v2.304 |
| DejaVu Sans / Sans Mono | Glyph dự phòng (⊕, ⁻) | Bitstream Vera license |

## Thành phần đồ họa (engine.py)

| Thành phần | Mô tả |
|---|---|
| `background` | Nền navy #151827, lưới 40/200 px, vignette, 3 quầng sáng trôi theo thời gian toàn cục |
| `card` / `node` / `box` | Thẻ bo góc 14 px, viền màu nhấn 2 px, glow mềm tuỳ chọn |
| `chip` | Nhãn dạng viên thuốc (tên file, tín hiệu, opcode) |
| `code` | Cửa sổ code có 3 chấm, số dòng, tô cú pháp SystemVerilog/Python, highlight vùng dòng |
| `table` | Bảng có header màu, hàng hiện tuần tự |
| `bitbar` | Thanh bit-field (counter_block, length_block, packet) |
| `arrow` / `flow` / `packet` | Mũi tên vẽ dần, dòng chấm phát sáng chạy theo đường, token có nhãn |
| `xor` | Ký hiệu ⊕ dạng mạch |
| Caption | Chữ hiện từng từ, từ khoá tô màu, bóng đổ, cân bằng 2 dòng |

## Hình minh họa riêng theo cảnh

| Cảnh | Asset |
|---|---|
| 00 | Dải 16 byte plaintext → ciphertext thật (NIST TC) |
| 01 | Icon mắt, bút, dấu ✓ (vector) |
| 03 | Ma trận state 4×4 với giá trị AES thật (`aes_ref.py`) |
| 11 | Sơ đồ MultiplicativeInv (Imp, S, C, X, Inv, ImpInv, Affine) |
| 14 | Kim tự tháp Karatsuba 1–3–9–27–81 |
| 17 | Đồ thị FSM 11 trạng thái |
| 19 | Sơ đồ hai miền clock của aes_gcm_engine |
| 25 | Ảnh phong cảnh trừu tượng (vector) + nhiễu ciphertext động (numpy) cho mockup cửa sổ camera |

## Âm thanh (audio.py, tự tổng hợp)

| Asset | Mô tả |
|---|---|
| Nhạc nền | Pad Am9–Fmaj7–C(add9)–G6, 84 BPM, bass sin, arpeggio pluck, lọc thông thấp, ≈ −23 dBFS RMS |
| Whoosh | Nhiễu trắng lọc dải quét 300 → 2900 Hz, 0,7 s, mỗi lần chuyển cảnh |
| Tick | Sin 1900 → 1200 Hz, 60 ms, khi caption mới xuất hiện |
| Chime | 3 họa âm (A5, E6, A6) tắt dần, đầu và cuối video |

## Mã nguồn sản xuất (thư mục `source/`)

| File | Vai trò |
|---|---|
| `engine.py` | Design system + primitive vẽ |
| `framework.py` | Đăng ký cảnh, tính thời lượng từ caption, header, caption, chuyển cảnh |
| `scenes_a.py` | Mở đầu, Phần 1, Phần 2 |
| `scenes_b.py` | Phần 3 (từng module RTL) |
| `scenes_c.py` | Phần 4 (realtime_env) và tổng kết |
| `aes_ref.py` | Tính giá trị AES thật cho ma trận state |
| `story.py` | Mô tả hình ảnh từng cảnh cho storyboard |
| `render.py` | Render still / từng cảnh ra MP4 |
| `audio.py` | Tổng hợp nhạc + SFX |
| `makedocs.py` | Sinh kịch bản, storyboard, SRT |

Yêu cầu: `pip install skia-python numpy pillow soundfile scipy`, ffmpeg, font Inter + JetBrains Mono (đường dẫn trong `engine.py`).
