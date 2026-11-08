# video_explainer

Video giải thích dự án AES-GCM IP Core (tiếng Việt, 1920×1080, 30 fps, ~12 phút 50 giây, không voice-over).

| File | Nội dung |
|---|---|
| `AES_GCM_explainer_vi.mp4` | Video hoàn chỉnh (H.264 + AAC) |
| `AES_GCM_explainer_vi.srt` | Phụ đề rời (cùng nội dung caption trong video) |
| `KICH_BAN.md` | Kịch bản lời dẫn theo mốc thời gian |
| `STORYBOARD.md` | Storyboard từng cảnh: hình ảnh, animation, nguồn trong codebase |
| `ASSETS.md` | Danh sách asset (font, thành phần đồ họa, âm thanh, mã nguồn) |
| `PRODUCTION_NOTES.md` | Quyết định thiết kế, đối chiếu độ chính xác, quy trình render |
| `source/` | Mã Python dựng video (Skia + ffmpeg) |

Cấu trúc video: Mở đầu → Phần 1 AES-GCM cơ bản → Phần 2 kiến trúc tổng thể → Phần 3 từng module RTL → Phần 4 realtime_env (Python ↔ FPGA) → Tổng kết.

Lưu ý: file MP4 ~66 MB; nếu không muốn đưa vào git, thêm `video_explainer/*.mp4` vào `.gitignore`.
