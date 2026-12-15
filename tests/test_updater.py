"""Tự cập nhật từ GitHub (updater.py) — repo git tạm (remote bare cục bộ), không
mạng, không đụng repo thật."""
from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import updater

HAS_GIT = shutil.which("git") is not None


def _g(cwd: Path, *args: str) -> str:
    r = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
                       cwd=str(cwd), capture_output=True, text=True, check=True)
    return r.stdout.strip()


@unittest.skipUnless(HAS_GIT, "cần git")
class _RepoBase(unittest.TestCase):
    """Repo «GitHub» (bare) + máy phát triển + máy người dùng."""

    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.tmp = Path(d.name)
        self.remote = self.tmp / "remote.git"
        _g(self.tmp, "init", "--bare", "-b", "main", str(self.remote))
        # «máy phát triển» đẩy bản đầu
        self.dev = self.tmp / "dev"
        _g(self.tmp, "clone", "-q", str(self.remote), str(self.dev))
        _g(self.dev, "checkout", "-q", "-b", "main")
        (self.dev / ".gitignore").write_text("data/\n")
        (self.dev / "app.py").write_text("v = 1\n")
        (self.dev / "requirements.txt").write_text("fastapi\n")
        (self.dev / updater.EXE_NAME).write_bytes(b"exe-v1")
        self._commit_push("v1")
        # «máy người dùng»
        self.user = self.tmp / "user"
        _g(self.tmp, "clone", "-q", str(self.remote), str(self.user))
        p = patch.object(updater, "run_post_steps", return_value={"ok": True})
        self.post = p.start()
        self.addCleanup(p.stop)
        self.logs: list[str] = []

    def _commit_push(self, msg: str):
        _g(self.dev, "add", "-A")
        _g(self.dev, "commit", "-q", "-m", msg)
        _g(self.dev, "push", "-q", "origin", "main")


@unittest.skipUnless(HAS_GIT, "cần git")
class UpdaterTests(_RepoBase):
    def test_up_to_date(self):
        st = updater.status(self.user, do_fetch=True)
        self.assertEqual(st["mode"], "git")
        self.assertFalse(st["can_update"])
        self.assertEqual(st["behind"], 0)
        self.assertIn("mới nhất", st["reason"])

    def test_fast_forward_update(self):
        (self.dev / "app.py").write_text("v = 2\n")
        self._commit_push("Feature two")
        st = updater.status(self.user, do_fetch=True)
        self.assertTrue(st["can_update"], st)
        self.assertEqual(st["behind"], 1)
        self.assertEqual(st["notes"], ["Feature two"])
        res = updater.apply_update(self.user, log=self.logs.append)
        self.assertTrue(res["updated"], res)
        self.assertFalse(res["exe_updated"])
        self.assertEqual((self.user / "app.py").read_text(), "v = 2\n")
        self.post.assert_called_once()
        self.assertEqual(self.post.call_args.args[1], st["current"]["sha"])

    def test_local_edit_blocks_update_and_is_kept(self):
        (self.dev / "app.py").write_text("v = 2\n")
        self._commit_push("v2")
        (self.user / "app.py").write_text("v = 'mine'\n")
        res = updater.apply_update(self.user, log=self.logs.append)
        self.assertFalse(res["updated"])
        self.assertIn("sửa tay", res["skipped"])
        self.assertEqual((self.user / "app.py").read_text(), "v = 'mine'\n")

    def test_untracked_and_ignored_data_untouched(self):
        (self.user / "data").mkdir()
        (self.user / "data" / "app.db").write_bytes(b"db")
        (self.user / "notes.txt").write_text("x")
        (self.dev / "app.py").write_text("v = 2\n")
        self._commit_push("v2")
        res = updater.apply_update(self.user, log=self.logs.append)
        self.assertTrue(res["updated"], res)
        self.assertEqual((self.user / "data" / "app.db").read_bytes(), b"db")
        self.assertTrue((self.user / "notes.txt").exists())

    def test_dev_branch_skipped(self):
        _g(self.user, "checkout", "-q", "-b", "video-flow")
        (self.dev / "app.py").write_text("v = 2\n")
        self._commit_push("v2")
        res = updater.apply_update(self.user, log=self.logs.append)
        self.assertFalse(res["updated"])
        self.assertIn("video-flow", res["skipped"])

    def test_local_commit_skipped(self):
        (self.user / "x.py").write_text("1")
        _g(self.user, "add", "x.py")
        _g(self.user, "commit", "-q", "-m", "mine")
        (self.dev / "app.py").write_text("v = 2\n")
        self._commit_push("v2")
        st = updater.status(self.user, do_fetch=True)
        self.assertFalse(st["can_update"])
        self.assertEqual(st["ahead"], 1)

    def test_exe_update_moves_running_exe(self):
        (self.dev / updater.EXE_NAME).write_bytes(b"exe-v2")
        self._commit_push("new exe")
        # exe cục bộ tự build (khác HEAD) → không chặn cập nhật
        (self.user / updater.EXE_NAME).write_bytes(b"exe-local-build")
        self.assertEqual(updater.status(self.user)["dirty"], [])
        res = updater.apply_update(self.user, log=self.logs.append)
        self.assertTrue(res["updated"], res)
        self.assertTrue(res["exe_updated"])
        self.assertEqual((self.user / updater.EXE_NAME).read_bytes(), b"exe-v2")
        old = list((self.user / "data" / "_old_exe").glob("*.exe"))
        self.assertEqual([p.read_bytes() for p in old], [b"exe-local-build"])
        self.assertEqual(updater.cleanup_old_exes(self.user), 1)

    def test_offline_fetch_error(self):
        _g(self.user, "remote", "set-url", "origin", str(self.tmp / "missing.git"))
        st = updater.status(self.user, do_fetch=True)
        self.assertFalse(st["can_update"])
        self.assertTrue(st["fetch_error"])

    def test_no_post_writes_pending_then_runs_once(self):
        (self.dev / "requirements.txt").write_text("fastapi\nnew-lib\n")
        self._commit_push("deps")
        res = updater.apply_update(self.user, log=self.logs.append, run_post=False)
        self.assertTrue(res["updated"])
        self.post.assert_not_called()
        pending = self.user / "data" / "_update_post_pending.json"
        self.assertEqual(json.loads(pending.read_text())["old"], res["from"]["sha"])
        self.assertEqual(updater.run_pending_post(self.user, self.logs.append), {"ok": True})
        self.assertFalse(pending.exists())
        self.assertIsNone(updater.run_pending_post(self.user, self.logs.append))

    def test_zip_install_adopted(self):
        (self.dev / "app.py").write_text("v = 3\n")
        self._commit_push("v3")
        z = self.tmp / "zipuser"
        z.mkdir()
        (z / "app.py").write_text("v = 1\n")              # bản ZIP cũ
        (z / "data").mkdir()
        (z / "data" / "app.db").write_bytes(b"db")
        with patch.object(updater, "REPO_URL", str(self.remote)):
            self.assertEqual(updater.status(z)["mode"], "zip")
            res = updater.apply_update(z, log=self.logs.append)
        self.assertTrue(res["updated"], res)
        self.assertEqual((z / "app.py").read_text(), "v = 3\n")
        self.assertEqual((z / "data" / "app.db").read_bytes(), b"db")
        self.assertEqual(updater.status(z)["branch"], "main")
        self.post.assert_called_once()

    def test_settings_toggle_and_env(self):
        self.assertTrue(updater.auto_enabled(self.user))
        updater.save_settings(self.user, auto=False)
        self.assertFalse(updater.auto_enabled(self.user))
        updater.save_settings(self.user, auto=True)
        with patch.dict("os.environ", {"MM_NO_AUTO_UPDATE": "1"}):
            self.assertFalse(updater.auto_enabled(self.user))

    def test_lock_prevents_parallel_update(self):
        (self.user / "data").mkdir(exist_ok=True)
        (self.user / "data" / "_update.lock").write_text("123")
        res = updater.apply_update(self.user, log=self.logs.append)
        self.assertFalse(res["updated"])
        self.assertIn("khác", res["skipped"])


@unittest.skipUnless(HAS_GIT, "cần git")
class ManualUpdateTests(_RepoBase):
    """update.bat / update_mac.command → updater.py --manual."""

    def _manual(self, running=None):
        seq = list(running or [[]])
        def fake(_root):
            return seq.pop(0) if len(seq) > 1 else seq[0]
        with patch.object(updater, "running_here", side_effect=fake):
            return updater.manual_update(self.user, log=self.logs.append, poll=0)

    def test_manual_updates_and_reports_version(self):
        (self.dev / "app.py").write_text("v = 3\n")
        self._commit_push("Manual three")
        self.assertEqual(self._manual(), 0)
        self.assertEqual((self.user / "app.py").read_text(), "v = 3\n")
        text = "\n".join(self.logs)
        self.assertIn("Đã cập nhật lên bản", text)
        self.assertIn("Manual three", text)
        self.assertIn("Bản đang dùng", text)

    def test_manual_waits_until_tool_closed(self):
        (self.dev / "app.py").write_text("v = 4\n")
        self._commit_push("Four")
        rc = self._manual(running=[["MashupMusicTool.exe"], ["python.exe"], []])
        self.assertEqual(rc, 0)
        self.assertIn("ĐÓNG tool", self.logs[0])
        self.assertTrue(any("đã đóng" in l for l in self.logs))
        self.assertEqual((self.user / "app.py").read_text(), "v = 4\n")

    def test_manual_up_to_date_is_success(self):
        self.assertEqual(self._manual(), 0)
        self.assertTrue(any("mới nhất" in l for l in self.logs))

    def test_manual_local_edit_kept_and_explained(self):
        (self.dev / "app.py").write_text("v = 5\n")
        self._commit_push("Five")
        (self.user / "app.py").write_text("v = mine\n")
        self.assertEqual(self._manual(), 1)
        self.assertEqual((self.user / "app.py").read_text(), "v = mine\n")
        self.assertTrue(any("git checkout" in l for l in self.logs))

    def test_running_here_ignores_detection_errors(self):
        with patch.object(updater, "_windows_procs_under", side_effect=OSError("x")), \
             patch.object(updater, "_posix_procs_under", side_effect=OSError("x")):
            self.assertEqual(updater.running_here(self.user), [])

    def test_running_here_skips_own_process(self):
        import os
        fake = [(os.getpid(), "python.exe"), (999999, "MashupMusicTool.exe")]
        with patch.object(updater, "_windows_procs_under", return_value=fake), \
             patch.object(updater, "_posix_procs_under", return_value=fake):
            self.assertEqual(updater.running_here(self.user), ["MashupMusicTool.exe"])


class AppUpdateRouterTests(unittest.TestCase):
    def test_update_refused_while_tasks_run(self):
        from fastapi import HTTPException
        from backend.routers import app_update
        with patch("backend.routers.tasks.active_tasks", return_value={"tasks": [{"label": "x"}]}), \
                patch.object(updater, "apply_update") as ap:
            with self.assertRaises(HTTPException) as cm:
                app_update.update_now(db=None)
        self.assertEqual(cm.exception.status_code, 409)
        ap.assert_not_called()

    def test_update_runs_without_post(self):
        from backend.routers import app_update
        with patch("backend.routers.tasks.active_tasks", return_value={"tasks": []}), \
                patch.object(updater, "apply_update",
                             return_value={"updated": True, "to": {"short": "abc"}}) as ap:
            res = app_update.update_now(db=None)
        self.assertTrue(res["restart_required"])
        self.assertFalse(ap.call_args.kwargs["run_post"])

    def test_version_reads_status(self):
        from backend.routers import app_update
        with patch.object(updater, "status", return_value={"mode": "git"}) as st:
            self.assertEqual(app_update.version(fetch=False), {"mode": "git"})
        self.assertFalse(st.call_args.kwargs["do_fetch"])


if __name__ == "__main__":
    unittest.main()
