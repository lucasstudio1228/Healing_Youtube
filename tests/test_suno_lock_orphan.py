"""Khoá batch Suno mồ côi (2026-12-14 lô #93): tắt/mở lại tool giữa lúc Suno
chạy → khoá của tiến trình cũ không được nhả → lượt chạy lại báo «đang được xử
lý bởi tiến trình khác» suốt 1 giờ. Khoá của tiến trình KHÁC phải được gỡ; khoá
của chính tiến trình này vẫn chặn worker thứ hai."""
import unittest
from datetime import timedelta
from types import SimpleNamespace

from backend.video import suno_service as ss


class _FakeSession:
    def add(self, _):
        pass

    def commit(self):
        pass


def _batch(token, minutes=30):
    return SimpleNamespace(lock_token=token,
                           lock_expires_at=ss._now() + timedelta(minutes=minutes))


class OrphanLockTests(unittest.TestCase):
    def test_lock_from_dead_process_is_taken_over(self):
        for old in ("0b1c2d3e4f", "123-deadbeef:abc"):   # định dạng cũ + PID khác
            with self.subTest(old=old):
                b = _batch(old)
                tok = ss._acquire_lock(_FakeSession(), b)
                self.assertEqual(b.lock_token, tok)
                self.assertTrue(ss._lock_is_ours(tok))

    def test_live_lock_of_this_process_still_blocks(self):
        b = _batch(None)
        ss._acquire_lock(_FakeSession(), b)
        with self.assertRaises(ss.SunoError):
            ss._acquire_lock(_FakeSession(), b)

    def test_expired_lock_is_taken(self):
        b = _batch(ss._LOCK_OWNER + ":x", minutes=-1)
        self.assertTrue(ss._lock_is_ours(ss._acquire_lock(_FakeSession(), b)))


if __name__ == "__main__":
    unittest.main()


class FailedSunoJobUnblocksBatchTests(unittest.TestCase):
    """Job Suno hỏng khi phase còn PREFLIGHT → lô phải chốt «blocked» (để thử lại)
    thay vì chờ 12 giờ."""

    def _run(self, job, phase="PREFLIGHT"):
        import threading
        from unittest import mock
        from backend import batch_service as bs
        with mock.patch.object(bs, "_SUBMIT_GRACE_SEC", 0), \
                mock.patch.object(bs, "_POLL_SEC", 0.01), \
                mock.patch.object(bs, "_PER_PRODUCT_TIMEOUT_SEC", 0.5), \
                mock.patch.object(bs, "_chain_busy", return_value=False), \
                mock.patch.object(bs.suno_service, "batch_status",
                                  return_value={"phase": phase}), \
                mock.patch.object(bs.video_job_manager, "get", return_value=job):
            return bs._await_product_chain("k", 93, threading.Event())

    def test_failed_job_in_preflight_is_blocked(self):
        import time
        job = SimpleNamespace(kind="suno", status="failed", started_at=time.time(),
                              finished_at=time.time(),
                              error="SunoError: Batch Suno này đang được xử lý bởi "
                                    "tiến trình khác (đang khoá).\n  Traceback…")
        outcome, detail, phase = self._run(job)
        self.assertEqual(outcome, "blocked")
        self.assertIn("đang khoá", detail)
        self.assertNotIn("Traceback", detail)

    def test_old_failed_job_is_ignored(self):
        job = SimpleNamespace(kind="suno", status="failed", started_at=1.0,
                              finished_at=2.0, error="cũ")
        outcome, detail, _ = self._run(job)
        self.assertIn("quá thời gian", detail)      # không chốt nhầm lỗi lượt trước
