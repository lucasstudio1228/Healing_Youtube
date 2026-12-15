#!/bin/bash
# ============================================================
#  Healing YouTube (Mashup Music Tool) - CẬP NHẬT trên macOS
#  Double-click (hoặc: bash update_mac.command). Tải bản mới nhất
#  từ GitHub (nhánh main). KHÔNG đụng data/, media/, .env, profile
#  trình duyệt; không ghi đè file bạn đã sửa tay.
# ============================================================
cd "$(dirname "$0")" || exit 1
export PYTHONUTF8=1
export PYTHONIOENCODING=utf-8
for b in /opt/homebrew/bin /usr/local/bin "$HOME/.local/bin" "$(pwd)/tools/ffmpeg"; do
  case ":$PATH:" in *":$b:"*) ;; *) [ -d "$b" ] && PATH="$b:$PATH" ;; esac
done
export PATH

finish() { echo; read -r -p "Nhấn Enter để đóng..." _; exit "${1:-0}"; }

echo
echo "============================================================"
echo "  HEALING YOUTUBE - CẬP NHẬT BẢN MỚI"
echo "============================================================"
echo

if [ ! -x ".venv/bin/python" ]; then
  echo "[LỖI] Chưa cài đặt. Chạy trước:  bash install_mac.command"
  finish 1
fi
if ! xcode-select -p >/dev/null 2>&1 || ! git --version >/dev/null 2>&1; then
  xcode-select --install >/dev/null 2>&1
  echo "[!] Máy chưa có Git (Command Line Tools của Apple)."
  echo "    Hộp thoại của Apple vừa hiện ra → bấm «Cài đặt», chờ xong rồi chạy lại update_mac.command."
  echo "    (Không thấy hộp thoại? Mở Terminal, gõ:  xcode-select --install)"
  finish 1
fi

if .venv/bin/python updater.py --manual; then
  echo; echo "Xong! Mở lại tool bằng start_mac.command."
  finish 0
else
  echo; echo "[!] Chưa cập nhật được — xem lý do ở dòng [update] bên trên."
  finish 1
fi
