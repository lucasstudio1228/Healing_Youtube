"""platform_utils.py — khác biệt Windows / macOS (Apple Silicon + Intel) / Linux.

Chỉ gom những thao tác «mở bằng ứng dụng của máy» để các router không phải tự
rẽ nhánh theo hệ điều hành. Windows giữ NGUYÊN cách cũ (os.startfile, explorer).
"""
from __future__ import annotations

import os
import platform
import subprocess
import sys
from pathlib import Path

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"


def os_label() -> str:
    """Ví dụ: «Windows 11», «macOS (Apple Silicon)», «macOS (Intel)»."""
    if IS_WIN:
        try:
            build = int(platform.version().split(".")[-1])
        except ValueError:
            build = 0
        return "Windows 11" if build >= 22000 else f"Windows {platform.release()}"
    if IS_MAC:
        return "macOS (Apple Silicon)" if platform.machine() == "arm64" else "macOS (Intel)"
    return platform.system() or "Unknown"


def open_with_default_app(path: Path) -> None:
    """Mở file/thư mục bằng ứng dụng mặc định. Lỗi → OSError."""
    path = Path(path)
    if IS_WIN:
        os.startfile(str(path))                                  # type: ignore[attr-defined]
    elif IS_MAC:
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


def reveal_in_file_manager(path: Path) -> None:
    """Mở thư mục chứa file và chọn sẵn file (Finder `open -R`)."""
    path = Path(path).resolve()
    if IS_WIN:
        subprocess.Popen(["explorer", f"/select,{path}"])
    elif IS_MAC:
        subprocess.Popen(["open", "-R", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path.parent)])


def can_open_files() -> bool:
    return IS_WIN or IS_MAC or bool(_which("xdg-open"))


def _which(name: str) -> str | None:
    import shutil
    return shutil.which(name)


def venv_python(root: Path) -> Path:
    """Python trong .venv của tool (Windows: Scripts\\python.exe, mac/Linux: bin/python)."""
    if IS_WIN:
        return Path(root) / ".venv" / "Scripts" / "python.exe"
    return Path(root) / ".venv" / "bin" / "python"


__all__ = ["IS_WIN", "IS_MAC", "os_label", "open_with_default_app",
           "reveal_in_file_manager", "can_open_files", "venv_python"]
