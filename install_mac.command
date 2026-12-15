#!/bin/bash
# ============================================================
#  Healing YouTube (Mashup Music Tool) - CÀI ĐẶT TRÊN macOS
#  Hỗ trợ: Mac chip Apple (M1/M2/M3/M4) và Mac chip Intel.
#  KHÔNG cần Homebrew (Homebrew đã ngừng hỗ trợ Mac Intel):
#    git    ← Command Line Tools của Apple (xcode-select --install)
#    Python ← có sẵn trên máy, hoặc tự cài 3.11 qua uv (không cần mật khẩu admin)
#    ffmpeg ← Homebrew nếu có; Mac Intel không có brew → bản dựng sẵn evermeet.cx
#  Chạy 1 lần:  bash install_mac.command   (hoặc double-click trong Finder)
#  Chạy lại nhiều lần vẫn an toàn.
# ============================================================
set -u
cd "$(dirname "$0")" || exit 1
ROOT="$(pwd)"

pause_exit() { echo; read -r -p "Nhấn Enter để đóng..." _; exit "${1:-0}"; }

ARCH="$(uname -m)"
if [ "$ARCH" = "arm64" ]; then CHIP="Apple Silicon (M1/M2/M3/M4)"; else CHIP="Intel"; fi
echo
echo "============================================================"
echo "  HEALING YOUTUBE - Đang cài đặt trên macOS · chip $CHIP"
echo "============================================================"
echo

# PATH: Homebrew (nếu có), uv (~/.local/bin), ffmpeg riêng của tool (tools/ffmpeg)
for b in /opt/homebrew/bin /usr/local/bin "$HOME/.local/bin" "$ROOT/tools/ffmpeg"; do
  case ":$PATH:" in *":$b:"*) ;; *) [ -d "$b" ] && PATH="$b:$PATH" ;; esac
done
export PATH
HAVE_BREW=0
command -v brew >/dev/null 2>&1 && HAVE_BREW=1

# --- 1. Command Line Tools của Apple (có git, curl, unzip) ---
echo "[1/6] Kiểm tra Command Line Tools (git)..."
if ! xcode-select -p >/dev/null 2>&1; then
  xcode-select --install >/dev/null 2>&1
  echo
  echo "[!] Máy chưa có Command Line Tools của Apple (cần để có git)."
  echo "    Một hộp thoại của Apple vừa hiện ra → bấm «Cài đặt» (Install) → «Đồng ý»."
  echo "    Chờ cài xong (5–20 phút) rồi CHẠY LẠI script này."
  echo "    (Không thấy hộp thoại? Mở Terminal, gõ:  xcode-select --install)"
  pause_exit 1
fi
if ! git --version >/dev/null 2>&1; then
  echo "[LỖI] git chưa chạy được. Mở Terminal, gõ:  xcode-select --install  rồi chạy lại."
  pause_exit 1
fi

# --- 2. Python 3.11 (hoặc 3.10) ---
echo "[2/6] Tìm Python 3.11..."
PY=""
for c in python3.11 /usr/local/bin/python3.11 /opt/homebrew/bin/python3.11 \
         /Library/Frameworks/Python.framework/Versions/3.11/bin/python3.11 \
         python3.10 /usr/local/bin/python3.10 /opt/homebrew/bin/python3.10 \
         /Library/Frameworks/Python.framework/Versions/3.10/bin/python3.10; do
  if command -v "$c" >/dev/null 2>&1; then PY="$(command -v "$c")"; break; fi
done
if [ -z "$PY" ]; then
  if ! command -v uv >/dev/null 2>&1; then
    echo "      Chưa có Python 3.11 → cài công cụ uv (astral.sh) vào ~/.local/bin..."
    curl -LsSf https://astral.sh/uv/install.sh | env UV_NO_MODIFY_PATH=1 sh \
      || { echo "[LỖI] Không tải được uv. Kiểm tra mạng rồi chạy lại."; pause_exit 1; }
    PATH="$HOME/.local/bin:$PATH"; export PATH
  fi
  echo "      Cài Python 3.11 qua uv (không đụng Python của hệ thống)..."
  uv python install 3.11 || { echo "[LỖI] uv không cài được Python 3.11."; pause_exit 1; }
  PY="$(uv python find 3.11 2>/dev/null)"
fi
if [ -z "$PY" ] || ! "$PY" -c "import sys; assert sys.version_info[:2] in ((3,10),(3,11))" 2>/dev/null; then
  echo "[LỖI] Không tìm được Python 3.10/3.11 dùng được (đang thấy: ${PY:-không có})."
  pause_exit 1
fi
echo "      Python: $PY ($("$PY" --version 2>&1))"

# --- 3. ffmpeg + ffprobe ---
echo "[3/6] Kiểm tra ffmpeg + ffprobe..."
if ! command -v ffmpeg >/dev/null 2>&1 || ! command -v ffprobe >/dev/null 2>&1; then
  if [ "$HAVE_BREW" = "1" ]; then
    brew install ffmpeg || pause_exit 1
  elif [ "$ARCH" = "x86_64" ]; then
    echo "      Tải ffmpeg + ffprobe bản dựng sẵn cho Mac Intel (evermeet.cx) vào tools/ffmpeg..."
    mkdir -p "$ROOT/tools/ffmpeg"
    for tool in ffmpeg ffprobe; do
      url="$(curl -fsSL "https://evermeet.cx/ffmpeg/info/$tool/release" \
             | "$PY" -c 'import json,sys; print(json.load(sys.stdin)["download"]["zip"]["url"])' 2>/dev/null)"
      if [ -z "$url" ] || ! curl -fL --retry 2 -o "$ROOT/tools/ffmpeg/$tool.zip" "$url" \
         || ! unzip -o -q "$ROOT/tools/ffmpeg/$tool.zip" -d "$ROOT/tools/ffmpeg"; then
        echo "[LỖI] Không tải được $tool. Tải tay bản «macOS 64-bit Intel» tại https://evermeet.cx/ffmpeg/"
        echo "      (ffmpeg và ffprobe, bản zip), giải nén vào: $ROOT/tools/ffmpeg/ rồi chạy lại."
        pause_exit 1
      fi
      rm -f "$ROOT/tools/ffmpeg/$tool.zip"
      chmod +x "$ROOT/tools/ffmpeg/$tool"
      xattr -d com.apple.quarantine "$ROOT/tools/ffmpeg/$tool" 2>/dev/null || true
    done
  else
    echo "[LỖI] Chưa có ffmpeg. Mac chip Apple: cài Homebrew (https://brew.sh) rồi chạy lại,"
    echo "      script sẽ tự  brew install ffmpeg."
    pause_exit 1
  fi
fi
ffmpeg -hide_banner -version 2>/dev/null | head -1 | sed 's/^/      /'

# --- 4. Virtual env ---
echo "[4/6] Tạo virtual environment (.venv)..."
if [ -x ".venv/bin/python" ] && ! .venv/bin/python -c "import sys" >/dev/null 2>&1; then
  echo "      .venv cũ bị hỏng → tạo lại."
  rm -rf .venv
fi
if [ ! -x ".venv/bin/python" ]; then
  "$PY" -m venv .venv || { echo "[LỖI] Không tạo được .venv"; pause_exit 1; }
else
  echo "      .venv đã có - bỏ qua."
fi
VPY=".venv/bin/python"
"$VPY" -m pip install --upgrade pip

# --- 5. Thư viện (PyTorch theo chip + requirements.txt) ---
# Mac Intel: torch==2.2.2 + numpy<2 + chỉ dùng bản dựng sẵn còn hỗ trợ Intel;
# Mac chip Apple: torch==2.5.1. Chi tiết: pip_install_steps() trong updater.py.
echo "[5/6] Cài thư viện cho chip $CHIP (vài phút)..."
"$VPY" updater.py --install-deps || { echo "[LỖI] Cài thư viện thất bại."; pause_exit 1; }

echo "[6/6] Cài Chromium cho Playwright (tự động hoá trình duyệt)..."
"$VPY" -m playwright install chromium || \
  echo "[CẢNH BÁO] Lỗi cài Chromium - chạy lại: .venv/bin/python -m playwright install chromium"

if [ ! -f ".env" ] && [ -f ".env.example" ]; then
  cp .env.example .env
  echo "[!] Đã tạo .env từ mẫu. API key nhập trong ⚙️ Settings của tool (hoặc sửa .env)."
fi
chmod +x start_mac.command install_mac.command update_mac.command 2>/dev/null || true

echo
echo "============================================================"
echo "  CÀI ĐẶT XONG!  Chạy tool:  bash start_mac.command"
echo "  (hoặc double-click start_mac.command trong Finder)"
echo "============================================================"
pause_exit 0
