# Showcase AES-128-GCM: kịch bản thuyết trình và bảng số liệu

Tài liệu cho buổi demo "IP bảo mật trong đời sống" (P0 xong trước 04/12/2026). Thiết kế đầy đủ ở [showcase_design.md](showcase_design.md).

**Cách đọc số hiệu nguồn:**
- **[C-n]** là dòng n của Phụ lục C trong `showcase_design.md` (số liệu đã rà soát nguồn). Dòng ⏳ là nguồn cũ hơn 2 năm: khi nói phải nêu năm.
- **[B-n]** là dòng n của bảng Phụ lục B (hồ sơ IP): 1 tài nguyên, 2 clock, 3 lõi, 4 engine và `uart12m`, 5 SAME54, 6 Xiphera, 7 chỗ trống trên chip.
- **[M1]** là bảng clock mỗi message của lõi, đo bằng QuestaSim: `output/showcase/measurements.json`, khóa `m1`. File này nằm trong `.gitignore`: chép nó sang máy demo, nếu không màn phụ lục ghi "M1: chưa đo" và "M2: chưa đo" (số đo vẫn có ở mục 3 của tài liệu này).
- **§n** là mục n của `showcase_design.md`; số lấy từ thiết kế, không phải số đo.
- Nhãn trên màn hình: [kit], [giả lập], [RTL], [thiết kế], [PC], [ngoài], [ước tính]. Khi chạy với `--sim`, số trên màn hình mang nhãn [giả lập]: nói rõ "đây là giả lập", không nói là kit.

## 1. Cách chạy

```bash
python realtime_env/main.py showcase                       # kit, UART 12 Mbaud, tự tìm cổng
python realtime_env/main.py showcase -p COM12              # chỉ định cổng
python realtime_env/main.py showcase --sim model           # không cần kit
python realtime_env/main.py --advanced showcase --sim emu  # giả lập đúng nhịp của link, gần kit nhất
python realtime_env/main.py --advanced showcase --sim emu --source clip.mp4   # không có webcam
```

- **Menu:** chạy `python realtime_env/main.py`, chọn `4 Showcase`, rồi chọn chạy trên FPGA hay giả lập.
- **Không có webcam:** thêm `--advanced --source <video>`; video được phát lặp ở nhịp của chính nó. `--camera-index N` chọn webcam khác (cũng cần `--advanced`).
- **`--sim rtl` bị từ chối:** `Showcase cần thời gian thực: dùng --sim emu hoặc model`.
- **Key:** mỗi cảnh tự tạo key ngẫu nhiên lúc mở showcase; không cần đưa `--key`, `--iv`, `--aad`. Không dùng `--mono` (§4.2).
- **Log:** mỗi lần chạy ghi một file trong `logs/` (README, mục Log). Showcase ghi một dòng `EVENT` cho mỗi chỉ số và lệnh của công tơ (kèm bộ đếm, IV và kết quả), mỗi kết quả firmware (khoảng bộ đếm, IV đầu), mỗi tấn công camera bị chặn, mỗi đoạn ghi của cảnh lưu trữ (số khung, byte, chunk, thời gian IP niêm phong, MB/s) và mỗi lần phát lại thẻ (thời gian IP mở, MB/s, kết quả từng file), một dòng `STAT call` mỗi giây của cuộc gọi (khung gửi, nghe được, câm, bị chặn, link p95, xử lý p95, phần trăm link trên thời gian thực), và khi đóng cửa sổ chép màn tổng kết vào các dòng `INFO summary`. Từ đó kiểm được: không IV nào lặp, và màn tổng kết khớp log.

### Bảng phím

| Phím | Việc |
|---|---|
| 1 | Cảnh camera gia đình |
| 2 | Cảnh công tơ điện |
| 3 | Cảnh cập nhật firmware |
| 4 | Cảnh lưu trữ an toàn (thẻ nhớ camera) |
| 5 | Cảnh cuộc gọi |
| 0 | Màn tổng kết |
| T | Màn phụ lục kỹ thuật (bấm lần nữa để đóng) |
| Q, Esc | Thoát |

| Phím trong cảnh | Camera (1) | Công tơ (2) | Firmware (3) |
|---|---|---|---|
| E | Bật hoặc tắt E2EE | không dùng | không dùng |
| U | không dùng | không dùng | Cài bản thật 1.2.0 |
| F | Lật 1 bit khung hiện tại | Sửa chỉ số kế tiếp trên đường truyền | Sửa 1 byte ở chunk giữa gói |
| R | Phát lại khung cũ khoảng 5 giây trước | Phát lại lệnh "CẮT ĐIỆN" đã bắt được | Gửi lại gói 1.1.0 cũ (hạ cấp) |
| I | Chèn khung giả | Giả lệnh cắt điện khi không có key: IP từ chối, đếm vào "Giả lệnh" | Firmware giả không có key |
| C, D | không dùng | Gửi lệnh "CẮT ĐIỆN" và "ĐÓNG ĐIỆN" | không dùng |

| Phím trong cảnh | Lưu trữ (4) | Cuộc gọi (5) |
|---|---|---|
| G | Đóng đoạn đang ghi ngay (không chờ đủ 10 khung) | không dùng |
| P | Phát lại cả thẻ: IP mở mọi chunk, kiểm số thứ tự | không dùng |
| S | Trộm thẻ: xem file trên máy khác (bấm lần nữa để trả) | không dùng |
| N | Thẻ mới, key mới (bộ đếm IV vẫn tăng tiếp) | không dùng |
| F | Lật 1 bit giữa một file | Lật 1 bit khung thoại kế tiếp: khung câm |
| D | Xóa một đoạn | không dùng |
| R | Đổi chỗ hai đoạn | Phát lại khung thoại 2 giây trước |
| I | Chèn đoạn giả không có key | Chèn khung thoại giả không có key |
| A | không dùng | Loa phát thiết bị B hoặc server (cần `sounddevice`) |

Các tấn công F, D, R, I của cảnh lưu trữ cần ít nhất 3 đoạn trên thẻ ("Cần ít nhất 3 đoạn trên thẻ: bấm G hoặc chờ"); sau mỗi tấn công cảnh tự phát lại thẻ để thấy kết quả. Phím R của cuộc gọi cần 2 giây cuộc gọi đầu ("Chưa đủ 2 giây cuộc gọi để phát lại").

Phím F, R, I của camera chỉ có tác dụng khi E2EE đang bật; thanh chân trang báo "Bật E2EE trước (phím E)" nếu quên. Phím R của camera báo "Chưa có khung cũ để phát lại" nếu bấm trong khoảng 5 giây đầu sau khi bật E2EE. Phím R của công tơ báo "Chưa bắt được lệnh cắt điện nào để phát lại" nếu chưa từng bấm C.

### Tấn công từ máy khác

Người tấn công ngồi ở máy khác. Có hai mức; cả hai chạy được với `--sim model` hoặc `--sim emu`, chưa tổng duyệt trên kit.

**Mức 1: điều khiển qua SSH.** Showcase mở cổng điều khiển `127.0.0.1:47800` (tắt bằng `--control-port 0`). Cổng chỉ nghe trong máy, nên người ở xa phải vào bằng SSH với tài khoản riêng:

```bash
ssh demo@<IP máy demo>
python realtime_env/main.py attack camera flip     # một lệnh
python realtime_env/main.py attack                 # dấu nhắc attack>, gõ help để xem lệnh
```

- Lệnh là `<cảnh> <hành động>`: `camera e2ee|flip|replay|inject`, `meter cut|restore|flip|replay|inject`, `firmware install|flip|downgrade|inject`, `storage record|play|steal|newcard|flip|delete|swap|inject`, `call flip|replay|inject|speaker`, hoặc `summary`, `appendix`.
- Cửa sổ chuyển sang cảnh đó và bấm đúng phím của cảnh, thanh chân trang ghi "Từ xa: ...", log ghi một dòng `EVENT remote` kèm địa chỉ người gửi.
- Dữ liệu không rời máy demo: SSH chỉ là kênh điều khiển kẻ tấn công vốn đã nằm trong cảnh (đám mây, máy chủ ở giữa).

**Mức 2: máy chuyển tiếp thật ở giữa.** Máy của người tấn công chạy relay; showcase gửi mọi gói đi qua vùng không tin cậy sang máy đó rồi nhận lại:

```bash
python realtime_env/main.py relay                         # trên máy tấn công, nghe 0.0.0.0:47900
python realtime_env/main.py showcase --relay <IP máy tấn công>   # trên máy demo
```

- Tại dấu nhắc `relay>` gõ `flip`, `replay`, `inject` hoặc `drop`, có thể kèm luồng: `camera`, `call`, `firmware`, `meter-up`, `meter-down` (bỏ trống là batch kế tiếp). `quiet` ẩn dòng của từng batch, `quit` thoát. Người tấn công có thể vào máy relay bằng SSH.
- Relay chỉ thấy những gì một máy chủ nghe lén thấy: header AAD rõ, ciphertext, tag. Nó không có key.
- Showcase phân loại theo kết quả, không theo lời relay: gói bị sửa (`net_modified`) và gói giả (`net_forged`) do IP từ chối, gói phát lại (`net_replay`) do bộ đếm chặn (firmware cũ do kiểm phiên bản trong AAD), gói mất (`net_dropped`) làm khung câm, khung camera lỗi tag, chỉ số hoặc lệnh không tới. Màn tổng kết có bốn dòng "... (máy giữa)".
- Mở cổng 47900 ở tường lửa máy tấn công. Máy relay ghi log riêng `logs/*relay*`.

**Giới hạn, nói thẳng khi trình bày:**
- Mức 2 vẫn chỉ có một kit: camera và app chủ nhà cùng chạy trên máy demo, nhưng byte thật sự đi ra mạng và quay về. Cảnh lưu trữ không đi qua relay (thẻ nhớ không có "đường giữa").
- SSH vào máy giữ key (máy demo ở vai thiết bị) là thua; mô hình đe dọa của E2EE là máy chủ ở giữa bị chiếm, không phải đầu cuối.
- Relay dừng hoặc mất mạng thì batch đó báo lỗi như link chết; batch sau tự nối lại.

## 2. Kịch bản theo phút

| Phần | Thời lượng | Phím | Ghi chú |
|---|---|---|---|
| Mở đầu | 30 s | (cửa sổ đang ở cảnh 1) | Chưa bấm gì |
| Camera | 3 phút | 1, E, F, R, I | P0 |
| Lưu trữ | 2 phút | 4, G, S, F, D, R | P0 (từ 29/11); vào cảnh sớm để thẻ có sẵn 3 đoạn, hoặc bấm G ba lần |
| Cuộc gọi | 2 phút | 5, A, F, R, I | P0 (từ 29/11) |
| Firmware | 1–2 phút | 3, F, U, R, I | Cảnh P1; F trước U để thông báo là "giữ 1.1.0" |
| Công tơ | 2–3 phút | 2, C, D, F, R, I | P2 (hạ từ P0 ngày 29/11); làm nếu còn thời gian |
| Tổng kết | 30 s | 0 | |
| Phụ lục | khi hội đồng hỏi | T | Không nằm trong thời lượng |

Tổng: 9 đến 11 phút với cả năm cảnh. Bỏ công tơ (P2) thì còn 7 đến 8 phút.

Lời nói dưới đây là gợi ý; đoạn trong ngoặc kép là câu mang số, mỗi số kèm số hiệu nguồn ở cuối câu.

### 2.1. Mở đầu (30 s)

> "Camera, công tơ điện, đầu ghi hình đều là thiết bị IoT, và thế giới có khoảng 21,1 tỷ thiết bị như vậy năm 2025 [C-24]. IP AES-GCM chúng em làm không phải để thay Messenger: Messenger đã mã hóa đầu cuối mặc định từ tháng 12/2023 [C-19]. Giá trị của IP nằm ở những thiết bị chưa có điều đó. Chúng em đưa IP vào những thiết bị quen thuộc: camera, thẻ nhớ của nó, cuộc gọi, bản cập nhật, và để quý vị tự tay tấn công."

- Messenger, và vì sao không chọn hướng đó: Phụ lục A, §1.
- Nói ngay một câu về nhãn: "Con số nào cũng ghi nguồn và nhãn [kit], [giả lập] hay [thiết kế]."

### 2.2. Cảnh camera (3 phút)

**Bấm 1.** Màn hình ghi "E2EE tắt", khung giữa "Đám mây, kẻ nghe lén thấy: video rõ" viền đỏ, và dòng "Video rời nhà ở dạng rõ. Bấm E để bật E2EE."

> "Đây là camera giá rẻ hôm nay: video rời nhà ở dạng rõ. Ở Việt Nam có hơn 800 000 camera để lộ hình công khai, số của Bộ TT&TT năm 2024 [C-1]. Nguyên nhân là mật khẩu yếu hoặc mặc định và không cập nhật phần mềm [C-2]. Và hình đó bị bán: quyền xem camera được rao theo gói 150 000 đến 800 000 đồng [C-3]."

**Bấm E.** Footer: "E2EE bật: đám mây chỉ thấy ciphertext". Khung giữa thành các ô ciphertext thật; khung phải là "App chủ nhà: IP giải mã và xác thực".

> "Bật E2EE: kẻ ở giữa chỉ thấy các ô nhiễu này. Mỗi khung H.264 được IP mã hóa AES-GCM-128, rồi lại đưa qua IP để giải mã và kiểm tag. Một nhà thông minh trung bình chịu 29 cuộc tấn công mỗi ngày, so với 10 cuộc năm 2024 [C-5]."

**Chỉ vào các ô số đo.** Hai ô `Xử lý` (fps) và `Trễ p95` nằm trong các thẻ số của cửa sổ camera. Dải số ở đáy (cập nhật mỗi 0,25 s) có `Link x% của 1,2 MB/s`, `Lõi IP x% của 800 MB/s [thiết kế]`, số tấn công bị chặn theo loại và `Tag khớp thư viện chuẩn n/m message`: m là số message IP mã hóa đã được thư viện chuẩn tính lại tag, n là số khớp (phải bằng m). Số thập phân viết dấu phẩy.

> "Dải số này đọc từ chính đường truyền. Đường UART là 1,2 MB/s; lõi IP là 800 MB/s [B-3], nên ngay cả khi đường UART đầy, lõi mới dùng 0,15 % công suất; con số thật hiện ngay trên màn hình. Và mỗi tag IP tính đều được so với thư viện chuẩn: n trên n khớp."

**Bấm F (lật 1 bit).** Footer "Đã gửi: lật 1 bit"; khung phải chuyển đỏ "TAG FAIL", dòng dưới "Khung n: Lật 1 bit", sau đó "chờ khung I" cho tới khi có khung IDR.

> "Em lật đúng một bit của khung đang bay. IP tính tag khác đi và báo `VERIFY_FAIL`, không nhả plaintext. Khung H.264 phụ thuộc nhau nên hình chờ khung I kế tiếp."

**Bấm R (phát lại)**, khoảng 5 giây sau khi bật E2EE (§4.3). Khung phải đỏ "BỊ CHẶN", dòng dưới "Khung n: Phát lại khung cũ" và "IP xác thực IV, so bộ đếm ở host".

> "Giờ em chèn lại một khung cũ nguyên vẹn. Khung này tag hoàn toàn hợp lệ, nên IP không phân biệt được. Việc chặn do bộ đếm: bên nhận chỉ nhận bộ đếm lớn hơn bộ đếm cuối. Nói thẳng: IP xác thực IV, việc so bộ đếm làm ở host."

**Bấm I (khung giả).** Khung phải đỏ "TAG FAIL", dòng dưới "Khung n: Khung giả". "BỊ CHẶN" chỉ dành cho khung tag đúng mà bộ đếm chặn (phát lại); khung IP bác tag luôn là "TAG FAIL".

> "Khung giả với tag ngẫu nhiên: IP bác. Bộ đếm chặn lại tấn công phát lại, tag chặn tấn công sửa và giả. Số tấn công bị chặn theo từng loại hiện ngay trên dải số."

**Chuyển cảnh:** "Hình đi qua mạng đã an toàn. Còn hình nằm lại trên thẻ nhớ của camera thì sao?"

Nếu hội đồng hỏi về quy định: "QCVN 11:2026/BCA, hiệu lực 01/07/2026, yêu cầu 2.2.1 bắt buộc mật mã an toàn cho kênh giao tiếp của camera giám sát [C-6]."

### 2.3. Cảnh lưu trữ an toàn (2 phút)

Phím và thông báo đã kiểm với `scene_storage.py`. Camera giữ 1 khung mỗi giây và đóng một đoạn mỗi 10 khung; vào cảnh sớm (hoặc bấm G ba lần) để thẻ có ít nhất 3 đoạn.

**Bấm 4.** Ba thẻ: "Camera ghi thẻ nhớ", "Thẻ nhớ (output/sdcard)", "Đầu ghi phát lại: IP kiểm từng đoạn".

> "Thẻ nhớ của camera là nơi đoạn ghi nằm lâu nhất, và trộm một chiếc thẻ dễ hơn hack một máy chủ. Luật Bảo vệ dữ liệu cá nhân có hiệu lực từ 01/01/2026 [C-17]. Theo IBM tháng 7/2026, một vụ lộ dữ liệu trung bình tốn 4,99 triệu USD [C-16]."

- Mỗi đoạn được IP niêm phong thành các chunk 240 B trước khi ghi; AAD mỗi chunk gồm số đoạn, số thứ tự chunk, tổng chunk và thời gian. Phát lại (P): IP mở mọi chunk, rồi kiểm số thứ tự đoạn trong AAD.
- **S** trộm thẻ: thẻ giữa hiện nội dung file như ảnh, chỉ thấy nhiễu; đếm vào "sd_stolen".
- **F** lật 1 bit giữa một file: "TAG FAIL ở chunk k: không phát"; đếm vào "sd_modified".
- **D** xóa một đoạn: mọi tag còn lại đều đúng, nhưng số đoạn trong AAD lộ chỗ hổng: "thiếu đoạn ...". Đoạn cuối bị xóa cũng lộ, vì camera nhớ mình đã ghi tới đoạn nào.
- **R** đổi chỗ hai đoạn: "tên file lệch AAD: bị đổi chỗ", vì số đoạn nằm trong AAD đã xác thực.
- **I** chèn đoạn giả không có key: "TAG FAIL"; đếm vào "sd_fake".
- **N** thẻ mới khi muốn làm lại: key mới, nên file chép từ thẻ cũ sang không mở được; bộ đếm IV vẫn tăng tiếp.
- Thẻ ghi vòng: giữ 6 đoạn mới nhất (khoảng 1 phút), đoạn cũ nhất bị ghi đè, để mỗi lần phát lại chỉ mất dưới một giây trên kit.
- **Nói thẳng:** key nằm trong camera; ai lấy được cả camera và moi được key thì đọc được thẻ. Ổ đĩa thường dùng XTS; GCM hợp với lưu theo đoạn vì phát hiện được sửa, xóa và đổi chỗ.

**Chuyển cảnh:** "Hình và đoạn ghi đã xong. Giờ đến giọng nói."

### 2.4. Cảnh cuộc gọi (2 phút)

Phím và thông báo đã kiểm với `scene_call.py`. Âm thanh là giọng tổng hợp, hoặc file WAV 16 bit qua `--advanced showcase --audio clip.wav`. Có `sounddevice` thì loa phát được; không có thì cảnh chỉ vẽ dạng sóng.

**Bấm 5.** Ba dạng sóng: "Điện thoại A", "Server, kẻ nghe lén", "Thiết bị B: IP giải mã và xác thực".

> "Messenger đã mã hóa đầu cuối cuộc gọi 1:1 mặc định từ tháng 12/2023 [C-19], và điện thoại có lệnh AES trong CPU. Còn chuông cửa có hình, bộ đàm, thiết bị giá rẻ thì không. SRTP, chuẩn mã hóa cuộc gọi, có bộ AES-128-GCM [C-15]."

- Điện thoại A mã hóa mỗi khung 20 ms (160 B μ-law, 10 block) bằng thư viện chuẩn; thiết bị B nhờ IP giải mã và xác thực, 4 khung (80 ms) mỗi lần truyền.
- **A** đổi loa sang server: chỉ nghe nhiễu. Bấm lần nữa để nghe lại thiết bị B.
- **F** lật 1 bit khung kế tiếp: IP trả `VERIFY_FAIL`, khung đó câm (vạch đỏ trên dạng sóng B); đếm vào "voice_flip".
- **R** phát lại khung 2 giây trước: bộ đếm chặn trước khi tới IP; đếm vào "voice_replay".
- **I** khung giả không có key: IP từ chối; đếm vào "voice_fake".
- Trễ: ITU-T G.114 lấy 400 ms làm trần quy hoạch, và dưới 150 ms thì đa số ứng dụng không bị ảnh hưởng [C-25]. Trễ xử lý thật nằm trong log (`STAT call`, "xử lý p95", cộng 80 ms gom khung); chỉ nói con số sau khi đo trên kit (§3.4).

### 2.5. Cảnh firmware (1–2 phút)

Phím và thông báo dưới đây đã kiểm với `scene_firmware.py`. Mỗi phím cài chờ vài giây trên kit (cả ảnh đi qua IP, cửa sổ đứng trong lúc đó). Thanh tiến trình không chạy dần trên kênh nào (kit, `--sim emu` hay `--sim model`): cửa sổ không vẽ lại trong lúc IP mở gói, nên thanh nhảy thẳng lên 100 % khi xong. Bấm theo thứ tự 3 → F → U → R → I.

**Bấm 3.**

> "Cập nhật firmware là cửa vào của botnet. Bộ Tư pháp Mỹ tháng 3/2026: bốn botnet nhiễm hơn 3 triệu thiết bị, phần lớn là webcam, đầu ghi hình và router [C-7]. Cloudflare ghi nhận DDoS kỷ lục 31,4 Tbps [C-8]. QCVN 135 (nay được QCVN 11:2026/BCA thay từ 01/07/2026) yêu cầu dùng mật mã khi cập nhật và kiểm tra toàn vẹn bản cập nhật [C-6]."

- Hãng niêm phong ảnh firmware 256 KB thành 1 093 chunk 240 B bằng thư viện chuẩn; AAD mỗi chunk gồm kiểu máy, phiên bản, số thứ tự chunk và tổng chunk (§4.3). IP mở cả gói trong một lượt; máy chỉ cài khi mọi tag đúng, số thứ tự đủ và liên tục, và phiên bản mới hơn. Thẻ phải của màn hình có thanh tiến trình (số chunk IP đã mở) và phiên bản đang chạy, bắt đầu ở 1.1.0.
- **F** sửa 1 byte ở chunk giữa gói (chunk 546), trước khi cài bản mới: "IP từ chối chunk 546: giữ 1.1.0"; đếm vào "fw_modified".
- **U** cài bản thật: "Đã cài 1.2.0".
- **R** gửi lại gói 1.1.0 hợp lệ đã bắt lúc mở cảnh (bấm sau U): "Tag hợp lệ nhưng phiên bản cũ hơn: từ chối hạ cấp", vì phiên bản nằm trong AAD đã được xác thực; đếm vào "fw_downgrade".
- **I** firmware giả không có key (dữ liệu và tag ngẫu nhiên): "IP từ chối firmware giả ở chunk 0"; đếm vào "fw_fake".
- **Nói thẳng:** key đối xứng dùng chung cả dòng sản phẩm thì lộ ở một máy là lộ cả dòng. Sản phẩm thật thêm chữ ký số; IP lo giải mã và kiểm toàn vẹn.

### 2.6. Cảnh công tơ (2–3 phút, P2: chỉ khi còn thời gian)

**Bấm 2.** Ba thẻ: "Công tơ nhà bạn", "Đường truyền", "Công ty điện lực (head-end)". Mỗi giây trên màn hình ứng với 15 phút dùng điện (§4.3); mỗi lần đọc thêm 0,25 kWh (tham số của cảnh, không phải số liệu thật).

> "Công tơ là nơi tiền điện được tính. Ấn Độ thất thoát 15,04 % điện năng ở khâu phân phối, năm tài chính 2024-25 [C-10]. Brazil năm 2025 mất 45 TWh phi kỹ thuật, bằng 7,1 % điện năng đưa vào lưới [C-10]. Thế giới có khoảng 1,42 tỷ công tơ thông minh, phủ khoảng 55 % hộ [C-12]. Phần lớn công tơ đạt chứng nhận DLMS UA hỗ trợ AES-GCM-128 (Security Suite 0): chuẩn quốc tế, nguồn 2023 [C-14]."

- Nói "Công ty điện lực", không nói tên thương hiệu. Không nói "EVN" trên sân khấu.
- Chỉ vào dải hex ở thẻ giữa: "Kẻ nghe lén chỉ thấy ciphertext và tag."
- Chỉ vào thẻ phải: "Tiền điện: x đ [ước tính]. Giá minh họa 2 500 đồng/kWh." (§4.3)
- Nhãn: số kWh trên công tơ là [giả lập] (cảnh tự cộng 0,25 kWh mỗi giây, cả khi chạy trên kit); head-end mở chỉ số bằng thư viện chuẩn trên máy tính nên ghi [PC]. Phần chạy trên kit là IP niêm phong chỉ số và xác thực lệnh.

**Bấm F.** Footer "Kẻ tấn công sẽ sửa chỉ số kế tiếp"; trong giây kế tiếp dòng đỏ trên đường truyền và thẻ phải ghi "Head-end từ chối: chỉ số bị sửa".

> "Em sửa chỉ số kế tiếp để giảm tiền điện. Head-end mở bằng thư viện chuẩn, tag không khớp, từ chối. Hai bên là hai cài đặt độc lập cùng ra một kết quả."

**Bấm C rồi D.** C: "Đã cắt điện", biểu tượng nhà xám, "Mất điện". D: "Đã đóng điện".

> "Lệnh đi xuống thì ngược lại: head-end mã hóa, IP của công tơ xác thực. Công tơ chỉ thi hành khi IP trả `VERIFY_PASS` và bộ đếm còn mới."

**Bấm R (sau C và D).** Footer "IP xác thực đúng nhưng bộ đếm cũ: bỏ lệnh phát lại"; nhà vẫn có điện.

> "Em bắt lệnh CẮT ĐIỆN lúc nãy và phát lại sau khi điện đã đóng. Tag đúng, nên IP bảo hợp lệ. Nhưng bộ đếm đã cũ nên công tơ bỏ. Không có bộ đếm, ai nghe lén một lệnh cắt điện đều cắt điện được nhà người khác."
- **Nói đúng giới hạn:** cách này không chống được tấn công chuyển tiếp tín hiệu (relay) (Phụ lục D).

**Bấm I (giả lệnh cắt điện).** Footer "IP từ chối lệnh giả"; đường truyền có dòng đỏ "HES #n … CẮT giả"; điện giữ nguyên; đếm vào "Giả lệnh" trên dải số.

> "Em tự bịa một lệnh cắt điện, không có key: ciphertext và tag đều ngẫu nhiên. IP bác ngay, nhà vẫn có điện."

### 2.7. Tổng kết (30 s)

**Bấm 0.** Màn tổng kết: "Message IP đã xử lý (mã hóa + giải mã)", "Tag khớp thư viện chuẩn: n/m message" (m là số message mà IP và thư viện chuẩn cùng xử lý ở hai đầu: tag camera, chỉ số công tơ, lệnh của head-end, chunk firmware của hãng; gói bị kẻ tấn công sửa hay bịa không tính vào m), số tấn công bị chặn theo loại, số IV lặp, "0 byte plaintext ra đám mây trong chế độ E2EE [thiết kế]" (đúng theo cách dựng, không phải số đếm), và danh sách chuẩn.

> "Trong buổi này IP đã xử lý n message, tag khớp thư viện chuẩn m trên m, chặn đủ số tấn công như trên màn hình. Đây là số đếm của lần chạy [kit] (hoặc [giả lập] khi chạy giả lập). Và theo thiết kế, ở chế độ E2EE không byte plaintext nào ra đám mây. Cùng một IP này đúng chuẩn của TLS 1.3, QUIC, MLS/RCS, SRTP, MACsec và DLMS [C-15]."

### 2.8. Phụ lục (khi hội đồng hỏi, phím T)

Màn phụ lục có: tài nguyên, timing, ba tầng thông lượng, bảng M1, M2 (nếu đã đo), SAME54, giới hạn của IP. M1 và M2 đọc từ `output/showcase/measurements.json`; file này không có trong git, nhớ chép sang máy demo. Đọc thẳng từ màn hình; bảng số ở mục 3 có đủ nguồn.

## 3. Bảng số liệu

### 3.1. Số liệu ngoài (Phụ lục C)

| Số | Dùng ở | Nguồn | Ngày nguồn |
|---|---|---|---|
| Hơn 800 000 camera lộ hình ở Việt Nam; khoảng 360 000 (45 %) có lỗ hổng | Camera | [C-1] ⏳ | Bộ TT&TT, số liệu đến 05/2024, đăng 08/2024 |
| Nguyên nhân: mật khẩu yếu hoặc mặc định, không cập nhật, thiết bị rẻ không rõ nguồn gốc | Camera | [C-2] | Công an, qua CafeF 04/2025; cảnh báo tiếp 04/2026 |
| Quyền xem camera bán theo gói 150 000–800 000 đồng | Camera | [C-3] | Báo chí, 2025 |
| Nhà thông minh: 29 cuộc tấn công mỗi ngày (năm 2024: 10) | Camera | [C-5] | Bitdefender và NETGEAR, 10/2025 |
| QCVN 11:2026/BCA, hiệu lực 01/07/2026; yêu cầu 2.2.1 mật mã an toàn cho kênh giao tiếp | Camera, firmware | [C-6] | Trang pháp luật 2025–2026 |
| QCVN 135: mật mã khi cập nhật, kiểm tra toàn vẹn | Firmware | [C-6] | như trên |
| Bốn botnet nhiễm hơn 3 triệu thiết bị | Firmware | [C-7] | Bộ Tư pháp Mỹ, 19/03/2026 |
| DDoS kỷ lục 31,4 Tbps | Firmware | [C-8] | Cloudflare, quý 4/2025, đăng 02/2026 |
| Ấn Độ thất thoát 15,04 % (năm tài chính 2024-25) | Công tơ | [C-10] | Bộ Điện lực Ấn Độ, 01/2026 |
| Brazil 2025: 45 TWh phi kỹ thuật, 7,1 % điện năng đưa vào lưới | Công tơ | [C-10] | Báo chí Brazil dẫn ANEEL, 2025 |
| 1,42 tỷ công tơ thông minh, phủ khoảng 55 % hộ | Công tơ | [C-12] | Transforma Insights, 03/2026 |
| DLMS Security Suite 0 là AES-GCM-128 | Công tơ | [C-14] ⏳ | SciTePress 2023; Gurux |
| TLS 1.3, MLS, SRTP, QUIC, MACsec, DLMS dùng AES-128-GCM | Tổng kết | [C-15] | Văn bản chuẩn gốc |
| Luật Bảo vệ dữ liệu cá nhân, hiệu lực 01/01/2026 | Lưu trữ, hỏi đáp | [C-17] | Báo chí, 2025 |
| Một vụ lộ dữ liệu trung bình 4,99 triệu USD | Lưu trữ | [C-16] | IBM, 07/2026 |
| Trễ cuộc gọi: trần quy hoạch 400 ms; dưới 150 ms đa số ứng dụng không bị ảnh hưởng | Cuộc gọi | [C-25] | ITU-T G.114 (chuẩn) |
| Lừa đảo trực tuyến: khoảng 8 000 tỷ đồng năm 2025 | Hỏi đáp | [C-18] | A05, 05/2026 |
| Messenger mặc định E2EE từ 12/2023; WhatsApp hơn 3 tỷ người dùng (quý 1/2025) | Mở đầu, hỏi đáp | [C-19] | Báo chí, Apple Newsroom |
| WhatsApp khoảng 100 tỷ tin mỗi ngày, tức khoảng 1,16 triệu tin mỗi giây | Phụ lục, hỏi đáp | [C-20] ⏳ | Meta, 10/2020 |
| Card mạng mã hóa AES-GCM cho TLS 1.2 và 1.3 | Hỏi đáp | [C-21] | NVIDIA DOCA, NetApp ONTAP (hiện hành) |
| 21,1 tỷ thiết bị IoT toàn cầu (2025) | Mở đầu | [C-24] | IoT Analytics, 10/2025 |

Ghi chú: 1,16 triệu tin mỗi giây tính từ [C-20]: 100 tỷ chia 86 400 giây.

### 3.2. Số của IP (Phụ lục B và M1)

| Số | Nhãn | Nguồn |
|---|---|---|
| 26 551 4LUT (28,5 % của 93 000), 7 191 DFF, 1 / 308 LSRAM | [kit] | [B-1] |
| 50 MHz, slack +9,809 ns; Fmax khoảng 98 MHz | [kit]; Fmax [ước tính] | [B-2] |
| Lõi: 1 block 128 bit mỗi clock, 800 MB/s = 6,4 Gbps | [thiết kế], M1 xác nhận | [B-3], [M1] |
| Engine 8,66 MB/s; `uart12m` 0,823 MB/s; cộng 3,31 ms mỗi lần truyền | [RTL] / [kit] | [B-4] |
| SAME54: phần mềm 0,807 MB/s; bộ tăng tốc trên chip 14,471 MB/s | [ngoài] | [B-5] |
| Trần UART 12 Mbaud: 1,2 MB/s mỗi chiều | [thiết kế] | README, mục Window camera |
| Mỗi message tối đa 240 B (15 block); AAD 16 B | [thiết kế] | §4.1 |

### 3.3. Số đo M1 của lõi AES_GCM [RTL]

Đo bằng `tb_core_latency` (QuestaSim, theo trình tự bắt tay của `aes_gcm_engine`). "Block" là block dữ liệu; "thêm" là clock ngoài các block đó và chưa kể 1 clock cho block AAD.

| Block dữ liệu | AAD | Giữ key (clock, thêm 19) | Nạp lại key (clock, thêm 33) |
|---|---|---|---|
| 1 | không | 20 | 34 |
| 7 | 1 block | 27 | 41 |
| 8 | 1 block | 28 | 42 |
| 15 | 1 block | 35 | 49 |
| 94 | không | 113 | 127 |

- **Lõi nhận 1 block mỗi clock** [M1]: 94 block hơn 1 block đúng +93 clock, cả khi giữ key (113 so với 20) lẫn khi nạp lại key (127 so với 34).
- **Cách trình bày trên sân khấu:** số giữ key (+19 clock) và số 94 block là số "riêng lõi". Số +33 clock là cái engine hiện tại phải trả, vì engine luôn nạp lại key mỗi message và giới hạn mỗi message ở 15 block.
- **Tin 100 B** (7 block dữ liệu và 1 block AAD): 41 clock khi nạp lại key (7 + 1 + 33) [M1]; ở 50 MHz [B-2] là 0,82 µs, khoảng 1,22 triệu tin mỗi giây [RTL], **riêng lõi cùng bắt tay nạp key, chưa kể wrapper và UART (engine 8,66 MB/s [B-4])**. Để so: WhatsApp xử lý khoảng 1,16 triệu tin mỗi giây trên toàn hệ thống (số của 10/2020) [C-20]. Số này không nói rằng engine hiện tại nhanh như vậy (engine thật thấp hơn nhiều). Ý chính: 1,16 triệu tin mỗi giây của WhatsApp trải trên hàng tỷ điện thoại, nên mỗi máy chỉ mã hóa rất ít tin mỗi giây và CPU đã có lệnh AES; tốc độ mã hóa không phải điểm nghẽn của E2EE trên điện thoại, và một lõi IP nhỏ cũng không phải yếu tố giới hạn. (Riêng lõi giữ key: 27 clock, khoảng 1,85 triệu tin mỗi giây.)

### 3.4. Số đo trên kit

Điền sau buổi tổng duyệt trên kit (Task 13). Cho tới lúc đó, **không nói** con số nào trong bảng này như số đã đo.

| Cảnh | Chạy | fps | Trễ p95 | Link (% của 1,2 MB/s) | Nhãn | Ngày đo |
|---|---|---|---|---|---|---|
| Camera, E2EE bật | kit `uart12m` | chờ đo | chờ đo | chờ đo | [kit] | chờ đo |
| Camera, E2EE bật | `--sim emu` | chờ đo | chờ đo | chờ đo | [giả lập] | chờ đo |
| Lưu trữ: niêm phong một đoạn, phát lại thẻ | kit `uart12m` | không áp dụng | chờ đo (ms, dòng `EVENT storage`) | chờ đo (MB/s) | [kit] | chờ đo |
| Cuộc gọi | kit `uart12m` | 50 khung/s | chờ đo (xử lý p95 + 80 ms) | chờ đo (dòng `STAT call`) | [kit] | chờ đo |
| Công tơ (P2) | kit `uart12m` | không áp dụng | không áp dụng | chờ đo | [kit] | chờ đo |

#### Dự kiến trước buổi tổng duyệt, từ log kit cũ

Lấy từ 116 lần chạy trên kit ngày 03/11 và 06/11/2026 (`logs/`, lệnh `camera`, `image`, `raw`, `selftest`; chưa có lần nào chạy `showcase`). Đây là **dự kiến** để so khi tổng duyệt, không phải số đo của showcase; không nói trên sân khấu.

**Emulator so với kit:** cho emulator (`--sim emu`) chạy lại đúng cỡ của 600 khung camera đã đo trên kit (640x480, burst 32), rồi so thời gian link:

- Ở trung vị, kit chậm hơn emulator 5 %; p95 chậm hơn 52 %. Emulator đã khớp kit ở trường hợp thường, nên không chỉnh tốc độ của nó: chỉnh khớp nhất (1,08 MB/s, 1,15 ms mỗi burst) chỉ đổi sai số trung vị từ 4,7 % sang 4,9 %.
- 13/17 lần chạy lệch 0–14 %. 4 lần chạy ngày 03/11 (10:19, 10:40, 10:40, 11:09) chậm hơn 27–40 %, với cùng tham số như các lần bình thường: nguyên nhân nằm ở máy hoặc USB lúc đó, không phải ở IP. Buổi tổng duyệt nên ghi lại máy, cổng USB và các chương trình đang chạy.
- Phần cố định mỗi lần trao đổi trên kit là 1,0–1,5 ms (lệnh `raw` 4–6 gói), khớp giả định 1 ms của emulator.
- Không có lỗi tag nào ngoài các lần cố ý lật bit (`--tamper-every`): 0 trên 12 037 khung.

Bảng dưới cho emulator chạy đúng các gói của từng việc. "Kit dự kiến" là emu cộng 5 %; "Kit chậm" là emu cộng 52 % (p95, cũng bao lần chạy chậm nhất).

| Việc trong showcase | Byte trên link (tx / rx) | Emu | Kit dự kiến | Kit chậm | Ngân sách |
|---|---|---|---|---|---|
| Cuộc gọi, 1 batch 4 khung | 874 / 766 B | 2,0 ms | 2,1 ms | 3,1 ms | 80 ms âm thanh |
| Công tơ, 1 chỉ số hoặc 1 lệnh | dưới 100 B | 1,1 ms | 1,2 ms | 1,7 ms | 1 s |
| Lưu trữ, niêm phong 1 đoạn 10 khung 640x480 | 70,6 / 64,3 KB | 78 ms | 82 ms | 118 ms | 10 s |
| Lưu trữ, phát lại thẻ 6 đoạn | 450 / 393 KB | 489 ms | 514 ms | 744 ms | cửa sổ đứng chừng đó |
| Firmware, cài 256 KB | 339 / 296 KB | 369 ms | 387 ms | 561 ms | cửa sổ đứng chừng đó |
| Camera 640x480 (các lần chạy cũ) | | | 25–30 fps, trễ p95 19–45 ms | link 0,51 MB/s ở lần chậm nhất | |

- Không cảnh nào vượt ngân sách. Chỉ một cảnh dùng link tại một lúc (rời cảnh là dừng), nên các cảnh không tranh nhau.
- Lần trao đổi lớn nhất của showcase (firmware, 339 KB) nhỏ hơn lần lớn nhất kit đã chạy ổn (904 KB, lệnh `image`).
- Camera 1280x720 trên kit bỏ tới 465–561 khung và trễ p95 0,4–2,3 s: giữ 640x480 (mặc định của showcase).
- Lúc tổng duyệt, so dòng `EVENT storage`, `STAT call` và `INFO preflight` với bảng này. Chậm hơn cột "Kit chậm" thì xem lại cáp USB, cổng và máy demo trước buổi chính.

**Lỗi khởi động đã gặp:** 6/116 lần chạy kit hỏng ngay ở `LOAD_KEY` đầu tiên: 3 lần kit không trả lời (sai cổng hoặc chưa nạp bitstream), 2 lần kit đang chạy bitstream AES-256, 1 lần mất cổng COM. Showcase trên kit giờ chạy 3 vector NIST AES-128 trước khi mở cửa sổ (`host/showcase/preflight.py`). Gặp lỗi nào ở trên, nó dừng và ghi cách sửa; lỗi giữa buổi trong cửa sổ cũng kèm cách sửa.

Kiểm trên kit theo §6: camera 1 000 khung với 0 lỗi tag khi không tấn công; mỗi tấn công bị chặn 100 % và đếm đúng; log không có IV lặp; số trên màn tổng kết khớp log.

## 4. Câu hỏi khó và cách trả lời

**"Đi hết đường demo, IP chậm hơn bộ tăng tốc của một vi điều khiển rẻ?"** (§4.4)
- Đúng vậy: engine xử lý 8,66 MB/s [B-4], còn SAME54 đạt 14,47 MB/s [B-5].
- Cổ chai là wrapper xử lý từng byte và đường UART (0,823 MB/s [B-4]); lõi xử lý 16 byte mỗi clock, 800 MB/s [B-3]. M1 đã đo: 94 block hơn 1 block đúng 93 clock [M1].
- Sửa wrapper nằm ở P3.

**"Sao không làm E2EE như Messenger?"** (Phụ lục A)
- E2EE nghĩa là server không giữ khóa, nên đặt IP ở server không làm được E2EE. Messenger đã bật E2EE mặc định từ 12/2023 [C-19].
- Điện thoại đã có lệnh AES trong CPU, nên IP ở đó thừa. Phần server có làm là TLS, và đã được offload xuống card mạng [C-21].
- Giá trị thật nằm ở thiết bị chưa có E2EE và không có CPU mạnh: camera, công tơ, đầu ghi.

**"Phát lại thì ai chặn: IP hay phần mềm?"** (§4.2)
- Gói phát lại có tag hợp lệ nên IP không chặn được; bộ đếm ở host chặn. Gói bị sửa và gói giả do chính IP trả `VERIFY_FAIL`, và IP không nhả plaintext.
- Bên nhận chỉ ghi nhận bộ đếm sau khi tag đúng, nên gói giả mang bộ đếm lớn không chặn được gói thật về sau.

**"Key đi qua UART thì còn bảo mật gì?"** (§4.2)
- Key demo đi qua cùng UART và log ghi đầy đủ; trên màn hình key chỉ hiện dạng che. Sản phẩm thật cần kênh nạp khóa riêng (P3).

**"IP có nhận độ dài bất kỳ không?"** (§4.1)
- Chưa: IP chỉ cho tag đúng chuẩn khi độ dài là bội số 16 B. Showcase đệm 0 ở tầng ứng dụng và đặt độ dài thật trong AAD, nên kẻ tấn công không cắt bớt được. Với gói đã đệm, tag của IP trùng chuẩn GCM, và thư viện chuẩn đọc được gói của IP. Sửa ở P3.

**"Bắt buộc theo luật chưa?"**
- Quy chuẩn camera QCVN 11:2026/BCA có hiệu lực 01/07/2026 và yêu cầu mật mã an toàn cho kênh giao tiếp [C-6].
- Luật Bảo vệ dữ liệu cá nhân có hiệu lực 01/01/2026 [C-17]; chúng em không nói luật này bắt buộc mã hóa, vì chưa xác minh được điều khoản đó.

**"Mã hóa có chống được lừa đảo không?"**
- Không. Mã hóa không ngăn được lừa đảo mạo danh; năm 2025 khoảng 8 000 tỷ đồng bị lừa [C-18]. IP bảo vệ nội dung và tính toàn vẹn của dữ liệu thiết bị, không phải chuyện người dùng bị đánh lừa.

**"Công tơ thật có dùng AES-GCM không?"**
- Có: DLMS Security Suite 0 là AES-GCM-128 và phần lớn công tơ đạt chứng nhận DLMS UA hỗ trợ suite này, nguồn 2023 [C-14]. Showcase dùng cùng khung SC `0x30`, mã thiết bị cộng bộ đếm làm IV (§4.1), như system title cộng invocation counter của DLMS.

**"Firmware dùng khóa chung thì sao?"** (§4.3)
- Key đối xứng dùng chung cho cả dòng sản phẩm thì lộ ở một máy là lộ cả dòng. Sản phẩm thật thêm chữ ký số.

**"Tấn công qua SSH có thật không, hay vẫn là bấm phím?"**
- Mức 1 chỉ đổi người bấm: người ở máy khác gửi lệnh qua SSH, dữ liệu vẫn ở máy demo.
- Mức 2 có máy thật ở giữa: byte của camera, cuộc gọi, firmware, công tơ đi qua máy đó, và nó sửa, phát lại, chèn hoặc nuốt gói mà không có key. IP và bộ đếm vẫn chặn. Đây đúng là mô hình đe dọa của E2EE: máy chủ ở giữa bị chiếm.

**"SSH đã mã hóa rồi, sao còn cần AES-GCM?"**
- SSH chỉ bảo vệ lệnh của người tấn công trên đường tới máy demo, không bảo vệ dữ liệu bị tấn công. Gói bị chặn là nhờ tag GCM và bộ đếm, không nhờ SSH.
- SSH và TLS mã hóa từng chặng và giải mã tại máy chủ, nên máy chủ đọc được. E2EE giữ dữ liệu kín qua cả máy chủ: relay ở mức 2 đứng đúng chỗ TLS kết thúc và chỉ thấy header, ciphertext, tag.
- SSH cũng dùng mã có xác thực cùng họ (AES-GCM hoặc ChaCha20-Poly1305; `ssh -v` in dòng `cipher:`). Cùng loại thuật toán, khác chỗ đặt: một chặng so với đầu cuối.

**"Số trên màn hình là thật hay giả lập?"**
- Mọi số mang nhãn. [kit] là đo trên bo mạch, [giả lập] là chạy `--sim`, [thiết kế] là số lý thuyết (800 MB/s của lõi [B-3]), [RTL] là đo bằng mô phỏng QuestaSim, [ngoài] là nguồn bên ngoài, [ước tính] là chưa đo (Fmax 98 MHz).

## 5. Danh sách kiểm trước buổi demo

- [ ] `python -m pytest realtime_env/tests -q` xanh.
- [ ] Chạy thử `showcase --sim model` và `--advanced showcase --sim emu`: các cảnh có hiện, F, R, I, C, D và các phím G, P, S, N, A của hai cảnh mới đều có phản hồi.
- [ ] Trên kit: cổng COM đúng, key mới mỗi lần mở; số 3.4 đã điền, hoặc bảng vẫn ghi "chờ đo" và không nói số đó.
- [ ] Có sẵn video (`--source`) phòng khi webcam hỏng.
- [ ] Nếu demo tấn công từ máy khác: máy demo bật OpenSSH Server và có tài khoản cho người tấn công; `attack summary` qua SSH chuyển được màn. Với mức 2: máy tấn công mở cổng 47900, `showcase --relay <IP>` hiện dòng "qua máy chuyển tiếp", gõ `flip call` thấy khung câm.
- [ ] Nhìn lại màn T: M1 hiện đủ (nếu hiện "chưa đo", chạy lại `python -m host.core_latency`).
