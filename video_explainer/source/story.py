"""Mô tả hình ảnh / animation của từng cảnh (dùng để sinh STORYBOARD.md)."""

STORY = {
    "s00_title": ("Mở đầu: dải 16 byte plaintext NIST (d9 31 32 25…) xáo trộn rồi chuyển thành ciphertext thật (42 83 1e c2…). "
                  "Tiêu đề lớn có glow cyan, gạch chân vàng mọc ra, 5 chip công nghệ bật lên kiểu back-out, dòng nhóm VLATsemi; "
                  "beat 2 hiện 4 phần của video.",
                  "Hook thị giác: dữ liệu 'biến hình' ngay khung đầu."),
    "s01_hook": ("Máy A → Máy B, gói tin chạy trên đường truyền. Beat 2: con mắt đỏ (đọc trộm). Beat 3: bút đỏ, byte 9c → 9d "
                 "(lấy từ TC12). Beat 4: mọi thứ chuyển xanh lá, gói thành 'CIPHERTEXT ‖ TAG', dấu ✓, chip AEAD.",
                 "Đỏ = mối đe dọa, xanh lá = được bảo vệ: màu mang nghĩa."),
    "s02_params": ("5 thẻ Key / IV / Block / AAD / Tag; mỗi beat thẻ tương ứng sáng lên, nhô lên 16 px, viền glow, mô tả hiện ra.",
                   "Thẻ chưa nói tới được làm mờ để mắt không bị kéo đi."),
    "s03_aes": ("Ma trận state 4×4 với giá trị AES thật (tính bằng aes_ref.py). Lần lượt: SubBytes (ô lật), ShiftRows (hàng trượt), "
                "MixColumns (quét từng cột), AddRoundKey (overlay ⊕ round key). Danh sách 4 bước bên phải tô vàng bước đang chạy; "
                "cuối cảnh: 10 ô vòng AES-128 và 14 ô vòng AES-256.",
                "Animation chính là phép toán, không phải trang trí."),
    "s04_ctr": ("3 làn song song: IV ‖ 00000002/3/4 → AES_K → keystream (chấm cyan chạy) → ⊕ với P1..P3 → C1..C3. Chip ghi chú "
                "IV ‖ 1 = J0 để dành cho Tag; thẻ 'Giải mã' ở cuối.",
                "Ba làn đồng thời nhấn mạnh tính song song của CTR."),
    "s05_ghash": ("Thẻ H = AES_K(0¹²⁸); chuỗi Horner X₀ → ⊕A1 → ·H → ⊕C1 → ·H → ⊕C2 → ·H → ⊕len → ·H → GHASH xuất hiện theo nhịp; "
                  "J0 và E_K(J0) ⊕ GHASH → TAG. Beat cuối: ví dụ thật TC11/TC12 (9c → 9d làm verify_pass 1 → 0).",
                  "Dựng công thức thành dây chuyền để người ngoài thấy 'tích lũy'."),
    "s06_iv": ("Thẻ cảnh báo đỏ nhịp thở; phép triệt tiêu C1 ⊕ C2 = P1 ⊕ P2 với gạch ngang chạy; thẻ xanh liệt kê IV tăng theo chunk "
               "(cafebabefacedbad decaf888 → …88b).",
               "Nối ngay lý thuyết với cách realtime_env xử lý."),
    "s07_top": ("Sơ đồ khối AES_GCM.sv: cột input bên trái, AES_CTR (KeyExpansion, counter_generator, FIFO, pipeline 12 ô) "
                "→ TagProcessing (GHASH, LengthBlockCounter), CU bên phải với nét đứt điều khiển. Từng khối glow theo beat; "
                "beat cuối ba dây H/E/CT có dòng chấm vàng chạy xuống.",
                "Giữ nguyên bố cục này làm 'bản đồ' cho Phần 3."),
    "s08_types": ("3 nguồn (khối 0, IV ‖ CTR+1, J0) có nhãn 01/10/11 hợp vào một pipeline; token có nhãn chạy liên tục qua 12 tầng; "
                  "đầu ra tách về H, keystream, E.",
                  "Token mang nhãn data_type = cách thấy được thiết kế 'một lõi, ba nhiệm vụ'."),
    "s09_features": ("3 thẻ đặc điểm (1 block/clock, Key Reuse, một giao diện) + bảng so sánh AES-128 vs AES-256 hiện từng hàng.",
                     "Số liệu dạng bảng để đọc nhanh."),
    "s10_keyexp": ("w0..w3 → GFunction (RotWord/SubWord/AddRcon) → chuỗi XOR tạo w4..w7; code panel 4 dòng assign rồi chuyển "
                   "highlight sang Counter; dãy round_key[0..10] sáng dần theo round_index; thẻ cuối nói về bản 256 bit.",
                   "Sơ đồ và code đặt cạnh nhau, highlight đồng bộ với beat."),
    "s11_sbox": ("LUT 256×8 bị gạch đỏ vs 'mạch tổ hợp'; chuỗi trường GF(2⁸) → GF((2⁴)²) → GF(((2²)²)²); sơ đồ MultiplicativeInv: "
                 "Imp → aH/aL → S, C, X → ⊕ → Inv → 2×X → ImpInv → Affine.",
                 "Chỉ mô tả thiết kế, không đi vào đại số chi tiết."),
    "s12_pipeline": ("12 ô tầng (first, R1..R9, last, reg11) với rk[i]; các block H, KS1..KS16, E trượt qua mỗi 'chu kỳ'; "
                     "zoom AES_round (register → SubBytes → ShiftRows → MixColumns → AddRoundKeys); 2 code card AES_finish và data_req.",
                     "Bộ đếm chu kỳ góc phải giúp cảm nhận độ trễ 12 chu kỳ."),
    "s13_counter": ("Bit-field counter_block = IV(96) ‖ CTR+1(32); thẻ J0_register; bộ đếm chạy tới ffffffff chuyển đỏ (overflow); "
                    "FIFO 16 ô nạp P1..P6 rồi xả; XOR với keystream ra data_out.",
                    "FIFO được vẽ thật 16 ô để thấy độ sâu."),
    "s14_gfmul": ("Công thức Karatsuba P1/P0/P2; kim tự tháp 1-3-9-27-81 khối X128 → X8; ReductionBlock 256 → 128 bit mod "
                  "x¹²⁸+x⁷+x²+x+1; chip bit-reverse.",
                  "Kim tự tháp đếm được làm con số 81 vs 256 trở nên trực quan."),
    "s15_ghash_rtl": ("Vòng phản hồi MUX(AAD/CT/length) → ⊕ → GF128bitMultiply(×H) → ghash_out → quay lại; code GHASH.sv; "
                      "LengthBlockCounter đếm byte +16, bit-field {AAD_cnt,000,CT_cnt,000}.",
                      "Ô MUX sáng lần lượt theo thứ tự xử lý thật."),
    "s16_tagproc": ("3 thanh ghi H_reg / E_reg / tag_ref_reg kèm điều kiện reset; ghash_out ⊕ E_reg → tag → so sánh '==' → "
                    "verify_pass; code verify_pass và CT mux theo mode.",
                    "Ghi rõ H_reg reset bởi load_key để giải thích Key Reuse."),
    "s17_cu": ("FSM 11 trạng thái dạng hai hàng; nét đứt cho các nhánh tắt (mode=0, Key Reuse, no_AAD, không có IV); trạng thái "
               "hiện hành đổi màu vàng và đi theo 3 kịch bản: mã hóa, giải mã, key reuse; khung dưới hiển thị tín hiệu ra của trạng thái.",
               "Token trạng thái chạy theo đường đi thật của CU.sv."),
    "s18_env": ("PC với menu terminal của main.py; 4 đường --link với tốc độ; FPGA gồm aes_gcm_engine và AES core; 3 thẻ --sim.",
                "Đường mặc định uart12m có dòng chấm vàng chạy."),
    "s19_wrapper": ("Hai miền clock (120 MHz / 50 MHz) tô nền khác màu; uart_rx/tx → uart_cdc_link → RX FIFO (thanh mức đầy) → "
                    "packet_parser → Wrapper FSM (8 trạng thái, ô sáng chạy vòng) ↔ AES_GCM → packet_builder → uart_tx.",
                    "Màu nền miền clock thay cho chú thích dài."),
    "s20_protocol": ("Bit-field gói [CMD 1B][LENGTH 1B][PAYLOAD]; bảng lệnh 0x01–0x07 và bảng phản hồi 0x81–0xE2 hiện theo hàng; "
                     "chip giới hạn 240 B; dải cảnh báo đỏ cho trường hợp tag sai.",
                     "Hai bảng đối xứng: vàng = PC→FPGA, cyan = FPGA→PC."),
    "s21_py_protocol": ("Code build_packet/parse_packets (rút gọn) với highlight; thẻ 'đọc từng dòng'; ví dụ thật build_packet(0x02, iv) "
                        "thành 14 ô byte 02 0c ca fe ba be…",
                        "Giải thích Python ở mức người mới học."),
    "s22_build_tx": ("Thanh dữ liệu 921 600 byte bị cắt thành chunk; code build_tx highlight theo beat; 4 thẻ chunk với IV …888 → …88b "
                     "và chuỗi chip IV/AAD/PT/START, chunk cuối có zero_pad.",
                     "Thẻ chunk xếp cạnh code để thấy vòng for tạo ra gì."),
    "s23_links": ("Dải 50 ô trượt: xanh = đã phản hồi, vàng = 32 message đang bay, xám = chờ; thanh 'phản hồi chưa đọc' với vạch đỏ 1900 B; "
                  "3 thẻ pyserial / pyftdi / socket kèm code; dải ghi chú firmware ESP32.",
                  "Cửa sổ trượt được animate thay vì mô tả bằng chữ."),
    "s24_model": ("Code run_message (pycryptodome) + 4 thẻ bước AES.new → update → encrypt → digest; bảng log TAG minh họa KHỚP/LỆCH "
                  "(tag dòng 0,1 là giá trị thật với key/IV NIST, dòng 2 giả lập lỗi); chip class Engine.",
                  "Ghi chú rõ phần minh họa để không gây hiểu nhầm."),
    "s25_camera": ("3 làn thread nối bằng queue có dòng chấm; biểu đồ cột JPEG ~36 KB vs H.264 ~4 KB; mockup cửa sổ camera 3 khung "
                   "(ảnh vẽ trừu tượng, khung giữa là nhiễu ciphertext động), hàng chỉ số, chu kỳ TAG FAIL / chờ khung I.",
                   "Ảnh minh họa vẽ vector, không dùng footage thật."),
    "s26_libs": ("Bảng 8 thư viện ngoài (thư viện – công dụng – module) + hàng chip thư viện chuẩn.",
                 "Tổng kết phần Python."),
    "s27_results": ("3 cột số liệu lớn: kiểm chứng, ASIC Nangate 45 nm, FPGA PolarFire — số liệu lấy từ README.md.",
                    "Chữ số lớn, chú thích nhỏ: đọc trong 1 giây."),
    "s28_outro": ("Chuỗi 4 thẻ Thuật toán → RTL → FPGA → Python host có dòng chấm chạy; logo chữ AES-GCM IP Core; nhạc fade out, chime.",
                  "Kết vòng với tiêu đề mở đầu."),
}
