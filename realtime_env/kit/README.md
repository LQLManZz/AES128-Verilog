# Discovery Kit — chạy microSD 1-bit

Discovery Kit `MPFS-DISCO-KIT REV 2` (MPFS095T) của nhóm có chân microSD **DAT2 hở mạch** tại `J17` pin 1 (đo 0,00 V khi cắm thẻ). Chế độ SD 4-bit luôn lỗi `CMD51 Data Timeout`, nên HSS, U-Boot và Linux được ép chạy **SD 1-bit, 25 MHz**. Thư mục này lưu lại cách làm để khôi phục hoặc làm lại. Chi tiết đầy đủ (đo đạc, quirk, lệnh SSH) ở [kit_handoff.md](kit_handoff.md).

## Trạng thái trên kit (2026-12-18)

- Fabric: `AES-GCM-Libero/bitstreams/discovery_reference_2025.job` (fabric gốc).
- eNVM: HSS `v2025.03` bản 1-bit (`sd1bit/hss_1bit_envm.job`), watchdog E51 tắt, nên `reset` mềm không cold-reset được: rút/cắm USB-C.
- Thẻ SanDisk 64 GB: Yocto `v2025.03` đã patch DTB sang `bus-width = <1>`, `max-frequency = <25000000>` (`disco_1bit.wic.gz`).
- Jumper `J45`/`J46` ở chân 2–3 (2,5 V), bắt buộc cho Ethernet.
- UART: `COM26` HSS, `COM27` U-Boot/Linux, `COM28` fabric. Ethernet `J3` nối thẳng PC: PC `169.254.36.89`, kit `169.254.36.90`.

## Quy tắc

- **Không bao giờ** nạp `discovery_reference*.job` hay bất kỳ job nào chứa HSS gốc vào ENVM: HSS 4-bit sẽ không boot được thẻ SD nữa.
- Design mới export **chỉ FABRIC + SNVM** (không chọn ENVM). Nếu lỡ ghi đè ENVM, nạp lại `sd1bit/hss_1bit_envm.job`.

## Các file

Script được viết cho một lần chạy: đường dẫn bên trong vẫn trỏ tới thư mục scratch cũ (`C:/Users/long5/.gemini/.../scratch/...`) hoặc `~/hss`, `/tmp/hss` trong WSL. Sửa đường dẫn trước khi chạy lại.

### `sd1bit/` — HSS và ảnh SD 1-bit

| File | Việc nó làm |
|---|---|
| `hss_1bit_envm.job` | Job FPExpress chỉ chứa ENVM với HSS 1-bit; file để khôi phục. |
| `hss-envm-wrapper.mpfs-disco-kit.hex` | HSS 1-bit dạng Intel HEX Boot Mode 1, dùng làm eNVM client trong Libero. |
| `uboot_1bit_gpt.bin` | U-Boot payload đã patch DTB sang 1-bit, nạp vào SD qua YMODEM của HSS. |
| `disco_1bit.wic.gz` | Ảnh SD đầy đủ (177 MiB), **chỉ có trên máy, không có trong git**. |
| `hss/hss_1bit.patch` | Diff so với upstream: `mmc_api.c` ép 1-bit/25 MHz, `ymodem_protocol.c` in ra UART E51 (`COM26`), `rules.mk` build được với GCC 16. |
| `hss/hss.config` | `.config` của HSS (từ `boards/mpfs-disco-kit/def_config`, tắt `CONFIG_SERVICE_WDOG`). |
| `flash_envm.tcl` | Script FPExpress: tạo job project trong `fpexpress/` và PROGRAM `hss_1bit_envm.job`. |
| `export_envm.tcl` | Script Libero: ghi `ENVM.cfg` từ file HEX, `configure_envm` trên project `phy_diag/proj` và export job chỉ ENVM. |
| `ENVM.cfg` | Cấu hình client `BOOT_MODE_1_ENVM_CLIENT` (117 248 byte tại `0x20220000`), sinh bởi `export_envm.tcl`. |
| `run_envm_test.py` | Chạy `export_envm.tcl` bằng Libero, rồi `flash_envm.tcl` bằng FPExpress, đọc log boot trên các cổng COM. |
| `build_hss.sh` | Bản đầu: clone HSS `v2025.03` vào `/tmp/hss`, sửa `mmc_api.c` sang 1-bit/25 MHz. |
| `patch_and_build_hss.sh` | Sửa cờ `-march`/`-Werror` trong `/tmp/hss` để build với GCC mới. |
| `finish_hss.sh` | Sửa `application/rules.mk`, build `/tmp/hss`, chép HEX ra scratch. |
| `build_hss_1bit.sh` | Bản dùng thật: clone HSS `v2025.03` vào `~/hss`, áp các sửa 1-bit và build. |
| `rebuild_hss_nowdog.sh` | Trong `~/hss`: tắt watchdog E51, sửa `putchar_` của YMODEM sang `COM26`, build lại. |
| `make_bm1_hex.py` | Ghép header Boot Mode 1 (256 byte) với `hss-envm-wrapper.bin` thành Intel HEX, kiểm tra vừa eNVM. |
| `patch_images_1bit.py` | Từ ảnh wic gốc: patch DTB U-Boot và DTB trong `fitImage` sang 1-bit/25 MHz, tính lại CRC32/SHA256, sinh `uboot_1bit_gpt.bin` và `disco_1bit.wic.gz`. |
| `inspect_wic.py` | Tìm và in các DTB trong phân vùng 2 của ảnh wic (để kiểm tra patch). |
| `ymodem_flash_uboot.py` | Gửi `uboot_1bit_gpt.bin` qua YMODEM tới HSS trên `COM26`, ghi MMC (menu mục 5), reset vào U-Boot. |
| `tftp_serve.py` | TFTP server tối giản (blksize, tsize, wraparound): `python tftp_serve.py <thư_mục> [ip] [port]`. |
| `uboot_tftp_flash.py` | Trên U-Boot (`COM27`): đặt IP, `tftpboot` `disco_1bit.wic.gz` vào `0x90000000`, `gzwrite mmc 0`. |
| `uboot_probe.py` | Theo dõi `COM26`/`COM27` khi boot để bắt dấu nhắc U-Boot. |
| `uboot_net_probe.py` | Chạy vài lệnh mạng trong U-Boot để kiểm tra Ethernet. |
| `boot_and_verify_linux.py` | Cold-boot bằng FPExpress, đăng nhập Linux trên `COM27`, kiểm tra CPU, DDR, SD, Ethernet, ping. |
| `verify_linux_eth.py` | Trên shell Linux: gán IP `end0`, xem link, đo tốc độ SD, ping PC. |

### `phy_diag/` — chẩn đoán PHY Ethernet VSC8221

| File | Việc nó làm |
|---|---|
| `phy_diag_top.sv` | RTL: lệnh 5 byte qua UART D để đọc/ghi MDIO và điều khiển chân reset của VSC8221. |
| `phy_diag.pdc`, `phy_diag.sdc` | Ràng buộc chân và clock của design trên. |
| `build_phy_diag.tcl` | Tạo project Libero `proj/` (MPFS095T), build và export job. |
| `flash_phy_diag.tcl` | Script FPExpress nạp `phy_diag_top.job`. |
| `run_build.py` | Chạy `build_phy_diag.tcl` bằng Libero rồi nạp bằng FPExpress. |
| `phy_diag_top.job` | Job đã build (5,5 MiB), **chỉ có trên máy, không có trong git**. |
| `probe_vsc8221.py` | Đọc ID và các thanh ghi chính của PHY `0x0B`. |
| `sweep_vsc8221.py` | Quét các cấu hình chế độ PHY và xem link. |
| `test_pairs.py`, `test_gmii_hd.py`, `test_loopback_forced.py` | Thử từng cặp dây, GMII half duplex, loopback cưỡng bức. |
| `test_router.py`, `test_router_deep.py` | Kiểm tra link với router (tìm cổng FlashPro5 kênh D tự động). |

## Khôi phục

**HSS 1-bit vào eNVM** (~14 s, không đụng fabric):

```powershell
& "C:\Microchip\Libero_SoC_2026.1\Libero_SoC\Designer\bin\FPExpress.exe" "SCRIPT:realtime_env\kit\sd1bit\flash_envm.tcl"
```

**Ghi lại thẻ SD** (PC không có đầu đọc thẻ):

1. `ymodem_flash_uboot.py`: gửi `uboot_1bit_gpt.bin` qua YMODEM của HSS (`COM26`) và ghi vào MMC.
2. Chạy `tftp_serve.py sd1bit 169.254.36.89`, rồi `uboot_tftp_flash.py`: U-Boot tải `disco_1bit.wic.gz` qua TFTP vào RAM và `gzwrite` xuống thẻ (~729 MiB sau giải nén).
3. Rút/cắm USB-C, đăng nhập `root` trên `COM27`.

Nếu mất `disco_1bit.wic.gz`, chạy lại `patch_images_1bit.py` trên ảnh Yocto `core-image-minimal-dev-mpfs-disco-kit` `v2025.03`.

## Build lại HSS

Trong WSL `archlinux` (đã cài `riscv64-elf-gcc` 16.2):

```bash
git clone https://github.com/polarfire-soc/hart-software-services.git ~/hss
cd ~/hss && git checkout 9c723d0          # tag v2025.03
git apply /mnt/c/.../realtime_env/kit/sd1bit/hss/hss_1bit.patch
cp /mnt/c/.../realtime_env/kit/sd1bit/hss/hss.config .config
make BOARD=mpfs-disco-kit CROSS_COMPILE=riscv64-elf- -j8
```

Sau đó `make_bm1_hex.py` tạo HEX, `export_envm.tcl` (cần project `phy_diag/proj` do `build_phy_diag.tcl` tạo) export job chỉ ENVM.

## Không có trong git

`disco_1bit.wic.gz` (177 MiB) và `phy_diag_top.job` vượt hoặc gần giới hạn 100 MB của GitHub và build lại được, nên chỉ giữ trên máy. Bản clone HSS, reference design và thư mục `fpexpress/` đã chuyển sang `C:\Users\long5\Documents\TKVM\kit_backup\2026-12-18\`.
