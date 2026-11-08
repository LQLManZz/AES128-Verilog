# Kịch bản lời dẫn — AES-GCM IP Core explainer

Tổng thời lượng: **12:49.66** · 29 cảnh · 1920×1080 · 30 fps · không voice-over.

Video không có giọng đọc: toàn bộ lời dẫn hiển thị thành caption động ở cuối màn hình, hiện từng từ.
Thời lượng mỗi caption tính theo tốc độ đọc: `max(3.0 s, 1.1 s + 0.29 s × số từ)` cộng thời gian giữ thêm ở các cảnh có code/sơ đồ dày.

## MỞ ĐẦU

### 00 · (màn hình tiêu đề)  `00:00.00 – 00:14.17`

- `00:01.40` Video này giải thích dự án AES-GCM IP Core: từ thuật toán, thiết kế RTL đến chạy thật trên FPGA.
- `00:08.30` Video gồm bốn phần, đi từ thuật toán đến hệ thống chạy thật.

## PHẦN 1 · AES-GCM CƠ BẢN

### 01 · Vì sao cần AES-GCM?  `00:14.17 – 00:35.65`

- `00:15.07` Gửi dữ liệu qua mạng luôn có hai nỗi lo.
- `00:19.07` Thứ nhất: người khác có thể đọc trộm nội dung.
- `00:23.07` Thứ hai: gói tin bị sửa trên đường đi mà bên nhận không hề biết.
- `00:28.52` AES-GCM giải quyết cả hai trong một lượt: mã hóa + xác thực — gọi là AEAD.

### 02 · Tham số đặc trưng  `00:35.65 – 01:08.32`

- `00:36.55` Năm tham số cần nắm trước khi đi vào thiết kế.
- `00:40.84` Key 128 hoặc 256 bit: bí mật dùng chung — độ dài quyết định AES-128 hay AES-256.
- `00:46.87` IV 96 bit: số dùng một lần cho mỗi thông điệp.
- `00:51.16` Dữ liệu được xử lý theo khối 128 bit (16 byte).
- `00:55.45` AAD: dữ liệu đi kèm, không bị mã hóa nhưng vẫn được bảo vệ chống sửa — ví dụ header gói tin.
- `01:02.93` Tag 128 bit: “con dấu” xác thực gửi kèm bản mã.

### 03 · AES: mã hóa khối  `01:08.32 – 01:30.88`

- `01:09.22` Nền tảng là AES: mã hóa từng khối 16 byte, xếp thành ma trận 4 × 4 gọi là state.
- `01:16.12` Mỗi vòng gồm 4 bước: SubBytes, ShiftRows, MixColumns, AddRoundKey.
- `01:24.33` AES-128 chạy 10 vòng, AES-256 chạy 14 vòng; mỗi vòng dùng một round key riêng.

### 04 · Chế độ CTR: biến AES thành mã dòng  `01:30.88 – 01:55.84`

- `01:31.78` GCM dùng AES ở chế độ CTR (Counter): AES không mã hóa trực tiếp dữ liệu.
- `01:37.52` AES mã hóa các khối bộ đếm IV ‖ counter để sinh ra keystream.
- `01:42.68` Bản mã = Plaintext XOR keystream. Các khối độc lập nên phần cứng chạy song song được.
- `01:48.71` Giải mã chỉ cần XOR lại với đúng keystream đó: cùng một mạch cho cả hai chiều.

### 05 · GHASH và Authentication Tag  `01:55.84 – 02:26.51`

- `01:56.74` Phần xác thực dùng hàm băm GHASH: phép nhân trong trường Galois GF(2¹²⁸).
- `02:01.61` Khóa băm H = AES_K(0¹²⁸): mã hóa một khối toàn bit 0.
- `02:06.19` Lần lượt nạp AAD, Ciphertext rồi khối độ dài: X ← (X ⊕ khối) · H.
- `02:13.93` J0 = IV ‖ 0³¹1, và Tag = GHASH ⊕ AES_K(J0).
- `02:18.22` Bên nhận tính lại Tag: chỉ lệch 1 bit dữ liệu là Tag khác hoàn toàn → phát hiện giả mạo.

### 06 · Quy tắc sống còn  `02:26.51 – 02:46.89`

- `02:27.41` Quy tắc sống còn của GCM: không bao giờ dùng lại cặp Key + IV.
- `02:32.86` Lặp IV → cùng keystream → C1 ⊕ C2 = P1 ⊕ P2: lộ nội dung.
- `02:38.60` Tệ hơn, có thể giải ra H và tự ký Tag giả. Vì vậy host Python tăng IV cho từng chunk.

## PHẦN 2 · KIẾN TRÚC TỔNG THỂ

### 07 · AES_GCM.sv: ba khối lớn  `02:46.89 – 03:12.21`

- `02:47.79` Top module AES_GCM.sv ghép ba khối lớn.
- `02:50.92` AES_CTR: mở rộng khóa, sinh keystream và mã hóa dữ liệu theo pipeline.
- `02:55.79` TagProcessing: tính GHASH, tạo Tag và so sánh khi giải mã.
- `03:00.08` CU: máy trạng thái phát các tín hiệu ready và điều phối toàn phiên.
- `03:05.24` AES_CTR chuyển cho TagProcessing ba giá trị: H, E = AES(J0) và CT.

### 08 · Một pipeline, ba nhiệm vụ  `03:12.21 – 03:37.80`

- `03:13.11` Điểm then chốt: chỉ một pipeline AES phục vụ cả ba việc.
- `03:17.69` Mỗi khối đi kèm nhãn data_type 2 bit, chạy song song qua từng tầng.
- `03:22.85` 01: khối 0 → ra H.  10: bộ đếm → ra keystream.  11: J0 → ra E.
- `03:30.38` Ở cuối pipeline, nhãn quyết định kết quả đi về đâu — không cần thêm lõi AES nào.

### 09 · Thông lượng, Key Reuse, 128 vs 256  `03:37.80 – 03:58.04`

- `03:38.70` Pipeline nhận 1 khối 128 bit mỗi chu kỳ clock.
- `03:42.70` finish_reset xóa trạng thái thông điệp nhưng giữ round key và H → Key Reuse: đổi IV là chạy tiếp.
- `03:50.20` Bản 256 bit chỉ thay KeyExpansion_256 và pipeline 14 vòng — giao diện ngoài giữ nguyên.

## PHẦN 3 · THIẾT KẾ TỪNG MODULE

### 10 · KeyExpansion: sinh round key  `03:58.04 – 04:28.92`

- `03:58.94` KeyExpansion sinh các round key từ cipher key — mỗi chu kỳ một khóa.
- `04:04.10` Word cuối w3 đi qua GFunction: RotWord → SubWord → AddRcon (hằng số vòng).
- `04:09.26` 4 word mới tạo bằng chuỗi XOR nối tiếp — đúng bốn dòng assign trong RTL.
- `04:16.50` Bộ đếm round_index chạy 0 → 9, ghi round_key[1..10], rồi bật expansion_finish.
- `04:22.08` Bản 256 bit: 15 round key, xen kẽ GFunction và chỉ SubWord, mất 13 chu kỳ.

### 11 · S-Box bằng mạch tổ hợp  `04:28.92 – 04:56.25`

- `04:29.82` S-Box không dùng bảng tra 256 ô mà được xây bằng mạch tổ hợp.
- `04:34.98` S-Box(x) = Affine( x⁻¹ trong GF(2⁸) ) — đúng định nghĩa toán học của AES.
- `04:40.43` Nghịch đảo 8 bit được hạ xuống trường hợp thành GF(((2²)²)²): chỉ còn các phép toán 4 bit.
- `04:48.25` Chuỗi Imp → S, C, X, Inv → ImpInv cho ít cổng logic hơn, góp phần giảm diện tích chip.

### 12 · AES_encryption: pipeline 12 tầng  `04:56.25 – 05:27.29`

- `04:57.15` AES_encryption trải các vòng AES thành 12 tầng thanh ghi nối tiếp.
- `05:01.73` Mỗi tầng AES_round: thanh ghi → SubBytes → ShiftRows → MixColumns → AddRoundKey(round_key[i]).
- `05:06.60` Mỗi chu kỳ một khối mới vào, khối cũ tiến một tầng → 1 khối/chu kỳ sau 12 chu kỳ trễ.
- `05:15.29` Vòng cuối bỏ MixColumns; AES_finish = 1 khi không tầng nào còn dữ liệu hợp lệ.
- `05:21.03` Khi khối keystream tới tầng 10, data_req lấy plaintext tương ứng ra khỏi FIFO.

### 13 · Sinh bộ đếm, J0 và FIFO dữ liệu  `05:27.29 – 05:58.79`

- `05:28.19` counter_generator ghép khối bộ đếm = IV ‖ (CTR + 1).
- `05:32.48` Khi CTR = 0, khối đó chính là J0 = IV ‖ 1: được chốt vào J0_register để cuối phiên tính E.
- `05:39.96` CTR tăng mỗi khi nạp dữ liệu; chạm 0xFFFFFFFF thì báo CTR_counter_overflow và CU ngừng nhận.
- `05:45.70` Plaintext chờ trong FIFO 16 × 129 bit: 128 bit dữ liệu + 1 cờ last.
- `05:51.44` Keystream ra khỏi pipeline đúng lúc plaintext ra khỏi FIFO: data_out = P ⊕ keystream.

### 14 · Bộ nhân GF(2¹²⁸) kiểu Karatsuba  `05:58.79 – 06:35.55`

- `05:59.69` Trái tim của GHASH: nhân 128 × 128 bit trong GF(2¹²⁸) — mạch tổ hợp, xong trong 1 chu kỳ.
- `06:06.59` Karatsuba: tách mỗi số thành nửa cao/thấp, chỉ cần 3 phép nhân nửa kích thước thay vì 4.
- `06:13.91` Đệ quy X128 → X64 → X32 → X16 → X8: còn 81 bộ nhân 8 bit thay vì 256.
- `06:21.81` Tích 256 bit được ReductionBlock rút gọn theo P(x) = x¹²⁸ + x⁷ + x² + x + 1.
- `06:28.42` GHASH.sv đảo thứ tự bit trước và sau bộ nhân để khớp quy ước bit của NIST.

### 15 · GHASH.sv và LengthBlockCounter.sv  `06:35.55 – 07:01.02`

- `06:36.45` GHASH.sv: một thanh ghi tích lũy ghash_out và một bộ nhân, cập nhật mỗi chu kỳ.
- `06:42.19` MUX chọn đầu vào theo thứ tự: AAD → CT → khối độ dài.
- `06:47.35` LengthBlockCounter cộng 16 cho mỗi khối (đếm byte), ghép thêm 3 bit 0 để đổi ra số bit.
- `06:54.47` Nạp xong khối độ dài → ghash_finish = 1, kết quả sẵn sàng cho Tag.

### 16 · TagProcessing: Tag và verify_pass  `07:01.02 – 07:25.04`

- `07:01.92` TagProcessing giữ ba thanh ghi: H_reg, E_reg và tag_ref_reg.
- `07:05.63` H_reg chỉ bị xóa khi nạp khóa mới — H được giữ lại giữa các thông điệp (Key Reuse).
- `07:12.24` Tag = ghash_out ⊕ E_reg. Khi giải mã: verify_pass = (Tag == tag_ref).
- `07:17.91` Mã hóa: GHASH nhận CT = P ⊕ keystream. Giải mã: CT chính là dữ liệu vào.

### 17 · CU: máy trạng thái 11 trạng thái  `07:25.04 – 08:04.24`

- `07:25.94` CU.sv là FSM 11 trạng thái điều khiển toàn bộ một phiên.
- `07:30.52` Mã hóa: nạp key → mở rộng khóa → chờ H → AAD → dữ liệu → chờ xử lý xong → FINISH.
- `07:41.29` Giải mã (mode = 1): thêm WAIT_TAG_REF và VERIFY_PASS để báo kết quả kiểm tra.
- `07:49.74` Chỉ nạp IV (Key Reuse) → nhảy thẳng từ IDLE; no_AAD → bỏ qua bước AAD.
- `07:57.98` FINISH phát finish → finish_reset xóa trạng thái thông điệp, sẵn sàng phiên mới.

## PHẦN 4 · REALTIME_ENV: PYTHON ↔ FPGA

### 18 · realtime_env: chạy IP trên kit thật  `08:04.24 – 08:30.20`

- `08:05.14` realtime_env đưa IP lên kit PolarFire SoC Discovery và điều khiển từ PC bằng Python.
- `08:10.59` Một điểm vào duy nhất: python main.py — menu chọn Camera, Ảnh hoặc Raw text.
- `08:16.04` Bốn đường truyền; mặc định là UART 12 Mbaud qua cổng USB-C của kit.
- `08:22.20` Chưa có kit? --sim model / rtl / emu: software model, QuestaSim, hoặc giả lập theo tốc độ đo được.

### 19 · Phía FPGA: aes_gcm_engine  `08:30.20 – 08:59.19`

- `08:31.10` Phía FPGA: aes_gcm_engine bọc lõi AES_GCM và không phụ thuộc đường truyền (UART hay SPI).
- `08:36.55` UART chạy ở 120 MHz từ PLL (10 xung/bit ở 12 Mbaud); lõi ở 50 MHz. Byte qua miền clock bằng toggle synchronizer.
- `08:45.32` RX FIFO 2048 byte cho phép PC gửi liền nhiều message mà không phải chờ từng ACK.
- `08:51.35` packet_parser tách gói → FSM nạp Key/IV/AAD/PT vào lõi → packet_builder đóng gói Ciphertext, Tag, Verify.

### 20 · Giao thức nhị phân  `08:59.19 – 09:30.44`

- `09:00.09` Giao thức nhị phân đơn giản: [CMD] [LENGTH] [PAYLOAD], giá trị mật mã gửi byte cao trước.
- `09:06.12` Lệnh từ PC: nạp Key, IV, AAD, Plaintext, Tag tham chiếu, rồi START_ENCRYPT hoặc START_DECRYPT.
- `09:12.57` FPGA trả: ACK, 0x90 CIPHERTEXT, 0x91 AUTH_TAG, 0x92 VERIFY_RESULT, hoặc mã lỗi 0xE0–0xE2.
- `09:18.44` Mỗi message tối đa 15 khối = 240 byte: LENGTH chỉ có 8 bit.
- `09:23.60` Giải mã sai Tag → FPGA giữ lại plaintext, chỉ trả AUTH_TAG và VERIFY = 0x00.

### 21 · Python cơ bản: đóng gói một packet  `09:30.44 – 09:55.13`

- `09:31.34` Bắt đầu với host/protocol.py: nơi định nghĩa opcode và cách đóng gói.
- `09:35.92` build_packet: bytes([cmd, length]) tạo 2 byte đầu, dấu + nối thêm payload.
- `09:41.50` Ví dụ gói LOAD_IV: 02 0C + 12 byte IV.
- `09:46.50` parse_packets làm ngược lại: đọc 2 byte đầu, cắt đúng LENGTH byte payload, lặp đến hết luồng.

### 22 · Chia dữ liệu lớn thành nhiều thông điệp  `09:55.13 – 10:27.12`

- `09:56.03` host/framing.py: dữ liệu lớn (ảnh, khung video) được chia thành các chunk 240 byte.
- `10:01.19` List comprehension cắt dữ liệu: data[i : i + 240] với i = 0, 240, 480, …
- `10:07.22` Mỗi chunk là một thông điệp GCM riêng, IV riêng: advance_iv cộng chỉ số chunk vào 32 bit cuối.
- `10:13.83` AAD chỉ đi cùng chunk đầu; chunk cuối được zero_pad cho đủ khối 16 byte.
- `10:19.28` Kết quả là danh sách gói: KEY, rồi lặp IV → (AAD) → PLAINTEXT → START_ENCRYPT.

### 23 · Gửi theo cửa sổ & thư viện từng đường truyền  `10:27.12 – 10:56.90`

- `10:28.02` host/links.py không gửi một gói rồi đứng chờ: tối đa 32 message được “bay” cùng lúc.
- `10:33.76` Riêng UART: phản hồi chưa đọc không vượt 1900 byte — vì FT4232HL chỉ đệm 2 KB và không có flow control.
- `10:42.24` Mỗi đường truyền một thư viện: pyserial (UART), pyftdi (SPI qua FT232H), socket TCP (ESP32).
- `10:49.19` ESP32-S3 phát Wi-Fi riêng, nhận TCP cổng 5001 và đẩy ra SPI 40 MHz tới FPGA (firmware C, ESP-IDF).

### 24 · gcm_model.py: bản sao phần mềm của FPGA  `10:56.90 – 11:22.49`

- `10:57.80` host/gcm_model.py là bản sao phần mềm của FPGA, dựa trên thư viện pycryptodome.
- `11:02.67` AES.new(key, MODE_GCM, nonce=iv) → update(aad) → encrypt(data) → digest() ra Tag.
- `11:08.46` Mỗi chunk: Tag của IP đặt cạnh Tag của model → KHỚP hoặc LỆCH, ghi đầy đủ vào log.
- `11:15.07` Class Engine trả lời từng gói y như FPGA — chính là “board ảo” khi chạy --sim model.

### 25 · Chế độ camera: mã hóa video thời gian thực  `11:22.49 – 11:58.96`

- `11:23.39` Chế độ camera: ba thread chạy song song, nối nhau bằng hàng đợi FrameQueue nằm trong RAM.
- `11:29.42` Nén H.264 (PyAV) → FPGA mã hóa từng chunk → PC giải mã + kiểm Tag (pycryptodome) → giải nén.
- `11:37.32` H.264 nhỏ hơn JPEG 5–9 lần: ~3–5 KB/khung, nên UART 12 Mbaud chỉ bận ~20% ở 30 fps.
- `11:43.64` Cửa sổ OpenCV: ảnh gốc · bản mã hiển thị như nhiễu · ảnh giải mã, kèm fps, độ trễ, thông lượng.
- `11:52.12` Khung lỗi Tag hiện TAG FAIL, không lộ plaintext; hình chờ tới khung I kế tiếp.

### 26 · Tóm tắt thư viện Python  `11:58.96 – 12:14.62`

- `11:59.86` Tóm tắt các thư viện ngoài mà realtime_env sử dụng.
- `12:06.36` Cộng với thư viện chuẩn: socket, threading, argparse, subprocess (gọi QuestaSim), multiprocessing, hmac, json.

## TỔNG KẾT

### 27 · Kết quả  `12:14.62 – 12:33.26`

- `12:15.52` Kiểm chứng bằng golden model C qua DPI-C: 14 kịch bản, 32/32 giao dịch PASS, coverage 100%.
- `12:21.55` ASIC Nangate 45 nm: 400 MHz → 51,2 Gbps, diện tích 0,295 mm², DRC/LVS sạch.
- `12:27.00` FPGA PolarFire MPFS095T: 50 MHz, 35 897 LUT, 8 233 FF — 6,4 Gbps.

### 28 · (màn hình tiêu đề)  `12:33.26 – 12:49.66`

- `12:33.86` Tóm lại: một lõi AES-GCM pipeline mã hóa và xác thực cùng lúc, kiểm chứng đầy đủ, chạy thật trên FPGA.
- `12:41.05` Cộng một môi trường Python đưa ảnh, file, camera đi qua phần cứng và tự kiểm tra từng Tag.
