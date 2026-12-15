"""Phối khí (1 nhạc cụ | mỗi bài 1 nhạc cụ | dàn giao hưởng) + BPM chọn khi tạo
project (2026-12-01). Không gọi API / trình duyệt thật."""
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from backend import project_settings as ps
from backend.video import music_spec as ms
from backend.video import suno_prompt as sp


def _base_styles(instrument="Piano", style="Cafe jazz", bpm_fixed=0, prog=True,
                 support="soft brushed drums, upright bass"):
    spec = ms.find_instrument(instrument)
    genre = ms.find_genre(style)
    data = {"genre": "cafe jazz ballad", "mood": "warm, nostalgic",
            "lead": spec["suno"], "support": support,
            "bpm": 88, "groove": "gentle swing", "key": "D major",
            "progression": ["Dmaj7", "Bm7", "Gmaj7", "A7"] if prog else [],
            "melody": f"the {ms.lead_short(spec)} plays lyrical phrases",
            "structure": "intro, A, B, A, outro", "mix": "warm intimate"}
    styles, excl, problems = sp.compose_form_styles(data, spec, genre, bpm_fixed)
    assert not problems, problems
    return styles, excl


def _bpms(plan):
    return [int(re.search(r"(\d{2,3}) BPM", p["styles"]).group(1)) for p in plan]


class SettingsTests(unittest.TestCase):
    def test_normalize_keeps_arrangement_and_clamps_bpm(self):
        got = ps.normalize_suno_settings({"arrangement": "rotate", "bpm": 300,
                                          "rotate_instruments": ["Piano", "piano", " Harp "]})
        self.assertEqual(got, {"arrangement": "rotate", "bpm": 160,
                               "rotate_instruments": ["Piano", "Harp"]})

    def test_single_and_auto_bpm_are_defaults(self):
        self.assertEqual(ps.normalize_suno_settings({"arrangement": "single", "bpm": 0}), {})
        self.assertEqual(ps.normalize_suno_settings({"arrangement": "weird"}), {})
        proj = SimpleNamespace(suno_settings="")
        self.assertEqual(ps.arrangement_of(proj),
                         {"arrangement": "single", "rotate_instruments": [], "bpm": 0})

    def test_arrangement_not_passed_to_suno_config(self):
        proj = SimpleNamespace(suno_settings=ps.dump_suno_settings(
            {"target_tracks": 15, "arrangement": "orchestral", "bpm": 70}))
        ov = ps.suno_overrides(proj)
        self.assertNotIn("arrangement", ov)
        self.assertNotIn("bpm", ov)
        self.assertEqual(ps.arrangement_of(proj)["arrangement"], "orchestral")
        self.assertEqual(ps.arrangement_of(proj)["bpm"], 70)

    def test_rotate_without_list_uses_genre_suggestion(self):
        proj = SimpleNamespace(instrument="Piano", music_style="Cafe jazz",
                               suno_settings=ps.dump_suno_settings({"arrangement": "rotate"}))
        rot = ps.arrangement_of(proj)["rotate_instruments"]
        self.assertEqual(rot[0], "Piano")
        self.assertGreaterEqual(len(rot), 2)

    def test_resolve_lead_instrument_by_arrangement(self):
        r = ps.resolve_lead_instrument
        self.assertEqual(r("Piano", "Cafe", {}), "Piano")
        self.assertEqual(r("", "Cafe", {}), "")
        self.assertEqual(r("", "Cafe", {"arrangement": "rotate",
                                        "rotate_instruments": ["Saxophone", "Piano"]}),
                         "Saxophone")
        self.assertEqual(r("", "Cafe jazz", {"arrangement": "rotate"}), "Piano")
        self.assertEqual(r("", "Chinese Zen", {"arrangement": "orchestral"}), "Erhu")
        self.assertEqual(r("Violin", "Zen", {"arrangement": "orchestral"}), "Violin")

    def test_batch_route_rejects_missing_instrument_only_in_single(self):
        from fastapi import HTTPException
        from backend.routers import projects as pr
        from backend.schemas import BatchCreate
        with self.assertRaises(HTTPException) as ctx:
            pr.create_batch(BatchCreate(count=1, music_style="Cafe"))
        self.assertEqual(ctx.exception.status_code, 422)
        seen = {}
        with mock.patch("backend.batch_service.create_batch",
                        side_effect=lambda **kw: seen.update(kw) or {"ok": True}):
            pr.create_batch(BatchCreate(count=1, music_style="Cafe jazz",
                                        suno_settings={"arrangement": "orchestral"}))
        self.assertEqual(seen["instrument"], "Piano")

    def test_schema_accepts_new_fields(self):
        from backend.schemas import ProjectSunoSettings
        m = ProjectSunoSettings(arrangement="rotate", rotate_instruments=["Piano"], bpm=90)
        self.assertEqual(ps.normalize_suno_settings(m.model_dump())["bpm"], 90)

    def test_bpm_guide_has_three_levels_per_genre(self):
        guide = ps.bpm_guide()
        keys = {g["genre"] for g in guide}
        self.assertTrue({g["key"] for g in ms.GENRES} <= keys)
        self.assertIn("orchestral", keys)
        for g in guide:
            levels = g["levels"]
            self.assertEqual([lv["level"] for lv in levels], ["slow", "normal", "fast"])
            self.assertTrue(levels[0]["min"] < levels[1]["min"] < levels[2]["min"])
            self.assertTrue(levels[0]["min"] <= g["suggest"] <= levels[2]["max"])
        self.assertEqual(ps.tempo_level("cafe", 120), "fast")
        self.assertEqual(ps.tempo_level("sleep", 44), "slow")
        self.assertEqual(ps.tempo_level("lofi", 80), "normal")

    def test_instrument_catalog_exposes_guide_and_rotation(self):
        from backend.routers.projects import instrument_catalog
        cat = instrument_catalog()
        self.assertTrue(cat["bpm_guide"])
        cafe = next(g for g in cat["genres"] if g["key"] == "cafe")
        self.assertGreaterEqual(len(cafe["rotation"]), 4)
        self.assertTrue(cafe["match"])


class RulesTests(unittest.TestCase):
    def test_rules_mention_fixed_bpm_and_rotation(self):
        spec, genre = ms.find_instrument("Piano"), ms.find_genre("Cafe")
        rot = ms.rotation_specs(["Piano", "Saxophone"])
        text = ms.suno_rules(spec, genre, "rotate", 100, rot)
        self.assertIn("exactly 100 BPM", text)
        self.assertIn("ROTATING LEAD", text)
        self.assertIn("Saxophone", text)
        self.assertIn("ORCHESTRAL", ms.suno_rules(spec, genre, "orchestral"))
        self.assertEqual(ms.suno_rules(spec, genre), ms.suno_rules(spec, genre, "single", 0))

    def test_compose_uses_fixed_bpm_outside_genre_range(self):
        styles, _ = _base_styles(bpm_fixed=120)
        self.assertIn("Tempo: 120 BPM", styles)

    def test_suggested_rotation_starts_with_lead(self):
        rot = ms.suggested_rotation("Bamboo Flute", "zen", 4)
        self.assertEqual(rot[0], "Bamboo Flute")
        self.assertEqual(len(rot), 4)
        self.assertEqual(len({r.lower() for r in rot}), 4)


class PlanTests(unittest.TestCase):
    def test_single_mode_unchanged(self):
        styles, excl = _base_styles()
        a = sp.build_suno_prompt_plan(styles, excl, 4, music_style="Cafe", instrument="Piano")
        self.assertTrue(all("instrument" not in p for p in a))
        self.assertTrue(all(p["styles"].startswith("Lead: solo acoustic piano") for p in a))

    def test_rotate_cycles_lead_per_create(self):
        styles, excl = _base_styles()
        rot = ["Piano", "Saxophone", "Acoustic Guitar", "Clarinet"]
        plan = sp.build_suno_prompt_plan(styles, excl, 8, music_style="Cafe",
                                         instrument="Piano", arrangement="rotate",
                                         rotation=rot)
        self.assertEqual([p["instrument"] for p in plan], rot + rot)
        self.assertEqual(len({p["styles"] for p in plan}), 8)
        for p in plan:
            spec = ms.find_instrument(p["instrument"])
            short = ms.lead_short(spec)
            self.assertTrue(p["styles"].startswith(f"Lead: {spec['suno']}."), p["styles"])
            self.assertIn(f"The {short} alone carries the melody", p["styles"])
            self.assertLessEqual(len(p["styles"]), 1000)
            # Không loại chính lead của bài đó; loại piano ở bài không phải piano.
            ex = [t.strip().lower() for t in p["exclusions"].split(",")]
            self.assertFalse(any(ms.mentions_instrument(t, spec)
                                 and not ms.competing_instruments(t, spec) for t in ex), ex)
            if p["instrument"] != "Piano":
                self.assertIn("piano", ex)
                self.assertNotIn("the piano", p["styles"].lower())
            self.assertIn("vocals", ex)
        # Sax / clarinet đơn âm → drone; guitar chơi hợp âm.
        sax = next(p for p in plan if p["instrument"] == "Saxophone")["styles"]
        self.assertIn("single faint low drone beneath the saxophone", sax)
        gtr = next(p for p in plan if p["instrument"] == "Acoustic Guitar")["styles"]
        self.assertRegex(gtr, r"Harmony on the guitar: [A-G]")

    def test_rotate_from_monophonic_base_gets_fallback_chords(self):
        styles, excl = _base_styles("Bamboo Flute", "Zen meditation", prog=False,
                                    support="soft warm pad, distant rain")
        self.assertIn("drone beneath the bamboo flute", styles)
        plan = sp.build_suno_prompt_plan(styles, excl, 2, music_style="Zen",
                                         instrument="Bamboo Flute", arrangement="rotate",
                                         rotation=["Bamboo Flute", "Guzheng"])
        zheng = plan[1]["styles"]
        self.assertRegex(zheng, r"Harmony on the guzheng: [A-G]\S* – ")
        self.assertNotIn("flute", zheng.lower())

    def test_rotate_without_list_falls_back_to_single(self):
        styles, excl = _base_styles()
        plan = sp.build_suno_prompt_plan(styles, excl, 2, music_style="Cafe",
                                         instrument="Piano", arrangement="rotate",
                                         rotation=[])
        self.assertEqual({p["instrument"] for p in plan}, {"Piano"})

    def test_orchestral_plan(self):
        styles, excl = _base_styles()
        plan = sp.build_suno_prompt_plan(styles, excl, 3, music_style="Cafe",
                                         instrument="Piano", arrangement="orchestral")
        for p in plan:
            self.assertTrue(p["styles"].startswith("Ensemble: "), p["styles"])
            self.assertIn("symphony orchestra", p["styles"])
            self.assertIn("featured solo voice", p["styles"])
            self.assertIn("Harmony across the orchestra:", p["styles"])
            self.assertLessEqual(len(p["styles"]), 1000)
            ex = p["exclusions"].lower()
            self.assertNotIn("string section", ex)
            self.assertNotIn("flute", ex)
            self.assertIn("vocals", ex)
            self.assertEqual(p["arrangement"], "orchestral")
        # Giọng đổi theo bài → vòng hợp âm dàn nhạc cũng được dời giọng.
        harm = [re.search(r"Harmony across the orchestra: ([^.]+)", p["styles"]).group(1)
                for p in plan]
        self.assertEqual(len(set(harm)), 3)

    def test_long_orchestral_styles_fit_by_dropping_whole_sentences(self):
        """LIVE 2026-12-04 #87: base ~640 + signature + dàn nhạc = 1013+ ký tự →
        job Suno chết. Giờ bỏ NGUYÊN câu phụ (Background…) thay vì báo lỗi."""
        data = {"genre": "cafe jazz, bossa nova",
                "mood": "upbeat, bright, energetic morning coffee shop, warm and sunny",
                "lead": "solo acoustic grand piano with crisp articulation",
                "support": "soft brushed drums, gentle upright bass, distant cafe chatter",
                "bpm": 81, "groove": "light bossa nova swing", "key": "F major",
                "progression": ["Fmaj7", "Dm7", "Gm7", "C7"],
                "melody": "lively syncopated phrases with playful grace notes and runs",
                "structure": "intro, theme A, theme B with improvised fill, theme A, outro",
                "mix": "warm, close-miked piano, clear lows, gentle room reverb"}
        styles, excl, _ = sp.compose_form_styles(data, ms.find_instrument("Piano"),
                                                 ms.find_genre("Cafe"), 81)
        styles = sp.compose_project_styles(
            styles, "Signature: phrases breathe in long four-bar arcs with soft "
                    "call-and-response; a sunlit wooden room with a gentle natural "
                    "reverb tail.")
        plan = sp.build_suno_prompt_plan(styles, excl, 125, music_style="Cafe",
                                         instrument="Piano", arrangement="orchestral",
                                         bpm=81)
        self.assertEqual(len({p["styles"] for p in plan}), 125)
        for p in plan:
            self.assertLessEqual(len(p["styles"]), 1000)
            self.assertIn("Harmony across the orchestra:", p["styles"])
            self.assertIn("Purely instrumental, no vocals.", p["styles"])
            # Thẻ giai điệu (2026-12-15) ngắn hơn câu melody gốc → nhiều lượt vừa
            # luôn; lượt nào phải rút thì bỏ NGUYÊN câu, không cắt giữa chừng.
            if "background" in p.get("shortened", ()):
                self.assertNotIn("Background, very quiet:", p["styles"])
        # Bản 1 nhạc cụ vẫn vừa → không bỏ câu nào.
        single = sp.build_suno_prompt_plan(styles, excl, 5, music_style="Cafe",
                                           instrument="Piano", bpm=81)
        self.assertFalse(any(p.get("shortened") for p in single))

    def test_fit_raises_when_core_alone_is_too_long(self):
        core = "Lead: piano. " + "very long core description " * 45
        with self.assertRaises(ValueError):
            sp._fit_plan_styles(core, "variation", "v", "m")

    def test_fixed_bpm_varies_only_three(self):
        styles, excl = _base_styles()
        plan = sp.build_suno_prompt_plan(styles, excl, 15, music_style="Cafe",
                                         instrument="Piano", bpm=110)
        bpms = _bpms(plan)
        self.assertEqual(bpms[0], 110)
        self.assertTrue(all(107 <= b <= 113 for b in bpms), bpms)
        self.assertIn("lively", plan[0]["styles"])

    def test_auto_bpm_keeps_genre_range(self):
        styles, excl = _base_styles()
        plan = sp.build_suno_prompt_plan(styles, excl, 15, music_style="Cafe",
                                         instrument="Piano")
        lo, hi = ms.find_genre("Cafe")["bpm"]
        self.assertTrue(all(lo <= b <= hi for b in _bpms(plan)))


class InstrumentQcTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.wav = Path(self.tmp.name) / "a.wav"
        self.wav.write_bytes(b"x")
        self.project = SimpleNamespace(instrument="Piano", music_style="Cafe")
        self.session = mock.MagicMock()
        self.session.get.return_value = self.project
        self.batch = SimpleNamespace(project_id=1)
        self.logs = []

    def tearDown(self):
        self.tmp.cleanup()

    def _cand(self, rid, sid):
        return SimpleNamespace(song_id=sid, request_id=rid, wav_path=str(self.wav),
                               content_qc_status="")

    def _make(self, cfg):
        from backend.video import instrument_qc, suno_service
        calls = []

        def analyze(path, instrument, style):
            calls.append(instrument)
            return {"clean": True}
        patches = [mock.patch.object(instrument_qc, "available", return_value=True),
                   mock.patch.object(instrument_qc, "analyze", side_effect=analyze),
                   mock.patch.object(instrument_qc, "describe", return_value="ok")]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        return suno_service._make_instrument_qc(self.session, self.batch, cfg,
                                                self.logs.append), calls

    def test_orchestral_skips_qc(self):
        qc, _ = self._make({"arrangement": "orchestral"})
        self.assertIsNone(qc)

    def test_rotate_scores_each_create_against_its_own_lead(self):
        plan = [{"instrument": "Piano"}, {"instrument": "Saxophone"},
                {"instrument": "Acoustic Guitar"}]
        qc, calls = self._make({"arrangement": "rotate", "prompt_plan": plan})
        for rid, sid in (("req1", "s1"), ("req2", "s2"), ("req3", "s3"),
                         ("req9:p2", "s4"), ("fix4:p3", "s5")):
            qc(self._cand(rid, sid))
        self.assertEqual(calls, ["Piano", "Saxophone", "Acoustic Guitar", "Saxophone",
                                 "Acoustic Guitar"])

    def test_single_uses_project_instrument(self):
        qc, calls = self._make({"prompt_plan": [{}, {}]})
        qc(self._cand("req2", "s1"))
        self.assertEqual(calls, ["Piano"])


if __name__ == "__main__":
    unittest.main()
