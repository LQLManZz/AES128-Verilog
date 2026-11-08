# Kế hoạch thiết kế lại menu, tập trung UART 12 Mbaud (2026-11-03)

Trạng thái: **xong 03/11/2026, chờ đo trên kit**. Bản sao trước khi sửa: `../backups/realtime_env_2026-11-03_pre_menu_redesign/` (ngoài realtime_env để pytest không gom nhầm).

## Quyết định đã chốt

| Mục | Quyết định |
|---|---|
| Kiểu menu | Ít chữ, chỉ hỏi điều cần chọn hoặc nhập, mặc định UART 12 Mbaud |
| Mở khoá | `--advanced`, khoá cả menu lẫn dòng lệnh |
| Menu chính | `1 Camera   2 Img   3 Raw text   0 Exit`, thêm `4 Self-test NIST` khi `--advanced` |
| Chạy trên | `[1 FPGA, 2 Sim]`, `--advanced` mở thêm giả lập emu và RTL |
| Sau khi chạy | Quay lại menu |
| Key, IV | Nhập mỗi lần, chặn lặp lại cặp key + IV trong cùng phiên |
| Bộ đệm camera | Cố định 2 khung, bỏ `--buffer-frames` |
| Codec camera | H.264 mặc định (x264 ultrafast, zerolatency, không B-frame, intra-refresh, khung I khi lỗi tag), JPEG dự phòng qua `--advanced --codec jpeg` |
| Chất lượng | Thang 1..100, mặc định 70, quy đổi sang CRF cho H.264 |
| Cửa sổ camera | 4 ô: Xử lý, Trễ p95, Thông lượng, Tag |
| `uart_client.py` | Bỏ menu cũ, self-test chuyển sang `main.py --advanced selftest` |
| Log | `logs/<thời gian>_<chế độ>_<link>.log` + `_frames.csv`: sự kiện, từng khung, mỗi giây, console, tổng kết. Key ghi đầy đủ, `logs/` không vào git |

## Lời nhắc

```
AES-GCM | UART 12 Mbaud | COM12 (kênh D)
 1 Camera   2 Img   3 Raw text   0 Exit
> 
Chạy trên [1 FPGA, 2 Sim] (1): 
Độ phân giải WxH (640x480): 
Chất lượng 1..100 (70): 
FPGA giải mã? y/N: 
fps tối đa (0 = camera default): 
Ảnh/thư mục: 
Kích thước WxH (256x256): 
File/Raw hex: 
Tag-Reference (trống = mã hoá): 
Cipherkey hex: 
IV hex: 
AAD hex (trống): 
Cổng COM: 
Enter để về menu 
```

## Tiến độ

- [x] 0. Lưu kế hoạch
- [x] 1. `host/run_log.py`, nối log vào mọi chế độ
- [x] 2. `host/cli.py`: `--advanced`, mặc định uart12m, `selftest`, bỏ `--buffer-frames`
- [x] 3. `host/menu.py` viết lại
- [x] 4. `host/camera.py` + `host/codec.py`: đệm 2 khung, H.264
- [x] 5. `host/camera_view.py`: ô Thông lượng, ciphertext cuộn, chờ khung I
- [x] 6. `host/uart_client.py`: bỏ menu cũ
- [x] 7. Tests (332 passed)
- [x] 8. Tài liệu
- [x] 9. Kiểm tra cuối: transcript menu thường, menu --advanced, dòng lệnh bị khoá, selftest, camera H.264 và JPEG từ video qua Sim, ảnh cửa sổ docs/camera_window_h264*.png


## Đợt 2: chế độ ảnh và `--mono` (03/11/2026)

Trạng thái: **xong**. Chọn qua bản mô phỏng giao diện ảnh.

| Mục | Quyết định |
|---|---|
| Định dạng gửi | Raw pixel, cố định, không hỏi. Chế độ ảnh chưa bao giờ nén H.264; ảnh trông kém là do console thu ảnh về 256 px bằng điểm gần nhất |
| Kích thước mặc định | Kích thước gốc của ảnh, lời nhắc `Kích thước WxH (gốc): ` |
| Ảnh trong console | Kích thước gốc, giữ tỉ lệ; trên 1024 px thu nhỏ mượt, dưới 256 px phóng to bội số nguyên |
| Ẩn khỏi console | SHA-256, bảng tag mã hoá, bảng VERIFY, dòng VERIFY, cảnh báo IV, dòng `round trip OK`. Chunk lỗi và dòng `[!]` vẫn in |
| Log | Ghi đủ mọi tag mã hoá và VERIFY (dòng `TAG`), SHA-256, kết quả round trip |
| Đường dẫn | Ngắn, tính từ `realtime_env/` |
| File kết quả | Giữ nguyên như cũ |
| `--mono` | Chỉ Img, không cần `--advanced`; menu hỏi key, IV ở vòng Img đầu, AAD không có; dòng lệnh: mọi ảnh bắt đầu từ cùng IV; lệnh khác bị từ chối |

- [x] `host/console.py`: `display_size`, ảnh giữ tỉ lệ trong console PNG và terminal
- [x] `host/image_io.py`: `size=None` giữ kích thước gốc
- [x] `host/cli.py`: console ảnh gọn, `log_tags`, `short_path`, `--mono`
- [x] `host/run_log.py`: `table()`
- [x] `host/menu.py`: kích thước gốc, `--mono`
- [x] Tests: `test_mono.py`, sửa `test_console.py`, `test_cli.py`, `test_menu.py` (343 passed)
- [x] Chạy `boat.512.tiff` qua Sim với cùng key và IV như lần chạy kit 09:28: tag chunk 0, 1, 1091, 1092 khớp từng byte với kit


## Đợt 3: tag đối chiếu trong log, `--mono` cho mọi chế độ (03/11/2026)

Trạng thái: **xong**.

| Mục | Quyết định |
|---|---|
| Tag trong log | Mọi chế độ ghi từng chunk: mã hoá `TAG (IP)` cạnh `TAG-REF (model)`; giải mã `TAG-REF (lúc mã hoá)` cạnh `TAG (IP tính)`, `VERIFY (IP)`, `SO SÁNH`; self-test cạnh tag NIST; camera theo `khung/chunk` |
| `--mono` | Dùng cho raw, image, camera, không cần `--advanced` |
| Menu | Mặc định `--mono`: key, IV hỏi ở vòng đầu của bất kỳ chế độ nào, AAD trống; `--no-mono` trở về cách cũ |

- [x] `host/tagcheck.py` (mới), `host/run_log.py` (`table` không tiêu đề khi nối bảng)
- [x] `host/cli.py`, `host/camera.py`, `host/selftest.py`: ghi tag đối chiếu
- [x] `host/menu.py`, `host/cli.py`: `--mono` mọi chế độ, mặc định của menu, `--no-mono`
- [x] Tests: `test_tagcheck.py` (mới), `test_mono.py`, `test_menu.py` (351 passed)
