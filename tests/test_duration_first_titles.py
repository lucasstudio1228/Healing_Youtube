"""Ưu tiên DURATION + đặt tên bài trước Create (2026-12-09).

- tracks_for_duration / duration_overrides: số bài theo thời lượng mix.
- track_titles: tên không trùng (trong lô + sổ), txt cho YouTube, sidecar tên
  theo file WAV, mix dùng đúng tên đã đặt.
- _duration_autofill: hết lượt Create bù mà bài đã tải đủ thời lượng → đi tiếp.
Sổ tên được patch sang thư mục tạm; không gọi API (api_config=None/mock).
"""
import json
from pathlib import Path
import random
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlmodel import Session, SQLModel, create_engine, select  # noqa: E402

from backend.models import Project, SunoBatch, SunoCandidate  # noqa: E402
from backend.video import suno_service as ss  # noqa: E402
from backend.video import track_titles as tt  # noqa: E402


class _Tmp(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(prefix="dur-first-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        p = mock.patch.object(tt, "LEDGER", self.root / "used.json")
        p.start()
        self.addCleanup(p.stop)


class DurationTargetTest(unittest.TestCase):
    def test_tracks_for_duration(self):
        self.assertEqual(ss.tracks_for_duration(45, 5), 20)     # 2700/142
        self.assertEqual(ss.tracks_for_duration(60, 5), 26)
        self.assertEqual(ss.tracks_for_duration(1, 5), 1)
        self.assertEqual(ss.tracks_for_duration(600, 5), ss.MAX_DURATION_TRACKS)

    def test_overrides_replace_fixed_15(self):
        proj = Project(name="x", mix_duration_minutes=60, mix_crossfade_seconds=5)
        ov = ss.duration_overrides(proj, {"target_tracks": 15, "max_create_actions": 8})
        self.assertEqual(ov["target_tracks"], 26)
        self.assertNotIn("max_create_actions", ov)
        cfg = ss.resolve_batch_config(ov)
        self.assertEqual(cfg["target_tracks"], 26)
        self.assertEqual(cfg["max_create_actions"], 13)    # giữ cả 2 bài/lượt


class TrackTitlesTest(_Tmp):
    def test_plan_unique_and_ledger_avoids_repeats(self):
        a, src = tt.plan_titles(30, {"title": "A"}, None, rng=random.Random(1))
        self.assertEqual(src, "rule-based")
        self.assertEqual(len(a), 30)
        self.assertEqual(len({tt._norm(n) for n in a}), 30)
        b, _ = tt.plan_titles(30, {"title": "B"}, None, rng=random.Random(1))
        self.assertFalse({tt._norm(n) for n in a} & {tt._norm(n) for n in b})
        self.assertEqual(len(json.loads((self.root / "used.json").read_text(
            encoding="utf-8"))), 60)

    def test_ai_names_deduped_and_topped_up(self):
        api = mock.Mock()
        api.is_configured.return_value = True
        with mock.patch.object(tt, "_ask_model",
                               return_value=["Amber Letters", "amber letters!", "Rain Steps"]):
            names, src = tt.plan_titles(4, {}, api, rng=random.Random(2))
        self.assertEqual(names[:2], ["Amber Letters", "Rain Steps"])
        self.assertEqual(len(names), 4)
        self.assertEqual(src, "AI + rule-based")

    def test_txt_and_sidecar_roundtrip(self):
        p = tt.write_plan_txt(self.root / "proj", "Rain Café", ["One", "Two"])
        txt = p.read_text(encoding="utf-8")
        self.assertIn("1. One", txt)
        self.assertIn("2. Two", txt)
        folder = self.root / "proj" / "suno_tracks"
        tt.assign(folder, {"a.wav": "One"})
        tt.assign(folder, {"b.wav": "Two"})
        got = tt.titles_for_paths([str(folder / "a.wav"), str(folder / "b.wav"),
                                   str(folder / "c.wav")])
        self.assertEqual(got, {str(folder / "a.wav"): "One", str(folder / "b.wav"): "Two"})
        out = tt.write_timestamped_txt(self.root / "proj", "Rain Café",
                                       [{"start_seconds": 0, "name": "One"},
                                        {"start_seconds": 3725.4, "name": "Two"}])
        lines = out.read_text(encoding="utf-8").splitlines()
        self.assertIn("00:00 One", lines)
        self.assertIn("1:02:05 Two", lines)


class DurationAutofillTest(_Tmp):
    def setUp(self):
        super().setUp()
        self.engine = create_engine(f"sqlite:///{self.root / 'db.sqlite'}")
        SQLModel.metadata.create_all(self.engine)
        self.addCleanup(self.engine.dispose)
        staging = self.root / "st"
        staging.mkdir()
        with Session(self.engine) as s:
            proj = Project(name="P", mix_duration_minutes=9, mix_crossfade_seconds=5)
            s.add(proj); s.commit(); s.refresh(proj)
            self.pid = proj.id
            b = SunoBatch(project_id=proj.id, idempotency_key="k", phase=ss.DOWNLOADING,
                          target_tracks=6, create_actions_used=8, staging_dir=str(staging),
                          config_json="{}")
            s.add(b); s.commit(); s.refresh(b)
            self.bid = b.id
            for i, (st, d) in enumerate([("valid", 150), ("valid", 160), ("invalid", 110),
                                         ("invalid", 115), ("invalid", 100)]):
                w = staging / f"{i}.wav"
                w.write_bytes(b"RIFF")
                s.add(SunoCandidate(batch_id=b.id, project_id=proj.id, song_id=f"s{i}",
                                    request_id=f"r{i}", selected=st == "valid",
                                    validation_status=st, wav_path=str(w),
                                    verified_duration_seconds=d,
                                    validation_error=None if st == "valid"
                                    else f"Quá ngắn: {d}s < tối thiểu 120s."))
            s.commit()

    def _cfg(self, extra):
        return {"max_create_actions": 3, "max_replacement_creates": extra}

    def test_exhausted_and_enough_with_shorts_continues(self):
        with Session(self.engine) as s:
            b = s.get(SunoBatch, self.bid)
            ok = ss._duration_autofill(s, b, self._cfg(5), lambda m: None)
            self.assertTrue(ok)
            n = len(s.exec(select(SunoCandidate).where(
                SunoCandidate.selected == True,              # noqa: E712
                SunoCandidate.validation_status == "valid")).all())
        # cần 540 s: 142+152 = 294 → +107 +102 +92 = 595 ≥ 540 → đủ, dùng 5 bài.
        self.assertEqual(n, 5)

    def test_budget_left_waits_for_more_creates(self):
        with Session(self.engine) as s:
            b = s.get(SunoBatch, self.bid)
            self.assertFalse(ss._duration_autofill(s, b, self._cfg(20), lambda m: None))

    def test_not_enough_even_with_shorts_stops(self):
        with Session(self.engine) as s:
            p = s.get(Project, self.pid)
            p.mix_duration_minutes = 60
            s.add(p); s.commit()
            b = s.get(SunoBatch, self.bid)
            self.assertFalse(ss._duration_autofill(s, b, self._cfg(5), lambda m: None))


if __name__ == "__main__":
    unittest.main()
