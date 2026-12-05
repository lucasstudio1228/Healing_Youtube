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
