# soc_server: menu chạy trên SoC qua LAN

Chạy trên Linux của kit (root). Nhận gói tin của menu (`host/protocol.py`) qua TCP rồi trả lời giống mọi link khác, để cùng một lần chạy đo được **có IP** và **không có IP**.

| Cổng | `--link` | Engine |
|---|---|---|
| 5000 | `soc` | IP AES-GCM trên fabric, FIC0: cửa sổ DMA `0x6010_0000` (bitstream `aes_soc_dma`, mặc định) hoặc `--window led`: `0x6002_0000` (bitstream `aes_soc_led`). `--window fdma`: engine DMA trong fabric (bitstream `aes_soc_fdma`). Chỉ AES-128 |
| 5001 | `socsw` | OpenSSL libcrypto trên 1 lõi U54, golden model (AES-128 và AES-256) |
| 5002 | key, IV của `soc`/`socsw` | TRNG phần cứng của System Controller (`/dev/hwrng`, driver `mpfs-rng`): nhận 1 byte n, trả n byte ngẫu nhiên |

Mỗi kết nối xong, server in số message, số byte, thời gian engine (chỉ IP hoặc OpenSSL, không tính mạng) và MB/s, ví dụ `[ip] 169.254.36.89: 552 message, 132416 B, engine 95.68 ms, 1.38 MB/s`.

## Chạy

```powershell
ssh -b 169.254.36.89 -c aes256-gcm@openssh.com root@169.254.36.90 "mkdir -p /root/soc_server"
scp -c aes256-gcm@openssh.com -o BindAddress=169.254.36.89 realtime_env/kit/soc_server/soc_server.py realtime_env/kit/soc_server/aes_ip.c realtime_env/kit/soc_server/aes_ip_dma.c realtime_env/host/protocol.py root@169.254.36.90:/root/soc_server/
ssh -b 169.254.36.89 -c aes256-gcm@openssh.com root@169.254.36.90 "cd /root/soc_server && python3 -u soc_server.py"
```

Lần đầu server tự build `aes_ip_dma.so` (hoặc `aes_ip.so` với `--window led`) bằng gcc. `--window` phải khớp bitstream trên kit. Khi fabric không có IP thì chạy `--no-ip`: đọc địa chỉ IP mà không có IP có thể treo FIC0. Sau khi kit reboot phải gán lại IP trên `COM27`: `ip addr add 169.254.36.90/16 dev end0 && ip link set end0 up`.

Phía PC: `python main.py --advanced raw --file <txt> --link soc --key ... --iv ...`, hoặc menu `--advanced`, mục 6 (SoC IP) và 7 (SoC RISC-V). Kit khác địa chỉ thì thêm `--soc-host`.

## Quay lại bản LED (cửa sổ cũ 4 KB)

**Hiện tại (19/12/2026 23:03): kit đã nạp lại `aes_soc_fdma3_fabric.job` (PROGRAM PASSED), chạy `start_soc.sh` + `start_race.sh`; selftest `soc`/`socsw` 3/3, Stresstest 64 MiB 33,8 MB/s p95 1,89 ms 1024/1024 tag, raw 1 MB tamper chunk 3 bị từ chối.** Lần test bản led trước đó (22:19–23:00, Long tự test): kit chạy bản không DMA `aes_soc_led_fabric.job` (nạp bằng `python flash_fdma3.py <job>`, chỉ FABRIC + sNVM, PROGRAM PASSED). Trên kit: `soc_server.py --window led` (cổng 5000/5001/5002) và `race_server_led` (cổng 5005, luôn PIO `0x6002_0000`). Kiểm sau khi nạp: selftest `soc`/`socsw` 3/3 (`--aes 128`), raw 1 MB 16/16, tamper chunk 3 bị từ chối, Stresstest 64 MiB 22,8 MB/s p95 2,9 ms 1024/1024 tag (RISC-V 4 lõi 16,9 MB/s); chạy Stresstest cùng lúc với raw + selftest đều PASS.
- **Không** chạy `start_soc.sh`, `start_race.sh`, `race_server` hay `--window dma|fdma` khi bản led đang nạp: chạm cửa sổ `0x6010_0000` làm treo bus. Sau reboot: gán IP `end0`, rồi `cd /root/soc_server; nohup ./race_server_led > race_server.log 2>&1 & nohup python3 -u soc_server.py --window led > soc_server.log 2>&1 &`.
- Dừng server: `pkill -x race_server_led` và `kill $(pgrep -f "python3 -u soc_server")`. Đừng gõ `pkill -f "soc_server[.]py"` trong cùng một lệnh ssh có chữ `soc_server.py`: nó giết luôn shell của lệnh đó.
- `aes_ip.c` giờ có cùng khoá liên tiến trình với `aes_ip_fdma.c` (flock `/run/aes_ip.lock` mỗi lần gọi, pid người nạp key ở offset 0). Trước đó, sau một lượt `race_server_led`, selftest `soc` ra 2/3 (TC2 sai tag) vì soc_server tưởng key cũ còn trong IP. `race_server_led` giữ flock cả lượt nên đặt `aes_ip_caller_locks = 1`. Bản trước: `realtime_env/backups/2026-12-19_ledtest/`, trên kit `*.before_ledlock`; `race_server_led` cũ là `race_server_led.before_ledtest`.
- Quay lại fdma3: dừng hai server led, `python flash_fdma3.py C:\Users\long5\Documents\TKVM\__ProjectHOC__\AES_Verilog\AES-GCM-Libero\bitstreams\aes_soc_fdma3_fabric.job` (từ `realtime_env\kit\soc_server`), rồi trên kit `/root/soc_server/start_soc.sh` và `/root/soc_server/start_race.sh`. Dự phòng: `aes_soc_fdma2_fabric.job`, chạy server không đặt `FDMA_OUT_BUF`.

Trước đó: Kit đang chạy `AES-GCM-Libero\bitstreams\aes_soc_fdma3_fabric.job` (engine ghi được vào vùng có cache, xem mục `aes_soc_fdma3`) từ 19/12/2026 chiều (trước đó `aes_soc_fdma2_fabric.job`, rồi `aes_soc_fdma_fabric.job` từ 18/12). Sau mỗi lần kit reboot: gán IP `end0`, rồi `/root/soc_server/start_soc.sh` và `/root/soc_server/start_race.sh` (cả hai đặt `FDMA_OUT_BUF=udmabuf-ddr-c0`; mọi tiến trình dùng IP phải dùng cùng cách nhìn này). soc_server chạy `--window fdma` (`--window dma` cũng dùng được trên bitstream này). Để quay lại: nạp `AES-GCM-Libero\bitstreams\aes_soc_led_fabric.job` bằng FlashPro Express (FABRIC + sNVM, không đụng eNVM), đặt lại IP `end0` trên `COM27`, rồi chạy `python3 -u soc_server.py --window led`. Muốn về bản DMA thì nạp `AES-GCM-Libero\soc\build\aes_soc_dma (đã xoá 19/12, dựng lại bằng script)\bitstream\aes_soc_dma_fabric.job` và chạy server không có `--window`.

## Phần mềm điều khiển IP qua cửa sổ DMA (`aes_ip_dma.c`, mặc định)

Cùng API `aes_ip_run` với `aes_ip.c`. Mỗi tin: `CTRL`; `KEY0..3` chỉ khi key đổi; `IV0..2`; `TAG_REF0..3` khi giải mã; `AAD_BLOCKS` (0x800) rồi `PT_BLOCKS` (0x804, bắt đầu tin); AAD rồi payload ghi 64 bit vào vùng vào (0x40000 trở lên), xen kẽ với đọc vùng ra (0x80000 trở lên) sao cho tối đa 16 block chưa đọc (FIFO ra 32 block; ghi sẽ dừng bus khi FIFO ra đầy). Đọc vùng ra tự chờ dữ liệu, không cần đọc STATUS. Cuối tin: chờ `STATUS` bit 8/9, kiểm `ERRORS` (0x808) = 0, đọc tag, xoá `INTR_STAT`.

SLVERR (beat chờ quá ~8 ms) không làm chết tiến trình: thử đọc vùng ra khi không có dữ liệu, lõi U54 nhận 0 (không SIGBUS, không treo) và `ERRORS` bit 1 = 1. Vì vậy driver kiểm `ERRORS` sau mỗi tin và trả -2 nếu khác 0.

## Phần mềm điều khiển IP qua cửa sổ cũ (`aes_ip.c`, `--window led`)

Mọi truy cập là một load/store volatile 32 hoặc 64 bit.

1. `CTRL` (0x00) = mode (1 = giải mã) | 0x10.
2. `KEY0..3` @0x10, `IV0..2` @0x20, `TAG_REF0..3` @0x30 (chỉ khi giải mã): big-endian, word đầu = 4 byte đầu.
3. AAD ghi vào 0x400, block AAD cuối vào 0x500; payload vào 0x600, block cuối vào 0x700 (+0x100 = TLAST). Địa chỉ thấp nhất = byte GCM đầu tiên.
4. `STATUS[20:16]` (0x04) = số block trong FIFO ra; mỗi block đọc 2 word 64-bit ở 0x400, FIFO rỗng đọc ra 0.
5. Chờ `STATUS` bit 8 (mã hoá xong) hoặc bit 9 (xác thực xong, bit 10 = PASS). Tag ở `TAG_OUT0..3` @0x40.
6. Đọc `INTR_STAT` (0x0C) rồi ghi 0x1F để xoá.

Giới hạn: chỉ block 16 byte đủ. `aes_ip.c` vừa ghi vừa đọc FIFO, giữ tối đa 16 block chưa đọc, nên message dài bao nhiêu cũng được (link LAN gửi tin tới 64 KB, xem "Tin lớn trên LAN"). IP xuất plaintext trước khi kiểm tag, nên server giữ lại plaintext khi FAIL.

## LED

| LED | Ý nghĩa |
|---|---|
| LED1 | Nháy ~1 Hz: clock 125 MHz chạy và IP đã ra khỏi reset |
| LED2 | Sáng khi có block đi qua (giữ thêm ~67 ms) |
| LED3 | Có ngắt đang chờ |
| LED4 | Lần đọc `INTR_STAT` gần nhất có verify FAIL |
| LED5..7 | Vẫn do Linux điều khiển (MSS GPIO2) |
| LED8 | Không dùng |

## Kết quả đo trên kit (18/12/2026)

File text 64 KB, 276 chunk, mã hoá rồi giải mã (552 message):

| Link | PC: mã hoá | Engine trên kit | Kết quả |
|---|---|---|---|
| `soc` | 114,8–130,9 ms, 0,51–0,58 MB/s | IP 85,8–95,7 ms, 1,38–1,54 MB/s | 276/276 tag khớp model, PASS |
| `socsw` | 203–205 ms, 0,32–0,33 MB/s | OpenSSL 237,8 ms, 0,56 MB/s | 276/276 PASS |

Phần lớn thời gian là mạng, Python và message 240 B. Selftest AES-128 3/3 PASS trên cả hai; tamper chunk 2 trên `soc` cho FAIL và không xuất plaintext.

## Benchmark công bằng trên kit: `gcm_bench.c`

Cùng việc AES-128-GCM mã hoá theo ba cách, không có mạng và không có Python: OpenSSL trên 1 lõi U54, OpenSSL trên cả 4 lõi, và IP qua FIC0 do 1 lõi điều khiển. Mỗi message nạp lại key và IV ở cả hai bên. Output và tag của IP được so với OpenSSL ở mọi kích thước.

```sh
cd /root/soc_server && gcc -O2 -o gcm_bench gcm_bench.c aes_ip.c -lcrypto -lpthread && ./gcm_bench 1
```

Build với `aes_ip_dma.c` cho bitstream DMA (mặc định) hoặc `aes_ip.c` cho bản LED: file driver quyết định địa chỉ. Cột IP in thêm %CPU của lõi điều khiển. Dừng `soc_server.py` trước khi chạy để không có gì khác chạm vào IP. Kết quả 18/12/2026 (U54 không có `cpufreq`, nên xung nhịp không đổi trong lúc đo; ISA `rv64imafdc`, không có lệnh AES):

| Message | RISC-V 1 lõi | RISC-V 4 lõi | IP qua FIC0 (1 lõi) | IP = OpenSSL |
|---|---|---|---|---|
| 64 B | 2,10 MB/s, 30 µs | 8,27 MB/s, 31 µs | 8,60 MB/s, 7 µs | có |
| 240 B | 3,98 MB/s, 60 µs | 15,67 MB/s, 61 µs | 20,26 MB/s, 12 µs | có |
| 1 KB | 5,22 MB/s, 196 µs | 20,84 MB/s, 197 µs | 27,69 MB/s, 37 µs | có |
| 16 KB | 5,72 MB/s, 2865 µs | 22,86 MB/s, 2866 µs | 29,94 MB/s, 547 µs | có |
| 1 MB | 5,55 MB/s, 189 ms | 22,11 MB/s, 190 ms | 24,29 MB/s, 43 ms | có |

Cửa sổ DMA, IP qua CPU (`aes_ip_dma.c`, key nạp một lần), 18/12/2026, IP = OpenSSL ở mọi cỡ: 64 B 10,34 MB/s (6 µs), 240 B 21,83 MB/s (11 µs), 1 KB 26,62 MB/s, 16 KB 27,87 MB/s (588 µs), 1 MB 23,01 MB/s; CPU 100% ở mọi cỡ. Bảng trên là cửa sổ cũ, để so sánh.

`openssl speed -evp aes-128-gcm -multi 4` cho 23,3 MB/s với gói 8 KB, khớp cột 4 lõi. IP dùng 1 lõi nhưng nhanh hơn cả 4 lõi (1,3× ở 16 KB), và độ trễ mỗi message thấp hơn 4–5 lần. Lõi điều khiển IP vẫn bận 100% vì ghi/đọc từng word qua FIC0 và chờ STATUS; DMA sẽ giải phóng lõi này.

## Tin lớn trên LAN (18/12/2026)

Trường LENGTH của gói là 8 bit, nên một gói chở tối đa 240 B và với FPGA một tin GCM là một gói. Riêng `soc`/`socsw`, một tin có thể trải trên nhiều gói `LOAD_PLAINTEXT` liên tiếp, nối theo thứ tự, và kit trả nhiều gói `CIPHERTEXT` rồi một `AUTH_TAG`. Định dạng gói `[CMD][LENGTH][payload]` không đổi. Mặc định 16 KB/tin (`--chunk-blocks 1024`), tối đa 64 KB (`protocol.MAX_LAN_BLOCKS = 4096`). Server từ chối tin vượt 64 KB bằng `ERR_LEN` và bỏ dữ liệu đã nhận, không đệm theo số client gửi. IV mỗi tin vẫn là IV + số thứ tự tin ở 32 bit cuối, nên không lặp với cùng key; `build_tx` từ chối khi bộ đếm tràn. Các link FPGA không đổi byte nào: test `tests/test_lan_messages.py` so sha256 của luồng tx/rx/giải mã/tamper với bản trước khi sửa.

Đo trên kit, raw, key/IV từ TRNG, mọi lần PASS. "Engine" là thời gian trên kit cho cả mã hoá và giải mã (byte tính 2 lần); "PC" là thời gian truyền phía PC cho lượt mã hoá.

| Tin | Link | 64 KB: engine | 64 KB: PC | 1 MB: engine | 1 MB: PC |
|---|---|---|---|---|---|
| 240 B | soc | 88 ms, 1,50 MB/s | 116 ms, 0,57 MB/s | 1373 ms, 1,53 MB/s | 1780 ms, 0,59 MB/s |
| 240 B | socsw | 238 ms, 0,56 MB/s | 201 ms, 0,33 MB/s | 3422 ms, 0,61 MB/s | 2794 ms, 0,38 MB/s |
| 4 KB | soc | 12 ms, 10,7 MB/s | 38 ms, 1,73 MB/s | 165 ms, 12,7 MB/s | 548 ms, 1,91 MB/s |
| 4 KB | socsw | 37 ms, 3,55 MB/s | 51 ms, 1,30 MB/s | 571 ms, 3,68 MB/s | 748 ms, 1,40 MB/s |
| **16 KB** | soc | 8 ms, 16,5 MB/s | 38 ms, 1,75 MB/s | 106 ms, 19,9 MB/s | 538 ms, 1,95 MB/s |
| **16 KB** | socsw | 28 ms, 4,75 MB/s | 48 ms, 1,39 MB/s | 430 ms, 4,88 MB/s | 702 ms, 1,49 MB/s |
| 64 KB | soc | 8 ms, 15,9 MB/s | 57 ms, 1,17 MB/s | 94 ms, 22,4 MB/s | 791 ms, 1,33 MB/s |
| 64 KB | socsw | 26 ms, 5,11 MB/s | 62 ms, 1,06 MB/s | 397 ms, 5,29 MB/s | 939 ms, 1,12 MB/s |

16 KB nhanh nhất phía PC nên là mặc định. Ở 16 KB, 1 MB: IP/OpenSSL 1 lõi trên kit 4,1 lần (19,9 / 4,88 MB/s), phía PC 1,3 lần (1,95 / 1,49 MB/s). Phía PC giờ bị giới hạn bởi Python trên PC (mỗi gói 240 B một ACK), không còn ở kit. Selftest AES-128 3/3 trên cả hai link; tamper chunk 3 của 1 MB: 63/64, chunk 3 bị từ chối; menu mono với tin 16 KB giữ key, IV đổi, 64/64 PASS.

## Key và IV luôn từ TRNG của kit

Với `soc` và `socsw` (chạy trên kit, không `--sim`), mỗi lần chạy `main.py` đọc 28 byte từ TRNG của System Controller trong một lần gọi: 16 byte đầu là key AES-128 (như IP), 12 byte sau là IV. Không có tuỳ chọn khác: truyền `--key`/`--iv` với hai link này sẽ bị từ chối, menu không hỏi Key/IV mà chỉ hỏi AAD. Key và IV vẫn in ở dòng KEY/IV và ghi log. Raw `--op decrypt` bị từ chối vì key mới mỗi lần; dùng `--file` để mã hoá rồi giải mã cùng key. Test case có key/IV cũng bị từ chối trên hai link này. Selftest giữ vector NIST cố định.

Menu mono (mặc định khi chạy menu): vòng đầu menu đọc 16 B key từ TRNG và giữ cho mọi vòng sau trong phiên (link chọn một lần mỗi phiên); mỗi lần chạy `main.py` chỉ đọc 12 B IV mới, không bao giờ dùng lại IV với cùng key. Key được menu truyền qua tham số ẩn `--trng-key` (chỉ menu dùng; `--key`/`--iv` vẫn bị từ chối). Menu `--no-mono`: key và IV mới mỗi lần (28 B một lần đọc). File log ghi dòng `trng`: số byte đọc, địa chỉ, thời điểm, thời gian đọc, KEY (hex, đọc ở vòng nào, giữ từ vòng nào) và IV (hex). Màn hình in một dòng gọn.

IP giữ key đã expand: ghi `KEY3` mới làm IP expand lại key, còn chỉ ghi IV thì dùng lại round key đang có. `aes_ip.c` nhớ key vừa nạp và chỉ ghi lại KEY0..3 khi key đổi (hoặc sau một lần timeout), nên mọi chunk trong một lần chạy, và mọi lần chạy mono trên `soc`, dùng chung một lần nạp key. Đã kiểm tra bằng Questa (cùng key nhiều tin nhắn liên tiếp, mã hoá và giải mã, errs=0) và trên kit: menu mono 6, 7, 6, mỗi phiên 3 vòng raw 64 KB, key giữ nguyên, IV đổi mỗi vòng, 276/276 PASS cả 9 lần. Một lần đọc TRNG mất khoảng 1,4 s. IV ngẫu nhiên 96 bit tránh lặp IV với cùng key, lỗi nguy hiểm nhất của GCM.

Chip trên kit là PA5SOC095T, bản "T" không có "S": không có User Crypto Processor (node `crypto@22000000` disabled), nên AES-GCM cứng duy nhất là IP của nhóm. TRNG và dịch vụ ký ECDSA P-384 của System Controller thì có.

## Thử PDMA của MSS (18/12/2026, không dùng)

`dma-proxy` (`/opt/microchip/pdma/mchp-dma-proxy.h`) nhận địa chỉ vật lý bất kỳ, nhưng mỗi lần chuyển tốn 38–58 µs (DDR→DDR, 16 B–4 KB). Cửa sổ AXI nhận tối đa 16 block mỗi lần, nên mỗi 256 B cần 2 lần chuyển: khoảng 2,3 MB/s, chậm hơn PIO (20–30 MB/s). PDMA ghi 16 B vào `0x6002_0700` làm Linux treo cứng, phải nạp lại `aes_soc_led_fabric.job` để cold reset. Không dùng PDMA với cửa sổ hiện tại.

## Cửa sổ DMA (RTL mới, đã build, CHƯA nạp, 18/12/2026)

File mới trong `rtl/soc/`, không sửa RTL cũ của nhóm: `axi4_aes_window_dma.sv`, `aes_gcm_soc_wrapper_dma.sv`, `tb_soc_dma.sv`, `build_soc_dma.tcl`. IP AES-GCM giữ nguyên. Cửa sổ 1 MB ở `0x6010_0000–0x601F_FFFF` (SLAVE2 của FIC0_INITIATOR; phải căn 1 MB vì cửa sổ giải mã theo bit địa chỉ 19, 18, 11; không chồng SLAVE0 `0x6001_0000–0x6001_FFFF`, SLAVE1 `0x6000_0000–0x6000_0FFF`).

| Offset | Vùng |
|---|---|
| `0x00000–0x007FF` | Thanh ghi IP như cũ (CTRL 0x00, STATUS 0x04, INTR_STAT 0x0C, KEY 0x10, IV 0x20, TAG_REF 0x30, TAG_OUT 0x40); mỗi beat là một truy cập APB, lane theo addr[2] |
| `0x00800` | AAD_BLOCKS (W/R) |
| `0x00804` | PT_BLOCKS (W/R): ghi là bắt đầu một tin |
| `0x00808` | ERRORS (R): bit 0 một beat ghi bị bỏ, bit 1 một lần đọc quá hạn; xoá khi ghi PT_BLOCKS |
| `0x40000–0x7FFFF` | Vào: AAD rồi payload, theo thứ tự byte, địa chỉ/cỡ beat/burst bất kỳ |
| `0x80000–0xFFFFF` | Ra: đọc chờ tới khi IP có byte; địa chỉ/cỡ beat/burst bất kỳ |

TUSER (AAD/payload) và TLAST lấy từ AAD_BLOCKS và PT_BLOCKS, không từ địa chỉ, nên một DMA chuyển cả tin trong một lần mỗi chiều. Byte ở địa chỉ thấp nhất là byte GCM đầu tiên. Beat chờ quá `TIMEOUT` (2^20 clock, khoảng 8 ms) kết thúc bằng SLVERR thay vì treo bus.

- Mô phỏng Questa `tb_soc_dma` (vector của `tb_soc_vectors.svh`; mã hoá/giải mã, beat 64 và 32 bit, ghi/đọc đồng thời và tuần tự, đọc rỗng → SLVERR): `DONE errs=0`.
- `irq` nối vào `MSS_INT_F2M[11]` (trước đó nối GND). Linux cần device tree overlay hoặc uio cho ngắt này; chưa làm.
- LED1..4 vẫn OR2 với MSS GPIO2_17..20 như bản LED.
- Build: `AES-GCM-Libero\soc\build\aes_soc_dma (đã xoá 19/12, dựng lại bằng script)` (từ `AES-GCM-Libero\soc\MPFS_DISCOVERY_clean`), `libero.exe SCRIPT:<repo>/realtime_env/rtl/soc/build_soc_dma.tcl "SCRIPT_ARGS:REPO:<repo>"`. Kết quả: 125 MHz đạt, setup worst +1,298 ns (slow_lv_ht, đường GHASH `Current_fast` → `ghash_out_Z`, không phải cửa sổ), Fmax miền FIC0 ≈ 149 MHz; hold worst +0,068 ns. 4LUT 47 830 / 93 516 (51,2%, bản LED 47,9%), DFF 17 775 (19,0%); riêng cửa sổ DMA 3 124 LUT, 522 DFF. Job `bitstream\aes_soc_dma_fabric.job` chỉ FABRIC + sNVM, không eNVM.
- Đã nạp lên kit 18/12/2026 (PROGRAM PASSED). `aes_ip_dma.c` chạy qua cửa sổ này: selftest 3/3 trên `soc`/`socsw`, raw 1 MB tin 16 KB 64/64 PASS (engine 18,8–19,0 MB/s), tamper bị từ chối, mono giữ key.

### PDMA vào cửa sổ DMA: làm kit treo (18/12/2026)

`pdma_ip.c` (file mới): CPU ghi thanh ghi, rồi hai kênh `dma-proxy0` (DDR `udmabuf-ddr-nc0` → `0x6014_0000`) và `dma-proxy1` (`0x6018_0000` → DDR) chạy cùng lúc. Ngay tin đầu tiên, 1 block 16 B, Linux treo cứng: ssh và console `COM27` không trả lời, ping chập chờn, không có log. Thử 2 lần, cùng kết quả; lần nào cũng in xong "CPU path done, starting PDMA". Đã nạp lại `aes_soc_dma_fabric.job` để cold reset, kit chạy lại bình thường. Lần trước với cửa sổ cũ (`0x6002_0700`) cũng treo y như vậy. Cửa sổ mới luôn trả lời trong ~8 ms (đã thử SLVERR bằng CPU), nên nghi vấn nằm trước cửa sổ: đường PDMA → FIC0 trong MSS, hoặc driver `dma-proxy` xử lý địa chỉ vật lý không phải DDR. Chưa đo được MB/s, %CPU của PDMA. Không chạy `pdma_ip` nữa khi chưa rõ nguyên nhân.

Bước tách lỗi tiếp theo (18/12/2026): `pdma_lsram.c` (file mới) cho PDMA chép giữa DDR (`udmabuf-ddr-nc0`, `0xC800_0000`) và LSRAM của fabric ở `0x6000_0000` (4 KB, không qua cửa sổ AES): `./pdma_lsram to|from <byte>`, mỗi lần một transfer, CPU so khớp. CPU đọc/ghi LSRAM đã chạy đúng (ghi `0x12345678` @`0x6000_0000`, `0xCAFEBABE` @`0x6000_0FFC`, đọc lại khớp, không treo). PDMA chạy đúng cả hai chiều, không treo:

| Cỡ | DDR → LSRAM | LSRAM → DDR | So khớp |
|---|---|---|---|
| 16 B | 52–58 µs | 99 µs | đúng |
| 256 B | 50 µs | 82 µs | đúng |
| 4 KB | 66–73 µs | 87–109 µs | đúng (4 lần mỗi chiều) |

Vậy PDMA và `dma-proxy` tới được FIC0; lỗi treo nằm ở cửa sổ AES (cũ lẫn mới) khi nhận transfer của PDMA, không phải ở đường MSS → FIC0. Khác biệt chính so với CPU là PDMA phát burst AXI (nhiều beat mỗi lệnh) và đọc/ghi cùng lúc; cửa sổ mới chỉ được thử trong Questa với truy cập từng beat. Thời gian mỗi transfer gần như không đổi theo cỡ (~50–110 µs, chủ yếu là chi phí ioctl của driver): 4 KB khoảng 40–60 MB/s.

### PDMA vào cửa sổ AES từng chiều (`pdma_step.c`, 18/12/2026)

`./pdma_step` chạy từng bước CPU/PDMA theo tham số (`w32`, `r32`, `put`, `get`, `to`, `from`), in mỗi bước trước khi chạy.

- LSRAM `0x6000_0000` qua `pdma_step`: đúng.
- T1 vùng thanh ghi: PDMA ghi 16 B vào IV (`0x6010_0020`) và đọc 16 B ở `0x800` không treo lần đầu, nhưng IV không đổi (ghi bị bỏ). Lần ghi thứ hai: kernel panic.
- T2 PDMA DDR → vùng vào `0x6014_0000`, 1 block 0 (key 0, IV 0): CPU đọc vùng ra được `0388dace60b6a392f328c2b971b2fe78` (đúng NIST TC2), `ERRORS` = 0. **PDMA ghi vùng vào chạy được.**
- T3 CPU ghi vào, PDMA đọc vùng ra `0x6018_0000` 16 B (FIFO ra có 1 block): kernel panic.
- Log COM27 cả hai lần: `Unable to handle kernel NULL pointer dereference at virtual address 00000000000000a0` trong `sf_pdma_errbh_tasklet`, rồi `Kernel panic - not syncing: Fatal exception in interrupt`. Tức là PDMA nhận lỗi bus, và handler lỗi của driver `sf-pdma` (kernel 6.6.75-linux4microchip+fpga-2025.03) tự crash, làm Linux chết. "Treo" trước đây là panic này.
- T4 (đọc vùng ra rỗng, chắc chắn SLVERR) và T5 chưa chạy: với lỗi driver trên, mọi lỗi bus của PDMA đều panic.
- Hướng tiếp: tìm vì sao cửa sổ trả lỗi cho lệnh đọc của PDMA (nghi kích thước/burst của lệnh đọc khác CPU), thử trong Questa với burst đọc 64 bit; hoặc dùng PDMA chỉ cho chiều ghi, CPU đọc ra.

## Stresstest 1 Gbps: `race_server.c` (cổng `5005`)

Server C độc lập cho Cảnh 2 (`Stresstest`) trong `showcase`, truyền TCP 2 chiều trên cáp 1 Gbps giữa 2 chế độ: `mode 1` (4 nhân U54 OpenSSL trên RAM cache) và `mode 2` (1 nhân lái IP cửa sổ `0x6010_0000` qua **Fabric DMA** dùng vòng đệm 16 slot RAM heap có cache + `memcpy` an toàn vào/ra `udmabuf-ddr-nc0` giống `aes_ip_fdma.c`, tránh gọi syscall TCP trực tiếp trên `VM_IO`; hoặc `--pio` cho bitstream cũ). Dùng chung khóa `flock("/run/aes_ip.lock")` kèm ghi PID người nạp khoá và tự `soft_reset_ip()` khi `DMA_CTRL == 6` nên chạy song song an toàn với `soc_server.py --window fdma` trên `aes_soc_fdma2` (~`32 MB/s` mỗi chiều / `514 Mbps` 2 chiều).

```sh
gcc -O2 -Wall -o /root/soc_server/race_server /root/soc_server/race_server.c -lcrypto -lpthread
/root/soc_server/race_server --spread   # từ 19/12/2026: không lõi nào đầy (xem mục --spread)
```

## Chế độ truyền bulk nhị phân (`0xB0`) cho `--link soc` / `--link socsw`

Để bỏ điểm nghẽn cắt/ghép gói 240 B ở tầng Python cho `raw --file`, `image`, `camera`, `selftest` trên cổng `5000`/`5001`, `soc_server.py` và `host/soc_link.py` hỗ trợ thêm khung bulk nhị phân có byte đầu `0xB0` (`BULK_MAGIC`, không trùng opcode cũ `0x01..0x07`, cùng tồn tại trên cùng cổng và kết nối):
- **PC → Kit**: `<BBBBHI` (`0xB0`, `flags` 0=enc/1=dec, `key_len` 0/16/32, `iv_len` 12, `aad_len`, `data_len` ≤ 64 KiB) + `key` + `iv` + (`tag_ref[16]` khi dec) + `aad` + `data`.
- **Kit → PC**: `<BI` (`status` 0=OK / 1=VERIFY_FAIL / 2=ERR_LEN, `out_len`) + (`tag[16]` khi status 0/1) + `out`.
- Phía PC (`soc_link.exchange_bulk`) chạy pipeline 2 luồng TX/RX song công, tự chuyển đổi qua lại sang `List[Packet]` giống hệt giao thức cũ; cỡ chunk mặc định cho `soc`/`socsw` nâng lên 64 KiB (`LAN_CHUNK_BLOCKS = 4096`). Khi triển khai lên kit nhớ copy đồng bộ cả `soc_server.py` và `host/protocol.py`.

## Sơ đồ demo 2 cảnh liền mạch (Camera Wi-Fi + LAN 1 Gbps tới kit, 19/12/2026)

- **Laptop ↔ Kit FPGA:** cắm thẳng cáp Ethernet (`169.254.36.89/16` ↔ `169.254.36.90/16`, `1000 Mbps Full Duplex`) để không bị switch 100 Mbps bóp trần. Kit chạy song song `soc_server.py --window fdma` (`:5000–5002`) và `race_server` (`:5005`), dùng chung `/run/aes_ip.lock`.
- **Camera Imou (`IPC-A22EP-G`, SN `8J07672PAZ5A80A`) ↔ Laptop:** nối qua Wi-Fi (`SSID: Nha Tin Anh T2`, IP hiện tại **`192.168.5.164`**, MAC Wi-Fi `fc:b6:9d:b0:b8:df`, MAC LAN `fc:b6:9d:b0:b1:d7`, fallback khi cắm switch không DHCP là `192.168.1.108`). Mã `SC` lưu cục bộ trong `realtime_env/input/camera-imou.md` (gitignored).
- **Lệnh chạy Showcase Full HD 1080p (Cảnh 1 Camera ↔ Cảnh 2 Stresstest 1 Gbps bằng phím `1`/`2`):**
  ```powershell
  $sc = (Select-String -Path 'realtime_env\input\camera-imou.md' -Pattern '^SC:\s*(\S+)').Matches[0].Groups[1].Value
  python realtime_env/main.py --advanced showcase camera --link soc --size 1920x1080 --source "rtsp://admin:${sc}@192.168.5.164:554/cam/realmonitor?channel=1&subtype=0"
  ```
- Thử thêm sau khi kit lên lại (chỉ đọc khi FIFO ra đã có đủ dữ liệu, không treo): PDMA đọc 16 B ở vùng ra khi FIFO có 4 block → nhận đúng 16 B (TC2) nhưng FIFO mất cả 4 block (`STATUS[20:16]` 4 → 0). Với 16 block: đọc 64 B → còn 12, đọc 128 B → còn 4. **PDMA đọc theo bội 64 B**: transfer 16 B vẫn đọc 64 B. Vì thế ở T3 (FIFO chỉ có 1 block) 48 B còn lại phải chờ ~8 ms mỗi beat rồi SLVERR, và driver panic. Ghi 16 B (T2) thì đúng cỡ.
- Hệ quả cho RTL mới: bỏ SLVERR chưa đủ. Đọc dư sau khối cuối của tin nên trả 0 ngay (cửa sổ biết số block ra của tin), và driver đọc vùng ra theo bội 64 B.

### Cửa sổ DMA bản sửa: `aes_soc_dma2` (đã build và nạp lên kit 18/12/2026)

`rtl/soc/axi4_aes_window_dma.sv` mới (bản trước sao lưu ở `realtime_env\backups\backup_2026-12-18_window_dma_v1`):
- Luôn trả OKAY; lỗi ghi vào `ERRORS` (0x808): [0] beat ghi bị bỏ, [1] đọc quá giờ, [2] PSLVERR. Lý do: driver `sf-pdma` panic khi nhận lỗi bus.
- Đọc vùng ra quá `PT_BLOCKS` block trả 0 ngay, không lấy block của tin sau (PDMA đọc theo bội 64 B).
- Ghi burst vào vùng thanh ghi IP: mỗi beat là một truy cập APB, B chỉ trả sau WLAST.
- Thanh ghi debug: 0x828 AR cuối, 0x82C AW cuối (`[7:0] LEN [10:8] SIZE [13:12] BURST [31:16] ADDR[19:4]`), 0x830 đếm AR/AW.

Questa `tb_soc_dma` (thêm key/IV bằng burst, đọc dư, ERRORS sau mỗi tin, thanh ghi debug): DONE errs=0.

Build: `build_soc_dma.tcl` với `SCRIPT_ARGS:"REPO:<repo> JOB:aes_soc_dma2_fabric"` trong `AES-GCM-Libero\soc\build\aes_soc_dma2 (đã xoá 19/12, dựng lại bằng script)` (bản sao `MPFS_DISCOVERY_clean`). Timing đạt (multi-corner): setup xấu nhất +1,261 ns (slow_lv_ht, GHASH `Current_fast` → `ghash_out_Z`), đường xấu nhất của cửa sổ +1,365 ns; hold xấu nhất +0,033 ns (IHC của reference design). 4LUT 48.027/93.516 = 51,36%, DFF 19,21%; riêng cửa sổ 3.311 LUT, 649 DFF. Job `aes_soc_dma2\bitstream\aes_soc_dma2_fabric.job`, digest chỉ có Fabric và sNVM. `aes_soc_dma_fabric.job` giữ làm dự phòng.

`pdma_ip.c` đã sửa cho cửa sổ này (CPU ghi thanh ghi 32 bit đơn, PDMA ghi đúng số byte, PDMA đọc vùng ra làm tròn lên bội 64 B, in 0x828/0x82C/0x830). Không chạy nó trên `aes_soc_dma`.

Thử trên kit với `aes_soc_dma2` (18/12/2026):
- Đường CPU (`aes_ip_dma.c`, soc_server): selftest 3/3 trên `soc`/`socsw`, raw 1 MB 64/64 (tamper chunk 3 bị từ chối), mono 2 vòng PASS, engine IP 19,1 MB/s. Không đổi so với `aes_soc_dma`.
- PDMA 1 block (TC2) bằng `pdma_step`: ghi 16 B vào, đọc 64 B ra → CT `0388dace…fe78`, 48 B sau là 0, `ERRORS` = 0, không panic. Thanh ghi debug: PDMA ghi 16 B bằng **một burst 8 beat × 8 B** (AW `0x40001307`: LEN 7, SIZE 3, INCR, chỉ 2 beat đầu có strobe) và đọc 64 B bằng một burst 8 × 8 B (AR `0x80001307`).
- `pdma_ip` (2 kênh song song): 16 B và 64 B đúng (giống đường CPU), nhưng chậm: ~340 µs mỗi tin, CPU 91–92% (0,05 / 0,19 MB/s).
- `pdma_ip 16384`: cả hai kênh trả `PROXY_TIMEOUT` (`mpfs_dma_proxy: DMA timed out`), `ERRORS` = 3 (beat ghi bị bỏ + đọc quá giờ), FIFO ra còn 18 block; Linux không panic nhưng IP kẹt giữa tin, soc_server không chạy được nữa → nạp lại `aes_soc_dma2_fabric.job` (cold reset), sau đó selftest 3/3.
- Nghi vấn: `FIC0_INITIATOR` dùng `CROSSBAR_MODE:0` (shared access), nên một lệnh đọc đang chờ dữ liệu ở vùng ra chặn các lệnh ghi vào vùng vào → cửa sổ chỉ nhả mỗi beat sau ~8 ms. 1–4 block chạy được vì lệnh đọc đến sau khi ghi đã xong (FIFO ra chứa được 32 block). Chưa kiểm chứng.
- Không chạy `pdma_ip` với tin > 32 block (512 B) cho tới khi sửa. `gcm_bench` chưa có cột PDMA.

## DMA trong fabric: `aes_soc_fdma` (RTL mới, đã nạp lên kit 18/12/2026)

Một AXI4 master trong fabric (`rtl/soc/aes_dma_engine.sv`) tự đọc cả tin từ DDR, đẩy vào IP và ghi kết quả về DDR; CPU chỉ ghi thanh ghi rồi chờ. Wrapper mới `aes_gcm_soc_wrapper_fdma.sv` = cửa sổ DMA (`axi4_aes_window_dma.sv`) + engine + IP; khi engine chạy nó giữ hai luồng AXIS của IP, xong thì trả lại cho cửa sổ (đường CPU/PDMA vẫn dùng được). Engine là master duy nhất của `DMA_INITIATOR` (thay CoreAXI4DMAController, Linux không dùng khối này), nên ID đi thẳng vào ID 4 bit của FIC0 target MSS.

Thanh ghi thêm vào cửa sổ (`0x6010_0000` + offset):

| Offset | Thanh ghi |
|---|---|
| `0x810` / `0x814` | DMA_SRC lo/hi: địa chỉ bus của tin vào (AAD rồi payload) |
| `0x818` / `0x81C` | DMA_DST lo/hi: địa chỉ bus nhận PT_BLOCKS block kết quả |
| `0x820` | DMA_CTRL: ghi 1 = bắt đầu (sau AAD_BLOCKS, PT_BLOCKS); đọc [0] busy, [1] done, [2] lỗi bus |

Quy tắc:
- Trình tự: CTRL, KEY (khi đổi), IV, TAG_REF (khi giải mã), AAD_BLOCKS (0x800), PT_BLOCKS (0x804), DMA_SRC, DMA_DST, rồi DMA_CTRL = 1; chờ DMA_CTRL[1] (hoặc irq), kiểm [2] = 0, chờ STATUS bit 8/9, đọc tag, xoá INTR_STAT.
- DMA_SRC, DMA_DST căn 16 byte; PT_BLOCKS ≥ 1. Sai thì DMA_CTRL trả done + lỗi ngay, không chạy.
- Bộ đệm nằm trong `udmabuf-ddr-nc0` (vật lý `0xC800_0000`, 32 MB, không cache), như PDMA.
- Burst tối đa 16 beat × 8 B (128 B), không vượt biên 4 KB. Engine chỉ phát burst đọc khi FIFO vào còn chỗ và burst ghi khi đủ block trong FIFO ra, nên không bao giờ giữ bus chờ (tránh kiểu kẹt của PDMA qua interconnect shared-access).

Mô phỏng Questa: `tb_soc_fdma` (bộ nhớ AXI4 có độ trễ và backpressure ngẫu nhiên, bộ đệm đặt sát biên 4 KB, kiểm RREADY/WVALID không tụt giữa burst; mã hoá/giải mã qua engine, rồi qua CPU, rồi engine lại; start lệch căn bị từ chối) `DONE errs=0`, 23 burst đọc, 22 burst ghi. Hồi quy `tb_soc_dma` vẫn `DONE errs=0`.

Build: `build_soc_fdma.tcl` (bản sao của `build_soc_dma.tcl`; bản cũ giữ nguyên) trong `AES-GCM-Libero\soc\build\aes_soc_fdma (đã xoá 19/12, dựng lại bằng script)`: `libero.exe SCRIPT:<repo>/realtime_env/rtl/soc/build_soc_fdma.tcl "SCRIPT_ARGS:REPO:<repo>"`. Script tách initiator của `DMA_CONTROLLER` khỏi `DMA_INITIATOR:AXI4mmaster0` (các chân vào nối GND, giữ target và irq), đặt `MASTER0_DATA_WIDTH:64`, nối `AES_GCM_0:AXI4_INITIATOR` vào. LOCK (1 bit ở wrapper, 2 bit ở interconnect), REGION, USER không nằm trong BIF nên SmartDesign buộc 0. Phía slave của `DMA_INITIATOR` giữ nguyên (SLAVE0 `0x0000_0000–0xFFFF_FFFF` → MSS `FIC_0_AXI4_TARGET`, có `0xC800_0000`).

Kết quả build: 125 MHz đạt ở mọi corner nhưng sát: setup worst **+0,040 ns** (slow_lv_ht, đường `u_engine/in_rp` → FIFO vào (uSRAM) → mux luồng → GHASH `ghash_out_Z` của IP), hold worst +0,041 ns. 4LUT 46 157 / 93 516 (49,36%), DFF 16 600 (17,75%). Riêng engine: 813 LUT (392 CFG + 421 ARI1), 407 DFF, 23 uSRAM (hai FIFO); cửa sổ: 3 690 LUT, 775 DFF. CoreAXI4DMAController vẫn còn trong netlist (1 058 LUT, 761 DFF). Cảnh báo SmartDesign mới chỉ là đã định: `INIT_AWLOCK`/`INIT_ARLOCK` để hở, BIF initiator của `DMA_CONTROLLER` không nối. Job `bitstream\aes_soc_fdma_fabric.job` chỉ FABRIC + sNVM (Fabric digest `26308311…ca30`), không eNVM.
- Nếu muốn thêm biên timing: thêm một tầng thanh ghi ở đầu ra FIFO vào của engine (tách đường FIFO → GHASH).

### Chạy trên kit (`aes_soc_fdma`, 18/12/2026)

Nạp `aes_soc_fdma_fabric.job` (FABRIC + sNVM): PROGRAM PASSED, Linux không panic suốt các thử. Đường CPU (`--window dma`) vẫn đúng trên bitstream này: selftest 3/3 trên `soc`/`socsw`, raw 1 MB 63/64 với tamper chunk 3 bị từ chối.

Phần mềm:
- `aes_ip_fdma.c`: cùng API `aes_ip_run`. Mỗi tin: chép AAD‖payload vào `udmabuf-ddr-nc0` (địa chỉ vật lý đọc từ `/sys/class/u-dma-buf/udmabuf-ddr-nc0/phys_addr`, `0xC800_0000`), đặt thanh ghi, DMA_SRC = buffer, DMA_DST = buffer + 16 MiB, ghi DMA_CTRL = 1, chờ DMA_CTRL[1] (quá giờ thì in ERRORS/DMA_CTRL/0x828/0x82C/0x830 và trả lỗi, không treo), chép kết quả ra. AAD + dữ liệu ≤ 16 MiB (với AAD 16 B, dữ liệu tối đa 16 MiB − 16 B). `FDMA_WAIT=yield|sleep` cho vòng chờ nhường lõi; `FDMA_BUF=<tên u-dma-buf>` đổi buffer (chỉ buffer không cache).
- `soc_server.py --window fdma`; `gcm_bench_fdma` = `gcc -O2 -o gcm_bench_fdma gcm_bench.c aes_ip_fdma.c -lcrypto -lpthread`.
- `fdma_test.c` (`gcc -O2 -o fdma_test fdma_test.c aes_ip_fdma.c -lcrypto`): tin ngẫu nhiên + 16 B AAD so với OpenSSL, mã hoá, giải mã, tag sửa phải bị từ chối; tách thời gian chép và thời gian engine.

`fdma_test` (một tin, mã hoá, AAD 16 B; 16 B → 16 MiB − 16 B đều đúng, giải mã đúng, tag sửa bị từ chối; 16 MiB + AAD 16 B bị driver từ chối vì vượt nửa buffer):

| Tin | Tổng | Chép vào + ra | Engine (DMA + IP) | MB/s |
|---|---|---|---|---|
| 240 B | 15 µs | 7 µs | 5 µs | 16,0 |
| 4 KB | 87 µs | 66 µs | 16 µs | 47,1 |
| 16 KB | 352 µs | 290 µs | 57 µs | 46,6 |
| 64 KB | 1 481 µs | 1 268 µs | 208 µs | 44,3 |
| 1 MB | 27,2 ms | 23,9 ms | 3,25 ms | 38,6 |
| 16 MiB − 16 B | 456 ms | 404 ms | 51,9 ms | 36,8 |

Engine tự nó chạy ~320 MB/s (1 MB trong 3,25 ms); phần lớn thời gian là CPU chép vào/ra vùng DDR không cache. Buffer write-combine (`udmabuf-ddr-nc-wcb0`, `0xD800_0000`) cho cùng kết quả.

`gcm_bench` (mã hoá, 1 s mỗi ô; CPU = thời gian bận của luồng gọi IP):

| Tin | OpenSSL 1 lõi | OpenSSL 4 lõi | IP qua CPU (`dma`) | IP qua engine (`fdma`, spin) | `fdma`, `FDMA_WAIT=sleep` |
|---|---|---|---|---|---|
| 64 B | 2,10 | 8,29 | 10,44 MB/s, CPU 100% | 5,70 MB/s, CPU 100% | 5,64 MB/s, CPU 100% |
| 240 B | 3,99 | 15,72 | 21,93, 100% | 18,02, 100% | 14,52, 86% |
| 1 KB | 5,23 | 20,86 | 26,64, 100% | 40,15, 100% | 6,30, 35% |
| 16 KB | 5,72 | 22,87 | 27,89, 100% | **62,27**, 100% | 44,45, 71% |
| 1 MB | 5,54 | 22,11 | 23,45, 100% | **43,02**, 100% | 43,30, 89% |

`FDMA_WAIT=yield` giống spin (CPU vẫn 100% vì không có tiến trình khác chờ lõi). Với tin ≥ 1 KB, engine nhanh hơn đường CPU 1,5–2,2 lần; tin 64 B chậm hơn (thêm chép và đăng ký DMA). CPU vẫn bận vì phải chép dữ liệu; muốn giải phóng thật phải để ứng dụng ghi/đọc thẳng trong buffer DMA (không chép) hoặc làm ngắt thay vì chờ.

Menu trên link 6 với `--window fdma`: selftest 3/3 (vector NIST), raw 1 MB tin 16 KB 64/64 PASS, tamper chunk 3 bị từ chối, mono 2 vòng PASS; engine phía kit 30,2 MB/s (đường CPU 19,1 MB/s). Link 7 (`socsw`) 3/3.

### Kiểm tra độ ổn định và an toàn (19/12/2026, bitstream `aes_soc_fdma`)

Chỉ kiểm, không đổi RTL, không nạp lại. Kết quả:

| Mục | Kết quả |
|---|---|
| Soak 45 phút (`fdma_soak.c`), tin ngẫu nhiên 16 B–4 MiB, AAD 0–64 B, mã hoá + giải mã so với OpenSSL; 3 lõi chạy `openssl speed` liên tục và ghi/đọc 256 MB trong `/dev/shm` | 16 665 tin, 11,1 GB qua IP, **0 lỗi, 0 timeout**, 333 tag sửa đều bị từ chối; engine lâu nhất 17,3 ms; dmesg không có lỗi EDAC/ECC/bus/panic |
| Hai tiến trình cùng dùng IP (menu raw 1 MB + `fdma_soak`) với `aes_ip_fdma.c` hiện tại | **Sai dữ liệu âm thầm**: `fdma_soak` nhận bản mã sai với mã trả về 0; menu bắt được vì tag lệch. Không có khoá giữa các tiến trình (khoá trong soc_server chỉ trong một tiến trình) |
| Engine còn chạy dở từ tiến trình khác khi gọi mới | Bản hiện tại không kiểm DMA_CTRL busy: trả bản mã sai với mã trả về 0, lần gọi sau lại đúng |
| Engine được khởi động bằng tay khi IP chưa cấu hình | Engine kẹt busy mãi (RTL không có bit huỷ); ghi CTRL + IV cho IP chạy thì engine xả xong |
| Giới hạn địa chỉ | DMA_SRC = buffer, DMA_DST = buffer + 16 MiB, phần cao = 0; `aad_len + len ≤ 16 MiB` nên engine chỉ chạm `0xC800_0000–0xC9FF_FFFF`. Độ dài không chia hết 16 không bị chặn (soc_server đã chặn trước) |
| Giải mã sai tag | Bản rõ vẫn được chép ra bộ đệm của hàm gọi; soc_server không gửi bản rõ khi verify FAIL |
| Dữ liệu còn trong DDR | Bản rõ (vào khi mã hoá, ra khi giải mã) nằm lại trong `udmabuf-ddr-nc0` tới tin sau; key không nằm trong buffer (KEY là thanh ghi chỉ ghi) |
| Timing (báo cáo đã có, không build lại) | Không vi phạm setup/hold ở 3 corner; worst setup +0,040 ns (5 đường xấu nhất đều engine `in_rp` → GHASH, +0,040…+0,146 ns), worst hold +0,041 ns (FIC0_INITIATOR); engine, DMA_INITIATOR, FIC0 target MSS cùng một clock (CCC OUT0, 125 MHz), không có đường liên miền; chưa ràng buộc chỉ có ngõ LED/SWITCH2 và 17 chân recovery của CORERESET (thiết kế tham chiếu) |
| Nhiệt độ | Linux trên kit không có cảm biến hwmon/iio |

Sửa (thử trong thư mục riêng `/root/soc_server_lock`, rồi đã áp dụng vào `aes_ip_fdma.c` trong repo và trên kit 19/12/2026; diff `aes_ip_fdma_hardening.diff`, bản trước ở `realtime_env\backups\backup_2026-12-19_aes_ip_fdma` và `/root/soc_server/aes_ip_fdma.c.before_hardening`):
- `flock()` trên `/run/aes_ip.lock` quanh mỗi tin; file giữ pid tiến trình nạp key gần nhất (KEY chỉ ghi) để tiến trình khác nạp lại key của mình.
- Chờ engine rảnh trước khi đụng thanh ghi; quá 100 ms thì cho IP chạy một lần để engine kẹt xả hết.
- Từ chối `len = 0`, độ dài hay AAD không chia hết 16.
- Đã thử: soak 240 s cùng lúc với 3 lượt menu raw 1 MB + selftest + tamper: 6 863 tin, 0 lỗi, menu đều PASS; engine bỏ dở: chờ, đẩy, rồi đúng.
- RTL nên thêm (chưa làm): bit huỷ trong DMA_CTRL, và chặn DMA_SRC/DST ngoài vùng buffer.
- Thêm khi áp dụng: xoá (memset 0) các byte vào và ra mà tin đã dùng trong buffer sau mỗi tin, nên bản rõ không nằm lại trong DDR (bỏ qua nếu engine còn chạy sau timeout).

Sau khi áp dụng (19/12/2026):
- selftest 3/3 trên `soc`/`socsw`, raw 1 MB 64/64, tamper chunk 3 bị từ chối; `fdma_test` 16 B–1 MB đúng.
- `fdma_soak` 10 phút một mình: 4 624 tin, 3,25 GB, 0 lỗi, 0 timeout, 92 tag sửa bị từ chối.
- Hai tiến trình cùng lúc (`fdma_soak` 150 s + 4 lượt menu raw 1 MB + selftest): 4 298 tin, 0 lỗi; menu đều PASS, tamper bị từ chối.
- Giá của khoá + xoá buffer (`gcm_bench_fdma`, mã hoá): 16 KB 62,2 → 51,6 MB/s (−17%), 1 MB 42,2 → 39,9 MB/s (−5%). Engine phía kit trong menu: 26,4 MB/s (trước 30,2).

### Engine có bit huỷ và chặn địa chỉ (bitstream `aes_soc_fdma2`, 19/12/2026, đã nạp)

Long chọn thêm vào RTL để an toàn ngay cả khi code C sai. Sửa `aes_dma_engine.sv`, `axi4_aes_window_dma.sv`, `aes_gcm_soc_wrapper_fdma.sv`, `aes_gcm_soc_wrapper_dma.sv` (file của nhóm SoC mới, không đụng IP). Bản trước: `realtime_env\backups\backup_2026-12-19_fdma_rtl_v1`.
- Chặn địa chỉ: tham số `BUF_LO = 0xC800_0000`, `BUF_HI = 0xCA00_0000` (đúng `udmabuf-ddr-nc0` trên kit, 32 MiB, đã kiểm sysfs). Cả tin vào (`DMA_SRC`, AAD + PT) và tin ra (`DMA_DST`, PT) phải nằm trọn trong vùng này, word cao phải là 0; sai thì `done + error` ngay, không có truy cập bus nào. Engine không thể ghi đè bộ nhớ kernel dù C sai.
- Huỷ: `DMA_CTRL` ghi bit 1. Engine ngừng phát burst mới, chờ các burst đang trên bus xong (AXI bắt buộc), xoá hai FIFO, kết thúc bằng `done + error`. IP bị bỏ dở giữa tin: phần mềm soft-reset nó (CTRL bit 2).
- Questa `tb_soc_fdma` (thêm: `DMA_SRC = 0x8000_0000` bị từ chối và không có burst nào; engine kẹt vì IP đã soft-reset, huỷ → `110`, rồi chạy tin bình thường đúng) và `tb_soc_dma`: đều `DONE errs=0`.
- `aes_ip_fdma.c`: khi timeout hoặc gặp engine còn bận quá 100 ms, ghi huỷ, chờ engine dừng, soft-reset IP, buộc mọi tiến trình nạp lại key. Bitstream cũ bỏ qua bit 1: nếu sau 10 ms engine vẫn bận, C quay về cách cũ (cho IP chạy với key và IV 0 để engine xả hết). Đã thử bản này trên `aes_soc_fdma` trong thư mục riêng `/root/fdma_abort_test`: 4 lần engine kẹt (có và không soft-reset IP) đều tự gỡ rồi chạy đúng; soak 90 s 0 lỗi. Chưa đưa vào `/root/soc_server`.- Build `AES-GCM-Libero\soc\build\aes_soc_fdma2 (đã xoá 19/12, dựng lại bằng script)` (cùng `build_soc_fdma.tcl`, `JOB:aes_soc_fdma2_fabric`, dự án sạch từ `MPFS_DISCOVERY_clean`): đạt 125 MHz ngay lượt đầu. Setup xấu nhất +0,061 ns (engine `in_rp` → GHASH `ghash_out`, trước +0,040), hold xấu nhất +0,062 ns (FIC0_INITIATOR → MSS_LSRAM, thiết kế tham chiếu). 4LUT 46 770 (50,01%), DFF 16 619 (17,77%). Engine 1 065 LUT, 409 DFF (trước 813 / 407). Job `bitstream/aes_soc_fdma2_fabric.job`, chỉ FABRIC + sNVM, Fabric digest `7a15e5db…1f5707`. `aes_soc_fdma` giữ nguyên làm dự phòng.

Kit đang chạy `aes_soc_fdma2` (nạp 19/12/2026, Long duyệt; FABRIC + sNVM, PROGRAM PASSED). Kiểm trên phần cứng:

| Thử | Kết quả |
|---|---|
| selftest `soc` / `socsw` | 3/3 / 3/3 |
| raw 1 MB link 6, tamper chunk 3 | khớp từng byte; chunk 3 bị từ chối |
| `fdma_test` 16 B – 16 MiB − 16 B | đúng hết; 16 MiB + AAD 16 B bị driver từ chối (vượt nửa buffer) |
| Chặn địa chỉ: `DMA_SRC = 0x8000_0000`; `DMA_DST` hết ở `0xCA00_0010`; `DMA_DST = 0xCA00_0000`; word cao `DMA_DST` = 1; AAD + PT vượt cuối buffer | cả 5 trả `110` ngay; bộ đếm AR/AW (`0x830`) và địa chỉ cuối (`0x828/0x82C`) không đổi; DDR ở `0xCA00_0000` (một device tree, `d00dfeed`) không đổi |
| Engine kẹt (IP soft-reset, PT = 40) → `DMA_CTRL = 2` | `001` → `110`; tin sau đúng |
| Huỷ giữa tin 16 MiB, rồi soft-reset IP | `110` ngay, 3/3 lần tin sau đúng |
| Huỷ giữa tin mà không soft-reset IP | lần gọi kế tiếp timeout một lần, driver tự huỷ + soft-reset, các lần sau đúng |
| 2 tiến trình: `fdma_soak` 150 s + 4 lượt menu raw 1 MB + selftest | 4 299 tin, 0 lỗi; menu đều PASS |
| `gcm_bench_fdma` (mã hoá; cột OpenSSL 1 lõi / 4 lõi / engine) | 240 B: 4,0 / 15,7 / 9,4 MB/s; 16 KB: 5,7 / 22,9 / 51,6 MB/s; 1 MB: 5,5 / 22,1 / 39,7 MB/s; CPU 100% (chờ kiểu spin) |
| Soak 15 phút (`fdma_soak 900`, 16 B–4 MiB) cùng `openssl speed -multi 3` và ghi/đọc 256 MB `/dev/shm` liên tục (CPU 100%) | 5 284 tin, 3,6 GB, 0 lỗi, 0 timeout, 105 tag sửa đều bị từ chối, engine lâu nhất 20,2 ms; dmesg không có EDAC/ECC/bus/panic |

`race_server` (không phải của đợt này) không tự chạy lại sau khi nạp.

### Chỗ nghẽn và sửa nhanh (19/12/2026, không đổi RTL, không nạp lại)

Đo trên `aes_soc_fdma2` (script đo ở `/root/prof`, ngoài repo). Nghẽn không nằm ở engine (≈320 MB/s) mà ở các lần CPU chép dữ liệu: U54 memcpy heap → heap 111 MB/s, đọc buffer không cache 63 MB/s.

Driver C, một tin mã hoá (trước khi sửa):

| Tin | Tổng | Chép vào | Engine | Chép ra | Xoá buffer | Khoá + thanh ghi |
|---|---|---|---|---|---|---|
| 240 B | 35 µs | 5% | 10% | 12% | 9% | 36% |
| 4 KB | 103 µs | 5% | 16% | 45% | 11% | 14% |
| 64 KB | 1,29 ms | 11% | 16% | 60% | 10% | 1% |
| 1 MB | 28,4 ms | 20% | 11% | 61% | 7% | 0% |

Tốc độ chép (MB/s, 1 MiB): `nc0` ghi 191 / đọc 63 / memset 967; `nc-wcb0` 156 / 63 / 2000; `c0` 119 / 101 / 282. MMIO đọc 0,12 µs, ghi 0,02 µs. `udmabuf-ddr-c0` (0x8800_0000), `udmabuf-ddr-nc0` (0xC800_0000) và `udmabuf-ddr-nc-wcb0` (0xD800_0000) là ba cách nhìn của CÙNG một vùng DDR (ghi một cái, đọc thấy ở hai cái kia): không chương trình nào khác được dùng `c0` hay `wcb0`. LAN TCP thuần 87 MB/s PC → kit, 76 MB/s kit → PC: không nghẽn.

Đã sửa:
- `soc_server.py`: nhận thẳng vào `bytearray` mới (phần đã đệm chép một lần, phần còn lại `recv_into`), cắt bằng `memoryview`, C đọc/ghi tại chỗ qua `ctypes.from_buffer`, trả lời gửi thành từng phần, không ghép. Python phía kit mỗi 1 MB: 75,7 ms → 40,9 ms; mỗi 64 KB: 3,0 ms → 2,25 ms. Giao thức giữ nguyên byte.
- TRNG: `soc_server` mở `/dev/hwrng` có bộ đệm nên đọc 8 KB từ TRNG chậm để trả 28 B (1,37 s); nay đọc không đệm: 28 B trong 30–50 ms.
- `aes_ip_fdma.c`: chỉ xoá phần chứa bản rõ (vào khi mã hoá, ra khi giải mã); vào hàm mà thấy tin trước kết thúc bằng lỗi/huỷ (`DMA_CTRL` = 110) thì soft-reset IP trước (trước đây lần gọi sau timeout 1 s); vòng chờ engine bận nhường lõi theo `FDMA_WAIT`.
- Không làm: xoá qua alias write-combine (cùng vùng nhớ nhưng ghi qua WCB có thể tới DDR sau ghi của tin kế tiếp, lợi chỉ ≈0,5 ms/MB); tin nhỏ qua đường CPU (240 B nhanh hơn 14 µs, 1 KB hoà, < 1% đầu-cuối, và `aes_ip_dma.c` không có khoá liên tiến trình).

Trước / sau, menu link 6:

| | Trước | Sau |
|---|---|---|
| Thời gian chạy menu raw 1 MB (gồm TRNG) | 2,7 s | 1,27 s |
| TRNG 28 B | 1 370 ms | 34–47 ms |
| Truyền 1 MB (mỗi chiều) | 85 ms, 12,3 MB/s | 74–76 ms, 14,0 MB/s |
| Kit: `engine.run` cho 2 MB (soc_server log) | 65 ms | 59 ms |

Còn lại (chưa làm): zero-copy (socket nhận/gửi thẳng từ buffer DMA), buffer ra ở vùng có cache (cần build lại RTL và kiểm cache).


### Zero-copy trong soc_server (19/12/2026, tuỳ chọn `--zero-copy on`; mặc định off)

Với `--window fdma`, mỗi tin bulk đi như sau, không còn bản sao nào trong Python hay C:
- `aes_ip_begin()` lấy flock và trả con trỏ buffer;
- `recv_into` thẳng vào `udmabuf-ddr-nc0`;
- `aes_ip_run_in_place()` chạy engine;
- `sendall` thẳng từ buffer + 16 MiB;
- `aes_ip_end()` xoá bản rõ và nhả flock.

Lock giữ từ lúc nhận đến lúc gửi xong; socket có timeout 5 s, để client treo không giữ IP mãi. Khoá 32 byte, tin sai độ dài và engine phần mềm vẫn đi đường cũ, nên lỗi trả về y như trước. `--zero-copy off` chạy đường chép cũ để so sánh. `aes_ip_run()` (gcm_bench, fdma_test, fdma_soak) giữ API cũ, chỉ dùng chung begin/end.

Kiểm tra:
- pytest: mọi test bulk chạy cả hai đường, trả lời giống hệt `gcm_model`.
- Trên kit:
  - selftest 3/3 cả hai link;
  - raw 1 MB 16/16 và 64 MB 1024/1024;
  - 6 tin thật, khoá ngẫu nhiên: bản mã giống hệt model; chunk bị sửa trả `verified=False` với 0 byte bản rõ, các chunk khác đúng;
  - `fdma_test` ALL OK;
  - `fdma_soak 300` chạy song song 6 lượt menu: 2 387 tin, 1 638 MB, 0 lỗi, 47/47 tamper bị từ chối.

| Đo (menu link 6) | zero-copy off | zero-copy on |
|---|---|---|
| raw 1 MB, thời gian chạy | 1,26–1,39 s | 1,28–1,39 s |
| truyền 1 MB mỗi chiều | 12,7–14,0 MB/s | 12,8–14,4 MB/s |
| raw 64 MB | 21,9 s, 13,0 / 13,9 MB/s | 21,0 s, 14,15 / 14,13 MB/s |

Phía kit, zero-copy on, 64 MB (128 MB qua IP), tính theo ms/MB:

| Nhận | Engine | Gửi | Xoá |
|---|---|---|---|
| 7,8 | 4,8 | 36,1 | 2,2 |

**Kết luận:** zero-copy đúng nhưng không nhanh hơn rõ rệt (≈ +2–8 %, trong vùng nhiễu với 1 MB). Bản sao bị bỏ đi chỉ chuyển chỗ:
- gửi từ buffer không cache tốn 36 ms/MB, vì kernel phải đọc bộ nhớ không cache, ≈28 MB/s;
- trước đó memcpy ra heap cũng tốn đúng phần đó.

Mỗi tin 64 KB cũng đi tuần tự: gửi qua LAN, kit xử lý, rồi trả lời. Thời gian ≈ 0,75 ms (LAN) + 3,3 ms (kit) + 0,75 ms (LAN) ≈ 4,8 ms/64 KB, khớp ≈14 MB/s.

Muốn nhanh hơn thì phải:
- đọc kết quả qua view có cache, invalidate trước khi đọc (u-dma-buf `sync_for_cpu`; cần kiểm kỹ trên RISC-V);
- hoặc chồng LAN với xử lý (pipeline 2 tin, 2 nửa buffer).

Chưa làm vì ngoài phạm vi. Bản trước: `realtime_env/backups/2026-12-19_zerocopy/`, trên kit `*.before_zerocopy`.

Long chọn để mặc định là off (19/12/2026), vì zero-copy không nhanh hơn, giữ lock IP lâu hơn, còn đường chép đã qua các lần soak dài. Muốn bật thì chạy `python3 -u soc_server.py --window fdma --zero-copy on`.

**Cảnh báo (19/12/2026):** ở một phiên khác, bản `race_server.c` zero-copy cũ làm treo cứng Linux, phải reset kit. Bản đó gọi `recv`/`send` thẳng trên vùng mmap `/dev/udmabuf-ddr-nc0` (`VM_IO`), song song với DMA fabric. `--zero-copy on` của soc_server cũng gọi `recv_into`/`sendall` trên chính vùng đó, dù chỉ khi đã giữ lock và lúc engine không chạy. Lần soak 300 s của nó không treo, nhưng đừng bật lên kit dùng thật, trừ khi đã soak lâu hơn nhiều. Đường mặc định (off) và `race_server` bản mới đều chép qua RAM có cache.

### Đối chiếu bản có DMA (`aes_soc_fdma2`) và bản chưa có DMA (`aes_soc_led`) — 19/12/2026

Cả hai bản đều được nạp lên kit và đo cùng một bộ. Kit đã nạp lại `aes_soc_fdma2` sau khi đo. Bench mới `lat_bench.c` đo độ trễ từng tin bằng C trên kit, không qua mạng (bản `lat_bench_fdma` dùng `aes_ip_fdma.c`, bản `lat_bench_led` dùng `aes_ip.c`). `race_server.c` có thêm bản `race_server_led`, build bằng `-DRACE_LED` với `aes_ip.c`; binary fdma build ra vẫn y hệt.

Trên kit (`lat_bench`, mã hoá, 1 s mỗi cỡ; ô ghi MB/s · p95):

| Tin | led (CPU ghi từng word qua APB) | fdma2 (DMA trong fabric) | OpenSSL 1 lõi |
|---|---|---|---|
| 240 B | 16,5 MB/s · 12 µs | 8,0 MB/s · 28 µs | 3,7 MB/s · 61 µs |
| 1 KB | 25,8 · 37 µs | 23,7 · 41 µs | 5,2 · 206 µs |
| 16 KB | 29,9 · 572 µs | **52,4 · 337 µs** | 5,7 · 2,88 ms |
| 64 KB | 28,4 · 2,32 ms | **52,3 · 1,27 ms** | 5,75 · 11,4 ms |
| 1 MB | 24,4 · 43,1 ms | **40,7 · 26,8 ms** | 5,55 · 189 ms |

- OpenSSL trên 4 lõi đạt 22–23 MB/s.
- Khi 3 lõi kia bận 100%, cả hai bản không đổi.
- CPU của luồng gọi luôn 100% ở cả hai bản.
- `FDMA_WAIT=sleep` (bản fdma2) hạ CPU xuống 84% ở 64 KB và 91% ở 1 MB, gần như không mất tốc độ (48,9 và 39,4 MB/s). Tin ≤ 1 KB thì chậm hẳn: p95 khoảng 175 µs.

Qua LAN (menu, showcase):

| | led | fdma2 |
|---|---|---|
| menu raw 1 MB, link 6 | 1,31–1,34 s, truyền 9,2–9,6 MB/s | 1,24–1,34 s, 10,4–14,1 MB/s |
| Stresstest 264,6 MB, chặng IP | 16,8–23,2 MB/s, 11,4–15,8 s, p95 2,84–4,25 ms, CPU 34–38% | **33,0 MB/s, 8,0 s, p95 2,12 ms**, CPU 49% |
| Stresstest, chặng RISC-V 4 lõi (mốc) | 15,5–16,2 MB/s, p95 24–31 ms, CPU 89–92% | 15,3 MB/s, p95 27,9 ms, CPU 87% |
| Camera 1080p (90 s) | 24,8 fps, link p95 19,9 ms, chụp→giải mã p95 38 ms, 867/867 tag PASS, CPU kit 2% | 24,8 fps, link p95 18,2 ms, p95 42 ms, 1 166/1 166 PASS, CPU kit 3% |

Đọc kết quả:
- DMA nhanh gấp 1,7–1,8 lần với tin từ 16 KB trở lên. p95 tin 64 KB giảm từ 2,32 xuống 1,27 ms, và stresstest đi từ 16,8–23,2 lên 33 MB/s.
- Với tin ≤ 1 KB, bản led lại nhanh hơn (12 so với 28 µs), vì DMA tốn thêm chi phí khởi động và chờ.
- Camera không khác: khung H.264 nhỏ (~47 KB, 25 fps), nên cả hai bản đều thừa sức.

Vì sao bản DMA vẫn chiếm trọn 1 lõi:
- Ở tin 1 MB, engine chỉ chạy 3,3 ms trong 26 ms. Phần còn lại là CPU `memcpy` vào và ra buffer `udmabuf-ddr-nc0` không cache (≈63 MB/s khi đọc ra).
- Trong lúc chờ, vòng chờ mặc định cũng là busy-poll.
- DMA bỏ được việc CPU ghi từng word qua APB, nhưng không bỏ được hai lần chép. Muốn CPU thật sự rảnh thì phải đọc ghi qua vùng có cache (kèm flush/invalidate), hoặc để engine đọc ghi thẳng bộ nhớ của ứng dụng.

Phát hiện: `aes_ip.c` (bản led) không kiểm tiến trình nào nạp key gần nhất. Sau khi `race_server_led` dùng IP, soc_server vẫn tưởng key của mình còn trong IP, nên preflight camera báo sai tag NIST TC2 cho tới khi khởi động lại soc_server. `aes_ip_fdma.c` đã có kiểm này (pid trong `/run/aes_ip.lock`).

### Chia việc chép cho nhiều lõi (19/12/2026)

Long hỏi vì sao việc chép không chia cho 4 lõi. Không có phần cứng nào bắt chạy trên 1 lõi: engine/IP chỉ chạy một tin mỗi lúc, nhưng chép vào/ra là việc của CPU và chỉ dồn vào 1 lõi do driver viết một luồng. Đo đọc-only (`copy_bench`, 1 MiB, không chạm IP): `nc0` → heap 76 / 141 / 228 MB/s với 1 / 2 / 4 luồng; heap → heap 127 / 226 / 314 MB/s. Mỗi lõi chờ từng lần đọc không cache (~125 ns), nên nhiều lõi cùng chờ thì nhanh hơn.

Bản nhiều lõi là file riêng, bản 1 lõi giữ nguyên (`aes_ip_fdma.c`, `aes_ip_dma.c`). Chọn bằng `soc_server.py --window fdma-mc` hoặc `--window dma-mc`; `fdma`/`dma` vẫn là bản 1 lõi.

- `aes_ip_fdma_mc.c`: chép vào và chép ra của tin ≥ 64 KiB (`PCOPY_MIN`) chia 4 phần, 3 luồng phụ (tạo một lần, ngủ trên condvar khi rảnh) cùng luồng gọi. Khoá, buffer, API giữ nguyên.
- `aes_ip_dma_mc.c` (đường CPU, không DMA): tin ≥ 64 KiB (`SPLIT_BLOCKS`) dùng 2 lõi, một luồng ghi vào IP, một luồng đọc ra, đọc chậm sau ghi 8 block và ghi chờ khi còn 16 block chưa đọc. Chỉ 2 lõi: vùng ra là một FIFO có thứ tự, hai luồng đọc sẽ lấy mất block của nhau.
- Cả hai đều chia theo đoạn trong một tin. Không chia theo tin (pipeline nhiều tin): cần chia buffer thành slot giữa soc_server và race_server và viết lại khoá liên tiến trình.

`lat_bench` (mã hoá, MB/s, p50), trên `aes_soc_fdma2`, kit rảnh:

| Tin | fdma trước | fdma sau | CPU (PIO) trước | CPU (PIO) sau |
|---|---|---|---|---|
| 16 KB | 51,7 MB/s, 310 µs | không đổi | 27,8 MB/s, 583 µs | không đổi |
| 64 KB | 52,2 MB/s, 1 245 µs | 73,3 MB/s, 888 µs | 27,2 MB/s, 2 409 µs | 28,4 MB/s, 2 297 µs |
| 1 MB | 39,8 MB/s, 26,2 ms | 75,7 MB/s, 13,8 ms | 23,6 MB/s, 44,3 ms | 29,2 MB/s, 35,5 ms |

Đặt ngưỡng 16 KiB thì chậm hơn: fdma 16 KB 51,7 → 48,0 MB/s (đánh thức luồng tốn hơn phần lợi); PIO 16 KB 27,8 → 20,3 MB/s (tạo luồng đọc ~200 µs mỗi tin). Cái giá: trong lúc chép tin lớn, 4 lõi (fdma) hoặc 2 lõi (PIO) cùng bận, nên tổng CPU không giảm, chỉ giảm thời gian mỗi tin; nếu race_server mode 1 (OpenSSL 4 lõi) chạy cùng lúc thì hai bên giành lõi. Cột CPU% của `gcm_bench`/`lat_bench` chỉ tính luồng gọi, không tính luồng phụ.

Qua mạng, soc_server chia tin thành chunk 64 KB, mỗi chunk ≈4,8 ms (LAN tuần tự + Python), nên dự kiến chỉ nhanh hơn ≈ 8 % (chưa đo, cần khởi động lại soc_server). Soak trên kit: `fdma_soak 240` 2 147 tin (mã hoá + giải mã so với OpenSSL), 1 393 MB, 0 lỗi, 0 timeout, 42/42 tag sửa bị từ chối; bản PIO `fdma_soak.c` + `aes_ip_dma_mc.c` 120 s, 884 tin, 622 MB, 0 lỗi, 17/17 bị từ chối; dmesg sạch. `copy_bench.c` là bench đọc-only ở trên. Soak đó ngắn; trước khi dùng cho demo cần soak dài (xem dưới). Build tay: `gcc -O2 -o gcm_bench_fdma_mc gcm_bench.c aes_ip_fdma_mc.c -lcrypto -lpthread`, tương tự với `aes_ip_dma_mc.c`. `race_server.c` có bản chép riêng, chưa đổi. Bản trước: `realtime_env/backups/2026-12-19_parallel/`.

Soak dài trước khi triển khai (`soak_mc.sh`, ≈95 phút, cách chạy ở đầu file): `fdma_soak` với `aes_ip_fdma_mc.c` 30 phút khi kit rảnh, rồi 30 phút khi 3 lõi chạy `openssl speed` (luồng phụ bị giành lõi); sau đó `aes_ip_dma_mc.c` 30 lần × 60 s, mỗi lần giữ flock rồi nhả để soc_server vẫn được phục vụ xen kẽ. Đạt khi 0 lỗi, 0 timeout, mọi tag sửa bị từ chối, dmesg sạch. Mốc để so: bản 1 lõi đã soak 45 phút có tải 3 lõi.

Kết quả soak dài (19/12/2026): `fdma_soak` + `aes_ip_fdma_mc.c` 30 phút rảnh 16 179 tin, 10,5 GB, 0 lỗi, 0 timeout, 323/323 tag sửa bị từ chối; 30 phút có 3 lõi bận 14 637 tin, 9,9 GB, 0 lỗi, 292/292; `aes_ip_dma_mc.c` 30 × 60 s, ≈14 000 tin, 9,4 GB, 0 lỗi, mọi tag sửa bị từ chối. dmesg chỉ có `CCACHE: DataError` lúc boot (0,16 s, có từ trước).

**Đo trong showcase thật thì 4 lõi không tốt hơn, nên chưa chuyển** (kit vẫn chạy `soc_server.py --window fdma` và `race_server` bản 1 lõi):

- Stresstest: `race_server --mc` chạy thêm ở `:5006` (`--port`), so với bản đang chạy ở `:5005`, mode 2, 64 MiB, chunk 64 KiB, 3 lượt xen kẽ. 1 lõi: 31,3–32,2 MB/s, p95 2,13–2,17 ms; 4 lõi: 29,3–30,8 MB/s, p95 3,53–4,09 ms. Tag 1024/1024 cả hai. Lý do: race_server đã có luồng nhận và luồng gửi TCP chạy song song với luồng IP, nên các lõi vốn đã bận; luồng phụ chép giành lõi với chúng.
- Camera: `soc_server.py --window fdma-mc --port-offset 10` chạy thêm ở `:5010`, so với `:5000`, mỗi lần 300 tin 65 520 B trọn vòng PC → kit → PC, 4–6 lượt xen kẽ. 1 lõi: p95 5,31–6,60 ms, 20,2–25,0 MB/s; 4 lõi: p95 5,95–6,41 ms, 21,8–25,7 MB/s. Chênh lệch nằm trong nhiễu: phần chép trên kit chỉ tiết kiệm ≈0,35 ms trong ≈5–6 ms mỗi vòng, còn lại là LAN và Python.

`--window fdma-mc` / `dma-mc`, `race_server --mc` vẫn giữ để dùng khi chạy tin lớn không qua mạng (gcm_bench, xử lý file trên kit): ở đó 1 MB nhanh gần gấp đôi. `soc_server.py --port-offset N` cho phép chạy server thứ hai bên cạnh để đo A/B mà không dừng server chính.

### Không để lõi nào đầy: `race_server --spread`, `soc_server.py --spread` (19/12/2026)

Long: "có cách nào để không 1 core nào bị full không, mọi công việc cần được san sẻ cho 4 core". Lõi đầy trong Stresstest là luồng IP của race_server: nó tự chép vào buffer, chờ engine kiểu spin, rồi chép ra, liên tục. Chép song song trong một tin (`--mc`) không giải quyết được vì các lõi kia đang nhận/gửi TCP.

`race_server --spread` (mode 2, fdma): mỗi chunk đi qua 4 công đoạn, mỗi công đoạn một luồng ghim vào một lõi: lõi 1 nhận TCP + chép vào ô DMA của chunk (16 ô × 1 MiB trong mỗi nửa buffer; cả buffer là của race_server khi run giữ flock), lõi 0 đặt thanh ghi + chờ engine kiểu ngủ (`usleep(20)`, cạnh ngắt mạng), lõi 2 chép ra khỏi ô DMA, lõi 3 gửi TCP. Socket vẫn chỉ đọc/ghi RAM có cache. Ghim lõi vì không ghim thì 4/72 lượt Linux dồn hai công đoạn vào một lõi (lõi đó 100%, 26 MB/s). `chunk_us` (p95 trên màn hình) vẫn đo chép vào + IP + chép ra như trước, nên số so được.

Đo (mode 2, 256 MiB, chunk 64 KiB): bản spread 72 lượt liên tục (10 phút, 18 GB), 0 tag sai, 0 byte sai, lõi bận nhất 51–77 % (trung vị 71 %), 28,6–34,6 MB/s, p95 2,46–3,26 ms (trung vị 2,73). Bản cũ: lõi bận nhất 90–100 %, 22,1–32,7 MB/s, p95 2,12–3,38 ms. Tức là hết lõi đầy, MB/s ổn định hơn, p95 trung bình cao hơn ≈0,5 ms so với lượt tốt của bản cũ.

`soc_server.py --spread` (camera): luồng gửi riêng cho mỗi kết nối + chờ engine kiểu ngủ. Camera không có lõi đầy ngay cả ở bản cũ (300 chunk 65 520 B liên tục: lõi bận nhất 46–74 %), còn bản spread chậm hơn (p95 chunk 6,3 → 7,2 ms; khung 4 chunk p95 21–23 → 24–27 ms). Không dùng cho camera.

Đã chuyển (19/12/2026, Long đồng ý): kit chạy `/root/soc_server/race_server --spread` (log `/root/soc_server/race_server.log`; binary cũ `race_server.before_spread`). Thử sau khi chuyển: mode 2, 8 lượt × 256 MiB, 31,2–32,2 MB/s, p95 2,71–2,78 ms, lõi bận nhất ≤ 76 %, 0 lỗi; mode 1 14,8 MB/s, 1024/1024 tag. Quay lại: chạy `race_server` không có `--spread`.

Chỗ chặn của Stresstest khi đã `--spread` (19/12/2026), mode 2, 256 MiB:
- Phía PC không chặn: client thật 30,2–30,7 MB/s, luồng bận nhất của Python 19–20 %; client trần (sendall / recv_into, không kiểm tag) cũng chỉ 34,2–34,5 MB/s.
- Mạng không chặn: TCP 2 chiều không AES (`tcp2way.c` trên kit) 55–100 MB/s mỗi chiều.
- Thêm lõi trên kit không tăng: thử 2 luồng chép ra (chunk chẵn/lẻ, lõi 2 và lõi 0) thì vẫn 30,6–30,9 MB/s, nhưng p95 2,7 → 6,4 ms và lõi 0 lên 86 % (đã bỏ, kit giữ bản 1 luồng chép). Mỗi lần chép chậm lại khi chạy song song: CPU đọc vùng không cache, DMA của fabric và DMA của card mạng cùng tranh một đường vào DDR. Trần ≈31–34 MB/s nằm ở đó, không ở số lõi.
- Hướng gỡ: không đọc vùng không cache nữa. Cho engine ghi kết quả vào alias có cache (`udmabuf-ddr-c0`, 0x8800_0000; CPU đọc 101 MB/s so với 63 MB/s) nếu đường fabric → L2 của MPFS giữ được coherency; cần thử bằng `fdma_test` với `FDMA_BUF=udmabuf-ddr-c0` (so với OpenSSL) trước khi dùng.
- Đã thử (19/12/2026): `FDMA_BUF=udmabuf-ddr-c0 fdma_test` → engine báo lỗi ngay ở tin đầu (rc -2, `DMA_CTRL` = done + error), không treo, kit chạy lại bình thường (fdma_test thường ALL OK, Stresstest và soc_server vẫn đúng). Lỗi đến từ chính engine: `aes_dma_engine.sv` chỉ cho DMA trong `[BUF_LO, BUF_HI)` = `[0xC800_0000, 0xCA00_0000)` (nc0). Muốn ghi vào alias có cache phải build lại bitstream với `BUF_HI`/`BUF_LO` phủ 0x8800_0000 và nạp lại, rồi mới kiểm được đường fabric → L2 có giữ coherency không.

### Engine ghi vào vùng có cache: bitstream `aes_soc_fdma3` (19/12/2026)

Long duyệt build và nạp, yêu cầu rào trước mọi trường hợp để không phải build lại nhiều lần. Một bitstream gồm đủ các nút chỉnh, còn lại chọn bằng biến môi trường:
- `aes_dma_engine.sv`: ngoài `udmabuf-ddr-nc0` (`0xC800_0000`), engine nhận thêm hai cách nhìn khác của cùng 32 MiB: `udmabuf-ddr-c0` (`0x8800_0000`, có cache qua L2) và `udmabuf-ddr-nc-wcb0` (`0xD800_0000`, write-combine). `DMA_SRC` và `DMA_DST` chọn độc lập. Ngoài 3 vùng đó vẫn `done + error` ngay, không truy cập bus.
- Thanh ghi mới `DMA_ATTR` (`0x824`, reset `0x0033`): `[3:0] ARCACHE`, `[7:4] AWCACHE`, `[10:8] ARPROT`, `[14:12] AWPROT` của engine, đổi được lúc chạy.
- Thanh ghi `VERSION` (`0x83C`) = 3. Bitstream cũ đọc ra 0.
- Phần mềm (`aes_ip_fdma.c`, `race_server.c`): `FDMA_BUF` chọn cách nhìn cho cả hai nửa; `FDMA_OUT_BUF` chọn riêng cho nửa ra (`aes_ip_run_in_place` từ chối khi có biến này, vì soc_server zero-copy đọc nửa ra qua `FDMA_BUF`); `FDMA_ATTR=<hex>` ghi `DMA_ATTR` mỗi tin. Không đặt biến nào thì chạy y như cũ, kể cả trên `aes_soc_fdma2`.
- Quy tắc: mọi tiến trình dùng IP trên kit phải dùng cùng một cách nhìn cho mỗi nửa. Ba cách nhìn trùng một vùng DDR, nên một dòng cache bẩn của cách nhìn này, khi bị đẩy ra sau đó, sẽ ghi đè dữ liệu tiến trình khác ghi qua cách nhìn kia.
- Questa `tb_soc_fdma`: thêm DMA_DST ở vùng cache, DMA_SRC ở vùng write-combine và ngược lại, AxCACHE/AxPROT đúng `DMA_ATTR` ở mọi burst, 12 địa chỉ vượt biên hoặc nằm giữa các vùng bị từ chối mà không có truy cập bus, block cuối mỗi vùng vẫn nhận, `VERSION` = 3: `DONE errs=0` (42 burst đọc, 36 burst ghi). Hồi quy `tb_soc_dma`: `DONE errs=0`.
- Kiểm trên kit sau khi nạp: `alias_check.sh` (chạy khi không còn tiến trình nào dùng IP) chạy `fdma_test` và `fdma_soak` 60 s cho từng tổ hợp: nc0; c0; nc0 vào + c0 ra; wcb vào + c0 ra; và hai tổ hợp có cache với `FDMA_ATTR=FF` (write-back, allocate).

### Chờ IP bằng ngắt thay vì ngủ: `FDMA_WAIT=irq` (19/12/2026)

Ngắt `irq` của IP đã nối vào `MSS_INT_F2M[11]` từ bitstream `aes_soc_fdma`, nhưng device tree của image Linux không khai báo nó. Kernel của kit (6.6.75-linux4microchip+fpga-2025.03) có sẵn `CONFIG_OF_OVERLAY`, `CONFIG_OF_CONFIGFS`, `CONFIG_UIO_PDRV_GENIRQ`, và cmdline có `uio_pdrv_genirq.of_id=generic-uio`, nên gắn ngắt được lúc kit đang chạy mà không sửa boot image:
- `irq/aes_irq.dts`: node `generic-uio` dưới `/fabric-bus@40000000`, `interrupts = <129>` (trên kit này `MSS_INT_F2M[n]` = PLIC `118 + n`: CoreAXI4DMA `F2M[2]` = 120, CoreI2C `F2M[4]` = 122). `irq/load_overlay.sh` nạp overlay qua configfs, ra `/dev/uio2` tên `aes-gcm-irq`. Overlay mất sau reboot: chạy lại script.
- `aes_ip_fdma.c`, `FDMA_WAIT=irq`: trước khi start, xả sự kiện cũ và mở mask; chờ bằng `poll` (tối đa 1 ms một lần, phòng mất ngắt); khi có ngắt thì đọc `INTR_STAT` bit 0 (finish), nếu là 0 thì đó là cạnh của tin trước bị PLIC giữ lại lúc mask, mở mask và chờ tiếp; có finish rồi thì spin vài µs tới khi engine ghi xong burst cuối. Không có uio thì tự về `sleep`.
- Đo trên kit (`lat_bench`, `aes_soc_fdma2`, soc_server và race_server vẫn chạy), p50 µs / CPU luồng gọi:

| Tin | spin | sleep (`usleep(20)`) | irq |
|---|---|---|---|
| 240 B | 27 / 100% | 173 / 40% | 47 / 100% |
| 1 KB | 40 / 100% | 188 / 44% | 58 / 100% |
| 16 KB | 310 / 100% | 422 / 75% | 386 / 91% |
| 64 KB | 1 246 / 100% | 1 329 / 84% | 1 311 / 86% |
| 1 MB | 26 421 / 100% | 26 109 / 91% | 27 095 / 88% |

`usleep(20)` thật ra ngủ ~150 µs trên kernel này, nên với tin nhỏ irq nhanh hơn sleep 3–4 lần. Với chunk 64 KB của Stresstest và camera, ba cách gần như bằng nhau: thời gian nằm ở chép, không ở chờ. `fdma_test` với `FDMA_WAIT=irq`: ALL OK; `/proc/interrupts` đếm được ngắt `aes-gcm-irq`. Server đang chạy chưa đổi sang irq.

Build (`build_soc_fdma.tcl`, `JOB:aes_soc_fdma3_fabric`, dự án sạch từ `MPFS_DISCOVERY_clean`, thư mục `AES-GCM-Libero\soc\build\aes_soc_fdma3`): seed 1 trượt (−0,190 ns), seed 2 đạt 125 MHz, setup xấu nhất +0,060 ns (engine `in_rp` → GHASH `ghash_out`, như fdma2), không vi phạm hold. 4LUT 46 859 (50,11%), DFF 16 663 (17,82%). Job `AES-GCM-Libero\bitstreams\aes_soc_fdma3_fabric.job`, FABRIC + sNVM, Fabric digest `b14d4140…bb5a2d`. Nạp bằng `flash_fdma3.py <job>` (FPExpress với `flash_job.tcl`, chờ Linux trên `COM27`, đăng nhập, gán IP): PROGRAM PASSED, `VERSION` đọc ra 3, `DMA_ATTR` = `0x33`. `aes_soc_fdma2_fabric.job` giữ làm bản quay lại (chạy server không đặt `FDMA_OUT_BUF`).

Kiểm trên kit (`alias_check.sh`, không có tiến trình nào khác dùng IP; `fdma_test` cả 7 cỡ, rồi `fdma_soak` 30 s so với OpenSSL):

| Tổ hợp | Đúng? | 64 KB: chép / engine / MB/s | 1 MB MB/s |
|---|---|---|---|
| nc0 (như cũ) | ALL OK, soak 0 lỗi | 1 343 / 231 µs / 40,9 | 37,8 |
| c0 cả hai nửa | ALL OK, soak 0 lỗi | 908 / 307 µs / 52,8 | 30,5 |
| **nc0 vào + c0 ra** | ALL OK, soak 0 lỗi | **704 / 281 µs / 65,0** | **46,1** |
| wcb vào + c0 ra | ALL OK, soak 0 lỗi | 755 / 278 µs / 62,0 | 43,5 |
| c0, `FDMA_ATTR=FF` | ALL OK, soak 0 lỗi | 903 / 308 µs / 52,9 | 29,4 |
| nc0 vào + c0 ra, `FF` | ALL OK, soak 0 lỗi | 757 / 280 µs / 61,7 | 46,2 |

Đường engine → L2 giữ coherency với CPU ở mọi tổ hợp. Ghi vào vùng có cache (CPU copy-in vào c0) chậm hơn ghi vào nc0, nên tổ hợp tốt nhất là nc0 vào + c0 ra. `FDMA_ATTR` không đổi gì, giữ mặc định.

Đã chuyển sang nc0 vào + c0 ra (`FDMA_OUT_BUF=udmabuf-ddr-c0`) cho cả race_server (`--spread`) và soc_server (`--window fdma`):
- Stresstest (mode 2, 256 MiB): trước (cùng bitstream, không đặt biến) 31,3–32,9 MB/s, p95 2,61–2,84 ms, lõi chép ra 68–74%; sau 30,5–32,6 MB/s, p95 1,97–2,26 ms, lõi đó 27–29%. Soak 99 lượt × 256 MiB: 0 lỗi tag, p95 1,91 / 2,23 / 2,73 ms (min / trung vị / max), 28,9–33,5 MB/s. MB/s không tăng vì giờ lõi 1 (nhận + chép vào, ~60%) và phía PC giới hạn, không còn lõi nào đầy.
- Camera (chunk 65 520 B, 1 chunk/lần): trước p95 6,58–6,73 ms, 19,8–20,4 MB/s; sau 12 lượt × 500 chunk: p95 5,11–6,01 ms (trung vị ~5,8), 22,7–28,1 MB/s, tin đầu khớp mô hình. Khung 4 chunk: p95 21,2 → 19,4 ms.
- `fdma_soak` 300 s chạy song song với hai server (cùng biến): 2 608 tin, 1 674 MB, 0 lỗi, 52/52 tag giả bị từ chối.
- Lưu ý: race_server giữ khoá IP suốt mỗi lượt (~8 s), nên camera chạy cùng lúc với Stresstest sẽ đợi tới 5–11 s mỗi tin. Đây là thiết kế từ trước, không phải do fdma3.

### Cải thiện đường truyền không thiết kế lại (19/12/2026)
- Jumbo frame: không dùng được. `end0` báo `maxmtu 4022`, card Realtek của PC có `4088 Bytes`. Đặt MTU 4000 cả hai đầu thì ping 1472–3972 B (cờ DF) đều mất, Stresstest đứng (`race_server không phản hồi sau 10 s`). Đã trả về 1500 cả hai đầu (kit: `ip link set end0 down; mtu 1500; up`, PC: `Jumbo Frame = Disabled`, MTU 1500), link và hai server chạy lại đúng. Chưa tìm nguyên nhân (nghi driver macb của MPFS chưa bật nhận frame dài).
- `host/showcase/race_client.py`: kiểm tag trên luồng riêng (`race-verify`, hàng đợi 64 chunk; luồng nhận chỉ nhận) và luồng gửi gửi 1 MiB mỗi lần gọi thay vì 64 KB. Chỉ kiểm tag trên luồng riêng thì không đổi (30–33 MB/s); gửi theo khối 1 MiB mới gỡ được: Stresstest mode 2 từ 29,5–32,9 lên 34,0–34,2 MB/s mỗi chiều, p95 1,88–1,91 ms (7 lượt × 256 MiB, 0 lỗi tag), bằng client tối giản không kiểm tag (34,0–34,1). Giờ trần nằm ở kit và TCP, không còn ở client.

### Stresstest 1 chiều (`FLAG_ONEWAY`) trên `aes_soc_fdma3` (21/12/2026)

Long thêm chế độ 1 chiều: PC gửi bản rõ, kit chỉ trả tag + meta (`race_client.run_stage(..., oneway=True)`, nút chuyển trong Cảnh 2).

- **Kit treo cứng:** với server chạy `start_race.sh` (`FDMA_OUT_BUF=udmabuf-ddr-c0`), 1 chiều IP 256 MiB làm Linux chết hẳn 2/2 lần (ssh, ping, console `COM27` đều im, không có log panic); 4–64 MiB thì chạy đúng. Không đặt `FDMA_OUT_BUF` (engine ghi vào `nc0`) thì 256 MiB chạy đúng. Nghi vấn: engine ghi liên tục vào alias có cache `c0` ở ~60 MB/s quá ~2 s (2 chiều chỉ ~34 MB/s và đã soak 99 × 256 MiB không sao). Chưa tìm ra cơ chế trong MSS.
- **Sửa:** `race_server.c` (`g_out_nc`): lượt 1 chiều không ai đọc kết quả, nên engine ghi vào `nc0`; lượt 2 chiều vẫn dùng `FDMA_OUT_BUF`. Bản trước: `realtime_env/backups/2026-12-21_oneway/`, trên kit `race_server{,.c}.before_oneway_nc`.
- Sau khi sửa (server chạy bằng `start_race.sh`, 256 MiB mỗi lượt):

| | IP + DMA | RISC-V 4 lõi |
|---|---|---|
| 1 chiều | 63,0–63,8 MB/s (≈505 Mbps), p95 1,21–1,24 ms, 4 × 4096/4096 tag, CPU lõi nhận 99 % | 17,8 MB/s, p95 24 ms |
| 2 chiều | 34,2–34,5 MB/s mỗi chiều (≈550 Mbps tổng), p95 1,86–1,89 ms | 16,4 MB/s, p95 24 ms |

  Không dùng `c0` (thử trước khi sửa): 1 chiều 62–63 MB/s như trên, nhưng 2 chiều p95 2,62 ms thay vì 1,9 ms.
- 1 chiều nghẽn ở lõi nhận (recv + chép vào `nc0`, 99 %), chưa phải ở mạng (TCP PC → kit 87 MB/s) hay engine (~320 MB/s).
- Khi kit chỉ hiện `>>` trên `COM26` (HSS) và `COM27` im: Linux đã reboot mềm, HSS (watchdog tắt) không khởi động được U54. Gõ `boot` không đủ; cold-reset bằng cách nạp lại job fabric (`flash_fdma3.py`) hoặc rút/cắm USB-C.
