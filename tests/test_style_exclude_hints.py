"""Ý tưởng «Style» / «Exclude Styles» tuỳ chọn thay ô Description (2026-12-02).

Trống → producer y như cũ; có → chỉ là ý tưởng BỔ SUNG gửi kèm cho ChatGPT web,
Exclude được gộp vào bộ chuẩn (không bao giờ loại nhạc cụ chủ đạo).
Không gọi API/trình duyệt thật: OpenAI client là MagicMock, to_english bị patch."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from backend import project_settings
from backend.schemas import ProjectSunoSettings
from backend.video import music_spec, suno_prompt
from tests.test_cafe_producer import API, _client, _ctx, _sax_form


def _run(client, ctx=None, **hints):
    logs = []
    with patch("openai.OpenAI", return_value=client), \
            patch.object(suno_prompt, "to_english", side_effect=lambda t, *a, **k: t):
        out = suno_prompt.generate_suno_styles(ctx or _ctx(), API, log=logs.append,
                                               project_title="Rainy Cafe", **hints)
    user_msg = client.chat.completions.create.call_args.kwargs["messages"][1]["content"]
    return out, user_msg, logs


class HintSettingsTests(unittest.TestCase):
    def test_normalize_keeps_trimmed_hints(self):
        ss = project_settings.normalize_suno_settings(
            {"style_hint": "  ấm áp,\n mưa nhẹ ", "exclude_hint": "", "bpm": 60})
        self.assertEqual(ss["style_hint"], "ấm áp, mưa nhẹ")
        self.assertNotIn("exclude_hint", ss)
        long = project_settings.normalize_suno_settings({"style_hint": "x" * 900})
        self.assertEqual(len(long["style_hint"]), project_settings.HINT_MAX_CHARS)

    def test_hints_never_reach_suno_config(self):
        proj = SimpleNamespace(suno_settings=json.dumps(
            {"target_tracks": 10, "style_hint": "rain", "exclude_hint": "bells"}))
        ov = project_settings.suno_overrides(proj)
        self.assertNotIn("style_hint", ov)
        self.assertNotIn("exclude_hint", ov)
        self.assertEqual(ov["target_tracks"], 10)
        self.assertEqual(project_settings.music_hints(proj),
                         {"style": "rain", "exclude": "bells"})
        self.assertEqual(project_settings.music_hints(SimpleNamespace(suno_settings="")),
                         {"style": "", "exclude": ""})

    def test_schema_accepts_hints(self):
        s = ProjectSunoSettings(style_hint="warm", exclude_hint="no synth")
        self.assertEqual(s.model_dump()["exclude_hint"], "no synth")


class ProducerHintTests(unittest.TestCase):
    def test_no_hints_prompt_unchanged(self):
        out, msg, _ = _run(_client(_sax_form()))
        self.assertIsNotNone(out)
        self.assertNotIn("USER STYLE IDEAS", msg)
        self.assertNotIn("USER EXCLUDE IDEAS", msg)
        self.assertIn("(supplementary): (none)\n\n", msg)   # y như trước: 1 dòng trống

    def test_style_hint_is_required_but_complements_ai(self):
        out, msg, _ = _run(_client(_sax_form()), style_hint="autumn morning, soft rain")
        self.assertIn("USER STYLE IDEAS (REQUIRED - the user's own ideas): "
                      "autumn morning, soft rain", msg)
        self.assertIn("MUST be clearly audible", msg)
        self.assertIn("not limited to them", msg)            # vẫn thêm ý riêng của AI
        self.assertIn('"user_style_tags"', msg)
        self.assertNotIn("USER EXCLUDE IDEAS", msg)
        self.assertIsNotNone(out)

    def test_ai_style_tags_land_in_styles(self):
        form = _sax_form(user_style_tags=["morning energy", "sunlit terrace"])
        out, _, logs = _run(_client(form), style_hint="năng lượng buổi sáng")
        self.assertIn("warm, intimate, relaxed, morning energy, sunlit terrace", out["styles"])
        self.assertEqual(out["user_style_tags"], ["morning energy", "sunlit terrace"])
        self.assertTrue(any("Ý tưởng Style của bạn" in m for m in logs))

    def test_style_falls_back_to_user_phrases_and_filters_conflicts(self):
        # AI quên user_style_tags → dùng cụm người dùng; bỏ cụm có nhạc cụ khác lead
        # / giọng hát; cụm đã có sẵn trong Styles không chèn lại.
        out, _, _ = _run(_client(_sax_form()),
                         style_hint="cheerful morning energy, piano chords, soft humming, warm")
        self.assertIn("relaxed, cheerful morning energy.", out["styles"])
        self.assertNotIn("piano chords", out["styles"])
        self.assertNotIn("humming,", out["styles"].split("Purely")[0])
        self.assertEqual(out["user_style_tags"], ["cheerful morning energy", "warm"])

    def test_beatless_genre_turns_energy_into_allowed_tags(self):
        piano = _sax_form(genre="Meditative ambient", lead="solo acoustic piano, warm felt",
                          support="faint birdsong, garden breeze",
                          progression=["Fmaj7", "Gadd9", "Em7", "Am7"],
                          groove="free-flowing rubato", bpm=64,
                          user_style_tags=["bright morning feel", "light drum groove"])
        out, _, _ = _run(_client(piano), ctx=_ctx("Piano", "meditation"),
                         style_hint="năng lượng buổi sáng")
        self.assertIn("bright morning feel", out["styles"])
        self.assertNotIn("drum groove", out["styles"])       # thể loại không nhịp

    def test_tags_dropped_instead_of_failing_when_too_long(self):
        spec = music_spec.resolve_instrument("Saxophone", None)
        genre = music_spec.find_genre("Cafe Jazz")
        base_len = len(suno_prompt.compose_form_styles(_sax_form(), spec, genre)[0])
        pad = suno_prompt.BASE_STYLES_MAX_CHARS - base_len - 25      # còn chỗ ~1 tag
        melody = _sax_form()["melody"] + " and" * (pad // 4)
        form = _sax_form(melody=melody, user_style_tags=["sunlit terrace", "b" * 30])
        out, _, _ = _run(_client(form), style_hint="idea")
        # Bản AI đã sát 600 ký tự → bớt tag thay vì bắt AI viết lại rồi thất bại.
        self.assertIsNotNone(out)
        self.assertEqual(out["user_style_tags"], ["sunlit terrace"])

    def test_exclude_tags_are_normalized(self):
        n = suno_prompt.normalize_exclude_tag
        self.assertEqual(n("beatless"), "beat")
        self.assertEqual(n("drumless"), "drums")
        self.assertEqual(n("Bassless"), "bass")
        self.assertEqual(n("no heavy reverb"), "heavy reverb")
        self.assertEqual(n("drum-free"), "drums")
        self.assertEqual(n("timeless"), "timeless")         # chỉ đổi từ âm thanh đã biết

    def test_excluded_sounds_leave_support_and_plan(self):
        out, _, _ = _run(_client(_sax_form()), exclude_hint="beatless, drumless, bassless")
        terms = [t.strip().lower() for t in out["exclusions"].split(",")]
        for t in ("beat", "drums", "bass"):
            self.assertIn(t, terms)
        self.assertNotIn("beatless", terms)
        bg = out["styles"].split("Background, very quiet:")[1].split(".")[0]
        self.assertNotIn("bass", bg)
        self.assertNotIn("drum", bg)
        self.assertIn("coffee shop murmur", bg)
        plan = suno_prompt.build_suno_prompt_plan(out["styles"], out["exclusions"], 8,
                                                  music_style="Cafe Jazz",
                                                  instrument="Saxophone")
        for item in plan:
            self.assertNotIn("bass line", item["variation"])
            self.assertNotIn("brushed snare", item["variation"])

    def test_lively_styles_do_not_get_sleep_tail(self):
        base = ("Lead: solo acoustic piano. Meditative ambient, warm, cheerful, uplifting. "
                "The piano alone carries the melody: arches. Key: F Lydian. Harmony on the "
                "piano: Fmaj7 – Gadd9 – Em7. Tempo: 64 BPM, rubato. Background, very quiet: "
                "birdsong. Structure: intro, theme, outro. Mix: warm. Purely instrumental, "
                "no vocals.")
        plan = suno_prompt.build_suno_prompt_plan(base, "vocals", 3, music_style="meditation",
                                                  instrument="Piano")
        self.assertTrue(all("sleep-ready" not in p["variation"] for p in plan))
        calm = base.replace("cheerful, uplifting", "serene, peaceful")
        plan = suno_prompt.build_suno_prompt_plan(calm, "vocals", 3, music_style="meditation",
                                                  instrument="Piano")
        self.assertTrue(all("sleep-ready" in p["variation"] for p in plan))

    def test_exclude_hint_merges_ai_tags_but_never_the_lead(self):
        form = _sax_form(extra_exclusions=["electronic synth", "church bells",
                                           "saxophone", "vocals", "x" * 60])
        out, msg, logs = _run(_client(form), exclude_hint="no synths, no bells")
        self.assertIn("USER EXCLUDE IDEAS", msg)
        self.assertIn('"extra_exclusions"', msg)
        terms = [t.strip().lower() for t in out["exclusions"].split(",")]
        self.assertIn("electronic synth", terms)
        self.assertIn("church bells", terms)
        self.assertNotIn("saxophone", terms)                 # không bao giờ loại lead
        self.assertEqual(terms.count("vocals"), 1)            # không trùng
        self.assertFalse(any(len(t) > 40 for t in terms))
        self.assertTrue(any("Thêm Exclude theo ý tưởng" in m for m in logs))

    def test_exclude_hint_falls_back_to_user_phrases(self):
        out, _, _ = _run(_client(_sax_form()), exclude_hint="heavy drums; electric guitar")
        terms = [t.strip().lower() for t in out["exclusions"].split(",")]
        self.assertIn("heavy drums", terms)
        self.assertIn("electric guitar", terms)

    def test_merge_caps_extra_tags(self):
        spec = music_spec.resolve_instrument("Saxophone", None)
        merged = suno_prompt.merge_user_exclusions(
            "vocals", [f"tag {i}" for i in range(20)], spec)
        self.assertEqual(len(merged.split(",")), 1 + suno_prompt.MAX_EXTRA_EXCLUSIONS)


if __name__ == "__main__":
    unittest.main()
