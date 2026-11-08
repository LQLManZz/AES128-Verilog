# Hướng dẫn realtime_env

Tài liệu này dành cho build bitstream, nối dây và đưa lên PolarFire SoC Discovery Kit. Cách dùng script nằm trong [README.md](README.md), định dạng lệnh nằm trong [docs/protocol.md](docs/protocol.md).

**Trạng thái:** code đã qua mô phỏng RTL trong QuestaSim, sáu Design Root đã qua Verify Timing và đã có file nạp. **Chưa nạp board, chưa chạy thử toàn chuỗi ESP32 tới FPGA.** Xem mục 9 và 10.

```
spi40:    PC ─ Wi-Fi ─► ESP32-S3 ─► spi_link (miền SCLK) ─┐
          (host/esp_link.py)  (J5) ◄─ TX FIFO ◄───────────┤
spi30:    PC ─ USB ─► FT232H ─────► spi_link ─────────────┤
                                                          ├─ aes_gcm_engine: RX FIFO ─► parser ─► FSM + lõi GCM ─► builder
uart2m:   USB-UART ─► uart_rx, uart_tx ───────────────────┤
          (J6, E14/E15)                                   │
uart12m:  FT4232HL kênh D ─► uart_rx, uart_tx (120 MHz) ─► uart_cdc_link ─┘
          (J4, W21/Y21)
```

## 1. Mô phỏng trước khi đụng phần cứng

Cần `pip install -r realtime_env/requirements.txt` và QuestaSim đi kèm Libero. Từ 03/11/2026, mọi đường truyền khác `uart12m`, `--sim rtl`, `--sim emu`, các lệnh `sample`, `wifi-test`, `selftest` và các cờ menu thường không hỏi đều cần `--advanced`, như trong các lệnh dưới đây. Nếu Libero không nằm ở `C:\Microchip\Libero_SoC_2026.1`, đặt biến môi trường `QUESTA_BIN` trỏ tới thư mục `QuestaSim_Pro\win64`.

```bash
python realtime_env/main.py --advanced sample -o realtime_env/input/color_test.png --size 64x64
```

```bash
python realtime_env/main.py --advanced image realtime_env/input/color_test.png --link spi40 --sim rtl --size 64x64 --key 603deb1015ca71be2b73aef0857d77811f352c073b6108d72d9810a30914dff4 --iv cafebabefacedbad00000001 --aad feedfacedeadbeeffeedfacedeadbeef
```

Đổi `--link` thành `spi30`, `uart12m`, `uart2m` để mô phỏng đúng tốc độ của từng link. Thêm `--tamper-chunk 7` để xem IP từ chối chunk bị sửa. Mô phỏng 256×256 mất vài phút.

| Bước | In ra |
|---|---|
| ENCODE | Kích thước, SHA-256, KEY, IV, AAD |
| SIMULATE hoặc SEND | Nguồn trả lời, STATUS, thời gian, overhead, IV, AAD và TAG từng chunk |
| DECODE | `cipher.png` cạnh `preview.png` |
| DECRYPT | TAG-REF, TAG tính được và VERIFY từng chunk, rồi ảnh giải mã |

`--show-chunks N` đổi số chunk đầu và cuối được in. Chunk `FAIL` luôn được in.

### Giả lập đường truyền khi chưa có kit

`--sim emu` dùng software model để trả lời, nhưng trả theo đúng lịch của `--link`, qua cùng hàm `transfer()` với phần cứng. Model chạy ở process riêng, đúng vai trò của FPGA, để không chiếm GIL của các luồng camera. Lệnh này chạy camera từ file video, có window:

```bash
python realtime_env/main.py --advanced camera --link spi40 --sim emu --key <hex> --iv <hex> --source clip.avi --realtime --loop
```

| Ràng buộc | Giá trị | Nguồn |
|---|---|---|
| Wi-Fi `spi40` | 4 340 và 3 636 KB/s, hai chiều cùng lúc tổng 3 992 KB/s | `wifi-test --spi-load` đo thật, SPI chạy liên tục |
| RTT Wi-Fi mỗi burst | Trung bình 3,6 ms, tối đa 17,2 ms, tối thiểu 1,5 ms là giả định | `wifi-test --spi-load` đo thật |
| Đoạn SPI và UART | Lịch khớp bảng RTL trong khoảng ±10% | Hiệu chỉnh theo ảnh 64×64 |
| Burst | 32 message, 240 B mỗi chunk | Giống phần cứng |
| Trễ USB của `spi30`, `uart12m`, `uart2m` | 1 ms mỗi burst | Giả định, chưa đo |

- **Chưa mô phỏng:** ESP32 chép packet thật giữa Wi-Fi và SPI, nhiễu Wi-Fi ngoài bài đo, mất kết nối.
- **`spi30` đi qua `transfer()` chung,** nên chỉ mô phỏng thời gian, không kiểm tra code FT232H.
- `--sim model` nhanh hơn nhưng không có ràng buộc thời gian, nên fps của nó không có ý nghĩa.

Cờ thêm của `camera`, đều cần `--advanced`. Bộ đệm cố định 2 khung, `--buffer-frames` đã bỏ từ 03/11/2026:

| Cờ | Tác dụng |
|---|---|
| `--realtime` | Phát `--source` đúng fps gốc và bỏ khung trễ, như camera thật |
| `--loop` | Phát lặp lại `--source` |
| `--tamper-every N` | Lật 1 bit ciphertext mỗi N khung để xem trạng thái `TAG FAIL` |
| `--codec jpeg` | Dùng JPEG thay H.264 mặc định, mỗi khung độc lập, bỏ được khung cũ nhất khi đường truyền chậm |
| `--paced` | Chỉ `spi40`: ESP32 tự điều phối burst, xem mục 6 |

Testbench tự kiểm tra, chạy từ gốc repo:

```bash
"C:\Microchip\Libero_SoC_2026.1\Libero_SoC\QuestaSim_Pro\win64\vsim.exe" -c -do "set KEY_BITS 256; set TB tb_aes256_uart_wrapper; do realtime_env/rtl/common/run_tb.do"
```

```bash
"C:\Microchip\Libero_SoC_2026.1\Libero_SoC\QuestaSim_Pro\win64\vsim.exe" -c -do "set KEY_BITS 128; set TB tb_aes128_uart_wrapper; do realtime_env/rtl/common/run_tb.do"
```

```bash
"C:\Microchip\Libero_SoC_2026.1\Libero_SoC\QuestaSim_Pro\win64\vsim.exe" -c -do "set KEY_BITS 256; set TB tb_uart_phy; do realtime_env/rtl/common/run_tb.do"
```

## 2. Chọn bitstream

Mỗi link cần bitstream riêng. Constraint nằm trong `realtime_env/rtl/common/`.

| `--link` | Design Root AES-256 | Design Root AES-128 | Constraint |
|---|---|---|---|
| `spi40`, `spi30` | `aes256_spi_wrapper` | `aes128_spi_wrapper` | `aes_spi.pdc`, `aes_spi.sdc` |
| `uart12m` | `aes256_uart_12m_top` | `aes128_uart_12m_top` | `aes_uart_12m.pdc`, `aes_uart_12m.sdc` |
| `uart2m` | `aes256_uart_wrapper` | `aes128_uart_wrapper` | `aes_uart.pdc`, `aes_uart.sdc` |

Host phải khớp bitstream: key 32 byte cho AES-256, 16 byte cho AES-128. Key sai độ dài bị trả `ERR_LEN_MISMATCH`.

## 3. Build trong Libero

Project `AES-GCM-Libero/` đã chứa lõi 128 và 256 cùng sáu root trên. Project bị gitignore nên không có trong commit. Hai file `SubWord.sv` giống hệt nhau nên project chỉ link `RTL/Key_Expansion_256/SubWord.sv`, vì một tên module chỉ link được một lần. Libero lưu kết quả theo root, trong `designer/<root>/` và `synthesis/<root>.vm`.

**Tạo file nạp cho cả sáu root**, chạy từ gốc repo:

```bash
"C:\Microchip\Libero_SoC_2026.1\Libero_SoC\Designer\bin\libero.exe" SCRIPT:realtime_env/rtl/common/export_bitstreams.tcl
```

Thêm `"SCRIPT_ARGS:aes256_spi_wrapper"` để chỉ tạo một root. Script ghi `AES-GCM-Libero/bitstreams/<root>.job` và `<root>_job.digest`. Libero tự chạy lại bước đã lỗi thời, nên sau khi sửa RTL chỉ cần chạy lại lệnh này. Root không đạt timing bị in `FAILED` và không có file `.job`. Đóng Libero GUI trước khi chạy. Cả sáu root hết khoảng 55 phút lần đầu, vì lần export đầu của một root có thể chạy lại Place and Route, những lần sau khoảng 4 phút mỗi root. Digest fabric trước và sau lần chạy lại đó trùng nhau.

**Nạp lên kit**, chỉ đổi tên root theo bảng ở mục 2:

```bash
"C:\Microchip\Libero_SoC_2026.1\Libero_SoC\Designer\bin\FPExpress.exe" SCRIPT:realtime_env/rtl/common/flash.tcl "SCRIPT_ARGS:aes256_spi_wrapper" console_mode:show
```

Thêm `READ_IDCODE` sau tên root để thử kết nối mà không ghi gì lên kit. Hoặc mở file `.job` trong FlashPro Express rồi chọn PROGRAM.

**Dựng lại từ đầu**, trong Project > Execute Script, từng dòng một:

```tcl
set REPO C:/path/to/AES_Verilog
```

```tcl
source $REPO/realtime_env/rtl/common/pf_ccc_120m.tcl
```

```tcl
source $REPO/realtime_env/rtl/common/build_12m.tcl
```

```tcl
source $REPO/realtime_env/rtl/common/build_spi.tcl
```

```tcl
source $REPO/realtime_env/rtl/common/build_2m.tcl
```

Mỗi script tự thêm file, gán constraint và chạy hai key size tới Verify Timing, khoảng 15 phút. Kết quả thay đổi nhẹ theo từng lần place and route, nên sau mỗi lần build cần kiểm tra:

- Không có slack âm ở mọi clock.
- `clk` và `spi_sclk` nằm trên global trong `<root>_glb_net_report.xml`.
- `byte_fifo` ra LSRAM: 2 khối ở dòng SPI.

`uart12m` giữ IP ở 50 MHz, chỉ UART chạy 120 MHz từ PF_CCC. Tốc độ chậm hơn chỉ cần đổi `BAUD_RATE` của root, vì 120 MHz chia chẵn cho 12, 8, 6, 4, 3, 2 và 1 Mbaud. FT4232HL không hỗ trợ 7, 9, 10, 11 Mbaud.

Ở root 50 MHz, baud nên chia chẵn 50 MHz:

| Baud | Chia | Sai số | Ghi chú |
|---|---|---|---|
| 1 000 000 | 50 | 0 | Hầu hết adapter |
| 2 000 000 | 25 | 0 | `uart2m` |
| 3 000 000 | 16,67 | 4,2% | Tránh |
| 5 000 000 | 10 | 0 | Cần adapter hi-speed; bộ chia phía adapter có thể lệch khoảng 1% |
| 12 000 000 | 4,17 | 4,2% | Vượt ngưỡng ±3% của FTDI, phải dùng `uart12m` |

## 4. Nối dây

**Đối chiếu schematic của kit trước khi cắm dây.** Bảng chân trong User Guide bị lệch cột khi đọc, và tên tín hiệu J5 suy ra từ thứ tự chuẩn mikroBUS. J45 phải đóng 1-2 để Bank 1 chạy 3,3 V.

**SPI**, ESP32-S3 N16R8 cho `spi40` hoặc FT232H cho `spi30`. FT4232HL trên kit không dùng được vì kênh D nối fabric không có MPSSE:

| Tín hiệu | J5 | Chân FPGA | ESP32-S3 | FT232H |
|---|---|---|---|---|
| CS | 3 | C16 | GPIO10 | D3 |
| SCK | 4 | E17 | GPIO12 | D0 |
| MISO | 5 | A18 | GPIO13 | D2 |
| MOSI | 6 | E11 | GPIO11 | D1 |
| GND | 8 | GND | GND | GND |

Dây dưới 10 cm, không nối nguồn giữa hai mạch. Bốn chân GPIO này là IO_MUX của SPI2. Không dùng GPIO33-37 vì PSRAM chiếm. Module thẻ SD trong `test/` đang nối đúng bốn chân đó, nên khi nối FPGA phải tháo module SD.

**`uart12m`**, không cần nối dây hay adapter. Cáp USB-C ở J4 vừa cấp nguồn vừa là đường dữ liệu: `UART_D` của FT4232HL nối W21 (FPGA RX) và Y21 (FPGA TX) ở Bank 0, 1,8 V, theo reference design của Microchip. Chân lấy từ `MPFS_DISCOVERY_UARTS.pdc` và FIR demo của Microchip, chưa đối chiếu schematic.

Windows hiện kit thành ba cổng `FlashPro5 Port`. Kênh D là cổng có USB serial kết thúc bằng `D`. Không có `-p`, `uart12m` tự chọn cổng này. Menu cũng tự tìm kênh D và ghi cổng ở dòng đầu; chỉ khi không thấy kit nó mới hỏi `Cổng COM:` một lần cho cả phiên. COM thấp nhất, kênh B, không nối IP mà liên tục trả về `0x00`, nên chọn nhầm sẽ báo `expected ACK_KEY, received UNKNOWN (0x00)`.

**Đặt latency timer 1 ms** trong Device Manager > Ports > cổng kênh D > Port Settings > Advanced, rồi rút và cắm lại kit. Mặc định 16 ms cộng thêm khoảng 16 ms mỗi burst: khung 29 KB đo được 97 ms, tức 10 fps, thay vì khoảng 37 ms theo lịch.

`UART_D` không có RTS/CTS, nên không có flow control phần cứng. Giữ `--window` mặc định: gửi 124 message một lượt đã làm tràn FIFO và IP trả `ERR_UNKNOWN_CMD`.

FT4232HL chỉ đệm 2 KB mỗi kênh. Khi driver USB của Windows chậm đọc hơn khoảng 1,7 ms, phần phản hồi vượt 2 KB bị mất và Windows báo `CE_OVERRUN`. Trước ngày 03/11/2026 host gửi 32 message rồi mới đọc, tức để khoảng 8,4 KB phản hồi chờ: ảnh 512×512 lệch khung ở 16 trên 40 lần chạy, lỗi dạng `expected AUTH_TAG, received UNKNOWN`. Nay `links.stream()` gửi message kế tiếp ngay khi đọc xong một message và giữ phần phản hồi chưa đọc dưới `UART_RX_BUDGET` = 1 900 byte, khoảng 7 message. Đo trên kit: 0 lỗi trong 60 lần, tốc độ vẫn 0,78 MB/s.

**`uart2m`**, cần adapter USB-UART ngoài:

| Tín hiệu | J6 | Chân FPGA | Adapter |
|---|---|---|---|
| `uart_rx` | 3 | E14 | TX |
| `uart_tx` | 4 | E15 | RX |
| GND | 8 | GND | GND |

## 5. Cài FT232H cho `spi30`

`pyftdi` cần driver libusb, không dùng được với driver VCP của FTDI:

1. Cắm FT232H, mở [Zadig](https://zadig.akeo.ie), chọn thiết bị FT232H và cài **WinUSB**. Chỉ làm với FT232H, không làm với cổng của kit.
2. Kiểm tra:

```bash
python -c "from pyftdi.ftdi import Ftdi; Ftdi.show_devices()"
```

URL thường là `ftdi://ftdi:232h/1`, đổi bằng `--ftdi-url`.

## 6. Firmware ESP32-S3 cho `spi40`

Firmware nằm trong `esp32_bridge/`, dùng ESP-IDF qua PlatformIO. Lần build đầu tự tải ESP-IDF và toolchain.

1. Sao chép `src/secrets.h.example` thành `src/secrets.h`, đặt tên và mật khẩu AP. File này bị gitignore.
2. Build và nạp, chạy trong `realtime_env/esp32_bridge/`:

```bash
C:\Users\long5\.platformio\penv\Scripts\pio.exe run -t upload
```

3. Nhấn RESET trên board.
4. Nối Wi-Fi PC vào AP vừa đặt. PC sẽ mất Internet trong lúc nối AP này.
5. Đo riêng đoạn Wi-Fi:

```bash
python realtime_env/main.py --advanced wifi-test --out wifi_idf_result.txt
```

Đo lại khi SPI chạy liên tục ở 40 MHz, không cần nối FPGA:

```bash
python realtime_env/main.py --advanced wifi-test --spi-load --out wifi_spi_load.txt
```

ESP32 là đường ống byte: PC gửi cùng packet như UART, ESP32 gói vào frame SPI, bỏ STATUS và số 0 rỗng rồi trả packet về. STATUS khác `0xA0` về PC bằng packet `0xEF`.

**`--paced` để ESP32 tự điều phối burst.** Bình thường PC gửi 32 message rồi chờ phản hồi qua Wi-Fi, nên khung 29 KB tốn 4 lần RTT. Với `BRIDGE PACED`, PC gửi cả khung một lần, `pace.c` giữ giới hạn 32 message ngay cạnh FPGA, và mỗi khung chỉ còn 1 RTT. FPGA ngừng trả lời 0,5 giây thì PC nhận packet `0xEF` với status `0x00`. **Cờ này mặc định tắt vì chưa chạy với FPGA thật.** Khi bring-up, chạy bản thường trước, rồi mới bật `--paced`.

**Không dùng PSRAM, không cần thẻ SD.** Đệm 32 KB mỗi chiều nằm trong RAM nội, còn lại 117 KB heap. **Không tăng đệm này:** với 64 KB mỗi chiều, heap còn 48 KB, Wi-Fi hết RAM để gửi và chiều ESP32 về PC gần như đứng. Đệm lớn hơn cũng không nâng được tốc độ trung bình, vì mọi byte vẫn đi qua Wi-Fi hai lần. DMA qua PSRAM dùng chung băng thông MSPI nên có thể mất dữ liệu. Thẻ SD còn để lại ảnh chưa mã hoá trên thiết bị.

**`input_delay_ns` phải để 0.** FPGA phát MISO ngay tại cạnh lên mà master lấy mẫu, nên master lấy mẫu trễ sẽ đọc nhầm bit sau.

## 7. Bring-up

Sau khi nạp, `led_done` phải nháy 1 Hz. Nếu không nháy, kiểm tra clock và reset.

Dùng `raw` với vector NIST trước, vì kết quả đã biết. Ví dụ AES-128 TC2, đúng khi ciphertext là `0388dace...` và tag là `ab6e47d4...`:

```bash
python realtime_env/main.py raw -p COM12 --key 00000000000000000000000000000000 --iv 000000000000000000000000 --data 00000000000000000000000000000000
```

Chạy thêm test NIST qua đúng đường truyền đang dùng:

```bash
python realtime_env/main.py --advanced selftest --aes 256 -p COM12
```

Sau đó thử ảnh nhỏ với `--window 1`, nếu khớp model thì bỏ cờ này:

```bash
python realtime_env/main.py --advanced image realtime_env/input/color_test.png -p COM12 --size 64x64 --window 1 --key <hex> --iv <hex>
```

Với `uart12m`, nếu lỗi thì đo W21 và Y21 bằng oscilloscope, rồi build lại ở 8 hoặc 6 Mbaud.

Với `spi40`, `spi30`, kiểm tra STATUS đầu tiên bằng lệnh `raw`. Nếu 40 MHz lỗi, hạ `SCLK_HZ` trong `esp32_bridge/src/main.c` xuống 26 666 667 Hz rồi nạp lại.

Khi đã chạy ổn, thay số mô phỏng trong README bằng số đo trên board.

## 8. Xử lý lỗi

| Dấu hiệu | Nguyên nhân thường gặp | Cách xử lý |
|---|---|---|
| `SPI slave is not answering` | MISO treo, sai chân, chưa nạp SPI, thiếu GND | Đo MISO, kiểm tra mục 4 |
| `Cannot reach the ESP32 bridge` | PC chưa nối AP, chưa nhấn RESET | Kiểm tra Wi-Fi, `--esp-host` |
| `rx_overflow` | Host gửi vượt RX FIFO | Giảm `--window` |
| `tx_overflow` | TX FIFO đầy vì host đọc chậm | Giảm `--window` |
| `bad_op` | Lệch bit SPI, sai mode, dây dài | Giảm SCLK, kiểm tra mode 0 |
| Timeout UART | Sai cổng, sai baud, chưa reset | Kiểm tra `-p`, nhấn reset |
| `ERR_TIMEOUT` (`0xE2`) | Packet đứt giữa chừng | Tự phục hồi, gửi lại |
| `ERR_LEN_MISMATCH` (`0xE1`) cho `LOAD_KEY` | Key không khớp bitstream | Đổi key hoặc bitstream |
| `VERIFY FAIL` | Ciphertext, IV, AAD hoặc tag đã bị đổi | Kiểm tra đường truyền, xem chunk được báo |
| Chỉ lệch tag so với model | Bitstream build từ RTL cũ, trước khi sửa GHASH | Build lại |

Mỗi kết nối SPI bắt đầu bằng frame `CLEAR`, nên bỏ dở phiên trước không cần reset tay.

## 9. Đã và chưa kiểm chứng

Kết quả mô phỏng RTL ngày 01/11/2026 qua `main.py`, ảnh RGB tổng hợp, clock 50 MHz, key, IV và AAD do người dùng đưa. Thời gian là một lượt mã hoá, tính cả frame đọc phản hồi còn lại. Tốc độ tính theo payload, host lý tưởng.

| `--link` | Ảnh | Chunk | Mã hoá | Tốc độ | VERIFY | Pixel |
|---|---|---|---|---|---|---|
| `spi40` | 64×64 | 52 | 2,91 ms | 4,22 MB/s | 52/52 | Khớp |
| `spi30` | 64×64 | 52 | 3,89 ms | 3,16 MB/s | 52/52 | Khớp |
| `uart12m` | 64×64 | 52 | 13,52 ms | 0,91 MB/s | 52/52 | Khớp |
| `uart2m` | 64×64 | 52 | 71,62 ms | 0,17 MB/s | 52/52 | Khớp |

**Đã kiểm chứng**

- AES-256 trên RTL: vector TC14, TC15; giải mã tag đúng, tag sai không ra plaintext, thiếu `LOAD_TAG_REF`, packet đứt, khoá sai độ dài, opcode lạ (`tb_aes256_uart_wrapper`, 32/32).
- AES-128 trên RTL: TC2, TC3, giải mã TC2 (`tb_aes128_uart_wrapper`, 17/17); ảnh 32×32 qua `spi40` và `uart12m`, 13/13 chunk.
- `raw --file` với file JPEG qua `spi40`, khớp từng byte, 5/5 chunk.
- Cố ý lật 1 bit ciphertext ở chunk 7: IP báo `FAIL` đúng chunk đó và `decrypted.png` không được ghi.
- Mọi frame SPI đều có STATUS `0xA0`, tức không overflow.
- Host: 298 test pytest, gồm cổng serial giả, SPI giả, cầu nối ESP32 giả, menu, camera từ file video, ba luồng xử lý, window vẽ không cần màn hình và lịch `--sim emu`.
- `pace.c` được biên dịch bằng `gcc` và chạy trong pytest với packet thật của `framing`: burst khớp `framing.batches`, kể cả khi byte đến rời rạc, cả giải mã tag đúng và tag sai. Firmware build không cảnh báo.
- Window camera thật trên Windows qua cả bốn link với `--sim emu`, hai chế độ giải mã, `--buffer-frames` (đã bỏ từ 03/11/2026), `--paced`, `--realtime` bỏ khung trễ, `--tamper-every` hiện `TAG FAIL` mà không lộ plaintext.
- UART 12 Mbaud trên RTL: mọi bit TX đúng 10 clock, đủ 256 byte qua hai miền clock khi host đúng baud và lệch ±2% (`tb_uart_phy`).
- Libero 2026.1, post-layout, ba corner, `MPFS095T-1FCSG325E`:

| Root | 4LUT | DFF | LSRAM | Setup `clk` (ns) | Setup clock link (ns) | Hold nhỏ nhất (ns) |
|---|---|---|---|---|---|---|
| `aes256_uart_wrapper` | 33 438 | 8 723 | 1 | +12,353 | | +0,028 |
| `aes128_uart_wrapper` | 26 526 | 7 178 | 1 | +12,301 | | +0,043 |
| `aes256_uart_12m_top` | 33 412 | 8 736 | 1 | +10,176 | `clk_uart` +6,251 | +0,066 |
| `aes128_uart_12m_top` | 26 551 | 7 191 | 1 | +9,809 | `clk_uart` +6,374 | +0,026 |
| `aes256_spi_wrapper` | 33 504 | 8 812 | 2 | +11,585 | `spi_sclk` +2,309 | +0,056 |
| `aes128_spi_wrapper` | 26 595 | 7 268 | 2 | +12,152 | `spi_sclk` +1,638 | +0,053 |

Cả sáu root không có slack âm ở cả setup và hold, độ phủ constraint 99,99%. `clk` chạy 50 MHz, `clk_uart` 120 MHz, `spi_sclk` 40 MHz.

**Chưa kiểm chứng**

- Nạp file `.job` lên kit. Lệnh trong `flash.tcl` mới chạy tới bước tìm programmer, vì kit chưa cắm vào máy.
- Toàn chuỗi ESP32-S3 tới FPGA: chưa nối J5. Code bóc MISO trong firmware không có test tự động, phải kiểm khi bring-up.
- `BRIDGE PACED` với FPGA thật: ESP32 đã nhận lệnh và `pace.c` đã qua test, nhưng vòng `spi_task` quanh nó chưa chạy với packet thật.
- Input và output delay trong `aes_spi.sdc` là giả định, nên slack ở trên không phải số đo trên board.
- `camera` qua `spi40` và `spi30` trên phần cứng thật. `uart12m` đã chạy 120 khung video AES-256 trên kit, 0 khung lỗi tag.
- `Ft232hLink` với FT232H thật; `uart2m` với board thật.
- Mọi số tốc độ trên phần cứng, trừ đoạn Wi-Fi từ PC tới ESP32 ở mục 10.
- Metastability, độ trễ I/O và nhiễu dây, những thứ mô phỏng RTL không thể hiện.
- Sơ đồ chân J5, J6, W21, Y21 so với schematic của kit.

## 10. Giới hạn SCLK và throughput

**Mức chọn: `spi40`, full-duplex 40 MHz, IP giữ 50 MHz.** ESP32-S3 có các mức 80, 40, 26,67 và 20 MHz, giả định nguồn clock 80 MHz. Firmware in tần số thật lúc khởi động và trong lệnh `INFO`.

MISO được phát ngay tại cạnh lên mà master lấy mẫu, nên vòng đi về có cả một chu kỳ SCLK thay vì nửa chu kỳ. Clock-to-out tối thiểu 3,94 ns chính là hold cho master.

| Tầng | Giới hạn | Nguồn số |
|---|---|---|
| CDC trong `spi_link` | Đạt tới 80 MHz, thiếu chunk từ 83,3 MHz | Mô phỏng 64×64, thiết kế ghi 70 MHz để chừa biên |
| MISO, giả định 5 ns cho master và dây | Khoảng 83 MHz | Tính từ SmartTime |
| MOSI, giả định input delay 8 ns | Khoảng 49 MHz | Tính từ SmartTime. Muốn 80 MHz thì input delay phải dưới khoảng 4 ns |

**Toàn chuỗi `spi40` đang bị chặn ở Wi-Fi, không phải SPI hay IP.** Số đo trong [BAO_CAO_NGHIEM_THU.md](../test/BAO_CAO_NGHIEM_THU.md), firmware Arduino cửa sổ TCP 5,76 KB:

| Đường PC tới ESP32 | PC → board | board → PC | Hai chiều cùng lúc |
|---|---|---|---|
| USB-CDC | 230 KB/s | 250 KB/s | Chưa đo |
| Wi-Fi qua router | 532 KB/s | 538 KB/s | Chưa đo |
| Wi-Fi AP | 934 KB/s | 997 KB/s | 1 024-1 127 KB/s tổng |

`esp32_bridge` dùng cửa sổ 32 KB, đo bằng `wifi-test` trên PC thật:

| Đường PC tới ESP32 | PC → board | board → PC | Hai chiều cùng lúc |
|---|---|---|---|
| Wi-Fi AP, `esp32_bridge`, lần đo đầu | 2 829 KB/s | 3 278 KB/s | 3 594 KB/s tổng |
| Đo lại, không tải SPI | 4 105-4 389 KB/s | 4 129-4 229 KB/s | 4 280-4 528 KB/s tổng |
| Đo lại, SPI 40 MHz chạy liên tục | 4 340 KB/s | 3 636 KB/s | 3 992 KB/s tổng |

Lần đo đầu ping trung bình 2,7 ms, tối đa 10,6 ms, RSSI -24 dBm. Lần đo lại không tải ping 2,4 ms, tối đa 8,9 ms, có tải 3,6 ms, tối đa 17,2 ms, RSSI -38 dBm. Kênh 1, băng thông 40 MHz. Hai lần đo cách nhau một ngày nên chênh lệch giữa chúng chưa rõ nguyên nhân; so sánh có tải và không tải thì cùng firmware, cùng buổi. Tải SPI làm hai chiều cùng lúc giảm khoảng 9% và chiều về giảm khoảng 13%. `--sim emu` dùng số có tải. Đây là SPI quay liên tục, chưa phải ESP32 chép packet thật. Số vẫn thấp hơn mức khoảng 60 Mbit/s Espressif công bố, vì mức đó đo trong buồng chắn với router.

**Trần fps của đường truyền**, từ lịch của `--sim emu`, một lượt mã hoá, tính cả overhead 9% và chờ RTT sau mỗi burst 32 message:

| `--link` | JPEG 16 KB | JPEG 29 KB | JPEG 39 KB | Raw RGB 256×256 (192 KB) |
|---|---|---|---|---|
| `spi40` | 49 fps | 32 fps | 23 fps | 4,9 fps |
| `spi30` | 122 fps | 75 fps | 54 fps | 11 fps |
| `uart12m` | 47 fps | 27 fps | 20 fps | 4,2 fps |
| `uart2m` | 10 fps | 5,7 fps | 4,2 fps | 0,9 fps |

Khung 29 KB trên `spi40` tốn 31,4 ms, trong đó riêng SPI chỉ 7,0 ms. Phần còn lại là băng thông Wi-Fi, khoảng 16 ms, và chờ RTT sau 4 burst, khoảng 14 ms. `--paced` bỏ được phần chờ RTT, còn băng thông chỉ giảm khi gửi ít byte hơn:

| `spi40` | JPEG 16 KB | JPEG 19 KB | JPEG 29 KB |
|---|---|---|---|
| Bình thường | 49 fps | 46 fps | 32 fps |
| `--paced` | 82 fps | 72 fps | 52 fps |

Bảng này thay ước tính cũ chỉ tính băng thông, vốn cao gần gấp đôi với burst nhỏ. Kích thước JPEG phụ thuộc nội dung: clip thử có chi tiết và nhiễu cho 29 KB ở 640×480 q50, 19 KB ở q25. `--fpga-decrypt` gấp đôi thời gian trên đường truyền. Nếu tổng hai chiều vượt khoảng 8 MB/s thì SPI 40 MHz mới thành nút thắt, lúc đó mới cần xét 80 MHz.

**Chạy thật bằng `--sim emu`, JPEG 640×480 q50 (29 KB).** Nén, truyền và giải mã chạy trên ba luồng, nên fps do bước chậm nhất quyết định:

| Cấu hình | Không window, không giới hạn nguồn | Có window, video 30 fps, đệm 15 khung |
|---|---|---|
| `spi30` | 54,9 fps | Theo kịp, 0 khung bỏ |
| `spi40 --paced` | 47,1 fps | Theo kịp, 0 khung bỏ |
| `spi40` | 28,3 fps | 28,0 fps, trễ tăng dần rồi bỏ khung |
| `uart12m` | 24,8 fps | 24,7 fps, có bỏ khung |
| `uart2m` | 5,6 fps | 5,6 fps, bỏ phần lớn khung |
| `spi40 --fpga-decrypt` | 13,9 fps | 14,7 fps, có bỏ khung |
| `spi40 --paced --fpga-decrypt` | 22,6 fps | 21,9 fps, có bỏ khung |

Khi link theo kịp, khung phải đi sau khung trái đúng phần đệm, khoảng 0,5 giây với 15 khung. Khi link chậm hơn camera, hàng đợi đầy ở 2N khung và khung cũ nhất bị bỏ, nên trễ tăng tới khoảng 2N ÷ fps, chẳng hạn gần 5 giây trên `uart2m`.

Webcam thật 640×480 q50 cho khoảng 16 KB mỗi khung, nhẹ hơn clip thử. Qua `spi40 --paced --sim emu`, window chạy 240 khung ở 30 fps, không bỏ khung. Theo lịch, JPEG 16 KB đạt 49 fps trên `spi40` và 47 fps trên `uart12m`, nên JPEG đã đủ cho ba link nhanh. H.264 giảm còn 0,6 KB mỗi khung trên cảnh ít chuyển động. Từ 03/11/2026 H.264 là mặc định: khung giữa của window hiện 24 KB ciphertext gần nhất, còn sự phụ thuộc giữa các khung được xử lý bằng intra refresh và khung IDR sau khung lỗi tag. Xem mục H.264 dưới đây.

`spi30` dừng ở 55 fps thay vì 75 fps vì mỗi khung còn tốn khoảng 10 ms giải mã trên PC và tranh GIL với các luồng khác. Hàng `--fpga-decrypt` có window và `uart12m` đo trước khi cập nhật số Wi-Fi có tải. Dòng `Giả lập` trong tổng kết báo số burst trễ hơn lịch, tức lần chạy đó bị CPU giới hạn.

Từ PC, ESP32-S3 không phải đường nhanh nhất. Ảnh RGB 256×256 qua `spi30` khoảng 0,09 s, `spi40` khoảng 0,19 s, `uart12m` khoảng 0,24 s. Giá trị của `spi40` là không dây.


## H.264 mặc định cho camera (03/11/2026)

Đo trên máy Linux, clip 300 khung 640×480 dựng từ `boat.512.tiff` có vật chuyển động và nhiễu nhẹ, x264 `ultrafast`, `zerolatency`, không B-frame, khung I mỗi 30 khung. Thời gian truyền ước theo bảng uart12m, `1,95 + 1,21 × KB` ms. Đây không phải webcam thật, nên so sánh theo tỉ lệ.

| Cảnh | JPEG q50 | JPEG q70 | H.264 CRF 23 trung bình | Khung P | Khung I |
|---|---|---|---|---|---|
| Đứng yên | 26,6 KB | 36,0 KB | 3,1 KB | 1,2 KB | 59 KB |
| Lia chậm | 26,7 KB | 36,0 KB | 3,7 KB | 1,9 KB | 58 KB |
| Rung tay | 26,7 KB | 36,1 KB | 5,0 KB | 3,2 KB | 56 KB |
| Thời gian truyền | 34 ms | 45 ms | | khoảng 4–6 ms | khoảng 70 ms |

Khung I 70 ms dài hơn 2 chu kỳ khung, nên bản cài đặt dùng intra refresh thay cho khung I định kỳ. Thử lại với intra refresh trên clip lia 2 px mỗi khung: các khung sau khung đầu 1–11 KB, chỉ khung đầu và khung IDR sau lỗi tag khoảng 45–50 KB. Chưa đo trên kit: hãy chạy 300 khung webcam cho mỗi codec và so hai file `logs/*_frames.csv`:

```bash
python realtime_env/main.py --advanced camera -p COM12 --codec h264 --frames 300 --key <hex> --iv <hex>
python realtime_env/main.py --advanced camera -p COM12 --codec jpeg --frames 300 --key <hex> --iv <iv mới>
```
