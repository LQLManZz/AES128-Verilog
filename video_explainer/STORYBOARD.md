# Storyboard từng cảnh

Mỗi cảnh: mục tiêu (caption), bố cục hình ảnh, animation và nguồn trong codebase.

## 00 · Tiêu đề

| | |
|---|---|
| Thời gian | `00:00.00` → `00:14.17` (14.2 s) |
| Phần | MỞ ĐẦU |
| Nguồn | `—` |
| Hình ảnh & animation | Mở đầu: dải 16 byte plaintext NIST (d9 31 32 25…) xáo trộn rồi chuyển thành ciphertext thật (42 83 1e c2…). Tiêu đề lớn có glow cyan, gạch chân vàng mọc ra, 5 chip công nghệ bật lên kiểu back-out, dòng nhóm VLATsemi; beat 2 hiện 4 phần của video. |
| Ghi chú thiết kế | Hook thị giác: dữ liệu 'biến hình' ngay khung đầu. |
| Số beat (caption) | 2 |

1. `+1.4s` Video này giải thích dự án AES-GCM IP Core: từ thuật toán, thiết kế RTL đến chạy thật trên FPGA.
2. `+8.3s` Video gồm bốn phần, đi từ thuật toán đến hệ thống chạy thật.

## 01 · Vì sao cần AES-GCM?

| | |
|---|---|
| Thời gian | `00:14.17` → `00:35.65` (21.5 s) |
| Phần | PHẦN 1 · AES-GCM CƠ BẢN |
| Nguồn | `bài toán` |
| Hình ảnh & animation | Máy A → Máy B, gói tin chạy trên đường truyền. Beat 2: con mắt đỏ (đọc trộm). Beat 3: bút đỏ, byte 9c → 9d (lấy từ TC12). Beat 4: mọi thứ chuyển xanh lá, gói thành 'CIPHERTEXT ‖ TAG', dấu ✓, chip AEAD. |
| Ghi chú thiết kế | Đỏ = mối đe dọa, xanh lá = được bảo vệ: màu mang nghĩa. |
| Số beat (caption) | 4 |

1. `+0.9s` Gửi dữ liệu qua mạng luôn có hai nỗi lo.
2. `+4.9s` Thứ nhất: người khác có thể đọc trộm nội dung.
3. `+8.9s` Thứ hai: gói tin bị sửa trên đường đi mà bên nhận không hề biết.
4. `+14.3s` AES-GCM giải quyết cả hai trong một lượt: mã hóa + xác thực — gọi là AEAD.

## 02 · Tham số đặc trưng

| | |
|---|---|
| Thời gian | `00:35.65` → `01:08.32` (32.7 s) |
| Phần | PHẦN 1 · AES-GCM CƠ BẢN |
| Nguồn | `AES-GCM · NIST SP 800-38D` |
| Hình ảnh & animation | 5 thẻ Key / IV / Block / AAD / Tag; mỗi beat thẻ tương ứng sáng lên, nhô lên 16 px, viền glow, mô tả hiện ra. |
| Ghi chú thiết kế | Thẻ chưa nói tới được làm mờ để mắt không bị kéo đi. |
| Số beat (caption) | 6 |

1. `+0.9s` Năm tham số cần nắm trước khi đi vào thiết kế.
2. `+5.2s` Key 128 hoặc 256 bit: bí mật dùng chung — độ dài quyết định AES-128 hay AES-256.
3. `+11.2s` IV 96 bit: số dùng một lần cho mỗi thông điệp.
4. `+15.5s` Dữ liệu được xử lý theo khối 128 bit (16 byte).
5. `+19.8s` AAD: dữ liệu đi kèm, không bị mã hóa nhưng vẫn được bảo vệ chống sửa — ví dụ header gói tin.
6. `+27.3s` Tag 128 bit: “con dấu” xác thực gửi kèm bản mã.

## 03 · AES: mã hóa khối

| | |
|---|---|
| Thời gian | `01:08.32` → `01:30.88` (22.6 s) |
| Phần | PHẦN 1 · AES-GCM CƠ BẢN |
| Nguồn | `FIPS-197` |
| Hình ảnh & animation | Ma trận state 4×4 với giá trị AES thật (tính bằng aes_ref.py). Lần lượt: SubBytes (ô lật), ShiftRows (hàng trượt), MixColumns (quét từng cột), AddRoundKey (overlay ⊕ round key). Danh sách 4 bước bên phải tô vàng bước đang chạy; cuối cảnh: 10 ô vòng AES-128 và 14 ô vòng AES-256. |
| Ghi chú thiết kế | Animation chính là phép toán, không phải trang trí. |
| Số beat (caption) | 3 |

1. `+0.9s` Nền tảng là AES: mã hóa từng khối 16 byte, xếp thành ma trận 4 × 4 gọi là state.
2. `+7.8s` Mỗi vòng gồm 4 bước: SubBytes, ShiftRows, MixColumns, AddRoundKey.
3. `+16.0s` AES-128 chạy 10 vòng, AES-256 chạy 14 vòng; mỗi vòng dùng một round key riêng.

## 04 · Chế độ CTR: biến AES thành mã dòng

| | |
|---|---|
| Thời gian | `01:30.88` → `01:55.84` (25.0 s) |
| Phần | PHẦN 1 · AES-GCM CƠ BẢN |
| Nguồn | `Confidentiality` |
| Hình ảnh & animation | 3 làn song song: IV ‖ 00000002/3/4 → AES_K → keystream (chấm cyan chạy) → ⊕ với P1..P3 → C1..C3. Chip ghi chú IV ‖ 1 = J0 để dành cho Tag; thẻ 'Giải mã' ở cuối. |
| Ghi chú thiết kế | Ba làn đồng thời nhấn mạnh tính song song của CTR. |
| Số beat (caption) | 4 |

1. `+0.9s` GCM dùng AES ở chế độ CTR (Counter): AES không mã hóa trực tiếp dữ liệu.
2. `+6.6s` AES mã hóa các khối bộ đếm IV ‖ counter để sinh ra keystream.
3. `+11.8s` Bản mã = Plaintext XOR keystream. Các khối độc lập nên phần cứng chạy song song được.
4. `+17.8s` Giải mã chỉ cần XOR lại với đúng keystream đó: cùng một mạch cho cả hai chiều.

## 05 · GHASH và Authentication Tag

| | |
|---|---|
| Thời gian | `01:55.84` → `02:26.51` (30.7 s) |
| Phần | PHẦN 1 · AES-GCM CƠ BẢN |
| Nguồn | `Integrity · GF(2¹²⁸)` |
| Hình ảnh & animation | Thẻ H = AES_K(0¹²⁸); chuỗi Horner X₀ → ⊕A1 → ·H → ⊕C1 → ·H → ⊕C2 → ·H → ⊕len → ·H → GHASH xuất hiện theo nhịp; J0 và E_K(J0) ⊕ GHASH → TAG. Beat cuối: ví dụ thật TC11/TC12 (9c → 9d làm verify_pass 1 → 0). |
| Ghi chú thiết kế | Dựng công thức thành dây chuyền để người ngoài thấy 'tích lũy'. |
| Số beat (caption) | 5 |

1. `+0.9s` Phần xác thực dùng hàm băm GHASH: phép nhân trong trường Galois GF(2¹²⁸).
2. `+5.8s` Khóa băm H = AES_K(0¹²⁸): mã hóa một khối toàn bit 0.
3. `+10.3s` Lần lượt nạp AAD, Ciphertext rồi khối độ dài: X ← (X ⊕ khối) · H.
4. `+18.1s` J0 = IV ‖ 0³¹1, và Tag = GHASH ⊕ AES_K(J0).
5. `+22.4s` Bên nhận tính lại Tag: chỉ lệch 1 bit dữ liệu là Tag khác hoàn toàn → phát hiện giả mạo.

## 06 · Quy tắc sống còn

| | |
|---|---|
| Thời gian | `02:26.51` → `02:46.89` (20.4 s) |
| Phần | PHẦN 1 · AES-GCM CƠ BẢN |
| Nguồn | `Nonce reuse` |
| Hình ảnh & animation | Thẻ cảnh báo đỏ nhịp thở; phép triệt tiêu C1 ⊕ C2 = P1 ⊕ P2 với gạch ngang chạy; thẻ xanh liệt kê IV tăng theo chunk (cafebabefacedbad decaf888 → …88b). |
| Ghi chú thiết kế | Nối ngay lý thuyết với cách realtime_env xử lý. |
| Số beat (caption) | 3 |

1. `+0.9s` Quy tắc sống còn của GCM: không bao giờ dùng lại cặp Key + IV.
2. `+6.3s` Lặp IV → cùng keystream → C1 ⊕ C2 = P1 ⊕ P2: lộ nội dung.
3. `+12.1s` Tệ hơn, có thể giải ra H và tự ký Tag giả. Vì vậy host Python tăng IV cho từng chunk.

## 07 · AES_GCM.sv: ba khối lớn

| | |
|---|---|
| Thời gian | `02:46.89` → `03:12.21` (25.3 s) |
| Phần | PHẦN 2 · KIẾN TRÚC TỔNG THỂ |
| Nguồn | `RTL/AES_GCM.sv` |
| Hình ảnh & animation | Sơ đồ khối AES_GCM.sv: cột input bên trái, AES_CTR (KeyExpansion, counter_generator, FIFO, pipeline 12 ô) → TagProcessing (GHASH, LengthBlockCounter), CU bên phải với nét đứt điều khiển. Từng khối glow theo beat; beat cuối ba dây H/E/CT có dòng chấm vàng chạy xuống. |
| Ghi chú thiết kế | Giữ nguyên bố cục này làm 'bản đồ' cho Phần 3. |
| Số beat (caption) | 5 |

1. `+0.9s` Top module AES_GCM.sv ghép ba khối lớn.
2. `+4.0s` AES_CTR: mở rộng khóa, sinh keystream và mã hóa dữ liệu theo pipeline.
3. `+8.9s` TagProcessing: tính GHASH, tạo Tag và so sánh khi giải mã.
4. `+13.2s` CU: máy trạng thái phát các tín hiệu ready và điều phối toàn phiên.
5. `+18.3s` AES_CTR chuyển cho TagProcessing ba giá trị: H, E = AES(J0) và CT.

## 08 · Một pipeline, ba nhiệm vụ

| | |
|---|---|
| Thời gian | `03:12.21` → `03:37.80` (25.6 s) |
| Phần | PHẦN 2 · KIẾN TRÚC TỔNG THỂ |
| Nguồn | `data_type[1:0]` |
| Hình ảnh & animation | 3 nguồn (khối 0, IV ‖ CTR+1, J0) có nhãn 01/10/11 hợp vào một pipeline; token có nhãn chạy liên tục qua 12 tầng; đầu ra tách về H, keystream, E. |
| Ghi chú thiết kế | Token mang nhãn data_type = cách thấy được thiết kế 'một lõi, ba nhiệm vụ'. |
| Số beat (caption) | 4 |

1. `+0.9s` Điểm then chốt: chỉ một pipeline AES phục vụ cả ba việc.
2. `+5.5s` Mỗi khối đi kèm nhãn data_type 2 bit, chạy song song qua từng tầng.
3. `+10.6s` 01: khối 0 → ra H.  10: bộ đếm → ra keystream.  11: J0 → ra E.
4. `+18.2s` Ở cuối pipeline, nhãn quyết định kết quả đi về đâu — không cần thêm lõi AES nào.

## 09 · Thông lượng, Key Reuse, 128 vs 256

| | |
|---|---|
| Thời gian | `03:37.80` → `03:58.04` (20.2 s) |
| Phần | PHẦN 2 · KIẾN TRÚC TỔNG THỂ |
| Nguồn | `đặc điểm kiến trúc` |
| Hình ảnh & animation | 3 thẻ đặc điểm (1 block/clock, Key Reuse, một giao diện) + bảng so sánh AES-128 vs AES-256 hiện từng hàng. |
| Ghi chú thiết kế | Số liệu dạng bảng để đọc nhanh. |
| Số beat (caption) | 3 |

1. `+0.9s` Pipeline nhận 1 khối 128 bit mỗi chu kỳ clock.
2. `+4.9s` finish_reset xóa trạng thái thông điệp nhưng giữ round key và H → Key Reuse: đổi IV là chạy tiếp.
3. `+12.4s` Bản 256 bit chỉ thay KeyExpansion_256 và pipeline 14 vòng — giao diện ngoài giữ nguyên.

## 10 · KeyExpansion: sinh round key

| | |
|---|---|
| Thời gian | `03:58.04` → `04:28.92` (30.9 s) |
| Phần | PHẦN 3 · THIẾT KẾ TỪNG MODULE |
| Nguồn | `RTL/AES-CTR/Key_Expansion/KeyExpansion.sv` |
| Hình ảnh & animation | w0..w3 → GFunction (RotWord/SubWord/AddRcon) → chuỗi XOR tạo w4..w7; code panel 4 dòng assign rồi chuyển highlight sang Counter; dãy round_key[0..10] sáng dần theo round_index; thẻ cuối nói về bản 256 bit. |
| Ghi chú thiết kế | Sơ đồ và code đặt cạnh nhau, highlight đồng bộ với beat. |
| Số beat (caption) | 5 |

1. `+0.9s` KeyExpansion sinh các round key từ cipher key — mỗi chu kỳ một khóa.
2. `+6.1s` Word cuối w3 đi qua GFunction: RotWord → SubWord → AddRcon (hằng số vòng).
3. `+11.2s` 4 word mới tạo bằng chuỗi XOR nối tiếp — đúng bốn dòng assign trong RTL.
4. `+18.5s` Bộ đếm round_index chạy 0 → 9, ghi round_key[1..10], rồi bật expansion_finish.
5. `+24.0s` Bản 256 bit: 15 round key, xen kẽ GFunction và chỉ SubWord, mất 13 chu kỳ.

## 11 · S-Box bằng mạch tổ hợp

| | |
|---|---|
| Thời gian | `04:28.92` → `04:56.25` (27.3 s) |
| Phần | PHẦN 3 · THIẾT KẾ TỪNG MODULE |
| Nguồn | `RTL/AES-CTR/SBox/  ·  MultiplicativeInv.sv + AffineTransform.sv` |
| Hình ảnh & animation | LUT 256×8 bị gạch đỏ vs 'mạch tổ hợp'; chuỗi trường GF(2⁸) → GF((2⁴)²) → GF(((2²)²)²); sơ đồ MultiplicativeInv: Imp → aH/aL → S, C, X → ⊕ → Inv → 2×X → ImpInv → Affine. |
| Ghi chú thiết kế | Chỉ mô tả thiết kế, không đi vào đại số chi tiết. |
| Số beat (caption) | 4 |

1. `+0.9s` S-Box không dùng bảng tra 256 ô mà được xây bằng mạch tổ hợp.
2. `+6.1s` S-Box(x) = Affine( x⁻¹ trong GF(2⁸) ) — đúng định nghĩa toán học của AES.
3. `+11.5s` Nghịch đảo 8 bit được hạ xuống trường hợp thành GF(((2²)²)²): chỉ còn các phép toán 4 bit.
4. `+19.3s` Chuỗi Imp → S, C, X, Inv → ImpInv cho ít cổng logic hơn, góp phần giảm diện tích chip.

## 12 · AES_encryption: pipeline 12 tầng

| | |
|---|---|
| Thời gian | `04:56.25` → `05:27.29` (31.0 s) |
| Phần | PHẦN 3 · THIẾT KẾ TỪNG MODULE |
| Nguồn | `RTL/AES-CTR/AES_encryption/` |
| Hình ảnh & animation | 12 ô tầng (first, R1..R9, last, reg11) với rk[i]; các block H, KS1..KS16, E trượt qua mỗi 'chu kỳ'; zoom AES_round (register → SubBytes → ShiftRows → MixColumns → AddRoundKeys); 2 code card AES_finish và data_req. |
| Ghi chú thiết kế | Bộ đếm chu kỳ góc phải giúp cảm nhận độ trễ 12 chu kỳ. |
| Số beat (caption) | 5 |

1. `+0.9s` AES_encryption trải các vòng AES thành 12 tầng thanh ghi nối tiếp.
2. `+5.5s` Mỗi tầng AES_round: thanh ghi → SubBytes → ShiftRows → MixColumns → AddRoundKey(round_key[i]).
3. `+10.3s` Mỗi chu kỳ một khối mới vào, khối cũ tiến một tầng → 1 khối/chu kỳ sau 12 chu kỳ trễ.
4. `+19.0s` Vòng cuối bỏ MixColumns; AES_finish = 1 khi không tầng nào còn dữ liệu hợp lệ.
5. `+24.8s` Khi khối keystream tới tầng 10, data_req lấy plaintext tương ứng ra khỏi FIFO.

## 13 · Sinh bộ đếm, J0 và FIFO dữ liệu

| | |
|---|---|
| Thời gian | `05:27.29` → `05:58.79` (31.5 s) |
| Phần | PHẦN 3 · THIẾT KẾ TỪNG MODULE |
| Nguồn | `RTL/AES-CTR/counter_generator/  ·  FIFO/` |
| Hình ảnh & animation | Bit-field counter_block = IV(96) ‖ CTR+1(32); thẻ J0_register; bộ đếm chạy tới ffffffff chuyển đỏ (overflow); FIFO 16 ô nạp P1..P6 rồi xả; XOR với keystream ra data_out. |
| Ghi chú thiết kế | FIFO được vẽ thật 16 ô để thấy độ sâu. |
| Số beat (caption) | 5 |

1. `+0.9s` counter_generator ghép khối bộ đếm = IV ‖ (CTR + 1).
2. `+5.2s` Khi CTR = 0, khối đó chính là J0 = IV ‖ 1: được chốt vào J0_register để cuối phiên tính E.
3. `+12.7s` CTR tăng mỗi khi nạp dữ liệu; chạm 0xFFFFFFFF thì báo CTR_counter_overflow và CU ngừng nhận.
4. `+18.4s` Plaintext chờ trong FIFO 16 × 129 bit: 128 bit dữ liệu + 1 cờ last.
5. `+24.2s` Keystream ra khỏi pipeline đúng lúc plaintext ra khỏi FIFO: data_out = P ⊕ keystream.

## 14 · Bộ nhân GF(2¹²⁸) kiểu Karatsuba

| | |
|---|---|
| Thời gian | `05:58.79` → `06:35.55` (36.8 s) |
| Phần | PHẦN 3 · THIẾT KẾ TỪNG MODULE |
| Nguồn | `RTL/GCM-GHASH/GF128bitMultiply.sv` |
| Hình ảnh & animation | Công thức Karatsuba P1/P0/P2; kim tự tháp 1-3-9-27-81 khối X128 → X8; ReductionBlock 256 → 128 bit mod x¹²⁸+x⁷+x²+x+1; chip bit-reverse. |
| Ghi chú thiết kế | Kim tự tháp đếm được làm con số 81 vs 256 trở nên trực quan. |
| Số beat (caption) | 5 |

1. `+0.9s` Trái tim của GHASH: nhân 128 × 128 bit trong GF(2¹²⁸) — mạch tổ hợp, xong trong 1 chu kỳ.
2. `+7.8s` Karatsuba: tách mỗi số thành nửa cao/thấp, chỉ cần 3 phép nhân nửa kích thước thay vì 4.
3. `+15.1s` Đệ quy X128 → X64 → X32 → X16 → X8: còn 81 bộ nhân 8 bit thay vì 256.
4. `+23.0s` Tích 256 bit được ReductionBlock rút gọn theo P(x) = x¹²⁸ + x⁷ + x² + x + 1.
5. `+29.6s` GHASH.sv đảo thứ tự bit trước và sau bộ nhân để khớp quy ước bit của NIST.

## 15 · GHASH.sv và LengthBlockCounter.sv

| | |
|---|---|
| Thời gian | `06:35.55` → `07:01.02` (25.5 s) |
| Phần | PHẦN 3 · THIẾT KẾ TỪNG MODULE |
| Nguồn | `RTL/GCM-GHASH/` |
| Hình ảnh & animation | Vòng phản hồi MUX(AAD/CT/length) → ⊕ → GF128bitMultiply(×H) → ghash_out → quay lại; code GHASH.sv; LengthBlockCounter đếm byte +16, bit-field {AAD_cnt,000,CT_cnt,000}. |
| Ghi chú thiết kế | Ô MUX sáng lần lượt theo thứ tự xử lý thật. |
| Số beat (caption) | 4 |

1. `+0.9s` GHASH.sv: một thanh ghi tích lũy ghash_out và một bộ nhân, cập nhật mỗi chu kỳ.
2. `+6.6s` MUX chọn đầu vào theo thứ tự: AAD → CT → khối độ dài.
3. `+11.8s` LengthBlockCounter cộng 16 cho mỗi khối (đếm byte), ghép thêm 3 bit 0 để đổi ra số bit.
4. `+18.9s` Nạp xong khối độ dài → ghash_finish = 1, kết quả sẵn sàng cho Tag.

## 16 · TagProcessing: Tag và verify_pass

| | |
|---|---|
| Thời gian | `07:01.02` → `07:25.04` (24.0 s) |
| Phần | PHẦN 3 · THIẾT KẾ TỪNG MODULE |
| Nguồn | `RTL/GCM-GHASH/TagProcessing.sv` |
| Hình ảnh & animation | 3 thanh ghi H_reg / E_reg / tag_ref_reg kèm điều kiện reset; ghash_out ⊕ E_reg → tag → so sánh '==' → verify_pass; code verify_pass và CT mux theo mode. |
| Ghi chú thiết kế | Ghi rõ H_reg reset bởi load_key để giải thích Key Reuse. |
| Số beat (caption) | 4 |

1. `+0.9s` TagProcessing giữ ba thanh ghi: H_reg, E_reg và tag_ref_reg.
2. `+4.6s` H_reg chỉ bị xóa khi nạp khóa mới — H được giữ lại giữa các thông điệp (Key Reuse).
3. `+11.2s` Tag = ghash_out ⊕ E_reg. Khi giải mã: verify_pass = (Tag == tag_ref).
4. `+16.9s` Mã hóa: GHASH nhận CT = P ⊕ keystream. Giải mã: CT chính là dữ liệu vào.

## 17 · CU: máy trạng thái 11 trạng thái

| | |
|---|---|
| Thời gian | `07:25.04` → `08:04.24` (39.2 s) |
| Phần | PHẦN 3 · THIẾT KẾ TỪNG MODULE |
| Nguồn | `RTL/CU/CU.sv` |
| Hình ảnh & animation | FSM 11 trạng thái dạng hai hàng; nét đứt cho các nhánh tắt (mode=0, Key Reuse, no_AAD, không có IV); trạng thái hiện hành đổi màu vàng và đi theo 3 kịch bản: mã hóa, giải mã, key reuse; khung dưới hiển thị tín hiệu ra của trạng thái. |
| Ghi chú thiết kế | Token trạng thái chạy theo đường đi thật của CU.sv. |
| Số beat (caption) | 5 |

1. `+0.9s` CU.sv là FSM 11 trạng thái điều khiển toàn bộ một phiên.
2. `+5.5s` Mã hóa: nạp key → mở rộng khóa → chờ H → AAD → dữ liệu → chờ xử lý xong → FINISH.
3. `+16.2s` Giải mã (mode = 1): thêm WAIT_TAG_REF và VERIFY_PASS để báo kết quả kiểm tra.
4. `+24.7s` Chỉ nạp IV (Key Reuse) → nhảy thẳng từ IDLE; no_AAD → bỏ qua bước AAD.
5. `+32.9s` FINISH phát finish → finish_reset xóa trạng thái thông điệp, sẵn sàng phiên mới.

## 18 · realtime_env: chạy IP trên kit thật

| | |
|---|---|
| Thời gian | `08:04.24` → `08:30.20` (26.0 s) |
| Phần | PHẦN 4 · REALTIME_ENV: PYTHON ↔ FPGA |
| Nguồn | `realtime_env/main.py` |
| Hình ảnh & animation | PC với menu terminal của main.py; 4 đường --link với tốc độ; FPGA gồm aes_gcm_engine và AES core; 3 thẻ --sim. |
| Ghi chú thiết kế | Đường mặc định uart12m có dòng chấm vàng chạy. |
| Số beat (caption) | 4 |

1. `+0.9s` realtime_env đưa IP lên kit PolarFire SoC Discovery và điều khiển từ PC bằng Python.
2. `+6.3s` Một điểm vào duy nhất: python main.py — menu chọn Camera, Ảnh hoặc Raw text.
3. `+11.8s` Bốn đường truyền; mặc định là UART 12 Mbaud qua cổng USB-C của kit.
4. `+18.0s` Chưa có kit? --sim model / rtl / emu: software model, QuestaSim, hoặc giả lập theo tốc độ đo được.

## 19 · Phía FPGA: aes_gcm_engine

| | |
|---|---|
| Thời gian | `08:30.20` → `08:59.19` (29.0 s) |
| Phần | PHẦN 4 · REALTIME_ENV: PYTHON ↔ FPGA |
| Nguồn | `realtime_env/rtl/common/` |
| Hình ảnh & animation | Hai miền clock (120 MHz / 50 MHz) tô nền khác màu; uart_rx/tx → uart_cdc_link → RX FIFO (thanh mức đầy) → packet_parser → Wrapper FSM (8 trạng thái, ô sáng chạy vòng) ↔ AES_GCM → packet_builder → uart_tx. |
| Ghi chú thiết kế | Màu nền miền clock thay cho chú thích dài. |
| Số beat (caption) | 4 |

1. `+0.9s` Phía FPGA: aes_gcm_engine bọc lõi AES_GCM và không phụ thuộc đường truyền (UART hay SPI).
2. `+6.3s` UART chạy ở 120 MHz từ PLL (10 xung/bit ở 12 Mbaud); lõi ở 50 MHz. Byte qua miền clock bằng toggle synchronizer.
3. `+15.1s` RX FIFO 2048 byte cho phép PC gửi liền nhiều message mà không phải chờ từng ACK.
4. `+21.1s` packet_parser tách gói → FSM nạp Key/IV/AAD/PT vào lõi → packet_builder đóng gói Ciphertext, Tag, Verify.

## 20 · Giao thức nhị phân

| | |
|---|---|
| Thời gian | `08:59.19` → `09:30.44` (31.2 s) |
| Phần | PHẦN 4 · REALTIME_ENV: PYTHON ↔ FPGA |
| Nguồn | `realtime_env/docs/protocol.md  ·  host/protocol.py` |
| Hình ảnh & animation | Bit-field gói [CMD 1B][LENGTH 1B][PAYLOAD]; bảng lệnh 0x01–0x07 và bảng phản hồi 0x81–0xE2 hiện theo hàng; chip giới hạn 240 B; dải cảnh báo đỏ cho trường hợp tag sai. |
| Ghi chú thiết kế | Hai bảng đối xứng: vàng = PC→FPGA, cyan = FPGA→PC. |
| Số beat (caption) | 5 |

1. `+0.9s` Giao thức nhị phân đơn giản: [CMD] [LENGTH] [PAYLOAD], giá trị mật mã gửi byte cao trước.
2. `+6.9s` Lệnh từ PC: nạp Key, IV, AAD, Plaintext, Tag tham chiếu, rồi START_ENCRYPT hoặc START_DECRYPT.
3. `+13.4s` FPGA trả: ACK, 0x90 CIPHERTEXT, 0x91 AUTH_TAG, 0x92 VERIFY_RESULT, hoặc mã lỗi 0xE0–0xE2.
4. `+19.2s` Mỗi message tối đa 15 khối = 240 byte: LENGTH chỉ có 8 bit.
5. `+24.4s` Giải mã sai Tag → FPGA giữ lại plaintext, chỉ trả AUTH_TAG và VERIFY = 0x00.

## 21 · Python cơ bản: đóng gói một packet

| | |
|---|---|
| Thời gian | `09:30.44` → `09:55.13` (24.7 s) |
| Phần | PHẦN 4 · REALTIME_ENV: PYTHON ↔ FPGA |
| Nguồn | `realtime_env/host/protocol.py` |
| Hình ảnh & animation | Code build_packet/parse_packets (rút gọn) với highlight; thẻ 'đọc từng dòng'; ví dụ thật build_packet(0x02, iv) thành 14 ô byte 02 0c ca fe ba be… |
| Ghi chú thiết kế | Giải thích Python ở mức người mới học. |
| Số beat (caption) | 4 |

1. `+0.9s` Bắt đầu với host/protocol.py: nơi định nghĩa opcode và cách đóng gói.
2. `+5.5s` build_packet: bytes([cmd, length]) tạo 2 byte đầu, dấu + nối thêm payload.
3. `+11.1s` Ví dụ gói LOAD_IV: 02 0C + 12 byte IV.
4. `+16.1s` parse_packets làm ngược lại: đọc 2 byte đầu, cắt đúng LENGTH byte payload, lặp đến hết luồng.

## 22 · Chia dữ liệu lớn thành nhiều thông điệp

| | |
|---|---|
| Thời gian | `09:55.13` → `10:27.12` (32.0 s) |
| Phần | PHẦN 4 · REALTIME_ENV: PYTHON ↔ FPGA |
| Nguồn | `realtime_env/host/framing.py · build_tx()` |
| Hình ảnh & animation | Thanh dữ liệu 921 600 byte bị cắt thành chunk; code build_tx highlight theo beat; 4 thẻ chunk với IV …888 → …88b và chuỗi chip IV/AAD/PT/START, chunk cuối có zero_pad. |
| Ghi chú thiết kế | Thẻ chunk xếp cạnh code để thấy vòng for tạo ra gì. |
| Số beat (caption) | 5 |

1. `+0.9s` host/framing.py: dữ liệu lớn (ảnh, khung video) được chia thành các chunk 240 byte.
2. `+6.1s` List comprehension cắt dữ liệu: data[i : i + 240] với i = 0, 240, 480, …
3. `+12.1s` Mỗi chunk là một thông điệp GCM riêng, IV riêng: advance_iv cộng chỉ số chunk vào 32 bit cuối.
4. `+18.7s` AAD chỉ đi cùng chunk đầu; chunk cuối được zero_pad cho đủ khối 16 byte.
5. `+24.1s` Kết quả là danh sách gói: KEY, rồi lặp IV → (AAD) → PLAINTEXT → START_ENCRYPT.

## 23 · Gửi theo cửa sổ & thư viện từng đường truyền

| | |
|---|---|
| Thời gian | `10:27.12` → `10:56.90` (29.8 s) |
| Phần | PHẦN 4 · REALTIME_ENV: PYTHON ↔ FPGA |
| Nguồn | `realtime_env/host/links.py` |
| Hình ảnh & animation | Dải 50 ô trượt: xanh = đã phản hồi, vàng = 32 message đang bay, xám = chờ; thanh 'phản hồi chưa đọc' với vạch đỏ 1900 B; 3 thẻ pyserial / pyftdi / socket kèm code; dải ghi chú firmware ESP32. |
| Ghi chú thiết kế | Cửa sổ trượt được animate thay vì mô tả bằng chữ. |
| Số beat (caption) | 4 |

1. `+0.9s` host/links.py không gửi một gói rồi đứng chờ: tối đa 32 message được “bay” cùng lúc.
2. `+6.6s` Riêng UART: phản hồi chưa đọc không vượt 1900 byte — vì FT4232HL chỉ đệm 2 KB và không có flow control.
3. `+15.1s` Mỗi đường truyền một thư viện: pyserial (UART), pyftdi (SPI qua FT232H), socket TCP (ESP32).
4. `+22.1s` ESP32-S3 phát Wi-Fi riêng, nhận TCP cổng 5001 và đẩy ra SPI 40 MHz tới FPGA (firmware C, ESP-IDF).

## 24 · gcm_model.py: bản sao phần mềm của FPGA

| | |
|---|---|
| Thời gian | `10:56.90` → `11:22.49` (25.6 s) |
| Phần | PHẦN 4 · REALTIME_ENV: PYTHON ↔ FPGA |
| Nguồn | `realtime_env/host/gcm_model.py` |
| Hình ảnh & animation | Code run_message (pycryptodome) + 4 thẻ bước AES.new → update → encrypt → digest; bảng log TAG minh họa KHỚP/LỆCH (tag dòng 0,1 là giá trị thật với key/IV NIST, dòng 2 giả lập lỗi); chip class Engine. |
| Ghi chú thiết kế | Ghi chú rõ phần minh họa để không gây hiểu nhầm. |
| Số beat (caption) | 4 |

1. `+0.9s` host/gcm_model.py là bản sao phần mềm của FPGA, dựa trên thư viện pycryptodome.
2. `+5.8s` AES.new(key, MODE_GCM, nonce=iv) → update(aad) → encrypt(data) → digest() ra Tag.
3. `+11.6s` Mỗi chunk: Tag của IP đặt cạnh Tag của model → KHỚP hoặc LỆCH, ghi đầy đủ vào log.
4. `+18.2s` Class Engine trả lời từng gói y như FPGA — chính là “board ảo” khi chạy --sim model.

## 25 · Chế độ camera: mã hóa video thời gian thực

| | |
|---|---|
| Thời gian | `11:22.49` → `11:58.96` (36.5 s) |
| Phần | PHẦN 4 · REALTIME_ENV: PYTHON ↔ FPGA |
| Nguồn | `realtime_env/host/camera.py · codec.py · camera_view.py` |
| Hình ảnh & animation | 3 làn thread nối bằng queue có dòng chấm; biểu đồ cột JPEG ~36 KB vs H.264 ~4 KB; mockup cửa sổ camera 3 khung (ảnh vẽ trừu tượng, khung giữa là nhiễu ciphertext động), hàng chỉ số, chu kỳ TAG FAIL / chờ khung I. |
| Ghi chú thiết kế | Ảnh minh họa vẽ vector, không dùng footage thật. |
| Số beat (caption) | 5 |

1. `+0.9s` Chế độ camera: ba thread chạy song song, nối nhau bằng hàng đợi FrameQueue nằm trong RAM.
2. `+6.9s` Nén H.264 (PyAV) → FPGA mã hóa từng chunk → PC giải mã + kiểm Tag (pycryptodome) → giải nén.
3. `+14.8s` H.264 nhỏ hơn JPEG 5–9 lần: ~3–5 KB/khung, nên UART 12 Mbaud chỉ bận ~20% ở 30 fps.
4. `+21.1s` Cửa sổ OpenCV: ảnh gốc · bản mã hiển thị như nhiễu · ảnh giải mã, kèm fps, độ trễ, thông lượng.
5. `+29.6s` Khung lỗi Tag hiện TAG FAIL, không lộ plaintext; hình chờ tới khung I kế tiếp.

## 26 · Tóm tắt thư viện Python

| | |
|---|---|
| Thời gian | `11:58.96` → `12:14.62` (15.7 s) |
| Phần | PHẦN 4 · REALTIME_ENV: PYTHON ↔ FPGA |
| Nguồn | `realtime_env/requirements.txt` |
| Hình ảnh & animation | Bảng 8 thư viện ngoài (thư viện – công dụng – module) + hàng chip thư viện chuẩn. |
| Ghi chú thiết kế | Tổng kết phần Python. |
| Số beat (caption) | 2 |

1. `+0.9s` Tóm tắt các thư viện ngoài mà realtime_env sử dụng.
2. `+7.4s` Cộng với thư viện chuẩn: socket, threading, argparse, subprocess (gọi QuestaSim), multiprocessing, hmac, json.

## 27 · Kết quả

| | |
|---|---|
| Thời gian | `12:14.62` → `12:33.26` (18.6 s) |
| Phần | TỔNG KẾT |
| Nguồn | `README.md` |
| Hình ảnh & animation | 3 cột số liệu lớn: kiểm chứng, ASIC Nangate 45 nm, FPGA PolarFire — số liệu lấy từ README.md. |
| Ghi chú thiết kế | Chữ số lớn, chú thích nhỏ: đọc trong 1 giây. |
| Số beat (caption) | 3 |

1. `+0.9s` Kiểm chứng bằng golden model C qua DPI-C: 14 kịch bản, 32/32 giao dịch PASS, coverage 100%.
2. `+6.9s` ASIC Nangate 45 nm: 400 MHz → 51,2 Gbps, diện tích 0,295 mm², DRC/LVS sạch.
3. `+12.4s` FPGA PolarFire MPFS095T: 50 MHz, 35 897 LUT, 8 233 FF — 6,4 Gbps.

## 28 · Tiêu đề

| | |
|---|---|
| Thời gian | `12:33.26` → `12:49.66` (16.4 s) |
| Phần | TỔNG KẾT |
| Nguồn | `—` |
| Hình ảnh & animation | Chuỗi 4 thẻ Thuật toán → RTL → FPGA → Python host có dòng chấm chạy; logo chữ AES-GCM IP Core; nhạc fade out, chime. |
| Ghi chú thiết kế | Kết vòng với tiêu đề mở đầu. |
| Số beat (caption) | 2 |

1. `+0.6s` Tóm lại: một lõi AES-GCM pipeline mã hóa và xác thực cùng lúc, kiểm chứng đầy đủ, chạy thật trên FPGA.
2. `+7.8s` Cộng một môi trường Python đưa ảnh, file, camera đi qua phần cứng và tự kiểm tra từng Tag.
