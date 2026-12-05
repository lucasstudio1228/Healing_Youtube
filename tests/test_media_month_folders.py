"""Thư mục project chia theo tháng + ngày ở đầu tên (2026-11-30, theo Cover nhạc).

media/<YYYY-MM>/<YYYY-MM-DD tên (#id)>; project cũ vẫn tìm thấy đúng chỗ cũ;
«Sắp xếp thư mục» dời project cũ về chỗ mới + sửa đường dẫn trong DB. Chỉ dùng
DB/thư mục tạm."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from sqlmodel import Session, SQLModel, create_engine, select

from backend.models import Project, Track, YoutubeUpload
from backend.project_rename import backup_db, organize_media, rename_project
from backend.video import config as vconfig

# Giữa trưa UTC → cùng ngày ở mọi múi giờ từ UTC-11 đến UTC+11.
WHEN = datetime(2026, 11, 15, 12, 0, tzinfo=timezone.utc)


class LayoutTests(unittest.TestCase):
    def test_new_project_goes_to_month_folder_with_date(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.assertEqual(root / "2026-11" / "2026-11-15 Starlit Lake (#5)",
                             vconfig.project_dir(5, "Starlit Lake", root=root,
                                                 created_at=WHEN))
            naive = WHEN.replace(tzinfo=None)      # SQLite trả giờ UTC không múi giờ
            self.assertEqual("2026-11", vconfig.month_folder(naive))

    def test_unknown_created_at_outside_app_root_stays_flat(self):
        """Thư mục tạm/test (không phải media thật) → không tra DB thật, giữ chỗ cũ."""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.assertEqual(root / "X (#5)", vconfig.project_dir(5, "X", root=root))
            with patch.object(vconfig, "MEDIA_ROOT", root):
                self.assertEqual(root / "X (#5)" / "images", vconfig.images_dir(5, "X"))

    def test_finds_existing_folder_anywhere_and_by_exact_id(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            month = root / "2026-10"
            (month / "2026-10-01 Ten Cu (#90)").mkdir(parents=True)
            (month / "2026-10-02 Ten Cu (#9)").mkdir()
            # Tên project đã đổi vẫn khớp nhờ đuôi (#id); #9 không nhận nhầm #90.
            self.assertEqual(month / "2026-10-02 Ten Cu (#9)",
                             vconfig.project_dir(9, "Ten Moi", root=root, created_at=WHEN))
            (root / "Cu (#3)").mkdir()             # project cũ nằm thẳng trong media/
            self.assertEqual(root / "Cu (#3)",
                             vconfig.project_dir(3, "Cu", root=root, created_at=WHEN))
            (root / "Ten Truoc Khi Doi (#4)").mkdir()   # thư mục phẳng mang tên cũ
            self.assertEqual(root / "Ten Truoc Khi Doi (#4)",
                             vconfig.project_dir(4, "Ten Sau", root=root, created_at=WHEN))

    def test_rename_keeps_date_prefix(self):
        self.assertEqual("2026-11-15 Moi (#4)",
                         vconfig.renamed_folder_name("2026-11-15 Cu (#4)", "Moi", 4))
        self.assertEqual("Moi (#4)", vconfig.renamed_folder_name("Cu (#4)", "Moi", 4))

    def test_cleanup_and_orphans_see_month_folders(self):
        from backend.project_cleanup import CleanupRoots, owned_paths
        from backend.storage_maintenance import _scan_orphans
        with tempfile.TemporaryDirectory() as d:
            roots = CleanupRoots(Path(d))
            folder = roots.media / "2026-11" / "2026-11-15 Bai (#7)"
            folder.mkdir(parents=True)
            (roots.media / "2026-11" / "2026-11-15 Khac (#70)").mkdir()
            self.assertEqual([folder], [p for _r, p in owned_paths(7, "Bai", roots)])
            orphans = {i.project_id for i in _scan_orphans({7}, roots)}
            self.assertEqual({70}, orphans)


class OrganizeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="mixer-organize-test-")
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.media = self.tmp / "media"
        self.engine = create_engine(f"sqlite:///{self.tmp / 't.sqlite'}")
        SQLModel.metadata.create_all(self.engine)
        self.addCleanup(self.engine.dispose)
        self.s = Session(self.engine)
        self.addCleanup(self.s.close)
        self.video = SimpleNamespace(_lock=threading.Lock(), _jobs={})
        p = patch("backend.project_cleanup._managers", return_value=(
            SimpleNamespace(_lock=threading.Lock(), _jobs={}),
            SimpleNamespace(_lock=threading.Lock(), _statuses={}, _futures={}),
            self.video))
        p.start()
        self.addCleanup(p.stop)

    def _project(self, pid, name, folder):
        self.s.add(Project(id=pid, name=name, created_at=WHEN))
        (folder / "suno_tracks").mkdir(parents=True)
        (folder / "suno_tracks" / "a.wav").write_bytes(b"x")
        (folder / "final").mkdir()
        self.s.add(Track(project_id=pid, filename="a.wav", duration_seconds=1,
                         sample_rate=1, channels=2, format="WAV", is_lossy=False,
                         filepath=str(folder / "suno_tracks" / "a.wav")))
        self.s.add(YoutubeUpload(project_id=pid, profile_id="x",
                                 video_path=str(folder / "final" / "final.mp4")))
        self.s.commit()

    def test_moves_old_folders_and_db_paths(self):
        self._project(1, "Rat Cu", self.media / "Rat Cu (#1)")
        self._project(2, "Hai", self.media / "Hai (#2)")
        self.s.add(Project(id=3, name="Chua Co File", created_at=WHEN))
        self.s.commit()
        old_wav = str(self.media / "Rat Cu (#1)" / "suno_tracks" / "a.wav")
        (self.media / "Rat Cu (#1)" / "track_qc.json").write_text(
            json.dumps({"tracks": {"1": {"path": old_wav}}}), encoding="utf-8")
        out = organize_media(self.s, media_root=self.media)
        self.assertEqual(2, len(out["moved"]))
        self.assertEqual((0, 1, []), (out["already"], out["no_files"], out["skipped"]))
        new1 = self.media / "2026-11" / "2026-11-15 Rat Cu (#1)"
        new2 = self.media / "2026-11" / "2026-11-15 Hai (#2)"
        self.assertTrue((new1 / "suno_tracks" / "a.wav").is_file())
        self.assertTrue((new2 / "suno_tracks" / "a.wav").is_file())
        self.assertFalse((self.media / "Rat Cu (#1)").exists())
        paths = {t.project_id: t.filepath for t in self.s.exec(select(Track)).all()}
        self.assertEqual(str(new1 / "suno_tracks" / "a.wav"), paths[1])
        self.assertEqual(str(new2 / "suno_tracks" / "a.wav"), paths[2])
        videos = {u.project_id: u.video_path for u in self.s.exec(select(YoutubeUpload)).all()}
        self.assertEqual(str(new1 / "final" / "final.mp4"), videos[1])
        qc = json.loads((new1 / "track_qc.json").read_text(encoding="utf-8"))
        self.assertEqual(str(new1 / "suno_tracks" / "a.wav"), qc["tracks"]["1"]["path"])
        # Chạy lại: không dời gì nữa.
        again = organize_media(self.s, media_root=self.media)
        self.assertEqual(([], 2), (again["moved"], again["already"]))
        # Đổi tên sau khi đã xếp: vẫn giữ ngày ở đầu, nằm nguyên tháng.
        p1 = self.s.get(Project, 1)
        rename_project(self.s, p1, "Ten Moi", media_root=self.media)
        renamed = self.media / "2026-11" / "2026-11-15 Ten Moi (#1)"
        self.assertTrue(renamed.is_dir())
        self.assertEqual(str(renamed / "suno_tracks" / "a.wav"),
                         self.s.exec(select(Track).where(Track.project_id == 1)).one().filepath)

    def test_trashed_project_untouched(self):
        self._project(1, "Da Xoa", self.media / "Da Xoa (#1)")
        p = self.s.get(Project, 1)
        p.deleted_at = WHEN
        self.s.add(p)
        self.s.commit()
        out = organize_media(self.s, media_root=self.media)
        self.assertEqual([], out["moved"])
        self.assertTrue((self.media / "Da Xoa (#1)").is_dir())

    def test_busy_project_is_skipped_others_moved(self):
        self._project(1, "Dang Chay", self.media / "Dang Chay (#1)")
        self._project(2, "Ranh", self.media / "Ranh (#2)")
        self.video._jobs[1] = SimpleNamespace(status="running")
        out = organize_media(self.s, media_root=self.media)
        self.assertEqual([2], [m["id"] for m in out["moved"]])
        self.assertEqual([1], [m["id"] for m in out["skipped"]])
        self.assertTrue((self.media / "Dang Chay (#1)").is_dir())

    def test_brief_access_denied_is_retried(self):
        """Ngay sau khi xử lý, Defender/tool còn đọc file mới vài giây → Windows
        từ chối đổi tên tạm thời. Phải thử lại chứ không bỏ qua cả project."""
        from backend import project_rename as PR
        self._project(1, "Moi Xong", self.media / "Moi Xong (#1)")
        real, calls = os.rename, []

        def flaky(a, b):
            calls.append(1)
            if len(calls) <= 2:
                raise PermissionError(5, "Access is denied")
            return real(a, b)
        with patch.object(PR, "RENAME_RETRY_DELAYS", (0, 0, 0)), \
                patch.object(PR.os, "rename", side_effect=flaky):
            out = organize_media(self.s, media_root=self.media)
        self.assertEqual([1], [m["id"] for m in out["moved"]])
        self.assertEqual(3, len(calls))

    @unittest.skipUnless(os.name == "nt", "khoá file kiểu Windows")
    def test_file_really_open_is_named_in_reason(self):
        from backend import project_rename as PR
        self._project(1, "Dang Mo", self.media / "Dang Mo (#1)")
        held = open(self.media / "Dang Mo (#1)" / "suno_tracks" / "a.wav", "rb")
        self.addCleanup(held.close)
        with patch.object(PR, "RENAME_RETRY_DELAYS", (0,)):
            out = organize_media(self.s, media_root=self.media)
        self.assertEqual([], out["moved"])
        self.assertIn("a.wav", out["skipped"][0]["reason"])
        self.assertTrue((self.media / "Dang Mo (#1)").is_dir())
        held.close()
        self.assertEqual(1, len(organize_media(self.s, media_root=self.media)["moved"]))

    def test_backup_db_copies_and_keeps_latest(self):
        self._project(1, "A", self.media / "A (#1)")
        self.assertTrue(Path(backup_db(self.s, keep=2)).is_file())
        folder = self.tmp / "backups"
        for i in range(3):
            (folder / f"t.sqlite.before-organize.2000010{i}-000000.bak").write_bytes(b"x")
        backup_db(self.s, keep=2)
        self.assertEqual(2, len(list(folder.glob("t.sqlite.before-organize.*.bak"))))
        import sqlite3
        newest = sorted(folder.glob("*.bak"))[-1]
        c = sqlite3.connect(newest)
        try:
            self.assertEqual(1, c.execute("select count(*) from track").fetchone()[0])
        finally:
            c.close()


class OrganizeEndpointTests(unittest.TestCase):
    def test_refused_while_tasks_or_batch_run(self):
        from fastapi import HTTPException
        from backend.routers import projects as R
        with patch("backend.routers.tasks.active_tasks", return_value={"tasks": [{"x": 1}]}), \
                patch("backend.project_rename.organize_media") as org:
            with self.assertRaises(HTTPException) as cm:
                R.organize_folders(session=None)
        self.assertEqual(409, cm.exception.status_code)
        with patch("backend.routers.tasks.active_tasks", return_value={"tasks": []}), \
                patch("backend.batch_service._active_batch_key", return_value="k"):
            with self.assertRaises(HTTPException):
                R.organize_folders(session=None)
        org.assert_not_called()

    def test_runs_with_backup_when_idle(self):
        from backend.routers import projects as R
        with patch("backend.routers.tasks.active_tasks", return_value={"tasks": []}), \
                patch("backend.batch_service._active_batch_key", return_value=None), \
                patch("backend.project_rename.backup_db", return_value="b.bak") as bk, \
                patch("backend.project_rename.organize_media",
                      return_value={"moved": [], "already": 0, "no_files": 0,
                                    "skipped": []}) as org:
            res = R.organize_folders(session="S")
        bk.assert_called_once_with("S")
        org.assert_called_once_with("S")
        self.assertEqual("b.bak", res["db_backup"])


if __name__ == "__main__":
    unittest.main()
