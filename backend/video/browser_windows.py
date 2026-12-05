"""
video/browser_windows.py — ẨN / HIỆN cửa sổ trình duyệt automation (2026-12-05).

Người dùng: «Khi chạy, không cần bật màn hình UI Browser. Cứ để ẩn, có vấn đề gì
thì báo popup và lựa chọn hiện trình duyệt hoặc đóng popup.»

Cách ẩn: ĐẨY CỬA SỔ RA NGOÀI MÀN HÌNH (giữ nguyên kích thước vùng làm việc) —
KHÔNG thu nhỏ, KHÔNG headless. Đo thật 2026-12-05 (Chromium, có/không cờ
backgrounding): cửa sổ ngoài màn hình vẫn `visibilityState=visible`, rAF ~60fps,
chụp màn hình 0.1s, click chạy → automation y như khi hiện. Thu nhỏ thì trang bị
coi là ẩn (dừng vẽ, chụp ảnh treo). Headless thì người dùng không tự giải
captcha/đăng nhập được.

Chỉ thao tác CỬA SỔ (Win32) — không bấm/gõ gì vào trang. Theo dõi theo PID tiến
trình trình duyệt (mọi cửa sổ top-level của Chrome thuộc tiến trình browser), nên
gọi được từ luồng API (Playwright sync thì chỉ dùng được ở luồng của nó).

  track(page, label)      — gọi ở luồng worker ngay sau khi mở trình duyệt.
  hide(id) / show(id)     — nút Hiện/Ẩn trên UI.
  attention(page, msg)    — có vấn đề cần người dùng (captcha, đăng nhập…) →
                            popup trên tool (+ bíp); cửa sổ ĐANG ẨN thì giữ ẩn
                            tới khi người dùng bấm «Hiện trình duyệt».
"""
from __future__ import annotations

import json
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Optional

SETTINGS_NAME = "browser_visibility.json"
SETTINGS_FILE: Optional[Path] = None        # test đặt đường dẫn tạm

_lock = threading.RLock()
_entries: dict[str, dict] = {}              # id → {id,label,pid,project_id,hidden,saved,…}
_alerts: list[dict] = []
_watcher: Optional[threading.Thread] = None
_ALERT_DEDUPE_SEC = 60.0
_MAX_ALERTS = 20


# ── Cài đặt «tự ẩn» ───────────────────────────────────────────────
def _settings_path() -> Path:
    if SETTINGS_FILE is not None:
        return Path(SETTINGS_FILE)
    from backend.database import DATA_DIR
    return Path(DATA_DIR) / SETTINGS_NAME


def auto_hide() -> bool:
    """Mặc định ẨN (người dùng yêu cầu 2026-12-05)."""
    try:
        return bool(json.loads(_settings_path().read_text(encoding="utf-8")).get("hide", True))
    except Exception:
        return True


def set_auto_hide(hide: bool) -> bool:
    p = _settings_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"hide": bool(hide)}), encoding="utf-8")
    return bool(hide)


# ── Win32 ─────────────────────────────────────────────────────────
def _win() -> bool:
    return sys.platform == "win32"


def _user32():
    import ctypes
    return ctypes.windll.user32


class _Placement:
    """WINDOWPLACEMENT (tạo lười để import được trên non-Windows)."""
    cls = None

    @classmethod
    def make(cls):
        if cls.cls is None:
            import ctypes
            from ctypes import wintypes

            class WINDOWPLACEMENT(ctypes.Structure):
                _fields_ = [("length", wintypes.UINT), ("flags", wintypes.UINT),
                            ("showCmd", wintypes.UINT), ("ptMinPosition", wintypes.POINT),
                            ("ptMaxPosition", wintypes.POINT),
                            ("rcNormalPosition", wintypes.RECT)]
            cls.cls = WINDOWPLACEMENT
        wp = cls.cls()
        import ctypes
        wp.length = ctypes.sizeof(cls.cls)
        return wp


def _windows_of(pid: int) -> list[int]:
    """Cửa sổ top-level ĐANG HIỆN, có tiêu đề, của tiến trình `pid`."""
    if not _win() or not pid:
        return []
    import ctypes
    from ctypes import wintypes
    user32 = _user32()
    out: list[int] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _lp):
        p = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        if (p.value == pid and user32.IsWindowVisible(hwnd)
                and user32.GetWindowTextLengthW(hwnd) > 0):
            out.append(int(hwnd))
        return True

    user32.EnumWindows(cb, 0)
    return out


def _pid_of(hwnd: int) -> int:
    import ctypes
    from ctypes import wintypes
    p = wintypes.DWORD()
    _user32().GetWindowThreadProcessId(hwnd, ctypes.byref(p))
    return int(p.value)


def _pid_alive(pid: int) -> bool:
    if not _win():
        return True
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(0x1000, False, pid)        # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    try:
        code = wintypes.DWORD()
        if not k32.GetExitCodeProcess(h, ctypes.byref(code)):
            return False
        return code.value == 259                    # STILL_ACTIVE
    finally:
        k32.CloseHandle(h)


def _virtual_screen() -> tuple[int, int, int, int]:
    u = _user32()
    x, y = u.GetSystemMetrics(76), u.GetSystemMetrics(77)
    return x, y, x + u.GetSystemMetrics(78), y + u.GetSystemMetrics(79)


def _work_area() -> tuple[int, int, int, int]:
    import ctypes
    from ctypes import wintypes
    r = wintypes.RECT()
    if _user32().SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0):   # SPI_GETWORKAREA
        return r.left, r.top, r.right, r.bottom
    return 0, 0, 1600, 900


def _window_rect(hwnd: int) -> tuple[int, int, int, int]:
    import ctypes
    from ctypes import wintypes
    r = wintypes.RECT()
    _user32().GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def _on_screen(hwnd: int) -> bool:
    l, t, r, b = _window_rect(hwnd)
    vl, vt, vr, vb = _virtual_screen()
    return r > vl and l < vr and b > vt and t < vb


def _offscreen_rect() -> tuple[int, int, int, int]:
    """Bên phải màn hình ảo, kích thước = vùng làm việc màn hình chính (trang
    bố trí y như khi phóng to → toạ độ kéo thanh trượt Suno… không đổi)."""
    wl, wt, wr, wb = _work_area()
    _vl, _vt, vr, _vb = _virtual_screen()
    left = vr + 200
    return left, wt, left + (wr - wl), wt + (wb - wt)


def _hide_window(hwnd: int, saved: dict) -> None:
    import ctypes
    u = _user32()
    if hwnd not in saved:
        wp = _Placement.make()
        if u.GetWindowPlacement(hwnd, ctypes.byref(wp)):
            r = wp.rcNormalPosition
            saved[hwnd] = {"rect": (r.left, r.top, r.right, r.bottom),
                           "maximized": wp.showCmd == 3 or bool(u.IsZoomed(hwnd))}
    wp = _Placement.make()
    if not u.GetWindowPlacement(hwnd, ctypes.byref(wp)):
        return
    l, t, r, b = _offscreen_rect()
    wp.flags = 0
    wp.showCmd = 4                                   # SW_SHOWNOACTIVATE (bỏ phóng to)
    wp.rcNormalPosition.left, wp.rcNormalPosition.top = l, t
    wp.rcNormalPosition.right, wp.rcNormalPosition.bottom = r, b
    u.SetWindowPlacement(hwnd, ctypes.byref(wp))


def _show_window(hwnd: int, saved: dict, focus: bool) -> None:
    import ctypes
    u = _user32()
    info = saved.pop(hwnd, None)
    wp = _Placement.make()
    if not u.GetWindowPlacement(hwnd, ctypes.byref(wp)):
        return
    wl, wt, wr, wb = _work_area()
    rect = info["rect"] if info else (wl + 40, wt + 40, wr - 40, wb - 40)
    vl, vt, vr, vb = _virtual_screen()
    if not (rect[2] > vl and rect[0] < vr and rect[3] > vt and rect[1] < vb):
        rect = (wl + 40, wt + 40, wr - 40, wb - 40)   # chỗ cũ cũng ngoài màn hình
    wp.flags = 0
    wp.showCmd = 3 if (info is None or info["maximized"]) else 1   # MAXIMIZE | NORMAL
    (wp.rcNormalPosition.left, wp.rcNormalPosition.top,
     wp.rcNormalPosition.right, wp.rcNormalPosition.bottom) = rect
    u.SetWindowPlacement(hwnd, ctypes.byref(wp))
    if focus:
        try:
            from .window_focus import _force_foreground
            _force_foreground(hwnd)
        except Exception:
            pass


# ── Sổ trình duyệt ────────────────────────────────────────────────
def _public(e: dict) -> dict:
    return {k: e[k] for k in ("id", "label", "project_id", "hidden", "opened_at")}


def register_pid(pid: int, label: str, project_id: Optional[int] = None,
                 hide: Optional[bool] = None) -> Optional[str]:
    """Ghi sổ tiến trình trình duyệt `pid`; ẩn ngay nếu cần. Trả id (đã có → id cũ)."""
    if not pid:
        return None
    want_hide = auto_hide() if hide is None else bool(hide)
    with _lock:
        for e in _entries.values():
            if e["pid"] == pid:
                e["label"] = label or e["label"]
                if project_id is not None:
                    e["project_id"] = project_id
                if hide is False and e["hidden"]:
                    _set_hidden(e, False, focus=False)
                return e["id"]
        e = {"id": uuid.uuid4().hex[:10], "label": label or "Trình duyệt", "pid": int(pid),
             "project_id": project_id, "hidden": False, "saved": {},
             "opened_at": time.time()}
        _entries[e["id"]] = e
        if want_hide:
            _set_hidden(e, True)
    _ensure_watcher()
    return e["id"]


def track(page, label: str, project_id: Optional[int] = None,
          hide: Optional[bool] = None) -> Optional[str]:
    """Gọi ở LUỒNG sở hữu `page`: tìm cửa sổ chứa trang → PID → ghi sổ (+ ẩn
    nếu đang bật tự ẩn, hoặc hide=True). hide=False = luôn hiện (cửa sổ đăng
    nhập/theo dõi người dùng tự mở). Không bao giờ ném lỗi."""
    if not _win() or page is None:
        return None
    try:
        from .window_focus import find_page_hwnd
        hwnd = find_page_hwnd(page)
        if not hwnd:
            return None
        return register_pid(_pid_of(hwnd), label, project_id, hide)
    except Exception:
        return None


def entry_for_page(page) -> Optional[dict]:
    try:
        from .window_focus import find_page_hwnd
        hwnd = find_page_hwnd(page)
    except Exception:
        hwnd = None
    if not hwnd:
        return None
    pid = _pid_of(hwnd)
    with _lock:
        return next((e for e in _entries.values() if e["pid"] == pid), None)


def _set_hidden(e: dict, hidden: bool, focus: bool = True) -> None:
    for hwnd in _windows_of(e["pid"]):
        try:
            if hidden:
                _hide_window(hwnd, e["saved"])
            else:
                _show_window(hwnd, e["saved"], focus)
        except Exception:
            pass
    e["hidden"] = hidden


def hide(entry_id: str) -> bool:
    with _lock:
        e = _entries.get(entry_id)
        if not e:
            return False
        _set_hidden(e, True)
        return True


def show(entry_id: str, focus: bool = True) -> bool:
    with _lock:
        e = _entries.get(entry_id)
        if not e:
            return False
        _set_hidden(e, False, focus)
        return True


def set_all(hidden: bool) -> int:
    with _lock:
        for e in _entries.values():
            _set_hidden(e, hidden, focus=False)
        return len(_entries)


def forget(entry_id: Optional[str]) -> None:
    """Trình duyệt đã đóng (job xong) → bỏ khỏi sổ + bỏ popup của nó."""
    if not entry_id:
        return
    with _lock:
        _drop(entry_id)


def forget_pid(pid: int) -> None:
    with _lock:
        for k in [k for k, e in _entries.items() if e["pid"] == pid]:
            _drop(k)


def _drop(entry_id: str) -> None:
    _entries.pop(entry_id, None)
    _alerts[:] = [a for a in _alerts if a.get("browser_id") != entry_id]


def prune() -> None:
    """Bỏ trình duyệt đã đóng; cửa sổ MỚI của trình duyệt đang ẩn (popup, tab
    tách ra) cũng đẩy ra ngoài màn hình."""
    with _lock:
        for k, e in list(_entries.items()):
            if not _pid_alive(e["pid"]):
                _drop(k)
                continue
            if e["hidden"]:
                for hwnd in _windows_of(e["pid"]):
                    try:
                        if _on_screen(hwnd):
                            _hide_window(hwnd, e["saved"])
                    except Exception:
                        pass


def _ensure_watcher() -> None:
    global _watcher
    if not _win() or (_watcher is not None and _watcher.is_alive()):
        return

    def loop():
        while True:
            time.sleep(1.5)
            try:
                prune()
                with _lock:
                    if not _entries:
                        return
            except Exception:
                pass

    _watcher = threading.Thread(target=loop, name="browser-windows", daemon=True)
    _watcher.start()


def list_browsers() -> list[dict]:
    with _lock:
        return [_public(e) for e in sorted(_entries.values(), key=lambda e: e["opened_at"])]


# ── Popup «cần bạn xử lý» ─────────────────────────────────────────
def post_alert(label: str, message: str, browser_id: Optional[str] = None,
               project_id: Optional[int] = None) -> dict:
    """Mỗi trình duyệt chỉ 1 popup: nhắc lại (Suno «vẫn đang chờ CAPTCHA…»)
    thì THAY nội dung popup cũ thay vì xếp chồng. Cùng nội dung trong 60s → bỏ."""
    now = time.time()
    with _lock:
        for a in _alerts:
            if a["browser_id"] == browser_id and (
                    browser_id is not None
                    or (a["message"] == message and now - a["created_at"] < _ALERT_DEDUPE_SEC)):
                if a["message"] != message:
                    a.update(label=label, message=message, created_at=now)
                    if project_id is not None:
                        a["project_id"] = project_id
                return a
        a = {"id": uuid.uuid4().hex[:10], "label": label, "message": message,
             "browser_id": browser_id, "project_id": project_id, "created_at": now}
        _alerts.append(a)
        del _alerts[:-_MAX_ALERTS]
        return a


def dismiss_alert(alert_id: str) -> bool:
    with _lock:
        n = len(_alerts)
        _alerts[:] = [a for a in _alerts if a["id"] != alert_id]
        return len(_alerts) != n


def list_alerts() -> list[dict]:
    with _lock:
        live = set(_entries)
        out = []
        for a in _alerts:
            d = dict(a)
            d["browser_open"] = bool(a["browser_id"] and a["browser_id"] in live)
            d["browser_hidden"] = bool(d["browser_open"] and _entries[a["browser_id"]]["hidden"])
            out.append(d)
        return out


def attention(page, message: str, label: str = "Trình duyệt",
              project_id: Optional[int] = None, beep: bool = True) -> str:
    """Có vấn đề cần người dùng (captcha, đăng nhập, xác minh…): popup trên tool
    + bíp. Cửa sổ đang ẨN → GIỮ ẩn, người dùng bấm «Hiện trình duyệt» trên popup.
    Cửa sổ đang hiện → kéo lên trước như cũ. Gọi ở luồng sở hữu `page`. Trả
    "popup" | "foreground" | "flashed" | "tab-only". Không ném lỗi."""
    how = "popup"
    e = None
    try:
        e = entry_for_page(page)
        if e is None:
            bid = track(page, label, project_id)
            with _lock:
                e = _entries.get(bid) if bid else None
    except Exception:
        e = None
    post_alert(e["label"] if e else label, message, e["id"] if e else None,
               project_id if project_id is not None else (e or {}).get("project_id"))
    if e is None or not e["hidden"]:
        try:
            from .window_focus import raise_page_window
            how = raise_page_window(page)
        except Exception:
            how = "tab-only"
    if beep:
        try:
            import winsound
            winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
        except Exception:
            pass
    return how


def _reset_for_tests() -> None:
    with _lock:
        _entries.clear()
        _alerts.clear()


__all__ = ["auto_hide", "set_auto_hide", "track", "register_pid", "hide", "show",
           "set_all", "list_browsers", "post_alert", "dismiss_alert", "list_alerts",
           "attention", "forget", "forget_pid", "prune"]
