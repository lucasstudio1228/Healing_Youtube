"""Bộ dò Max Mode / Duration trên DOM thật (Chromium headless, HTML giả lập các
kiểu giao diện Suno đã gặp/có thể gặp). 2026-12-14: Suno đổi giao diện → lô #93
«Không thấy hàng 'Max Mode'». Không mở suno.com, không tốn credit."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent.parent))
from backend.video import browser_base as bb      # noqa: E402
from backend.video import config                  # noqa: E402
from backend.video.suno_driver import (SunoDriver, SunoUIChanged,  # noqa: E402
                                       _JS_DURATION_STATE)

# Cặp nút Off/On (giao diện 2026-10-08)
PAIR = """<div><div><span>Max Mode</span></div><div>
<button data-selected="true" onclick="this.dataset.selected='true';
 this.nextElementSibling.dataset.selected='false'">Off</button>
<button data-selected="false" onclick="this.dataset.selected='true';
 this.previousElementSibling.dataset.selected='false'">On</button></div></div>"""

# Công tắc role=switch, nhãn có icon con (Base UI: data-checked/data-unchecked)
SWITCH = """<div class="row"><p><svg width="10" height="10"></svg>Max Mode <i>ⓘ</i></p>
<button role="switch" aria-checked="false" data-unchecked style="width:30px;height:16px"
 onclick="const on=this.getAttribute('aria-checked')!=='true';
 this.setAttribute('aria-checked', on); if(on){this.setAttribute('data-checked','');
 this.removeAttribute('data-unchecked')}else{this.setAttribute('data-unchecked','');
 this.removeAttribute('data-checked')}"></button></div>
<div class="row"><p>Personalize</p><button role="switch" aria-checked="true"
 style="width:30px;height:16px"></button></div>"""

# Checkbox ẩn trong label
CHECKBOX = """<div><label style="display:inline-block;width:40px;height:20px">
<input type="checkbox" style="opacity:0;width:0;height:0;position:absolute">
<span style="display:inline-block;width:30px;height:16px"></span></label>
<span>Max Mode</span></div>"""

# Chính nút mang nhãn là nút bật/tắt
PRESSED = """<button aria-pressed="false"
 onclick="this.setAttribute('aria-pressed', this.getAttribute('aria-pressed')!=='true')">
 <svg width="10" height="10"></svg><span>Max Mode</span></button>"""

DURATION_AUTO = """<div><div><div>Duration</div></div><div>
<button aria-checked="true" role="radio">Auto</button>
<button aria-checked="false" role="radio">Custom</button></div></div>"""
DURATION_CUSTOM = """<div><div><span>Duration</span></div><div>
<button aria-checked="false" role="radio">Auto</button>
<button aria-checked="true" role="radio">Custom</button>
<input type="range" min="0" max="480" value="120"></div></div>"""
# Lô #93 17:54: hàng Duration (không nút Auto dò được) sát thanh trượt ẩn của
# Style Influence/Weirdness → KHÔNG được báo «custom».
DURATION_NEAR_SLIDERS = """<section><div><div><span>Duration</span></div>
<div><span>Auto</span></div></div>
<div><span>Weirdness</span><input type="range" hidden min="0" max="100" value="32"></div>
<div><span>Style Influence</span><input type="range" hidden value="80"></div></section>"""

# LIVE 2026-12-14 (diag lô #93): thân More Options thu gọn = aria-hidden + inert;
# nút Custom/Auto (và Off/On) = <label> bọc radio ẩn sr-only; Suno NHỚ trạng thái
# mở/đóng → bấm mù tiêu đề sẽ ĐÓNG khung đang mở.
_RADIO = """<span class="contents"><label class="btn"><input class="sr-only" type="radio"
 value="{v}" name="{n}" {c} style="position:absolute;width:1px;height:1px;opacity:0">
<span class="hxc-btn-label">{t}</span></label></span>"""
LIVE_1214 = ("""<button id="mo" onclick="const b=document.getElementById('body');
 if(b.hasAttribute('inert')){b.removeAttribute('inert');b.removeAttribute('aria-hidden');
 b.style.display='block'}else{b.setAttribute('inert','');b.setAttribute('aria-hidden','true');
 b.style.display='none'}">More Options</button>
<div id="body" aria-hidden="true" inert="" style="display:none">
<input placeholder="Exclude styles">
<div class="row"><div><span>Duration</span><button aria-label="More information about Duration">i</button></div>
<fieldset>""" + _RADIO.format(v="custom", n="d", c="", t="Custom")
             + _RADIO.format(v="auto", n="d", c="checked", t="Auto") + """</fieldset></div>
<div class="row"><div><span>Max Mode</span><button aria-label="More information about Max Mode">i</button></div>
<fieldset>""" + _RADIO.format(v="off", n="m", c="checked", t="Off")
             + _RADIO.format(v="on", n="m", c="", t="On") + """</fieldset></div>
<div><span>Weirdness</span><input type="range" hidden></div></div>""")


class _DomBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import asyncio
        cls._old_policy = asyncio.get_event_loop_policy()
        if sys.platform == "win32":
            asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
        cls.pw = bb.start_playwright()
        exe = config.resolve_browser_exe()
        try:
            cls.browser = cls.pw.chromium.launch(
                headless=True, **({"executable_path": exe} if exe else {}))
        except Exception as e:                          # noqa: BLE001
            cls.pw.stop()
            asyncio.set_event_loop_policy(cls._old_policy)
            raise unittest.SkipTest(f"không mở được Chromium headless: {e}")

    @classmethod
    def tearDownClass(cls):
        import asyncio
        cls.browser.close()
        cls.pw.stop()
        asyncio.set_event_loop_policy(cls._old_policy)

    def setUp(self):
        self.ctx = self.browser.new_context()
        self.page = self.ctx.new_page()
        self.logs = []
        self.drv = SunoDriver(self.page, dry_run=True, selectors={},
                              log=self.logs.append)
        self.drv.open_more_options = lambda: None
        self.drv._wait = lambda ms: self.page.wait_for_timeout(min(ms, 100))

    def tearDown(self):
        self.ctx.close()


class SunoToggleDomTests(_DomBase):
    def _turn_on(self, html):
        self.page.set_content(f"<html><body>{html}</body></html>")
        self.assertFalse(self.drv.max_mode_state())
        self.drv.set_max_mode(True)
        self.assertTrue(self.drv.max_mode_state())
        self.assertIn("Max Mode = On.", self.logs)

    def test_pair_buttons(self):
        self._turn_on(PAIR)

    def test_base_ui_switch_with_icon_label(self):
        self._turn_on(SWITCH)
        # Không đụng công tắc của hàng khác
        self.assertEqual(self.page.locator("button[role=switch]").nth(1)
                         .get_attribute("aria-checked"), "true")

    def test_hidden_checkbox(self):
        self._turn_on(CHECKBOX)

    def test_label_is_toggle_button(self):
        self._turn_on(PRESSED)

    def test_missing_row_dumps_diag_and_raises(self):
        self.page.set_content("<html><body><div><span>Weirdness</span>"
                              "<input type=range></div></body></html>")
        with TemporaryDirectory() as t, patch.object(config, "_ROOT", Path(t)):
            with self.assertRaises(SunoUIChanged):
                self.drv.set_max_mode(True)
            files = sorted(p.suffix for p in (Path(t) / "data" / "_suno_inspect").iterdir())
            self.assertIn(".html", files)
            html = next((Path(t) / "data" / "_suno_inspect").glob("*.html")).read_text(
                encoding="utf-8")
            self.assertIn("Weirdness", html)

    def test_live_1214_collapsed_panel_label_radios(self):
        self.page.set_content(f"<html><body>{LIVE_1214}</body></html>")
        drv = SunoDriver(self.page, dry_run=True,
                         selectors={"more_options": ["button:has-text('More Options')"]},
                         log=self.logs.append)
        drv._wait = self.drv._wait
        self.assertFalse(drv.more_options_open())
        drv.open_more_options()
        self.assertTrue(drv.more_options_open())
        drv.open_more_options()                 # đã mở → KHÔNG bấm (không đóng lại)
        self.assertTrue(drv.more_options_open())
        self.assertEqual(self.page.evaluate(_JS_DURATION_STATE), "auto")
        self.assertFalse(drv.max_mode_state())
        drv.set_max_mode(True)
        self.assertTrue(drv.max_mode_state())
        self.assertTrue(self.page.locator("input[value=on]").is_checked())
        self.assertTrue(self.page.locator("input[value=auto]").is_checked())

    def test_duration_states(self):
        self.page.set_content(f"<html><body>{DURATION_AUTO}</body></html>")
        self.assertEqual(self.page.evaluate(_JS_DURATION_STATE), "auto")
        self.page.set_content(f"<html><body>{DURATION_CUSTOM}</body></html>")
        self.assertEqual(self.page.evaluate(_JS_DURATION_STATE), "custom")
        self.page.set_content("<html><body><p>nothing</p></body></html>")
        self.assertIsNone(self.page.evaluate(_JS_DURATION_STATE))
        self.page.set_content(f"<html><body>{DURATION_NEAR_SLIDERS}</body></html>")
        self.assertIsNone(self.page.evaluate(_JS_DURATION_STATE))


if __name__ == "__main__":
    unittest.main()


# Tab Advanced Base UI (LIVE 2026-12-15) — Suno nhớ tab đã chọn; lớp phủ che tab
# làm Locator.click treo 30 s → lô #98 lỗi. Đã chọn thì KHÔNG bấm.
def _adv_tabs(selected: str) -> str:
    def tab(name):
        sel = "true" if name == selected else "false"
        return (f'<button role="tab" type="button" aria-selected="{sel}" '
                f'onclick="document.querySelectorAll(\'[role=tab]\').forEach('
                f't=>t.setAttribute(\'aria-selected\', t===this))">{name}</button>')
    return f'<div role="tablist">{tab("Simple")}{tab("Advanced")}</div>'


OVERLAY = ('<div id="promo" role="dialog" style="position:fixed;inset:0;'
           'background:rgba(0,0,0,.3)">New feature!</div>')


class SunoAdvancedTabTests(_DomBase):
    def test_selected_under_overlay_skips_click(self):
        self.page.set_content(f"<html><body>{_adv_tabs('Advanced')}{OVERLAY}</body></html>")
        self.drv.select_advanced_mode()          # trước đây: treo 30 s → SunoUIChanged
        self.assertIn("Đã ở chế độ Advanced (không cần bấm).", self.logs)
        self.assertTrue(any("bị che bởi" in m and "promo" in m for m in self.logs))

    def test_unselected_gets_clicked(self):
        self.page.set_content(f"<html><body>{_adv_tabs('Simple')}</body></html>")
        self.drv.select_advanced_mode()
        self.assertIn("Đã chọn chế độ Advanced.", self.logs)
        self.assertEqual(self.page.locator("[role=tab]", has_text="Advanced")
                         .get_attribute("aria-selected"), "true")

    def test_unselected_under_overlay_uses_dom_click(self):
        self.page.set_content(f"<html><body>{_adv_tabs('Simple')}{OVERLAY}</body></html>")
        self.drv.select_advanced_mode()
        self.assertIn("Đã chọn chế độ Advanced.", self.logs)

    def test_cannot_select_raises_with_blocker(self):
        dead = ('<div role="tablist"><button role="tab" aria-selected="false">'
                'Advanced</button></div>')
        self.page.set_content(f"<html><body>{dead}{OVERLAY}</body></html>")
        with TemporaryDirectory() as t, patch.object(config, "_ROOT", Path(t)):
            with self.assertRaises(SunoUIChanged) as cm:
                self.drv.select_advanced_mode()
        self.assertIn("promo", str(cm.exception))
        self.assertNotIn("đổi giao diện", str(cm.exception))   # lỗi tạm → lô tự thử lại
