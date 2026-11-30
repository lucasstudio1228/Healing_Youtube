"""Video tự quay → thumbnail (2026-11-30): ảnh nền = khung hình ĐẦU TIÊN của video
đầu (bỏ khung đen fade-in), ChatGPT web chỉ thêm chữ + khung ảnh, giữ ảnh thật.
ffmpeg thật trên video lavfi nhỏ; không mở trình duyệt, không gọi API."""
from __future__ import annotations

import json
import os
import subprocess
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image, ImageStat

from backend.video import config, service, thumbnail_ai


def _video(path: Path, color: str = "red", fade: bool = False, seconds: float = 3.0):
    vf = ["-vf", "fade=in:st=0:d=1"] if fade else []
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i",
                    f"color=c={color}:s=320x180:r=24:d={seconds}", *vf,
                    "-pix_fmt", "yuv420p", str(path)], capture_output=True, check=True)


def _luma(p: Path) -> float:
    with Image.open(p) as im:
        return ImageStat.Stat(im.convert("L")).mean[0]


def _hue(p: Path) -> tuple:
    with Image.open(p) as im:
        return tuple(int(c) for c in ImageStat.Stat(im.convert("RGB")).mean)


class OwnCoverTests(unittest.TestCase):
    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        p = patch.object(config, "MEDIA_ROOT", Path(d.name))
        p.start()
        self.addCleanup(p.stop)
        self.od = config.own_clips_dir(5, "Lake")
        self.od.mkdir(parents=True)
        self.img = config.images_dir(5, "Lake")

    def test_first_frame_used(self):
        _video(self.od / "a.mp4", "blue")
        out = service.ensure_cover_from_own(5, "Lake")
        self.assertEqual(Path(out), self.img / "0.png")
        r, g, b = _hue(self.img / "0.png")
        self.assertGreater(b, 150)
        with Image.open(self.img / "0.png") as im:
            self.assertEqual(im.size, (1920, 1080))
        self.assertTrue(service.is_own_cover(5, "Lake"))

    def test_black_fade_in_skipped(self):
        _video(self.od / "a.mp4", "white", fade=True)
        logs = []
        service.ensure_cover_from_own(5, "Lake", log=logs.append)
        self.assertGreater(_luma(self.img / "0.png"), 14)
        self.assertTrue(any("khung sáng" in m for m in logs), logs)

    def test_refresh_when_first_video_changes_and_backup_ai_cover(self):
        self.img.mkdir(parents=True)
        Image.new("RGB", (64, 36), "green").save(self.img / "0.png")    # ảnh AI cũ
        _video(self.od / "b.mp4", "red")
        service.ensure_cover_from_own(5, "Lake")
        self.assertTrue((self.img / "_before_own_0.png.bak").exists())
        self.assertGreater(_hue(self.img / "0.png")[0], 150)              # đỏ
        mtime = (self.img / "0.png").stat().st_mtime_ns
        service.ensure_cover_from_own(5, "Lake")                          # không đổi → giữ
        self.assertEqual((self.img / "0.png").stat().st_mtime_ns, mtime)
        _video(self.od / "a.mp4", "blue")                                 # video ⭐ mới
        service.ensure_cover_from_own(5, "Lake")
        self.assertGreater(_hue(self.img / "0.png")[2], 150)              # xanh

    def test_ai_overwrite_is_not_own_cover(self):
        _video(self.od / "a.mp4", "blue")
        service.ensure_cover_from_own(5, "Lake")
        time.sleep(0.02)
        Image.new("RGB", (64, 36), "green").save(self.img / "0.png")    # AI vẽ đè
        os.utime(self.img / "0.png")
        self.assertFalse(service.is_own_cover(5, "Lake"))
        service.ensure_cover_from_own(5, "Lake")                          # lấy lại khung thật
        self.assertTrue(service.is_own_cover(5, "Lake"))
        meta = json.loads((self.img / service.OWN_COVER_META).read_text())
        self.assertEqual(meta["v"], service.OWN_COVER_VERSION)

    def test_render_thumbnail_marks_own_footage(self):
        _video(self.od / "a.mp4", "blue")
        vs = {"source": "own", "fps": 60, "effects": config.normalize_video_effects({})}
        seen = {}

        def fake_gen(**kw):
            seen.update(kw)
            Path(kw["out"]).write_bytes(b"png")
        with patch.object(service, "project_video_settings", return_value=vs), \
                patch.object(service, "_title_look", return_value=({}, "Sub", {}, {})), \
                patch("backend.video.thumbnail_ai.load_settings",
                      return_value=thumbnail_ai.ThumbAISettings(engine="chatgpt")), \
                patch("backend.video.chatgpt_thumbnail.generate", side_effect=fake_gen):
            out = service.render_thumbnail(5, "Lake")
        self.assertTrue(Path(out).exists())
        self.assertTrue(seen["recipe"].get("own_footage"))
        self.assertEqual(Path(seen["cover"]), self.img / "0.png")
        # nguồn AI → không gắn own_footage dù sidecar còn
        seen.clear()
        vs_ai = {**vs, "source": "ai"}
        with patch.object(service, "project_video_settings", return_value=vs_ai), \
                patch.object(service, "_title_look", return_value=({}, "Sub", {}, {})), \
                patch("backend.video.thumbnail_ai.load_settings",
                      return_value=thumbnail_ai.ThumbAISettings(engine="chatgpt")), \
                patch("backend.video.chatgpt_thumbnail.generate", side_effect=fake_gen):
            service.render_thumbnail(5, "Lake")
        self.assertFalse(seen["recipe"].get("own_footage"))


class OwnPromptTests(unittest.TestCase):
    REC = {"own_footage": True, "layout": "right", "look": None}

    def test_prompt_keeps_real_photo_and_adds_frame(self):
        p = thumbnail_ai.build_prompt("Rainy Morning Piano", "Sleep", self.REC)
        self.assertIn("REAL photograph", p)
        self.assertIn("do NOT repaint", p)
        self.assertIn("PHOTO FRAME", p)
        self.assertIn("most demanding YouTube viewers", p)
        self.assertNotIn("hand-painted", p)
        self.assertNotIn("base artwork", p)
        self.assertTrue(p.isascii())

    def test_frames_vary_per_title_and_are_stable(self):
        keys = {thumbnail_ai.own_frame_key(f"Video {i}") for i in range(40)}
        self.assertGreaterEqual(len(keys), 4)
        self.assertEqual(thumbnail_ai.own_frame_key("Lake"), thumbnail_ai.own_frame_key("lake "))
        self.assertEqual(thumbnail_ai.own_frame_key("x", {"own_frame": "film_border"}),
                         "film_border")

    def test_cache_key_changes_only_for_own(self):
        with TemporaryDirectory() as d:
            cover = Path(d) / "0.png"
            cover.write_bytes(b"x")
            k_plain = thumbnail_ai.cache_key("T", "S", {}, "m", cover)
            k_plain2 = thumbnail_ai.cache_key("T", "S", {"own_footage": False}, "m", cover)
            k_own = thumbnail_ai.cache_key("T", "S", {"own_footage": True}, "m", cover)
        self.assertEqual(k_plain, k_plain2)
        self.assertNotEqual(k_plain, k_own)

    def test_normal_prompt_unchanged(self):
        p = thumbnail_ai.build_prompt("T", "S", {"layout": "left"})
        self.assertIn("base artwork", p)
        self.assertNotIn("PHOTO FRAME", p)


class PickFolderTests(unittest.TestCase):
    def test_dialog_returns_path_or_none(self):
        from backend.routers import settings as S

        class R:
            def __init__(self, out):
                self.stdout = out.encode("utf-8")
        with patch("subprocess.run", return_value=R("D:/Nhạc/Thiền")) as run:
            self.assertEqual(S.pick_folder_dialog("t"), str(Path("D:/Nhạc/Thiền")))
        self.assertIn("askdirectory", run.call_args.args[0][2])
        with patch("subprocess.run", return_value=R("")):
            self.assertIsNone(S.pick_folder_dialog("t"))


if __name__ == "__main__":
    unittest.main()
