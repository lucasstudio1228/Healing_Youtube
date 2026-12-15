"""Tự cập nhật Mashup Music Tool từ GitHub (nhánh phát hành ``main``).

Chạy bởi MashupMusicTool.exe mỗi lần mở (trước khi bật backend), bởi start.bat,
hoặc nút «Cập nhật» trong Cài đặt. File này nằm TRONG repo nên chính nó cũng
được cập nhật; bước sau khi kéo code (pip…) do bản MỚI chạy (``--post``).

An toàn:
  * Chỉ fast-forward (git merge --ff-only) — KHÔNG bao giờ reset/xoá thay đổi
    của người dùng. Có file code sửa tay, có commit riêng, hoặc đang ở nhánh
    khác ``main`` (máy phát triển) → bỏ qua, chỉ báo.
  * data/, media/, .env, profile trình duyệt… nằm trong .gitignore → không đụng.
  * MashupMusicTool.exe đang chạy bị Windows khoá ghi nhưng ĐỔI TÊN được →
    chuyển bản cũ vào data/_old_exe/ rồi mới kéo bản mới.
  * Không mạng / không có Git → bỏ qua trong vài giây, tool vẫn mở bình thường.

Dòng lệnh:
  python updater.py --status [--fetch]   in trạng thái (JSON)
  python updater.py --auto               cập nhật nếu bật tự động (JSON lines)
  python updater.py --apply              cập nhật ngay (JSON lines)
  python updater.py --manual             cập nhật tay (update.bat / update_mac.command):
                                         chờ đóng tool, cập nhật, in kết quả dễ đọc
  python updater.py --install-deps       cài thư viện hợp với máy (install_mac.command)
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable

REPO_URL = "https://github.com/lucasstudio1228/Healing_Youtube.git"
# Repo cũ (trước 2026-12-05) — máy cài từ đây tự chuyển origin sang REPO_URL.
LEGACY_REPO_URLS = (
    "https://github.com/lucasstudio1228/Mashup-Music-Tool.git",
    "https://github.com/lucasstudio1228/Mashup-Music-Tool",
)
RELEASE_BRANCH = "main"
EXE_NAME = "MashupMusicTool.exe"
# File SINH RA (build) — sửa cục bộ không tính là «sửa tay», được thay khi cập nhật.
GENERATED = (EXE_NAME,)
FETCH_TIMEOUT = 45
CREATE_NO_WINDOW = 0x08000000

ROOT = Path(__file__).resolve().parent


def _data(root: Path) -> Path:
    return root / "data"


def settings_path(root: Path = ROOT) -> Path:
    return _data(root) / "update_settings.json"


def load_settings(root: Path = ROOT) -> dict:
    try:
        s = json.loads(settings_path(root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        s = {}
    return {"auto": bool(s.get("auto", True))}


def save_settings(root: Path = ROOT, **kw) -> dict:
    s = {**load_settings(root), **kw}
    p = settings_path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
    return s


def auto_enabled(root: Path = ROOT) -> bool:
    if os.environ.get("MM_NO_AUTO_UPDATE", "").strip() in ("1", "true", "yes"):
        return False
    return load_settings(root)["auto"]


# ── git ─────────────────────────────────────────────────────────────────────
def git_path() -> str | None:
    return shutil.which("git")


def git(root: Path, *args: str, timeout: float = 60) -> subprocess.CompletedProcess:
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never",
               LC_ALL="C")
    return subprocess.run(
        ["git", "-c", "core.quotepath=off", *args], cwd=str(root),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=timeout, env=env,
        creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0)


def _out(root: Path, *args: str, timeout: float = 60) -> str:
    r = git(root, *args, timeout=timeout)
    return r.stdout.strip() if r.returncode == 0 else ""


def _remote_ref() -> str:
    return f"refs/remotes/origin/{RELEASE_BRANCH}"


def migrate_origin(root: Path) -> bool:
    """origin còn trỏ repo cũ → đổi sang REPO_URL (cùng lịch sử commit)."""
    url = _out(root, "remote", "get-url", "origin")
    if url.rstrip("/") in {u.rstrip("/") for u in LEGACY_REPO_URLS}:
        return git(root, "remote", "set-url", "origin", REPO_URL).returncode == 0
    return False


def fetch(root: Path) -> str | None:
    """Kéo thông tin bản mới. Trả lỗi (chuỗi) hoặc None nếu OK."""
    migrate_origin(root)
    try:
        r = git(root, "fetch", "--quiet", "--no-tags", "origin",
                f"+refs/heads/{RELEASE_BRANCH}:{_remote_ref()}", timeout=FETCH_TIMEOUT)
    except subprocess.TimeoutExpired:
        return "hết thời gian kết nối GitHub"
    if r.returncode != 0:
        lines = (r.stderr or r.stdout).strip().splitlines()
        return lines[-1] if lines else "git fetch lỗi"
    return None


def _dirty(root: Path) -> list[str]:
    """File code đã sửa tay (bỏ file chưa theo dõi + file sinh ra)."""
    r = git(root, "status", "--porcelain", "-z", "--untracked-files=no")
    if r.returncode != 0:
        return []
    parts = r.stdout.split("\0")
    paths, i = [], 0
    while i < len(parts):
        entry = parts[i]
        i += 1
        if len(entry) < 4:
            continue
        code, p = entry[:2], entry[3:]
        if "R" in code or "C" in code:     # đổi tên: mục kế là tên cũ
            i += 1
        if p not in GENERATED:
            paths.append(p)
    return paths


def _commit_info(root: Path, ref: str) -> dict:
    out = _out(root, "log", "-1", "--format=%H%x1f%cI%x1f%s", ref)
    if not out:
        return {}
    sha, date, subject = (out.split("\x1f") + ["", "", ""])[:3]
    return {"sha": sha, "short": sha[:7], "date": date, "subject": subject}


def status(root: Path = ROOT, do_fetch: bool = False) -> dict:
    """Trạng thái cập nhật (chỉ đọc; do_fetch=True thì hỏi GitHub)."""
    st: dict = {"auto": auto_enabled(root), "branch_release": RELEASE_BRANCH,
                "can_update": False, "behind": 0, "ahead": 0, "dirty": [],
                "fetch_error": None, "notes": []}
    if not git_path():
        st.update(mode="nogit", reason="Máy chưa cài Git — không tự cập nhật được "
                  "(cài: winget install Git.Git rồi mở lại tool).")
        return st
    if not (root / ".git").exists():
        st.update(mode="zip", reason="Tool cài từ file ZIP (không có .git) — lần "
                  "cập nhật đầu sẽ chuyển sang Git rồi tải toàn bộ code mới.")
        if do_fetch:
            st["can_update"] = True
        return st
    st["mode"] = "git"
    st["current"] = _commit_info(root, "HEAD")
    st["branch"] = _out(root, "rev-parse", "--abbrev-ref", "HEAD")
    if do_fetch:
        st["fetch_error"] = fetch(root)
    remote = _commit_info(root, _remote_ref())
    st["latest"] = remote
    if remote and st["current"]:
        st["behind"] = int(_out(root, "rev-list", "--count", f"HEAD..{_remote_ref()}") or 0)
        st["ahead"] = int(_out(root, "rev-list", "--count", f"{_remote_ref()}..HEAD") or 0)
        if st["behind"]:
            st["notes"] = _out(root, "log", "--format=%s", "-n", "15",
                               f"HEAD..{_remote_ref()}").splitlines()
    st["dirty"] = _dirty(root)

    if st["branch"] != RELEASE_BRANCH:
        st["reason"] = (f"Đang ở nhánh «{st['branch']}» (máy phát triển) — chỉ tự "
                        f"cập nhật trên nhánh {RELEASE_BRANCH}.")
    elif st["fetch_error"]:
        st["reason"] = f"Không kiểm tra được bản mới: {st['fetch_error']}"
    elif not remote:
        st["reason"] = "Chưa có thông tin bản mới (bấm Kiểm tra)."
    elif st["ahead"]:
        st["reason"] = (f"Có {st['ahead']} commit riêng chưa có trên GitHub — "
                        "không tự cập nhật để khỏi mất thay đổi.")
    elif st["dirty"]:
        st["reason"] = ("Có file code đã sửa tay: " + ", ".join(st["dirty"][:5])
                        + (" …" if len(st["dirty"]) > 5 else "")
                        + " — không tự cập nhật để khỏi ghi đè.")
    elif not st["behind"]:
        st["reason"] = "Đang dùng bản mới nhất."
    else:
        st["can_update"] = True
        st["reason"] = f"Có bản mới ({st['behind']} thay đổi)."
    return st


# ── exe đang chạy ───────────────────────────────────────────────────────────
def _old_exe_dir(root: Path) -> Path:
    return _data(root) / "_old_exe"


def move_running_exe(root: Path) -> Path | None:
    """Đổi tên exe (đang chạy cũng được) sang data/_old_exe/ để git ghi bản mới."""
    exe = root / EXE_NAME
    if not exe.exists():
        return None
    d = _old_exe_dir(root)
    d.mkdir(parents=True, exist_ok=True)
    dst = d / f"MashupMusicTool-{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}.exe"
    exe.replace(dst)
    return dst


def cleanup_old_exes(root: Path = ROOT) -> int:
    n = 0
    for p in _old_exe_dir(root).glob("*.exe"):
        try:
            p.unlink()
            n += 1
        except OSError:            # bản đang chạy → để lần sau
            pass
    return n


# ── khoá chống 2 lần cập nhật cùng lúc ──────────────────────────────────────
class _Lock:
    def __init__(self, root: Path):
        self.path = _data(root) / "_update.lock"
        self.ok = False

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            if self.path.exists() and time.time() - self.path.stat().st_mtime > 1800:
                self.path.unlink()             # khoá mồ côi > 30'
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            self.ok = True
        except OSError:
            self.ok = False
        return self

    def __exit__(self, *exc):
        if self.ok:
            try:
                self.path.unlink()
            except OSError:
                pass


# ── cập nhật ────────────────────────────────────────────────────────────────
Log = Callable[[str], None]


def _file_hash(p: Path) -> str:
    try:
        return hashlib.sha1(p.read_bytes()).hexdigest()
    except OSError:
        return ""


def _adopt_zip_install(root: Path, log: Log) -> dict:
    """Bản ZIP (không .git): khởi tạo git, lấy main, đưa mọi file code về bản mới.
    data/, media/, .env… (gitignore) không bị đụng."""
    log("Bản ZIP → khởi tạo Git để tự cập nhật…")
    for args in (("init", "--quiet"), ("symbolic-ref", "HEAD", f"refs/heads/{RELEASE_BRANCH}"),
                 ("remote", "add", "origin", REPO_URL)):
        r = git(root, *args)
        if r.returncode != 0 and args[0] != "remote":
            return {"updated": False, "error": r.stderr.strip() or "git init lỗi"}
    log("Đang tải code mới từ GitHub…")
    err = fetch(root)
    if err:
        return {"updated": False, "error": err}
    git(root, "reset", "--quiet", "--mixed", _remote_ref())
    git(root, "branch", f"--set-upstream-to=origin/{RELEASE_BRANCH}", RELEASE_BRANCH)
    changed = _dirty(root)
    if git(root, "diff", "--quiet", "--", EXE_NAME).returncode:
        changed.append(EXE_NAME)
    if EXE_NAME in changed:
        move_running_exe(root)
    r = git(root, "checkout", "--", ".")
    if r.returncode != 0:
        return {"updated": False, "error": r.stderr.strip()}
    return {"updated": True, "from": None, "to": _commit_info(root, "HEAD"),
            "exe_updated": EXE_NAME in changed, "changed": len(changed)}


def apply_update(root: Path = ROOT, log: Log = print, run_post: bool = True) -> dict:
    """Kéo bản mới nếu an toàn. Không bao giờ ghi đè thay đổi của người dùng."""
    with _Lock(root) as lock:
        if not lock.ok:
            return {"updated": False, "skipped": "Đang có lượt cập nhật khác."}
        if not git_path():
            return {"updated": False, "skipped": status(root)["reason"]}
        if not (root / ".git").exists():
            res = _adopt_zip_install(root, log)
            if res.get("updated"):
                if run_post:
                    res["post"] = run_post_steps(root, None, log)
                else:
                    save_pending_post(root, None)
            return res
        log("Đang kiểm tra bản mới trên GitHub…")
        st = status(root, do_fetch=True)
        if not st["can_update"]:
            return {"updated": False, "skipped": st.get("reason"), "status": st}
        old = st["current"]["sha"]
        changed = _out(root, "diff", "--name-only", "HEAD", _remote_ref()).splitlines()
        exe_changed = EXE_NAME in changed
        moved = None
        if exe_changed:
            moved = move_running_exe(root)
            git(root, "checkout", "HEAD", "--", EXE_NAME)   # bản HEAD, không bị khoá
        log(f"Đang cập nhật {st['behind']} thay đổi…")
        r = git(root, "merge", "--ff-only", "--quiet", _remote_ref(), timeout=180)
        if r.returncode != 0:
            return {"updated": False, "error": (r.stderr or r.stdout).strip(),
                    "old_exe": str(moved) if moved else None}
        res = {"updated": True, "from": st["current"], "to": _commit_info(root, "HEAD"),
               "count": st["behind"], "notes": st["notes"], "exe_updated": exe_changed,
               "changed": len(changed)}
        if run_post:
            res["post"] = run_post_steps(root, old, log)
        else:
            save_pending_post(root, old)
        return res


def run_post_steps(root: Path, old_sha: str | None, log: Log) -> dict:
    """Chạy bước sau cập nhật bằng updater.py MỚI (code mới quyết định cần làm gì)."""
    cmd = [sys.executable, str(root / "updater.py"), "--post", old_sha or "-"]
    try:
        r = subprocess.run(cmd, cwd=str(root), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=1800,
                           creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "bước sau cập nhật quá 30 phút"}
    for line in r.stdout.splitlines():
        try:
            msg = json.loads(line).get("msg")
        except ValueError:
            msg = None
        if msg:
            log(msg)
    return {"ok": r.returncode == 0, "error": r.stderr.strip()[-800:] if r.returncode else None}


def is_mac_intel() -> bool:
    import platform
    return sys.platform == "darwin" and platform.machine() == "x86_64"


def pip_constraints() -> list[str]:
    """Mac chip Intel: PyTorch chỉ có tới 2.2.2 (build với numpy 1.x) → giữ numpy<2,
    nếu không pip sẽ nâng numpy lên 2.x và torch/Demucs hỏng."""
    return ["numpy<2"] if is_mac_intel() else []


# Mac chip Intel: nhiều thư viện đã NGỪNG phát hành bản dựng sẵn (wheel) cho Intel
# (scipy ≥1.18, numba ≥0.63, scikit-learn ≥1.10, torch ≥2.3, sphn ≥0.1.12…) → pip
# sẽ cố biên dịch từ mã nguồn và hỏng. --prefer-binary chọn bản MỚI NHẤT còn wheel.
# Demucs 4.1 đòi sphn ≥0.1.12 (không có cho Intel) → cài demucs --no-deps + sphn
# cũ (api.py chỉ `import sphn`; đọc file lỗi thì tự chuyển sang ffmpeg).
MAC_INTEL_PINS = ["numpy<2", "torch==2.2.2", "torchaudio==2.2.2"]
MAC_INTEL_DEMUCS = "demucs==4.1.0"
MAC_INTEL_DEMUCS_DEPS = ["einops", "huggingface-hub", "julius>=0.2.3", "lameenc>=1.2",
                         "pyyaml", "safetensors", "tqdm", "sphn<0.1.12"]
MAC_ARM_TORCH = ["torch==2.5.1", "torchaudio==2.5.1"]


def pip_install_steps(root: Path, python: str, quiet: bool = False) -> list[list[str]]:
    """Các lệnh pip để cài requirements.txt hợp với máy đang chạy."""
    base = [python, "-m", "pip", "install", "--disable-pip-version-check"]
    if quiet:
        base.append("-q")
    req = str(root / "requirements.txt")
    if is_mac_intel():
        lines = (root / "requirements.txt").read_text(encoding="utf-8").splitlines()
        keep = [ln for ln in lines
                if not ln.strip().lower().startswith(("demucs", "torch"))]
        import tempfile
        fd, tmp = tempfile.mkstemp(prefix="mm_req_intel_", suffix=".txt")
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(keep) + "\n")
        pb = base + ["--prefer-binary"]
        return [pb + MAC_INTEL_PINS,
                pb + ["-r", tmp] + MAC_INTEL_PINS + MAC_INTEL_DEMUCS_DEPS,
                base + ["--no-deps", MAC_INTEL_DEMUCS]]
    if sys.platform == "darwin":
        return [base + MAC_ARM_TORCH, base + ["-r", req]]
    return [base + ["-r", req]]


def install_deps(root: Path, python: str | None = None) -> int:
    """`updater.py --install-deps` (install_mac.command gọi): cài thư viện, in tiến độ."""
    python = python or sys.executable
    rc = 0
    for cmd in pip_install_steps(root, python):
        print("[cài] " + " ".join(c if " " not in c else f'"{c}"' for c in cmd[3:]),
              flush=True)
        r = subprocess.run(cmd, cwd=str(root))
        if r.returncode != 0:
            rc = r.returncode
            break
    return rc


def post_steps(root: Path, old_sha: str | None, log: Log) -> int:
    """Sau khi kéo code: cài thư viện mới nếu requirements.txt đổi."""
    if old_sha and old_sha != "-":
        changed = _out(root, "diff", "--name-only", old_sha, "HEAD").splitlines()
    else:
        changed = ["requirements.txt"]               # bản ZIP → cài lại cho chắc
    rc = 0
    if "requirements.txt" in changed:
        log("Cài thư viện mới (requirements.txt đổi) — có thể mất vài phút…")
        for cmd in pip_install_steps(root, sys.executable, quiet=True):
            r = subprocess.run(cmd, cwd=str(root), capture_output=True, text=True,
                               encoding="utf-8", errors="replace",
                               creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0)
            if r.returncode != 0:
                log("pip lỗi: " + (r.stderr or r.stdout).strip()[-300:])
                rc = 1
                break
        diff = _out(root, "diff", old_sha, "HEAD", "--", "requirements.txt") \
            if old_sha and old_sha != "-" else ""
        if "playwright" in diff.lower():
            log("Cập nhật trình duyệt Chromium cho Playwright…")
            subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"],
                           cwd=str(root), capture_output=True,
                           creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0)
    return rc


def _pending_path(root: Path) -> Path:
    return _data(root) / "_update_post_pending.json"


def save_pending_post(root: Path, old_sha: str | None) -> None:
    """Cập nhật lúc backend đang chạy → pip để lần mở sau (file .pyd đang bị khoá)."""
    p = _pending_path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        prev = json.loads(p.read_text(encoding="utf-8")).get("old")
    except (OSError, ValueError):
        prev = None
    p.write_text(json.dumps({"old": prev or old_sha or "-"}), encoding="utf-8")


def run_pending_post(root: Path, log: Log) -> dict | None:
    p = _pending_path(root)
    if not p.exists():
        return None
    try:
        old = json.loads(p.read_text(encoding="utf-8")).get("old")
    except (OSError, ValueError):
        old = "-"
    res = run_post_steps(root, old, log)
    if res.get("ok"):
        p.unlink(missing_ok=True)
    return res


# ── cập nhật tay (update.bat / update_mac.command) ──────────────────────────
def _windows_procs_under(root: Path) -> list[tuple[int, str]]:
    ps = ("$r = $env:MM_UPDATE_ROOT.TrimEnd('\\') + '\\'; "
          "Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and "
          "$_.ExecutablePath.StartsWith($r, [StringComparison]::OrdinalIgnoreCase) } | "
          "ForEach-Object { '{0}|{1}' -f $_.ProcessId, $_.Name }")
    env = {**os.environ, "MM_UPDATE_ROOT": str(root)}
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env=env, timeout=60, creationflags=CREATE_NO_WINDOW)
    out = []
    for line in r.stdout.splitlines():
        pid, _, name = line.strip().partition("|")
        if pid.isdigit():
            out.append((int(pid), name))
    return out


def _posix_procs_under(root: Path) -> list[tuple[int, str]]:
    """macOS/Linux: backend = «uvicorn backend.main:app» có thư mục làm việc = root."""
    r = subprocess.run(["ps", "-axo", "pid=,command="], capture_output=True, text=True,
                       timeout=30)
    out = []
    for line in r.stdout.splitlines():
        pid, _, cmd = line.strip().partition(" ")
        if not pid.isdigit() or "backend.main:app" not in cmd:
            continue
        cwd = subprocess.run(["lsof", "-a", "-d", "cwd", "-p", pid, "-Fn"],
                             capture_output=True, text=True, timeout=30).stdout
        if any(l[1:] == str(root) for l in cwd.splitlines() if l.startswith("n")):
            out.append((int(pid), "backend"))
    return out


def running_here(root: Path = ROOT) -> list[str]:
    """Tiến trình tool đang chạy TỪ CHÍNH thư mục này (exe / backend) — trừ bản thân
    lệnh cập nhật. Lỗi dò tìm → coi như không có (không chặn cập nhật)."""
    root = root.resolve()
    skip = {os.getpid(), os.getppid()}
    try:
        procs = _windows_procs_under(root) if os.name == "nt" else _posix_procs_under(root)
    except (OSError, subprocess.SubprocessError):
        return []
    return sorted({name for pid, name in procs if pid not in skip})


def manual_update(root: Path = ROOT, log: Log = print, poll: float = 2.0) -> int:
    """Cập nhật khi người dùng tự bấm update.bat: chờ đóng tool → kéo bản mới →
    cài thư viện nếu đổi → in kết quả. Trả 0 nếu đã là bản mới nhất sau khi chạy."""
    procs = running_here(root)
    if procs:
        log("Tool đang mở (" + ", ".join(procs) + "). Hãy ĐÓNG tool (cửa sổ tool / "
            "cửa sổ start.bat) — cập nhật sẽ tự bắt đầu ngay sau đó. Ctrl+C để huỷ.")
        while procs:
            time.sleep(poll)
            procs = running_here(root)
        log("Tool đã đóng — bắt đầu cập nhật.")
    cleanup_old_exes(root)
    try:
        run_pending_post(root, log)
    except Exception:                          # noqa: BLE001
        pass
    res = apply_update(root, log=log)
    ok = False
    if res.get("updated"):
        to = res.get("to") or {}
        log(f"✅ Đã cập nhật lên bản {to.get('short', '')} "
            f"({(to.get('date') or '')[:10]}): {to.get('subject', '')}")
        for note in (res.get("notes") or [])[:10]:
            log(f"   • {note}")
        post = res.get("post") or {}
        if post and not post.get("ok", True):
            log("⚠️ Cài thư viện mới chưa xong — chạy lại install.bat "
                "(hoặc bash install_mac.command trên Mac).")
        ok = True
    else:
        reason = res.get("skipped") or res.get("error") or "Không cập nhật."
        ok = "mới nhất" in reason
        log(("✅ " if ok else "⚠️ ") + reason)
        dirty = (res.get("status") or {}).get("dirty") or []
        if dirty:
            log("   Muốn lấy bản mới: sao lưu rồi hoàn tác các file đã sửa "
                "(git checkout -- <file>), sau đó chạy lại update.")
    cur = _commit_info(root, "HEAD") if (root / ".git").exists() else {}
    if cur:
        log(f"Bản đang dùng: {cur['short']} ({cur['date'][:10]}) — {cur['subject']}")
    return 0 if ok else 1


_TEXT = {"on": False}


def _emit(obj: dict) -> None:
    if not _TEXT["on"]:
        print(json.dumps(obj, ensure_ascii=False), flush=True)
        return
    if obj.get("msg"):
        print(f"[update] {obj['msg']}", flush=True)
    res = obj.get("result")
    if isinstance(res, dict):
        if res.get("updated"):
            print(f"[update] Đã cập nhật lên bản {(res.get('to') or {}).get('short', '')}.",
                  flush=True)
        else:
            print(f"[update] {res.get('skipped') or res.get('error') or 'Không cập nhật.'}",
                  flush=True)


def main(argv: list[str]) -> int:
    root = ROOT
    _TEXT["on"] = "--text" in argv
    if "--post" in argv:
        i = argv.index("--post")
        old = argv[i + 1] if i + 1 < len(argv) else None
        return post_steps(root, old, lambda m: _emit({"msg": m}))
    if "--install-deps" in argv:
        return install_deps(root)
    if "--status" in argv:
        _emit(status(root, do_fetch="--fetch" in argv))
        return 0
    if "--manual" in argv:
        try:
            return manual_update(root, log=lambda m: print(f"[update] {m}", flush=True))
        except KeyboardInterrupt:
            print("[update] Đã huỷ — chưa cập nhật gì.", flush=True)
            return 1
    if "--auto" in argv or "--apply" in argv:
        cleanup_old_exes(root)
        try:
            run_pending_post(root, lambda m: _emit({"msg": m}))
        except Exception:                      # noqa: BLE001
            pass
        if "--auto" in argv and not auto_enabled(root):
            _emit({"result": {"updated": False, "skipped": "Tự cập nhật đang tắt."}})
            return 0
        try:
            res = apply_update(root, log=lambda m: _emit({"msg": m}))
        except Exception as e:                 # noqa: BLE001 — không bao giờ chặn mở tool
            res = {"updated": False, "error": f"{type(e).__name__}: {e}"}
        _emit({"result": res})
        return 0
    print(__doc__)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main(sys.argv[1:]))
