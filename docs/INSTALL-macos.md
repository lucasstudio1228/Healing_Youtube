# Cài đặt trên macOS (chip Apple & chip Intel)

| Máy | PyTorch được cài | Ghi chú |
|---|---|---|
| **Mac chip Apple** — M1/M2/M3/M4 (MacBook Air/Pro, iMac, Mac mini, Mac Studio) | `torch 2.5.1` (CPU) | Nhanh nhất trên Mac. |
| **Mac chip Intel** (MacBook/iMac trước 2021) | `torch 2.2.2` + `numpy<2` | PyTorch đã ngừng phát hành bản mới cho Mac Intel; 2.2.2 là bản cuối. Các thư viện khác (scipy, numba, scikit-learn, demucs…) được giữ ở bản cuối còn dựng sẵn cho Intel. Không cần Homebrew. |

Kiểm tra chip: menu  → **Giới thiệu về máy Mac (About This Mac)** → dòng *Chip* (Apple M…) hoặc *Bộ xử lý* (Intel…).

Khuyến nghị **macOS 13 Ventura trở lên**. RAM ≥ 8 GB (khuyến nghị 16 GB). Ổ trống ≥ 15 GB.

> Script cài **tự nhận chip** — bạn không cần chọn gì.

---

## 1. Cài Command Line Tools của Apple (có sẵn git)

> **Không cần Homebrew.** Homebrew đã ngừng hỗ trợ Mac chip Intel — lệnh cài brew sẽ báo
> `Homebrew on macOS is only supported on Apple Silicon processors!`. Tool không cần brew nữa.

Mở **Terminal** (Spotlight `⌘ Space` → gõ `Terminal`), dán:

```bash
xcode-select --install
```

Hộp thoại của Apple hiện ra → bấm **Cài đặt (Install)** → **Đồng ý**, chờ 5–20 phút.
Nếu báo `command line tools are already installed` là máy đã có — sang bước 2.

Kiểm tra:

```bash
git --version
```

## 2. Tải tool

```bash
cd ~
git clone https://github.com/lucasstudio1228/Healing_Youtube.git
cd Healing_Youtube
```

> Tránh đặt tool trong thư mục được iCloud Drive đồng bộ (Desktop/Documents nếu bật iCloud) — media rất nặng.
>
> Tải bản ZIP từ GitHub cũng được: giải nén vào `~/Healing_Youtube` rồi chạy bước 3 (lần cập nhật đầu tiên tool tự chuyển sang dạng git).

## 3. Chạy script cài đặt

```bash
bash install_mac.command
```

Script sẽ:
1. nhận chip (`uname -m`: `arm64` = Apple, `x86_64` = Intel);
2. kiểm tra Command Line Tools (git) — thiếu thì mở hộp thoại cài của Apple;
3. dùng Python 3.11/3.10 có sẵn; nếu không có → tự cài **uv** (astral.sh) vào `~/.local/bin` rồi `uv python install 3.11` — **không cần mật khẩu admin, không đụng Python hệ thống**;
4. ffmpeg + ffprobe: có Homebrew thì `brew install ffmpeg`; **Mac Intel không có brew** → tự tải bản dựng sẵn «macOS 64-bit Intel» từ [evermeet.cx](https://evermeet.cx/ffmpeg/) vào `tools/ffmpeg/` (tool tự thêm vào PATH);
5. tạo `.venv`, cài PyTorch theo chip, rồi cài `requirements.txt` (Mac Intel: chỉ dùng bản thư viện dựng sẵn còn hỗ trợ Intel — xem bảng đầu trang);
6. cài Chromium cho Playwright, tạo `.env` từ mẫu.

> Python 3.12+ chưa hỗ trợ — script tự cài 3.11 song song.
> Mac chip Apple chưa có Homebrew: cài theo <https://brew.sh> (vẫn hỗ trợ chip Apple) để script tự `brew install ffmpeg`.

## 4. Mở tool

```bash
bash start_mac.command
```

Trình duyệt mặc định tự mở `http://localhost:8000`.
- Cửa sổ Terminal phải **để mở** trong lúc dùng.
- **Tắt tool:** đóng cửa sổ Terminal, hoặc nhấn `Ctrl + C`.

Muốn double-click trong Finder thì chạy 1 lần lệnh sau (cấp quyền chạy):

```bash
chmod +x install_mac.command start_mac.command
```

Sau đó double-click `start_mac.command` sẽ mở Terminal và chạy tool. Có thể kéo file này vào Dock để mở nhanh.

Tiếp theo: cấu hình lần đầu theo [USER-GUIDE.md](USER-GUIDE.md#1-cấu-hình-lần-đầu).

---

## <a id="gatekeeper"></a>5. Gatekeeper / quyền macOS

- **«cannot be opened because it is from an unidentified developer»** khi double-click `.command`:
  - chuột phải (Control-click) → **Open** → **Open**; hoặc
  - chạy bằng `bash start_mac.command` trong Terminal (không bị chặn).
- **Gỡ cờ cách ly** cho cả thư mục (nếu bạn tải ZIP thay vì `git clone`):

  ```bash
  xattr -dr com.apple.quarantine ~/Healing_Youtube
  ```
- **Chọn thư mục** (nút 📁 Chọn) dùng hộp thoại Finder qua AppleScript. Lần đầu macOS có thể hỏi quyền cho Terminal → chọn **OK / Allow**.
- **Giữ máy không ngủ:** khi chạy tác vụ dài, tool tự gọi `caffeinate`. Nên cắm sạc với MacBook.

---

## 6. Khác biệt so với Windows

| Tính năng | macOS |
|---|---|
| App `MashupMusicTool.exe` | ❌ Không có → dùng `start_mac.command` (mở trong trình duyệt) |
| Ẩn cửa sổ trình duyệt automation | ❌ Chưa hỗ trợ — cửa sổ luôn hiện. Popup «cần bạn xử lý» **vẫn hoạt động**. |
| Tách stem Demucs | ✅ Chạy CPU (chậm hơn GPU NVIDIA; Mac chip Apple vẫn khá nhanh) |
| Rà soát nhạc cụ (PANNs) | ✅ CPU |
| Font thumbnail | ✅ Tự đổi font Windows sang font tương đương có sẵn trên macOS (Arial, Palatino, Papyrus, Copperplate, Snell Roundhand…). Chữ tiếng Việt có dấu giữ nguyên. |
| GPMLogin (YouTube, Muse.ai) | ✅ nếu GPMLogin của bạn có bản macOS và bật **Local API** (mặc định `http://localhost:9495`) |
| Cốc Cốc (Suno, Flow) | ✅ nếu đã cài Cốc Cốc cho macOS ở `/Applications` — tool tự dò |
| Slow-motion RIFE | Tuỳ chọn — xem bên dưới |

### Slow-motion RIFE (tuỳ chọn)

Mặc định tool **không** nội suy khung hình. Nếu muốn dùng chế độ «Tự động / 60 / 120 fps»:

1. Tải bản **macOS** của `rife-ncnn-vulkan` tại <https://github.com/nihui/rife-ncnn-vulkan/releases>.
2. Giải nén vào `tools/rife/`, sao cho có file `tools/rife/rife-ncnn-vulkan`.
3. Chạy:

```bash
chmod +x tools/rife/rife-ncnn-vulkan
xattr -dr com.apple.quarantine tools/rife
```

Không có RIFE thì tool dùng ffmpeg `minterpolate` (chậm hơn).

### Trọng số PANNs

Lần đầu rà soát bài, thư viện tự tải `Cnn14_mAP=0.431.pth` (~300 MB) vào `~/panns_data/`. Nếu bị chặn mạng, tải tay từ <https://zenodo.org/record/3987831> rồi đặt vào thư mục đó.

---

## 7. Cập nhật / gỡ cài đặt

- **Cập nhật:** tự động mỗi lần chạy `start_mac.command` (chỉ nhánh `main`, không ghi đè file bạn đã sửa).
- **Cập nhật ngay:** đóng tool rồi double-click **`update_mac.command`** (hoặc `bash update_mac.command`). Script tải bản mới và cài thư viện nếu cần. Nếu thư viện vẫn lỗi: chạy lại `bash install_mac.command` (an toàn khi chạy lại).
- **Gỡ cài đặt:** tắt tool → xoá thư mục `~/Healing_Youtube`. Sao lưu trước `data/`, `media/`, `.env` nếu muốn giữ.

---

## 8. Sự cố trên macOS

| Hiện tượng | Cách xử lý |
|---|---|
| `Homebrew on macOS is only supported on Apple Silicon processors!` | Mac Intel **không cần** Homebrew — bỏ qua, làm theo bước 1 (Command Line Tools) rồi chạy `bash install_mac.command`. |
| Mac Intel: lỗi biên dịch khi cài thư viện (`metadata-generation-failed`, `gfortran`, `cargo`) | Bản `install_mac.command` cũ. Cập nhật tool (`git pull`) rồi chạy lại `bash install_mac.command`. |
| `xcrun: error: invalid active developer path` | Cài Command Line Tools: `xcode-select --install` |
| Mac Intel: lỗi `No matching distribution found for torch==2.5.1` | Bạn đang chạy Terminal qua **Rosetta** trên Mac chip Apple, hoặc dùng Python x86 trên máy arm. Kiểm tra `uname -m` và `python3 -c "import platform; print(platform.machine())"` phải giống nhau. Xoá `.venv` rồi cài lại. |
| Mac Intel: lỗi `numpy` / `A module that was compiled using NumPy 1.x cannot be run in NumPy 2` | `.venv/bin/python -m pip install "numpy<2"` |
| `ffmpeg: command not found` | Chạy lại `bash install_mac.command` (Mac Intel tự tải vào `tools/ffmpeg/`, chip Apple dùng `brew install ffmpeg`). `start_mac.command` tự thêm `tools/ffmpeg`, `/opt/homebrew/bin`, `/usr/local/bin` vào PATH. |
| `Address already in use` (cổng 8000) | Tool đang chạy ở cửa sổ khác: `lsof -i :8000` để xem rồi đóng cửa sổ đó. |
| Playwright báo thiếu trình duyệt | `.venv/bin/python -m playwright install chromium` |
| Chữ thumbnail thiếu dấu | Font tương đương không có → tool dùng font dự phòng. Cài thêm font (Font Book) có tên giống font Windows, ví dụ `Arial Bold.ttf`. |
