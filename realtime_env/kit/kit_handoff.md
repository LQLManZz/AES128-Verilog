# Bàn giao kỹ thuật — Microchip PolarFire SoC Discovery Kit (`MPFS-DISCO-KIT REV 2`, MPFS095T)

> **Ngày cập nhật:** 2026-12-18  
> **Mục đích:** Bàn giao toàn bộ thông tin phần cứng, chẩn đoán, trạng thái hiện tại trên kit và đường dẫn tài nguyên để agent tiếp theo tiếp nhận ngay mà không cần dò lại.

---

## 1. Môi trường host & Kết nối hiện tại

- **Host OS / Shell:** Windows 11/10 (PowerShell 5.1, non-admin, Windows Defender Firewall bật ở Public profile).
- **WSL2 (`archlinux`):** Đã cài sẵn `riscv64-elf-gcc` (16.2.0), `riscv64-elf-binutils`, `riscv64-elf-newlib`, `dtc`, `uboot-tools`, `bc`, `python-yaml`.
- **Libero SoC & FlashPro Express:**
  - `C:\Microchip\Libero_SoC_2026.1\Libero_SoC\Designer\bin\libero.exe`
  - `C:\Microchip\Libero_SoC_2026.1\Libero_SoC\Designer\bin\FPExpress.exe`
- **Workspace chính:** `c:\Users\long5\Documents\TKVM\__ProjectHOC__\AES_Verilog`  
  *(Nguyên tắc: giữ repo sạch, không ghi file tạm vào repo; toàn bộ file build/script tạm đặt trong thư mục scratch của session này.)*
- **Serial UART qua USB-C (VID `0x1514`, PID `0x2008`, `115200-8N1`):**
  - `COM26` (Channel B / `MMUART1`): HSS console (E51).
  - `COM27` (Channel C / `MMUART4`): DDR training, OpenSBI, U-Boot (`RISC-V # `), Linux console (`root`, không mật khẩu).
  - `COM28` (Channel D / `MMUART0`): Fabric UART.
- **Mạng trực tiếp PC ↔ Kit:** Cáp Ethernet cắm thẳng từ cổng `J3` trên kit vào cổng `Ethernet` (`Realtek PCIe GbE Family Controller`) của PC.
  - IP PC: `169.254.36.89/16` (APIPA). **Lưu ý:** PC có nhiều card mạng ảo (WSL/VMware) nên luôn chỉ định source IP `-S 169.254.36.89` (cho `ping`) hoặc `-b 169.254.36.89` (cho `ssh`).
  - IP Kit (`end0`, MAC `00:04:a3:3e:f5:ea`): `169.254.36.90/16` (gán động trên RAM, mất khi reboot).
- **Cấu hình vật lý trên board:**
  - Jumpers **`J45` và `J46` đang ở vị trí `2P5V` (chân 2–3)** — bắt buộc cho Ethernet SGMII Bank 5.
  - Thẻ **SanDisk microSDXC 64GB** đang gắn trong khe `J17` (PC không có đầu đọc thẻ SD).

> [!WARNING]
> Luôn rút nguồn USB-C trước khi đổi jumper `J45`/`J46`, và luôn giữ cả hai jumper ở cùng mức điện áp (`2P5V` cho Ethernet).

---

## 2. Đánh giá phần cứng & Các quirk đã xác minh

| Thành phần | Đánh giá | Chi tiết đo đạc & Lưu ý kỹ thuật |
|---|---|---|
| **RISC-V (E51 + 4× U54)** | **TỐT (PASS)** | Đủ 4 nhân U54 `rv64imafdc_zicntr_zicsr_zifencei_zihpm`, chạy OpenSBI + Linux SMP ổn định. |
| **DDR4 (1 GiB)** | **TỐT (PASS)** | DDR training pass (~3,0s), HSS `memtest` pass, test đọc/ghi/so sánh 64 MiB ngẫu nhiên trên Linux đạt `DDR4_64MB_CMP_OK`. OS thấy 548 MiB RAM (phần còn lại cấp cho DMA / `u-dma-buf`). |
| **Ethernet 1 Gbps (`VSC8221` + `J3`)** | **TỐT (PASS)** | PHY addr `0x0B` (`ID=000F:C551`), link `1000 Mbps Full Duplex`, `RX/TX errors = 0`. TFTP `185,39 MB` đạt `5,2 MiB/s`; SSH truyền `8 MiB` khớp SHA256 `100%` (`2,8 MiB/s`). |
| **MicroSD (`J17` + `U85 NVT4857UKAZ`)** | **LỖI PHẦN CỨNG `DAT2` (ĐÃ WORKAROUND 1-BIT)** | Đo VOM trực tiếp tại `J17` khi cắm thẻ: `Pin 4 VDD = 3,30V`, `Pin 3 CMD = 1,83V`, `Pin 7 DAT0 = 1,83V`, **`Pin 1 DAT2 = 0,00V` (hở mạch, không chập GND)**. Mọi thẻ SD đều fail chế độ 4-bit (`CMD51 Data Timeout, SRS12=0x00108000`). Đã xử lý triệt để bằng phần mềm **1-bit SD (25 MHz, 3.3V)** → boot & hoạt động 0 lỗi, rootfs 57 GB, tốc độ ghi `fsync` ~`2,9 MB/s`. |

### Các quirk phần cứng/phần mềm cần biết trước khi làm tiếp
1. **LED cổng Ethernet:** 2 LED bên trong vỏ giắc RJ45 `J3` (`SI-61001-F`) là **DNP** trên Discovery Kit Rev 2; đèn trạng thái Ethernet thực tế là 3 LED xanh SMD (`LED0/1/2`) nằm trên PCB ngay phía sau `J3`.
2. **VSC8221 strap mặc định `Reg 23 = 0xAA23`:** Với bitstream `discovery_reference_2025` + U-Boot/Linux, PHY tự lên `1000Mbps/Full`. Nếu sau này nạp bitstream fabric tự viết (chưa bật MAC SGMII) để test PHY riêng, cần ghi `Reg 23 = 0xBA20` + soft reset `Reg 0 = 0x9140` thì ANEG đồng mới khóa link 1 Gbps.
3. **SSH từ Windows vào Yocto 2025.03:** Cipher mặc định của Windows OpenSSH báo `Corrupted MAC on input` với OpenSSH trên bản Yocto này → bắt buộc thêm `-c aes256-gcm@openssh.com`.
4. **HSS E51 Watchdog đang tắt:** Để nạp YMODEM (`75,6s`) không bị E51 watchdog reset sau ~25s, bản HSS 1-bit hiện tại đã tắt `CONFIG_SERVICE_WDOG` / `CONFIG_SERVICE_WDOG_ENABLE_E51`. Hệ quả là lệnh `reset` mềm trên HSS không cold-reset được E51 — cần rút/cắm USB-C (hoặc chạy `FPExpress`) để cold-reset hoàn toàn, trừ khi rebuild bật lại Watchdog.

---

## 3. Trạng thái hiện tại đang chạy trên kit

- **FPGA Fabric:** `AES-GCM-Libero/bitstreams/discovery_reference_2025.job` (giữ nguyên fabric gốc; HSS 1-bit chỉ nạp riêng vùng `ENVM`).
- **eNVM (Boot Mode 1):** Custom HSS `v2025.03` 1-bit SD — [hss_1bit_envm.job](file:///C:/Users/long5/.gemini/antigravity/brain/556835f1-3d7a-4103-8d6c-f704d86937b7/scratch/sd1bit/hss_1bit_envm.job).
  - Source trong WSL2 `archlinux`: `~/hss`
  - Thay đổi so với upstream `v2025.03`:
    - `services/mmc/mmc_api.c`: ép `MSS_MMC_DATA_WIDTH_1BIT` và `MSS_MMC_CLOCK_25MHZ`.
    - `services/ymodem/ymodem_protocol.c`: sửa bug `putchar_` hardcode `g_mss_uart0_lo` (`COM28`) sang `HSS_UART_GetInstance(HSS_HART_E51)` (`COM26`).
    - `.config`: tắt `CONFIG_SERVICE_WDOG` và `CONFIG_SERVICE_WDOG_ENABLE_E51`.
    - `application/rules.mk`: thêm `-Wno-error`, `_zicsr_zifencei`, `-std=gnu11` để build sạch với GCC 16.2.0.
- **Thẻ SanDisk 64GB:** Đã nạp đầy đủ [disco_1bit.wic.gz](file:///C:/Users/long5/.gemini/antigravity/brain/556835f1-3d7a-4103-8d6c-f704d86937b7/scratch/sd1bit/disco_1bit.wic.gz) (Yocto `v2025.03`, đã patch cả DTB của U-Boot lẫn DTB trong `fitImage` Linux sang `bus-width = <1>`, `max-frequency = <25000000>`, tính lại CRC32 payload & SHA256 `fitImage`).
- **OS đang chạy:** `Linux mpfs-disco-kit 6.6.75-linux4microchip+fpga-2025.03-gcd122ed21905 #1 SMP riscv64`, đang ở shell `root@mpfs-disco-kit:~#` trên `COM27`, `end0 = 169.254.36.90/16`, `sshd` lắng nghe cổng `22`.

---

## 4. Toàn bộ công việc đã thực hiện trong session

1. **Kiểm tra baseline RISC-V / DDR4 / HSS** và hướng dẫn chuyển jumper `J45/J46` sang `2P5V`.
2. **Xác minh lớp vật lý Ethernet 1 Gbps:** Build & nạp bitstream chẩn đoán MDIO (`scratch/phy_diag/phy_diag_top.job`), xác nhận `VSC8221` + `J3` khóa link `1 Gbps Full Duplex` với cả router và PC.
3. **Chẩn đoán lỗi microSD:** Đọc thanh ghi SDHCI (`0x20008200`), đổi thẻ HIKSEMI → SanDisk 64GB, đo VOM tại `J17` → chứng minh lỗi hở mạch phần cứng `DAT2` (`Pin 1 = 0,00V`).
4. **Build & nạp HSS 1-bit SD (chỉ eNVM):**
   - Cài RISC-V bare-metal toolchain trong WSL2 `archlinux` và compile `~/hss`.
   - Sinh Intel HEX Boot Mode 1 qua [make_bm1_hex.py](file:///C:/Users/long5/.gemini/antigravity/brain/556835f1-3d7a-4103-8d6c-f704d86937b7/scratch/sd1bit/make_bm1_hex.py).
   - Export chỉ vùng `ENVM` bằng Libero ([export_envm.tcl](file:///C:/Users/long5/.gemini/antigravity/brain/556835f1-3d7a-4103-8d6c-f704d86937b7/scratch/sd1bit/export_envm.tcl)) và nạp bằng FPExpress ([flash_envm.tcl](file:///C:/Users/long5/.gemini/antigravity/brain/556835f1-3d7a-4103-8d6c-f704d86937b7/scratch/sd1bit/flash_envm.tcl)).
5. **Patch ảnh U-Boot & Linux sang 1-bit SD:** Chạy [patch_images_1bit.py](file:///C:/Users/long5/.gemini/antigravity/brain/556835f1-3d7a-4103-8d6c-f704d86937b7/scratch/sd1bit/patch_images_1bit.py) từ ảnh gốc trong repo để sinh [uboot_1bit_gpt.bin](file:///C:/Users/long5/.gemini/antigravity/brain/556835f1-3d7a-4103-8d6c-f704d86937b7/scratch/sd1bit/uboot_1bit_gpt.bin) và [disco_1bit.wic.gz](file:///C:/Users/long5/.gemini/antigravity/brain/556835f1-3d7a-4103-8d6c-f704d86937b7/scratch/sd1bit/disco_1bit.wic.gz).
6. **Nạp Linux trực tiếp lên thẻ SD không cần đầu đọc thẻ:**
   - Nạp `uboot_1bit_gpt.bin` qua YMODEM ([ymodem_flash_uboot.py](file:///C:/Users/long5/.gemini/antigravity/brain/556835f1-3d7a-4103-8d6c-f704d86937b7/scratch/sd1bit/ymodem_flash_uboot.py)) → `Programming MMC ... Success`.
   - Boot U-Boot 1-bit, chạy TFTP server Python ([tftp_serve.py](file:///C:/Users/long5/.gemini/antigravity/brain/556835f1-3d7a-4103-8d6c-f704d86937b7/scratch/sd1bit/tftp_serve.py)), tải `disco_1bit.wic.gz` về RAM `0x90000000` (`5,2 MiB/s`) và ghi xuống SD qua `gzwrite` ([uboot_tftp_flash.py](file:///C:/Users/long5/.gemini/antigravity/brain/556835f1-3d7a-4103-8d6c-f704d86937b7/scratch/sd1bit/uboot_tftp_flash.py), `764.653.568 bytes`, `crc 0x4d839c69`).
7. **Kiểm thử toàn diện trên Linux:** Cold-boot qua JTAG ([boot_and_verify_linux.py](file:///C:/Users/long5/.gemini/antigravity/brain/556835f1-3d7a-4103-8d6c-f704d86937b7/scratch/sd1bit/boot_and_verify_linux.py)) và đo Ethernet/SD/SSH ([verify_linux_eth.py](file:///C:/Users/long5/.gemini/antigravity/brain/556835f1-3d7a-4103-8d6c-f704d86937b7/scratch/sd1bit/verify_linux_eth.py)).

---

## 5. Tài nguyên tái sử dụng & Lưu ý cho agent tiếp theo

### File quan trọng trong scratch
- HSS 1-bit eNVM job (nạp nhanh ~14s bằng `FPExpress`): [hss_1bit_envm.job](file:///C:/Users/long5/.gemini/antigravity/brain/556835f1-3d7a-4103-8d6c-f704d86937b7/scratch/sd1bit/hss_1bit_envm.job)
- HSS 1-bit Intel HEX (dùng làm eNVM client trong dự án Libero mới): [hss-envm-wrapper.mpfs-disco-kit.hex](file:///C:/Users/long5/.gemini/antigravity/brain/556835f1-3d7a-4103-8d6c-f704d86937b7/scratch/sd1bit/hss-envm-wrapper.mpfs-disco-kit.hex)
- Ảnh Linux 1-bit đầy đủ đã patch DTB: [disco_1bit.wic.gz](file:///C:/Users/long5/.gemini/antigravity/brain/556835f1-3d7a-4103-8d6c-f704d86937b7/scratch/sd1bit/disco_1bit.wic.gz)
- Script patch ảnh & TFTP server: [patch_images_1bit.py](file:///C:/Users/long5/.gemini/antigravity/brain/556835f1-3d7a-4103-8d6c-f704d86937b7/scratch/sd1bit/patch_images_1bit.py), [tftp_serve.py](file:///C:/Users/long5/.gemini/antigravity/brain/556835f1-3d7a-4103-8d6c-f704d86937b7/scratch/sd1bit/tftp_serve.py)

### Lệnh thao tác nhanh
```powershell
# SSH từ Windows vào kit (không cần mật khẩu)
ssh -b 169.254.36.89 -c aes256-gcm@openssh.com root@169.254.36.90

# Ping từ Windows sang kit
ping -S 169.254.36.89 -n 4 169.254.36.90
```

```bash
# Nếu kit reboot không có DHCP, gán lại IP trên COM27:
ip addr add 169.254.36.90/16 dev end0 && ip link set end0 up
```

### Ràng buộc bắt buộc khi nạp bitstream FPGA mới (AES-GCM / RTL mới)
> [!IMPORTANT]
> **Không ghi đè eNVM bằng HSS 4-bit mặc định** nếu vẫn cần boot Linux từ thẻ SD. Khi export/nạp bitstream mới từ Libero:
> - Hoặc dùng [hss-envm-wrapper.mpfs-disco-kit.hex](file:///C:/Users/long5/.gemini/antigravity/brain/556835f1-3d7a-4103-8d6c-f704d86937b7/scratch/sd1bit/hss-envm-wrapper.mpfs-disco-kit.hex) làm eNVM client ngay trong Libero;
> - Hoặc chỉ nạp thành phần `FABRIC` (không chọn `ENVM`), hoặc nạp lại [hss_1bit_envm.job](file:///C:/Users/long5/.gemini/antigravity/brain/556835f1-3d7a-4103-8d6c-f704d86937b7/scratch/sd1bit/hss_1bit_envm.job) ngay sau khi nạp fabric.

### Việc tùy chọn còn mở (chưa thực hiện)
1. Bật lại `CONFIG_SERVICE_WDOG` trong `~/hss` (WSL2), rebuild & nạp lại `ENVM` (~2 phút) để lệnh `reboot`/`reset` mềm cold-reset được E51.
2. Tạo file `/etc/systemd/network/10-end0.network` trên rootfs Linux nếu muốn `end0` tự giữ IP tĩnh/DHCP fallback sau mỗi lần khởi động lại.
