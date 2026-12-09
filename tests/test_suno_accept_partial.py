"""Lô Suno dừng vì thiếu bài (Suno trả bài QUÁ NGẮN, hết lượt Create bù) →
«Dùng N bài đã có → Mix tiếp» (2026-12-08): import đúng các WAV hợp lệ rồi
chạy Mix như luồng thường, KHÔNG mở trình duyệt/Create. Thông báo dừng nói rõ
Resume không giúp được. DB SQLite tạm + mock import/mix — không tốn credit,
không chạm backend :8000."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent))

from fastapi.testclient import TestClient  # noqa: E402
from sqlmodel import Session, SQLModel, create_engine, select  # noqa: E402

from backend.models import Project, SunoBatch, SunoCandidate  # noqa: E402
from backend.video import suno_service as ss  # noqa: E402


def _cfg(**kw):
    cfg = {"target_tracks": 15, "max_create_actions": 8, "max_replacement_creates": 5,
           "minimum_duration_seconds": 120, "audio_only": True,
           "auto_continue_workflow": True}
    cfg.update(kw)
    return cfg


class _Base(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(prefix="suno-accept-partial-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.engine = create_engine(f"sqlite:///{self.root / 'db.sqlite'}")
        SQLModel.metadata.create_all(self.engine)
        self.addCleanup(self.engine.dispose)
        p = mock.patch.object(ss, "engine", self.engine)
        p.start()
        self.addCleanup(p.stop)
        staging = self.root / "staging"
        staging.mkdir()
        with Session(self.engine) as s:
            proj = Project(name="Harp Cafe")
            s.add(proj); s.commit(); s.refresh(proj)
            self.pid = proj.id
            b = SunoBatch(project_id=proj.id, idempotency_key="k",
                          phase=ss.WAITING_FOR_HUMAN, target_tracks=15,
                          create_actions_used=13, staging_dir=str(staging),
                          config_json=json.dumps(_cfg()))
            s.add(b); s.commit(); s.refresh(b)
            self.bid = b.id
            # 3 bài hợp lệ (2 đã chọn + 1 bài dư hợp lệ) + 4 bài quá ngắn.
            for i, (status, sel) in enumerate([("valid", True), ("valid", True),
                                               ("valid", False)]):
                wav = staging / f"ok{i}.wav"
                wav.write_bytes(b"RIFF")
                s.add(SunoCandidate(batch_id=b.id, project_id=proj.id, song_id=f"ok{i}", request_id=f"req{i}",
                                    selected=sel, is_spare=not sel,
                                    validation_status=status, wav_path=str(wav),
                                    verified_duration_seconds=150 + i))
            for i in range(4):
                s.add(SunoCandidate(batch_id=b.id, project_id=proj.id, song_id=f"short{i}",
                                    request_id=f"req{10 + i}", selected=False,
                                    validation_status="invalid",
                                    validation_error=f"Quá ngắn: {90 + i}s < 120s"))
            s.commit()


class ShortfallMessageTest(_Base):
    def test_exhausted_and_short_says_resume_will_not_help(self):
        with Session(self.engine) as s:
            b = s.get(SunoBatch, self.bid)
            msg = ss._shortfall_message(s, b, _cfg(), 2, 15)
        self.assertIn("hết 5 lượt", msg)
        self.assertIn("QUÁ NGẮN", msg)
        self.assertIn("Dùng 2 bài đã có", msg)
        self.assertNotIn("bấm Resume để tải lại", msg)

    def test_budget_left_keeps_resume_hint(self):
        with Session(self.engine) as s:
            b = s.get(SunoBatch, self.bid)
            b.create_actions_used = 9
            msg = ss._shortfall_message(s, b, _cfg(), 2, 15)
        self.assertIn("bấm Resume để tải lại", msg)


class AcceptPartialTest(_Base):
    def test_imports_valid_tracks_and_starts_audio_only_mix(self):
        imported = []

        def fake_import(session, batch, log):
            rows = session.exec(select(SunoCandidate).where(
                SunoCandidate.batch_id == batch.id, SunoCandidate.selected == True,  # noqa: E712
                SunoCandidate.validation_status == "valid")).all()
            imported.extend(sorted(c.song_id for c in rows))
            return len(rows)

        mix = mock.Mock(return_value=77)
        msgs = []
        with mock.patch.object(ss, "_import_validated_tracks", fake_import), \
                mock.patch("backend.routers.mixes.start_mix_for_project", mix):
            out = ss.accept_partial_tracks(self.pid, lambda m, p: msgs.append(m))
        self.assertEqual(imported, ["ok0", "ok1", "ok2"])      # bài dư hợp lệ cũng dùng
        mix.assert_called_once_with(self.pid, force_video=False, skip_video=True)
        self.assertEqual(out["phase"], ss.COMPLETED)
        with Session(self.engine) as s:
            b = s.get(SunoBatch, self.bid)
            self.assertEqual(b.phase, ss.COMPLETED)
            self.assertIsNone(b.lock_token)
            short = s.exec(select(SunoCandidate).where(
                SunoCandidate.song_id == "short0")).one()
            self.assertFalse(short.selected)
        log = (Path(self.root / "staging" / "_suno.log")).read_text(encoding="utf-8")
        self.assertIn("0 credit", log)

    def test_short_tracks_fill_mix_duration_longest_first(self):
        """Ưu tiên duration (2026-12-09): 3 bài hợp lệ (~451 s) < mix 10' →
        thêm bài ngắn đã tải, dài nhất trước, tới khi đủ; bài < 60 s bỏ."""
        staging = self.root / "staging"
        with Session(self.engine) as s:
            proj = s.get(Project, self.pid)
            proj.mix_duration_minutes = 10.0
            proj.mix_crossfade_seconds = 5.0
            s.add(proj)
            for i, d in enumerate([110, 95, 50, 117, 100, 90]):
                wav = staging / f"sh{i}.wav"
                wav.write_bytes(b"RIFF")
                s.add(SunoCandidate(batch_id=self.bid, project_id=self.pid,
                                    song_id=f"sh{i}", request_id=f"r{20 + i}",
                                    selected=False, validation_status="invalid",
                                    validation_error=f"Quá ngắn: {d}s < tối thiểu 120s.",
                                    wav_path=str(wav), verified_duration_seconds=d))
            s.commit()
        imported = []

        def fake_import(session, batch, log):
            rows = session.exec(select(SunoCandidate).where(
                SunoCandidate.batch_id == batch.id, SunoCandidate.selected == True,  # noqa: E712
                SunoCandidate.validation_status == "valid")).all()
            imported.extend(c.song_id for c in rows)
            return len(rows)

        with mock.patch.object(ss, "_import_validated_tracks", fake_import),                 mock.patch("backend.routers.mixes.start_mix_for_project",
                           mock.Mock(return_value=1)):
            ss.accept_partial_tracks(self.pid, lambda m, p: None)
        # 3 bài hợp lệ: 150+151+152 − 3×8 = 429 s; cần 600 s →
        # +117 (109) +110 (102) = 640 ≥ 600 → dừng; 50 s không bao giờ dùng.
        self.assertEqual(sorted(imported), ["ok0", "ok1", "ok2", "sh0", "sh3"])
        with Session(self.engine) as s:
            sh = s.exec(select(SunoCandidate).where(SunoCandidate.song_id == "sh3")).one()
            self.assertIn("ĐỦ thời lượng", sh.validation_error)

    def test_no_valid_tracks_raises(self):
        with Session(self.engine) as s:
            for c in s.exec(select(SunoCandidate)).all():
                c.validation_status = "invalid"
                s.add(c)
            s.commit()
        with self.assertRaises(ss.SunoError):
            ss.accept_partial_tracks(self.pid, lambda m, p: None)

    def test_terminal_batch_raises(self):
        with Session(self.engine) as s:
            b = s.get(SunoBatch, self.bid)
            b.phase = ss.COMPLETED
            s.add(b); s.commit()
        with self.assertRaises(ss.SunoError):
            ss.accept_partial_tracks(self.pid, lambda m, p: None)


class AcceptPartialEndpointTest(_Base):
    def setUp(self):
        super().setUp()
        from backend.database import get_session
        from backend.main import app

        def _session():
            with Session(self.engine) as s:
                yield s
        app.dependency_overrides[get_session] = _session
        self.addCleanup(app.dependency_overrides.clear)
        self.jm = mock.MagicMock()
        self.jm.is_busy.return_value = False
        self.jm.get.return_value = None
        for p in (mock.patch("backend.routers.suno.video_job_manager", self.jm),
                  mock.patch("backend.video.job_manager.video_job_manager", self.jm)):
            p.start()
            self.addCleanup(p.stop)
        self.client = TestClient(app)

    def test_submits_accept_partial_job(self):
        with mock.patch("backend.routers.suno._guard_busy", return_value=""):
            r = self.client.post(f"/api/projects/{self.pid}/suno/accept-partial")
        self.assertEqual(r.status_code, 200, r.text)
        args, _ = self.jm.submit.call_args
        self.assertEqual(args[:3], (self.pid, "suno", ss.accept_partial_tracks))

    def test_rejects_completed_batch(self):
        with Session(self.engine) as s:
            b = s.get(SunoBatch, self.bid)
            b.phase = ss.COMPLETED
            s.add(b); s.commit()
        with mock.patch("backend.routers.suno._guard_busy", return_value=""):
            r = self.client.post(f"/api/projects/{self.pid}/suno/accept-partial")
        self.assertEqual(r.status_code, 409)
        self.jm.submit.assert_not_called()


if __name__ == "__main__":
    unittest.main()
