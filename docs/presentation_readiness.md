# Mức sẵn sàng cho Vòng hoàn thiện sản phẩm (28/11/2026)

Đối chiếu dự án với tài liệu "Từ Spec đến Silicon" (PGS.TS. Trần Hoàng Linh, buổi hướng dẫn 07/11/2026). Mọi bằng chứng dưới đây truy được về file trong repo hoặc lệnh đã chạy ngày 28/11/2026.

## 1. Kết luận nhanh

Checklist 12 mục ở trang 24 của tài liệu:

| Kết quả | Số mục | Mục |
|---|---|---|
| Đạt | 2 | Kịch bản theo từng cảnh; design chạy và khớp golden model |
| Đạt một phần | 6 | Spec có số; slide vị trí trên flow; nhãn bậc và corner; bảng so sánh; câu giới thiệu; slide dự phòng |
| Chưa | 4 | Tập 3 lần; phân vai; video phóng to chữ đọc được; đúng định dạng BTC |

Tính đạt = 1, một phần = 0,5: **5 / 12 (khoảng 42 %)**. Phần kỹ thuật (thiết kế, kiểm chứng, số đo) mạnh hơn nhiều so với phần trình bày và video. Phần trình bày chưa có bằng chứng nào trong repo.

**Rủi ro lớn nhất:** số ASIC trong README (400 MHz, 51,2 Gbps, 0,295 mm², DRC/LVS sạch) là của **AES-256-GCM**, theo cả hai báo cáo trong `docs/`. AES-128-GCM mới đến bậc FPGA. Nếu bài trình bày gọi là "AES-128-GCM" mà dùng số ASIC đó, hội đồng sẽ hỏi và nhóm mất điểm ở câu "số liệu này của thiết kế nào".

## 2. Dự án đang ở đâu trên design flow

Flow digital trong tài liệu (trang 5): Spec & architecture → RTL → Verification → Synthesis & STA → P&R, DRC/LVS → GDS / FPGA.

| Bước | AES-128-GCM | AES-256-GCM |
|---|---|---|
| Spec & architecture | Xong | Xong |
| RTL | Xong | Xong |
| Verification | Xong: testbench NIST tự kiểm (`edaplayground/tb_aes128_uart_wrapper.sv`), tag của IP so với thư viện chuẩn, 565 test Python pass | Xong: 14 kịch bản, 32/32 PASS, 100 % functional, cross và FSM coverage, 0 vi phạm SVA (theo báo cáo, testbench không có trong repo) |
| Synthesis & STA | FPGA: Libero, post-layout, 3 corner (slow_lv_lt, slow_lv_ht, fast_hv_lt), slack +9,809 ns ở 50 MHz | ASIC: Yosys + OpenSTA, Nangate 45 nm, **chỉ corner TT** |
| P&R, DRC/LVS | Chưa làm ASIC | Xong: ORFS 26Q2, DRC 0 lỗi / 383 luật, LVS khớp |
| GDS / FPGA | FPGA: PolarFire SoC MPFS095T, 26 551 4LUT, 7 191 DFF | GDS `6_final.gds`; FPGA 35 897 LUT, 8 233 FF |
| Ứng dụng | Showcase "IP bảo mật trong đời sống": camera, công tơ, firmware (Task 1–12 xong; Task 13 tổng duyệt trên kit chưa làm) | Video demo trên kit (theo báo cáo) |

## 3. Checklist 12 mục

### Design

| Mục | Kết quả | Bằng chứng | Còn thiếu |
|---|---|---|---|
| Spec có số và điều kiện | Một phần | Tần số, diện tích, thông lượng có số; FPGA có corner; M1 cho clock mỗi message (`output/showcase/measurements.json`) | Công suất: báo cáo sản phẩm ghi "8,12 W" không kèm điều kiện, không có power report, và con số khó tin với 0,295 mm² ở 45 nm. Spec "high security" thiếu câu "chưa xét side-channel" (tài liệu yêu cầu nói rõ) |
| Slide vị trí trên design flow | Một phần | Nội dung có (bảng ở mục 2, dòng trạng thái ở trang 9 báo cáo sản phẩm) | Chưa có slide; phải tách rõ AES-128 và AES-256 |
| Mỗi số gắn nhãn bậc, corner | Một phần | Showcase gắn nhãn mọi số: [kit], [RTL], [thiết kế], [PC], [ngoài], [ước tính] | Số ASIC không ghi corner (TT); tài liệu đòi slack ≥ 0 ở SS |
| Bảng so sánh có nguồn | Một phần | Bảng 6-3 báo cáo khoa học: 4 công trình có DOI. Showcase: SAME54, Xiphera trên PolarFire, OpenSSL trên PC (M2) | Không chuẩn hóa node (45 nm so với 180, 130, 65, 40 nm); không có FoM (Mbps/kGE); chưa có thiết kế AES-128-GCM trên FPGA để so cùng loại |

### Bài trình bày

| Mục | Kết quả | Bằng chứng | Còn thiếu |
|---|---|---|---|
| Câu giới thiệu một dòng | Một phần | Đoạn mở đầu 30 s ở `realtime_env/docs/showcase.md` §2.1 | Chưa theo khuôn "Chúng em thiết kế [IP] cho [bài toán], trên [FPGA/node], đạt [PPA] — tốt hơn [mốc]" |
| Tập 3 lần, đúng giờ | Chưa | | Task 13 (tổng duyệt trên kit) chưa làm |
| Phân vai nói và hỏi đáp | Chưa | README có vai kỹ thuật (DV, RTL, Synthesis) | Chưa có vai người dẫn, người điều khiển demo, người trả lời kỹ thuật |
| Slide dự phòng: timing, power, coverage | Một phần | Màn phụ lục (phím T): tài nguyên, timing, ba tầng thông lượng, M1, M2, giới hạn | Không có power; không có coverage của AES-128 |

### Video và demo

| Mục | Kết quả | Bằng chứng | Còn thiếu |
|---|---|---|---|
| Kịch bản theo từng cảnh | Đạt | `showcase.md` §2: từng cảnh, phím, câu nói, thời lượng (7–9 phút) | Nếu BTC đòi video 3 phút, cần cắt theo khung mẫu trang 21 |
| Design chạy, khớp golden model | Đạt | Màn hình hiện "Tag khớp thư viện chuẩn n/m"; self-test NIST trên kit; 565 test pass | Số đo trên kit (bảng §3.4 của `showcase.md`) vẫn "chờ đo" |
| Phóng to, chữ đọc được | Chưa | | Chưa có video demo AES-128 |
| Đúng định dạng BTC, nộp sớm | Chưa | | Chưa rõ định dạng và hạn nộp |

## 4. Năm câu hội đồng tìm (trang 4)

| Câu | Kết quả | Ghi chú |
|---|---|---|
| Vì sao cần một con chip? | Trả lời được | Showcase: camera, công tơ, firmware; số có nguồn và ngày (Phụ lục C); so với SAME54 và OpenSSL |
| Thiết kế đã đi tới đâu? | Trả lời được, cần tách biến thể | AES-256 tới GDS; AES-128 tới FPGA |
| Có chắc là đúng? | Một phần | AES-128 có KAT và đối chiếu thư viện chuẩn nhưng chưa có coverage; ASIC chỉ có TT corner |
| Tốt đến mức nào? | Một phần | Thiếu công suất đáng tin, thiếu FoM, thiếu chuẩn hóa node |
| Nhóm có hiểu sâu? | Trả lời được | `showcase.md` §4 chuẩn bị sẵn 10 câu khó, nói rõ giới hạn (phát lại do host chặn, key qua UART, độ dài bội 16 B) |

## 5. Bằng chứng riêng của nhóm Crypto & security (trang 11)

| Phải có | AES-128-GCM | Ghi chú |
|---|---|---|
| Pass test vectors | Có | NIST, trong testbench và self-test trên kit |
| Cycles/block | Có | M1: lõi nhận 1 block mỗi clock; 1 block mất 20 clock (giữ key) hoặc 34 clock (nạp lại key) |
| Mbps | Có | Lõi 6,4 Gbps [thiết kế]; engine 8,66 MB/s [RTL]; `uart12m` 0,823 MB/s [kit] |
| Mbps/kGE | Chưa | Chỉ tính được cho AES-256 ASIC: 51,2 Gbps / 186,6 kGE ≈ 274 Mbps/kGE (post-layout, TT) |
| Energy/bit | Chưa | Cần power report có activity thật |
| "Vì sao chọn algorithm này?" | Trả lời được | AES-128-GCM có trong TLS 1.3, QUIC, MLS, SRTP, MACsec, DLMS Suite 0 |
| "Key storage ở đâu?" | Trả lời được | Nói thẳng: key demo qua UART; sản phẩm thật cần kênh nạp khóa riêng (P3) |
| "Đã xét side-channel chưa?" | Chưa có câu trả lời | Không tài liệu nào trong repo nhắc tới. Câu đúng: "Chưa xét", kèm kế hoạch |

## 6. Mâu thuẫn số liệu cần sửa trước khi lên slide

1. **ASIC là AES-256.** Phải ghi "biến thể AES-256-GCM" cạnh mọi số ASIC, hoặc chạy ORFS cho AES-128.
2. **FPGA có hai bộ số.** README ghi 35 897 LUT, 8 233 FF (AES-256). AES-128 trên kit là 26 551 4LUT, 7 191 DFF.
3. **Latency.** README và báo cáo ghi 18 cycles; M1 đo AES-128 là 20 clock cho 1 block khi giữ key. Cần nói rõ hai số đo cái gì.
4. **Công suất 8,12 W.** Không có report gốc, không có điều kiện. Không nên đưa lên slide cho tới khi chạy lại.
5. **Corner.** Số ASIC ở TT. Ghi "TT" trên slide, hoặc chạy thêm SS.

## 7. Việc cần làm, xếp theo mức ưu tiên

| Mức | Việc | Hạn |
|---|---|---|
| P0 | Sửa 5 mâu thuẫn ở mục 6 trong slide và README | 30/11 |
| P0 | Câu giới thiệu một dòng theo khuôn; slide vị trí trên flow cho cả hai biến thể | 30/11 |
| P0 | Phân vai: người dẫn, người điều khiển demo, người trả lời kỹ thuật | 30/11 |
| P0 | Task 13: tổng duyệt trên kit, điền bảng §3.4 `showcase.md` | 03/12 |
| P0 | Tập trọn bài 3 lần có bấm giờ; quay lại 1 lần; tập 1 lần trước người ngoài đội | 01/12–04/12 |
| P0 | Hỏi BTC định dạng, thời lượng và hạn nộp video | Ngay |
| P1 | Video demo AES-128 theo khung 3 phút (trang 21): PASS N/N, plaintext và ciphertext cùng khung, khớp golden model, ghi rõ tua nhanh | 03/12 |
| P1 | Slide dự phòng: timing report, coverage, log PASS; phương án B (video) và C (ảnh, log) | 03/12 |
| P1 | Câu trả lời side-channel: "chưa xét", kèm kế hoạch (masking S-box, kiểm thời gian hằng) | 02/12 |
| P2 | Power report có activity (VCD/SAIF từ testbench) để có mW và energy/bit | Sau 04/12 nếu không kịp |
| P2 | Bảng so sánh: thêm Mbps/kGE, chuẩn hóa node, thêm một thiết kế AES-GCM trên FPGA | Sau 04/12 nếu không kịp |
| P3 | ORFS cho AES-128-GCM; STA ở SS corner; coverage cho AES-128 | Sau buổi trình bày |

## Phụ lục: cách kiểm lại

- Test Python: `py -3.12 -m pytest realtime_env/tests -q` cho 587 pass, 2 fail; cả 2 lỗi nằm trong `realtime_env/tests/test_menu (1).py`, một bản sao cũ không có trong git. Bỏ file đó thì 565 pass.
- M1, M2: `realtime_env/output/showcase/measurements.json` (M2: OpenSSL 4 427 MB/s khi bật AES-NI, 338 MB/s khi tắt).
- Timing FPGA AES-128: `AES-GCM-Libero/designer/aes128_uart_12m_top/aes128_uart_12m_top_max_timing_multi_corner.xml`.
- Số ASIC: `docs/BAO_CAO_SAN_PHAM_DU_THI_AES_GCM_1.pdf` trang 66–83 và `_2.pdf` trang 6–9.
