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

---

## Update Entry: 2026-12-18 — Link soc/socsw: menu chạy IP trên SoC qua LAN, golden model RISC-V
- **Date:** 2026-12-18
- **Changed Files:**
  - `realtime_env/rtl/soc/*` (Created): `aes_gcm_soc_wrapper.sv`, `axi4_aes_window.sv`, `tb_soc.sv`, `tb_soc_vectors.svh`, `build_soc_trial.tcl`
  - `realtime_env/kit/soc_server/` (Created): `soc_server.py`, `aes_ip.c`, `README.md`
  - `realtime_env/host/soc_link.py` (Created), `host/links.py`, `host/cli.py`, `host/menu.py`
  - `realtime_env/tests/test_soc_server.py` (Created), `tests/test_cli.py`
  - `realtime_env/README.md`, `realtime_env/INSTRUCTIONS.md`
- **Reason:** Chạy raw text qua IP trên kit bằng menu có sẵn, có LED cho thấy IP đang chạy, và có golden model phần mềm trên RISC-V để đối chiếu khi có và không có IP.
- **Impact Summary:**
  - Hai link mới `soc` (cổng 5000, IP ở `0x6002_0000`) và `socsw` (cổng 5001, OpenSSL trên 1 lõi U54), menu 6 và 7 khi `--advanced`. Cùng gói tin như mọi link khác; `kit/soc_server` chuyển gói tin thành truy cập thanh ghi.
  - Cửa sổ AXI giữ hai nửa block qua các transaction (U54 ghi từng beat 64-bit); testbench Verilator trên cloud chạy cả burst và beat đơn, errs=0. Wrapper xuất `led[3:0]`.
  - Libero, bản có LED, 125 MHz: đạt timing, slack +1,318 ns (~149,7 MHz). `openssl speed` trên 1 U54 làm mốc ~5,8 MB/s.
  - Trên kit (nạp `aes_soc_led_fabric.job` bằng FPExpress, chỉ “FPGA Array and sNVM”, eNVM không đụng): STATUS `0x00200004`, CTRL `0x00000010` lúc khởi động.
  - Raw 64 KB (276 chunk, 552 lệnh mã hoá + giải mã): `soc` mã hoá 114,8–130,9 ms (0,51–0,58 MB/s phía PC), giải mã 152,5 ms, 276/276 tag khớp model và PASS; server báo IP 85,8–95,7 ms, 1,38–1,54 MB/s. `socsw` 203–205 ms (0,32–0,33 MB/s phía PC), 276/276 PASS; OpenSSL 237,8 ms, 0,56 MB/s. Phần lớn thời gian là mạng, Python và chunk 240 B, chưa phải giới hạn của IP.
  - Selftest AES-128 3/3 PASS trên `soc` và `socsw`, AES-256 4/4 PASS trên `socsw` (IP chỉ AES-128). Tamper chunk 2 trên `soc`: IP trả FAIL và không xuất plaintext, 275/276 PASS.
  - pytest `test_cli`, `test_menu`, `test_soc_server`: 87 pass, 2 skip (Windows không có libcrypto).

---

## Update Entry: 2026-12-18 (đợt 2) — Benchmark công bằng IP và RISC-V trên kit
- **Date:** 2026-12-18
- **Changed Files:**
  - `realtime_env/kit/soc_server/gcm_bench.c` (Created)
  - `realtime_env/kit/soc_server/aes_ip.c`, `realtime_env/kit/soc_server/README.md`
- **Reason:** Số MB/s của `soc`/`socsw` qua menu chủ yếu là thời gian của Python và mạng; người dùng cần so sánh công bằng giữa phần mềm (1 và 4 lõi) và IP.
- **Impact Summary:**
  - `aes_ip.c` vừa ghi vừa đọc FIFO ra, giữ tối đa 16 block chưa đọc, nên một message dài bao nhiêu cũng được. Menu vẫn 15 block/message theo protocol. Raw 64 KB qua `soc` sau khi đổi: 276/276 tag khớp model, PASS.
  - `gcm_bench` trên kit, mọi kích thước IP = OpenSSL. 240 B: 1 lõi 3,98 MB/s, 4 lõi 15,67 MB/s, IP 20,26 MB/s. 16 KB: 5,72 / 22,86 / 29,94 MB/s. Bảng đầy đủ ở `kit/soc_server/README.md`.

---

## Update Entry: 2026-12-18 (đợt 3) — Key/IV từ TRNG của kit; thử PDMA
- **Date:** 2026-12-18
- **Changed Files:**
  - `realtime_env/kit/soc_server/soc_server.py`, `kit/soc_server/README.md`
  - `realtime_env/host/soc_link.py`, `host/cli.py`, `host/menu.py`
  - `realtime_env/tests/test_soc_server.py`
- **Reason:** Người dùng muốn tận dụng tài nguyên có sẵn của kit trước khi sửa RTL, kể cả khối crypto cứng.
- **Impact Summary:**
  - `soc_server` thêm cổng 5002 trả byte từ `/dev/hwrng` (TRNG của System Controller). Với `soc`/`socsw` (không `--sim`), key và IV luôn lấy từ TRNG, 28 byte trong một lần đọc; `--key`/`--iv` bị từ chối, menu chỉ hỏi AAD, raw `--op decrypt` bị từ chối. Các link khác vẫn bắt buộc `--key`/`--iv` (lỗi khi thiếu, exit 1 thay vì 2 của argparse).
  - Chip là PA5SOC095T (không có "S"): không có User Crypto Processor; node `crypto@22000000` disabled.
  - PDMA qua `dma-proxy`: 38–58 µs mỗi lần chuyển, chậm hơn PIO với cửa sổ 256 B. PDMA ghi vào `0x6002_0700` làm kit treo, đã cold reset bằng job cũ (FABRIC + SNVM). File thử không giữ trong repo.
  - pytest toàn bộ `tests/`: 552 pass, 5 skip; thêm test TRNG (từ chối `--key` trên `socsw`) và test menu không hỏi key/IV với `soc`.

---

## Update Entry: 2026-12-18 (đợt 4) — TRNG mono: key giữ cả phiên, IV mới mỗi lần
- **Date:** 2026-12-18
- **Changed Files:**
  - `realtime_env/host/menu.py`, `host/cli.py`
  - `realtime_env/kit/soc_server/aes_ip.c`, `kit/soc_server/README.md`, `README.md`
  - `realtime_env/tests/test_menu.py`, `tests/test_soc_server.py`
- **Reason:** Người dùng muốn menu mono trên `soc`/`socsw` giữ một key TRNG cả phiên để tận dụng key reuse của IP, IV vẫn mới mỗi lần, và log ghi rõ mọi thứ lấy từ TRNG.
- **Impact Summary:**
  - Menu mono: vòng đầu đọc 16 B key từ TRNG, truyền cho `main.py` bằng tham số ẩn `--trng-key`/`--trng-key-note`; mỗi lần chạy chỉ đọc 12 B IV. `--no-mono`: key và IV mới mỗi lần như trước. Không truyền `--mono` cho hai link này để ảnh nhiều tấm trong một lần chạy không quay lại cùng IV.
  - Log có dòng `trng`: số byte, thời điểm, thời gian đọc (~1,35 s), KEY hex và nguồn (vòng đọc, giữ cho các vòng sau), IV hex.
  - `aes_ip.c` chỉ ghi KEY khi key đổi: IP giữ round key khi chỉ ghi IV (Questa: cùng key nhiều tin nhắn, errs=0). Trước đó mỗi tin nhắn đều ghi lại KEY và IP expand lại key.
  - pytest toàn bộ: 555 pass, 5 skip. Trên kit: menu mono link 6, 7, 6, mỗi phiên 3 vòng raw 64 KB: key giữ, IV đổi, 9/9 lần 276/276 PASS.

---

## Update Entry: 2026-12-18 (đợt 5) — Tin GCM lớn trên LAN (soc, socsw)
- **Date:** 2026-12-18
- **Changed Files:**
  - `realtime_env/host/protocol.py`, `host/framing.py`, `host/gcm_model.py`, `host/links.py`, `host/soc_link.py`, `host/cli.py`
  - `realtime_env/kit/soc_server/soc_server.py`, `kit/soc_server/README.md`, `README.md`
  - `realtime_env/tests/test_lan_messages.py` (Created)
- **Reason:** Người dùng chọn tăng cỡ tin cho link LAN để demo thấy tốc độ thật của IP; ở 240 B/tin phần lớn thời gian là Python trên kit.
- **Impact Summary:**
  - Chỉ với `soc`/`socsw`: một tin GCM trải trên nhiều gói `LOAD_PLAINTEXT` (mỗi gói ≤240 B, định dạng gói không đổi), kit trả nhiều `CIPHERTEXT` rồi `AUTH_TAG`. Mặc định 16 KB/tin (`--chunk-blocks 1024`), tối đa 64 KB; server từ chối tin lớn hơn bằng `ERR_LEN`.
  - Link FPGA giữ nguyên từng byte: `build_tx` vẫn giới hạn 15 block nếu không phải LAN; test so sha256 của luồng tx/rx/giải mã/tamper với bản HEAD `b5112de`.
  - `read_reply` nhận nhiều `CIPHERTEXT` liền nhau; `flip_ciphertext` đếm chunk theo `AUTH_TAG`; TCP giới hạn 1 MB reply chưa đọc, socket PC 4 MB, để không kẹt khi cả hai phía cùng gửi.
  - Kit, 1 MB raw, tin 16 KB: IP 19,9 MB/s (trước 1,53), OpenSSL 1 lõi 4,88 MB/s (trước 0,61); phía PC 1,95 và 1,49 MB/s (trước 0,59 và 0,38). Bảng 240 B/4/16/64 KB trong `kit/soc_server/README.md`.
  - pytest toàn bộ: 563 pass, 5 skip. Selftest 3/3 cả hai link, tamper bị từ chối, mono giữ key.

---

## Update Entry: 2026-12-18 (đợt 6) — Cửa sổ AXI4 cho DMA (RTL mới, build thử)
- **Date:** 2026-12-18
- **Changed Files:**
  - `realtime_env/rtl/soc/axi4_aes_window_dma.sv`, `aes_gcm_soc_wrapper_dma.sv`, `tb_soc_dma.sv`, `build_soc_dma.tcl` (Created)
  - `realtime_env/kit/soc_server/README.md`
- **Reason:** Chuẩn bị cho DMA: cửa sổ cũ 4 KB nhận tối đa 16 block mỗi lần và TLAST theo địa chỉ, nên một DMA không chuyển được cả tin.
- **Impact Summary:**
  - Cửa sổ 1 MB ở `0x6010_0000`, beat/burst bất kỳ, đọc chờ dữ liệu, TLAST từ AAD_BLOCKS/PT_BLOCKS, timeout → SLVERR. Bản đồ thanh ghi trong `kit/soc_server/README.md`. RTL cũ của nhóm và IP không đổi.
  - Questa `tb_soc_dma`: DONE errs=0. Questa thêm (ngoài repo): giữ key qua nhiều tin chỉ ghi IV, errs=0.
  - Libero: 125 MHz đạt, setup +1,298 ns (Fmax ≈ 149 MHz), hold +0,068 ns, 4LUT 51,2%; irq vào `MSS_INT_F2M[11]`. Job FABRIC + sNVM đã export, chưa nạp.

---

## Update Entry: 2026-12-18 (đợt 7) — Nạp bitstream DMA; IP qua cửa sổ mới; thử PDMA
- **Date:** 2026-12-18
- **Changed Files:**
  - `realtime_env/kit/soc_server/aes_ip_dma.c`, `kit/soc_server/pdma_ip.c` (Created)
  - `realtime_env/kit/soc_server/aes_ip.c`, `soc_server.py`, `gcm_bench.c`, `README.md`; `realtime_env/README.md`
- **Reason:** Người dùng chọn nạp bitstream DMA lên kit, chuyển code C sang cửa sổ mới và thử PDMA.
- **Impact Summary:**
  - Kit chạy `aes_soc_dma_fabric.job` (FABRIC + sNVM, PROGRAM PASSED). `soc_server` mặc định `--window dma` (`aes_ip_dma.c`, `0x6010_0000`); `--window led` cho bản cũ. Cách quay lại bản LED ghi trong `kit/soc_server/README.md`.
  - Qua host: selftest 3/3 trên `soc`/`socsw`, raw 1 MB tin 16 KB 64/64 PASS, tamper bị từ chối, mono giữ key. `gcm_bench` có cột %CPU; cửa sổ mới bằng CPU 27,87 MB/s ở 16 KB, CPU 100%, IP = OpenSSL.
  - SLVERR khi đọc vùng ra rỗng: CPU nhận 0, không SIGBUS; driver kiểm `ERRORS`.
  - PDMA (`pdma_ip.c`, 2 kênh song song): Linux treo cứng ngay tin 1 block, 2 lần; đã cold reset bằng nạp lại job. Lần trước với cửa sổ cũ cũng vậy, nên nghi đường PDMA → FIC0 hoặc driver `dma-proxy`, không phải cửa sổ. Dừng thử PDMA.
  - pytest toàn bộ: 563 pass, 5 skip.
  - Tách lỗi PDMA: thêm `kit/soc_server/pdma_lsram.c` (PDMA DDR ↔ LSRAM fabric `0x6000_0000`). CPU và PDMA đọc/ghi LSRAM đều chạy đúng, không treo (16 B, 256 B, 4 KB cả hai chiều, 50–110 µs mỗi transfer). Lỗi treo PDMA nằm ở cửa sổ AES (nghi burst AXI), không ở đường PDMA → FIC0.
  - PDMA vào cửa sổ AES từng chiều (`kit/soc_server/pdma_step.c`): PDMA ghi vùng vào chạy đúng (TC2 khớp, ERRORS=0); PDMA đọc vùng ra và ghi lặp vùng thanh ghi gây lỗi bus, và driver `sf-pdma` panic ở `sf_pdma_errbh_tasklet` (NULL 0xa0). Kit đã nạp lại job 2 lần, chạy bình thường.
  - PDMA đọc vùng ra theo bội 64 B (16 B vẫn lấy 4 block khỏi FIFO; 64/128 B lấy đúng 4/8 block). Đây là nguyên nhân SLVERR ở T3: phần đọc dư chờ dữ liệu không có.

---

## Update Entry: 2026-12-18 (đợt 8) — Cửa sổ DMA bản sửa cho PDMA (aes_soc_dma2, chưa nạp)
- **Date:** 2026-12-18
- **Changed Files:** `realtime_env/rtl/soc/axi4_aes_window_dma.sv`, `tb_soc_dma.sv`, `build_soc_dma.tcl` (tham số `JOB`); `realtime_env/kit/soc_server/pdma_ip.c`, `README.md`
- **Reason:** PDMA đọc theo bội 64 B và driver `sf-pdma` panic khi gặp lỗi bus; cửa sổ cũ trả SLVERR và kết thúc burst vùng thanh ghi sớm.
- **Impact Summary:** Cửa sổ luôn trả OKAY (lỗi vào ERRORS), đọc dư trả 0 ngay, burst vùng thanh ghi đúng, thêm thanh ghi debug AXI. Questa DONE errs=0. Build `aes_soc_dma2`: timing đạt (setup +1,261 ns, hold +0,033 ns), 4LUT 51,36%. Job FABRIC+sNVM `aes_soc_dma2_fabric.job` đã export, chưa nạp, chờ người dùng đồng ý.
  - Đã nạp `aes_soc_dma2`: đường CPU PASS (selftest, raw 1 MB, tamper, mono). PDMA 1 block (TC2) và tin 16/64 B đúng, không panic (~340 µs/tin, CPU ~91%). Tin 16 KB: dma-proxy timeout, IP kẹt, phải nạp lại job; nghi `FIC0_INITIATOR` ở shared-access mode làm lệnh đọc chờ chặn lệnh ghi.

## Update Entry: 2026-12-18 (đợt 9) — DMA trong fabric (aes_soc_fdma, chưa nạp)
- **Date:** 2026-12-18
- **Changed Files:** mới `realtime_env/rtl/soc/aes_dma_engine.sv`, `aes_gcm_soc_wrapper_fdma.sv`, `tb_soc_fdma.sv`, `build_soc_fdma.tcl`; sửa `axi4_aes_window_dma.sv` (DMA_SRC 0x810/0x814, DMA_DST 0x818/0x81C, DMA_CTRL 0x820), `aes_gcm_soc_wrapper_dma.sv` (buộc các cổng mới), `build_soc_dma.tcl` (tham số tuỳ chọn `CROSSBAR`, mặc định như cũ); `realtime_env/kit/soc_server/README.md`. Bản cũ: `C:\Users\long5\Documents\TKVM\backup_2026-12-18_window_dma2`.
- **Reason:** PDMA qua `dma-proxy` kẹt ở tin 16 KB và vẫn giữ CPU ~90%; Long chọn DMA trong fabric để giải phóng CPU. Bỏ build thử crossbar (`aes_soc_dma3`, dừng giữa chừng).
- **Impact Summary:** Engine AXI4 master đọc tin từ DDR, ghi kết quả về DDR, là master duy nhất của DMA_INITIATOR (thay CoreAXI4DMAController). Questa `tb_soc_fdma` và `tb_soc_dma` đều `DONE errs=0`.
  - Build `aes_soc_fdma`: 125 MHz đạt, setup worst +0,040 ns (engine FIFO vào → GHASH), hold +0,041 ns; 4LUT 49,36%, DFF 17,75%; engine 813 LUT / 407 DFF / 23 uSRAM. Job `aes_soc_fdma_fabric.job` (FABRIC + sNVM). Chưa nạp.  - Đã nạp `aes_soc_fdma` (PROGRAM PASSED, không panic). Mới `kit/soc_server/aes_ip_fdma.c`, `fdma_test.c`; `soc_server.py --window fdma`. `fdma_test` 16 B → 16 MiB đúng so OpenSSL (mã hoá, giải mã, tamper bị từ chối); engine ~320 MB/s, nhưng chép vào/ra DDR không cache chiếm ~85% thời gian. `gcm_bench`: 62,3 MB/s ở 16 KB, 43,0 MB/s ở 1 MB (đường CPU 27,9 / 23,5; OpenSSL 4 lõi 22,9 / 22,1); CPU vẫn ~100% (89% với `FDMA_WAIT=sleep` ở 1 MB). Menu link 6 với fdma: selftest 3/3, raw 1 MB 64/64, tamper bị từ chối, mono PASS, engine 30,2 MB/s (CPU 19,1). pytest 563 passed.

## Update Entry: 2026-12-19 (đợt 10) — Kiểm tra độ ổn định và an toàn của DMA fabric
- **Date:** 2026-12-19
- **Changed Files:** mới `realtime_env/kit/soc_server/fdma_soak.c`, `aes_ip_fdma_hardening.diff` (đề xuất, chưa áp dụng); `kit/soc_server/README.md`.
- **Reason:** Long yêu cầu kiểm kỹ để chắc DMA fabric ổn định và an toàn.
- **Impact Summary:** Soak 45 phút có tải nặng: 16 665 tin, 11,1 GB, 0 lỗi, không lỗi kernel. Timing đã ký không vi phạm, một miền clock. Phát hiện: hai tiến trình dùng IP cùng lúc, hoặc gọi khi engine còn chạy dở, cho bản mã sai mà mã trả về 0; engine khởi động khi IP chưa cấu hình thì kẹt. Đề xuất (flock + pid nạp key, chờ/đẩy engine, kiểm độ dài) đã thử ở thư mục riêng: 0 lỗi khi chạy song song.
  - Đã áp dụng bản sửa vào `kit/soc_server/aes_ip_fdma.c` (repo và kit), thêm xoá vùng vào/ra của buffer sau mỗi tin. Kiểm lại: selftest 3/3 cả hai link, raw 1 MB 64/64, tamper bị từ chối, soak 10 phút 0 lỗi, hai tiến trình cùng lúc 0 lỗi. Tốc độ: 16 KB −17% (51,6 MB/s), 1 MB −5% (39,9 MB/s). Bản cũ: `C:\Users\long5\Documents\TKVM\backup_2026-12-19_aes_ip_fdma`.

## Update Entry: 2026-12-19 (đợt 11) — Engine DMA có bit huỷ và chặn địa chỉ (aes_soc_fdma2, chưa nạp)
- **Date:** 2026-12-19
- **Changed Files:** `realtime_env/rtl/soc/aes_dma_engine.sv` (tham số `BUF_LO`/`BUF_HI`, cổng `cancel`), `axi4_aes_window_dma.sv` (`DMA_CTRL` bit 1 = huỷ), `aes_gcm_soc_wrapper_fdma.sv`, `aes_gcm_soc_wrapper_dma.sv`, `tb_soc_fdma.sv` (2 ca mới); `realtime_env/kit/soc_server/aes_ip_fdma.c` (timeout → huỷ, dự phòng bitstream cũ), `README.md`. Bản RTL trước: `C:\Users\long5\Documents\TKVM\backup_2026-12-19_fdma_rtl_v1`.
- **Reason:** Long chọn thêm vào RTL để engine an toàn ngay cả khi phần mềm sai.
- **Impact Summary:** Engine từ chối mọi tin ra ngoài `0xC800_0000–0xC9FF_FFFF` (không truy cập bus) và huỷ được khi kẹt. Questa `tb_soc_fdma`, `tb_soc_dma` errs=0. Build `aes_soc_fdma2` đạt 125 MHz (setup +0,061, hold +0,062 ns), engine 1 065 LUT. Chưa nạp; `aes_ip_fdma.c` mới đã thử trên bitstream hiện tại ở thư mục riêng (engine kẹt tự gỡ 4/4, soak 90 s 0 lỗi), chưa đưa vào `/root/soc_server`.
  - Đã nạp `aes_soc_fdma2` (Long duyệt; PROGRAM PASSED) và đưa `aes_ip_fdma.c` mới vào kit. Kiểm phần cứng: chặn 5/5 địa chỉ sai, không truy cập bus, DDR đích không đổi; huỷ engine kẹt và huỷ giữa tin 16 MiB đều về `110`, tin sau đúng; selftest 3/3 cả hai link, raw 1 MB đúng, tamper bị từ chối, 2 tiến trình 0 lỗi, soak 15 phút có tải 5 284 tin / 3,6 GB 0 lỗi. Engine 1 MB 39,7 MB/s, 16 KB 51,6 MB/s (như trước). Bitstream dự phòng `aes_soc_fdma_fabric.job` không đổi.

## Update Entry: 2026-12-19 (đợt 12) — Đo chỗ nghẽn và sửa nhanh (không đổi RTL)
- **Date:** 2026-12-19
- **Changed Files:** `realtime_env/kit/soc_server/soc_server.py` (bỏ bản sao Python ở đường bulk; đọc TRNG không đệm), `aes_ip_fdma.c` (chỉ xoá bản rõ; soft-reset IP sau tin lỗi/huỷ; vòng chờ nhường lõi; ghi chú đầu file), `README.md` (bitstream hiện tại, giới hạn 16 MiB, mục chỗ nghẽn). Bản trước: `C:\Users\long5\Documents\TKVM\backup_2026-12-19_speedfix`, trên kit `*.before_speedfix`.
- **Reason:** Long yêu cầu rà lại và sửa luôn các chỗ nghẽn sửa nhanh được.
- **Impact Summary:** Nghẽn ở các lần CPU chép, không ở engine. TRNG 1,37 s → 34–47 ms (đọc có đệm 8 KB), menu raw 1 MB 2,7 s → 1,27 s; truyền 1 MB 12,3 → 14,0 MB/s; Python phía kit 75,7 → 40,9 ms/MB; `gcm_bench_fdma` 16 KB 51,6 → 54,4 MB/s, 1 MB 39,7 → 41,8 MB/s. Kiểm: pytest, selftest 3/3 cả hai link, raw 1 MB đúng, tamper bị từ chối, soak 5 phút cùng 6 lượt menu song song 0 lỗi, huỷ không soft-reset tay nay tự gỡ ngay. Phát hiện: `udmabuf-ddr-c0`, `-nc0`, `-nc-wcb0` là cùng một vùng DDR.
  - Dừng lúc 19/12 03:00 (Long đi ngủ). Đã xong và đã kiểm trên kit: mọi mục ở trên. Chưa làm: zero-copy, buffer có cache (cần RTL). Cuối cùng kit không còn liên lạc qua LAN (No route to host, có lẽ đã tắt), nên chưa chạy lại selftest sau khi soc_server của tôi bị ngắt. Lần sau bật kit: đặt IP `end0` trên COM27, chạy `python3 -u soc_server.py --window fdma` trong `/root/soc_server` (file mới đã ở đó; bản cũ `*.before_speedfix`). pytest `tests/`: 600 passed, 1 failed (`test_menu.py::test_demo_testcase_files_resolve_from_app_root_and_run_on_sim`, file không do đợt này sửa).


## Update Entry: 2026-12-19 (đợt 13) — Dọn các thư mục build/sao lưu khỏi TKVM
- **Date:** 2026-12-19
- **Changed Files:** `realtime_env/rtl/soc/build_soc_dma.tcl`, `build_soc_fdma.tcl` (job ghi vào `AES-GCM-Libero/bitstreams/`), `build_soc_trial.tcl` (ghi chú thư mục build); `realtime_env/kit/soc_server/README.md`, `realtime_env/kit/README.md` (đường dẫn mới).
- **Reason:** Long yêu cầu bỏ các thư mục Claude tạo trong `C:\Users\long5\Documents\TKVM` và xếp vào workspace (duyệt bảng "Dọn theo bảng").
- **Impact Summary:** Đã chép rồi so SHA-256 từng file (2 456 file, 88 MB), sau đó xoá 13 thư mục trong TKVM (≈3 GB, gồm dự án Libero `aes_soc_dma/dma2/dma3/fdma/fdma2/led`, `try1`). Vị trí mới, tất cả bị `.gitignore` bỏ qua:
  - Job + digest `aes_soc_fdma2_fabric` (đang chạy trên kit), `aes_soc_fdma_fabric` (dự phòng), `aes_soc_led_fabric`: `AES-GCM-Libero/bitstreams/`.
  - Báo cáo timing/tài nguyên và log build của ba bản đó: `AES-GCM-Libero/soc/reports/<tên>/`.
  - Dự án sạch, thiết kế tham chiếu, báo cáo đánh giá (`aes_soc_trial`): `AES-GCM-Libero/soc/MPFS_DISCOVERY_clean`, `soc/ref`, `soc/reports/trial`.
  - Các bản sao lưu `backup_*` và `kit_backup` (clone HSS, reference design, `fpexpress/` cũ): `realtime_env/backups/`. Từ nay sao lưu đặt ở đây.
  - Build mới: tạo dự án sạch trong `AES-GCM-Libero/soc/build/<tên>/` bằng `soc/ref/MPFS_DISCOVERY_KIT_REFERENCE_DESIGN.tcl`, rồi chạy `build_soc_*.tcl`. Bản `MPFS_DISCOVERY_clean` chép sang chứa đường dẫn tuyệt đối cũ, Libero có thể đòi chuyển vị trí. Không còn job `aes_soc_dma*` (đã bỏ hướng PDMA; `aes_soc_fdma2` chạy được cả `--window dma`).

## Update Entry: 2026-12-19 (đợt 14) — Zero-copy trong soc_server
- **Date:** 2026-12-19
- **Changed Files:**
  - `realtime_env/kit/soc_server/aes_ip_fdma.c`: `aes_ip_begin`/`aes_ip_end`/`aes_ip_run_in_place`; `aes_ip_run` dùng chung.
  - `soc_server.py`: `IpEngine.run_in_place`, `Session.answer_bulk_in_place`, `--zero-copy on|off`, timeout socket 5 s khi giữ lock.
  - `README.md`; `realtime_env/tests/test_soc_server.py`: mọi test bulk chạy cả đường copy và zero-copy.
  - Bản trước: `realtime_env/backups/2026-12-19_zerocopy/`, trên kit `*.before_zerocopy`.
- **Reason:** Long: "chỉ thực hiện và đo kiểm mục 1" (zero-copy).
- **Impact Summary:** Đúng và an toàn:
  - pytest;
  - selftest 3/3 ×2;
  - raw 1 MB và 64 MB đúng;
  - bản mã giống hệt model;
  - tag sai không gửi bản rõ;
  - soak 300 s song song menu: 0 lỗi, 47/47 tamper bị từ chối.

  Tốc độ gần như không đổi: 64 MB 14,1 MB/s (on) so với 13,0–13,9 MB/s (off); 1 MB vẫn 1,3 s. Phần đắt là đọc bộ nhớ không cache (gửi từ buffer 36 ms/MB), đổi chỗ chứ không mất đi. Các tin cũng chạy tuần tự LAN → kit → LAN. Hướng tiếp theo, chưa làm: đọc qua view có cache + invalidate, hoặc pipeline 2 tin.

## Update Entry: 2026-12-19 (đợt 15) — Zero-copy về mặc định off
- **Date:** 2026-12-19
- **Changed Files:** `realtime_env/kit/soc_server/soc_server.py` (`--zero-copy` mặc định `off`, vẫn bật tay được), `README.md`. Trên kit, bản trước là `soc_server.py.before_zcoff`.
- **Reason:** Long chọn "Về mặc định off". Zero-copy không nhanh hơn (≈14 MB/s cả hai đường) và giữ lock IP trong lúc gửi/nhận qua mạng; đường chép đã qua các lần soak dài.
- **Impact Summary:** Trên kit, soc_server `--window fdma` chạy đường chép (log không còn dòng `zero-copy ms`). selftest 3/3 cả link 6/7; raw 1 MB 16/16 PASS, 1,24–1,32 s, truyền 10,4–14,1 MB/s; pytest `test_soc_server.py` 13 passed.

## Update Entry: 2026-12-19 (đợt 16) — Đối chiếu bản có DMA (aes_soc_fdma2) và chưa có DMA (aes_soc_led)
- **Date:** 2026-12-19
- **Changed Files:** mới `realtime_env/kit/soc_server/lat_bench.c` (p50/p95/p99, MB/s, CPU từng tin); `race_server.c` (bản `-DRACE_LED` dùng `aes_ip.c`; binary fdma build ra vẫn y hệt; bản trước ở `realtime_env/backups/2026-12-19_ledcompare/`, trên kit `race_server.c.before_led`); `README.md` (bảng đối chiếu).
- **Reason:** Long: "mặc dù có dma nhưng tình trạng full 1 core vẫn diễn ra, vậy thì so với phiên bản chưa có dma đã cải thiện thông số như thế nào, nạp và chạy đối chiếu 2 phiên bản", chạy cả 2 showcase.
- **Impact Summary:** Đã nạp `aes_soc_led`, đo, rồi nạp lại `aes_soc_fdma2` (chỉ FABRIC+SNVM). Với tin ≥ 16 KB, DMA nhanh gấp 1,7–1,8 lần và p95 thấp hơn ≈1,8 lần (64 KB: 2,32 → 1,27 ms). Stresstest IP 16,8–23,2 → 33,0 MB/s, p95 2,84–4,25 → 2,12 ms. Với tin ≤ 1 KB, bản led nhanh hơn. Camera 1080p như nhau (24,8 fps, 100% tag PASS). Cả hai bản đều chiếm 1 lõi: với DMA là do memcpy vào/ra buffer không cache và vòng busy-poll, không phải do engine. Phát hiện: `aes_ip.c` (bản led) dùng key cũ khi tiến trình khác vừa đổi key. Kit đã chạy lại soc_server `--window fdma` và `race_server`; selftest 3/3 ×2, raw 1 MB PASS.

## Update Entry: 2026-12-19 (đợt 17) — Chia việc chép cho nhiều lõi
- **Date:** 2026-12-19
- **Changed Files:** mới `realtime_env/kit/soc_server/aes_ip_fdma_mc.c` (`pcopy`: chép vào/ra tin ≥ 64 KiB chia 4 lõi), mới `aes_ip_dma_mc.c` (tin ≥ 64 KiB: luồng ghi + luồng đọc trên 2 lõi), `soc_server.py` (`--window fdma-mc|dma-mc`; `fdma`/`dma` vẫn là bản 1 lõi, không đổi), mới `copy_bench.c` (bench đọc-only), `README.md`. Bản trước: `realtime_env/backups/2026-12-19_parallel/`, trên kit `*.before_parallel`.
- **Reason:** Long: "ý định của tôi là việc san sẻ công việc cho cả 4 lõi ở bản dma lẫn không dma".
- **Impact Summary:** Đọc buffer không cache tăng theo số lõi (76 / 141 / 228 MB/s với 1 / 2 / 4 luồng). `lat_bench`: fdma 64 KB 52 → 73 MB/s, 1 MB 40 → 76 MB/s; PIO 1 MB 23,6 → 29,2 MB/s, 64 KB +4 %; tin ≤ 16 KB không đổi. PIO chỉ dùng được 2 lõi vì vùng ra là một FIFO có thứ tự. Soak fdma 240 s và PIO 120 s: 0 lỗi, mọi tag sửa bị từ chối. Long yêu cầu giữ bản 1 lõi, thêm bản nhiều lõi thành file riêng. soc_server trên kit chưa khởi động lại; race_server chưa đổi.

## Update Entry: 2026-12-19 (đợt 18) — Soak dài và đo 4 lõi trong Stresstest, Camera
- **Date:** 2026-12-19
- **Changed Files:** mới `realtime_env/kit/soc_server/pcopy.h` (pcopy tách ra từ `aes_ip_fdma_mc.c`, ngưỡng 60 KiB để chunk camera 65 520 B được chia); `race_server.c` (`--mc`); `soc_server.py` (`--port-offset`; help của `--window`); mới `soak_mc.sh`; `README.md`. Trên kit: các file này đã chép vào `/root/soc_server`, server đang chạy không đổi.
- **Reason:** Long: soak bao lâu, phương án dùng full cores để triển khai; "nếu 4 cores mang lại kết quả tốt hơn thì phần showcase stresstest chuyển hẳn sang 4 cores", camera cũng vậy, quan trọng p95 và đường truyền.
- **Impact Summary:** Soak fdma-mc 60 phút (30 rảnh + 30 có 3 lõi bận) và dma-mc 30 phút: 0 lỗi, 0 timeout, mọi tag sửa bị từ chối. Đo A/B với server thứ hai chạy song song: Stresstest 4 lõi kém hơn (p95 2,1 → 3,5–4,1 ms, 31–32 → 29–31 MB/s); camera không khác (p95 ≈ 6 ms, 20–26 MB/s cả hai). Không chuyển; kit giữ `--window fdma` và `race_server` bản 1 lõi.

## Update Entry: 2026-12-19 (đợt 19) — race_server --spread: không lõi nào đầy
- **Date:** 2026-12-19
- **Changed Files:** `realtime_env/kit/soc_server/race_server.c` (`--spread`: 4 công đoạn ghim 4 lõi, ô DMA riêng cho mỗi chunk, chờ engine kiểu ngủ); `soc_server.py` (`--spread`: luồng gửi riêng mỗi kết nối, FDMA_WAIT=sleep); `realtime_env/tests/test_soc_server.py` (test bulk chạy thêm với spread, 23 passed); `README.md`. Trên kit: nguồn đã chép vào `/root/soc_server` (bản trước `*.before_spread`), binary và server đang chạy không đổi.
- **Reason:** Long: "có cách nào để không 1 core nào bị full không, mọi công việc cần được san sẻ cho 4 core cho hợp lý".
- **Impact Summary:** Stresstest `--spread`: 72 lượt × 256 MiB, 0 lỗi, lõi bận nhất ≤ 77 % (cũ 90–100 %), 28,6–34,6 MB/s (cũ 22,1–32,7), p95 2,46–3,26 ms (cũ 2,12–3,38). Camera vốn không có lõi đầy (≤ 74 %), `--spread` làm chậm hơn nên không dùng. Long đồng ý; kit đã chạy `race_server --spread`, thử 8 lượt × 256 MiB: 31–32 MB/s, lõi bận nhất ≤ 76 %, 0 lỗi.

## Update Entry: 2026-12-19 (đợt 20) — Tìm chỗ chặn của Stresstest sau --spread
- **Date:** 2026-12-19
- **Changed Files:** `realtime_env/kit/soc_server/README.md` (kết quả đo). Không đổi code chạy trên kit (thử 2 luồng chép ra trên cổng phụ rồi bỏ).
- **Reason:** Long: "tại sao risc-v + ip core dùng 4 core xử lý 4 packet song song lại đem lại hiệu năng kém hơn? có phương án nào giải quyết không?", "thực hiện ngay".
- **Impact Summary:** PC không chặn (client trần chỉ 34,5 MB/s), mạng không chặn (TCP 2 chiều 55–100 MB/s). Thêm luồng chép trên kit làm p95 tăng 2,7 → 6,4 ms mà không tăng MB/s: CPU đọc vùng không cache, DMA fabric và DMA card mạng tranh đường vào DDR. Hướng tiếp theo: ghi kết quả vào alias có cache. Đã thử `FDMA_BUF=udmabuf-ddr-c0`: engine từ chối vì vùng cho phép trong RTL chỉ là nc0 (`BUF_LO/BUF_HI`), không treo; cần build lại bitstream để thử tiếp.

## Update Entry: 2026-12-19 (đợt 21) — Bitstream aes_soc_fdma3: engine ghi được vào vùng có cache
- **Date:** 2026-12-19
- **Changed Files:** `realtime_env/rtl/soc/aes_dma_engine.sv`, `axi4_aes_window_dma.sv`, `aes_gcm_soc_wrapper_fdma.sv`, `aes_gcm_soc_wrapper_dma.sv` (nối cổng mới), `tb_soc_fdma.sv`; `realtime_env/kit/soc_server/aes_ip_fdma.c`, `race_server.c`, `alias_check.sh` (mới), `README.md`. Bản trước ở `realtime_env/backups/2026-12-19_fdma3/`.
- **Reason:** Long: "có, rào trước các trường hợp luôn để tránh build lại nhiều lần tốn thời gian" (build lại bitstream để engine ghi kết quả vào alias có cache, CPU đọc nhanh hơn).
- **Impact Summary:** Engine nhận 3 cách nhìn của buffer (nc0, c0 có cache, wcb), `DMA_ATTR` (AxCACHE/AxPROT) chỉnh lúc chạy, `VERSION` = 3. Phần mềm chọn bằng `FDMA_BUF` / `FDMA_OUT_BUF` / `FDMA_ATTR`, mặc định như cũ. Questa `tb_soc_fdma` và `tb_soc_dma` `DONE errs=0`. Build Libero và kiểm trên kit: xem README.

## Update Entry: 2026-12-19 (đợt 22) — Chờ IP bằng ngắt (FDMA_WAIT=irq)
- **Date:** 2026-12-19
- **Changed Files:** `realtime_env/kit/soc_server/aes_ip_fdma.c`, `irq/aes_irq.dts`, `irq/load_overlay.sh` (mới), `README.md`.
- **Reason:** Long: "nếu có ngắt irq sao bạn lại không sử dụng ngay từ đầu mà phải sử dụng sleep?", "kiểm đi".
- **Impact Summary:** Kernel của kit có sẵn overlay configfs và uio_pdrv_genirq: overlay gắn ngắt IP (PLIC 129) thành `/dev/uio2`. `FDMA_WAIT=irq` chạy đúng; tin nhỏ nhanh hơn sleep 3–4 lần (240 B: 47 so với 173 µs), chunk 64 KB không đổi. Server đang chạy chưa đổi.
- **Kết quả trên kit (đợt 21, cập nhật):** build đạt 125 MHz (+0,060 ns), nạp `aes_soc_fdma3` (PROGRAM PASSED, VERSION 3). 6 tổ hợp cách nhìn đều đúng so với OpenSSL. Chuyển hai server sang `FDMA_OUT_BUF=udmabuf-ddr-c0` (script `start_race.sh`, `start_soc.sh`; `flash_fdma3.py` + `flash_job.tcl` để nạp). Stresstest p95 2,7 → 2,0 ms (soak 99 × 256 MiB 0 lỗi), camera p95 6,6 → ~5,8 ms, MB/s gần như không đổi.

## Update Entry: 2026-12-19 (đợt 23) — Thử jumbo frame, client Stresstest nhanh hơn
- **Date:** 2026-12-19
- **Changed Files:** `realtime_env/host/showcase/race_client.py` (bản trước ở `realtime_env/backups/2026-12-19_fdma3/race_client.py`), `realtime_env/kit/soc_server/README.md`, `realtime_env/input/demo.md` (lệnh sau reboot).
- **Reason:** Long: "vậy còn có thể cải thiện đường truyền ở mức nào đó mà không mất nhiều thời gian và phải thiết kế lại không", "làm đi".
- **Impact Summary:** Jumbo frame (MTU 4000) làm gói lớn không qua, đã trả về 1500. race_client kiểm tag trên luồng riêng và gửi 1 MiB mỗi lần gọi: Stresstest 30–33 → 34 MB/s mỗi chiều, p95 ~2,2 → 1,9 ms, bằng client tối giản. `pytest tests/` 616 passed, 1 failed (`test_menu.py::test_demo_testcase_files_resolve_from_app_root_and_run_on_sim`, không liên quan race_client).

## Update Entry: 2026-12-19 (đợt 24) — Nạp bản không DMA (aes_soc_led) để Long tự test
- **Date:** 2026-12-19
- **Changed Files:** `realtime_env/kit/soc_server/aes_ip.c` (flock `/run/aes_ip.lock` mỗi lần gọi và pid người nạp key, như `aes_ip_fdma.c`; `aes_ip_caller_locks`), `race_server.c` (bản `-DRACE_LED` đặt `aes_ip_caller_locks = 1`; dòng khởi động in đúng địa chỉ IP thay vì luôn `0x60100000`), `README.md` (mục "Quay lại bản LED"). Bản trước: `realtime_env/backups/2026-12-19_ledtest/`, trên kit `*.before_ledlock`.
- **Reason:** Long: "nạp bản build không có dma để tôi test lại".
- **Impact Summary:** Long đồng ý dừng hai server fdma3. Nạp `aes_soc_led_fabric.job` bằng `flash_fdma3.py` (FABRIC + sNVM, PROGRAM PASSED). Kit chạy `soc_server.py --window led` và `race_server_led` (build lại từ source hiện tại). Lỗi key cũ (đợt 16) tái hiện: sau Stresstest selftest `soc` 2/3; đã sửa trong `aes_ip.c`, sau đó selftest → Stresstest → selftest 3/3, Stresstest cùng lúc với raw 1 MB và selftest đều PASS. Stresstest 64 MiB 22,8 MB/s, p95 2,9 ms, 1024/1024 tag. `pytest tests/test_soc_server.py` 23 passed. Cách quay lại fdma3: README.

## Update Entry: 2026-12-19 (đợt 25) — So sánh IP với IP thương mại và bài báo học thuật
- **Date:** 2026-12-19
- **Changed Files:** `realtime_env/docs/ip_comparison.md` (mới).
- **Reason:** Long: "tạo thread so sánh và đối chiếu với các IP hiện tại của doanh nghiệp và các bài báo học thuật ... tìm thêm các nguồn khác".
- **Impact Summary:** Bảng so sánh với Helion, CAST, Xiphera (có số PolarFire), DesignGateway, Rambus và 10 bài báo (Satoh 2006/2007, Lemsitzer CHES 2007, Wang 2006, Patel 2008, Hori 2008, Zhou 2009, Henzen 2010, Abdellatif 2017, AES-RV 2025). Lõi nhóm 128 bit/xung, 16 Gbps @125 MHz, ~0,55 Mbps/LUT4, cùng lớp CAST -X; kit chỉ dùng 0,25–0,5 Gbps vì CPU/DDR/TCP. Khoảng trống: khối cuối lẻ, giữ plaintext đến khi tag đúng, AES-256, Fmax GHASH, vector NIST CAVP. Không đổi code.

## Update Entry: 2026-12-19 (đợt 26) — Bảng tổng hợp và đánh giá vị trí IP
- **Date:** 2026-12-19
- **Changed Files:** `realtime_env/docs/ip_comparison.md` (thêm mục 5b).
- **Reason:** Long: "lập bảng so sánh, đánh giá vị trí IP hiện tại".
- **Impact Summary:** Phân 4 lớp theo thông lượng lõi (Nhỏ < 1, Trung 1–6, Cao 10–55, Rất cao ≥ 100 Gbps); lõi nhóm ở nửa dưới lớp Cao, mức đầu cuối trên kit chỉ ngang lớp Nhỏ. Bảng chấm 12 tiêu chí với CAST -X, Xiphera XIP1113H, Helion Giga, Lemsitzer 2007. Không đổi code.

## Update Entry: 2026-12-19 (đợt 25) — Nạp lại aes_soc_fdma3 sau khi Long test bản led
- **Date:** 2026-12-19
- **Changed Files:** `realtime_env/kit/soc_server/README.md` (trạng thái kit).
- **Reason:** Long: "nạp lại bản có dma".
- **Impact Summary:** Dừng `race_server_led` và `soc_server --window led`, nạp `aes_soc_fdma3_fabric.job` bằng `flash_fdma3.py` (FABRIC + sNVM, PROGRAM PASSED), chạy `start_soc.sh` và `start_race.sh` (`FDMA_OUT_BUF=udmabuf-ddr-c0`, `race_server --spread`). selftest `soc`/`socsw` 3/3, Stresstest 64 MiB 33,8 MB/s p95 1,89 ms 1024/1024 tag, sau đó selftest vẫn 3/3, raw 1 MB 15/16 với tamper chunk 3 bị từ chối.

## Update Entry: 2026-12-21 (đợt 26) — Kiểm Stresstest 1 chiều, sửa treo kit
- **Date:** 2026-12-21
- **Changed Files:** `realtime_env/kit/soc_server/race_server.c` (`g_out_nc`: lượt 1 chiều cho engine ghi kết quả vào `nc0`), `realtime_env/kit/soc_server/README.md` (mục "Stresstest 1 chiều"). Bản trước ở `realtime_env/backups/2026-12-21_oneway/`, trên kit `*.before_oneway_nc`.
- **Reason:** Long: "kit hiện tại có đang nạp bản có dma mới nhất không, tôi vừa cập nhật chế độ đo băng thông 1 chiều trong stresstest, kiểm tra đường truyền đi".
- **Impact Summary:** Kit đứng ở HSS sau reboot mềm; nạp lại `aes_soc_fdma3_fabric.job` để cold-reset (đúng bản DMA mới nhất). 1 chiều IP 256 MiB với `FDMA_OUT_BUF=udmabuf-ddr-c0` làm Linux treo cứng 2/2 lần; engine ghi vào `nc0` thì chạy đúng. Sau khi sửa: 1 chiều 63,0–63,8 MB/s p95 1,21–1,24 ms, 2 chiều 34,2–34,5 MB/s p95 1,86–1,89 ms, mọi tag PASS; RISC-V 4 lõi 17,8 / 16,4 MB/s. selftest `soc` 3/3. Kit đang chạy `start_soc.sh` và `start_race.sh` với binary mới.

## Update Entry: 2026-12-21 (đợt 27) — Chạy thử mọi cảnh trong demo.md trước khi quay
- **Date:** 2026-12-21
- **Changed Files:** `realtime_env/input/demo.md` (cảnh 2 thêm bước 1 chiều sau 2 chiều; IP camera `.164` → `.170`), `realtime_env/input/camera-imou.md` (IP wifi mới).
- **Reason:** Long: "chạy toàn bộ các cảnh có trong demo.md để đảm bảo không phát sinh lỗi (nhớ bổ sung thêm cảnh chạy stresstest 1 chiều sau stresstest 2 chiều)".
- **Impact Summary:** Cảnh 1 (menu raw, 3 file + TRNG): MATCH cả 4, file `dec_aad_fail` verify FAIL đúng. Cảnh 2 (chạy `RaceScene` không mở cửa sổ, 256 MiB): 2 chiều IP 34,3 MB/s p95 1,9 ms, RISC-V 16,4 MB/s; 1 chiều IP 62,4 MB/s p95 1,2 ms, RISC-V 17,8 MB/s; mọi tag PASS. Cảnh 3: camera Imou đổi IP qua DHCP sang `192.168.5.170` (`.164` không trả lời), 1080p 26 fps 0 lỗi tag; showcase camera điều khiển qua cổng 47800: E2EE tắt/bật, lật bit và khung giả TAG FAIL (IP từ chối), phát lại bị chặn (bộ đếm cũ). Chưa thử phím `V` (cửa sổ popup).

## Update Entry: 2026-12-22 (đợt 28) — So với dự án AES-GCM mã nguồn mở, đánh giá tính độc nhất
- **Date:** 2026-12-22
- **Changed Files:** `realtime_env/docs/ip_comparison.md` (thêm mục 4b, sửa mục 1, 2, 5b, 6, 7).
- **Reason:** Long: "tìm các dự án open-source liên quan đến aes-gcm có kiến trúc pipeline giống tôi, của tôi đã là độc nhất chưa và đột phá ở những điểm nào so với sản phẩm khác trên thị trường".
- **Impact Summary:** Kiến trúc lõi không độc nhất (StreamCore FPGA-AES-GCM gần như trùng, 250 MHz); chưa tìm thấy dự án mở nào trùng tổ hợp PolarFire SoC + Linux RISC-V + DMA tự viết + đo đầu cuối. Sửa số cũ: 11 khoá vòng (không phải 12), Fmax 149,7 MHz chỉ của bản trial/LED (fdma3 ~126 MHz), repo có RTL AES-256, có dùng uSRAM, bỏ nhận định chưa có căn cứ về khối cuối lẻ của IP thương mại. Không đổi code.
