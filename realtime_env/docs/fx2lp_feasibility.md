# Đánh giá CY7C68013A (EZ-USB FX2LP) làm đường truyền PC → FPGA

Ngày: 2026-11-08 · Kit: PolarFire SoC Discovery Kit (MPFS095T-1FCSG325E) · So với: `uart12m`, `spi40`, `spi30`

> **Cập nhật cùng ngày:** đã tích hợp thành `--link fx2`, và `uart2m`, `spi40` đã bỏ. Bản cài đặt khác đề xuất dưới đây ở hai điểm:
> - IFCLK là 25 MHz (clock 50 MHz chia đôi) thay vì 48 MHz từ PF_CCC, để giữ engine ở 50 MHz mà vẫn chỉ có một miền clock.
> - J10 chân 12 là PA7 "ready" thay vì SLCS#, và FLAGC không dùng.
>
> Cách nối dây và cài đặt nằm ở mục 4 và 6 của [INSTRUCTIONS.md](../INSTRUCTIONS.md).

## Kết luận

**Có thể thay được, và đáng làm.** FX2LP nối vào header Raspberry Pi (J10) ở chế độ slave FIFO 8-bit:

- **Tốc độ:** trần dự kiến khoảng **8,7 MB/s payload**. Con số này đo trong mô phỏng RTL với engine hiện tại, so với ~0,82 MB/s đo được thực tế trên `uart12m`, tức nhanh hơn khoảng **10 lần**.
- **Không còn mất byte:** cờ FIFO và cơ chế NAK của USB là flow control bằng phần cứng, nên lỗi `CE_OVERRUN` của FT4232HL không còn xảy ra.
- **Nút cổ chai mới:** USB không còn là giới hạn. Giới hạn nằm ở `packet_builder` của `aes_gcm_engine`, mất 4 clock cho mỗi byte phản hồi, và engine không nhận lệnh mới trong lúc đang gửi phản hồi.
- **Nếu sửa builder thành 1 byte/clock:** tổng tốc độ tăng lên khoảng 35 MB/s, lúc đó USB mới là giới hạn, tương đương khoảng 16 MB/s payload.

Mọi con số về FX2LP dưới đây là **dự đoán**. Chúng chỉ được nghiệm thu khi có phần cứng thật, theo các tiêu chí ở mục 7.

## 1. Đường truyền hiện tại (đo trên kit)

| Link | Đường đi | Trần lý thuyết | Thực tế | Vấn đề |
|---|---|---|---|---|
| `uart12m` | FT4232HL kênh D → `UART_D` (Bank 0, 1,8 V) | 1,2 MB/s mỗi chiều (12 Mbaud, 8N1) | 0,78–1,03 MB/s ảnh; hồi quy 0,823 MB/s | Buffer chỉ 2 KB, không có RTS/CTS, `CE_OVERRUN` khi burst > 2 KB |
| `spi40` | Wi-Fi → ESP32-S3 → SPI 40 MHz (J5) | 5 MB/s SPI | Wi-Fi 4,34 / 3,64 MB/s, ping tối đa 17 ms | Wi-Fi nhiễu, ring 32 KB, chưa thử trên kit |
| `spi30` | FT232H MPSSE → SPI 30 MHz (J5) | 3,75 MB/s | Chưa thử trên kit | — |

Camera 1280×720 qua `uart12m` (log `20261106_153950/154024/154046`) chỉ đạt 3,1 / 8,6 / 18,9 fps, mỗi khung tốn 122–346 ms trên đường truyền.

## 2. Thông số lý thuyết của FX2LP

| Thông số | Giá trị | Ý nghĩa với dự án |
|---|---|---|
| USB 2.0 High-Speed | 480 Mbit/s | — |
| Trần bulk USB 2.0 | 13 gói × 512 B mỗi microframe 125 µs = **53,25 MB/s** | Trần giao thức. Bus USB là half-duplex, nên chiều đi và chiều về **dùng chung** băng thông này |
| Thực tế với FX2LP | 18–44 MB/s, tuỳ OS, driver và cách đặt buffer (xem nguồn) | Kịch bản bi quan 10, danh nghĩa 18,8, lạc quan 35 MB/s tổng |
| Endpoint RAM / slave FIFO | 8 khối × 512 B = **4 KB** (EP2 OUT, EP6 IN, quad-buffer 2 KB mỗi bên) | Gấp đôi FT4232HL. Quan trọng hơn: khi đầy, FX2LP NAK thay vì làm mất dữ liệu |
| IFCLK | Tối đa **48 MHz**, lấy nội hoặc cấp từ ngoài | — |
| Bus slave FIFO | 8-bit: 48 MB/s; 16-bit: 96 MB/s | Bus FD cũng dùng chung cho hai chiều (SLOE đảo chiều) |
| I/O | LVCMOS 3,3 V | Khớp với Bank 1 (J45 đóng 1-2, mặc định) |
| Tín hiệu cần (8-bit) | FD[7:0], IFCLK, SLRD, SLWR, SLOE, FIFOADR[1:0], PKTEND, FLAGA/B/C = **18 chân** | J10 có 21 chân fabric |

**Vì sao chọn 8-bit thay vì 16-bit:**

- `aes_gcm_engine` nhận vào và gửi ra từng byte một.
- Bus 8-bit chạy 30 MHz đã cho 30 MB/s, cao hơn trần đo được của engine (18,8 MB/s tổng).
- Ở 48 MHz, bus 8-bit cho 48 MB/s, vẫn cao hơn trần thực tế của USB.
- Chế độ 16-bit cần 26 chân, buộc phải dùng thêm mikroBUS, nơi `spi40`/`spi30` (J5) và `uart2m` (J6) đang dùng.

**Clock:** nên cho FPGA cấp IFCLK. Dùng PF_CCC tạo 48 MHz, đưa ra một chân thường làm IFCLK, và chạy luôn engine bằng clock đó.

- Cách này chỉ có **một miền clock**, không cần FIFO bất đồng bộ, không cần chân clock-capable.
- Timing hiện tại còn dư: setup `clk` +10,2 ns ở 50 MHz.
- `CLK_FREQ_HZ` đổi thành 48 000 000.

## 3. Đề xuất nối chân (RPi J10 → FX2LP)

Danh sách chân fabric trên J10 lấy từ User Guide (Table 7-1). **Phải đối chiếu schematic của kit trước khi hàn.** Pin 3 và 5 là cặp I2C, có thể có điện trở kéo lên, nên dành cho tín hiệu chậm hoặc để trống.

| Tín hiệu FX2LP | Hướng (nhìn từ FPGA) | Chân J10 | Ball FPGA |
|---|---|---|---|
| FD0–FD7 | inout | 29, 31, 33, 35, 37, 32, 36, 38 | D17, D18, A15, B19, B17, B20, B15, B14 |
| IFCLK | out (48 MHz) | 7 | E12 |
| SLWR (ghi vào EP6 IN) | out | 11 | G18 |
| SLRD (đọc EP2 OUT) | out | 13 | F21 |
| SLOE | out | 15 | F20 |
| PKTEND | out | 16 | E21 |
| FIFOADR0, FIFOADR1 | out | 8, 10 | A20, B21 |
| FLAGA (EP2 rỗng) | in | 18 | F19 |
| FLAGB (EP6 đầy) | in | 22 | A19 |
| FLAGC (dự phòng) | in | 40 | E13 |
| SLCS# (hoặc nối thẳng GND trên board FX2) | out | 12 | E10 |
| GND | — | 6, 9, 14, 20, 25… | — |

Dây nối giữa hai board nên ngắn hơn 10 cm, dùng cáp dẹt có dây GND xen kẽ. Bắt đầu với IFCLK 30 MHz, nâng lên 48 MHz sau khi loopback sạch.

## 4. Trần của engine: đo trong RTL

Testbench mới [`rtl/aes256/tb_engine_fifo_stream.sv`](../rtl/aes256/tb_engine_fifo_stream.sv) mô phỏng một FIFO song song đặt trước engine:

- Đẩy vào 1 byte mỗi clock khi FIFO RX còn chỗ, giống cờ FX2LP chặn SLRD.
- Bên TX nhận ngay mỗi byte phản hồi.
- Lệnh chạy: `python -m host.engine_ceiling 24 1`.

Mọi phản hồi khớp với `gcm_model`, không có overflow.

| Đại lượng (AES-256, 24 000 B payload, 100 message) | Kết quả |
|---|---|
| Thời gian | 2,773 ms |
| Byte vào / byte ra | 25 834 / 26 402 |
| **Payload** | **8,66 MB/s** |
| Tốc độ dây vào / ra / tổng | 9,32 / 9,52 / **18,84 MB/s** |
| Clock cho mỗi byte payload | 5,78 |

**Phân tích:**

- `packet_builder` đi qua các trạng thái `ST_SEND_BYTE → ST_WAIT_BUSY → ST_WAIT_FREE` cho mỗi byte. Đó là tối thiểu 4 clock một byte, tức trần TX 12,5 MB/s ở 50 MHz.
- `engine_ready = (wrap_state == WRAP_IDLE) && !builder_busy` nên parser đứng chờ trong lúc builder đang gửi.
- Kết quả là mỗi byte payload tốn khoảng 1,1 clock để nhận và 4,4 clock để gửi, cộng lại ≈ 5,5 clock. Khớp với 5,78 đo được.
- AES/GHASH (1 block mỗi clock) không phải là giới hạn.

**Nếu nâng cấp** builder thành luồng valid/ready 1 byte/clock và cho parser nhận message kế tiếp trong lúc đang gửi:

- trần engine lên khoảng 45 MB/s tổng ở 48 MHz;
- USB (khoảng 35–40 MB/s tổng) trở thành giới hạn.

## 5. Dự đoán từ log thực tế

Script [`host/link_predict.py`](../host/link_predict.py) đọc 148 file trong `logs/`.

- Dùng 92 lần chạy trên phần cứng (10 546 mẫu ≥ 4 KB). Bỏ 7 lần chạy `--sim`.
- Hồi quy theo mô hình `link_ms = a + max(tx, rx) / R`. UART là full duplex nên lấy chiều lớn hơn.
- Lệnh chạy: `python -m host.link_predict`.

| Tham số hồi quy `uart12m` | Giá trị |
|---|---|
| a: chi phí cố định mỗi lần truyền (Python, driver, latency timer 1 ms, engine quay vòng) | 3,31 ms |
| R hiệu dụng | 0,823 MB/s, bằng **68,6 %** của 1,2 MB/s trên dây |
| R² | 0,951 |
| Độ dốc | 1,215 ms/KB, khớp với mô hình cũ `1,95 + 1,21 × KB` trong INSTRUCTIONS.md |

**Mô hình cho FX2LP:** `link_ms = a_fx2 + (tx + rx) / R_fx2`.

- Hai chiều dùng chung một tốc độ, vì USB là half-duplex và engine xử lý tuần tự.
- `a_fx2 = a − 1 ms`, tức bỏ latency timer của FTDI, còn **2,31 ms**. Đây là giả định bảo thủ: giữ nguyên toàn bộ chi phí Python.

Ba kịch bản cho `R_fx2` (tổng hai chiều):

- **Bi quan:** 10 MB/s, host gọi pyusb đồng bộ trên Windows.
- **Danh nghĩa:** 18,8 MB/s, bằng trần engine đo ở mục 4.
- **Lạc quan:** 35 MB/s, engine đã nâng cấp, USB là giới hạn.

### 5.1 Ảnh (trung vị các lần đo)

| Ảnh (chiều) | Lần đo | `uart12m` đo | FX2LP bi quan | **FX2LP danh nghĩa** | FX2LP lạc quan |
|---|---|---|---|---|---|
| 256×256 gray, enc (70 KB) | 14 | 79,6 ms | 16,6 ms | **9,9 ms** | 6,4 ms |
| boat 512×512, enc (281 KB) | 71 | 354,0 ms | 59,3 ms | **32,6 ms** | 18,6 ms |
| boat 512×512, dec (301 KB) | 71 | 416,1 ms | 61,8 ms | **34,0 ms** | 19,3 ms |
| 4.2.07 512×512 RGB, enc (845 KB) | 4 | 842,5 ms | 173,4 ms | **93,3 ms** | 51,2 ms |
| 4.2.07 512×512 RGB, dec (904 KB) | 4 | 899,2 ms | 180,9 ms | **97,3 ms** | 53,3 ms |

Với ảnh lớn, FX2LP nhanh hơn 4,9× (bi quan), 9× (danh nghĩa) và 16× (lạc quan).

### 5.2 Camera (trung vị mỗi khung)

| Run | Chế độ | fps đo | tx/rx KB | link đo | link FX2LP (bi quan / danh nghĩa / lạc quan) | Trần fps danh nghĩa, khâu chậm nhất |
|---|---|---|---|---|---|---|
| 20261103_092052 | 640×480 H.264 enc | 30,0 | 5,3 / 5,4 | 6,6 ms | 3,38 / 2,88 / 2,61 ms | 347, link |
| 20261103_104041 | 640×480 dec | 30,0 | 11,2 / 11,1 | 18,0 ms | 4,54 / 3,50 / 2,95 ms | 273, encode |
| 20261106_154046 | 1280×720 dec | 18,9 | 34,9 / 34,8 | 52,6 ms | 9,29 / 6,02 / 4,30 ms | 162, encode |
| 20261106_154024 | q100 dec | 8,6 | 93,7 / 93,5 | 122,1 ms | 21,0 / 12,3 / 7,7 ms | 82, link |
| 20261106_153950 | 1280×720 q100 dec | 3,1 | 255 / 255 | 346,3 ms | 53,3 / 29,5 / 16,9 ms | 34, link |

**Nhận xét:**

- Với FX2LP, mọi lần chạy đều đạt mức trần 30 fps của webcam. Chỉ một ngoại lệ: 1280×720 q100 ở kịch bản bi quan, còn 18,8 fps.
- Ở 640×480, phần cố định `a_fx2` (Python) chiếm phần lớn thời gian truyền. Bước tối ưu tiếp theo là host gom nhiều message vào một lần gọi USB.

### 5.3 Video không nén (chỉ mã hoá)

| Khung | `uart12m` (trần dây) | FX2LP bi quan | **FX2LP danh nghĩa** | FX2LP lạc quan |
|---|---|---|---|---|
| 640×480 xám (307 KB) | 3,6 fps | 14,5 | **26,4** | 46,7 |
| 640×480 RGB (922 KB) | 1,2 fps | 4,9 | **9,2** | 16,8 |
| 1280×720 RGB (2,76 MB) | 0,4 fps | 1,7 | **3,1** | 5,7 |

Chế độ `--fpga-decrypt` gửi dữ liệu hai lần, nên các con số trên giảm khoảng một nửa.

## 6. Rủi ro và việc cần làm

1. **Firmware 8051.** FX2LP cần firmware slave FIFO với AUTOOUT/AUTOIN, EP2 OUT và EP6 IN quad-buffer, theo AN61345 hoặc fx2lib. Firmware nạp vào EEPROM, hoặc tải qua USB mỗi lần cắm (`fx2loader`, CyControl).
2. **Driver Windows.** Gắn WinUSB qua Zadig, phía host dùng `pyusb`/`libusb1`.
   - Để không rơi về kịch bản bi quan, host cần transfer lớn (≥ 64 KB) và nhiều transfer bất đồng bộ cùng lúc.
   - Nên bỏ giới hạn `UART_RX_BUDGET = 1900` cùng cửa sổ trượt riêng của `uart12m`, vì FX2LP tự chặn khi đầy.
3. **RTL.**
   - Cần module mới `fx2_fifo_link.sv`: máy trạng thái đọc EP2 khi FLAGA ≠ rỗng và FIFO RX còn chỗ, ghi EP6 khi FLAGB ≠ đầy, và gửi PKTEND khi engine dừng trả lời (để gói lẻ không nằm chờ).
   - Cần thêm một tín hiệu "gần đầy" từ `byte_fifo` ra ngoài engine. Hiện chỉ có `fifo_full` nội bộ.
4. **Tín hiệu.** 48 MHz qua dây nối header dễ bị rung và nhiễu xuyên kênh. Chạy 30 MHz trước; đặt ràng buộc input/output delay cho IFCLK trong SDC.
5. **Xung đột Bank 1/5.** Giữ 3,3 V cho Bank 1 thì Ethernet SGMII (Bank 5) phải dùng mức khác. Dự án hiện không dùng Ethernet.
6. **Phương án tương đương.** FT232H ở chế độ FT245 synchronous FIFO cũng đạt khoảng 40 MB/s với cùng số chân, có driver D2XX sẵn và không cần firmware. Nên cân nhắc nếu khâu firmware 8051 tốn quá nhiều thời gian. Dự án cũng đã có module FT232H cho `spi30`; cần kiểm tra board đó có đưa đủ chân ACBUS ra không.

## 7. Tiêu chí nghiệm thu khi có phần cứng

| Bài thử | Đạt khi |
|---|---|
| Loopback FX2LP ↔ FPGA (FIFO vòng, không qua engine), 100 MB | ≥ 30 MB/s một chiều, 0 byte sai |
| Burst 1 MB qua engine, không có cửa sổ trượt | 0 byte mất, 0 `ERR_TIMEOUT` |
| Ảnh boat 512×512 enc | ≤ 60 ms (kịch bản bi quan), mục tiêu ≤ 35 ms |
| Tốc độ payload dài hạn qua engine hiện tại | ≥ 6 MB/s (70 % trần RTL 8,66 MB/s) |
| Camera 1280×720 `--fpga-decrypt`, ≥ 1000 khung | 30 fps, 0 lỗi tag (khi không bật `--tamper-every`) |
| Hồi quy lại `link_predict` trên log FX2LP | Tìm được `a_fx2` và `R_fx2` thật, rồi thay vào `SCENARIOS` |

## Nguồn

- PolarFire SoC Discovery Kit User Guide, DS50003630E (`References/`): Table 2-1, 2-4, 7-1, 7-4.
- Datasheet CY7C68013A (Infineon): [bản tiếng Trung chính thức](https://www.infineon.com/assets/row/public/documents/30/49/infineon-cy7c68013a-cy7c68014a-cy7c68015a-cy7c68016a-ez-usb-fx2lp-usb-microcontroller-high-speed-usb-peripheral-controller-chinese-datasheet-cn.pdf), [bản mirror](https://html.alldatasheet.com/html-pdf/246407/CYPRESS/CY7C68015A/3327/11/CY7C68015A.html): 8 × 512 B endpoint RAM, IFCLK 48 MHz, 96 MB/s burst ở 16-bit.
- Thông lượng thực tế đo được:
  - [Infineon community: Slave FIFO OUT throughput](https://community.infineon.com/t5/USB-low-full-high-speed/Slave-FIFO-OUT-throughput/td-p/61624): 27–32 MB/s.
  - [Infineon community: double queue of BeginDataXfer](https://community.infineon.com/t5/USB-low-full-high-speed/double-queue-of-begindataxfer/td-p/77714): 44,3 MB/s.
  - [fx2lib-devel: libusb streaming](https://sourceforge.net/p/fx2lib/mailman/message/27766212): khoảng 18 MiB/s trên Windows.
- Số đo trong repo: `INSTRUCTIONS.md`, `docs/update_log.md`, `logs/*.log` và `logs/*_frames.csv`.
