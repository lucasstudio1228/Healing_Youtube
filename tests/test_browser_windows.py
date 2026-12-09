"""Ẩn/Hiện trình duyệt automation + popup «cần bạn xử lý» (2026-12-05).
Win32 được mock hoàn toàn — test không đụng cửa sổ thật nào."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.video import browser_windows as bw


class _Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        bw._reset_for_tests()
        self.addCleanup(bw._reset_for_tests)
        p = mock.patch.object(bw, "SETTINGS_FILE", Path(self.tmp.name) / "bv.json")
        p.start()
        self.addCleanup(p.stop)
        self.hidden_calls: list[int] = []
        self.shown_calls: list[tuple[int, bool]] = []
        for target, value in [
            ("_win", lambda: True),
            ("_windows_of", lambda pid: [pid * 10] if pid else []),
            ("_pid_alive", lambda pid: pid not in self.dead),
            ("_on_screen", lambda hwnd: True),
            ("_hide_window", lambda hwnd, saved: self.hidden_calls.append(hwnd)),
            ("_show_window", lambda hwnd, saved, focus: self.shown_calls.append((hwnd, focus))),
            ("_ensure_watcher", lambda: None),
        ]:
            p = mock.patch.object(bw, target, value)
            p.start()
            self.addCleanup(p.stop)
        self.dead: set[int] = set()


class AutoHideSettingTest(_Base):
    def test_default_is_hidden_and_persists(self):
        self.assertTrue(bw.auto_hide())
        bw.set_auto_hide(False)
        self.assertFalse(bw.auto_hide())
        bw.set_auto_hide(True)
        self.assertTrue(bw.auto_hide())


class RegistryTest(_Base):
    def test_register_hides_by_default(self):
        bid = bw.register_pid(7, "Suno")
        self.assertEqual(self.hidden_calls, [70])
        self.assertEqual(bw.list_browsers()[0]["hidden"], True)
        self.assertEqual(bw.list_browsers()[0]["label"], "Suno")
        self.assertEqual(bw.register_pid(7, "Suno"), bid)        # cùng PID → cùng id
        self.assertEqual(len(bw.list_browsers()), 1)

    def test_auto_hide_off_keeps_visible(self):
        bw.set_auto_hide(False)
        bw.register_pid(7, "Suno")
        self.assertEqual(self.hidden_calls, [])
        self.assertFalse(bw.list_browsers()[0]["hidden"])

    def test_hide_false_always_visible(self):
        bw.register_pid(8, "ChatGPT", hide=False)
        self.assertEqual(self.hidden_calls, [])
        self.assertFalse(bw.list_browsers()[0]["hidden"])

    def test_show_hide_and_all(self):
        a = bw.register_pid(1, "Suno")
        b = bw.register_pid(2, "Muse.ai")
        self.assertTrue(bw.show(a))
        self.assertEqual(self.shown_calls, [(10, True)])
        self.assertFalse({x["id"]: x for x in bw.list_browsers()}[a]["hidden"])
        self.assertTrue(bw.hide(a))
        self.assertEqual(bw.set_all(False), 2)
        self.assertTrue(all(not x["hidden"] for x in bw.list_browsers()))
        bw.set_all(True)
        self.assertTrue(all(x["hidden"] for x in bw.list_browsers()))
        self.assertFalse(bw.show("nope"))
        self.assertFalse(bw.hide("nope"))
        bw.forget(b)
        self.assertEqual([x["id"] for x in bw.list_browsers()], [a])

    def test_prune_drops_dead_and_rehides_new_windows(self):
        a = bw.register_pid(1, "Suno")
        bw.register_pid(2, "Gemini")
        bw.post_alert("Suno", "captcha", a)
        self.hidden_calls.clear()
        self.dead.add(1)
        bw.prune()
        self.assertEqual([x["label"] for x in bw.list_browsers()], ["Gemini"])
        self.assertEqual(bw.list_alerts(), [])                 # popup của trình duyệt đã đóng
        self.assertEqual(self.hidden_calls, [20])              # cửa sổ lộ ra → đẩy lại


class AlertTest(_Base):
    def test_one_popup_per_browser_updates_message(self):
        a = bw.register_pid(1, "Suno")
        first = bw.post_alert("Suno", "Cần giải CAPTCHA", a, 87)
        again = bw.post_alert("Suno", "Vẫn đang chờ — còn 18 phút", a)
        self.assertEqual(first["id"], again["id"])
        al = bw.list_alerts()
        self.assertEqual(len(al), 1)
        self.assertEqual(al[0]["message"], "Vẫn đang chờ — còn 18 phút")
        self.assertEqual(al[0]["project_id"], 87)
        self.assertTrue(al[0]["browser_open"])
        self.assertTrue(al[0]["browser_hidden"])
        self.assertTrue(bw.dismiss_alert(first["id"]))
        self.assertFalse(bw.dismiss_alert(first["id"]))
        self.assertEqual(bw.list_alerts(), [])

    def test_unknown_browser_dedupes_same_message(self):
        bw.post_alert("ChatGPT", "x")
        bw.post_alert("ChatGPT", "x")
        bw.post_alert("ChatGPT", "y")
        al = bw.list_alerts()
        self.assertEqual([a["message"] for a in al], ["x", "y"])
        self.assertFalse(al[0]["browser_open"])

    def test_attention_keeps_hidden_window_hidden(self):
        a = bw.register_pid(1, "Suno")
        with mock.patch.object(bw, "entry_for_page", lambda page: bw._entries[a]), \
                mock.patch("backend.video.window_focus.raise_page_window") as raise_, \
                mock.patch("winsound.MessageBeep", create=True):
            how = bw.attention(object(), "Cần bạn giải CAPTCHA", "Suno")
        self.assertEqual(how, "popup")
        raise_.assert_not_called()
        self.assertEqual(self.shown_calls, [])
        self.assertEqual(bw.list_alerts()[0]["browser_id"], a)

    def test_attention_raises_visible_window(self):
        a = bw.register_pid(1, "ChatGPT", hide=False)
        with mock.patch.object(bw, "entry_for_page", lambda page: bw._entries[a]), \
                mock.patch("backend.video.window_focus.raise_page_window",
                           return_value="foreground") as raise_, \
                mock.patch("winsound.MessageBeep", create=True):
            how = bw.attention(object(), "Hãy tự đăng nhập", "ChatGPT")
        self.assertEqual(how, "foreground")
        raise_.assert_called_once()
        self.assertEqual(len(bw.list_alerts()), 1)


class RouterTest(_Base):
    def setUp(self):
        super().setUp()
        from backend.routers.browsers import router
        app = FastAPI()
        app.include_router(router)
        self.client = TestClient(app)

    def test_endpoints(self):
        a = bw.register_pid(3, "YouTube")
        bw.post_alert("YouTube", "xác minh", a)
        st = self.client.get("/api/browsers").json()
        self.assertTrue(st["auto_hide"])
        self.assertEqual(st["browsers"][0]["id"], a)
        self.assertEqual(len(st["alerts"]), 1)
        self.assertEqual(self.client.post(f"/api/browsers/{a}/show").status_code, 200)
        self.assertEqual(self.client.post(f"/api/browsers/{a}/hide").status_code, 200)
        r = self.client.post("/api/browsers/zzz/show")
        self.assertEqual(r.status_code, 404)
        self.assertEqual(self.client.post("/api/browsers/show-all").json(), {"count": 1})
        self.assertEqual(self.client.post("/api/browsers/hide-all").json(), {"count": 1})
        self.assertEqual(self.client.put("/api/browsers/auto-hide", json={"hide": False}).json(),
                         {"auto_hide": False})
        self.assertFalse(bw.auto_hide())
        aid = st["alerts"][0]["id"]
        self.assertTrue(self.client.post(f"/api/browsers/alerts/{aid}/dismiss").json()["ok"])
        self.assertEqual(self.client.get("/api/browsers").json()["alerts"], [])


class SessionLabelTest(unittest.TestCase):
    def test_labels(self):
        from backend.video.browser_base import BrowserSession
        self.assertEqual(BrowserSession(site="chatgpt").label, "ChatGPT")
        self.assertEqual(BrowserSession(site="flow").label, "Google Flow")
        self.assertEqual(BrowserSession(profile_dir=Path("x/.browser_profile_suno")).label, "Suno")
        self.assertEqual(BrowserSession(label="Muse.ai").label, "Muse.ai")
        self.assertIsNone(BrowserSession().hide)
        self.assertFalse(BrowserSession(hide=False).hide)


if __name__ == "__main__":
    unittest.main()


class HideWindowGeometryTest(unittest.TestCase):
    """LIVE 2026-12-08: SetWindowPlacement ra ngoài màn hình bị Windows kéo về
    màn hình chính → cửa sổ «đang ẩn» vẫn hiện. Phải dùng SetWindowPos."""

    def _fake_user32(self, zoomed):
        calls = []

        class U:
            def GetWindowPlacement(self, hwnd, ref):
                return 1

            def SetWindowPlacement(self, hwnd, ref):
                calls.append(("placement",))
                return 1

            def SetWindowPos(self, hwnd, after, x, y, w, h, flags):
                calls.append(("pos", x, y, w, h, flags))
                return 1

            def IsZoomed(self, hwnd):
                return zoomed

            def IsIconic(self, hwnd):
                return 0
        return U(), calls

    def _run(self, zoomed):
        u, calls = self._fake_user32(zoomed)
        with mock.patch.object(bw, "_user32", lambda: u), \
                mock.patch.object(bw, "_offscreen_rect", lambda: (4200, 0, 6760, 1392)), \
                mock.patch.object(bw, "_work_area", lambda: (0, 0, 2560, 1392)):
            bw._hide_window(123, {})
        return calls

    def test_moves_offscreen_with_setwindowpos(self):
        calls = self._run(zoomed=0)
        self.assertEqual(calls[-1][:5], ("pos", 4200, 0, 2560, 1392))
        self.assertTrue(calls[-1][5] & 0x0010)                  # SWP_NOACTIVATE
        self.assertNotIn(("placement",), calls)

    def test_maximized_is_restored_then_moved(self):
        calls = self._run(zoomed=1)
        self.assertEqual(calls[0], ("placement",))
        self.assertEqual(calls[-1][:3], ("pos", 4200, 0))


_ORIG_RAISE = bw.raise_tool_window


class ToolRaiseAndHoldTest(_Base):
    """2026-12-08: popup MỚI kéo tool lên; lỗi → giữ trình duyệt chờ kiểm tra."""

    def setUp(self):
        super().setUp()
        self.raises: list[bool] = []
        p = mock.patch.object(bw, "raise_tool_window",
                              lambda force=False: self.raises.append(force) or "foreground")
        p.start()
        self.addCleanup(p.stop)

    def test_real_raise_is_skipped_under_unittest(self):
        self.assertTrue(bw._under_test())     # _win() bị mock True vẫn phải chặn
        self.assertEqual(_ORIG_RAISE(force=True), "skipped")

    def test_new_alert_raises_tool_update_does_not(self):
        bid = bw.register_pid(5, "Suno")
        bw.post_alert("Suno", "CAPTCHA", bid)
        bw.post_alert("Suno", "vẫn chờ CAPTCHA", bid)       # nhắc lại → không giật
        self.assertEqual(self.raises, [False])
        bw.post_alert("X", "y", raise_tool=False)
        self.assertEqual(len(self.raises), 1)

    def test_hold_until_dismissed(self):
        import threading
        bid = bw.register_pid(5, "Suno")
        out = {}
        t = threading.Thread(target=lambda: out.setdefault(
            "r", bw.hold_for_inspection(bid, "Lỗi X", poll=0.02)))
        t.start()
        for _ in range(200):
            al = bw.list_alerts()
            if al:
                break
            import time as _t
            _t.sleep(0.01)
        self.assertEqual(al[0]["kind"], "hold")
        self.assertTrue(al[0]["browser_open"])
        self.assertTrue(bw.dismiss_alert(al[0]["id"]))
        t.join(5)
        self.assertEqual(out["r"], "dismissed")
        self.assertIn(True, self.raises)                   # ép kéo tool lên

    def test_hold_ends_when_browser_closed_or_cancelled(self):
        import threading
        bid = bw.register_pid(5, "Suno")
        self.dead.add(5)
        self.assertEqual(bw.hold_for_inspection(bid, "m", poll=0.01), "skipped")
        self.dead.clear()
        ev = threading.Event()
        ev.set()
        bw.begin_job(ev)
        self.assertEqual(bw.hold_for_inspection(bid, "m", poll=0.01), "cancelled")
        self.assertEqual(bw.list_alerts(), [])
        bw.begin_job(None)
        calls = {"n": 0}

        def alive(pid):
            calls["n"] += 1
            return calls["n"] < 3
        with mock.patch.object(bw, "_pid_alive", alive):
            self.assertEqual(bw.hold_for_inspection(bid, "m", poll=0.01), "closed")
        self.assertEqual(bw.list_alerts(), [])

    def test_hold_timeout_keeps_error_popup(self):
        bid = bw.register_pid(5, "Suno")
        self.assertEqual(bw.hold_for_inspection(bid, "Lỗi Y", timeout=0, poll=0.01), "timeout")
        al = bw.list_alerts()
        self.assertEqual(al[0]["kind"], "error")
        self.assertIn("Lỗi Y", al[0]["message"])

    def test_job_failed_alert_skips_after_hold_and_attaches_browser(self):
        bid = bw.register_pid(5, "Suno", project_id=42)
        bw.hold_for_inspection(bid, "m", timeout=0, poll=0.01)
        self.assertIsNone(bw.job_failed_alert(42, "Suno", "lỗi"))   # đã có popup giữ
        bw._reset_for_tests()
        bid = bw.register_pid(6, "Muse.ai", project_id=43)
        a = bw.job_failed_alert(43, "Tạo clip", "lỗi clip")
        self.assertEqual((a["kind"], a["browser_id"], a["project_id"]), ("error", bid, 43))
        b = bw.job_failed_alert(99, "Dựng video", "lỗi render")
        self.assertIsNone(b["browser_id"])


class SessionHoldOnErrorTest(unittest.TestCase):
    def _sess(self, hide=None):
        from backend.video.browser_base import BrowserSession
        s = BrowserSession.__new__(BrowserSession)
        s.window_id, s.label, s.hide = "w1", "Gemini", hide
        s.context = s._pw = s._old_policy = None
        return s

    def test_should_hold_rules(self):
        from backend.video.browser_base import _should_hold

        class SunoCaptchaRequired(Exception):
            pass

        class JobCancelled(Exception):
            pass
        s = self._sess()
        self.assertTrue(_should_hold(s, RuntimeError("Không thấy nút Create")))
        self.assertFalse(_should_hold(s, JobCancelled()))
        self.assertFalse(_should_hold(s, SunoCaptchaRequired("x")))
        self.assertFalse(_should_hold(s, RuntimeError("Target page, context or browser has been closed")))
        self.assertFalse(_should_hold(s, KeyboardInterrupt()))
        self.assertFalse(_should_hold(self._sess(hide=False), RuntimeError("x")))

    def test_exit_holds_only_on_error(self):
        with mock.patch.object(bw, "hold_for_inspection") as hold, \
                mock.patch.object(bw, "forget"):
            self._sess().__exit__(None, None, None)
            hold.assert_not_called()
            err = RuntimeError("Không thấy thanh trượt")
            self._sess().__exit__(RuntimeError, err, None)
            hold.assert_called_once()
            self.assertEqual(hold.call_args.args[0], "w1")
            self.assertIn("Không thấy thanh trượt", hold.call_args.args[1])
            hold.side_effect = RuntimeError("boom")            # không che lỗi gốc
            self._sess().__exit__(RuntimeError, err, None)


class JobManagerFailurePopupTest(unittest.TestCase):
    def test_failed_job_posts_popup(self):
        from backend.video.job_manager import VideoJobManager
        bw._reset_for_tests()
        self.addCleanup(bw._reset_for_tests)
        jm = VideoJobManager()

        def boom(pid, cb):
            raise RuntimeError("SunoUIChanged: Không thấy thanh trượt 'Variety'")
        with mock.patch.object(bw, "raise_tool_window", lambda force=False: "skipped"):
            jm.submit(77, "suno", boom)
            jm._executor.shutdown(wait=True)
        al = bw.list_alerts()
        self.assertEqual(len(al), 1)
        self.assertEqual((al[0]["kind"], al[0]["project_id"], al[0]["label"]), ("error", 77, "Suno"))
        self.assertIn("Variety", al[0]["message"])

    def test_failed_mix_posts_popup(self):
        from backend.job_manager import JobManager
        bw._reset_for_tests()
        self.addCleanup(bw._reset_for_tests)
        jm = JobManager()

        def boom(mix_id, cb):
            raise RuntimeError("ffmpeg lỗi")
        with mock.patch.object(bw, "raise_tool_window", lambda force=False: "skipped"):
            jm.submit(5, boom)
            jm._executor.shutdown(wait=True)
        al = bw.list_alerts()
        self.assertEqual((len(al), al[0]["label"], al[0]["kind"]), (1, "Mix nhạc", "error"))
        self.assertIn("Mix #5 đã dừng:\nffmpeg lỗi", al[0]["message"])
