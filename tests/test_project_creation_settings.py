"""2026-11-30: thông số Suno (model, số track, thời lượng…) + Mix Settings (duration,
crossfade, sample rate, bit depth) chọn NGAY khi tạo project / lô, lưu theo project
và được chuỗi tự động dùng lại. DB tạm, mọi job/AI/trình duyệt đều mock."""
import json
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from sqlmodel import Session, SQLModel, create_engine, select

from backend import project_settings as ps
from backend.models import Project, Track
from backend.video import config


class NormalizeTests(unittest.TestCase):
    def test_suno_settings_cleanup(self):
        got = ps.normalize_suno_settings(json.dumps({
            "preferred_model": " v6 ", "target_tracks": "16", "junk": 1,
            "preferred_duration_seconds_min": 300, "preferred_duration_seconds_max": 180,
            "allow_model_fallback": 0, "minimum_duration_seconds": None}))
        self.assertEqual(got, {"preferred_model": "v6", "target_tracks": 16,
                               "preferred_duration_seconds_min": 180,
                               "preferred_duration_seconds_max": 300,
                               "allow_model_fallback": False})
        self.assertEqual(ps.normalize_suno_settings("không phải json"), {})
        self.assertEqual(ps.dump_suno_settings({}), "")

    def test_batch_overrides_drop_auto_continue_and_cap_downloads(self):
        proj = Project(name="P", suno_settings=json.dumps(
            {"target_tracks": 16, "auto_continue_workflow": False}))
        ov = ps.suno_overrides(proj, for_batch=True)
        self.assertEqual(ov, {"target_tracks": 16, "max_new_song_downloads": 16})
        self.assertEqual(ps.suno_overrides(Project(name="old")), {})

    def test_format_normalize(self):
        self.assertEqual(ps.normalize_sample_rate(96000), 96000)
        self.assertEqual(ps.normalize_sample_rate(12345), 0)
        self.assertEqual(ps.normalize_bit_depth(24), 24)
        self.assertEqual(ps.normalize_bit_depth("x"), 32)


class _TempDb(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(prefix="create-settings-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.engine = create_engine(f"sqlite:///{self.root / 's.sqlite'}")
        SQLModel.metadata.create_all(self.engine)
        self.addCleanup(self.engine.dispose)


class ApiTests(_TempDb):
    def setUp(self):
        super().setUp()
        from fastapi.testclient import TestClient
        from backend.database import get_session
        from backend.main import app

        def _session():
            with Session(self.engine) as s:
                yield s
        app.dependency_overrides[get_session] = _session
        self.addCleanup(app.dependency_overrides.clear)
        p = mock.patch.object(config, "MEDIA_ROOT", self.root / "media")
        p.start()
        self.addCleanup(p.stop)
        self.client = TestClient(app)

    def test_create_project_with_suno_and_mix_settings(self):
        r = self.client.post("/api/projects", json={
            "name": "Rain Piano", "instrument": "Piano", "music_style": "Lofi",
            "video_style": "2d",
            "suno_settings": {"preferred_model": "v5", "target_tracks": 16,
                              "preferred_duration_seconds_min": 200,
                              "preferred_duration_seconds_max": 280,
                              "minimum_duration_seconds": 150,
                              "allow_model_fallback": True,
                              "auto_continue_workflow": False},
            "mix_duration_minutes": 90, "mix_crossfade_seconds": 8,
            "mix_sample_rate": 96000, "mix_bit_depth": 24})
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["suno_settings"]["preferred_model"], "v5")
        self.assertEqual(body["suno_settings"]["target_tracks"], 16)
        self.assertFalse(body["suno_settings"]["auto_continue_workflow"])
        self.assertEqual((body["mix_duration_minutes"], body["mix_crossfade_seconds"],
                          body["mix_sample_rate"], body["mix_bit_depth"]), (90, 8, 96000, 24))
        # Sửa ở tab Mix/Suno → lưu lại.
        r = self.client.patch(f"/api/projects/{body['id']}", json={
            "mix_sample_rate": 48000, "mix_bit_depth": 32,
            "suno_settings": {"preferred_model": "v6", "target_tracks": 15}})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["mix_sample_rate"], 48000)
        self.assertEqual(r.json()["suno_settings"], {"preferred_model": "v6",
                                                     "target_tracks": 15})

    def test_invalid_values_rejected_and_defaults_for_old_projects(self):
        r = self.client.post("/api/projects", json={"name": "X", "mix_bit_depth": 16})
        self.assertEqual(r.status_code, 422)
        r = self.client.post("/api/projects", json={"name": "Old style"})
        body = r.json()
        self.assertEqual((body["suno_settings"], body["mix_sample_rate"],
                          body["mix_bit_depth"], body["mix_crossfade_seconds"]),
                         ({}, 0, 32, 5.0))


class AutoChainTests(_TempDb):
    def test_auto_mix_uses_project_format(self):
        from backend.routers import mixes
        with Session(self.engine) as s:
            p = Project(name="P", mix_duration_minutes=60, mix_crossfade_seconds=7,
                        mix_sample_rate=88200, mix_bit_depth=24)
            s.add(p); s.commit(); s.refresh(p)
            for i in range(15):
                s.add(Track(project_id=p.id, filename=f"{i}.wav", filepath=f"{i}.wav",
                            duration_seconds=200, sample_rate=48000, channels=2,
                            format="WAV", is_lossy=False))
            s.commit()
            pid = p.id
        seen = {}

        def submit(session, project_id, data, tracks, **kw):
            seen["data"] = data
            return mock.Mock(id=1)
        with mock.patch.object(mixes, "engine", self.engine), \
                mock.patch.object(mixes.job_manager, "is_busy", return_value=False), \
                mock.patch.object(mixes, "_submit_mix_job", side_effect=submit):
            mixes.start_mix_for_project(pid)
        d = seen["data"]
        self.assertEqual((d.duration_minutes, d.crossfade_seconds, d.sample_rate, d.bit_depth),
                         (60, 7, 88200, 24))

    def test_batch_rows_store_settings(self):
        from backend import batch_service as bs
        ideas = [{"project_name": "A", "description": "", "video_idea": "v",
                  "suno_idea": "s"}]
        extra = {"mix_crossfade_seconds": 6.0, "mix_sample_rate": 48000,
                 "mix_bit_depth": 24,
                 "suno_settings": ps.dump_suno_settings({"target_tracks": 16})}
        with mock.patch.object(bs, "engine", self.engine), \
                mock.patch.object(threading.Thread, "start"), \
                mock.patch.object(bs, "get_batch", return_value={"ok": 1}):
            bs._create_batch_rows(ideas, 1, "Piano", "Lofi", "2d", "", "", 16, 8, 100.0,
                                  project_extra=extra)
        with Session(self.engine) as s:
            p = s.exec(select(Project)).one()
            self.assertEqual((p.mix_crossfade_seconds, p.mix_sample_rate, p.mix_bit_depth),
                             (6.0, 48000, 24))
            self.assertEqual(json.loads(p.suno_settings), {"target_tracks": 16})
            self.assertEqual(p.mix_duration_minutes, 100.0)


class MigrationTests(unittest.TestCase):
    def test_m019_adds_columns(self):
        import sqlite3
        from backend import migrations
        with TemporaryDirectory(prefix="m019-") as d:
            db = Path(d) / "app.db"
            conn = sqlite3.connect(db)
            conn.execute("CREATE TABLE project (id INTEGER PRIMARY KEY, name TEXT)")
            conn.commit(); conn.close()
            with mock.patch.object(migrations, "DB_PATH", db):
                migrations.migrate_add_project_creation_settings()
                migrations.migrate_add_project_creation_settings()   # chạy lại an toàn
            conn = sqlite3.connect(db)
            cols = {r[1] for r in conn.execute("PRAGMA table_info(project)")}
            conn.close()
            self.assertTrue({"mix_sample_rate", "mix_bit_depth", "suno_settings"} <= cols)


if __name__ == "__main__":
    unittest.main()
