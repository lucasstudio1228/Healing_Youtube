"""Cài đặt → «Mở trình duyệt Suno & kiểm tra» (2026-12-08): chạy như job video
id 0 kind «browser-suno» (suno_selfcheck.run_login_and_check), chặn khi worker
bận, đóng = huỷ, trạng thái đọc kết quả kiểm tra selector gần nhất. Job manager
được MOCK — không mở trình duyệt thật, không chạm backend :8000."""
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from backend.video import suno_selfcheck  # noqa: E402


class SunoBrowserSettingsEndpointTest(unittest.TestCase):
    def setUp(self):
        from backend.main import app
        self.jm = mock.MagicMock()
        self.jm.is_busy.return_value = False
        self.jm.get.return_value = None
        p = mock.patch("backend.video.job_manager.video_job_manager", self.jm)
        p.start()
        self.addCleanup(p.stop)
        saved = dict(suno_selfcheck._LAST_CHECK)
        suno_selfcheck._LAST_CHECK.clear()
        self.addCleanup(lambda: (suno_selfcheck._LAST_CHECK.clear(),
                                 suno_selfcheck._LAST_CHECK.update(saved)))
        self.client = TestClient(app)

    def test_status_closed_without_job(self):
        body = self.client.get("/api/settings/suno-browser").json()
        self.assertFalse(body["open"])
        self.assertIsNone(body["status"])
        self.assertIsNone(body["logged_in"])

    def test_open_submits_job_zero_and_guards_busy(self):
        r = self.client.post("/api/settings/suno-browser/open")
        self.assertEqual(r.status_code, 200)
        args, _kw = self.jm.submit.call_args
        self.assertEqual(args[0], 0)
        self.assertEqual(args[1], "browser-suno")
        self.assertIs(args[2], suno_selfcheck.run_login_and_check)
        self.jm.submit.reset_mock()
        self.jm.is_busy.return_value = True
        r = self.client.post("/api/settings/suno-browser/open")
        self.assertEqual(r.status_code, 409)
        self.jm.submit.assert_not_called()

    def test_status_open_and_summary(self):
        self.jm.get.return_value = mock.Mock(kind="browser-suno", status="running",
                                             message="Đang chờ đăng nhập", error=None)
        suno_selfcheck._store(0, {"logged_in": True, "checked_at": "2026-12-08 12:00:00",
                                  "summary": {"page_ok": 5, "page_total": 6,
                                              "healed": [], "missing": ["lyrics"]}})
        body = self.client.get("/api/settings/suno-browser").json()
        self.assertTrue(body["open"])
        self.assertTrue(body["logged_in"])
        self.assertEqual(body["summary"]["missing"], ["lyrics"])
        self.assertEqual(body["message"], "Đang chờ đăng nhập")

    def test_chatgpt_job_is_not_suno_window(self):
        self.jm.get.return_value = mock.Mock(kind="browser-chatgpt", status="running",
                                             message="x", error=None)
        self.assertFalse(self.client.get("/api/settings/suno-browser").json()["open"])
        self.assertEqual(self.client.post("/api/settings/suno-browser/close").status_code, 409)
        self.jm.cancel.assert_not_called()

    def test_close_cancels_suno_window(self):
        self.jm.get.return_value = mock.Mock(kind="browser-suno", status="running",
                                             message="", error=None)
        self.jm.cancel.return_value = True
        r = self.client.post("/api/settings/suno-browser/close")
        self.assertEqual(r.status_code, 200)
        self.jm.cancel.assert_called_once_with(0)

    def test_task_label_registered(self):
        from backend.routers import tasks
        src = Path(tasks.__file__).read_text(encoding="utf-8")
        self.assertIn('"browser-suno"', src)


if __name__ == "__main__":
    unittest.main()
