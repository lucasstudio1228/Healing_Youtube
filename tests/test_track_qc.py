"""Rà soát track lẻ + tạo lại Suno cho bài lỗi + vá mix theo thứ tự cũ.
Audio tổng hợp, SQLite trong RAM, driver Suno giả → không mở trình duyệt,
không tốn credit."""
from pathlib import Path
import json
import sys
import tempfile
import re
import unittest
from unittest.mock import patch

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).parent.parent))
from sqlmodel import Session, SQLModel, create_engine, select

import backend.database as bdb
from backend.models import Project, SunoBatch, SunoCandidate, Track
from backend.video import config as vconfig, track_qc, suno_fix
from backend.video import suno_service as ss, suno_prompt
from backend.video.suno_driver import NewSong, SunoUIChanged
from backend import mix_patch

SR = 16000


def tone(sec=125.0, seed=0, amp=0.25, fade_out=5.0):
    """Bài 'sạch': vài nốt trầm, fade-out cuối (như bài Suno bình thường)."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(sec * SR)) / SR
    f = 110 * (1 + rng.integers(1, 4))
    x = amp * (np.sin(2 * np.pi * f * t) + 0.5 * np.sin(2 * np.pi * 2 * f * t)) / 1.5
    x *= 0.8 + 0.2 * np.sin(2 * np.pi * 0.05 * t)
    n = int(fade_out * SR)
    x[-n:] *= np.linspace(1, 0, n)
    return x.astype(np.float32)


def write(path, x):
    sf.write(str(path), np.stack([x, x], axis=1), SR, subtype="PCM_16")
    return str(path)


class AnalyzeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = Path(cls.tmp.name)
        files = [write(d / f"clean{i}.wav", tone(seed=i)) for i in range(5)]
        noisy = tone(seed=9)
        noisy += 0.08 * np.random.default_rng(1).standard_normal(len(noisy)).astype(np.float32)
        files.append(write(d / "noisy.wav", noisy))
        clip = tone(seed=10)
        clip[30 * SR:40 * SR] *= 6
        files.append(write(d / "clip.wav", clip))
        drop = tone(seed=11)
        drop[60 * SR:65 * SR] = 0
        files.append(write(d / "drop.wav", drop))
        files.append(write(d / "abrupt.wav", tone(seed=12, fade_out=0.001)))
        files.append(write(d / "short.wav", tone(sec=90, seed=13)))
        cls.files = files
        with patch.object(vconfig, "MEDIA_ROOT", d / "media"):
            cls.rep = track_qc.review_tracks(
                1, "P", [(i, Path(f).name, f) for i, f in enumerate(files)])

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def status(self, name):
        for e in self.rep["tracks"].values():
            if e["filename"] == name:
                return e["status"], {i["code"] for i in e["issues"]}
        raise KeyError(name)

    def test_clean_tracks_pass(self):
        for i in range(5):
            self.assertEqual(self.status(f"clean{i}.wav"), ("ok", set()))

    def test_detects_each_fault(self):
        self.assertEqual(self.status("noisy.wav")[0], "error")
        self.assertIn("noise", self.status("noisy.wav")[1])
        self.assertIn("clipping", self.status("clip.wav")[1])
        self.assertIn("dropout", self.status("drop.wav")[1])
        self.assertEqual(self.status("abrupt.wav"), ("warning", {"abrupt_end"}))
        self.assertIn("too_short", self.status("short.wav")[1])

    def test_cache_and_manual_flag(self):
        with tempfile.TemporaryDirectory() as t, \
                patch.object(vconfig, "MEDIA_ROOT", Path(t)):
            calls = []

            def m(p):
                calls.append(p)
                return track_qc.measure(p)
            tr = [(0, "clean0.wav", self.files[0]), (1, "clean1.wav", self.files[1])]
            track_qc.review_tracks(2, "Q", tr, _measure=m)
            track_qc.review_tracks(2, "Q", tr, _measure=m)
            self.assertEqual(len(calls), 2)             # lần 2 dùng cache
            rep = track_qc.set_manual_flag(2, "Q", 1, True)
            self.assertEqual(rep["tracks"]["1"]["status"], "error")
            rep = track_qc.review_tracks(2, "Q", tr, _measure=m)
            self.assertEqual(rep["tracks"]["1"]["status"], "error")   # cờ tay giữ nguyên
            rep = track_qc.set_manual_flag(2, "Q", 1, False)
            self.assertEqual(rep["tracks"]["1"]["status"], "ok")

    def test_user_accept_overrides_machine_error(self):
        """Máy đo báo rè/xì nhưng người dùng nghe thấy ổn → duyệt = ok, không bị tự tạo lại."""
        with tempfile.TemporaryDirectory() as t,                 patch.object(vconfig, "MEDIA_ROOT", Path(t)):
            tr = [(i, Path(f).name, f) for i, f in enumerate(self.files[:6])]  # 5 sạch + noisy
            rep = track_qc.review_tracks(3, "A", tr)
            self.assertEqual(rep["tracks"]["5"]["status"], "error")
            track_qc.set_manual_flag(3, "A", 5, True)
            rep = track_qc.set_accepted(3, "A", 5, True)
            e = rep["tracks"]["5"]
            self.assertEqual((e["status"], e["accepted"], e["manual_flag"]), ("ok", True, False))
            self.assertNotIn(5, rep["manual_flags"])          # duyệt ⇒ gỡ cờ tay
            rep = track_qc.review_tracks(3, "A", tr)          # rà lại: vẫn giữ duyệt
            self.assertEqual(rep["tracks"]["5"]["status"], "ok")
            self.assertIn("noise", {i["code"] for i in rep["tracks"]["5"]["issues"]})
            rep = track_qc.set_manual_flag(3, "A", 5, True)   # đánh dấu lỗi ⇒ bỏ duyệt
            self.assertEqual((rep["tracks"]["5"]["status"], rep["tracks"]["5"]["accepted"]),
                             ("error", False))
            track_qc.set_manual_flag(3, "A", 5, False)
            track_qc.set_accepted(3, "A", 5, True)
            rep = track_qc.set_accepted(3, "A", 5, False)     # bỏ duyệt ⇒ lại lỗi máy đo
            self.assertEqual(rep["tracks"]["5"]["status"], "error")


class ResolveTests(unittest.TestCase):
    def test_follows_replacement_chain(self):
        cur = {"c.wav": "T"}
        chain = mix_patch._replacement_chain(
            {"replaced": [{"old_filename": "a.wav", "new_filename": "b.wav"},
                          {"old_filename": "b.wav", "new_filename": "c.wav"}]})
        self.assertEqual(mix_patch._resolve("a.wav", cur, chain), ("T", True))
        self.assertEqual(mix_patch._resolve("c.wav", cur, chain), ("T", False))
        self.assertEqual(mix_patch._resolve("x.wav", cur, chain), (None, False))


class PatchMixTests(unittest.TestCase):
    """Vá mix: đoạn TRƯỚC bài được thay phải giống HỆT bản cũ."""

    def test_prefix_identical_and_no_cut(self):
        from backend import core_bridge
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            db = d / "app.db"
            eng = create_engine(f"sqlite:///{db}")
            SQLModel.metadata.create_all(eng)
            eng.dispose()                   # Windows: nhả app.db để xoá thư mục tạm
            sr = 44100

            def song(seed, sec=30):
                rng = np.random.default_rng(seed)
                tt = np.arange(sec * sr) / sr
                x = 0.2 * np.sin(2 * np.pi * (200 + 50 * seed) * tt) \
                    + 0.01 * rng.standard_normal(len(tt))
                p = d / f"s{seed}.wav"
                sf.write(str(p), np.stack([x, x], 1).astype(np.float32), sr,
                         subtype="PCM_24")
                return str(p)
            a, b, c, n = song(1), song(2), song(3), song(4, sec=26)
            cb = lambda *a, **k: None               # noqa: E731
            old = core_bridge.run_patch_mix_job(
                1, cb, [a, b, c, a], ["A", "B", "C", "A2"], str(d / "old"),
                3.0, sr, 32, str(db), 10_000)
            new = core_bridge.run_patch_mix_job(
                2, cb, [a, n, c, a], ["A", "B", "C", "A2"], str(d / "new"),
                3.0, sr, 32, str(db), old["total_duration_seconds"])
            x_old, _ = sf.read(str(d / "old" / "mix.wav"))
            x_new, _ = sf.read(str(d / "new" / "mix.wav"))
            info = json.loads((d / "old" / "mix_info.json").read_text())
            b_start = int(info["tracks"][1]["start_seconds"] * sr)
            self.assertGreater(b_start, sr * 20)
            np.testing.assert_array_equal(x_old[:b_start], x_new[:b_start])
            self.assertFalse(np.array_equal(x_old[b_start:b_start + sr],
                                            x_new[b_start:b_start + sr]))
            # Bài thay ngắn hơn 4 s → mix ngắn hơn ~4 s, KHÔNG cắt bài cuối.
            self.assertAlmostEqual(len(x_old) - len(x_new), 4 * sr, delta=sr // 10)
            ninfo = json.loads((d / "new" / "mix_info.json").read_text())
            self.assertEqual([e["name"] for e in ninfo["tracks"]],
                             ["A", "B", "C", "A2"])            # giữ tên đoạn
            # Bài thay DÀI hơn (50 s) → bài cuối vẫn phát TRỌN (2026-12-10),
            # mix dài hơn bản cũ thay vì bị cắt ở độ dài cũ.
            m = song(5, sec=50)
            longer = core_bridge.run_patch_mix_job(
                3, cb, [a, m, c, a], ["A", "B", "C", "A2"], str(d / "long"),
                3.0, sr, 32, str(db), old["total_duration_seconds"])
            x_long, _ = sf.read(str(d / "long" / "mix.wav"))
            self.assertAlmostEqual(len(x_long) - len(x_old), 20 * sr, delta=sr // 10)
            linfo = json.loads((d / "long" / "mix_info.json").read_text())
            last = linfo["tracks"][-1]
            self.assertAlmostEqual(len(x_long) / sr - last["start_seconds"],
                                   30.0, delta=0.2)             # A trọn 30 s
            self.assertGreater(longer["total_duration_seconds"],
                               old["total_duration_seconds"])


class PatchNoCutTests(unittest.TestCase):
    """2026-12-10: bài cuối luôn phát trọn → video theo độ dài nhạc mới."""

    def _final(self, d):
        final = d / "final.mp4"
        final.write_bytes(b"x")
        return final

    def test_length_change_reassembles_video(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            final = self._final(d)
            wav = d / "mix.wav"
            wav.write_bytes(b"x")
            lens = {str(final): 2779.0, str(wav): 2854.0}
            with patch.object(vconfig, "final_dir", return_value=d),                     patch("backend.video.assembler.probe_duration",
                          side_effect=lambda q: lens[str(q)]),                     patch("backend.video.service.step_assemble",
                          return_value={"duration": 2854.0}) as asm,                     patch.object(mix_patch.subprocess, "run") as run:
                out = mix_patch.replace_final_audio(7, lambda *a, **k: None,
                                                    str(wav), "P", 2779.0)
            asm.assert_called_once()
            self.assertEqual(asm.call_args.args[2], str(wav))
            run.assert_not_called()                 # không remux -shortest
            self.assertTrue(out["reassembled"])

    def test_same_length_keeps_fast_remux(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            final = self._final(d)
            wav = d / "mix.wav"
            wav.write_bytes(b"x")

            def fake_run(cmd, **k):
                Path(cmd[-1]).write_bytes(b"y")
                return type("R", (), {"returncode": 0, "stderr": ""})()
            with patch.object(vconfig, "final_dir", return_value=d),                     patch("backend.video.assembler.probe_duration",
                          return_value=2779.0),                     patch("backend.video.service.step_assemble") as asm,                     patch.object(mix_patch.subprocess, "run",
                                 side_effect=fake_run) as run:
                mix_patch.replace_final_audio(7, lambda *a, **k: None,
                                              str(wav), "P", 2779.0)
            asm.assert_not_called()
            run.assert_called_once()
            self.assertEqual(final.read_bytes(), b"y")

    def test_replacement_gets_slot_title(self):
        from backend import core_bridge
        from backend.video import track_titles
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t) / "suno_tracks"
            folder.mkdir()
            track_titles.assign(folder, {"old.wav": "Quiet Harbor"})
            seq = [str(folder / "old.wav"), str(folder / "new.wav")]
            core_bridge._carry_titles(seq, [{"name": "Quiet Harbor"},
                                            {"name": "Lantern Steps"}])
            self.assertEqual(track_titles.read_sidecar(folder),
                             {"old.wav": "Quiet Harbor",
                              "new.wav": "Lantern Steps"})


class FakeDriver:
    def __init__(self, makers):
        self.makers = makers        # song_id → hàm tạo audio
        self.clicks, self.styles, self.excl, self.n = 0, [], [], 0
        self.page = None

    def open_create_page(self): pass
    def read_credits(self): return 500
    def snapshot_song_ids(self): return set()
    def fill_styles(self, s): self.styles.append(s)
    def fill_exclusions(self, e): self.excl.append(e)
    def close_extra_tabs(self): pass
    def click_create(self): self.clicks += 1

    def wait_for_new_songs(self, before, expected=2, timeout_sec=300, **kw):
        out = []
        for _ in range(2):
            self.n += 1
            out.append(NewSong(song_id=f"new-{self.n}", duration_seconds=125))
        return out

    def download_wav(self, song_id, dest, timeout_sec=240):
        return write(dest, self.makers.get(song_id, lambda: tone(seed=50))())


class FakeBrowser:
    driver = None

    def __init__(self, dry_run, log, **kw): pass
    def open(self): return FakeBrowser.driver
    def __enter__(self): return self
    def __exit__(self, *a): pass


class ReplaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        d = Path(self.tmp.name)
        eng = create_engine(f"sqlite:///{d / 'app.db'}")
        SQLModel.metadata.create_all(eng)
        self.addCleanup(eng.dispose)          # Windows: nhả file app.db trước khi xoá
        for obj, attr, val in ((suno_fix, "engine", eng), (bdb, "engine", eng),
                               (vconfig, "MEDIA_ROOT", d / "media"),
                               (ss, "_SunoBrowser", FakeBrowser),
                               (ss, "_configure_create_form", lambda *a, **k: None)):
            p = patch.object(obj, attr, val)
            p.start()
            self.addCleanup(p.stop)
        self.eng = eng
        with Session(eng) as s:
            p = Project(name="P")
            s.add(p); s.commit(); s.refresh(p)
            self.pid = p.id
            staging = d / "staging"
            staging.mkdir()
            cfg = {"prompt_plan": [{"styles": f"style {i}", "exclusions": "x"}
                                   for i in range(5)],
                   "minimum_duration_seconds": 120,
                   "preferred_duration_seconds_min": 100,
                   "preferred_duration_seconds_max": 300,
                   "download_min_song_age_sec": 0,
                   # bài dự phòng spare-0 đến từ lượt tạo lại trước bằng prompt MỚI
                   "fix_prompts": {"fix9:p1": {"styles": "style 0 earlier fresh take",
                                               "exclusions": "x"}}}
            b = SunoBatch(project_id=p.id, idempotency_key="k", phase="COMPLETED",
                          config_json=json.dumps(cfg), staging_dir=str(staging),
                          create_actions_used=5)
            s.add(b); s.commit(); s.refresh(b)
            self.bid = b.id
            tdir = vconfig.project_dir(p.id, "P") / "suno_tracks"
            tdir.mkdir(parents=True)
            self.tids = []
            for i in range(5):
                x = tone(seed=i)
                if i == 0:      # bài lỗi: rè
                    x = x + 0.08 * np.random.default_rng(3).standard_normal(
                        len(x)).astype(np.float32)
                f = write(tdir / f"song{i}.wav", x)
                t = Track(project_id=p.id, filename=f"song{i}.wav", filepath=f,
                          duration_seconds=125, sample_rate=SR, channels=2,
                          format="WAV", is_lossy=False)
                s.add(t); s.commit(); s.refresh(t)
                self.tids.append(t.id)
                s.add(SunoCandidate(batch_id=b.id, project_id=p.id,
                                    song_id=f"old-{i}", request_id=f"req{i + 1}",
                                    title="Song", selected=True, imported=True,
                                    track_id=t.id, validation_status="valid",
                                    download_status="downloaded", wav_path=f))
            s.add(SunoCandidate(batch_id=b.id, project_id=p.id, song_id="spare-0",
                                request_id="fix9:p1", title="Song", is_spare=True))
            # Bản anh em CÙNG lượt Create với bài lỗi (cùng prompt) → không bao giờ dùng.
            s.add(SunoCandidate(batch_id=b.id, project_id=p.id, song_id="sib-0",
                                request_id="req1", title="Song", is_spare=True))
            s.commit()
        track_qc.review_project(self.pid)

    def run_fix(self, makers):
        FakeBrowser.driver = FakeDriver(makers)
        msgs = []
        res = suno_fix.replace_tracks(self.pid, lambda m, p: msgs.append((m, p)),
                                      track_ids=[self.tids[0]])
        self.assertTrue(all(0 <= p <= 100 for _, p in msgs))
        return res, FakeBrowser.driver

    def test_free_spare_used_first(self):
        """Bài có sẵn từ prompt KHÁC (lượt tạo lại trước) → dùng, 0 credit;
        bản anh em cùng prompt với bài lỗi thì không."""
        res, drv = self.run_fix({})
        self.assertEqual(len(res["replaced"]), 1)
        r = res["replaced"][0]
        self.assertEqual((r["source"], r["creates"]), ("spare", 0))
        self.assertEqual(drv.clicks, 0)                  # không tốn credit
        with Session(self.eng) as s:
            self.assertIsNone(s.get(Track, self.tids[0]))
            new = s.get(Track, r["new_track_id"])
            self.assertTrue(Path(new.filepath).exists())
            sp = s.exec(select(SunoCandidate).where(
                SunoCandidate.song_id == "spare-0")).one()
            self.assertEqual((sp.track_id, sp.selected, sp.content_qc_status),
                             (new.id, True, "passed"))
            old = s.exec(select(SunoCandidate).where(
                SunoCandidate.song_id == "old-0")).one()
            self.assertEqual((old.track_id, old.content_qc_status), (None, "rejected"))
            self.assertEqual(s.get(SunoBatch, self.bid).create_actions_used, 5)
        rej = vconfig.project_dir(self.pid, "P") / "suno_tracks" / "_rejected" / "song0.wav"
        self.assertTrue(rej.exists())                    # file cũ dời, không xoá
        with Session(self.eng) as s:
            sib = s.exec(select(SunoCandidate).where(
                SunoCandidate.song_id == "sib-0")).one()
            self.assertEqual((sib.download_status, sib.track_id), ("pending", None))
        rep = track_qc.load_report(self.pid, "P")
        self.assertEqual(rep["replaced"][0]["old_filename"], "song0.wav")
        self.assertEqual(rep["tracks"][str(r["new_track_id"])]["status"], "ok")

    def test_noisy_spare_then_create_with_new_prompt(self):
        noisy = lambda: tone(seed=7) + 0.08 * np.random.default_rng(5).standard_normal(  # noqa: E731
            125 * SR).astype(np.float32)
        res, drv = self.run_fix({"spare-0": noisy})
        r = res["replaced"][0]
        self.assertEqual((r["source"], r["creates"]), ("create", 1))
        self.assertEqual(drv.clicks, 1)
        # Bài lỗi bị LOẠI: Create bằng prompt MỚI (không phải "style 0" cũ, không
        # phải prompt spare đã rè), bài cũ lỗi RÈ/XÌ → thêm bản ít cao tần.
        self.assertEqual(len(drv.styles), 1)
        self.assertNotIn(drv.styles[0], ("style 0", "style 0 earlier fresh take"))
        self.assertTrue(drv.styles[0].startswith("style 0"))
        self.assertIn("Structure:", drv.styles[0])
        self.assertIn("rolled-off highs", drv.styles[0])
        self.assertIn("hiss", drv.excl[0])
        with Session(self.eng) as s:
            cfg = json.loads(s.get(SunoBatch, self.bid).config_json)
        self.assertEqual(cfg["fix_prompts"]["fix6:p1"]["styles"], drv.styles[0])
        with Session(self.eng) as s:
            self.assertEqual(s.get(SunoBatch, self.bid).create_actions_used, 6)
            new_c = s.exec(select(SunoCandidate).where(
                SunoCandidate.track_id == r["new_track_id"])).one()
            self.assertTrue(new_c.request_id.startswith("fix6:p1"))

    def test_manual_flag_creates_with_new_prompt_without_dehiss(self):
        """Bài người dùng đánh dấu (máy đo không thấy rè) → LOẠI, Create prompt MỚI
        (không bản ít cao tần)."""
        track_qc.set_manual_flag(self.pid, "P", self.tids[1], True)
        FakeBrowser.driver = FakeDriver({})
        res = suno_fix.replace_tracks(self.pid, lambda m, p: None,
                                      track_ids=[self.tids[1]])
        self.assertEqual(len(res["replaced"]), 1)
        st = FakeBrowser.driver.styles
        self.assertEqual(len(st), 1)
        self.assertNotEqual(st[0], "style 1")
        self.assertTrue(st[0].startswith("style 1"))
        self.assertNotIn("rolled-off", st[0])
        self.assertEqual(FakeBrowser.driver.excl, ["x"])

    def test_fresh_prompt_keeps_lead_changes_key_and_never_repeats(self):
        """Bài lỗi ở lượt sax (phối khí xoay nhạc cụ) → prompt mới vẫn sax nhưng
        khác giọng + chưa từng dùng; lần thử sau lại khác lần trước."""
        base = ("Lead: Solo acoustic piano, warm felt tone. Uplifting meditation, serene. "
                "The piano alone carries the melody: gentle stepwise lines. Key: D Lydian. "
                "Harmony on the piano: Dmaj7 – E/D – Bm7 – Dmaj7#11. Tempo: 68 BPM, "
                "rubato. Mix: warm, wide stereo. Purely instrumental, no vocals.")
        rot = ["Piano", "Cello", "Violin", "Saxophone"]
        plan = suno_prompt.build_suno_prompt_plan(
            base, "vocals, drums", 8, instrument="Piano", arrangement="rotate",
            rotation=rot)
        cfg = {"styles": base, "exclusions": "vocals, drums", "prompt_plan": plan,
               "arrangement": "rotate", "rotate_instruments": rot, "bpm": 0,
               "creative_context": {"instrument": "Piano", "purpose": ""}}
        key = lambda t: re.search(r"Key: ([^.]+)", t).group(1)   # noqa: E731
        lead = lambda t: re.search(r"Lead: ([^.(]+)", t).group(1)  # noqa: E731
        used, keys = [], {key(plan[3]["styles"])}
        for _ in range(3):
            f = suno_prompt.fresh_track_prompt(cfg, 3, used)
            st = f["styles"]
            self.assertEqual(lead(st), lead(plan[3]["styles"]))     # vẫn sax
            self.assertNotIn(key(st), keys)                         # giọng mới
            self.assertNotIn(st, [p["styles"] for p in plan] + used)
            self.assertLessEqual(len(st), suno_prompt.STYLES_MAX_CHARS)
            used.append(st)
            keys.add(key(st))

    def test_dehiss_variant_drops_airy_words_and_hf_ambience(self):
        styles = ("Lead: solo tenor saxophone (warm breathy smooth-jazz tone, soft legato "
                  "phrases). Uplifting meditation. Tempo: 61 BPM. Background, very quiet: "
                  "Quiet flowing stream, soft pine wind. Structure: intro, outro. Mix: "
                  "Silky upper mids, wide stereo. Purely instrumental, no vocals. "
                  "Signature: silky upper mids and a long reverb tail. The saxophone "
                  "shapes an arch; very soft dynamics; faint night crickets far in the "
                  "background; gentle but lively, cozy.")
        out, excl = suno_prompt.dehiss_variant(styles, "vocals, drums")
        low = out.lower()
        for gone in ("breathy", "crickets", "stream", "wind", "silky upper mids",
                     "background, very quiet"):
            self.assertNotIn(gone, low)
        for kept in ("lead: solo tenor saxophone (warm smooth-jazz tone", "61 bpm",
                     "purely instrumental", "gentle but lively", "rolled-off highs"):
            self.assertIn(kept, low)
        self.assertEqual(low.count("mix:"), 1)
        terms = [t.strip() for t in excl.split(",")]
        self.assertEqual(terms[:2], ["vocals", "drums"])
        self.assertIn("hiss", terms)
        self.assertIn("breath noise", terms)
        # Nền không phải cao tần thì giữ.
        out2, _ = suno_prompt.dehiss_variant(
            "Background, very quiet: a slow warm drone pad. Mix: warm.", "")
        self.assertIn("warm drone pad", out2)

    def test_create_prefers_clean_instrument_take(self):
        """Bản 1 của lượt Create lẫn nhạc cụ khác → tải bản 2 (0 credit) và giữ
        bản đúng nhạc cụ chính."""
        noisy = lambda: tone(seed=7) + 0.08 * np.random.default_rng(5).standard_normal(  # noqa: E731
            125 * SR).astype(np.float32)

        def fake_qc(c):
            return {"clean": c.song_id == "new-2", "leak_score": 0.5,
                    "vocal_share": 0.0}
        fake_qc.release = lambda: None
        with patch.object(ss, "_make_instrument_qc", lambda *a, **k: fake_qc):
            res, drv = self.run_fix({"spare-0": noisy,     # 2 bản khác nhau (khác hash)
                                     "new-1": lambda: tone(seed=21),
                                     "new-2": lambda: tone(seed=22)})
        r = res["replaced"][0]
        self.assertEqual((r["source"], r["creates"], r["new_song_id"]),
                         ("create", 1, "new-2"))
        self.assertEqual(drv.clicks, 1)

    def test_gives_up_after_cap(self):
        noisy = lambda: tone(seed=7) + 0.08 * np.random.default_rng(5).standard_normal(  # noqa: E731
            125 * SR).astype(np.float32)
        makers = {k: noisy for k in ["spare-0"] + [f"new-{i}" for i in range(1, 9)]}
        res, drv = self.run_fix(makers)
        self.assertEqual(res["replaced"], [])
        self.assertEqual(drv.clicks, suno_fix.DEFAULT_MAX_CREATES_PER_TRACK)
        with Session(self.eng) as s:
            self.assertIsNotNone(s.get(Track, self.tids[0]))   # giữ bài cũ

    def test_ui_broken_download_stops_before_create(self):
        """Suno đổi UI → tải hỏng hết: DỪNG, không Create đốt credit."""
        def broken():
            raise SunoUIChanged("Không thấy 'Open in Studio' trong submenu Edit của bài.")
        with self.assertRaises(suno_fix.FixError):
            self.run_fix({"spare-0": broken})
        self.assertEqual(FakeBrowser.driver.clicks, 0)
        with Session(self.eng) as s:
            self.assertEqual(s.get(SunoBatch, self.bid).create_actions_used, 5)
            self.assertIsNotNone(s.get(Track, self.tids[0]))

    def test_reuses_songs_of_earlier_fix_creates_for_free(self):
        """Bài của lượt tạo lại trước (fixN:p1) tải hỏng → lần sau tải lại, 0 credit."""
        noisy = lambda: tone(seed=7) + 0.08 * np.random.default_rng(5).standard_normal(  # noqa: E731
            125 * SR).astype(np.float32)
        with Session(self.eng) as s:
            b = s.get(SunoBatch, self.bid)
            cfg = json.loads(b.config_json)
            cfg["fix_prompts"]["fix6:p1"] = {"styles": "style 0 take B", "exclusions": "x"}
            b.config_json = json.dumps(cfg)
            s.add(b)
            # fix8:p1 = lượt tạo lại KIỂU CŨ (không ghi prompt → coi là prompt cũ) → bỏ.
            for sid, rid in (("f-a", "fix6:p1"), ("f-b", "fix6:p1"), ("o-2", "fix7:p2"),
                             ("l-1", "fix8:p1")):
                s.add(SunoCandidate(batch_id=self.bid, project_id=self.pid, song_id=sid,
                                    request_id=rid, title="Song", is_spare=True,
                                    download_status="failed",
                                    download_error="Không thấy 'Open in Studio'"))
            s.commit()
        res, drv = self.run_fix({"spare-0": noisy})
        r = res["replaced"][0]
        self.assertEqual((r["source"], r["creates"], drv.clicks), ("spare", 0, 0))
        self.assertIn(r["new_song_id"], ("f-a", "f-b"))      # lượt #1 prompt mới, không lấy p2
        with Session(self.eng) as s:
            l1 = s.exec(select(SunoCandidate).where(SunoCandidate.song_id == "l-1")).one()
            self.assertEqual(l1.download_status, "failed")    # không đụng tới


if __name__ == "__main__":
    unittest.main()
