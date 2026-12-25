# Hướng dẫn realtime_env

Tài liệu này dành cho build bitstream, nối dây và đưa lên PolarFire SoC Discovery Kit. Cách dùng script nằm trong [README.md](README.md), định dạng lệnh nằm trong [docs/protocol.md](docs/protocol.md).

**Trạng thái:** `uart12m` đã chạy trên kit. `fx2` (CY7C68013A) đã qua mô phỏng RTL với mô hình FX2LP, Verify Timing và đã có file nạp `aes256_fx2_top.job`, `aes128_fx2_top.job`, **chưa nối board**. `spi30` đã qua mô phỏng và Verify Timing, chưa nối board. `uart2m` và `spi40` (ESP32-S3) đã bỏ từ 08/11/2026. Xem mục 9 và 10.

**SoC (18/12/2026):** `soc` (IP AES-GCM trên fabric qua FIC0) và `socsw` (OpenSSL trên RISC-V U54, golden model) đã chạy trên kit qua LAN J3: raw 64 KB, selftest và tamper PASS. Bitstream `aes_soc_led_fabric.job` chỉ chứa FABRIC + SNVM, giữ nguyên eNVM (HSS 1-bit). Cách chạy ở [kit/soc_server/README.md](kit/soc_server/README.md).

```
uart12m:  FT4232HL kênh D ─► uart_rx, uart_tx (120 MHz) ─► uart_cdc_link ─┐
          (J4, W21/Y21)                                                    │
fx2:      PC ─ USB 2.0 ─► CY7C68013A slave FIFO ─► fx2_fifo_link ──────────┼─ aes_gcm_engine: RX FIFO ─► parser ─► FSM + lõi GCM ─► builder
          (host/fx2_link.py)   (J10, IFCLK 25 MHz)                          │
spi30:    PC ─ USB ─► FT232H ─► spi_link (miền SCLK) ───────────────────────┘
          (J5)
```

## 1. Mô phỏng trước khi đụng phần cứng

Cần `pip install -r realtime_env/requirements.txt` và QuestaSim đi kèm Libero. Mọi đường truyền khác `uart12m`, `--sim rtl`, `--sim emu`, các lệnh `sample`, `selftest` và các cờ menu thường không hỏi đều cần `--advanced`, như trong các lệnh dưới đây. Nếu Libero không nằm ở `C:\Microchip\Libero_SoC_2026.1`, đặt biến môi trường `QUESTA_BIN` trỏ tới thư mục `QuestaSim_Pro\win64`.

```bash
python realtime_env/main.py --advanced sample -o realtime_env/input/color_test.png --size 64x64
```

```bash
python realtime_env/main.py --advanced image realtime_env/input/color_test.png --link fx2 --sim rtl --size 64x64 --key 603deb1015ca71be2b73aef0857d77811f352c073b6108d72d9810a30914dff4 --iv cafebabefacedbad00000001 --aad feedfacedeadbeeffeedfacedeadbeef
```

Đổi `--link` thành `spi30` hoặc `uart12m` để mô phỏng đúng tốc độ của từng link. Với `fx2`, `--sim rtl` chạy `tb_fx2_stream`: RTL thật cộng một mô hình CY7C68013A. Mô hình gồm EP2/EP6 double-buffer 512 B, cờ trễ 13,5 ns, FD trễ 15 ns và USB 40 MB/s dùng chung hai chiều. Nó dừng mô phỏng nếu FPGA vi phạm giao thức:

- đọc EP2 khi rỗng, ghi EP6 khi đầy;
- gửi PKTEND khi gói đang rỗng;
- dùng sai FIFOADR;
- lái FD cùng lúc với FX2LP.

Thêm `--tamper-chunk 7` để xem IP từ chối chunk bị sửa. Mô phỏng 256×256 mất vài phút.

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
python realtime_env/main.py --advanced camera --link fx2 --sim emu --key <hex> --iv <hex> --source clip.avi --realtime --loop
```

| Ràng buộc | Giá trị | Nguồn |
|---|---|---|
| `uart12m`, `spi30` | Lịch khớp bảng RTL trong khoảng ±10%, hai chiều chạy song song | Hiệu chỉnh theo ảnh 64×64 |
| `fx2` | 11,85 MB/s cho tổng byte hai chiều, một chiều một lúc | `tb_fx2_stream`, ảnh 64×64: 26 796 B trong 2,262 ms |
| Burst | 32 message, 240 B mỗi chunk | Giống phần cứng |
| Trễ USB | 1 ms mỗi burst | Giả định, chưa đo |

- **`fx2` tính chung hai chiều** vì `aes_gcm_engine` không nhận lệnh mới khi đang gửi phản hồi, và USB 2.0 là half-duplex.
- **`spi30` và `fx2` đi qua `transfer()` chung,** nên chỉ mô phỏng thời gian, không kiểm tra code FT232H hay pyusb.
- `--sim model` nhanh hơn nhưng không có ràng buộc thời gian, nên fps của nó không có ý nghĩa.

Cờ thêm của `camera`, đều cần `--advanced`:

| Cờ | Tác dụng |
|---|---|
| `--realtime` | Phát `--source` đúng fps gốc và bỏ khung trễ, như camera thật |
| `--loop` | Phát lặp lại `--source` |
| `--tamper-every N` | Lật 1 bit ciphertext mỗi N khung để xem trạng thái `TAG FAIL` |
| `--codec jpeg` | Dùng JPEG thay H.264 mặc định, mỗi khung độc lập, bỏ được khung cũ nhất khi đường truyền chậm |

Testbench tự kiểm tra, chạy từ gốc repo. Hai testbench đầu chạy `aes_uart_cdc_wrapper` ở 12 Mbaud, đúng đường `uart12m`:

```bash
"C:\Microchip\Libero_SoC_2026.1\Libero_SoC\QuestaSim_Pro\win64\vsim.exe" -c -do "set KEY_BITS 256; set TB tb_aes256_uart_wrapper; do realtime_env/rtl/common/run_tb.do"
```

```bash
"C:\Microchip\Libero_SoC_2026.1\Libero_SoC\QuestaSim_Pro\win64\vsim.exe" -c -do "set KEY_BITS 128; set TB tb_aes128_uart_wrapper; do realtime_env/rtl/common/run_tb.do"
```

```bash
"C:\Microchip\Libero_SoC_2026.1\Libero_SoC\QuestaSim_Pro\win64\vsim.exe" -c -do "set KEY_BITS 256; set TB tb_uart_phy; do realtime_env/rtl/common/run_tb.do"
```

Đo trần riêng của engine khi được cấp 1 byte mỗi clock, như một FIFO song song, chạy trong `realtime_env/`:

```bash
python -m host.engine_ceiling 24 1
```

## 2. Chọn bitstream

Mỗi link cần bitstream riêng. Constraint nằm trong `realtime_env/rtl/common/`.

| `--link` | Design Root AES-256 | Design Root AES-128 | Constraint |
|---|---|---|---|
| `uart12m` | `aes256_uart_12m_top` | `aes128_uart_12m_top` | `aes_uart_12m.pdc`, `aes_uart_12m.sdc` |
| `fx2` | `aes256_fx2_top` | `aes128_fx2_top` | `aes_fx2.pdc`, `aes_fx2.sdc` |
| `spi30` | `aes256_spi_wrapper` | `aes128_spi_wrapper` | `aes_spi.pdc`, `aes_spi.sdc` |

Host phải khớp bitstream: key 32 byte cho AES-256, 16 byte cho AES-128. Key sai độ dài bị trả `ERR_LEN_MISMATCH`.

## 3. Build trong Libero

Project `AES-GCM-Libero/` chứa lõi 128 và 256. Project bị gitignore nên không có trong commit. Hai file `SubWord.sv` giống hệt nhau nên project chỉ link `RTL/Key_Expansion_256/SubWord.sv`, vì một tên module chỉ link được một lần. Libero lưu kết quả theo root, trong `designer/<root>/` và `synthesis/<root>.vm`.

**Trước lần export đầu sau khi đổi link:**

- Project nào chưa có hai root `fx2` thì chạy `build_fx2.tcl` một lần như ở phần "Dựng lại từ đầu" dưới đây. Project trên máy này đã có từ 08/11/2026.
- Bỏ link tới `aes*_uart_wrapper.sv`, `aes_uart.pdc`, `aes_uart.sdc` của `uart2m` cũ nếu còn, vì các file này đã bị xoá. Project trên máy này đã bỏ.

**Tạo file nạp cho cả sáu root**, chạy từ gốc repo:

```bash
"C:\Microchip\Libero_SoC_2026.1\Libero_SoC\Designer\bin\libero.exe" SCRIPT:realtime_env/rtl/common/export_bitstreams.tcl
```

- Thêm `"SCRIPT_ARGS:aes256_fx2_top"` để chỉ tạo một root.
- Script ghi `AES-GCM-Libero/bitstreams/<root>.job` và `<root>_job.digest`.
- Libero tự chạy lại bước đã lỗi thời, nên sau khi sửa RTL chỉ cần chạy lại lệnh này.
- Root không đạt timing bị in `FAILED` và không có file `.job`.
- Đóng Libero GUI trước khi chạy.
- Nếu Libero báo không có quyền ghi vào `bitstreams`, thư mục đang mang thuộc tính read-only của Windows: chạy `attrib -R AES-GCM-Liberoitstreams` rồi chạy lại.
- Lần export đầu của một root có thể chạy lại Place and Route; những lần sau khoảng 4 phút mỗi root.

**Nạp lên kit**, chỉ đổi tên root theo bảng ở mục 2:

```bash
"C:\Microchip\Libero_SoC_2026.1\Libero_SoC\Designer\bin\FPExpress.exe" SCRIPT:realtime_env/rtl/common/flash.tcl "SCRIPT_ARGS:aes256_fx2_top" console_mode:show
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
source $REPO/realtime_env/rtl/common/build_fx2.tcl
```

```tcl
source $REPO/realtime_env/rtl/common/build_spi.tcl
```

Mỗi script tự thêm file, gán constraint và chạy hai key size tới Verify Timing, khoảng 15 phút. Kết quả thay đổi nhẹ theo từng lần place and route, nên sau mỗi lần build cần kiểm tra:

- Không có slack âm ở mọi clock.
- `clk` và `spi_sclk` nằm trên global trong `<root>_glb_net_report.xml`.
- `byte_fifo` ra LSRAM.

`uart12m` giữ IP ở 50 MHz, chỉ UART chạy 120 MHz từ PF_CCC. Tốc độ chậm hơn chỉ cần đổi `BAUD_RATE` của root, vì 120 MHz chia chẵn cho 12, 8, 6, 4, 3, 2 và 1 Mbaud. FT4232HL không hỗ trợ 7, 9, 10, 11 Mbaud.

`fx2` không cần PF_CCC: IFCLK là một thanh ghi chia đôi clock 50 MHz, nên link và engine chung một miền clock. Input và output delay trong `aes_fx2.sdc` lấy từ datasheet CY7C68013A (IFCLK cấp từ ngoài), cộng giả định khoảng 1 ns cho dây nối. Phải kiểm lại khi bring-up.

## 4. Nối dây

**Đối chiếu schematic của kit trước khi cắm dây.** Bảng chân trong User Guide bị lệch cột khi đọc, và tên tín hiệu J5 suy ra từ thứ tự chuẩn mikroBUS. J45 phải đóng 1-2 để Bank 1 chạy 3,3 V.

**`fx2`**, board CY7C68013A loại 56 chân, nối vào header Raspberry Pi J10. Chế độ slave FIFO 8-bit đồng bộ, FPGA cấp IFCLK 25 MHz:

| Tín hiệu | FX2LP | J10 | Chân FPGA | Hướng (nhìn từ FPGA) |
|---|---|---|---|---|
| IFCLK | IFCLK | 7 | E12 | Ra |
| FD0..FD7 | PB0..PB7 | 29, 31, 33, 35, 37, 32, 36, 38 | D17, D18, A15, B19, B17, B20, B15, B14 | Hai chiều |
| SLWR | RDY1 | 11 | G18 | Ra |
| SLRD | RDY0 | 13 | F21 | Ra |
| SLOE | PA2 | 15 | F20 | Ra |
| PKTEND | PA6 | 16 | E21 | Ra |
| FIFOADR0, FIFOADR1 | PA4, PA5 | 8, 10 | A20, B21 | Ra |
| FLAGA (EP2 rỗng) | CTL0 | 18 | F19 | Vào |
| FLAGB (EP6 đầy) | CTL1 | 22 | A19 | Vào |
| Ready | PA7 | 12 | E10 | Vào, pull-down |
| GND | GND | 6, 9, 14, 20, 25 | GND | |

- **Không nối nguồn giữa hai board.** FX2LP lấy nguồn từ cổng USB của nó, kit lấy từ J4; chỉ nối GND.
- **Dây dưới 10 cm**, nên dùng cáp dẹt có dây GND xen giữa. J10 chân 3 và 5 là I2C, để trống.
- **Tháo jumper EEPROM** trên board FX2LP, hoặc dùng board có EEPROM trống, để chip hiện `04B4:8613`. Firmware do host nạp vào RAM mỗi lần mở link, nên không cần EEPROM.
- **PA7 là tín hiệu ready.** Firmware kéo nó lên sau khi cài FIFO. Khi 8051 bị giữ reset, chân này thả nổi và pull-down trong FPGA giữ link và engine ở reset. Vì vậy mỗi lần host nạp lại firmware, engine được reset sạch.

**`uart12m`**, không cần nối dây hay adapter. Cáp USB-C ở J4 vừa cấp nguồn vừa là đường dữ liệu: `UART_D` của FT4232HL nối W21 (FPGA RX) và Y21 (FPGA TX) ở Bank 0, 1,8 V, theo reference design của Microchip. Chân lấy từ `MPFS_DISCOVERY_UARTS.pdc` và FIR demo của Microchip, chưa đối chiếu schematic.

Windows hiện kit thành ba cổng `FlashPro5 Port`. Kênh D là cổng có USB serial kết thúc bằng `D`.

- Không có `-p`, `uart12m` tự chọn cổng này.
- Menu cũng tự tìm kênh D và ghi cổng ở dòng đầu. Chỉ khi không thấy kit nó mới hỏi `Cổng COM:`, một lần cho cả phiên.
- COM thấp nhất là kênh B, không nối IP mà liên tục trả về `0x00`. Chọn nhầm sẽ báo `expected ACK_KEY, received UNKNOWN (0x00)`.

**Đặt latency timer 1 ms** trong Device Manager > Ports > cổng kênh D > Port Settings > Advanced, rồi rút và cắm lại kit. Mặc định 16 ms cộng thêm khoảng 16 ms mỗi burst: khung 29 KB đo được 97 ms, tức 10 fps, thay vì khoảng 37 ms theo lịch.

`UART_D` không có RTS/CTS, nên không có flow control phần cứng. Giữ `--window` mặc định: gửi 124 message một lượt đã làm tràn FIFO và IP trả `ERR_UNKNOWN_CMD`.

FT4232HL chỉ đệm 2 KB mỗi kênh. Khi driver USB của Windows chậm đọc hơn khoảng 1,7 ms, phần phản hồi vượt 2 KB bị mất và Windows báo `CE_OVERRUN`.

- `links.stream()` gửi message kế tiếp ngay khi đọc xong một message, và giữ phần phản hồi chưa đọc dưới `UART_RX_BUDGET` = 1 900 byte, khoảng 7 message.
- Đo trên kit: 0 lỗi trong 60 lần, tốc độ vẫn 0,78 MB/s.
- `fx2` không cần giới hạn này: FX2LP NAK host khi đầy, và một luồng riêng đọc EP6 liên tục.

**`spi30`**, FT232H nối mikroBUS J5. FT4232HL trên kit không dùng được vì kênh D nối fabric không có MPSSE:

| Tín hiệu | J5 | Chân FPGA | FT232H |
|---|---|---|---|
| CS | 3 | C16 | D3 |
| SCK | 4 | E17 | D0 |
| MISO | 5 | A18 | D2 |
| MOSI | 6 | E11 | D1 |
| GND | 8 | GND | GND |

Dây dưới 10 cm, không nối nguồn giữa hai mạch.

## 5. Cài FT232H cho `spi30`

`pyftdi` cần driver libusb, không dùng được với driver VCP của FTDI:

1. Cắm FT232H, mở [Zadig](https://zadig.akeo.ie), chọn thiết bị FT232H và cài **WinUSB**. Chỉ làm với FT232H, không làm với cổng của kit.
2. Kiểm tra:

```bash
python -c "from pyftdi.ftdi import Ftdi; Ftdi.show_devices()"
```

URL thường là `ftdi://ftdi:232h/1`, đổi bằng `--ftdi-url`.

## 6. Cài FX2LP cho `fx2`

Không cần SDCC hay Keil:

- Firmware chỉ là một dãy ghi thanh ghi rồi lặp vô hạn, nên `host/fx2_firmware.py` tự dịch ra mã 8051.
- `host/fx2_link.py` nạp mã này vào RAM qua vendor request `0xA0` mỗi lần mở link.

Các bước cài:

1. Chạy `pip install pyusb libusb-package` (đã có trong `requirements.txt`). `libusb-package` mang theo `libusb-1.0.dll` cho Windows.
2. Cắm FX2LP, mở [Zadig](https://zadig.akeo.ie), chọn thiết bị `04B4:8613` và cài **WinUSB**.
3. Kiểm tra, chạy trong `realtime_env/`:

```bash
python -c "from host import fx2_link; print(fx2_link.find_device())"
```

Nếu board có EEPROM chứa firmware khác, chip sẽ hiện VID:PID khác. Khi đó tháo jumper EEPROM, hoặc truyền `--fx2-id VID:PID`.

Firmware cài các thanh ghi sau, theo trình tự slave FIFO của Cypress:

| Thanh ghi | Giá trị | Ý nghĩa |
|---|---|---|
| `IFCONFIG` | `0x03` | IFCLK từ FPGA, đồng bộ, slave FIFO |
| `EP2CFG`, `EP6CFG` | `0xA2`, `0xE2` | EP2 OUT, EP6 IN, bulk, 512 B, double-buffer |
| `EP2FIFOCFG`, `EP6FIFOCFG` | `0x10`, `0x08` | AUTOOUT, AUTOIN, 8-bit, không gửi gói rỗng |
| `EP6AUTOINLEN` | 512 | Gói IN tự commit ở 512 B; FPGA gửi PKTEND cho gói ngắn |
| `PINFLAGSAB` | `0xE8` | FLAGA = EP2 rỗng, FLAGB = EP6 đầy, đều tích cực mức thấp |
| `PA7` | Ra, mức cao | Báo FPGA đã sẵn sàng |

Nếu cần file `.ihx` cho CyControl hoặc fxload, chạy trong `realtime_env/`:

```bash
python -m host.fx2_firmware fx2_slave_fifo.ihx
```

## 7. Bring-up

Sau khi nạp, `led_done` phải nháy 1 Hz. Nếu không nháy, kiểm tra clock và reset.

Dùng `raw` với vector NIST trước, vì kết quả đã biết. Ví dụ AES-128 TC2, đúng khi ciphertext là `0388dace...` và tag là `ab6e47d4...`:

```bash
python realtime_env/main.py raw -p COM12 --key 00000000000000000000000000000000 --iv 000000000000000000000000 --data 00000000000000000000000000000000
```

Với `fx2`, thay `-p COM12` bằng `--advanced --link fx2`. Chạy thêm test NIST qua đúng đường truyền đang dùng:

```bash
python realtime_env/main.py --advanced selftest --aes 256 -p COM12
```

Sau đó thử ảnh nhỏ với `--window 1`, nếu khớp model thì bỏ cờ này:

```bash
python realtime_env/main.py --advanced image realtime_env/input/color_test.png -p COM12 --size 64x64 --window 1 --key <hex> --iv <hex>
```

Nếu lỗi, kiểm tra theo link:

- **`uart12m`:** đo W21 và Y21 bằng oscilloscope, rồi build lại ở 8 hoặc 6 Mbaud.
- **`fx2`:** đo IFCLK ở J10 chân 7 (25 MHz) và PA7 (phải lên mức cao sau khi host mở link). Nếu host báo `EP2 refused data` thì FPGA chưa đọc: kiểm tra FLAGA, SLRD, SLOE và bitstream.
- **`spi30`:** kiểm tra STATUS đầu tiên bằng lệnh `raw`.

Khi đã chạy ổn, thay số mô phỏng trong README bằng số đo trên board.

## 8. Xử lý lỗi

| Dấu hiệu | Nguyên nhân thường gặp | Cách xử lý |
|---|---|---|
| `SPI slave is not answering` | MISO treo, sai chân, chưa nạp SPI, thiếu GND | Đo MISO, kiểm tra mục 4 |
| `No FX2LP at 04b4:8613` | Chưa cài WinUSB, EEPROM đổi VID:PID | Zadig, tháo jumper EEPROM, `--fx2-id` |
| `FX2LP EP2 refused data` | FPGA không đọc: sai bitstream, PA7 thấp, sai chân FLAGA/SLRD | Mục 4 và 7 |
| `No reply from the FPGA through the FX2LP` | FPGA không ghi EP6 hoặc không gửi PKTEND | Kiểm tra SLWR, PKTEND, FLAGB, FIFOADR |
| `rx_overflow` | Host gửi vượt RX FIFO | Giảm `--window` |
| `tx_overflow` | TX FIFO đầy vì host đọc chậm | Giảm `--window` |
| `bad_op` | Lệch bit SPI, sai mode, dây dài | Giảm SCLK, kiểm tra mode 0 |
| Timeout UART | Sai cổng, sai baud, chưa reset | Kiểm tra `-p`, nhấn reset |
| `ERR_TIMEOUT` (`0xE2`) | Packet đứt giữa chừng | Tự phục hồi, gửi lại |
| `ERR_LEN_MISMATCH` (`0xE1`) cho `LOAD_KEY` | Key không khớp bitstream | Đổi key hoặc bitstream |
| `VERIFY FAIL` | Ciphertext, IV, AAD hoặc tag đã bị đổi | Kiểm tra đường truyền, xem chunk được báo |
| Chỉ lệch tag so với model | Bitstream build từ RTL cũ, trước khi sửa GHASH | Build lại |

Bỏ dở phiên trước không cần reset tay: mỗi kết nối SPI bắt đầu bằng frame `CLEAR`, còn mỗi lần mở `fx2` thì host nạp lại firmware và engine được reset.

## 9. Đã và chưa kiểm chứng

Kết quả mô phỏng RTL qua `main.py`, ảnh RGB tổng hợp 64×64, clock 50 MHz. Thời gian là một lượt mã hoá, tốc độ tính theo payload, host lý tưởng. Hàng `fx2` đo ngày 08/11/2026 với USB 40 MB/s trong mô hình; các hàng còn lại đo ngày 01/11/2026.

| `--link` | Ảnh | Chunk | Mã hoá | Tốc độ | VERIFY | Pixel |
|---|---|---|---|---|---|---|
| `fx2` | 64×64 | 52 | 2,26 ms | 5,43 MB/s | 52/52 | Khớp |
| `spi30` | 64×64 | 52 | 3,89 ms | 3,16 MB/s | 52/52 | Khớp |
| `uart12m` | 64×64 | 52 | 13,52 ms | 0,91 MB/s | 52/52 | Khớp |

**Đã kiểm chứng**

- **AES-256 trên RTL qua đường `uart12m`** (`aes_uart_cdc_wrapper`, 12 Mbaud), `tb_aes256_uart_wrapper`, 32/32:
  - vector TC14, TC15;
  - giải mã với tag đúng, và tag sai thì không ra plaintext;
  - thiếu `LOAD_TAG_REF`, packet đứt giữa chừng, khoá sai độ dài, opcode lạ.
- **AES-128 trên RTL qua cùng đường**, `tb_aes128_uart_wrapper`, 17/17: TC2, TC3, giải mã TC2.
- **`fx2` trên RTL với mô hình CY7C68013A** (`tb_fx2_stream`):
  - AES-256 với 2 KB và 24 KB, AES-128 với 5 KB, có AAD;
  - khớp model từng byte, không vi phạm giao thức slave FIFO;
  - lần 24 KB: 25 852 lần đọc, 26 404 lần ghi, 104 PKTEND.
- **Firmware FX2LP:** một trình thông dịch 8051 trong pytest chạy mã đã dịch, kiểm từng thanh ghi đúng thứ tự, rồi kiểm PA7 lên cao.
- **`Fx2Link` với một FX2LP giả chạy software model:**
  - đặt alternate setting trước khi nạp firmware;
  - bỏ phản hồi còn sót của lần chạy trước;
  - stream khớp model;
  - báo timeout khi không có trả lời.
- **Lật bit:** cố ý lật 1 bit ciphertext ở chunk 7 thì IP báo `FAIL` đúng chunk đó, và `decrypted.png` không được ghi.
- **Host:** toàn bộ test pytest, gồm cổng serial giả, SPI giả, FX2LP giả, menu, camera từ file video, ba luồng xử lý, window vẽ không cần màn hình và lịch `--sim emu`.
- **UART 12 Mbaud trên RTL** (`tb_uart_phy`): mọi bit TX dài đúng 10 clock, đủ 256 byte qua hai miền clock khi host đúng baud và khi lệch ±2%.
- **Trên kit:** `uart12m` đã chạy 120 khung video AES-256, 0 khung lỗi tag; ảnh 512×512 không lỗi lần nào trong 60 lần.
- **Libero 2026.1**, post-layout, ba corner, `MPFS095T-1FCSG325E`:

| Root | 4LUT | DFF | LSRAM | Setup `clk` (ns) | Setup clock link (ns) | Hold nhỏ nhất (ns) |
|---|---|---|---|---|---|---|
| `aes256_uart_12m_top` | 33 412 | 8 736 | 1 | +10,176 | `clk_uart` +6,251 | +0,066 |
| `aes128_uart_12m_top` | 26 551 | 7 191 | 1 | +9,809 | `clk_uart` +6,374 | +0,026 |
| `aes256_spi_wrapper` | 33 504 | 8 812 | 2 | +11,585 | `spi_sclk` +2,309 | +0,056 |
| `aes128_spi_wrapper` | 26 595 | 7 268 | 2 | +12,152 | `spi_sclk` +1,638 | +0,053 |
| `aes256_fx2_top` | 33 415 | 8 734 | 1 | +8,454 | I/O FX2: ra +1,254, vào +16,131 | +0,021 |
| `aes128_fx2_top` | 26 515 | 7 190 | 1 | +9,429 | I/O FX2: ra +1,262, vào +16,130 | +0,061 |

- **Cả sáu root** không có slack âm ở cả setup và hold. `clk` chạy 50 MHz, `clk_uart` 120 MHz, `spi_sclk` ràng buộc ở 40 MHz.
- **Độ phủ constraint:** 99,99% với bốn root đầu, 100% với hai root `fx2`.
- **Bốn root đầu** build trước khi `byte_fifo` có thêm cổng `almost_full`, nên lần export tới Libero sẽ chạy lại chúng.
- **Hai root `fx2`** build ngày 08/11/2026 và dùng 27 chân I/O:
  - Đường chặt nhất là `fd_oe` ra FD (+1,25 ns); dữ liệu FD, FIFOADR, SLRD, SLWR còn +2,1 ns trở lên. Thực tế `fd_oe` bật trước lần ghi đầu hai clock, nên đường này còn dư hơn số báo cáo.
  - Hold I/O nhỏ nhất là +1,6 ns, ở FD vào.

**Chưa kiểm chứng**

- `fx2` với CY7C68013A thật: firmware nạp qua `0xA0`, flag, PKTEND, tốc độ pyusb trên Windows.
- Alternate setting 1 mặc định của FX2LP (EP2 OUT, EP6 IN bulk 512 B) lấy theo EZ-USB TRM, chưa thử trên chip.
- Sơ đồ chân J10, J5, W21, Y21 so với schematic của kit.
- Input và output delay trong `aes_spi.sdc` và `aes_fx2.sdc` là giả định, nên slack không phải số đo trên board.
- `Ft232hLink` với FT232H thật.
- Metastability, độ trễ I/O và nhiễu dây, những thứ mô phỏng RTL không thể hiện.

## 10. Giới hạn tốc độ

**`fx2` bị chặn ở engine, không phải ở USB:**

- `fx2_fifo_link` đọc hoặc ghi một byte mỗi 2 chu kỳ IFCLK (12,5 MB/s), vì cờ của FX2LP chỉ phản ánh lần truy cập trước sau một IFCLK.
- Engine nhận và trả từng byte. `packet_builder` tốn 4 clock cho mỗi byte phản hồi, và parser chờ builder xong mới đọc tiếp.
- Đo bằng `host/engine_ceiling.py`: 8,66 MB/s payload khi được cấp liên tục, 5,4 MB/s khi host gửi theo burst 32 message.
- USB 2.0 thực tế đạt 25–40 MB/s nên còn dư. Muốn nhanh hơn thì phải sửa `packet_builder` thành 1 byte mỗi clock trước.

**`spi30`:** CDC trong `spi_link` đạt tới 80 MHz trong mô phỏng, và MOSI với input delay giả định 8 ns giới hạn khoảng 49 MHz, nên 30 MHz còn dư. Giới hạn nằm ở FT232H, tối đa 30 MHz.

**`uart12m`:** 1,2 MB/s mỗi chiều trên dây. Hồi quy 10 546 mẫu từ 92 lần chạy trên kit cho `3,31 ms + KB ÷ 0,823 MB/s` mỗi lần truyền (R² 0,951). Xem [docs/fx2lp_feasibility.md](docs/fx2lp_feasibility.md).

**Trần fps của đường truyền**, từ lịch của `--sim emu`, một lượt mã hoá, tính cả overhead 9% và chờ 1 ms USB sau mỗi burst 32 message:

| `--link` | JPEG 16 KB | JPEG 29 KB | JPEG 39 KB | Raw RGB 256×256 (192 KB) |
|---|---|---|---|---|
| `fx2` | 166 fps | 106 fps | 75 fps | 16 fps |
| `spi30` | 122 fps | 75 fps | 54 fps | 11 fps |
| `uart12m` | 47 fps | 27 fps | 20 fps | 4,2 fps |

- **Ảnh RGB 256×256**, chỉ tính đoạn tới FPGA: `fx2` khoảng 36 ms, `spi30` khoảng 62 ms, `uart12m` khoảng 214 ms.
- **`--fpga-decrypt`** gấp đôi thời gian trên đường truyền.
- **Camera:** nén, truyền và giải mã chạy trên ba luồng, nên fps do bước chậm nhất quyết định. Ở 640×480 H.264, mọi link nhanh đều theo kịp 30 fps của webcam.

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
