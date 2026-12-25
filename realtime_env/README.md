# realtime_env

Môi trường chạy IP AES-GCM trên PolarFire SoC Discovery Kit: RTL tích hợp, host Python và firmware FX2LP nằm chung một chỗ. Một script duy nhất, mặc định chạy UART 12 Mbaud. Hai đường truyền còn lại (USB 2.0 qua CY7C68013A, SPI qua FT232H), các bộ giả lập và tuỳ chọn phụ mở bằng `--advanced`. Key, IV và AAD luôn do người dùng đưa vào. Mỗi lần chạy ghi một file log trong `logs/`.

Hướng dẫn build, nối dây và bring-up nằm trong [INSTRUCTIONS.md](INSTRUCTIONS.md). Định dạng lệnh nằm trong [docs/protocol.md](docs/protocol.md).

## Cấu trúc

```
realtime_env/
├── main.py          Điểm vào duy nhất
├── host/            Python: giao thức, đường truyền, firmware FX2LP, ảnh, camera, menu
├── rtl/             common/ (engine, link, constraint, script build), aes128/, aes256/, legacy/
├── docs/            Giao thức, kiến trúc
├── tests/           pytest
├── input/           Ảnh đầu vào, gitignore
├── output/          Kết quả, gitignore
└── logs/            Log mỗi lần chạy, gitignore
```

## Cài đặt

```bash
pip install -r realtime_env/requirements.txt
```

## Cách chạy

Chạy không tham số để mở menu. Menu dùng UART 12 Mbaud, tự tìm cổng kênh D của kit và quay lại sau mỗi lần chạy:

```bash
python realtime_env/main.py
```

```
── AES-GCM · UART 12 Mbaud · COM12 (kênh D) · mono ───────────────────────────
  1 Camera   2 Ảnh   3 Raw text   4 Showcase   0 Thoát
› 1
  Chạy trên 1 FPGA · 2 Sim [1]  ›
  Độ phân giải WxH [640x480]    ›
  Chất lượng 1–100 [70]         ›
  FPGA giải mã? [y/N]           ›
  fps tối đa [0 = theo camera]  ›
  Cipherkey hex                 ›
  IV hex                        ›
  AAD hex [trống]               ›
```

Nhấn Enter để dùng giá trị trong ngoặc vuông. Không thấy kit thì menu hỏi `Cổng COM` một lần cho cả phiên.

Menu chạy `--mono` mặc định: `Cipherkey hex`, `IV hex` và `AAD hex` chỉ hỏi ở vòng đầu, dù vòng đó là Camera, Ảnh hay Raw text, và mọi vòng sau dùng lại. Enter ở câu AAD nghĩa là không có AAD. `python main.py --no-mono` trở về cách cũ: hỏi key, IV, AAD mỗi vòng và từ chối chạy lại cùng key với IV trùng 8 byte đầu, vì 4 byte cuối là bộ đếm chunk.

Hoặc đưa đủ tham số. Không có `--advanced` thì dòng lệnh chỉ nhận những gì menu thường hỏi: `--link uart12m`, `--sim model`, `-p`, `--key`, `--iv`, `--aad`, `--size`, `--quality`, `--fpga-decrypt`, `--fps`, `--data`, `--file`, `--op`, `--tag`.

```bash
python realtime_env/main.py raw --key <hex> --iv <hex> --aad <hex> --data <hex>
```

```bash
python realtime_env/main.py camera -p COM12 --key <hex> --iv <hex> --quality 70
```

`--advanced` mở mọi đường truyền, bộ giả lập, tuỳ chọn và các lệnh `selftest`, `sample`. Cờ đứng ở đâu trên dòng lệnh cũng được. Không có cờ thì chương trình báo `[!] --link fx2 cần --advanced` và dừng:

```bash
python realtime_env/main.py --advanced
python realtime_env/main.py --advanced raw --link fx2 --key <hex> --iv <hex> --file frame.jpg
python realtime_env/main.py --advanced image photo.png --link fx2 --key <hex> --iv <hex> --size 64x64
python realtime_env/main.py --advanced camera --link fx2 --sim emu --codec jpeg --key <hex> --iv <hex>
python realtime_env/main.py --advanced selftest --aes 256 -p COM12
```

### Đường truyền

| `--link` | Tốc độ RTL mô phỏng | Phần cứng |
|---|---|---|
| `uart12m` | 0,91 MB/s | USB-C J4, đã chạy trên kit |
| `fx2` | 5,43 MB/s | Board CY7C68013A ở J10, USB 2.0, chưa nối board |
| `spi30` | 3,16 MB/s | FT232H ở J5 |
| `soc` | không có | IP trên fabric qua FIC0, PC nối kit bằng LAN J3, cần `kit/soc_server`. Tin 16 KB (mặc định của link LAN): 1 MB raw 1,95 MB/s phía PC, IP 19,9 MB/s trên kit (240 B: 0,59 và 1,53 MB/s). Kit đang chạy bitstream DMA (cửa sổ `0x6010_0000`); quay lại bản LED xem `kit/soc_server/README.md` |
| `socsw` | không có | Golden model OpenSSL trên 1 lõi U54, cùng server. Tin 16 KB: 1 MB raw 1,49 MB/s phía PC, OpenSSL 4,9 MB/s trên kit |

`uart2m` và `spi40` (ESP32-S3 qua Wi-Fi) đã bỏ từ 08/11/2026. `fx2` cần WinUSB trên FX2LP và `pyusb`; firmware được nạp vào RAM mỗi lần mở link. Xem mục 4 và 6 của [INSTRUCTIONS.md](INSTRUCTIONS.md).

`soc` và `socsw` cần `--advanced` (menu 6 và 7), kit mặc định `--soc-host 169.254.36.90`, không có `--sim rtl`/`emu`. Key và IV của hai link này luôn lấy từ TRNG phần cứng của kit, không nhập tay. Menu mono (mặc định) đọc key một lần ở vòng đầu và giữ cả phiên, IV mới mỗi lần chạy; `--no-mono` thì key và IV mới mỗi lần. Hai link này gửi mỗi tin GCM 16 KB (`--chunk-blocks` 1..4096, mặc định 1024) trên nhiều gói 240 B; các link FPGA giữ nguyên 15 block/tin, từng byte như trước. Xem [kit/soc_server/README.md](kit/soc_server/README.md).

Không cần phần cứng thì thêm một trong ba giá trị `--sim`:

| `--sim` | Việc làm |
|---|---|
| `model` | Software model, không có ràng buộc thời gian |
| `rtl` | QuestaSim đúng tốc độ của link đó |
| `emu` | Software model trả lời theo lịch đo được của link đó, dùng để chạy camera khi chưa có kit. Xem mục 1 của [INSTRUCTIONS.md](INSTRUCTIONS.md) |

Tốc độ trên là đoạn tới FPGA với host lý tưởng. Với `fx2`, giới hạn là `aes_gcm_engine`, không phải USB: xem mục 10 của [INSTRUCTIONS.md](INSTRUCTIONS.md).

### Chế độ xử lý

| Lệnh | Việc làm |
|---|---|
| `raw --data` | Đúng một message GCM từ giá trị bạn đưa, tối đa 240 byte. `--op decrypt --tag <hex>` để giải mã có `VERIFY` |
| `raw --file` | File nhị phân bất kỳ: chia chunk, mã hoá, giải mã, so từng byte |
| `image` | Ảnh hoặc thư mục ảnh, gửi nguyên pixel nên không mất dữ liệu. Giữ kích thước gốc của ảnh, `--size WxH` để đổi. In từng bước và lưu `console_<link>.png`. `--mono` giữ key, IV và AAD cố định, xem mục dưới |
| `camera` | PC nén H.264, FPGA mã hoá, PC giải mã và giải nén. `--quality` 1..100, mặc định 70 (CRF 23). `--fpga-decrypt` cho FPGA giải mã và kiểm tag, gấp đôi dữ liệu trên đường truyền. `--fps N` gửi tối đa N khung mỗi giây. Với `--advanced`: `--codec jpeg` dùng JPEG như trước, `--source <video>` thay camera, hoặc `--source rtsp://...` lấy camera IP qua mạng |
| `selftest` | Chỉ với `--advanced`. Chạy các vector NIST qua đường truyền đang chọn, `--aes 128` hoặc `256` |

### Console của chế độ ảnh

![Console ảnh 512×512 với --mono, chạy qua software model](docs/console_image_mono.png)

- **Window ảnh** mở sau khi chạy xong, như window camera: ảnh gốc, ảnh mã và ảnh giải mã cạnh nhau, đúng từng pixel. Ảnh trên 512 px được thu nhỏ mượt, ảnh dưới 256 px được phóng to theo bội số nguyên. Ô dưới ghi kích thước, số chunk và kết quả tag. Thư mục nhiều ảnh: ←/→ hoặc n/p để đổi ảnh, q hoặc Esc để đóng. Terminal không in ảnh nữa: ảnh chỉ xem trong window và trong `console_<link>.png`. Chỉ mở khi chạy trong terminal; `--advanced ... --no-window` để tắt.
- **Ảnh hiện ở kích thước gốc** và giữ đúng tỉ lệ. Ảnh lớn hơn 1024 px được thu nhỏ mượt. Ảnh nhỏ hơn 256 px được phóng to theo bội số nguyên, mỗi pixel thành một ô vuông rõ.
- **Đường dẫn ngắn**, tính từ `realtime_env/`.
- **Không in ra console:** SHA-256, bảng tag mã hoá, bảng VERIFY, dòng `VERIFY`, cảnh báo IV và dòng `round trip OK`. Tất cả nằm trong file log, bảng tag ghi đủ mọi chunk không rút gọn.
- **Vẫn in khi có lỗi:** chunk lỗi tag kèm tiêu đề cột, và dòng `[!] <ảnh>: ...`.
- Chế độ `raw --file` giữ console như cũ, với `--show-chunks` chunk đầu và cuối.

### `--mono`

Key, IV và AAD cố định qua mọi lần chạy. Dùng được cho `raw`, `image`, `camera`, không cần `--advanced`, đứng ở đâu trên dòng lệnh cũng được. Menu bật sẵn, `--no-mono` để tắt.

| Ở đâu | Việc làm |
|---|---|
| Menu (`python main.py`) | Vòng đầu tiên hỏi `Cipherkey hex:`, `IV hex:` và `AAD hex (trống):`. Các vòng sau, mọi chế độ, in `Cipherkey, IV, AAD cố định (--mono)` và dùng lại |
| Dòng lệnh `image` | Mỗi ảnh trong thư mục bắt đầu lại từ đúng `--iv`, nên cùng ảnh luôn ra cùng `cipher.png` và cùng tag. Không có `--mono` thì IV tăng tiếp từ ảnh này sang ảnh sau |
| Dòng lệnh `raw`, `camera` | Một lần chạy vốn bắt đầu từ `--iv`; cờ chỉ ghi `Chế độ --mono` vào console và log |

Trong một lần chạy, 32 bit cuối của IV vẫn tăng theo chunk, và với camera theo từng khung. Giữa các ảnh và các lần chạy thì IV lặp lại, nên GCM mất an toàn: chỉ dùng cho demo.

### Codec của camera

H.264 là mặc định vì gửi ít byte hơn JPEG 5 đến 9 lần ở cùng chất lượng. Đo trên clip 640×480 dựng từ ảnh mẫu: JPEG q70 khoảng 36 KB mỗi khung, H.264 chất lượng 70 khoảng 3–5 KB. Ở 30 fps, UART 12 Mbaud chỉ bận khoảng 20% thay vì gần đầy, nên `--fpga-decrypt` cũng giữ được 30 fps.

| Cấu hình x264 | Lý do |
|---|---|
| `ultrafast`, `zerolatency`, không B-frame | Khung ra ngay khi vào, giải nén được ngay khi nhận |
| Intra refresh, chu kỳ 1 giây | Không có khung I lớn định kỳ chặn đường truyền |
| Khung IDR ngay sau khung lỗi tag | Khung H.264 phụ thuộc nhau. Sau khung lỗi, các khung đúng tag vẫn chưa hiện được cho tới khung IDR, console ghi số khung `Chờ I` |
| Không bỏ khung đã nén | Khi đường truyền chậm hơn camera, khung bị bỏ ở camera trước khi nén |

Cần `pip install av`. Thiếu PyAV hoặc libx264 thì chương trình tự dùng JPEG, in `[!]` và ghi vào log. Kích thước khung H.264 phải chẵn.

Kích thước mỗi khung H.264 thay đổi theo mức chuyển động của cảnh. GCM che nội dung nhưng không che độ dài, nên người nghe đường truyền đoán được cảnh đang động hay tĩnh. Với demo điều này chấp nhận được.

### Window camera

![Window camera, H.264 qua software model](docs/camera_window_h264.png)

Khi một khung lỗi tag, khung phải hiện `TAG FAIL` rồi `chờ khung I` cho tới khung IDR: xem [docs/camera_window_h264_tagfail.png](docs/camera_window_h264_tagfail.png). Ảnh cũ với JPEG và ô `Hàng đợi`: [docs/camera_window.jpg](docs/camera_window.jpg).

| Khung | Nội dung |
|---|---|
| Trái | Nguồn hình trực tiếp, không chờ đường truyền. Nhãn ghi `Camera trực tiếp`, `Video thời gian thực` hoặc `Video từng khung` |
| Giữa | Byte ciphertext thật xếp thành ô RGB, gồm 24 KB ciphertext gần nhất vì một khung H.264 chỉ vài KB. Nhãn ghi số khung, loại khung `(I)` hoặc `(P)` và kích thước |
| Phải | Ảnh giải nén từ byte đã giải mã. Tag lỗi thì hiện `TAG FAIL` và không hiện plaintext của khung đó. Với H.264, các khung sau hiện `chờ khung I` cho tới khi có khung IDR |

| Ô số | Nội dung |
|---|---|
| `Xử lý`, `Trễ p95` | Tính trên 3 giây gần nhất, nên đoạn chậm hiện ra ngay. Trễ tính từ lúc lấy khung đến lúc giải mã xong. Console in số của cả lần chạy |
| `Thông lượng` | Byte gửi lên FPGA mỗi giây, gồm cả khung gói tin, trên 3 giây gần nhất. Trần của UART 12 Mbaud là 1,2 MB/s mỗi chiều |
| `Tag` | Số khung lỗi tag cộng dồn |

Bộ đệm cố định 2 khung, khoảng 66 ms ở 30 fps: hai khung bên phải hiện `Đang đệm` cho tới khi đủ, sau đó khung phải phát đều theo fps nguồn. Ở 12 Mbaud đường truyền nhanh hơn camera nên bộ đệm lớn chỉ làm hình trễ thêm. Bộ đệm nằm trong RAM vì chứa khung chưa mã hoá.

Nhấn `q`, `Esc` hoặc nút X để dừng. `--advanced --no-window` chạy không có cửa sổ.

## Showcase

Cửa sổ demo "IP bảo mật trong đời sống": cảnh camera gia đình, công tơ điện, cập nhật firmware, lưu trữ an toàn và cuộc gọi, người xem tự tay tấn công (lật bit, phát lại, chèn gói giả) và thấy IP hoặc bộ đếm chặn. Mỗi cảnh tự tạo key ngẫu nhiên lúc mở, nên không cần `--key`, `--iv`, `--aad`.

```bash
python realtime_env/main.py showcase
python realtime_env/main.py --advanced showcase --sim emu --source clip.mp4
python realtime_env/main.py --advanced showcase --source "rtsp://admin:<safety code>@<IP>:554/cam/realmonitor?channel=1&subtype=1"
```

Hoặc chọn `4 Showcase` trong menu. `--sim model` chạy không cần kit; `--sim emu` và `--source <video>` (khi không có webcam) cần `--advanced`; `--sim rtl` bị từ chối vì showcase cần thời gian thực.

| Phím | Việc làm |
|---|---|
| 1–5 | Cảnh camera, công tơ, firmware, lưu trữ, cuộc gọi |
| E | Bật hoặc tắt E2EE (camera) |
| F, R, I | Lật bit, phát lại, chèn gói giả. Công tơ: C cắt điện, D đóng điện |
| U, F, R, I | Firmware: cài bản thật, sửa 1 byte, gửi lại bản cũ, firmware giả (bấm F trước U) |
| G, P, S, N; F, D, R, I | Lưu trữ: ghi đoạn ngay, phát lại thẻ, trộm thẻ, thẻ mới; sửa 1 bit, xóa, đổi chỗ, đoạn giả |
| A; F, R, I | Cuộc gọi: đổi loa (cần `sounddevice`); lật bit, phát lại, khung giả |
| 0, T | Màn tổng kết, màn phụ lục kỹ thuật |
| Q, Esc | Thoát |

Cuộc gọi dùng giọng tổng hợp, hoặc WAV 16 bit qua `--advanced showcase --audio clip.wav`; `pip install sounddevice` để nghe qua loa. Cảnh lưu trữ ghi vào `output/sdcard/` và xóa file `seg_*.bin` cũ ở lần ghi đầu. Log ghi thời gian và MB/s của mỗi đoạn ghi, mỗi lần phát lại thẻ, và một dòng `STAT call` mỗi giây.

Tấn công từ máy khác, hai mức (chi tiết trong [docs/showcase.md](docs/showcase.md), mục "Tấn công từ máy khác"):
- **Qua SSH:** showcase nghe ở `127.0.0.1:47800` (`--control-port`, 0 để tắt). Người ở xa `ssh` vào máy demo rồi chạy `python realtime_env/main.py attack camera flip`, hoặc `attack` để có dấu nhắc. Cửa sổ bấm đúng phím của cảnh và ghi "Từ xa".
- **Máy chuyển tiếp ở giữa:** chạy `python realtime_env/main.py relay` trên máy tấn công (cổng 47900), rồi `showcase --relay <IP>` trên máy demo. Gói của camera, cuộc gọi, firmware và công tơ đi qua máy đó; gõ `flip`, `replay`, `inject`, `drop` ở dấu nhắc `relay>`.

Màn phụ lục đọc M1 và M2 từ `output/showcase/measurements.json`, file không có trong git: chép sang máy demo. Kịch bản theo phút, bảng số liệu có nguồn và câu trả lời cho câu hỏi khó nằm trong [docs/showcase.md](docs/showcase.md). Thiết kế đầy đủ: [docs/showcase_design.md](docs/showcase_design.md).

## Key, IV và AAD

| Giá trị | Quy tắc |
|---|---|
| `--key` | Bắt buộc, 16 hoặc 32 byte, quyết định AES-128 hay AES-256. Phải khớp bitstream |
| `--iv` | Bắt buộc, 12 byte. `raw --data` dùng nguyên giá trị. Các chế độ còn lại: đây là IV của chunk đầu, 32 bit cuối tăng 1 cho mỗi chunk |
| `--aad` | Tuỳ chọn, tối đa 240 byte. Với `image`, `camera`, `raw --file` đi cùng chunk đầu của mỗi ảnh hoặc khung |

- **Không dùng lại cùng key và IV.** GCM mất an toàn nếu lặp. Chương trình cảnh báo nhưng không tự đổi IV của bạn, nên mỗi lần chạy phải đưa IV mới.
- **Lõi chỉ nhận block 16 byte.** AAD và dữ liệu lẻ được đệm 0 kèm cảnh báo, nên tag khác tag của chuẩn trên dữ liệu chưa đệm.
- **Kích thước ảnh và độ dài** nằm trong `session.json` cạnh `tx.bin`, không đi qua đường truyền.
- **Key đi rõ trên đường truyền** và được in ra console. Chỉ dùng key demo.

## Kết quả

Mỗi ảnh hoặc file có một thư mục trong `output/`:

| File | Nội dung |
|---|---|
| `preview.png`, `cipher.png`, `decrypted.png` | Ảnh gốc, ảnh mã, ảnh giải mã |
| `tx.bin`, `rx.bin`, `tx.txt`, `rx.txt` | Packet gửi đi và nhận về khi mã hoá |
| `tx_dec.*`, `rx_dec.*` | Packet khi giải mã |
| `session.json` | Kích thước và cách chia chunk |
| `console_<link>.png` | Ảnh của đúng log vừa in |

`decrypted.png` chỉ được ghi khi IP xác thực đủ mọi chunk.

### Log

Mỗi lần chạy `raw`, `image`, `camera` hoặc `selftest` ghi `logs/<ngày>_<giờ>_<chế độ>_<link>.log`. Đường dẫn được in ngay đầu lần chạy.

| Loại dòng | Nội dung |
|---|---|
| `INFO` | Lệnh đầy đủ, đường truyền, mọi tham số, phiên bản Python, mã thoát |
| `EVENT` | Mở cổng, mỗi lần trao đổi với IP, đệm, mở camera, codec, tag lỗi, khung IDR, lý do dừng |
| `FRAME` | Mỗi khung camera: loại I/P, byte đã nén, số chunk, byte gửi và nhận, thời gian nén, trên đường truyền, giải nén, độ trễ, tag |
| `STAT` | Mỗi giây: fps, MB/s, p95, số lỗi tag, số khung bỏ, hàng đợi, độ trễ hiển thị |
| `TAG` | Mọi chế độ, mọi chunk, không rút gọn. Mã hoá: `TAG (IP)` cạnh `TAG-REF (model)`, tag software model tính lại từ cùng key, IV, AAD và dữ liệu. Giải mã: `TAG-REF (lúc mã hoá)` cạnh `TAG (IP tính)`, `VERIFY (IP)` và cột so sánh của host. Self-test: tag IP cạnh tag NIST. Camera đánh số `khung/chunk`. Cột `SO SÁNH` ghi `KHỚP` hoặc `LỆCH`, và dòng `EVENT tags` đếm số chunk lệch |
| `CONSOLE` | Mọi dòng đã in ra console |
| `ERROR`, `TRACE` | Lỗi và traceback |

Camera ghi thêm `<cùng tên>_frames.csv`, mỗi khung một dòng, để vẽ đồ thị. **Log ghi key ở dạng rõ**, dòng đầu file nhắc điều này: không chia sẻ log của key thật. Biến môi trường `REALTIME_ENV_LOG_DIR` đổi thư mục log.

## Kiểm thử

```bash
python -m pytest realtime_env/tests -q
```

Test NIST trực tiếp trên board qua UART 12 Mbaud:

```bash
python realtime_env/main.py --advanced selftest --aes 256 -p COM12
```

Lệnh cũ vẫn chạy, từ trong `realtime_env/`, nhưng không còn menu tương tác `-i`:

```bash
python -m host.uart_client --test -v aes256 -p COM12 -b 12000000
```
