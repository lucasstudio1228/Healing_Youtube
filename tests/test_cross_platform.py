"""Hỗ trợ đa nền tảng: Windows giữ nguyên, macOS (Apple Silicon/Intel) có nhánh riêng."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import updater  # noqa: E402
from backend import platform_utils as pu  # noqa: E402
from backend.video import font_paths  # noqa: E402
from backend.video import instrument_qc as iq  # noqa: E402


class PlatformUtilsTests(unittest.TestCase):
    def test_venv_python_per_os(self):
        with mock.patch.object(pu, "IS_WIN", True):
            self.assertEqual(pu.venv_python(Path("/r")).parts[-3:],
                             (".venv", "Scripts", "python.exe"))
        with mock.patch.object(pu, "IS_WIN", False):
            self.assertEqual(pu.venv_python(Path("/r")).parts[-3:], (".venv", "bin", "python"))

    def test_mac_open_and_reveal_use_open(self):
        with mock.patch.object(pu, "IS_WIN", False), mock.patch.object(pu, "IS_MAC", True), \
                mock.patch.object(pu.subprocess, "Popen") as pop:
            pu.open_with_default_app(Path("/x/final.mp4"))
            pu.reveal_in_file_manager(Path("/x/final.mp4"))
        self.assertEqual(pop.call_args_list[0].args[0][0], "open")
        self.assertEqual(pop.call_args_list[1].args[0][:2], ["open", "-R"])

    def test_os_label_mac_chip(self):
        with mock.patch.object(pu, "IS_WIN", False), mock.patch.object(pu, "IS_MAC", True):
            with mock.patch.object(pu.platform, "machine", return_value="arm64"):
                self.assertEqual(pu.os_label(), "macOS (Apple Silicon)")
            with mock.patch.object(pu.platform, "machine", return_value="x86_64"):
                self.assertEqual(pu.os_label(), "macOS (Intel)")


class FontPathTests(unittest.TestCase):
    def test_windows_untouched(self):
        with mock.patch.object(font_paths.sys, "platform", "win32"):
            self.assertEqual(font_paths.resolve("C:/Windows/Fonts/arialbd.ttf"),
                             "C:/Windows/Fonts/arialbd.ttf")

    def test_mac_maps_to_equivalent(self):
        idx = {"arial bold.ttf": "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
               "papyrus.ttc": "/System/Library/Fonts/Supplemental/Papyrus.ttc"}
        with mock.patch.object(font_paths.sys, "platform", "darwin"), \
                mock.patch.object(font_paths, "_font_index", return_value=idx),                 mock.patch.object(font_paths.Path, "exists", return_value=False):
            self.assertEqual(font_paths.resolve("C:/Windows/Fonts/arialbd.ttf"),
                             idx["arial bold.ttf"])
            self.assertEqual(font_paths.resolve("C:/Windows/Fonts/papyrus.ttf"),
                             idx["papyrus.ttc"])
            # Không có bản tương đương → giữ nguyên (code gọi tự bỏ qua file không có)
            self.assertEqual(font_paths.resolve("C:/Windows/Fonts/zzz.ttf"),
                             "C:/Windows/Fonts/zzz.ttf")
            self.assertEqual(
                font_paths.resolve_all(["C:/Windows/Fonts/arialbd.ttf",
                                        "C:/Windows/Fonts/segoeuib.ttf"]),
                [idx["arial bold.ttf"]])


class UpdaterPlatformTests(unittest.TestCase):
    def test_pip_constraints_intel_mac_only(self):
        cases = {("darwin", "x86_64"): ["numpy<2"], ("darwin", "arm64"): [],
                 ("win32", "AMD64"): []}
        for (plat, mach), want in cases.items():
            with mock.patch.object(updater.sys, "platform", plat), \
                    mock.patch("platform.machine", return_value=mach):
                self.assertEqual(updater.pip_constraints(), want, (plat, mach))

    def _steps(self, plat, mach):
        with mock.patch.object(updater.sys, "platform", plat), \
                mock.patch("platform.machine", return_value=mach):
            return updater.pip_install_steps(ROOT, "py", quiet=True)

    def test_pip_steps_intel_mac_wheels_only_and_demucs_no_deps(self):
        steps = self._steps("darwin", "x86_64")
        self.assertEqual(len(steps), 3)
        torch_step, req_step, demucs_step = steps
        for st in (torch_step, req_step):
            self.assertIn("--prefer-binary", st)
            for pin in ("numpy<2", "torch==2.2.2", "torchaudio==2.2.2"):
                self.assertIn(pin, st)
        self.assertIn("-q", req_step)
        self.assertIn("sphn<0.1.12", req_step)
        tmp = Path(req_step[req_step.index("-r") + 1])
        try:
            lines = [ln.strip().lower() for ln in tmp.read_text(encoding="utf-8").splitlines()]
            self.assertFalse([ln for ln in lines if ln.startswith(("demucs", "torch"))])
            self.assertIn("librosa>=0.10.0", lines)
        finally:
            tmp.unlink()
        self.assertEqual(demucs_step[-2:], ["--no-deps", "demucs==4.1.0"])

    def test_pip_steps_apple_silicon_and_windows(self):
        arm = self._steps("darwin", "arm64")
        self.assertEqual(len(arm), 2)
        self.assertIn("torch==2.5.1", arm[0])
        self.assertEqual(arm[1][-2:], ["-r", str(ROOT / "requirements.txt")])
        win = self._steps("win32", "AMD64")
        self.assertEqual(len(win), 1)
        self.assertNotIn("--prefer-binary", win[0])
        self.assertEqual(win[0][-2:], ["-r", str(ROOT / "requirements.txt")])

    def test_migrate_origin_from_legacy_repo(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            subprocess.run(["git", "-C", str(root), "remote", "add", "origin",
                            updater.LEGACY_REPO_URLS[0]], check=True)
            self.assertTrue(updater.migrate_origin(root))
            url = subprocess.run(["git", "-C", str(root), "remote", "get-url", "origin"],
                                 capture_output=True, text=True).stdout.strip()
            self.assertEqual(url, updater.REPO_URL)
            self.assertFalse(updater.migrate_origin(root))     # đã đúng → không đổi

    def test_migrate_origin_keeps_other_remote(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            subprocess.run(["git", "-C", str(root), "remote", "add", "origin",
                            "https://example.com/fork.git"], check=True)
            self.assertFalse(updater.migrate_origin(root))


class PannsWeightsTests(unittest.TestCase):
    def test_downloads_missing_files_with_requests_not_wget(self):
        with tempfile.TemporaryDirectory() as d:
            ck, lb = Path(d) / "ck.pth", Path(d) / "labels.csv"
            with mock.patch.object(iq, "CHECKPOINT", ck), mock.patch.object(iq, "LABELS_CSV", lb), \
                    mock.patch.object(iq, "_download") as dl:
                iq.ensure_weights()
            self.assertEqual([c.args[1] for c in dl.call_args_list], [lb, ck])

    def test_present_files_not_downloaded(self):
        with tempfile.TemporaryDirectory() as d:
            ck, lb = Path(d) / "ck.pth", Path(d) / "labels.csv"
            lb.write_text("x" * 2000)
            with open(ck, "wb") as f:
                f.truncate(int(iq._CKPT_MIN_BYTES) + 1)
            with mock.patch.object(iq, "CHECKPOINT", ck), mock.patch.object(iq, "LABELS_CSV", lb), \
                    mock.patch.object(iq, "_download") as dl:
                iq.ensure_weights()
            dl.assert_not_called()

    def test_download_error_is_swallowed(self):
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.object(iq, "CHECKPOINT", Path(d) / "ck"), \
                    mock.patch.object(iq, "LABELS_CSV", Path(d) / "lb"), \
                    mock.patch.object(iq, "_download", side_effect=OSError("offline")):
                iq.ensure_weights()      # không ném lỗi; _model() báo thiếu file rõ ràng


class ScriptsTests(unittest.TestCase):
    def test_mac_scripts_exist_with_lf(self):
        for name in ("install_mac.command", "start_mac.command", "update_mac.command"):
            data = (ROOT / name).read_bytes()
            self.assertTrue(data.startswith(b"#!/bin/bash"), name)
            self.assertNotIn(b"\r\n", data, name)
        inst = (ROOT / "install_mac.command").read_text(encoding="utf-8")
        self.assertIn("updater.py --install-deps", inst)   # torch theo chip: updater.py
        self.assertIn("xcode-select", inst)                # git không cần Homebrew
        self.assertIn("uv python install 3.11", inst)      # Python không cần Homebrew
        self.assertIn("evermeet.cx/ffmpeg/info/", inst)    # ffmpeg Intel không cần Homebrew
        self.assertNotIn("brew install python", inst)
        for name in ("start_mac.command", "update_mac.command"):
            self.assertIn("tools/ffmpeg", (ROOT / name).read_text(encoding="utf-8"), name)

    def test_bash_syntax(self):
        import shutil
        bash = shutil.which("bash")
        if not bash:
            self.skipTest("không có bash")
        for name in ("install_mac.command", "start_mac.command", "update_mac.command"):
            r = subprocess.run([bash, "-n", str(ROOT / name)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
