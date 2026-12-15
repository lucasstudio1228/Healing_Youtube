#!/bin/bash
# ============================================================
#  Healing YouTube (Mashup Music Tool) - CHẠY TRÊN macOS
#  Double-click (hoặc: bash start_mac.command). Đóng cửa sổ Terminal = tắt tool.
# ============================================================
cd "$(dirname "$0")" || exit 1
export PYTHONUTF8=1
export PYTHONIOENCODING=utf-8
# ffmpeg trong PATH khi mở bằng Finder: Homebrew, hoặc tools/ffmpeg (Mac Intel không brew)
for b in /opt/homebrew/bin /usr/local/bin "$HOME/.local/bin" "$(pwd)/tools/ffmpeg"; do
  case ":$PATH:" in *":$b:"*) ;; *) [ -d "$b" ] && PATH="$b:$PATH" ;; esac
done
export PATH

if [ ! -x ".venv/bin/python" ]; then
  echo "[LỖI] Chưa cài đặt. Chạy trước:  bash install_mac.command"
  read -r -p "Nhấn Enter để đóng..." _
  exit 1
fi

# Tự cập nhật từ GitHub (chỉ nhánh main, không ghi đè file sửa tay).
# Tắt: Cài đặt → Cập nhật phần mềm, hoặc  export MM_NO_AUTO_UPDATE=1
[ -f updater.py ] && .venv/bin/python updater.py --auto --text

echo
echo "============================================================"
echo "  HEALING YOUTUBE đang khởi động..."
echo "  Trình duyệt sẽ tự mở: http://localhost:8000"
echo "  (Đóng cửa sổ này hoặc Ctrl+C để TẮT tool)"
echo "============================================================"
echo

( sleep 4; open "http://localhost:8000" ) &
exec .venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
