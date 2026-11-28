# Mức sẵn sàng cho Vòng hoàn thiện sản phẩm: AES-128-GCM (28/11/2026)

Đối chiếu dự án với tài liệu "Từ Spec đến Silicon" (PGS.TS. Trần Hoàng Linh, buổi hướng dẫn 07/11/2026). **Phạm vi: chỉ trình bày AES-128-GCM.** Mọi bằng chứng dưới đây truy được về file trong repo hoặc lệnh đã chạy ngày 28/11/2026.

## 1. Kết luận nhanh

Checklist 12 mục ở trang 24 của tài liệu:

| Kết quả | Số mục | Mục |
|---|---|---|
| Đạt | 3 | Mỗi số gắn nhãn bậc và corner; kịch bản theo từng cảnh; design chạy và khớp golden model |
| Đạt một phần | 5 | Spec có số; slide vị trí trên flow; bảng so sánh; câu giới thiệu; slide dự phòng |
| Chưa | 4 | Tập 3 lần; phân vai; video phóng to chữ đọc được; đúng định dạng BTC |

Tính đạt = 1, một phần = 0,5: **5,5 / 12 (khoảng 46 %)**. Phần kỹ thuật mạnh hơn nhiều so với phần trình bày và video. Phần trình bày chưa có bằng chứng nào trong repo.

**Hệ quả của việc chỉ trình bày AES-128:**
- Dự án là **FPGA prototype**, bậc 4 trên thang 5 bậc ở trang 8. Tài liệu chấp nhận nền tảng này ("FPGA prototype và ASIC flow"). Điều kiện là so FPGA với FPGA và không quy đổi LUT sang ASIC.
- Toàn bộ số ASIC trong README (400 MHz, 51,2 Gbps, 0,295 mm², 186,6 kGE, DRC/LVS) là của AES-256-GCM. Các số này **không được lên slide chính**.
- Dùng được ở đúng một chỗ: slide dự phòng cho câu hỏi "Kế hoạch tape-out đến đâu?" (trang 19). Câu trả lời: "Cùng kiến trúc, biến thể AES-256 đã đi hết RTL-to-GDS trên Nangate 45 nm, corner TT. AES-128 là bước kế tiếp." Ghi rõ nhãn "AES-256".

## 2. AES-128-GCM đang ở đâu trên design flow

Flow digital trong tài liệu (trang 5): Spec & architecture → RTL → Verification → Synthesis & STA → P&R, DRC/LVS → GDS / FPGA.

| Bước | Trạng thái | Bằng chứng |
|---|---|---|
| Spec & architecture | Đã xong | README, báo cáo khoa học chương 2 (kiến trúc chung với AES-256) |
| RTL | Đã xong | `RTL/`, `realtime_env/rtl/aes128/` |
| Verification | Đã xong, thiếu coverage | Testbench NIST tự kiểm (`edaplayground/tb_aes128_uart_wrapper.sv`); tag của IP đối chiếu với thư viện chuẩn trên mọi message; 565 test Python pass |
| Synthesis & STA (FPGA) | Đã xong | Libero 2026.1, post-layout, 3 corner (slow_lv_lt, slow_lv_ht, fast_hv_lt), slack +9,809 ns ở 50 MHz |
| P&R, bitstream | Đã xong | `aes128_uart_12m_top`: 26 551 4LUT (28,5 %), 7 191 DFF, 1 LSRAM trên MPFS095T |
| Chạy trên kit | Đã xong; tổng duyệt showcase chưa làm | Self-test NIST trên kit; camera thật đã đo; Task 13 (tổng duyệt showcase trên kit) chờ làm |
| ASIC (P&R, DRC/LVS, GDS) | Kế hoạch | Repo không có script ORFS cho AES-128 |

## 3. Checklist 12 mục

### Design

| Mục | Kết quả | Bằng chứng | Còn thiếu |
|---|---|---|---|
| Spec có số và điều kiện | Một phần | Fmax và slack ở 3 corner FPGA; tài nguyên; thông lượng ba tầng (lõi 6,4 Gbps [thiết kế], engine 8,66 MB/s [RTL], `uart12m` 0,823 MB/s [kit]); clock mỗi message (M1) | Không có công suất; spec "high security" thiếu câu "chưa xét side-channel", tài liệu yêu cầu nói rõ |
| Slide vị trí trên design flow | Một phần | Nội dung ở mục 2 | Chưa có slide |
| Mỗi số gắn nhãn bậc, corner | Đạt | Showcase gắn nhãn mọi số: [kit], [RTL], [thiết kế], [PC], [ngoài], [ước tính]; timing FPGA là post-layout, xấu nhất trong 3 corner | Giữ đúng nhãn khi chép sang slide |
| Bảng so sánh có nguồn | Một phần | SAME54 phần mềm và bộ tăng tốc (Oryx); OpenSSL trên PC, có và không có AES-NI (M2); Xiphera trên PolarFire | Chưa có thiết kế AES-128-GCM trên FPGA đã công bố để so cùng loại; Xiphera là AES-256; chưa chọn FoM (Mbps/LUT) |

### Bài trình bày

| Mục | Kết quả | Bằng chứng | Còn thiếu |
|---|---|---|---|
| Câu giới thiệu một dòng | Một phần | Đoạn mở đầu 30 s ở `realtime_env/docs/showcase.md` §2.1 | Chưa theo khuôn ở trang 16 (gợi ý ở mục 6) |
| Tập 3 lần, đúng giờ | Chưa | | Task 13 chưa làm, chưa có lần tập nào được ghi lại |
| Phân vai nói và hỏi đáp | Chưa | README có vai kỹ thuật (DV, RTL, Synthesis) | Chưa có người dẫn, người điều khiển demo, người trả lời kỹ thuật |
| Slide dự phòng: timing, power, coverage | Một phần | Màn phụ lục (phím T): tài nguyên, timing, ba tầng thông lượng, M1, M2, giới hạn | Không có power; không có coverage của AES-128 |

### Video và demo

| Mục | Kết quả | Bằng chứng | Còn thiếu |
|---|---|---|---|
| Kịch bản theo từng cảnh | Đạt | `showcase.md` §2: từng cảnh, phím, câu nói, thời lượng (7–9 phút) | Nếu BTC đòi video 3 phút, cắt theo khung mẫu trang 21 |
| Design chạy, khớp golden model | Đạt | Màn hình hiện "Tag khớp thư viện chuẩn n/m"; self-test NIST trên kit; 565 test pass | Bảng số đo trên kit (`showcase.md` §3.4) vẫn "chờ đo" |
| Phóng to, chữ đọc được | Chưa | | Chưa có video demo AES-128 |
| Đúng định dạng BTC, nộp sớm | Chưa | | Chưa rõ định dạng, thời lượng, hạn nộp |

## 4. Năm câu hội đồng tìm (trang 4)

| Câu | Kết quả | Câu trả lời đã có |
|---|---|---|
| Vì sao cần một con chip? | Trả lời được | Camera, công tơ, firmware; số có nguồn và ngày (Phụ lục C `showcase_design.md`). Thẳng thắn: điện thoại đã có AES trong CPU, giá trị nằm ở thiết bị IoT không có CPU mạnh |
| Thiết kế đã đi tới đâu? | Trả lời được | FPGA prototype chạy trên kit; ASIC cho AES-128 là kế hoạch |
| Có chắc là đúng? | Một phần | KAT NIST, đối chiếu thư viện chuẩn, tấn công F/R/I bị chặn; thiếu coverage |
| Tốt đến mức nào? | Một phần | Tài nguyên và thông lượng có; thiếu công suất, thiếu bảng FPGA-với-FPGA |
| Nhóm có hiểu sâu? | Trả lời được | `showcase.md` §4 chuẩn bị 10 câu khó, nói rõ giới hạn: phát lại do host chặn, key qua UART, độ dài bội 16 B, engine chậm hơn SAME54 |

## 5. Bằng chứng riêng của nhóm Crypto & security (trang 11)

| Phải có | Trạng thái | Ghi chú |
|---|---|---|
| Pass test vectors | Có | NIST, trong testbench và self-test trên kit |
| Cycles/block | Có | M1: lõi nhận 1 block mỗi clock; 1 block mất 20 clock (giữ key) hoặc 34 clock (nạp lại key) |
| Mbps | Có | Ba tầng như mục 3; nói rõ cổ chai là wrapper và UART, không phải lõi |
| Mbps/kGE | Không áp dụng | FPGA không có kGE; dùng Mbps/LUT và ghi "không quy đổi sang ASIC" |
| Energy/bit | Chưa | Cần báo cáo công suất của Libero (SmartPower) |
| "Vì sao chọn algorithm này?" | Trả lời được | AES-128-GCM có trong TLS 1.3, QUIC, MLS, SRTP, MACsec, DLMS Suite 0 |
| "Key storage ở đâu?" | Trả lời được | Key demo qua UART; sản phẩm thật cần kênh nạp khóa riêng (P3) |
| "Đã xét side-channel chưa?" | Chưa có câu trả lời | Không tài liệu nào trong repo nhắc tới. Câu đúng: "Chưa xét", kèm kế hoạch |

## 6. Số liệu dùng trên slide

**Câu giới thiệu gợi ý** (khuôn trang 16):

> "Chúng em thiết kế IP AES-128-GCM cho camera và công tơ điện trong đô thị thông minh, chạy trên FPGA PolarFire SoC: lõi xử lý 1 block mỗi clock, 6,4 Gbps ở 50 MHz, dùng 28,5 % LUT của chip — lõi nhanh hơn bộ tăng tốc AES trên vi điều khiển SAME54 (14,5 MB/s)."

Chú ý khi nói: 6,4 Gbps là số [thiết kế] của riêng lõi, M1 xác nhận nhịp 1 block mỗi clock. Cả đường demo qua UART chậm hơn SAME54 (`showcase.md` §4 đã có câu trả lời).

**Bảng kết quả theo mẫu trang 10:**

| Metric | Value | Bậc |
|---|---|---|
| Nền tảng | PolarFire SoC MPFS095T-1 (Libero 2026.1) | FPGA |
| Fmax · slack | 50 MHz · +9,809 ns (xấu nhất trong 3 corner); Fmax khoảng 98 MHz | FPGA post-layout; Fmax [ước tính] |
| Tài nguyên | 26 551 4LUT (28,5 %) · 7 191 DFF · 1 LSRAM | FPGA, tính cả UART |
| Power | chưa đo | |
| Throughput · latency | 6,4 Gbps lõi · 20 clock cho 1 block khi giữ key | [thiết kế], M1 [RTL] |
| Verification | KAT NIST PASS; tag khớp thư viện chuẩn n/m; 565 test Python | RTL và kit; coverage chưa đo |

**Không dùng trên slide:**
- 35 897 LUT và 8 233 FF trong README: đây là số của AES-256.
- Latency "18 cycles" trong README: số của AES-256; AES-128 dùng số M1.
- Công suất 8,12 W trong báo cáo sản phẩm: số của AES-256, không có report gốc.

## 7. Việc cần làm, xếp theo mức ưu tiên

| Mức | Việc | Hạn |
|---|---|---|
| P0 | Hỏi BTC định dạng, thời lượng và hạn nộp video | Ngay |
| P0 | Slide: câu giới thiệu, vị trí trên flow, bảng kết quả theo mục 6; bỏ mọi số AES-256 khỏi slide chính | 30/11 |
| P0 | Phân vai: người dẫn, người điều khiển demo, người trả lời kỹ thuật | 30/11 |
| P0 | Task 13: tổng duyệt trên kit, điền bảng §3.4 `showcase.md` | 03/12 |
| P0 | Tập trọn bài 3 lần có bấm giờ; quay lại 1 lần; tập 1 lần trước người ngoài đội | 01/12–04/12 |
| P1 | Video demo theo khung 3 phút (trang 21): PASS N/N, plaintext và ciphertext cùng khung, khớp golden model, ghi rõ tua nhanh | 03/12 |
| P1 | Slide dự phòng: timing report 3 corner, log PASS, bảng M1; phương án B (video) và C (ảnh, log); slide "kế hoạch tape-out" mang nhãn AES-256 | 03/12 |
| P1 | Câu trả lời side-channel: "chưa xét", kèm kế hoạch (masking S-box, kiểm thời gian hằng) | 02/12 |
| P1 | Báo cáo công suất FPGA bằng SmartPower cho `aes128_uart_12m_top`, ghi rõ điều kiện (vectorless hay VCD) để có mW và energy/bit | 03/12 |
| P2 | Bảng so sánh FPGA-với-FPGA: tìm một thiết kế AES-128-GCM trên FPGA đã công bố (nguồn dưới 2 năm nếu có); FoM Mbps/LUT | 04/12 nếu kịp, không thì ngay sau |
| P2 | Coverage cho testbench AES-128 | Sau 04/12 |
| P3 | ORFS cho AES-128-GCM, STA ở corner SS | Sau buổi trình bày |

## Phụ lục: cách kiểm lại

- Test Python: `py -3.12 -m pytest realtime_env/tests -q` cho 587 pass, 2 fail; cả 2 lỗi nằm trong `realtime_env/tests/test_menu (1).py`, một bản sao cũ không có trong git. Bỏ file đó thì 565 pass.
- M1, M2: `realtime_env/output/showcase/measurements.json` (M2: OpenSSL 4 427 MB/s khi bật AES-NI, 338 MB/s khi tắt).
- Timing FPGA: `AES-GCM-Libero/designer/aes128_uart_12m_top/aes128_uart_12m_top_max_timing_multi_corner.xml`.
- Tài nguyên FPGA và số so sánh ngoài: Phụ lục B của `realtime_env/docs/showcase_design.md`.
- Số ASIC (chỉ cho slide dự phòng): `docs/BAO_CAO_SAN_PHAM_DU_THI_AES_GCM_1.pdf` trang 66–83.
