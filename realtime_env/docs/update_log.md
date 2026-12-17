# UART Integration Revision & Update Log

---

## Update Entry: 2026-09-09 — Initial Analysis & AES-256 RTL Detection
- **Date:** 2026-09-09
- **RTL Revision Detected:** Commits `03480cb` .. `6874c9a` (AES-256-GCM Integration)
- **Changed Files:**
  - `uart_integration/docs/update_report.md` (Created)
  - `uart_integration/update_report.md` (Created)
  - `uart_integration/docs/update_log.md` (Created)
- **Reason:** Project analysis and incremental update preparation for newly added AES-256 RTL modules (`AES_256_GCM.sv`, `AES_256_CTR.sv`, `AES_256_encryption.sv`).
- **Impact Summary:**
  - Identified 2 critical defects in `RTL/AES_256_GCM.sv` (128-bit key declaration bug and module name collision with `RTL/AES_GCM.sv`).
  - Proposed multi-variant architecture.

---

## Update Entry: 2026-09-09 — Multi-Variant Architecture & RTL Bug Fixes
- **Date:** 2026-09-09
- **Changed Files:**
  - `RTL/AES_256_GCM.sv` (Corrected module name to `AES_256_GCM` and key width to `[255:0] cipher_key`)
  - `uart_integration/common/protocol_pkg.sv` (Created)
  - `uart_integration/common/uart_rx.sv` (Created)
  - `uart_integration/common/uart_tx.sv` (Created)
  - `uart_integration/common/packet_parser.sv` (Created)
  - `uart_integration/common/packet_builder.sv` (Created)
  - `uart_integration/aes128/aes128_uart_wrapper.sv` (Created)
  - `uart_integration/aes128/tb_aes128_uart_wrapper.sv` (Created)
  - `uart_integration/aes256/aes256_uart_wrapper.sv` (Created)
  - `uart_integration/aes256/tb_aes256_uart_wrapper.sv` (Created)
  - `uart_integration/python/host.py` (Updated to support `--mode aes128` and `--mode aes256`)
  - `uart_integration/docs/architecture.md` (Updated)
  - `uart_integration/docs/integration_guide.md` (Updated)
  - `uart_integration/docs/design_review_report.md` (Created)
  - `uart_integration/docs/variant_compatibility_matrix.md` (Created)
  - `uart_integration/backups/` (Created backups of previous revisions)
- **Reason:** User approval received to correct RTL defects with minimal editing and implement the scalable multi-variant integration framework.
- **RTL Revision Detected:** Corrected `RTL/AES_256_GCM.sv`.
- **Impact Summary:**
  - Both AES-128 and AES-256 hardware accelerators are fully supported with dedicated wrappers.
  - Zero code duplication achieved via shared `common/` UART infrastructure.
  - Self-checking verification environments generated for both variants against official NIST SP 800-38D test vectors.
  - Host Python client supports seamless switching between variants.

---

## Update Entry: 2026-11-03 — Menu tập trung UART 12 Mbaud, `--advanced`, H.264, log mỗi lần chạy
- **Date:** 2026-11-03
- **Kế hoạch:** `realtime_env/docs/menu_redesign_plan.md`. Bản sao trước khi sửa: `backups/realtime_env_2026-11-03_pre_menu_redesign/` ở gốc repo.
- **Changed Files:**
  - `realtime_env/host/menu.py` (viết lại: menu vòng lặp, ít chữ, UART 12 Mbaud, tự tìm kênh D, chặn lặp key + IV)
  - `realtime_env/host/cli.py` (`--advanced` khoá cả menu lẫn dòng lệnh, `--link` mặc định `uart12m`, `--quality` mặc định 70, `--codec`, lệnh `selftest`, bỏ `--buffer-frames`, log mỗi lần chạy)
  - `realtime_env/host/camera.py` (đệm cố định 2 khung, H.264, chờ khung IDR sau lỗi tag, log từng khung và mỗi giây)
  - `realtime_env/host/camera_view.py` (ô `Thông lượng` thay `Hàng đợi`, ciphertext 24 KB gần nhất, `chờ khung I`)
  - `realtime_env/host/codec.py` (Created: H.264 qua PyAV/libx264, JPEG dự phòng)
  - `realtime_env/host/run_log.py` (Created: `logs/*.log` và `*_frames.csv`)
  - `realtime_env/host/selftest.py` (Created: vector NIST dùng chung với `uart_client.py`)
  - `realtime_env/host/uart_client.py` (bỏ menu tương tác `-i`, dùng vector từ `selftest.py`)
  - `realtime_env/host/console.py`, `realtime_env/host/links.py` (chép console và sự kiện mở cổng vào log)
  - `realtime_env/tests/` (`test_menu.py` viết lại; thêm `test_codec.py`, `test_run_log.py`; các test dùng link khác hoặc giả lập thêm `--advanced`)
  - `realtime_env/requirements.txt` (thêm `av`), `realtime_env/.gitignore` (thêm `logs/`)
  - `realtime_env/README.md`, `realtime_env/INSTRUCTIONS.md`, `realtime_env/docs/integration_guide.md`
- **Reason:** Hàng đợi camera ở 12 Mbaud gần như luôn 0/30: đường truyền nhanh hơn camera, bộ đệm 15 khung chỉ làm hình trễ khoảng 0,5 s. Người dùng muốn menu đơn giản cho UART 12 Mbaud, H.264 nếu có lợi hơn JPEG, và log đầy đủ khi chạy demo trên kit.
- **Impact Summary:**
  - Không có `--advanced`, chỉ dùng được UART 12 Mbaud trên FPGA hoặc software model, với các tuỳ chọn menu thường hỏi.
  - Camera mặc định H.264 chất lượng 70 (CRF 23): ít byte hơn JPEG 5–9 lần trên clip thử; chưa đo trên kit.
  - Log ghi key ở dạng rõ theo yêu cầu; `logs/` không vào git.
  - 332 test pytest đạt.

---

## Update Entry: 2026-11-03 (đợt 2) — Console ảnh, kích thước gốc, log đủ tag, `--mono`
- **Date:** 2026-11-03
- **Changed Files:**
  - `realtime_env/host/console.py` (ảnh trong console giữ tỉ lệ và kích thước gốc, thu nhỏ mượt trên 1024 px)
  - `realtime_env/host/image_io.py` (`load_image(size=None)` giữ kích thước gốc)
  - `realtime_env/host/cli.py` (`image --size` mặc định là kích thước gốc; console ảnh không in SHA-256, bảng tag, VERIFY, cảnh báo IV, dòng kết luận; log ghi đủ tag; đường dẫn ngắn; cờ `--mono`)
  - `realtime_env/host/run_log.py` (`table()`, dòng `TAG`)
  - `realtime_env/host/menu.py` (`Kích thước WxH (gốc): `, `--mono` cho Img)
  - `realtime_env/tests/test_mono.py` (Created), `test_console.py`, `test_cli.py`, `test_menu.py`
  - `realtime_env/docs/console_image_mono.png` (Created), `realtime_env/README.md`, `realtime_env/docs/menu_redesign_plan.md`
- **Reason:** Ảnh trong console trông kém vì bị thu về 256 px bằng điểm gần nhất, không phải do nén. Người dùng muốn console ảnh gọn, log đầy đủ, và một chế độ key/IV/AAD cố định cho demo.
- **Impact Summary:**
  - Dữ liệu ảnh vẫn là raw pixel, không mất dữ liệu.
  - `--mono` lặp IV giữa các ảnh và các lần chạy: chỉ dùng cho demo.
  - 343 test pytest đạt.

---

## Update Entry: 2026-11-03 (đợt 3) — Tag đối chiếu trong log, `--mono` mặc định cho menu
- **Date:** 2026-11-03
- **Changed Files:**
  - `realtime_env/host/tagcheck.py` (Created: dòng `TAG` với tag IP, tag tham chiếu và `KHỚP`/`LỆCH`)
  - `realtime_env/host/cli.py` (raw, image, raw file ghi tag đối chiếu; `--mono` cho raw, image, camera; menu chạy `--mono` mặc định; `--no-mono`)
  - `realtime_env/host/camera.py` (tag đối chiếu từng chunk của từng khung, cả khi FPGA giải mã)
  - `realtime_env/host/selftest.py` (tag IP cạnh tag NIST trong log)
  - `realtime_env/host/menu.py` (key, IV hỏi một lần cho mọi chế độ khi `--mono`)
  - `realtime_env/host/run_log.py`, `realtime_env/tests/test_tagcheck.py` (Created), `test_mono.py`, `test_menu.py`
  - `realtime_env/README.md`, `realtime_env/docs/menu_redesign_plan.md`
- **Reason:** PASS/FAIL không đủ để đánh giá; người dùng cần thấy tag nào được so với tag nào. Menu demo dùng cùng key, IV cho mọi chế độ.
- **Impact Summary:**
  - Tag tham chiếu khi mã hoá do software model tính lại, nên log so phần cứng với NIST SP 800-38D qua pycryptodome.
  - Camera ghi mỗi chunk một dòng: khoảng 600 dòng/giây với H.264 ở 30 fps.
  - `--mono` lặp IV giữa các lần chạy: chỉ dùng cho demo. 351 test pytest đạt.

---

## Update Entry: 2026-11-03 (đợt 4) — Ảnh vỡ khi chạy Img qua UART 12 Mbaud, AAD trong `--mono`
- **Date:** 2026-11-03
- **Changed Files:**
  - `realtime_env/host/links.py` (`stream()`: cửa sổ trượt cho UART, phản hồi chưa đọc không quá `UART_RX_BUDGET` = 1 900 byte)
  - `realtime_env/host/framing.py` (`messages()`: tách stream sau mỗi START)
  - `realtime_env/host/menu.py` (`--mono` hỏi cả AAD ở vòng đầu, các vòng sau dùng lại)
  - `realtime_env/tests/test_send.py`, `test_mono.py`, `test_menu.py`
  - `realtime_env/README.md`, `realtime_env/INSTRUCTIONS.md`
- **Reason:** Chạy Img trên kit thỉnh thoảng hỏng giữa chừng với `expected AUTH_TAG, received UNKNOWN`. Ghi byte thô cho thấy mỗi lần hỏng mất 1–2 KB liền, thường ngay sau byte thứ 2048 của một burst, và Windows báo `CE_OVERRUN`: bộ đệm RX 2 KB của FT4232HL tràn vì host để 8,4 KB phản hồi chờ đọc mà `UART_D` không có flow control. Người dùng muốn nhập AAD một lần ở chế độ mono.
- **Impact Summary:**
  - Trên kit, ảnh 512×512 qua `uart12m`: burst 32 message lỗi 16/40 lần, `stream()` lỗi 0/60 lần, cùng 0,78 MB/s. Burst 7 message không trượt cũng hết lỗi nhưng chỉ còn 0,48 MB/s.
  - `spi40`, `spi30` và `--sim` giữ cách gửi cũ.
  - 357 test pytest đạt.

---

## Update Entry: 2026-11-03 (đợt 5) — Window ba khung cho chế độ Img
- **Date:** 2026-11-03
- **Changed Files:**
  - `realtime_env/host/image_view.py` (Created: window ảnh gốc, ảnh mã, ảnh giải mã, đúng từng pixel)
  - `realtime_env/host/cli.py` (`image` mở window sau khi đóng đường truyền, `--no-window`)
  - `realtime_env/host/console.py` (bỏ ảnh in trong terminal)
  - `realtime_env/tests/test_image_view.py` (Created), `realtime_env/README.md`
- **Reason:** Ảnh preview trong terminal mờ vì luôn bị thu về 28×28 điểm, dù `preview.png` giống hệt ảnh gốc. Người dùng muốn xem ba ảnh trong window như chế độ camera.
- **Impact Summary:**
  - Window chỉ mở khi stdout là terminal, nên pytest và pipe không bị chặn.
  - Viền kết quả nằm ngoài ảnh, không che pixel nào.
  - Bỏ ảnh 28 cột in trong terminal (`console.py`): terminal chỉ còn chữ, ảnh xem trong window. `console_<link>.png` vẫn giữ ảnh đúng kích thước.
  - Chỉ chạy test liên quan: `test_image_view.py`, `test_menu.py`, `test_mono.py`, 40 test đạt. Chưa chạy toàn bộ test theo yêu cầu.


---

## Update Entry: 2026-11-08 — Đánh giá FX2LP (CY7C68013A) làm đường truyền PC → FPGA
- **Date:** 2026-11-08
- **Changed Files:**
  - `realtime_env/docs/fx2lp_feasibility.md` (Created: báo cáo, thông số lý thuyết, nối chân J10, dự đoán, tiêu chí nghiệm thu)
  - `realtime_env/rtl/aes256/tb_engine_fifo_stream.sv` (Created: đẩy engine 1 byte/clock như slave FIFO)
  - `realtime_env/host/engine_ceiling.py` (Created: chạy testbench trên Questa, so với `gcm_model`)
  - `realtime_env/host/link_predict.py` (Created: hồi quy log `uart12m`, dự đoán FX2LP)
  - `realtime_env/tests/test_link_predict.py` (Created)
- **Reason:** Người dùng muốn biết FX2LP có thay được `uart12m`/`spi40` không, với thông số lý thuyết và dự đoán từ log thật.
- **Impact Summary:**
  - Engine đo trong RTL: 8,66 MB/s payload (18,84 MB/s tổng hai chiều), giới hạn bởi `packet_builder` 4 clock/byte, không phải USB.
  - Hồi quy 10 546 mẫu từ 92 lần chạy trên kit: `uart12m` = 3,31 ms + KB / 0,823 MB/s (R² 0,951).
  - Dự đoán FX2LP với engine hiện tại: ảnh 512×512 từ 354 ms xuống ~33 ms, camera 1280×720 q100 từ 3,1 lên 30 fps. Chưa nghiệm thu trên phần cứng.
  - Không sửa RTL hay link đang dùng.

---

## Update Entry: 2026-11-08 (đợt 2) — Bỏ `uart2m`, `spi40`; thêm `fx2` qua CY7C68013A
- **Date:** 2026-11-08
- **Changed Files:**
  - `realtime_env/rtl/common/fx2_fifo_link.sv`, `aes_fx2_wrapper.sv`, `aes_fx2.pdc`, `aes_fx2.sdc`, `build_fx2.tcl` (Created)
  - `realtime_env/rtl/aes256/aes256_fx2_top.sv`, `realtime_env/rtl/aes128/aes128_fx2_top.sv`, `realtime_env/rtl/aes256/tb_fx2_stream.sv` (Created)
  - `realtime_env/rtl/common/byte_fifo.sv`, `aes_gcm_engine.sv` (cổng `almost_full` / `rx_almost_full` cho flow control)
  - `realtime_env/rtl/aes256/tb_aes256_stream.sv`, `tb_aes256_uart_wrapper.sv`, `realtime_env/rtl/aes128/tb_aes128_uart_wrapper.sv` (chạy `aes_uart_cdc_wrapper` ở 12 Mbaud)
  - `realtime_env/rtl/common/build_12m.tcl`, `export_bitstreams.tcl`, `run_tb.do`, `build_spi.tcl`, `aes_spi.sdc`
  - `realtime_env/host/fx2_firmware.py`, `realtime_env/host/fx2_link.py`, `realtime_env/tests/test_fx2.py` (Created)
  - `realtime_env/host/links.py`, `emulator.py`, `cli.py`, `menu.py`, `rtl_sim.py`, `protocol.py`, `uart_client.py`
  - Deleted: `realtime_env/esp32_bridge/`, `host/esp_link.py`, `tests/test_esp_link.py`, `tests/test_pace.py`, `rtl/aes*/aes*_uart_wrapper.sv`, `rtl/common/build_2m.tcl`, `aes_uart.pdc`, `aes_uart.sdc`
  - `realtime_env/README.md`, `INSTRUCTIONS.md`, `requirements.txt`, `docs/protocol.md`, `docs/integration_guide.md`, `docs/fx2lp_feasibility.md`
- **Reason:** Người dùng muốn thay các đường truyền cũ bằng CY7C68013A theo đánh giá trong `fx2lp_feasibility.md`, và bỏ `uart2m`, `spi40`.
- **Impact Summary:**
  - `--link` còn `uart12m` (mặc định), `fx2`, `spi30`. Lệnh `wifi-test`, cờ `--paced`, `--esp-host` đã bỏ; thêm `--fx2-id`.
  - `fx2`: slave FIFO 8-bit đồng bộ, FPGA cấp IFCLK 25 MHz = clk/2, một miền clock. Firmware 8051 dịch sẵn trong Python, nạp vào RAM qua `0xA0` mỗi lần mở; PA7 báo ready và giữ engine ở reset khi 8051 đang nạp.
  - RTL `fx2` với mô hình CY7C68013A: AES-256 2 KB và 24 KB, AES-128 5 KB khớp model, không vi phạm giao thức; ảnh 64×64 mất 2,262 ms (5,43 MB/s payload), so với 3,89 ms của `spi30` và 13,52 ms của `uart12m`.
  - Testbench UART tự kiểm tra nay chạy đường `uart12m` thật: AES-256 32/32, AES-128 17/17.
  - Libero 2026.1, post-layout, ba corner, `build_fx2.tcl`: cả hai root `fx2` đạt timing, độ phủ constraint 100%.
    - `aes256_fx2_top`: 33 415 4LUT, 8 734 DFF, 1 LSRAM; setup `clk` +8,454 ns, I/O ra +1,254 ns, I/O vào +16,131 ns, hold +0,021 ns.
    - `aes128_fx2_top`: 26 515 4LUT, 7 190 DFF; setup +9,429 ns, I/O ra +1,262 ns, hold +0,061 ns.
    - Trước khi build, project đã bỏ link tới bốn file đã xoá của `uart2m`.
  - `export_bitstreams.tcl` đã ghi `aes256_fx2_top.job` (digest fabric `445033f5…`) và `aes128_fx2_top.job`. Timing sau export không đổi. Lần đầu export lỗi vì thư mục `bitstreams` mang thuộc tính read-only của Windows; đã gỡ bằng `attrib -R`.
  - Chưa nối FX2LP thật. Hằng số `pyusb`, alternate setting mặc định của FX2LP lấy theo TRM, chưa thử trên chip.
  - Các file không có trong git trong `esp32_bridge/` (`src/secrets.h`, `.pio/`, `sdkconfig.esp32_bridge`) vẫn còn trên đĩa; `.gitignore` giữ nguyên để `secrets.h` không bị commit.

---

## Update Entry: 2026-11-30 — Thêm `ft245`, `ft245a`: FT232H ở chế độ FIFO kiểu FT245
- **Date:** 2026-11-30
- **Changed Files:**
  - `realtime_env/rtl/common/ft245_sync_link.sv`, `ft245_async_link.sv`, `aes_ft245_wrapper.sv`, `aes_ft245.pdc`, `aes_ft245.sdc`, `aes_ft245_async.sdc`, `build_ft245.tcl` (Created)
  - `realtime_env/rtl/aes256/aes256_ft245_top.sv`, `realtime_env/rtl/aes128/aes128_ft245_top.sv`, `realtime_env/rtl/aes256/tb_ft245_stream.sv` (Created)
  - `realtime_env/host/ft245_link.py`, `realtime_env/tests/test_ft245.py`, `realtime_env/docs/ft232h_interfaces.md` (Created)
  - `realtime_env/host/links.py`, `emulator.py`, `cli.py`, `menu.py`, `rtl_sim.py`, `realtime_env/tests/test_cli.py`
- **Reason:** Người dùng đã mua module FT232H để tăng băng thông PC ↔ FPGA và muốn wrapper cho các chuẩn giao tiếp của nó.
- **Impact Summary:**
  - FT232H có UART, FT245 FIFO bất đồng bộ và đồng bộ, MPSSE (SPI, I2C, JTAG), FT1248, bit-bang. `spi30` đã dùng MPSSE; hai chế độ FIFO nay có wrapper riêng. Chi tiết, nối dây J10 và cài EEPROM trong `docs/ft232h_interfaces.md`.
  - `ft245`: FIFO đồng bộ, link và engine chạy trên CLKOUT 60 MHz. `ft245a`: FIFO bất đồng bộ trên clk 50 MHz, không có clock nào phải đạt timing I/O.
  - RTL với mô hình FT232H, ảnh 64×64 AES-256: `ft245` 1,239 ms (21,6 MB/s tổng hai chiều), `ft245a` 4,067 ms, so với 2,262 ms của `fx2`. Mọi lần chạy khớp `gcm_model`, không vi phạm giao thức.
  - `selftest --sim rtl` AES-128 3/3 PASS và `--sim emu` AES-256 4/4 PASS trên cả hai link.
  - Chưa nối FT232H thật. Timing 60 MHz của `ft245` chưa qua Libero ở commit này.

---

## Update Entry: 2026-11-30 (đợt 2) — Bitstream `ft245`, `ft245a` qua Libero
- **Date:** 2026-11-30
- **Changed Files:**
  - `realtime_env/rtl/common/ft245_sync_link.sv`, `aes_ft245.sdc`, `aes_ft245.pdc`, `build_ft245.tcl`
  - `realtime_env/rtl/common/aes_ft245_async.pdc` (Created)
  - `realtime_env/rtl/aes256/tb_ft245_stream.sv`, `realtime_env/docs/ft232h_interfaces.md`
- **Reason:** Người dùng cần file nạp cho AES-128 và AES-256 qua FT232H.
- **Impact Summary:**
  - Lần build đầu: hai root async dừng ở Place & Route vì synthesis bỏ `ft_clkout` không dùng; `aes_ft245_async.pdc` là PDC không có chân này. Hai root sync vi phạm setup ở đường ra `ft_data` (tới −1,12 ns): CLKOUT từ E12 vào fabric mất ~2,85 ns.
  - `ft245_sync_link`: dữ liệu lên bus trước WR# một clock và chỉ đổi ở cạnh để WR# cao. SDC cho `ft_data` multicycle 2. Vẫn 2 clock mỗi byte; testbench kiểm tra dữ liệu giữ đủ 2 clock (bản cũ bị bắt lỗi).
  - Sau đó còn vi phạm hold ở đường vào (tới −0,26 ns). Hai root sync bật Repair Minimum Delay, là tuỳ chọn theo từng Design Root.
  - Libero 2026.1, post-layout, ba corner: cả 4 root đạt setup và hold. Tài nguyên: `aes256_ft245_top` 35 564 4LUT / 8 802 DFF, `aes128_ft245_top` 28 103 / 7 258, `aes256_ft245_async_top` 33 398 / 8 732, `aes128_ft245_async_top` 26 536 / 7 188.
  - `export_bitstreams.tcl` đã ghi bốn job vào `AES-GCM-Libero/bitstreams/`. Mô phỏng RTL không đổi: ảnh 64×64 AES-256 1,239 ms (`ft245`) và 4,067 ms (`ft245a`); selftest RTL AES-256 4/4, AES-128 3/3 PASS.
  - Chưa nạp lên kit.

---

## Update Entry: 2026-12-18 — Sao lưu cách chạy SD 1-bit vào `realtime_env/kit`
- **Date:** 2026-12-18
- **Changed Files:**
  - `realtime_env/kit/README.md`, `realtime_env/kit/kit_handoff.md` (Created)
  - `realtime_env/kit/sd1bit/` (Created): script build/nạp HSS, `hss/hss_1bit.patch`, `hss/hss.config`, `hss_1bit_envm.job`, `hss-envm-wrapper.mpfs-disco-kit.hex`, `uboot_1bit_gpt.bin`, script YMODEM/TFTP/kiểm thử Linux
  - `realtime_env/kit/phy_diag/` (Created): RTL, ràng buộc, script chẩn đoán PHY VSC8221
  - `.gitignore`
- **Reason:** Các file chỉ nằm trong thư mục scratch của một agent khác; mất thư mục đó là mất cách khôi phục kit.
- **Impact Summary:**
  - Discovery Kit REV 2 hở mạch DAT2 tại `J17` pin 1, nên HSS, U-Boot và Linux chạy SD 1-bit 25 MHz. README ghi cách nạp lại `hss_1bit_envm.job`, ghi lại thẻ SD (YMODEM U-Boot + TFTP `gzwrite`) và build lại HSS từ tag `v2025.03` (`9c723d0`) cộng patch.
  - Quy tắc: không nạp `discovery_reference*.job` hay job có HSS gốc vào ENVM; design mới chỉ export FABRIC + SNVM.
  - `disco_1bit.wic.gz` (177 MiB) và `phy_diag_top.job` chỉ giữ trên máy, `.gitignore` vẫn chặn. Bản clone HSS, reference design, `fpexpress/` và log đã chuyển sang `C:\Users\long5\Documents\TKVM\kit_backup\2026-12-18\`.
  - Không đổi RTL hay host. Kit không bị nạp lại trong đợt này.
