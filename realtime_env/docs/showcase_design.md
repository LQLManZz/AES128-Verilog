# Thiết kế showcase AES-128-GCM: "IP bảo mật trong đời sống" (2026-11-27)

Trạng thái: **đã duyệt 27/11/2026**. Phần trọng yếu (P0) phải xong trong **28/11–04/12/2026**. Kế hoạch từng bước nằm ở [showcase_plan.md](showcase_plan.md).

## 1. Vì sao làm

Demo hiện tại (camera, ảnh, raw qua UART 12 Mbaud) chứng minh IP **chạy đúng**. Nó chưa trả lời câu người xem quan tâm: "IP này giúp gì cho đời sống của tôi?".

Showcase mới đưa IP vào các thiết bị quen thuộc:
- camera gia đình;
- công tơ điện;
- bản cập nhật firmware;
- thẻ nhớ camera;
- cuộc gọi.

Ở mỗi cảnh, người xem thấy IP chặn được các tấn công cụ thể, kèm số liệu có nguồn.

**Ý tưởng ban đầu và lý do đổi hướng.** Ý tưởng đầu tiên là đưa E2EE của Messenger xuống phần cứng. Hướng này gần như không có lợi:
- E2EE nghĩa là server không giữ khóa, nên server không làm được phần E2EE.
- Điện thoại đã có lệnh AES trong CPU.

Giá trị thật của IP nằm ở các thiết bị đời thường chưa có E2EE. Phân tích đầy đủ ở Phụ lục A.

## 2. Đã chốt

| Câu hỏi | Trả lời |
|---|---|
| Khán giả | Hội đồng đồ án **và** khán giả phổ thông: câu chuyện ngắn, kèm một màn phụ lục kỹ thuật có số đo |
| Thời hạn | P0 xong trong 28/11–04/12, mỗi ngày hơn 6 giờ. Giữ nguyên RTL của IP trong tuần này |
| Phạm vi | Không cắt phần nào. Mọi phần được giữ lại và xếp theo mức ưu tiên P0–P3 |
| Cách dựng | Một cửa sổ OpenCV, cùng phong cách cửa sổ camera hiện có |
| Hướng ngoài E2EE | Cập nhật firmware an toàn (P1), lưu trữ an toàn (P2), mã hóa đường truyền cho thiết bị cũ (P3) |
| Nguồn số liệu | Nguồn uy tín, ưu tiên đăng từ 11/2024. Nguồn cũ hơn chỉ dùng khi không có nguồn mới, và ghi rõ năm (Phụ lục C) |

## 3. Các phương án đã cân nhắc

**Về hướng demo:**

| Phương án | Đánh đổi | Kết quả |
|---|---|---|
| E2EE nhắn tin, gọi thoại (ý tưởng ban đầu) | Gần ý tưởng Messenger. Nhưng lợi ích tốc độ trên điện thoại gần bằng 0; giá trị chỉ còn ở việc cô lập khóa | Giữ thành cảnh cuộc gọi (P2), kể chuyện trung thực |
| Chỉ camera | Nhanh nhất, nhưng chỉ có một câu chuyện | Không chọn |
| Camera và công tơ | Hai câu chuyện; công tơ dùng **đúng** AES-GCM-128 theo chuẩn DLMS | Nền của P0 |
| Showcase nhiều cảnh | Ấn tượng nhất, tốn công nhất | **Đã chọn**, xếp theo mức ưu tiên |

**Về cách dựng:**

| Phương án | Đánh đổi | Kết quả |
|---|---|---|
| Một cửa sổ OpenCV | Tái dùng `camera_view` và pipeline camera; không có nút bấm đẹp, điều khiển bằng phím | **Đã chọn** |
| Dashboard web cục bộ | Đẹp, có nút bấm; phải làm lại phần hiển thị video, dễ trễ hạn | Không chọn |
| Ba chương trình riêng | Nhanh, nhưng phải chuyển cửa sổ trên sân khấu, không có màn tổng kết chung | Không chọn |

## 4. Thiết kế

### 4.1. Giữ nguyên RTL: đệm ở tầng ứng dụng

IP chỉ cho tag đúng chuẩn khi độ dài là bội số 16 byte, vì `RTL/GCM-GHASH/LengthBlockCounter.sv` cộng 16 cho mỗi block.

**Khung tin chung:** AAD 16 B chứa độ dài thật, payload đệm 0 tới bội số 16 B.

| Byte | Trường |
|---|---|
| 0 | SC = `0x30` (như DLMS: mã hóa kèm xác thực) |
| 1–8 | Mã thiết bị, 8 B |
| 9–12 | Bộ đếm, big-endian |
| 13–14 | Độ dài thật của payload, big-endian |
| 15 | Loại tin: 1 video, 2 chỉ số, 3 lệnh, 4 firmware |

- **IV:** mã thiết bị (8 B) nối với bộ đếm (4 B), giống system title cộng invocation counter của DLMS.
- **Giới hạn:** mỗi message chở tối đa 240 B payload (15 block).
- **Firmware:** thêm một block AAD thứ hai, gồm mã model, phiên bản, số thứ tự chunk và tổng số chunk (mỗi trường 4 B).
- **Tương thích chuẩn:** với gói đã đệm, tag của IP trùng đúng chuẩn GCM. pycryptodome (`host/gcm_model.py`) đọc được gói của IP, và IP đọc được gói của pycryptodome. Độ dài thật nằm trong AAD nên kẻ tấn công không cắt bớt được.
- Màn phụ lục ghi rõ: "IP chưa hỗ trợ độ dài lẻ" (sửa ở P3).

### 4.2. Key, nonce và chống phát lại

**Quyết định khi viết thiết kế:**
- Mỗi cảnh dùng một **key ngẫu nhiên tạo lúc mở showcase** (`os.urandom(16)`).
- Vì key mới mỗi lần chạy, cặp (key, IV) không bao giờ lặp giữa các lần chạy. Do đó không cần lưu bộ đếm ra file như bản kế hoạch trước.
- Trong một lần chạy, bộ đếm của mỗi bên gửi chỉ tăng, kể cả khi tắt rồi bật lại E2EE.
- Showcase không dùng `--mono`.

**Phân vai IV và bộ đếm:**
- Mỗi bên gửi có mã thiết bị riêng: camera `CAM-0001`, công tơ `MTR-0001`, head-end `HES-0001`, hãng firmware `VND-0001`. Nhờ vậy hai chiều dùng chung key vẫn không trùng IV.
- **Chống phát lại:** bên nhận chỉ ghi nhận bộ đếm **sau khi** tag đúng, và bỏ gói có bộ đếm nhỏ hơn hoặc bằng bộ đếm cuối. Ghi sau khi xác thực để gói giả mang bộ đếm lớn không chặn được gói thật về sau.
- **Ai chặn gói nào:**
  - Gói phát lại có tag hợp lệ, nên chỉ bộ đếm chặn được. Trên màn hình nói đúng: "IP xác thực IV, việc so bộ đếm làm ở host".
  - Gói bị sửa và gói giả bị chính IP trả `VERIFY_FAIL`, và IP không nhả plaintext.

**Hiển thị và log:**
- Key chỉ hiện dạng che trên màn hình; log vẫn ghi đầy đủ như hiện nay.
- Phụ lục ghi rõ: key demo đi qua cùng UART, sản phẩm thật cần kênh nạp khóa riêng (P3).

### 4.3. Các cảnh

Phím dùng chung: **F** sửa dữ liệu, **R** phát lại, **I** chèn gói giả.

#### Cảnh 1: camera gia đình (P0)

- **Mở màn bằng số liệu:**
  - Hơn 800 000 camera ở Việt Nam để lộ hình công khai (2024).
  - Một nhà thông minh trung bình chịu 29 cuộc tấn công mỗi ngày (10/2025).
  - QCVN 11:2026/BCA bắt buộc mật mã an toàn cho kênh giao tiếp từ 01/07/2026.
- **Bố cục:**

| Khung | Không mã hóa | E2EE (phím E) |
|---|---|---|
| Trái | Camera trong nhà | Camera trong nhà |
| Giữa: "Đám mây, kẻ nghe lén" | Video rõ: bỏ qua IP, mô phỏng camera giá rẻ hôm nay | Các ô ciphertext thật (`camera_view.cipher_panel`) |
| Phải: "App chủ nhà" | Video rõ | IP giải mã và xác thực (đường `--fpga-decrypt`); pycryptodome kiểm chéo tag của IP |

- **Tấn công:**

| Phím | Tấn công | Ai chặn | Hiện gì |
|---|---|---|---|
| F | Lật 1 bit của khung hiện tại | IP | `TAG FAIL`, rồi chờ khung I như hiện nay |
| R | Chèn lại một khung cũ khoảng 5 giây trước | Bộ đếm | "BỊ CHẶN: Phát lại khung cũ" |
| I | Chèn khung giả, tag ngẫu nhiên | IP | "TAG FAIL: Khung giả" |

- **Dải số đo:** fps, trễ p95, phần trăm link (trên 1,2 MB/s), phần trăm công suất lõi IP (trên 800 MB/s, nhãn [thiết kế]), số tấn công bị chặn theo loại, số message có tag khớp thư viện chuẩn.

#### Cảnh 2: công tơ điện (P2 từ 29/11; code đã xong, kể cả tấn công giả lệnh)

- **Mở màn bằng số liệu:**
  - Ấn Độ thất thoát 15,04 % điện năng ở khâu phân phối năm tài chính 2024-25.
  - Brazil 2025: tổn thất phi kỹ thuật bằng 7,1 % điện năng đưa vào lưới.
  - Thế giới có khoảng 1,42 tỷ công tơ điện thông minh (03/2026).
- **Chỉ số gửi lên:** mỗi giây trên màn hình ứng với 15 phút dùng điện. IP mã hóa chỉ số (vai chip của công tơ); head-end giải mã bằng pycryptodome.
- **Lệnh gửi xuống:**
  - Phím **C** gửi "CẮT ĐIỆN", phím **D** gửi "ĐÓNG ĐIỆN".
  - Head-end mã hóa lệnh bằng pycryptodome; **IP xác thực**, và công tơ chỉ thi hành khi `VERIFY_PASS` và bộ đếm còn mới.
- **Tấn công:**

| Phím | Tấn công | Ai chặn | Mức |
|---|---|---|---|
| F | Sửa chỉ số kế tiếp trên đường truyền | Head-end (thư viện chuẩn) | P0 |
| R | Phát lại lệnh "CẮT ĐIỆN" đã bắt được, sau khi điện đã đóng lại | Bộ đếm | P0 |
| I | Giả lệnh cắt điện khi không có key | IP | P1 |

- **Giao diện:** thẻ công tơ (kWh, biểu tượng nhà có điện hoặc mất điện), dải hex của đường truyền, bảng head-end (chỉ số, tiền điện).
- **Tiền điện:** tính với giá minh họa 2 500 đồng/kWh, ghi rõ "giá minh họa".
- **Tên gọi:** dùng tên chung "Công ty điện lực", không dùng thương hiệu EVN, và nói "chuẩn quốc tế DLMS".

#### Cảnh 3: cập nhật firmware an toàn (P1)

- **Mở màn bằng số liệu:**
  - Bộ Tư pháp Mỹ (03/2026): bốn botnet đã nhiễm hơn 3 triệu thiết bị, phần lớn là webcam, đầu ghi và router.
  - Cloudflare: DDoS kỷ lục 31,4 Tbps (quý 4/2025).
  - QCVN 135 (nay được QCVN 11:2026/BCA thay từ 01/07/2026) yêu cầu dùng mật mã khi cập nhật và kiểm tra toàn vẹn bản cập nhật.
- **Cách chạy:**
  - Hãng (pycryptodome) mã hóa ảnh firmware 256 KB thành các chunk 240 B.
  - IP giải mã và xác thực mọi chunk trong một lần truyền; thanh tiến trình đếm số chunk.
  - Chỉ "cài" khi mọi chunk được `VERIFY_PASS`, số thứ tự đủ và liên tục, và phiên bản mới hơn phiên bản đang chạy.
- **Tấn công:**

| Phím | Tấn công | Ai chặn |
|---|---|---|
| U | (Bản thật 1.2.0) | Được cài |
| F | Sửa 1 byte (cài mã độc) | IP, ở đúng chunk đó; camera giữ phiên bản cũ |
| R | Gửi lại gói 1.1.0 hợp lệ (hạ cấp) | Tag hợp lệ, nhưng phiên bản trong AAD đã được xác thực nên host từ chối |
| I | Firmware giả không có key | IP, ở chunk 0 |

- **Nói thẳng:** key đối xứng dùng chung cho cả dòng sản phẩm thì lộ ở một máy là lộ cả dòng. Sản phẩm thật thêm chữ ký số; IP lo phần giải mã và kiểm toàn vẹn.

#### Cảnh 4: lưu trữ an toàn (P0 từ 29/11)

- **Ghi:** đoạn ghi 10 giây được IP mã hóa trước khi ghi vào `output/sdcard/`. Mỗi file gồm AAD (mã camera, số thứ tự đoạn, mốc thời gian, độ dài), ciphertext và tag.
- **Tấn công:**
  - Trộm thẻ: trình phát thường chỉ thấy nhiễu.
  - Sửa một đoạn: tag fail.
  - Xóa hoặc đảo đoạn: chuỗi số thứ tự lộ ra chỗ hổng.
- **Bối cảnh:**
  - Luật Bảo vệ dữ liệu cá nhân có hiệu lực từ 01/01/2026. Không nói luật bắt buộc mã hóa, vì chưa xác minh được điều khoản đó.
  - IBM (07/2026): một vụ lộ dữ liệu trung bình tốn 4,99 triệu USD.

#### Cảnh 5: cuộc gọi (P0 từ 29/11)

- "Điện thoại" mã hóa khung μ-law 20 ms (160 B, 10 block) bằng pycryptodome; IP giải mã và xác thực ở thiết bị giá rẻ.
- Server chỉ nghe nhiễu; lật bit làm khung câm.
- Gom 2–4 khung mỗi lần `stream()` để phần cố định 3,31 ms mỗi lần truyền chiếm dưới 50 % thời gian link.
- Dùng `sounddevice` nếu đã cài, nếu không thì chỉ hiện dạng sóng. Không dùng `audioop` (Python 3.13 đã bỏ).

#### Mã hóa đường truyền cho thiết bị cũ (P3)

- Hộp kiểu MACsec giữa thiết bị cũ (đầu ghi, PLC) và mạng. SecTAG chứa số thứ tự gói làm bộ đếm IV; ICV là tag 16 B.
- IEEE 802.1AE lấy GCM-AES-128 làm cipher mặc định bắt buộc.
- Cần Ethernet trên kit, qua MSS (SGMII) hoặc PHY ngoài.
- Tham chiếu thương mại: IP MACsec của Xiphera trên PolarFire dùng 24 402 4LUT cho đường 1 Gbps.

### 4.4. Màn tổng kết (phím 0) và phụ lục (phím T)

**Tổng kết:**
- Số message IP đã xử lý và đã xác thực.
- Số tấn công bị chặn theo loại.
- 0 byte plaintext ra đám mây trong chế độ E2EE.
- "Cùng IP này đúng chuẩn của": TLS 1.3, QUIC, MLS/RCS, SRTP, MACsec, DLMS.

**Phụ lục:**
- Tài nguyên: 26 551 / 93 000 4LUT (28,5 %), 7 191 DFF, 1 / 308 LSRAM [kit].
- Timing: slack +9,809 ns ở 50 MHz; Fmax khoảng 98 MHz [ước tính].
- Ba tầng thông lượng: lõi 800 MB/s [thiết kế], engine 8,66 MB/s [RTL], UART 0,823 MB/s [kit].
- Bảng M1, bảng M2.
- SAME54: phần mềm 0,807 MB/s, bộ tăng tốc trên chip 14,471 MB/s [ngoài].
- Giới hạn của IP.
- Mỗi số mang nhãn [kit], [RTL], [thiết kế], [PC], [ngoài] hoặc [ước tính].

**Câu hỏi khó hội đồng có thể đặt:** "Đi hết đường demo, IP chậm hơn bộ tăng tốc của một vi điều khiển rẻ?"
- Đúng vậy: engine xử lý 8,66 MB/s, còn SAME54 đạt 14,47 MB/s.
- Cổ chai là wrapper xử lý từng byte và đường UART; lõi xử lý 16 byte mỗi clock. M1 đã đo: 94 block hơn 1 block đúng 93 clock, tức 1 block mỗi clock [RTL].
- Sửa wrapper nằm ở P3.

### 4.5. Số đo mới (không sửa RTL của IP)

| Mã | Việc | Mức |
|---|---|---|
| M1 | Testbench `tb_core_latency` lái trực tiếp `RTL/AES_GCM.sv`, theo đúng trình tự bắt tay của `aes_gcm_engine`. Đếm clock mỗi message cho 1, 7, 8, 15 và 94 block, khi đổi key và khi giữ key. Kiểm tag theo vector NIST và theo `gcm_model` | P0 |
| M2 | `openssl speed -evp aes-128-gcm`, bật và tắt AES-NI (`OPENSSL_ia32cap`); nếu không có openssl thì đo bằng pycryptodome | P1 |
| M3 | SmartPower cho `aes128_uart_12m_top` ở 50 MHz | P2 |
| M4 | Build thử ở 100 MHz để có Fmax thật | P2 |

Kết quả ghi vào `output/showcase/measurements.json`; màn phụ lục đọc từ file này.

**Kết quả M1 (đã đo, [RTL]):**
- Lõi nhận đúng 1 block mỗi clock: 94 block hơn 1 block đúng +93 clock, cả khi đổi key (127 so với 34 clock) lẫn khi giữ key (113 so với 20 clock).
- Mỗi message tốn thêm **19 clock** khi chỉ nạp IV (lõi đứng riêng, giữ key) và **33 clock** khi nạp lại key. Block AAD tính thêm 1 clock.
- `aes_gcm_engine` hiện tại luôn nạp lại key mỗi message và giới hạn 15 block mỗi message, nên số thực của engine là +33 clock. Số 94 block và số giữ key là số của riêng lõi.

### 4.6. Cấu trúc code

- **Lệnh mới:** `python realtime_env/main.py showcase`, và mục "4 Showcase" trong menu. Chạy được với `--sim model` và `--sim emu`; không nhận `--sim rtl`, vì showcase cần thời gian thực.
- **Gói mới `host/showcase/`:**

| File | Nội dung |
|---|---|
| `frame.py` | Khung chung, thông tin firmware, niêm phong và mở bằng thư viện chuẩn hoặc bằng IP |
| `nonce.py` | Bộ đếm; cửa sổ chống phát lại |
| `attacker.py` | Lật bit, ghi lại gói cũ, hàng đợi yêu cầu tấn công |
| `metrics.py` | Bộ đếm tấn công bị chặn; phần trăm so với công suất |
| `shell.py` | Cửa sổ duy nhất, chuyển cảnh bằng phím |
| `scene_camera.py`, `scene_meter.py`, `scene_firmware.py` | Các cảnh P0 và P1 |
| `screens.py` | Màn tổng kết và màn phụ lục |

- **Sửa nhỏ code có sẵn:**
  - `host/camera.py`: thêm móc `tap` và `accept` vào `FrameStream`, trường `Encrypted.attack`, `Stats.refused`, `FrameStream.next_iv`.
  - `host/camera_view.py`: `FrameResult.reason`, tham số `labels` cho `View`.
  - `host/cli.py` và `host/menu.py`: lệnh `showcase`.
- **Phụ thuộc:** không thêm thư viện cho P0 và P1. P2 thêm `sounddevice` dạng tùy chọn.

## 5. Mức ưu tiên và lịch

| Mức | Phần | Giờ |
|---|---|---|
| **P0**, trước 04/12 | Nền móng và cửa sổ chuyển cảnh | 6 |
| P0 | Cảnh camera | 10 |
| P0 | Cảnh lưu trữ an toàn (nâng từ P2 ngày 29/11) | 6 |
| P0 | Cảnh cuộc gọi (nâng từ P2 ngày 29/11) | 8–10 |
| P0 | M1, màn phụ lục, màn tổng kết | 6 |
| P0 | Kịch bản thuyết trình và bảng số liệu (`showcase.md`) | 2 |
| **P1**, trong tuần nếu kịp | Cảnh firmware; tấn công giả lệnh của công tơ; M2 | 6 |
| **P2**, ngay sau 04/12 | Cảnh công tơ (hạ từ P0 ngày 29/11: code đã xong, tổng duyệt trên kit và phần thuyết trình làm sau); M3 và M4 | khoảng 4 |
| **P3**, sau buổi demo | Mã hóa đường truyền qua Ethernet; RTL hỗ trợ độ dài lẻ; wrapper 1 byte mỗi clock hoặc AXI; kênh nạp khóa; chống phát lại trong phần cứng; so sánh với U54 | Lớn |

| Ngày | Việc |
|---|---|
| 28/11 | Nền móng và cửa sổ chuyển cảnh |
| 29/11 | Cảnh camera |
| 30/11 | Camera chạy 1 000 khung trên kit; bắt đầu cảnh công tơ |
| 01/12 | Cảnh công tơ xong trên kit |
| 02/12 | M1, màn phụ lục, màn tổng kết. **P0 xong phần code** |
| 03/12 | Tổng duyệt P0 hai lần; cảnh firmware |
| 04/12 | Firmware trên kit, giả lệnh, M2; tổng duyệt cuối; kịch bản và README |

**Đổi ưu tiên 29/11/2026** (theo yêu cầu): cảnh lưu trữ và cảnh cuộc gọi lên P0, làm ngay; cảnh công tơ xuống P2. Không cắt phần nào: cảnh công tơ vẫn chạy được ở phím 2.

Nếu trễ, P0 vẫn phải xong trước 04/12. Phần P1 chưa làm được chuyển lên đầu danh sách P2, không bỏ. Đường lùi riêng của P0: chế độ "không mã hóa" của camera hiện bằng nhãn trên khung giữa thay vì thực sự bỏ qua IP.

## 6. Kiểm chứng

- **pytest:** `python -m pytest realtime_env/tests -q` xanh, gồm test mới cho:
  - khung tin;
  - bộ đếm và cửa sổ chống phát lại;
  - các kiểu tấn công;
  - từng cảnh;
  - cửa sổ chuyển cảnh, vẽ được khi không có màn hình;
  - đọc số đo.
- **Không cần kit:** `showcase --sim model` và `--sim emu` chạy hết các cảnh đã làm.
- **Trên kit (`uart12m`):**
  - Camera 1 000 khung, 0 lỗi tag khi không tấn công.
  - Mỗi tấn công bị chặn 100 % và đếm đúng.
  - Lệnh công tơ và firmware được IP trả `VERIFY_PASS` hoặc `VERIFY_FAIL` đúng như mong đợi.
  - Log không có IV nào lặp.
  - Số trên màn tổng kết khớp với log.
- **M1:** bảng clock mỗi message lưu cùng log QuestaSim.
- **Số liệu:** mỗi con số trên slide và màn hình truy được về một dòng trong Phụ lục C, có ngày nguồn.

---

## Phụ lục A: ý tưởng "E2EE của Messenger xuống phần cứng"

| Đặt IP ở đâu | Khả thi? | Cải thiện gì |
|---|---|---|
| Server của Meta | Không: E2EE nghĩa là server không có khóa. Messenger bật E2EE mặc định cho chat và gọi 1:1 từ 12/2023 | Phần server có làm là TLS, và đã được offload xuống card mạng: tài liệu NVIDIA và NetApp hiện hành cho thấy card mạng mã hóa AES-128/256-GCM cho TLS 1.2 và 1.3. Ví dụ có số (2021): Netflix phục vụ 400 Gb/s mỗi server nhờ mã hóa TLS trên NIC |
| Điện thoại | Được nhưng thừa | Theo tài liệu Android, máy có ARMv8 Crypto Extensions hoặc AES-NI thì AES đã nhanh; chỉ máy không có lệnh AES (ví dụ Cortex-A7) mới phải dùng Adiantum |
| Thiết bị không có CPU mạnh | Có | Bật được E2EE nơi chưa có; CPU không tốn gì; thời gian cố định; khóa nằm trong phần cứng |

- WhatsApp có hơn 3 tỷ người dùng mỗi tháng (quý 1/2025) và mã hóa nội dung tin bằng AES-256-CBC kèm HMAC-SHA256.
- Con số chính thức gần nhất về lượng tin là khoảng 100 tỷ tin mỗi ngày (10/2020), tức khoảng 1,16 triệu tin mỗi giây.
- Một tin 100 B là 7 block dữ liệu cộng 1 block AAD. M1 đo tin này tốn 41 clock khi nạp lại key (7 + 1 + 33), tức 0,82 µs ở 50 MHz: khoảng 1,22 triệu tin mỗi giây [RTL], **riêng lõi cùng bắt tay nạp key, chưa kể wrapper và UART (engine 8,66 MB/s)**. Để so: WhatsApp xử lý khoảng 1,16 triệu tin mỗi giây trên toàn hệ thống (số của 10/2020). Số này không nói rằng engine hiện tại nhanh như vậy (engine thật thấp hơn nhiều). Ý chính: 1,16 triệu tin mỗi giây của WhatsApp trải trên hàng tỷ điện thoại, nên mỗi máy chỉ mã hóa rất ít tin mỗi giây và CPU đã có lệnh AES; tốc độ mã hóa không phải điểm nghẽn của E2EE trên điện thoại, và một lõi IP nhỏ cũng không phải yếu tố giới hạn.
- RFC 9420 §17.1: "The mandatory-to-implement cipher suite for MLS 1.0 is MLS_128_DHKEMX25519_AES128GCM_SHA256_Ed25519".
- iOS 26.5 (11/05/2026) bật E2EE cho RCS giữa iPhone và Android (nhãn beta, cần nhà mạng ở cả hai đầu).

## Phụ lục B: hồ sơ IP

| Thông số | Giá trị | Nhãn |
|---|---|---|
| Tài nguyên `aes128_uart_12m_top` | 26 551 4LUT (28,5 % của 93 000 LE), 7 191 DFF, 1 / 308 LSRAM | [kit] |
| Clock | 50 MHz, slack +9,809 ns, Fmax khoảng 98 MHz | [kit] / [ước tính] |
| Lõi | 1 block 128 bit mỗi clock, 800 MB/s = 6,4 Gbps | [thiết kế], M1 xác nhận |
| Engine / `uart12m` | 8,66 MB/s / 0,823 MB/s, cộng 3,31 ms mỗi lần truyền | [RTL] / [kit] |
| SAME54 (Cortex-M4F 120 MHz) | Phần mềm 0,807 MB/s; bộ tăng tốc trên chip 14,471 MB/s | [ngoài] |
| Xiphera trên PolarFire | AES-256-GCM tốc độ cao: 44 581 4LUT (biến thể AES-256 của bạn: 33 412, tính cả UART). MACsec cho 1 Gbps: 24 402 4LUT | [ngoài] |
| Chỗ trống trên chính chip | MPFS095T không có hậu tố S nên không có User Cryptoprocessor | [ngoài] |

## Phụ lục C: số liệu đã rà soát

✓ là nguồn trong 2 năm gần đây. ⏳ là nguồn cũ hơn, chỉ dùng vì không có nguồn mới tương đương.

| # | Số liệu | Giá trị | Nguồn | |
|---|---|---|---|---|
| 1 | Camera Việt Nam lộ hình | Hơn 800 000; khoảng 360 000 (45 %) có lỗ hổng | Bộ TT&TT, số liệu tính đến 05/2024, đăng 08/2024. Chưa có số quốc gia mới hơn | ⏳ |
| 2 | Nguyên nhân lộ hình | Mật khẩu yếu hoặc mặc định, không cập nhật phần mềm, thiết bị rẻ không rõ nguồn gốc | Công an, qua CafeF 04/2025; cảnh báo tiếp 04/2026 | ✓ |
| 3 | Mua bán clip camera | Tạm giữ một nghi phạm gom video từ camera gia đình bị hack trên các nhóm Telegram (Tuổi Trẻ, 01/2025). Vụ hack camera khách sạn, bán quyền truy cập qua 3 nhóm Telegram, theo Điều 289 BLHS (Thư Viện Pháp Luật, 05/2025). Quyền xem camera bán theo gói 150 000–800 000 đồng (Nhân Dân) | Báo chí, bản án | ✓ |
| 4 | Camera nhập khẩu | Hơn 16 triệu trong khoảng 5 năm; Trung Quốc 96,3 % | Tổng cục Hải quan, qua dự thảo QCVN 08/2024 | ⏳ |
| 5 | Tấn công nhà thông minh | Trung bình 22 thiết bị và 29 cuộc tấn công mỗi ngày (năm 2024 là 10); 13,6 tỷ cuộc tấn công IoT phân tích trên 6,1 triệu nhà | Bitdefender và NETGEAR, 10/2025 | ✓ |
| 6 | Quy chuẩn camera | QCVN 11:2026/BCA (Thông tư 48/2026/TT-BCA, hiệu lực 01/07/2026) thay QCVN 135:2024/BTTTT. Yêu cầu 2.2.1: mật mã an toàn cho kênh giao tiếp. QCVN 135 còn yêu cầu dùng mật mã khi cập nhật và kiểm tra toàn vẹn | Trang pháp luật 2025–2026; nên trích Công báo | ✓ |
| 7 | Botnet IoT | Bốn botnet nhiễm hơn 3 triệu thiết bị, phần lớn webcam, DVR, router; Aisuru gây khoảng 200 000 vụ DDoS | Bộ Tư pháp Mỹ, 19/03/2026 | ✓ |
| 8 | DDoS | Kỷ lục 31,4 Tbps; số vụ DDoS năm 2025 tăng 121 % | Cloudflare, báo cáo quý 4/2025, đăng 02/2026 | ✓ |
| 9 | Thiết bị rủi ro | Đầu ghi NVR đứng thứ 4 trong các loại IoT rủi ro nhất (đứng thứ 1 năm 2025) | Forescout, 03/2026 | ✓ |
| 10 | Thất thoát điện | Ấn Độ: 15,04 % (năm tài chính 2024-25), gồm cả tổn thất kỹ thuật lẫn thương mại; một trả lời tại Quốc hội Ấn Độ ghi 16,16 %. Brazil 2025: tổn thất phi kỹ thuật 45 TWh, bằng 7,1 % điện năng đưa vào lưới | Bộ Điện lực Ấn Độ, 01/2026; báo chí Brazil dẫn ANEEL, số liệu năm 2025 | ✓ |
| 11 | Thất thoát toàn cầu | Khoảng 80–100 tỷ USD/năm | Northeast Group 2017, nhắc lại trong bài báo 2026; chỉ là cấp độ ước lượng | ⏳ |
| 12 | Công tơ thông minh | Khoảng 1,42 tỷ công tơ điện cuối 2025, phủ khoảng 55 % hộ | Transforma Insights, 03/2026 | ✓ |
| 13 | Điện ở Việt Nam | EVN báo phủ 100 % công tơ đo xa; 99,85 % hộ có điện; EVNNPC tổn thất 3,54 % (2025) | Báo chí, 01/2026 | ✓ |
| 14 | DLMS Security Suite 0 | AES-GCM-128; phần lớn công tơ đạt chứng nhận DLMS UA hỗ trợ suite này | SciTePress 2023; Gurux (tài liệu hiện hành) | ⏳ |
| 15 | Chuẩn dùng AES-128-GCM | RFC 8446 §9.1 (TLS 1.3), RFC 9420 §17.1 (MLS), RFC 7714 (SRTP), RFC 9001 §5 (QUIC), IEEE 802.1AE (MACsec), DLMS Suite 0 | Văn bản chuẩn gốc; đã đọc nguyên văn các RFC | Chuẩn |
| 16 | Lộ dữ liệu | Trung bình 4,99 triệu USD mỗi vụ (+12 %); y tế 6,64 triệu; năng lượng 5,2 triệu | IBM, 07/2026 | ✓ |
| 17 | Luật Bảo vệ dữ liệu cá nhân | Luật 91/2025/QH15, hiệu lực 01/01/2026. Phạt tới 5 % doanh thu năm trước (ví dụ vi phạm chuyển dữ liệu ra nước ngoài) hoặc tới 3 tỷ đồng | Báo chí, 2025 | ✓ |
| 18 | Lừa đảo trực tuyến | Năm 2025: khoảng 4 200 vụ, khoảng 8 000 tỷ đồng (A05, phát biểu 05/2026). Năm 2024: 18 900 tỷ đồng (khảo sát NCA, 12/2024). Mã hóa không ngăn được lừa đảo mạo danh | Cơ quan nhà nước, khảo sát | ✓ |
| 19 | E2EE | Messenger mặc định từ 12/2023; WhatsApp hơn 3 tỷ người dùng (quý 1/2025); iOS 26.5 bật E2EE cho RCS (05/2026) | Báo chí, Apple Newsroom | ✓ (Messenger là mốc sự kiện) |
| 20 | Lượng tin WhatsApp | Khoảng 100 tỷ tin mỗi ngày | Meta, 10/2020; chưa có số chính thức mới hơn | ⏳ |
| 21 | Offload TLS | Card mạng mã hóa AES-GCM cho TLS 1.2 và 1.3 | Tài liệu NVIDIA DOCA và NetApp ONTAP (hiện hành); số Netflix 400 Gb/s từ 2021 | ✓ / ⏳ |
| 22 | Xe điện Việt Nam | VinFast bàn giao 175 099 ô tô điện năm 2025; V-Green hơn 150 000 cổng sạc | Báo Đầu tư, 01/2026 | ✓ |
| 23 | Lỗ hổng xe và bộ sạc | 76 zero-day trên bộ sạc xe điện và hệ thống thông tin giải trí trên xe | Pwn2Own Automotive, 01/2026 | ✓ |
| 24 | Thiết bị IoT toàn cầu | 21,1 tỷ (2025), 39 tỷ (2030) | IoT Analytics, 10/2025 | ✓ |
| 25 | Trễ cuộc gọi | Trần quy hoạch 400 ms; các bản trước nêu dưới 150 ms thì đa số ứng dụng không bị ảnh hưởng | ITU-T G.114 | Chuẩn |

## Phụ lục D: hướng ứng dụng ngoài E2EE

| Hướng | Tính chất dùng | Mức | Ghi chú |
|---|---|---|---|
| Cập nhật firmware an toàn | Toàn vẹn, bí mật, chống hạ cấp | P1 | Khớp yêu cầu cập nhật trong QCVN. Sản phẩm thật cần thêm chữ ký số |
| Lệnh điều khiển có xác thực | Toàn vẹn, chống phát lại | P0 (cảnh công tơ) | Không chống được tấn công chuyển tiếp tín hiệu (relay) |
| Lưu trữ an toàn | Bí mật, toàn vẹn của từng đoạn ghi | P2 | Ổ đĩa thường dùng XTS; GCM hợp với lưu theo đoạn hoặc theo file |
| Mã hóa đường truyền cho thiết bị cũ | Bí mật và toàn vẹn từng chặng | P3 | Cách chứng minh tốc độ lõi tốt nhất |
| Trạm sạc xe điện | Lệnh có xác thực | Chưa chọn | Xem dòng 22–23 Phụ lục C |

## Phụ lục E: nguồn

- **Camera, Việt Nam:**
  - 800 000 camera: [VnExpress, 08/2024](https://vnexpress.net/noi-lo-tu-hon-800-nghin-camera-giam-sat-bi-lo-o-viet-nam-4786233.html)
  - Nguyên nhân lộ hình: [CafeF, 04/2025](https://cafef.vn/cong-an-chi-ra-nguyen-nhan-gay-lo-lot-hinh-anh-doi-song-rieng-tu-tu-he-thong-camera-quan-sat-188250423143645649.chn), [CafeF, 04/2026](https://cafef.vn/canh-bao-dac-biet-den-tat-ca-nhung-ai-dang-lap-camera-giam-sat-188260404112722365.chn)
  - Mua bán clip: [Tuổi Trẻ, 01/2025](https://tuoitre.vn/thu-doan-cua-nghi-pham-lay-clip-nong-tren-hoi-telegram-de-tong-tien-phu-nu-20250115092714001.htm), [Thư Viện Pháp Luật, 05/2025](https://thuvienphapluat.vn/banan/tin-tuc/hack-camera-khach-san-de-ban-clip-nhay-cam-bi-phat-bao-nhieu-nam-tu-15923.html), [Nhân Dân](https://nhandan.vn/ocop/video-nguy-co-camera-gia-dinh-thanh-cong-cu-phat-tan-clip-nhay-cam-post898642.html)
  - Camera nhập khẩu: [Znews, 08/2024](https://znews.vn/hon-96-camera-giam-sat-tai-viet-nam-nhap-tu-trung-quoc-post1494380.html)
  - Quy chuẩn: [QCVN 11:2026/BCA (LuatVietnam)](https://luatvietnam.vn/an-ninh-quoc-gia/qcvn-112026-bca-thiet-bi-camera-giam-sat-yeu-cau-an-ninh-mang-434447-d3.html), [Thư Viện Pháp Luật](https://thuvienphapluat.vn/chinh-sach-phap-luat-moi/vn/ho-tro-phap-luat/chinh-sach-moi/114893/qcvn-11-2026-bca-quy-chuan-camera-giam-sat-moi-nhat), [Soha, 06/2026](https://soha.vn/tu-1-7-tat-ca-nguoi-dan-dung-camera-giam-sat-can-chu-y-11-yeu-cau-ky-thuat-cua-bo-cong-an-198260603004739453.htm), [QCVN 135:2024](https://thuvienphapluat.vn/TCVN/Dien-dien-tu/QCVN-135-2024-BTTTT-Camera-giam-sat-giao-thuc-Internet-yeu-cau-an-toan-thong-tin-921429.aspx)
- **IoT, botnet, rủi ro:** [Bitdefender và NETGEAR, 10/2025](https://www.bitdefender.com/en-us/news/new-bitdefender-and-netgear-report-reveals-rising-threats-across-the-connected-home-landscape), [Bộ Tư pháp Mỹ, 03/2026](https://www.justice.gov/usao-ak/pr/authorities-disrupt-worlds-largest-iot-ddos-botnets-responsible-record-breaking-attacks), [Cloudflare Q4/2025](https://blog.cloudflare.com/ddos-threat-report-2025-q4/), [Forescout, 03/2026](https://www.forescout.com/press-releases/forescouts-2026-riskiest-connected-devices-report-highlights-11-new-device-types-as-network-infrastructure-surpasses-endpoints-in-overall-risk/), [IoT Analytics, 10/2025](https://iot-analytics.com/number-connected-iot-devices/)
- **Điện:**
  - Thất thoát: [Ấn Độ, Saur Energy](https://www.saurenergy.com/solar-energy-news/india-reduces-atc-losses-to-1616-in-fy25-power-ministry-10894965), [Ấn Độ, The Tribune](https://www.tribuneindia.com/news/business/power-distribution-cos-record-positive-pat-after-years-of-losses-minister-manohar-lal/), [Brazil, Canal Solar](https://canalsolar.com.br/en/a-sixth-energy-injected-network-lost-stolen/), [Northeast Group 2017](https://prnewswire.com/news-releases/96-billion-is-lost-every-year-to-electricity-theft-300453411.html)
  - Công tơ, EVN: [Transforma Insights, 03/2026](https://transformainsights.com/news/smart-meter-installations-forecast), [SGGP, 01/2026](https://www.sggp.org.vn/nam-2026-nguoi-dan-tra-cuu-tien-dien-hang-ngay-chi-can-1-app-post835753.html), [EVNNPC (VOV)](https://vov.vn/doanh-nghiep/cong-nghe-so-giup-evnnpc-keo-giam-ton-that-dien-nang-post1312774.vov)
  - DLMS: [Gurux DLMS](https://www.gurux.fi/Gurux.DLMS.Secure), [SciTePress 2023](https://www.scitepress.org/Papers/2023/118253/118253.pdf)
- **Chuẩn:** [RFC 8446](https://www.rfc-editor.org/rfc/rfc8446.html), [RFC 9420](https://www.rfc-editor.org/rfc/rfc9420.html), [RFC 7714](https://www.rfc-editor.org/rfc/rfc7714.html), [RFC 9001](https://www.rfc-editor.org/rfc/rfc9001.html), [IEEE 802.1AEbn](https://1.ieee802.org/security/802-1aebn/), [ITU-T G.114](https://www.itu.int/dms_pubrec/itu-t/rec/g/T-REC-G.114-200305-I!!SUM-HTM-E.htm)
- **Dữ liệu, pháp lý:** [IBM, 07/2026](https://newsroom.ibm.com/2026-07-29-ibm-study-one-in-four-malicious-breaches-are-ai-enabled,-costing-companies-6-million-on-average?lnk=hpln1id), [Luật Bảo vệ dữ liệu cá nhân (VnEconomy)](https://vneconomy.vn/xam-pham-du-lieu-ca-nhan-co-the-bi-phat-toi-da-den-5-doanh-thu-nam-lien-ke.htm), [A05, 05/2026](https://daibieunhandan.vn/pho-cuc-truong-a05-bo-cong-an-bao-ve-nguoi-dung-la-bao-ve-dong-mau-cua-kinh-te-so-10416937.html), [NCA, 12/2024](https://tuoitre.vn/nguoi-viet-mat-18-900-ti-dong-vi-bi-lua-dao-trong-nam-2024-20241216095908927.htm)
- **E2EE và offload:**
  - Messenger: [MacRumors, 12/2023](https://macrumors.com/2023/12/07/facebook-messenger-end-to-end-encryption)
  - WhatsApp: [3 tỷ người dùng (TechCrunch)](https://techcrunch.com/?p=3001817), [Whitepaper](https://www.whatsapp.com/security/WhatsApp-Security-Whitepaper.pdf), [100 tỷ tin, 2020](https://techcrunch.com/2020/10/29/whatsapp-is-now-delivering-roughly-100-billion-messages-a-day/)
  - RCS: [Apple Newsroom, 05/2026](https://www.apple.com/newsroom/2026/05/end-to-end-encrypted-rcs-messaging-begins-rolling-out-today-in-beta/)
  - Android, Adiantum: [Android docs](https://source.android.com/security/encryption/adiantum?hl=en)
  - Offload TLS: [NVIDIA DOCA, kTLS](https://networking-docs.nvidia.com/doca/sdk/ktls-offloads), [NetApp ONTAP](https://docs.netapp.com/us-en/ontap/networking/configure-tls-offload.html), [Netflix 2021](https://people.freebsd.org/~gallatin/talks/euro2021.pdf)
- **Xe điện:** [VinFast (Báo Đầu tư, 01/2026)](https://baodautu.vn/vinfast-lap-ky-luc-ban-giao-175099-xe-o-to-dien-tai-viet-nam-nam-2025-d489995.html), [Pwn2Own 2026 (Trend Micro)](https://www.trendmicro.com/pl_pl/research/26/a/pwn2own-researchers-earn-1-million-for-76-zero-days.html)
- **Phần cứng:** [Oryx SAME54](https://www.oryx-embedded.com/benchmark/microchip/crypto-same54.html), [PolarFire SoC Product Overview](https://www.microchip.com/content/dam/mchp/documents/FPGA/ProductDocuments/ProductBrief/PolarFire-SoC-Product-Overview-60001656.pdf), [Microchip, tài nguyên MPFS095](https://onlinedocs.microchip.com/oxy/GUID-A24E5843-5F7D-4E27-982B-8490F03A92EB-en-US-8/GUID-C96FDC61-DCBB-42A8-9C70-0DD5759619FE.html), [Microchip XIP1113H](https://www.microchip.com/en-us/products/fpgas-and-plds/ip-core-tools/xip1113h)
