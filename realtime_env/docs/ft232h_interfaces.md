# FT232H: các chuẩn giao tiếp và wrapper FIFO cho FPGA

Ngày: 2026-11-30 · Kit: PolarFire SoC Discovery Kit (MPFS095T-1FCSG325E) · Link mới: `ft245`, `ft245a`

## Kết luận

FT232H có 6 chế độ giao tiếp phía FPGA. Dự án đã có SPI qua MPSSE (`spi30`). Hai chế độ nhanh nhất là FIFO kiểu FT245, nay có wrapper riêng:

| Link | Chế độ FT232H | Wrapper RTL | Tốc độ đo trong RTL (ảnh 64×64, AES-256) |
|---|---|---|---|
| `ft245` | FT245 **đồng bộ**, CLKOUT 60 MHz | `aes{128,256}_ft245_top` | **21,6 MB/s** tổng hai chiều, 9,9 MB/s payload, 1,24 ms |
| `ft245a` | FT245 **bất đồng bộ** | `aes{128,256}_ft245_async_top` | 6,6 MB/s tổng, 3,0 MB/s payload, 4,07 ms |
| (so sánh) `fx2` | FX2LP slave FIFO | `aes{128,256}_fx2_top` | 11,85 MB/s tổng, 2,26 ms |
| (so sánh) `spi30` | MPSSE SPI 30 MHz | `aes{128,256}_spi_wrapper` | 3,89 ms |

- `ft245` nhanh gấp **1,8 lần** `fx2` trong cùng testbench. Giới hạn giờ là engine (`packet_builder` 4 clock/byte), không phải USB.
- `ft245a` chậm hơn `spi30` một chút. Giá trị của nó là **dự phòng**: không có clock nào phải đạt timing, nên nên thử nó trước khi thử `ft245` trên kit.
- Mọi con số trên là **mô phỏng RTL** (`tb_ft245_stream`), chưa đo trên phần cứng. Libero 2026.1 (post-layout, ba corner) cho cả 4 root đạt setup và hold; bitstream nằm trong `AES-GCM-Libero/bitstreams/aes{128,256}_ft245{,_async}_top.job`.

## 1. FT232H có những chuẩn nào

| Chế độ | Chọn bằng | Tốc độ tối đa | Dùng trong dự án |
|---|---|---|---|
| UART | Mặc định (EEPROM) | 12 Mbaud [1] | Không: chậm hơn `uart12m` sẵn có, lại cần nối RTS/CTS |
| FT245 FIFO bất đồng bộ | EEPROM "245 FIFO" | ~8 MB/s theo timing Table 4.2 [1] | **`ft245a`** |
| FT245 FIFO đồng bộ | EEPROM "245 FIFO" + bit mode 0x40 | 40 MB/s [2] | **`ft245`** |
| MPSSE (SPI, I2C, JTAG) | Bit mode 0x02 | 30 Mbit/s, SCLK 30 MHz [1] | SPI: `spi30` có sẵn. I2C/JTAG quá chậm cho dữ liệu |
| FT1248 | EEPROM | Bus 1/2/4/8-bit bán song công | Không: giao thức riêng của FTDI, không nhanh hơn sync FIFO |
| CPU FIFO, serial cách ly quang, bit-bang | EEPROM / bit mode | Thấp | Không |

Bộ đệm của chip: 1 KB mỗi chiều [3]. Khi đầy, FT232H giữ RXF#/TXE# cao và NAK phía USB, nên không mất byte như `CE_OVERRUN` của FT4232HL.

## 2. Wrapper RTL

```
rtl/common/ft245_sync_link.sv    link FT245 đồng bộ, chạy trên CLKOUT
rtl/common/ft245_async_link.sv   link FT245 bất đồng bộ, chạy trên clk 50 MHz
rtl/common/aes_ft245_wrapper.sv  link + aes_gcm_engine, SYNC_FIFO chọn link
rtl/aes{128,256}/aes*_ft245_top.sv   2 Design Root mỗi file: *_ft245_top (sync), *_ft245_async_top
rtl/common/aes_ft245.pdc         chân J10 của 2 root sync
rtl/common/aes_ft245_async.pdc   như trên nhưng không có CLKOUT (synthesis bỏ port không dùng)
rtl/common/aes_ft245.sdc         timing sync (CLKOUT 60 MHz)
rtl/common/aes_ft245_async.sdc   timing async
rtl/common/build_ft245.tcl       gắn file vào project Libero và build 4 root
rtl/aes256/tb_ft245_stream.sv    testbench với mô hình FT232H, cả hai chế độ
```

**`ft245_sync_link`** (thông số Table 4.1 [1]):

- Link, FIFO TX và engine chạy chung CLKOUT 60 MHz: một miền clock, engine ở 60 MHz (timing engine hiện còn dư ở 50 MHz).
- Đọc 1 byte mỗi clock khi RXF# thấp và FIFO RX của engine còn chỗ. OE# xuống trước RD# một clock.
- Ghi 2 clock mỗi byte (30 MB/s, gấp đôi engine). Dữ liệu lên bus trước WR# một clock và chỉ đổi ở cạnh để WR# cao, nên FT232H lấy mẫu sau 2 chu kỳ. `aes_ft245.sdc` khai báo multicycle 2 cho `ft_data`; testbench kiểm tra điều kiện này. Lý do: một chu kỳ không đủ. Libero đo được CLKOUT tới fabric chậm ~2,9 ns so với chân E12, và đường ra `ft_data` thiếu tới 1,1 ns.
- Bus bán song công: phản hồi gom trong FIFO TX 1 KB, ghi theo đợt khi đủ 64 byte hoặc khi không còn gì để đọc. Giữa hai bên luôn có một clock không ai lái bus.
- Sau 256 clock không ghi, SIWU# được kéo xuống để FT232H gửi ngay gói ngắn, không chờ latency timer.
- Watchdog trên clk 50 MHz: khi CLKOUT dừng (host đóng hoặc mở lại thiết bị), engine bị reset. Testbench kiểm tra điều này.

**`ft245_async_link`** (thông số Table 4.2 [1]):

- RD#/WR# thấp 40 ns (tối thiểu 30). Dữ liệu ghi đặt trước 20 ns và giữ 20 ns (tối thiểu 5).
- RXF#/TXE# qua bộ đồng bộ 2 flop. Sau mỗi xung, link chờ 3 clock để cờ đồng bộ phản ánh mức cao do chính xung đó gây ra.
- Đọc 6 clock, ghi 8 clock mỗi byte.
- Không lái OE# (ACBUS6) và không dùng CLKOUT (ACBUS5): ở chế độ này FT232H có thể dùng hai chân đó.

## 3. Nối dây (RPi header J10, cùng chân với FX2LP)

| Tín hiệu FT232H | Chân module | Hướng (nhìn từ FPGA) | Chân J10 | Ball FPGA |
|---|---|---|---|---|
| D0–D7 | AD0–AD7 | inout | 29, 31, 33, 35, 37, 32, 36, 38 | D17, D18, A15, B19, B17, B20, B15, B14 |
| RXF# | AC0 | in (pull-up) | 18 | F19 |
| TXE# | AC1 | in (pull-up) | 22 | A19 |
| RD# | AC2 | out | 13 | F21 |
| WR# | AC3 | out | 11 | G18 |
| SIWU# | AC4 | out | 16 | E21 |
| CLKOUT | AC5 | in (pull-down) | 7 | E12 |
| OE# | AC6 | out (sync), Z (async) | 15 | F20 |
| GND | GND | — | 6, 9, 14, 20, 25, 30, 34, 39 | — |

- Module phải chạy I/O 3,3 V (Bank 1, J45 đóng 1-2). **Đối chiếu schematic kit trước khi cắm.**
- Dây dưới 10 cm, xen dây GND. CLKOUT là tín hiệu 60 MHz.

## 4. Cài đặt FT232H

1. **EEPROM** (FT_PROG của FTDI, một lần): *Hardware Specific → Port A → Hardware* chọn **245 FIFO**. *IO Controls*: **C5 và C6 = Tristate**. Program, rồi rút cắm lại.
2. **Driver** (Windows): Zadig, cài **WinUSB** cho FT232H, giống `spi30`. Sau đó `pip install -r requirements.txt` (đã có `pyftdi`).
3. **Bitstream**: trong Libero, `set REPO C:/path/to/AES_Verilog; source $REPO/realtime_env/rtl/common/build_ft245.tcl`. Xuất job:

```powershell
libero.exe SCRIPT:realtime_env/rtl/common/export_bitstreams.tcl "SCRIPT_ARGS:aes256_ft245_async_top aes256_ft245_top"
```

4. **Chạy**: thử async trước, rồi sync.

```powershell
python main.py --advanced selftest --aes 256 --link ft245a
```

```powershell
python main.py --advanced selftest --aes 256 --link ft245
```

`--ftdi-url` mặc định là `ftdi://ftdi:232h/1`. Khi mở, `host/ft245_link.py` đặt bit mode RESET (CLKOUT dừng, FPGA reset engine), xoá bộ đệm, rồi chuyển sang sync FIFO (0x40) nếu là `ft245`.

Mô phỏng không cần phần cứng: `--sim rtl` (QuestaSim, `tb_ft245_stream`) và `--sim emu` (lịch theo số đo RTL ở trên).

## 5. Rủi ro và việc còn lại

- **Timing I/O 60 MHz của `ft245` đạt nhờ hai điều chỉnh**, vì CLKOUT từ chân E12 tới fabric mất ~2,85 ns. (1) Đường ra `ft_data`: dữ liệu lên trước WR# một clock, SDC multicycle 2. (2) Đường vào: hold thiếu tới 0,26 ns, nên 2 root sync bật *Repair Minimum Delay* trong Place & Route (`build_ft245.tcl`). Cả hai dựa trên giả định dây giữa hai board ~0,5 ns mỗi chiều. Nếu kit lỗi dữ liệu ở `ft245` mà `ft245a` chạy đúng, hãy nghi timing trước: dây ngắn hơn, hoặc dùng PF_CCC để bù trễ (deskew) CLKOUT. `ft245a` không có rủi ro này.
- **SIWU#** dùng theo mô tả chân trong datasheet. Nếu trên kit nó không đẩy gói ngắn đi, latency timer (đặt ở mức nhỏ nhất pyftdi cho phép) vẫn đảm bảo dữ liệu tới, chỉ chậm hơn.
- **Tiêu chí nghiệm thu trên kit:** selftest 4/4 PASS trên cả hai link; ảnh 1280×720 qua `ft245` khớp mô hình; tốc độ đo được so với 21,6 MB/s tổng của RTL.

## Nguồn

1. FTDI, *FT2232H Datasheet*, FT_000061 v2.21 (© 2012): Table 4.1 (FT245 sync FIFO), Table 4.2 (async FIFO), mục 4.6 (MPSSE 30 Mbit/s), UART 12 Mbaud. Khối FIFO và MPSSE giống FT232H. Datasheet FT232H (FT_000288) không tải được vì trang FTDI chặn truy cập tự động: nên đối chiếu khi có bản gốc.
2. FTDI, [trang sản phẩm FT232H](https://ftdichip.com/?p=332): "synchronous 245 parallel FIFO mode for transfers up to 40 Mbytes/Sec".
3. Project Speedbump, [ghi chú FT232H](https://wanda-phi.github.io/prjspeedbump/ft232h.html) (không chính thức): bộ đệm 1 KB mỗi chiều, chân ACBUS ở chế độ sync FIFO.
