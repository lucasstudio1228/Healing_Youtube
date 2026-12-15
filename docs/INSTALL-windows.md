# Cài đặt trên Windows 10 / Windows 11

Áp dụng cho **Windows 11** và **Windows 10 (64-bit, bản 21H2 trở lên)**.
Thời gian cài lần đầu khoảng 10–20 phút, tuỳ tốc độ mạng.

---

## 1. Yêu cầu

| Thành phần | Bắt buộc? | Ghi chú |
|---|---|---|
| Python **3.11** (hoặc 3.10) | ✅ | Python 3.12 / 3.13 **chưa hỗ trợ** (PyTorch/Demucs). Cài song song với bản khác được. |
| Git | ✅ (để cài + tự cập nhật) | |
| ffmpeg | ✅ | Trộn nhạc, ghép video |
| Ổ đĩa trống | ✅ | ≥ 15 GB cho tool + thư viện; mỗi video 2 giờ cần thêm ~5–10 GB |
| RAM | ✅ | ≥ 8 GB (khuyến nghị 16 GB) |
| GPU NVIDIA | Tuỳ chọn | Tăng tốc tách stem Demucs. Không có GPU vẫn chạy (bản CPU). |
| [GPMLogin](https://gpmloginapp.com) | Tuỳ chọn | Cho đăng YouTube và Muse.ai (mỗi kênh / tài khoản một profile) |
| Cốc Cốc | Tuỳ chọn | Cho Suno và Google Flow; tool tự dò nếu đã cài |
| OpenAI-compatible API key | Khuyến nghị | Viết ý tưởng, tiêu đề, mô tả, dịch prompt |

> Không cần Node.js — giao diện đã build sẵn trong `frontend/dist`.

---

## 2. Cài các phần mềm nền

Mở **PowerShell** (bấm Start, gõ `PowerShell`), chạy lần lượt:

```powershell
winget install -e --id Python.Python.3.11
```

```powershell
winget install -e --id Git.Git
```

```powershell
winget install -e --id Gyan.FFmpeg
```

Cài xong, **đóng PowerShell và mở cửa sổ mới**. Lý do: PATH mới chỉ có hiệu lực ở cửa sổ mới.

Không có `winget` (Windows 10 cũ)? Cài **App Installer** từ Microsoft Store, hoặc tải thủ công:
- Python 3.11: <https://www.python.org/downloads/release/python-3119/> — tick **Add python.exe to PATH**.
- Git: <https://git-scm.com/download/win>
- ffmpeg: <https://www.gyan.dev/ffmpeg/builds/> — giải nén, thêm thư mục `bin` vào PATH.

Kiểm tra:

```powershell
py -3.11 --version; git --version; ffmpeg -version | Select-Object -First 1
```

---

## 3. Tải tool

Chọn nơi muốn đặt tool. Nên dùng ổ có nhiều dung lượng, ví dụ `D:\Tools`:

```powershell
cd D:\
```

```powershell
git clone https://github.com/lucasstudio1228/Healing_Youtube.git
```

```powershell
cd Healing_Youtube
```

> Nên để đường dẫn **không quá dài**. Tránh thư mục được OneDrive đồng bộ.

---

## 4. Chạy script cài đặt

```powershell
.\install.bat
```

(hoặc double-click `install.bat` trong File Explorer)

Script sẽ:
1. tìm Python 3.11/3.10 (qua `py` launcher hoặc `python`);
2. tạo môi trường ảo `.venv`;
3. cài **PyTorch** — có GPU NVIDIA thì cài bản CUDA 12.1, không có thì cài bản CPU;
4. cài thư viện trong `requirements.txt`;
5. cài Chromium cho Playwright;
6. kiểm tra ffmpeg và git;
7. tạo `.env` từ `.env.example`.

---

## 5. Mở tool

Double-click **`MashupMusicTool.exe`**:
- Tool mở trong cửa sổ ứng dụng riêng, không có cửa sổ console.
- Log ghi ở `data\logs\backend.log`.
- Đóng cửa sổ là tắt tool. Nếu đang có tác vụ chạy, app sẽ hỏi lại trước khi đóng.
- Muốn mở từ Desktop: tạo **shortcut** (chuột phải → *Send to → Desktop*). **Đừng chép file exe ra ngoài** — exe phải nằm cạnh `.venv`.

Cách khác: double-click **`start.bat`** → mở console, rồi trình duyệt tự vào `http://localhost:8000`.

> Windows SmartScreen có thể cảnh báo exe chưa ký. Bấm **More info → Run anyway**, hoặc dùng `start.bat`.

Tiếp theo: cấu hình lần đầu theo [USER-GUIDE.md](USER-GUIDE.md#1-cấu-hình-lần-đầu).

---

## 6. Tuỳ chọn

### GPU NVIDIA

Cập nhật driver mới nhất từ <https://www.nvidia.com/Download/index.aspx>.

Kiểm tra PyTorch có thấy GPU không:

```powershell
.\.venv\Scripts\python.exe -c "import torch; print(torch.cuda.is_available())"
```

Kết quả `False` dù máy có GPU → cài lại bản CUDA:

```powershell
.\.venv\Scripts\python.exe -m pip install --force-reinstall torch==2.5.1 torchaudio==2.5.1 --index-url https://download.pytorch.org/whl/cu121
```

### Slow-motion RIFE (tuỳ chọn)

Mặc định tool **không** dùng nội suy khung hình. Nếu chọn độ mượt «Tự động/60/120 fps»:
1. Tải `rife-ncnn-vulkan` bản Windows tại <https://github.com/nihui/rife-ncnn-vulkan/releases>.
2. Giải nén vào `tools\rife\` sao cho có file `tools\rife\rife-ncnn-vulkan.exe`.

Không có RIFE thì tool tự dùng ffmpeg `minterpolate` (chậm hơn).

### Trọng số PANNs (chấm nhạc cụ chính)

Lần đầu rà soát bài, thư viện sẽ tự tải `Cnn14_mAP=0.431.pth` (~300 MB) vào `%USERPROFILE%\panns_data\`.

Nếu mạng chặn, tải tay từ <https://zenodo.org/record/3987831> rồi đặt file vào thư mục trên.

### Build lại app exe

Chỉ cần khi bạn sửa `launcher.py`:

```powershell
.\build_exe.bat
```

---

## 7. Cập nhật / gỡ cài đặt

- **Cập nhật:** tự động mỗi lần mở tool.
- **Cập nhật ngay:** đóng tool rồi double-click **`update.bat`**. Script tải bản mới, cài thư viện nếu cần, rồi báo phiên bản. Nếu tool đang mở, script chờ bạn đóng. Dữ liệu được giữ nguyên.
- Hoặc bấm trong **⚙️ Cài đặt → Cập nhật phần mềm**.
- Thư viện Python mới (nếu có) được cài ở lần mở kế tiếp. Cũng có thể chạy lại `install.bat` — script an toàn khi chạy lại.
- **Gỡ cài đặt:** tắt tool rồi xoá thư mục `Healing_Youtube`.
  - Muốn giữ dữ liệu thì sao lưu trước: `data\` (CSDL, cấu hình), `media\` (nhạc / ảnh / video), `.env`.

---

## 8. Sự cố trên Windows

| Hiện tượng | Cách xử lý |
|---|---|
| `Khong tim thay Python 3.10 hoac 3.11` | Cài Python 3.11 (bước 2). Có Python 3.12+ vẫn cài thêm 3.11 song song được. |
| `'git' is not recognized` | Cài Git, mở **cửa sổ mới**. |
| `ffmpeg not found` | `winget install -e --id Gyan.FFmpeg`, mở cửa sổ mới rồi mở lại tool. |
| Cài torch lỗi `No matching distribution` | Bạn đang dùng Python 3.12+ hoặc Python 32-bit → xoá `.venv`, cài Python 3.11 64-bit, chạy lại `install.bat`. |
| `Port 8000 is already in use` | Tool đang chạy ở cửa sổ khác. Tắt nó, hoặc tắt app khác đang dùng cổng 8000. |
| Exe mở rồi tắt ngay | Xem `data\logs\backend.log`; thử `start.bat` để thấy lỗi trực tiếp. |
| Lỗi `WinError 5 Access is denied` khi xoá project | Một tệp đang bị mở (trình phát video, Explorer). Đóng nó rồi thử lại — tool cũng tự dọn lại sau. |
| Trình duyệt automation không thấy đâu | Đang **ẩn**: bấm **🖥 Trình duyệt** → **Hiện**. |
