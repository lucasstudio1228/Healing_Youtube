#!/bin/bash
# ============================================================
#  Healing YouTube (Mashup Music Tool) - CÀI ĐẶT TRÊN macOS
#  Hỗ trợ: Mac chip Apple (M1/M2/M3/M4) và Mac chip Intel.
#  Chạy 1 lần:  bash install_mac.command   (hoặc double-click trong Finder)
# ============================================================
set -u
cd "$(dirname "$0")" || exit 1

pause_exit() { echo; read -r -p "Nhấn Enter để đóng..." _; exit "${1:-0}"; }

ARCH="$(uname -m)"
if [ "$ARCH" = "arm64" ]; then CHIP="Apple Silicon (M1/M2/M3/M4)"; else CHIP="Intel"; fi
echo
echo "============================================================"
echo "  HEALING YOUTUBE - Đang cài đặt trên macOS · chip $CHIP"
echo "============================================================"
echo

# --- 1. Homebrew (cài ffmpeg, git, python) ---
if ! command -v brew >/dev/null 2>&1; then
  for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do
    [ -x "$b" ] && eval "$("$b" shellenv)" && break
  done
fi
if ! command -v brew >/dev/null 2>&1; then
  echo "[LỖI] Chưa có Homebrew. Mở Terminal, dán lệnh sau rồi chạy lại script này:"
  echo '  /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"'
  pause_exit 1
fi

# --- 2. Python 3.11 ---
PY=""
for c in python3.11 "$(brew --prefix 2>/dev/null)/bin/python3.11" /usr/local/bin/python3.11 \
         python3.10 /usr/local/bin/python3.10; do
  if command -v "$c" >/dev/null 2>&1; then PY="$(command -v "$c")"; break; fi
done
if [ -z "$PY" ]; then
  echo "[1/6] Cài Python 3.11 qua Homebrew..."
  brew install python@3.11 || pause_exit 1
  PY="$(brew --prefix)/bin/python3.11"
fi
echo "      Python: $PY ($("$PY" --version 2>&1))"

# --- 3. ffmpeg + git ---
echo "[2/6] Kiểm tra ffmpeg + git..."
command -v ffmpeg >/dev/null 2>&1 || brew install ffmpeg || pause_exit 1
command -v git >/dev/null 2>&1 || brew install git || pause_exit 1

# --- 4. Virtual env ---
echo "[3/6] Tạo virtual environment (.venv)..."
if [ ! -x ".venv/bin/python" ]; then
  "$PY" -m venv .venv || { echo "[LỖI] Không tạo được .venv"; pause_exit 1; }
else
  echo "      .venv đã có - bỏ qua."
fi
VPY=".venv/bin/python"
"$VPY" -m pip install --upgrade pip

# --- 5. PyTorch theo chip ---
echo "[4/6] Cài PyTorch cho chip $CHIP..."
EXTRA=""
if [ "$ARCH" = "arm64" ]; then
  "$VPY" -m pip install "torch==2.5.1" "torchaudio==2.5.1" || pause_exit 1
else
  # PyTorch chỉ phát hành bản Mac Intel tới 2.2.2 (cần numpy 1.x).
  "$VPY" -m pip install "torch==2.2.2" "torchaudio==2.2.2" "numpy<2" || pause_exit 1
  EXTRA="numpy<2"
fi

echo "[5/6] Cài thư viện còn lại (vài phút)..."
# shellcheck disable=SC2086
"$VPY" -m pip install -r requirements.txt $EXTRA || { echo "[LỖI] Cài thư viện thất bại."; pause_exit 1; }

echo "[6/6] Cài Chromium cho Playwright (tự động hoá trình duyệt)..."
"$VPY" -m playwright install chromium || \
  echo "[CẢNH BÁO] Lỗi cài Chromium - chạy lại: .venv/bin/python -m playwright install chromium"

if [ ! -f ".env" ] && [ -f ".env.example" ]; then
  cp .env.example .env
  echo "[!] Đã tạo .env từ mẫu. API key nhập trong ⚙️ Settings của tool (hoặc sửa .env)."
fi
chmod +x start_mac.command install_mac.command 2>/dev/null || true

echo
echo "============================================================"
echo "  CÀI ĐẶT XONG!  Chạy tool:  bash start_mac.command"
echo "  (hoặc double-click start_mac.command trong Finder)"
echo "============================================================"
pause_exit 0
