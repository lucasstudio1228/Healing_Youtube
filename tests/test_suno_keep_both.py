"""Giữ CẢ 2 bài của mỗi lượt Create Suno (2026-11-30, tiết kiệm credit) + Mix
không xếp 2 bài cùng lượt/prompt cạnh nhau. Không mở trình duyệt, không tốn
credit (driver giả, SQLite trong RAM/thư mục tạm)."""
from pathlib import Path
import random
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent.parent))
from sqlmodel import Session, SQLModel, create_engine, select

from audio_loader import Track
from backend import core_bridge
from backend.models import Project, SunoBatch, SunoCandidate
from backend.models import Track as TrackRow
from backend.video import suno_service as ss
from backend.video.suno_driver import NewSong
from playlist_generator import generate_playlist


class _GenDriver:
    serial = 0

    def __init__(self, songs_per_click=(2,)):
        self.per = list(songs_per_click)
        self.clicks = 0

    def set_max_mode(self, on): pass
    def read_credits(self): return 1000
    def snapshot_song_ids(self): return set()
    def ensure_creative_sliders(self, v): return v
    def fill_styles(self, s): pass
    def fill_exclusions(self, e): pass

    def click_create(self):
        self.clicks += 1

    def wait_for_new_songs(self, before, expected=2, timeout_sec=300, **kw):
        n = self.per[min(self.clicks - 1, len(self.per) - 1)]
        out = []
        for _ in range(n):
            _GenDriver.serial += 1
            out.append(NewSong(song_id=f"g{_GenDriver.serial:07d}-x", duration_seconds=200))
        return out


def _session():
    eng = create_engine("sqlite://")
    SQLModel.metadata.create_all(eng)
    s = Session(eng)
    p = Project(name="P")
    s.add(p); s.commit(); s.refresh(p)
    b = SunoBatch(project_id=p.id, idempotency_key="k")
    s.add(b); s.commit(); s.refresh(b)
    return s, p, b


class ConfigTests(unittest.TestCase):
    def test_new_batches_keep_both_and_need_half_the_creates(self):
        cfg = ss.resolve_batch_config({"target_tracks": 15, "max_create_actions": 15})
        self.assertTrue(cfg["keep_both_songs"])
        self.assertEqual(cfg["max_create_actions"], 8)
        self.assertEqual(ss.resolve_batch_config({"target_tracks": 7})["max_create_actions"], 4)

    def test_old_mode_still_available(self):
        cfg = ss.resolve_batch_config({"target_tracks": 15, "keep_both_songs": False})
        self.assertEqual(cfg["max_create_actions"], 15)

    def test_frozen_old_batch_config_stays_single(self):
        self.assertEqual(ss._keep({"max_create_actions": 15}), 1)
        self.assertEqual(ss._keep({"keep_both_songs": True}), 2)


class GenerateTests(unittest.TestCase):
    def setUp(self):
        self.s, self.p, self.batch = _session()
        self.addCleanup(self.s.close)
        t = patch.object(ss, "_throttle_inflight", lambda *a, **k: None)
        t.start(); self.addCleanup(t.stop)
        self.logs = []

    def _cfg(self, mca, keep=True):
        cfg = {"max_create_actions": mca, "max_replacement_creates": 2,
               "prompt_plan": [{"styles": f"style {i}", "exclusions": ""}
                               for i in range(mca)]}
        if keep:
            cfg["keep_both_songs"] = True
        return cfg

    def _gen(self, drv, cfg, target):
        ss._generate_until_target(self.s, self.batch, cfg, drv, target,
                                  lambda *a, **k: None, self.logs.append)

    def test_eight_creates_give_fifteen_songs_plus_one_spare(self):
        drv = _GenDriver()
        self._gen(drv, self._cfg(8), 15)
        rows = self.s.exec(select(SunoCandidate)).all()
        self.assertEqual(drv.clicks, 8)
        self.assertEqual(sum(c.selected for c in rows), 15)
        self.assertEqual(sum(c.is_spare for c in rows), 1)
        # Cả 2 bài của các lượt đầu đều được chọn.
        req1 = [c for c in rows if c.request_id == "req1"]
        self.assertTrue(all(c.selected for c in req1))

    def test_create_with_one_song_does_not_raise_budget_error(self):
        drv = _GenDriver(songs_per_click=(2, 1, 2))
        self._gen(drv, self._cfg(3), 6)          # 5 bài, thiếu 1 → bù khi tải
        self.assertEqual(drv.clicks, 3)
        self.assertEqual(self.s.exec(select(SunoCandidate)).all().__len__(), 5)

    def test_single_mode_unchanged(self):
        drv = _GenDriver()
        self._gen(drv, self._cfg(3, keep=False), 3)
        rows = self.s.exec(select(SunoCandidate)).all()
        self.assertEqual(drv.clicks, 3)
        self.assertEqual(sum(c.selected for c in rows), 3)
        self.assertEqual(sum(c.is_spare for c in rows), 3)


class _DlDriver:
    def __init__(self):
        self.calls = []

    def download_wav(self, song_id, dest, timeout_sec=240):
        self.calls.append(song_id)
        Path(dest).write_bytes(b"RIFF")
        return str(dest)

    def close_extra_tabs(self):
        pass


class DownloadPairTests(unittest.TestCase):
    """req1 (a, b) + req2 (c, d): target 3 → a, b, c chọn; d là bài dư."""

    def setUp(self):
        self.tmp = TemporaryDirectory(prefix="suno-keep-both-")
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.s, self.p, self.batch = _session()
        self.addCleanup(self.s.close)
        self.batch.staging_dir = str(self.dir)
        self.batch.target_tracks = 3
        self.s.add(self.batch); self.s.commit()
        for sid, req in (("a", "req1"), ("b", "req1"), ("c", "req2"), ("d", "req2")):
            self.s.add(SunoCandidate(batch_id=self.batch.id, project_id=self.p.id,
                                     song_id=f"{sid}0000000-0000", request_id=req))
        self.s.commit()
        self.cfg = {"keep_both_songs": True, "download_min_song_age_sec": 0,
                    "download_gap_sec": (0, 0), "download_retry_wait_sec": 0,
                    "download_passes": 1, "minimum_duration_seconds": 120,
                    "max_create_actions": 2, "max_replacement_creates": 2,
                    "max_new_song_downloads": 3,
                    "prompt_plan": [{"styles": "p1", "exclusions": ""},
                                    {"styles": "p2", "exclusions": ""}]}
        ss._mark_selection(self.s, self.batch, 3, keep=2)
        self.bad: set[str] = set()
        self.dur = 200.0
        self.logs = []

        def verify(path, minimum_duration_seconds=120, known_hashes=None):
            bad = any(b in Path(path).name for b in self.bad)
            return SimpleNamespace(valid=not bad, reason="ngắn" if bad else "",
                                   sha256=f"h-{Path(path).name}",
                                   duration_seconds=30 if bad else self.dur,
                                   sample_rate=48000, channels=2)
        for target, value in (
                ("backend.video.suno_service._make_instrument_qc", lambda *a, **k: None),
                ("backend.video.suno_service._wait_newest_song_age", lambda *a, **k: None),
                ("backend.video.suno_service.suno_verify.verify_wav", verify)):
            pt = patch(target, value)
            pt.start(); self.addCleanup(pt.stop)

    def _sel(self):
        return sorted(c.song_id[0] for c in self.s.exec(select(SunoCandidate).where(
            SunoCandidate.selected == True)).all())   # noqa: E712

    def _run(self, drv):
        ss._download_and_validate(self.s, self.batch, self.cfg, drv, 3, self.dir,
                                  lambda *a, **k: None, self.logs.append)

    def test_initial_selection_takes_both_songs_of_a_create(self):
        self.assertEqual(self._sel(), ["a", "b", "c"])

    def test_all_good_downloads_only_selected(self):
        drv = _DlDriver()
        self._run(drv)
        self.assertEqual(self._sel(), ["a", "b", "c"])
        self.assertEqual(sorted(x[0] for x in drv.calls), ["a", "b", "c"])

    def test_invalid_song_is_replaced_by_free_spare_from_another_create(self):
        self.bad = {"a0000000"}
        drv = _DlDriver()
        with patch.object(ss, "_create_extra") as create:
            self._run(drv)
        create.assert_not_called()                  # bài dư → 0 credit
        self.assertEqual(self._sel(), ["b", "c", "d"])

    def test_no_spare_left_creates_refill_with_the_bad_songs_prompt(self):
        self.bad = {"a0000000", "c0000000"}
        made = []

        def fake_create(session, batch, cfg, state, idx, why, report, log):
            made.append(idx)
            batch.create_actions_used += 1
            req = f"req{batch.create_actions_used}:p{idx + 1}"
            cands = [ss._record_candidate(session, batch,
                                          NewSong(song_id=f"n{i}{len(made)}00000-0000",
                                                  duration_seconds=200), req)
                     for i in range(2)]
            return req, cands
        self.batch.create_actions_used = 2
        self.s.add(self.batch); self.s.commit()
        with patch.object(ss, "_create_extra", side_effect=fake_create):
            self._run(_DlDriver())
        # a lỗi → d (bài dư); c lỗi → hết bài dư → 1 lượt Create bù bằng prompt
        # của bài lỗi chưa được bù (prompt #1 của a hoặc #2 của c).
        self.assertEqual(len(made), 1)
        self.assertIn(made[0], (0, 1))
        sel = self._sel()
        self.assertEqual(len(sel), 3)
        self.assertIn("n", sel)
        rows = self.s.exec(select(SunoCandidate)).all()
        new = [c for c in rows if c.song_id.startswith("n")]
        self.assertEqual(sum(c.is_spare for c in new), 1)   # bản còn lại = dự phòng


def _tracks(n):
    return [Track(path=f"t{i:02d}.wav", name=f"t{i}", duration_seconds=200,
                  sample_rate=48000, channels=2, format="WAV", is_lossy=False,
                  subtype="PCM_24") for i in range(n)]


class PairNoProbeTests(DownloadPairTests):
    """Bài ngoài khoảng 180–300 s (nhạc Cafe Suno ~2 phút) → KHÔNG tải thêm bài dư
    để so: 15 bài chọn = 15 lượt tải (batch #60 cũ tải 30/15)."""

    def test_out_of_range_durations_do_not_trigger_extra_downloads(self):
        self.cfg.update(preferred_duration_seconds_min=180,
                        preferred_duration_seconds_max=300)
        self.dur = 130.0
        drv = _DlDriver()
        with patch.object(ss, "_create_extra") as create:
            self._run(drv)
        create.assert_not_called()
        self.assertEqual(sorted(x[0] for x in drv.calls), ["a", "b", "c"])
        self.assertEqual(self._sel(), ["a", "b", "c"])


class ReuseDownloadedWavTests(DownloadPairTests):
    """Học từ tool Cover nhạc: WAV ĐÚNG ID đã nằm sẵn trong staging (resume, hoặc
    trình duyệt đóng ngay sau khi ghi xong) → dùng lại, không mở Studio tải lại."""

    @staticmethod
    def _dest(root, letter):
        sid = f"{letter}0000000-0000"
        return Path(root) / f"{sid}_{sid[:8]}.wav"

    def test_existing_valid_wav_is_reused_without_download(self):
        self._dest(self.dir, "a").write_bytes(b"RIFF")
        drv = _DlDriver()
        self._run(drv)
        self.assertEqual(sorted(x[0] for x in drv.calls), ["b", "c"])
        a = self.s.exec(select(SunoCandidate).where(
            SunoCandidate.song_id == "a0000000-0000")).one()
        self.assertEqual(a.validation_status, "valid")
        self.assertTrue(any("Dùng lại WAV" in m for m in self.logs))

    def test_resume_reuses_wav_before_network_limits_and_waits(self):
        for letter in ("a", "b", "c"):
            self._dest(self.dir, letter).write_bytes(b"RIFF")
        drv = _DlDriver()
        with patch.object(ss, "_wait_newest_song_age") as age, \
                patch.object(ss, "cancellable_sleep") as sleep:
            ss._download_and_validate(self.s, self.batch, self.cfg, drv, 3, self.dir,
                                      lambda *a: None, self.logs.append, allowance=0)
        self.assertEqual(drv.calls, [])
        age.assert_not_called()
        sleep.assert_not_called()
        self.assertEqual(ss._count(self.s, self.batch, validation_status="valid"), 3)

    def test_existing_invalid_wav_is_downloaded_again(self):
        self.bad = {"a0000000"}
        self._dest(self.dir, "a").write_bytes(b"RIFF")
        drv = _DlDriver()
        with patch.object(ss, "_create_extra"):
            self._run(drv)
        self.assertIn("a0000000-0000", drv.calls)

    def test_browser_closed_after_file_written_keeps_file(self):
        class _Crash(_DlDriver):
            def download_wav(self, song_id, dest, timeout_sec=240):
                super().download_wav(song_id, dest, timeout_sec)
                if song_id.startswith("b"):
                    raise RuntimeError("Target page, context or browser has been closed")
                return str(dest)
        drv = _Crash()
        self._run(drv)          # reopen=None: không nhận file → sẽ ném _BrowserGaveUp
        self.assertEqual(sorted(x[0] for x in drv.calls), ["a", "b", "c"])
        b = self.s.exec(select(SunoCandidate).where(
            SunoCandidate.song_id == "b0000000-0000")).one()
        self.assertEqual(b.validation_status, "valid")
        self.assertTrue(any("WAV đã hoàn chỉnh" in m for m in self.logs))

    def test_browser_closed_before_file_written_still_reopens(self):
        class _Crash(_DlDriver):
            def download_wav(self, song_id, dest, timeout_sec=240):
                if song_id.startswith("b"):
                    raise RuntimeError("Target page, context or browser has been closed")
                return super().download_wav(song_id, dest, timeout_sec)
        with self.assertRaises(ss._BrowserGaveUp):
            self._run(_Crash())


class PlaylistSiblingTests(unittest.TestCase):
    def test_siblings_never_adjacent_including_round_junctions(self):
        tracks = _tracks(15)
        groups = {t.path: f"b1:p{i // 2 + 1}" for i, t in enumerate(tracks)}
        groups = {k: g for k, g in groups.items() if g != "b1:p8"}  # bài lẻ
        for seed in range(300):
            pl = generate_playlist(tracks, 120 * 60, 5, rng=random.Random(seed),
                                   groups=groups)
            self.assertGreaterEqual(sum(t.duration_seconds - 5 for t in pl), 120 * 60)
            for x, y in zip(pl, pl[1:]):
                gx, gy = groups.get(x.path), groups.get(y.path)
                self.assertFalse(gx is not None and gx == gy,
                                 f"seed {seed}: {x.path} cạnh {y.path}")
            # Mỗi vòng vẫn là hoán vị trọn vẹn + T+k (k = 7) vẫn giữ.
            for r in range(len(pl) // 15):
                self.assertEqual(len({t.path for t in pl[r * 15:(r + 1) * 15]}), 15)
            last = {}
            for i, t in enumerate(pl):
                if t.path in last:
                    self.assertGreater(i - last[t.path], 7, f"seed {seed}")
                last[t.path] = i

    def test_no_groups_keeps_old_order(self):
        tracks = _tracks(15)
        a = generate_playlist(tracks, 3600, 5, rng=random.Random(7))
        b = generate_playlist(tracks, 3600, 5, rng=random.Random(7), groups={})
        self.assertEqual([t.path for t in a], [t.path for t in b])

    def test_sibling_groups_from_db(self):
        with TemporaryDirectory(prefix="mix-groups-") as d:
            db = Path(d) / "app.db"
            eng = create_engine(f"sqlite:///{db}")
            SQLModel.metadata.create_all(eng)
            paths = [str(Path(d) / f"{x}.wav") for x in "abcdef"]
            with Session(eng) as s:
                p = Project(name="P")
                s.add(p); s.commit(); s.refresh(p)
                b = SunoBatch(project_id=p.id, idempotency_key="k")
                s.add(b); s.commit(); s.refresh(b)
                # a,b cùng req1; c = req2; d = Create lại prompt 2 (req5:p2);
                # e = req3 một mình; f không phải bài Suno.
                for path, req in zip(paths[:5], ("req1", "req1", "req2", "req5:p2", "req3")):
                    t = TrackRow(project_id=p.id, filename=Path(path).name, filepath=path,
                                 duration_seconds=200, sample_rate=48000, channels=2,
                                 format="WAV", is_lossy=False)
                    s.add(t); s.commit(); s.refresh(t)
                    s.add(SunoCandidate(batch_id=b.id, project_id=p.id, song_id=req + path,
                                        request_id=req, track_id=t.id))
                s.commit()
            eng.dispose()
            g = core_bridge.sibling_groups(str(db), paths)
            self.assertEqual(g[paths[0]], g[paths[1]])
            self.assertEqual(g[paths[2]], g[paths[3]])
            self.assertNotEqual(g[paths[0]], g[paths[2]])
            self.assertNotIn(paths[4], g)
            self.assertNotIn(paths[5], g)
            self.assertEqual(core_bridge.sibling_groups(str(Path(d) / "none.db"), paths), {})


if __name__ == "__main__":
    unittest.main()
