# Healing YouTube — Mashup Music Tool

> Công cụ chạy **trên máy của bạn** (giao diện web `http://localhost:8000`) để làm
> video nhạc thiền / chữa lành / lofi / cafe jazz cho YouTube — từ tạo nhạc tới
> **bản nháp** YouTube.
>
> *English: a local web app that turns AI-generated music (Suno) into long
> healing/meditation YouTube videos — mastering & mixing, AI images and clips,
> thumbnail, and a private **draft** upload. Runs on Windows 10/11 and macOS
> (Apple Silicon & Intel).*

---

## ✨ Tính năng

| Bước | Tool làm gì |
|---|---|
| 🎵 **Nhạc (Suno)** | AI Music Producer viết prompt (tiếng Anh) theo nhạc cụ, thể loại, BPM, phối khí → tạo bài trên Suno → tải **WAV qua Studio**. Bạn cũng có thể tải nhạc của mình lên. |
| 🔍 **Rà soát bài (QC)** | Chấm nhạc cụ chính (PANNs), phát hiện nhiễu/hiss; bài lỗi bị **loại và tạo bài mới bằng prompt mới**. Nút «✓ Ổn» để tự duyệt. |
| 🎚 **Mix** | Master từng bài (EQ, nén nhẹ, loudnorm −16 LUFS) → cân bằng âm lượng → limiter → trộn thành 1 bản dài (vd 120 phút) có crossfade. |
| 🖼 **Ảnh** | Ảnh bìa + bảng nhân vật bằng **Muse.ai** (mặc định) hoặc **Gemini** (dự phòng). Chế độ «chỉ cảnh vật» không có nhân vật. |
| 🎬 **Clip** | Clip 8 giây 1080p bằng **Muse.ai** (mặc định), Gemini hoặc Google Flow; hoặc dùng **video bạn tự quay**. |
| 🎞 **Ghép video** | Xáo clip không lặp sát nhau, chuyển cảnh mềm, slow-motion tuỳ chọn (RIFE), gắn nhạc → `final.mp4`. |
| 🏷 **Thumbnail** | ChatGPT web vẽ ảnh + chữ (bạn tự đăng nhập), API ảnh tuỳ chọn, hoặc dựng chữ cục bộ (PIL). |
| ▶️ **YouTube** | Tải lên dạng **bản nháp** qua GPMLogin (không bao giờ tự công khai) + YouTube **Short** 45 giây. |
| 🏭 **Hàng loạt** | Nhập số lượng N → AI nghĩ N ý tưởng khác nhau → chạy tuần tự trọn chuỗi. |
| 🖥 **Ẩn trình duyệt** | Trình duyệt tự động hoá chạy ngầm; khi cần bạn xử lý (đăng nhập, xác minh) tool hiện **popup** để mở trình duyệt hoặc đóng popup. *(Ẩn cửa sổ: chỉ Windows.)* |
| 🧰 Khác | Tách 4 stem (Demucs), khử noise, đổi tên / xoá project (Thùng rác 7 ngày), thư mục media theo tháng, **tự cập nhật** từ GitHub. |

---

## 💻 Hệ điều hành hỗ trợ

| Hệ điều hành | Trạng thái | Ghi chú |
|---|---|---|
| **Windows 11 / Windows 10 (64-bit)** | ✅ Hỗ trợ đầy đủ | Có app `MashupMusicTool.exe`, ẩn trình duyệt, GPU NVIDIA (CUDA) cho tách stem. |
| **macOS — chip Apple (M1/M2/M3/M4)** | ✅ Hỗ trợ | Khuyến nghị macOS 13 trở lên. Chạy bằng `start_mac.command`, mở trong trình duyệt. PyTorch bản CPU. |
| **macOS — chip Intel** | ✅ Hỗ trợ | Khuyến nghị macOS 13 trở lên. Dùng PyTorch 2.2.2 (bản cuối cho Mac Intel) + numpy 1.x — script cài tự chọn. |

Những điểm khác trên macOS (chi tiết trong [docs/INSTALL-macos.md](docs/INSTALL-macos.md)):
- Không có app `.exe`; tool mở trong trình duyệt mặc định.
- Chưa ẩn được cửa sổ trình duyệt; popup «cần bạn xử lý» vẫn hoạt động.
- Font thumbnail tự đổi sang font tương đương có sẵn trên macOS.
- Slow-motion RIFE cần tải bản macOS riêng (tuỳ chọn; mặc định không dùng).

---

## ⚡ Cài đặt nhanh

### Windows 10 / 11

```powershell
winget install -e --id Python.Python.3.11
winget install -e --id Git.Git
winget install -e --id Gyan.FFmpeg
```

Mở **cửa sổ PowerShell mới** rồi chạy:

```powershell
git clone https://github.com/lucasstudio1228/Healing_Youtube.git
cd Healing_Youtube
.\install.bat
```

Xong thì double-click **`MashupMusicTool.exe`** (hoặc `start.bat`).
👉 Hướng dẫn chi tiết: [docs/INSTALL-windows.md](docs/INSTALL-windows.md)

### macOS (chip Apple hoặc Intel)

Mở **Terminal** (không cần Homebrew — Homebrew đã ngừng hỗ trợ Mac Intel):

```bash
xcode-select --install        # cài git của Apple (đã có thì bỏ qua)
git clone https://github.com/lucasstudio1228/Healing_Youtube.git
cd Healing_Youtube
bash install_mac.command
bash start_mac.command
```

Script cài tự nhận chip (Apple/Intel) để chọn bản PyTorch + thư viện phù hợp, tự cài Python 3.11 (qua uv, không cần admin) và ffmpeg (Homebrew nếu có; Mac Intel tải bản dựng sẵn vào `tools/ffmpeg`).
👉 Hướng dẫn chi tiết: [docs/INSTALL-macos.md](docs/INSTALL-macos.md)

---

## 📖 Tài liệu

| Tài liệu | Nội dung |
|---|---|
| [docs/INSTALL-windows.md](docs/INSTALL-windows.md) | Cài đặt từng bước trên Windows 10/11, GPU, sự cố thường gặp |
| [docs/INSTALL-macos.md](docs/INSTALL-macos.md) | Cài đặt trên Mac chip Apple & Intel, Gatekeeper, sự cố |
| [docs/USER-GUIDE.md](docs/USER-GUIDE.md) | **Hướng dẫn sử dụng**: cấu hình lần đầu, quy trình Suno → Mix → Video → YouTube, hàng loạt |
| [docs/video_overrides.example.json](docs/video_overrides.example.json) | Mẫu cấu hình nâng cao cho phần video |
| [docs/production-principles.md](docs/production-principles.md) | **Nguyên tắc sản xuất**: số bài theo Duration, mix không lặp bài, bài cuối phát trọn (mọi Duration), đặt tên bài trước Create + `tracklist_youtube.txt` |
| [docs/suno-prompt-standard.md](docs/suno-prompt-standard.md) | Chuẩn prompt Suno |
| [docs/prompt-workflow.md](docs/prompt-workflow.md) | Luồng sinh prompt ảnh / clip |
| [VIDEO_MODULE.md](VIDEO_MODULE.md) | Ghi chú kỹ thuật module video (API, selector) |

---

## 🔄 Cập nhật

Mỗi lần mở tool (`MashupMusicTool.exe`, `start.bat`, `start_mac.command`), tool tự
kéo bản mới từ nhánh `main` của repo này:
- Không ghi đè file bạn đã sửa tay.
- Bỏ qua nếu bạn đang ở nhánh khác `main`.

**Cập nhật ngay bằng 1 cú double-click:**

| Máy | File |
|---|---|
| Windows | **`update.bat`** |
| macOS | **`update_mac.command`** |

Script tự làm:
1. Chờ bạn đóng tool (nếu đang mở).
2. Tải bản mới nhất.
3. Cài thư viện mới nếu cần.
4. Báo phiên bản đang dùng.

Dữ liệu (`data/`, `media/`, `.env`, đăng nhập trình duyệt) được giữ nguyên. Máy chưa có Git thì `update.bat` gợi ý cài (bằng winget).

Bạn cũng có thể kiểm tra cập nhật trong **⚙️ Cài đặt → Cập nhật phần mềm**.

Tắt tự cập nhật: đặt biến môi trường `MM_NO_AUTO_UPDATE=1`.

> Bản cài từ repo cũ `Mashup-Music-Tool` sẽ tự chuyển sang repo này ở lần cập nhật kế tiếp.

---

## 🔒 An toàn & quyền riêng tư

- **Bạn tự đăng nhập** Suno / Google / ChatGPT / YouTube / Muse trong cửa sổ trình duyệt do tool mở. Tool **không** nhập mật khẩu, mã OTP hay số điện thoại thay bạn.
- Tool **không giải CAPTCHA / Cloudflare**. Khi gặp, tool hiện popup + kêu bíp để bạn tự xử lý.
- YouTube chỉ tải lên **bản nháp** — bạn tự kiểm tra rồi tự công khai.
- Tool không tự mua credit hay gói tải của Suno.
- Dữ liệu cá nhân chỉ nằm trên máy bạn và đã nằm trong `.gitignore`:
  - `.env` — API key
  - `data/` — CSDL, cấu hình, log
  - `media/`, `Projects/`, `outputs/`, `stems/` — nhạc, ảnh, video
  - `.browser_profile*/` — phiên đăng nhập trình duyệt

> ⚠️ Không commit / chia sẻ các thư mục trên.

Bạn tự chịu trách nhiệm tuân thủ điều khoản của Suno, Google, OpenAI, Muse.ai, YouTube.

---

## 🧰 Sự cố thường gặp

| Hiện tượng | Cách xử lý |
|---|---|
| `Không tìm thấy Python 3.10 hoặc 3.11` | Cài Python 3.11 (Python 3.12+ chưa hỗ trợ), chạy lại script cài. |
| `ffmpeg not found` / lỗi ghép video | Windows: `winget install -e --id Gyan.FFmpeg` rồi mở lại cửa sổ. macOS: chạy lại `bash install_mac.command` (tự cài ffmpeg). |
| Cổng 8000 bận | Tắt bản tool đang chạy (hoặc app khác dùng cổng 8000). |
| macOS: «cannot be opened because it is from an unidentified developer» | Chạy bằng `bash start_mac.command` trong Terminal, hoặc chuột phải → Open. Xem [INSTALL-macos](docs/INSTALL-macos.md#gatekeeper). |
| Trình duyệt bị ẩn mà cần thao tác | Bấm **🖥 Trình duyệt** trên thanh trên cùng → **Hiện**. |
| Tool dừng chờ đăng nhập | Popup «cần bạn xử lý» → **Hiện trình duyệt** → tự đăng nhập → tool tự chạy tiếp. |

Thêm: [docs/USER-GUIDE.md#sự-cố](docs/USER-GUIDE.md#sự-cố)

---

## 🛠️ Dành cho lập trình viên

```bash
# Test (Windows: .venv\Scripts\python.exe ; macOS: .venv/bin/python)
PYTHONIOENCODING=utf-8 .venv/bin/python -m unittest discover -s tests -p "test_*.py"

# Sửa giao diện → build lại frontend/dist (cần Node.js 18+)
cd frontend && npm install && npm run build

# Chạy dev (backend :8000 + vite :5173)
.venv/bin/python run.py --dev
```

- **Backend:** FastAPI + SQLModel (SQLite `data/app.db`).
- **Frontend:** React + Vite + Tailwind, bản build sẵn nằm trong `frontend/dist` → người dùng không cần Node.js.
- **Tự động hoá trình duyệt:** Playwright.
- **Xử lý âm thanh/video:** ffmpeg, librosa, Demucs, PANNs.
- **App Windows:** `launcher.py` (pywebview) → build bằng `build_exe.bat`.
