"""Kéo thanh trượt Suno (Weirdness/Style Influence) — trang giả, không trình duyệt.

LIVE 2026-12-03: «Tạo lại Suno» báo Weirdness = 28 nhưng đọc lại 100 vì toạ độ rãnh
đo 1 lần rồi kéo 5 lần. Giờ đo lại (chờ đứng yên) trước mỗi lần kéo, còn lệch thì
chỉnh nốt bằng ←/→."""
import unittest
from unittest.mock import patch

from backend.video import suno_driver
from backend.video.suno_driver import SunoDriver, SunoUIChanged


class FakeSlider:
    def __init__(self, value=50, rects=None, x0=441.0, w=165.0):
        self.value = value
        self.x0, self.w = x0, w            # rãnh THẬT (chuột tính theo cái này)
        self.rects = list(rects or [])     # toạ độ báo ra (trước khi đứng yên)
        self.focused = False

    def get_attribute(self, name):
        return {"aria-valuenow": str(self.value), "aria-valuemin": "0",
                "aria-valuemax": "100", "aria-label": "Weirdness"}.get(name)

    def scroll_into_view_if_needed(self, timeout=None):
        pass

    def focus(self):
        self.focused = True

    def evaluate(self, js, *a):
        if "getBoundingClientRect" in js:
            x = self.rects.pop(0) if self.rects else self.x0
            return {"x": x, "y": 778.0, "w": self.w, "h": 20.0, "onTop": True,
                    "popout": True}
        return None


class FakeMouse:
    def __init__(self, slider, works=True):
        self.s, self.works = slider, works
        self.x, self.pressed = 0.0, False

    def move(self, x, y, steps=1):
        self.x = x

    def down(self):
        self.pressed = True

    def up(self):
        if self.pressed and self.works:
            v = (self.x - self.s.x0) / self.s.w * 100
            self.s.value = int(round(max(0, min(100, v))))
        self.pressed = False


class FakeKeyboard:
    def __init__(self, slider, works=True):
        self.s, self.works = slider, works
        self.presses = 0

    def press(self, key):
        self.presses += 1
        if not (self.works and self.s.focused):
            return
        if key == "ArrowRight":
            self.s.value = min(100, self.s.value + 1)
        elif key == "ArrowLeft":
            self.s.value = max(0, self.s.value - 1)


class FakePage:
    def __init__(self, slider, mouse_works=True, keys_work=True):
        self.mouse = FakeMouse(slider, mouse_works)
        self.keyboard = FakeKeyboard(slider, keys_work)


def _driver(slider, **kw):
    d = SunoDriver(FakePage(slider, **kw), selectors={})
    d._slider = lambda key: slider
    return d


@patch.object(suno_driver, "wait_ms", lambda page, ms: None)
class SliderTests(unittest.TestCase):
    def test_plain_drag(self):
        s = FakeSlider(50)
        self.assertEqual(_driver(s).set_slider("weirdness", 28), 28)

    def test_rect_still_moving_is_remeasured(self):
        # Khung More Options đang trượt: 3 lần đo đầu lệch dần → chờ đứng yên.
        s = FakeSlider(50, rects=[600.0, 520.0, 470.0])
        self.assertEqual(_driver(s).set_slider("weirdness", 28), 28)

    def test_keys_finish_when_mouse_is_ignored(self):
        s = FakeSlider(100)
        d = _driver(s, mouse_works=False)
        self.assertEqual(d.set_slider("weirdness", 28), 28)
        self.assertTrue(s.focused)

    def test_reports_error_when_nothing_works(self):
        s = FakeSlider(100)
        d = _driver(s, mouse_works=False, keys_work=False)
        with self.assertRaises(SunoUIChanged) as cm:
            d.set_slider("weirdness", 28)
        self.assertIn("đang 100", str(cm.exception))
        # phím không ăn → dừng sớm, không bấm vô hạn
        self.assertLessEqual(d.page.keyboard.presses, 72)

    def test_already_on_target_does_nothing(self):
        s = FakeSlider(28)
        d = _driver(s)
        self.assertEqual(d.set_slider("weirdness", 28), 28)
        self.assertEqual(d.page.keyboard.presses, 0)


class RangeInputSlider(FakeSlider):
    """LIVE 2026-12-08 (Base UI): <input type=range> — chỉ có min/max, KHÔNG có
    aria-valuemin/max; Variety 0–4."""
    def __init__(self, value, lo, hi, **kw):
        super().__init__(value, **kw)
        self.lo, self.hi = lo, hi

    def get_attribute(self, name):
        return {"aria-valuenow": str(self.value), "min": str(self.lo),
                "max": str(self.hi), "aria-label": "Variety"}.get(name)


class RangeMouse(FakeMouse):
    def up(self):
        if self.pressed and self.works:
            v = self.s.lo + (self.x - self.s.x0) / self.s.w * (self.s.hi - self.s.lo)
            self.s.value = int(round(max(self.s.lo, min(self.s.hi, v))))
        self.pressed = False


@patch.object(suno_driver, "wait_ms", lambda page, ms: None)
class RangeInputTests(unittest.TestCase):
    def test_variety_uses_min_max_attrs(self):
        s = RangeInputSlider(2, 0, 4)
        d = _driver(s)
        d.page.mouse = RangeMouse(s)
        self.assertEqual(d._slider_range(s), (0, 4))
        self.assertEqual(d.set_slider("variety", 0), 0)

    def test_selectors_include_range_input(self):
        d = SunoDriver(FakePage(FakeSlider()), selectors={
            "slider_variety": ["[role=slider][aria-label='Variety']"]})
        sels = d._slider_sels("variety")
        self.assertIn("input[type=range][aria-label='Variety']", sels)
        self.assertEqual(len(sels), len(set(sels)))

    def test_missing_slider_still_reports_ui_changed(self):
        d = SunoDriver(FakePage(FakeSlider()), selectors={})
        d._slider = lambda key: None
        with self.assertRaises(SunoUIChanged):
            d.set_slider("variety", 0)


if __name__ == "__main__":
    unittest.main()
