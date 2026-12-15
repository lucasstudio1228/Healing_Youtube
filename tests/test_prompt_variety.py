"""2026-12-15: các lượt Create cùng project không được na ná nhau (~80% giống) —
mỗi lượt thay câu giai điệu, vòng hợp âm, cấu trúc, kiểu đệm, âm vực, nhịp phách.
Kèm thể loại Relaxing (đều đều ~65 BPM, không beat/drum/bass/vocal, tươi, thiên nhiên)
và bỏ «Study» thành thể loại riêng (gõ Study vẫn hiểu là Focus)."""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from video import music_spec as ms  # noqa: E402
from video import suno_prompt as sp  # noqa: E402
import project_settings  # noqa: E402


def _form(key="G major", prog=("Gmaj7", "Em7", "Cmaj7", "D")):
    return {"genre": "relaxing nature music", "mood": "bright, fresh, peaceful",
            "lead": "solo concert harp, clear bright tone", "support": "faint birdsong",
            "bpm": 65, "groove": "steady even pulse", "key": key, "progression": list(prog),
            "melody": "simple rising phrases answered by gentle falling ones",
            "structure": "intro, theme, gentle variation, outro",
            "mix": "bright airy, gentle reverb"}


def _field(styles, rx):
    m = re.search(rx, styles)
    return m.group(1).strip() if m else ""


class RelaxingGenreTests(unittest.TestCase):
    def test_mapping(self):
        for name in ("Relaxing", "relax", "Relaxing music", "Thư giãn"):
            self.assertEqual(ms.find_genre(name)["key"], "relaxing", name)
        for name in ("Spa", "Healing"):
            self.assertEqual(ms.find_genre(name)["key"], "spa", name)
        for name in ("Study", "Focus", "Study, Focus"):
            self.assertEqual(ms.find_genre(name)["key"], "focus", name)
        self.assertEqual(ms.find_genre("Focus")["label"], "Focus")

    def test_profile_rules(self):
        g = ms.find_genre("Relaxing")
        self.assertTrue(g["beatless"])
        self.assertEqual(g["bpm_center"], 65)
        lo, hi = g["bpm"]
        self.assertTrue(lo <= 65 <= hi and hi - lo <= 8)
        for t in ("drums", "bass", "beat"):
            self.assertIn(t, g["exclude"])
        self.assertIn("no surprises", g["character"].lower())
        self.assertEqual(project_settings.BPM_GUIDE["relaxing"]["suggest"], 65)

    def test_plan_tempo_around_65_and_exclusions(self):
        harp = ms.find_instrument("Harp")
        g = ms.find_genre("Relaxing")
        styles, excl, _ = sp.compose_form_styles(_form(), harp, g)
        plan = sp.build_suno_prompt_plan(styles, excl, 12, music_style="Relaxing",
                                         instrument="Harp")
        for it in plan:
            bpm = int(_field(it["styles"], r"(\d{2,3}) BPM"))
            self.assertTrue(62 <= bpm <= 68, bpm)
            terms = {t.strip().lower() for t in it["exclusions"].split(",")}
            for t in ("drums", "bass", "vocals"):
                self.assertIn(t, terms)
            self.assertIn("steady and even, bright, fresh and natural", it["styles"])
            self.assertIn("evoking ", it["variation"])
            self.assertNotIn("12/8", it["styles"])


class PlanVarietyTests(unittest.TestCase):
    def _plan(self, genre="Lofi", instrument="Piano", n=10, **kw):
        spec = ms.find_instrument(instrument)
        g = ms.find_genre(genre)
        styles, excl, _ = sp.compose_form_styles(_form(), spec, g)
        styles = sp.compose_project_styles(
            styles, "Signature: three-note motif answered lower; soft distant hall tone.")
        return sp.build_suno_prompt_plan(styles, excl, n, music_style=genre,
                                         instrument=instrument, **kw)

    def test_adjacent_creates_differ_in_every_card(self):
        plan = self._plan()
        rows = [(_field(p["styles"], r"carries the melody[^:]*:\s*([^.]+)"),
                 _field(p["styles"], r"Harmony on the piano:\s*([^.]+)"),
                 _field(p["styles"], r"Structure:\s*([^.]+)"),
                 _field(p["styles"], r"(in (?:a )?(?:4/4|3/4|6/8|12/8)[^;]*)"),
                 p["variation"].split(" in ", 1)[0]) for p in plan]
        for a, b in zip(rows, rows[1:]):
            for x, y in zip(a, b):
                self.assertTrue(x and y)
                self.assertNotEqual(x, y)
        self.assertGreaterEqual(len({r[0] for r in rows}), 7)
        self.assertGreaterEqual(len({r[2] for r in rows}), 6)

    def test_signature_keeps_tone_drops_melodic_motif(self):
        for p in self._plan(n=3):
            self.assertIn("Signature: soft distant hall tone.", p["styles"])
            self.assertNotIn("three-note motif answered lower", p["styles"])

    def test_progression_built_in_current_key(self):
        plan = self._plan(n=8)
        for p in plan:
            key = _field(p["styles"], r"Key:\s*([A-G][#b]?)")
            prog = _field(p["styles"], r"Harmony on the piano:\s*([^.]+)")
            roots = [re.match(r"[A-G][#b]?", c).group(0) for c in prog.split(" – ")]
            self.assertIn(key, roots, p["styles"])
            self.assertNotRegex(prog, r"A#|D#")  # giọng giáng phải ra Bb/Eb, không A#/D#

    def test_drone_lead_keeps_drone(self):
        for p in self._plan(genre="Zen", instrument="Bamboo Flute", n=4):
            self.assertIn("Harmony: a single faint low drone", p["styles"])
            self.assertNotIn("Harmony on the", p["styles"])

    def test_length_limit_with_many_creates(self):
        for genre, inst, arr in (("Relaxing", "Harp", "single"), ("Cafe", "Piano", "orchestral"),
                                 ("Lofi", "Piano", "rotate")):
            plan = self._plan(genre=genre, instrument=inst, n=40, arrangement=arr)
            self.assertEqual(len({p["styles"] for p in plan}), 40)
            for p in plan:
                self.assertLessEqual(len(p["styles"]), 1000)

    def test_dorian_transpose_uses_flats(self):
        st = ("Lead: solo piano. Calm. The piano alone carries the melody: x. Key: D Dorian. "
              "Harmony on the piano: Dm7 – Cmaj7 – G6 – Dm7. Tempo: 67 BPM, rubato. "
              "Purely instrumental, no vocals.")
        for i in range(8):
            out, _ = sp._vary_tempo_key(st, i)
            self.assertNotRegex(_field(out, r"Harmony on the piano:\s*([^.]+)"), r"A#|D#")


if __name__ == "__main__":
    unittest.main()
