"""
Slow motion RIFE (0.7x · 120fps) + video tự quay + hiệu ứng video final (2026-11-29).

Không gọi GPU/RIFE thật: RIFE được thay bằng hàm giả sinh đúng n khung (chép
khung gần nhất) để kiểm tra trọn đường ống ffmpeg (tách khung → nội suy → encode
→ nối đoạn). Không đụng DB thật / backend thật.
"""
from __future__ import annotations

import json
import math
import shutil
import subprocess
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from backend.video import config, rife_slowmo
from backend.video import assembler


def _clip(path: Path, seconds: float = 2.0, fps: int = 24, size: str = "160x90") -> str:
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i",
                    f"testsrc2=s={size}:r={fps}:d={seconds}",
                    "-pix_fmt", "yuv420p", str(path)], capture_output=True, check=True)
    return str(path)


def _probe(path) -> tuple[str, int]:
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets",
                        "-show_entries", "stream=r_frame_rate,nb_read_packets",
                        "-of", "json", str(path)], capture_output=True, text=True, check=True)
    st = json.loads(r.stdout)["streams"][0]
    return st["r_frame_rate"], int(st["nb_read_packets"])


class ChunkPlanTests(unittest.TestCase):
    def _positions(self, n_src, ratio):
        out = []
        for pl in rife_slowmo.plan_chunks(n_src, ratio):
            step = Fraction(pl["feed"], pl["n"])
            self.assertEqual(pl["start"] % ratio.denominator, 0)
            self.assertEqual(Fraction(pl["n"]), pl["feed"] * ratio)   # n nguyên, bước đúng 1/r
            out += [pl["start"] + i * step for i in range(pl["keep"])]
            self.assertLessEqual(out[-1], pl["start"] + pl["real"] - 1)  # không vượt khung thật
        return out

    def test_uniform_time_step_across_chunks(self):
        for src_fps, n_src in ((Fraction(24), 192), (Fraction(30000, 1001), 600),
                               (Fraction(60), 481), (Fraction(25), 97)):
            with self.subTest(fps=src_fps, n=n_src):
                ratio = rife_slowmo.frame_ratio(src_fps, 120, 0.7)
                pos = self._positions(n_src, ratio)
                steps = {b - a for a, b in zip(pos, pos[1:])}
                self.assertEqual(steps, {1 / ratio})                 # đều tuyệt đối → không khựng
                self.assertEqual(pos[0], 0)
                self.assertGreater(pos[-1], n_src - 1 - 1 / ratio)   # phủ tới khung cuối

    def test_ratio_24fps_07x_120(self):
        self.assertEqual(rife_slowmo.frame_ratio(Fraction(24), 120, 0.7), Fraction(50, 7))
        self.assertEqual(rife_slowmo.frame_ratio(Fraction(24), 60, 0.7), Fraction(25, 7))


def _fake_rife_run(real_run):
    """Thay lệnh RIFE bằng bản giả: n khung ra = chép khung nguồn floor(i·M/n)."""
    def run(cmd, cancel_check, what):
        if cmd and cmd[0] == str(config.RIFE_EXE):
            fin, fout, n = Path(cmd[cmd.index("-i") + 1]), Path(cmd[cmd.index("-o") + 1]), \
                int(cmd[cmd.index("-n") + 1])
            src = sorted(fin.glob("*.png"))
            for i in range(n):
                shutil.copyfile(src[min(len(src) - 1, i * len(src) // n)],
                                fout / f"{i + 1:08d}.png")
            return None
        return real_run(cmd, cancel_check, what)
    return run


class RifePipelineTests(unittest.TestCase):
    def test_slowmo_clip_frame_count_and_fps(self):
        with TemporaryDirectory() as d:
            d = Path(d)
            src = Path(_clip(d / "a.mp4", seconds=2.0, fps=24))
            dst = d / "a_slow.mp4"
            with patch.object(rife_slowmo, "available", return_value=True), \
                    patch.object(rife_slowmo, "CHUNK_SOURCE_FRAMES", 14), \
                    patch.object(rife_slowmo, "_run", _fake_rife_run(rife_slowmo._run)):
                info = rife_slowmo.slowmo_clip(src, dst, 0.7, 120, 160, 90,
                                               work_dir=d / "work")
            self.assertGreater(info["chunks"], 1)              # thật sự chia nhiều đoạn
            fr, n = _probe(dst)
            self.assertEqual(fr, "120/1")
            # 48 khung 24fps ở 0.7x → 47 khoảng · 50/7 + 1 = 336 khung (2.8s ≈ 2/0.7)
            self.assertEqual(n, math.floor(47 * Fraction(50, 7)) + 1)
            self.assertFalse((d / "work").exists())            # dọn khung tạm

    def test_slowmo_clips_rife_uses_engine_cache_and_falls_back(self):
        with TemporaryDirectory() as d:
            d = Path(d)
            a = _clip(d / "a.mp4", seconds=1.0, fps=12)
            calls = []

            def fake_slow(src, dst, *args, **kw):
                calls.append(Path(src).name)
                raise rife_slowmo.RifeError("no vulkan")
            with patch.object(rife_slowmo, "available", return_value=True), \
                    patch.object(rife_slowmo, "slowmo_clip", side_effect=fake_slow):
                out = assembler.slowmo_clips([a, a], 0.7, d / "cache", fps=24,
                                             width=160, height=90, engine="rife")
            self.assertEqual(calls, ["a.mp4"])                 # trùng lặp xử lý 1 lần
            self.assertEqual(out[0], out[1])
            self.assertTrue(Path(out[0]).exists())             # mci dự phòng đã làm
            self.assertNotIn("_rife", Path(out[0]).name)

    def test_missing_rife_goes_to_mci(self):
        with TemporaryDirectory() as d:
            d = Path(d)
            a = _clip(d / "a.mp4", seconds=1.0, fps=12)
            msgs = []
            with patch.object(rife_slowmo, "available", return_value=False):
                out = assembler.slowmo_clips([a], 0.7, d / "cache", fps=24, width=160,
                                             height=90, engine="rife", progress=msgs.append)
            self.assertTrue(Path(out[0]).exists())
            self.assertTrue(any("mci" in m for m in msgs))

    def test_cache_name_has_engine_and_fps(self):
        p = assembler._slowmo_target(Path("x/clip_01.mp4"), Path("c"), 0.7, 120, 1920, 1080,
                                     "rife")
        self.assertTrue(p.name.endswith("_s0.700_f120_1920x1080_rife.mp4"))


class EffectsTests(unittest.TestCase):
    def test_defaults_keep_channel_look(self):
        fin = {"grade": "eq=gamma=1.02", "transition": "softfade", "blend_seconds": 4.6,
               "slow_speed": 0.7}
        out = config.apply_video_effects(fin, {})
        self.assertEqual((out["grade"], out["transition"], out["blend_seconds"],
                          out["slow_speed"]), ("eq=gamma=1.02", "softfade", 4.6, 0.7))
        self.assertTrue(out["shuffle"])

    def test_user_effects_override(self):
        fin = {"grade": "eq=gamma=1.02", "transition": "softfade", "blend_seconds": 4.6,
               "slow_speed": 0.7}
        out = config.apply_video_effects(fin, {
            "grade": "none", "transition": "fadeblack", "blend_seconds": 8,
            "vignette": True, "grain": True, "letterbox": True, "slowmo": False,
            "shuffle": False})
        self.assertNotIn("gamma", out["grade"])
        for frag in ("vignette", "noise", "drawbox"):
            self.assertIn(frag, out["grade"])
        self.assertEqual((out["transition"], out["blend_seconds"], out["slow_speed"],
                          out["shuffle"]), ("fadeblack", 8.0, 1.0, False))

    def test_normalize_rejects_garbage(self):
        fx = config.normalize_video_effects('{"grade": "rm -rf", "blend_seconds": 99, '
                                            '"transition": "x", "evil": 1}')
        self.assertEqual(fx, config.DEFAULT_VIDEO_EFFECTS)
        self.assertEqual(config.normalize_video_effects("not json"),
                         config.DEFAULT_VIDEO_EFFECTS)
        self.assertEqual(config.normalize_video_fps("60"), 60)
        # Mặc định 2026-12-02 = «Không can thiệp» (-1); «Tự động» (0): 120 khi
        # slow motion RIFE, còn lại 60; 60/120 người dùng chọn thì giữ nguyên.
        self.assertEqual(config.normalize_video_fps(30), config.VIDEO_FPS_KEEP)
        self.assertEqual(config.normalize_video_fps(None), config.VIDEO_FPS_KEEP)
        self.assertEqual(config.normalize_video_fps("-1"), config.VIDEO_FPS_KEEP)
        self.assertEqual(config.normalize_video_fps(0), config.VIDEO_FPS_AUTO)
        self.assertEqual(config.DEFAULT_VIDEO_FPS, config.VIDEO_FPS_KEEP)
        with self.assertRaises(ValueError):
            config.resolve_video_fps(config.VIDEO_FPS_KEEP)
        self.assertEqual(config.source_video_fps(["không-có.mp4"]), 30)
        self.assertEqual(config.resolve_video_fps(0, slowmo=True, rife_ok=True), 120)
        self.assertEqual(config.resolve_video_fps(0, slowmo=True, rife_ok=False), 60)
        self.assertEqual(config.resolve_video_fps(0, slowmo=False, rife_ok=True), 60)
        self.assertEqual(config.resolve_video_fps(120, slowmo=False, rife_ok=False), 120)
        self.assertEqual(config.resolve_video_fps(60, slowmo=True, rife_ok=True), 60)
        self.assertEqual(config.normalize_video_source("OWN"), "own")
        self.assertEqual(config.normalize_video_source("x"), "ai")

    def test_effect_filters_run_in_ffmpeg(self):
        """Mọi grade + hiệu ứng phải là filter ffmpeg hợp lệ trong chuỗi norm."""
        with TemporaryDirectory() as d:
            src = _clip(Path(d) / "a.mp4", seconds=0.5, fps=12)
            for grade in config.VIDEO_GRADES:
                fx = {"grade": grade, "vignette": True, "grain": True, "letterbox": True}
                g = config.apply_video_effects({"grade": "eq=gamma=1.0"}, fx)["grade"]
                with self.subTest(grade):
                    r = subprocess.run(["ffmpeg", "-v", "error", "-i", src, "-filter_complex",
                                        f"[0:v]{g},format=yuv420p[o]", "-map", "[o]",
                                        "-f", "null", "-"], capture_output=True, text=True)
                    self.assertEqual(r.returncode, 0, r.stderr[-300:])


class OwnFootageAssembleTests(unittest.TestCase):
    def _run(self, source, effects=None, own_names=("b.mp4", "a.mov"), ai=True):
        from backend.video import service
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        with patch.object(config, "MEDIA_ROOT", Path(d.name)):
            if ai:
                cd = config.clips_dir(4, "Cafe")
                cd.mkdir(parents=True)
                for i in range(config.PARAMS.total_clips):
                    (cd / f"clip_{i:02d}.mp4").write_bytes(b"v")
            od = config.own_clips_dir(4, "Cafe")
            od.mkdir(parents=True)
            for n in own_names:
                (od / n).write_bytes(b"v")
            (od / "note.txt").write_text("x")
            thumb = config.final_dir(4, "Cafe") / "thumbnail.png"
            thumb.parent.mkdir(parents=True)
            thumb.write_bytes(b"png")
            vs = {"source": source, "fps": 60,
                  "effects": config.normalize_video_effects(effects or {})}
            finish = {"transition": "softfade", "blend_seconds": 4.6, "slow_speed": 0.7,
                      "grade": ""}
            with patch.object(service, "project_video_settings", return_value=vs), \
                    patch.object(service, "_project_intro_mode", return_value="thumbnail"), \
                    patch.object(service, "_title_look",
                                 return_value=({}, "3 Hours", finish, None)), \
                    patch.object(service, "probe_duration", return_value=600.0), \
                    patch.object(service, "ensure_cover_from_own") as cover, \
                    patch.object(service, "render_thumbnail", return_value=str(thumb)), \
                    patch.object(service, "assemble_video_blend",
                                 return_value={"ok": 1}) as asm:
                service.step_assemble(4, lambda m, p: None, audio_path="a.m4a",
                                      project_name="Cafe", seed=1)
        names = [Path(x).name for x in asm.call_args.args[0]]
        return names, asm.call_args.kwargs, cover

    def test_own_only_loops_all_own_videos(self):
        names, kw, cover = self._run("own", ai=False)
        self.assertEqual(names[0], "a.mov")                    # video đầu (theo tên)
        self.assertEqual(sorted(names[1:]), ["a.mov", "b.mp4"])
        self.assertEqual(kw["fps"], 60)
        self.assertEqual(kw["slowmo_engine"], "rife")
        cover.assert_called_once()

    def test_mixed_adds_own_to_ai_cycle(self):
        names, _, cover = self._run("mixed")
        self.assertEqual(names[0], "clip_00.mp4")
        self.assertEqual(len(names), config.PARAMS.total_clips + 2)
        self.assertIn("a.mov", names)
        self.assertNotIn("note.txt", names)
        cover.assert_not_called()

    def test_ai_ignores_own_and_effects_apply(self):
        names, kw, _ = self._run("ai", {"slowmo": False, "shuffle": False,
                                         "transition": "dissolve"})
        self.assertNotIn("a.mov", names)
        self.assertEqual(names, [f"clip_{i:02d}.mp4" for i in range(config.PARAMS.total_clips)])
        self.assertEqual((kw["slow_speed"], kw["transition"]), (1.0, "dissolve"))

    def test_own_without_videos_raises(self):
        with self.assertRaises(RuntimeError):
            self._run("own", own_names=(), ai=False)

    def test_old_project_with_20_clips_uses_all(self):
        from backend.video import service
        with TemporaryDirectory() as d, patch.object(config, "MEDIA_ROOT", Path(d)):
            cd = config.clips_dir(5, "Old")
            cd.mkdir(parents=True)
            for i in range(20):
                (cd / f"clip_{i:02d}.mp4").write_bytes(b"v")
            (cd / "clip_22.mp4").write_bytes(b"v")              # lỗ hổng → không lấy
            self.assertEqual(len(service.ai_clip_paths(5, "Old")), 20)


class OwnClipsApiTests(unittest.TestCase):
    """POST/GET/DELETE /own-clips + PATCH/tạo project lưu video_source/fps/effects.
    DB tạm + MEDIA_ROOT tạm — không đụng backend / media thật."""

    def setUp(self):
        from fastapi.testclient import TestClient
        from sqlmodel import Session, SQLModel, create_engine
        from backend.database import get_session
        from backend.main import app
        tmp = TemporaryDirectory(prefix="own-clips-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        engine = create_engine(f"sqlite:///{self.root / 's.sqlite'}")
        SQLModel.metadata.create_all(engine)
        self.addCleanup(engine.dispose)

        def _session():
            with Session(engine) as s:
                yield s
        app.dependency_overrides[get_session] = _session
        self.addCleanup(app.dependency_overrides.clear)
        p = patch.object(config, "MEDIA_ROOT", self.root / "media")
        p.start()
        self.addCleanup(p.stop)
        self.client = TestClient(app)
        r = self.client.post("/api/projects", json={
            "name": "Cafe Rain", "video_source": "mixed", "video_fps": 60,
            "video_effects": {"grade": "film", "grain": True, "transition": "dissolve"}})
        self.assertIn(r.status_code, (200, 201), r.text)
        self.proj = r.json()
        self.base = f"/api/projects/{self.proj['id']}/video"

    def test_create_and_patch_store_video_options(self):
        self.assertEqual((self.proj["video_source"], self.proj["video_fps"]), ("mixed", 60))
        fx = self.proj["video_effects"]
        self.assertEqual((fx["grade"], fx["grain"], fx["transition"]), ("film", True, "dissolve"))
        self.assertEqual(self.proj["own_clip_count"], 0)
        r = self.client.patch(f"/api/projects/{self.proj['id']}",
                              json={"video_source": "own", "video_fps": 120})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual((r.json()["video_source"], r.json()["video_fps"]), ("own", 120))
        self.assertEqual(r.json()["video_effects"]["grade"], "film")   # không mất hiệu ứng
        bad = self.client.patch(f"/api/projects/{self.proj['id']}", json={"video_fps": 30})
        self.assertEqual(bad.status_code, 422)

    def test_upload_list_remove(self):
        clip = Path(_clip(self.root / "quay.mp4", seconds=0.5, fps=12))
        with open(clip, "rb") as f:
            r = self.client.post(f"{self.base}/own-clips",
                                 files={"file": ("Quay chiều/../hồ nước.MP4", f, "video/mp4")})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["name"], "hồ nước.mp4")
        with open(clip, "rb") as f:
            r = self.client.post(f"{self.base}/own-clips",
                                 files={"file": ("hồ nước.mp4", f, "video/mp4")})
        self.assertEqual(r.json()["name"], "hồ nước_2.mp4")     # trùng tên → hậu tố
        items = self.client.get(f"{self.base}/own-clips").json()["items"]
        self.assertEqual([i["name"] for i in items], ["hồ nước.mp4", "hồ nước_2.mp4"])
        self.assertAlmostEqual(items[0]["duration"], 0.5, delta=0.2)
        self.assertEqual(self.client.get(f"{self.base}/own-clips/hồ nước.mp4").status_code, 200)

        from backend.routers import video as V
        with patch.object(V.video_job_manager, "is_busy", return_value=False):
            r = self.client.delete(f"{self.base}/own-clips/hồ nước.mp4")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual([i["name"] for i in r.json()["items"]], ["hồ nước_2.mp4"])
        moved = config.final_dir(self.proj["id"], "Cafe Rain") / "_removed_own" / "hồ nước.mp4"
        self.assertTrue(moved.exists())                         # không xoá vĩnh viễn

    def test_upload_rejects_non_video(self):
        r = self.client.post(f"{self.base}/own-clips",
                             files={"file": ("x.exe", b"MZ", "application/octet-stream")})
        self.assertEqual(r.status_code, 400)
        r = self.client.post(f"{self.base}/own-clips",
                             files={"file": ("fake.mp4", b"not a video", "video/mp4")})
        self.assertEqual(r.status_code, 400)
        d = config.own_clips_dir(self.proj["id"], "Cafe Rain")
        self.assertEqual(list(d.glob("*")) if d.exists() else [], [])  # không sót .part

    def test_delete_blocked_while_busy(self):
        from backend.routers import video as V
        with patch.object(V.video_job_manager, "is_busy", return_value=True):
            r = self.client.delete(f"{self.base}/own-clips/a.mp4")
        self.assertEqual(r.status_code, 409)


class MigrationM018Tests(unittest.TestCase):
    def test_adds_columns_idempotent(self):
        import sqlite3
        from backend import migrations
        with TemporaryDirectory() as d:
            db = Path(d) / "app.db"
            con = sqlite3.connect(str(db))
            con.execute("CREATE TABLE project (id INTEGER PRIMARY KEY, name TEXT)")
            con.execute("INSERT INTO project (name) VALUES ('old')")
            con.commit()
            con.close()
            with patch.object(migrations, "DB_PATH", db):
                migrations.migrate_add_project_video_source()
                migrations.migrate_add_project_video_source()
            con = sqlite3.connect(str(db))
            row = con.execute("SELECT video_source, video_fps, video_effects FROM project").fetchone()
            con.close()
            self.assertEqual(row, ("ai", 120, ""))
        import inspect
        self.assertIn("migrate_add_project_video_source", inspect.getsource(migrations.run_all))


class FramingTests(unittest.TestCase):
    def test_frame_chains_valid_for_portrait(self):
        with TemporaryDirectory() as d:
            src = _clip(Path(d) / "dọc.mp4", seconds=0.5, fps=12, size="90x160")
            for framing in config.VIDEO_FRAMINGS:
                with self.subTest(framing):
                    out = Path(d) / f"{framing}.mp4"
                    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-vf",
                                        config.frame_chain(320, 180, framing) + ",fps=24",
                                        str(out)], capture_output=True, text=True)
                    self.assertEqual(r.returncode, 0, r.stderr[-300:])
                    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                                        "-show_entries", "stream=width,height,sample_aspect_ratio",
                                        "-of", "csv=p=0", str(out)],
                                       capture_output=True, text=True)
                    self.assertTrue(r.stdout.strip().startswith("320,180"), r.stdout)

    def test_cache_name_has_framing(self):
        a = assembler._slowmo_target(Path("c.mp4"), Path("x"), 0.7, 120, 1920, 1080, "rife")
        b = assembler._slowmo_target(Path("c.mp4"), Path("x"), 0.7, 120, 1920, 1080, "rife",
                                     "blur")
        self.assertNotEqual(a, b)
        self.assertTrue(b.name.endswith("_rife_blur.mp4"))

    def test_assemble_end_to_end_portrait_blur_effects(self):
        """Ghép thật: video ngang + dọc, nền mờ, film + vignette + grain + letterbox,
        slow motion (mci vì không có RIFE) → đúng cỡ khung, fps, phủ hết audio."""
        with TemporaryDirectory() as d:
            d = Path(d)
            clips = [_clip(d / "a.mp4", 2.0, 12, "160x90"), _clip(d / "b.mp4", 2.0, 12, "90x160"),
                     _clip(d / "c.mp4", 2.0, 12, "120x90")]
            audio = d / "mix.m4a"
            subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=f=220:d=9",
                            "-c:a", "aac", str(audio)], capture_output=True, check=True)
            fin = config.apply_video_effects(
                {"grade": "", "transition": "softfade", "blend_seconds": 0.6,
                 "slow_speed": 0.7},
                {"grade": "film", "vignette": True, "grain": True, "letterbox": True,
                 "framing": "blur", "transition": "dissolve"})
            with patch.object(rife_slowmo, "available", return_value=False):
                res = assembler.assemble_video_blend(
                    [clips[0], clips[1], clips[2]], str(audio), str(d / "out" / "final.mp4"),
                    blend_seconds=fin["blend_seconds"], slow_speed=fin["slow_speed"],
                    width=320, height=180, fps=24, grade=fin["grade"],
                    transition=fin["transition"], smooth_slowmo=True,
                    slowmo_cache=d / "out" / "_slowmo", slowmo_workers=2,
                    slowmo_engine="rife", framing=fin["framing"])
            self.assertAlmostEqual(res["duration"], 9.0, delta=0.3)
            r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                                "-show_entries", "stream=width,height,r_frame_rate",
                                "-of", "csv=p=0", res["output"]], capture_output=True, text=True)
            self.assertEqual(r.stdout.strip(), "320,180,24/1")
            cached = sorted(x.name for x in (d / "out" / "_slowmo").glob("*.mp4"))
            self.assertEqual(len(cached), 3)
            self.assertTrue(all(n.endswith("_blur.mp4") for n in cached), cached)


if __name__ == "__main__":
    unittest.main()
