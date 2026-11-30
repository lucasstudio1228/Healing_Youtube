"""Thể loại Cafe + nhạc cụ jazz (sax/clarinet/vibraphone) + AI Music Producer v3.

Không gọi API thật: OpenAI client là MagicMock, to_english bị patch."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from backend.video import instrument_qc, music_spec, suno_prompt

API = SimpleNamespace(api_key="test-key", model="gpt-4.1",
                      to_client_kwargs=lambda: {"api_key": "test-key"})


def _resp(content: str):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


def _client(*contents):
    c = MagicMock()
    c.chat.completions.create.side_effect = [
        x if isinstance(x, Exception) else _resp(x if isinstance(x, str) else json.dumps(x))
        for x in contents]
    return c


def _sax_form(**over):
    base = {"analysis": {"theme": "rainy evening in a small cafe",
                         "listening_context": "work and study",
                         "emotional_arc": "settling in, warm reflection, soft goodbye",
                         "arrangement_strategy": "sax over brushes and upright bass, sparse"},
            "genre": "Cafe jazz", "mood": "warm, intimate, relaxed",
            "lead": "solo tenor saxophone, breathy close-miked tone",
            "support": "soft brushed jazz drums, warm upright bass, coffee shop murmur",
            "bpm": 84, "groove": "gentle bossa nova sway", "key": "F major",
            "progression": [], "melody": "lyrical mid-register phrases with soft bends",
            "structure": "short intro, main theme, gentle variation, fading outro",
            "mix": "warm small-club sound, gentle plate reverb"}
    base.update(over)
    return base


def _ctx(instrument="Saxophone", purpose="Cafe Jazz"):
    return json.dumps({"title": "Rainy Cafe", "instrument": instrument, "purpose": purpose,
                       "description": "a quiet evening cafe"})


class CafeGenreTests(unittest.TestCase):
    def test_cafe_matches_and_keeps_lofi(self):
        for name in ("Cafe Jazz", "Café", "Nhạc Cà Phê", "Bossa Nova", "Coffee shop"):
            self.assertEqual(music_spec.find_genre(name)["key"], "cafe", name)
        self.assertEqual(music_spec.find_genre("Lofi jazz")["key"], "lofi")
        self.assertEqual(music_spec.find_genre("")["key"], "meditation")

    def test_cafe_profile_has_groove_and_jazz_harmony(self):
        g = music_spec.find_genre("cafe")
        self.assertFalse(g["beatless"])
        self.assertIn("brushed", g["drums"])
        self.assertIn("upright", g["bass"])
        self.assertIn("maj7", g["scales"])

    def test_catalog_lists_cafe_and_new_instruments(self):
        keys = {i["key"] for i in music_spec.instrument_options()}
        self.assertTrue({"saxophone", "clarinet", "vibraphone", "piano", "cello"} <= keys)
        self.assertIn("cafe", [g["key"] for g in music_spec.GENRES])


class JazzInstrumentTests(unittest.TestCase):
    def test_aliases(self):
        for name in ("Saxophone", "sax", "Tenor Sax", "kèn saxophone"):
            self.assertEqual(music_spec.find_instrument(name)["key"], "saxophone", name)
        self.assertEqual(music_spec.find_instrument("Clarinet")["key"], "clarinet")
        self.assertEqual(music_spec.find_instrument("vibes")["key"], "vibraphone")

    def test_sax_lock_never_excludes_itself(self):
        sax = music_spec.find_instrument("Saxophone")
        self.assertFalse(music_spec.plays_chords(sax))
        excl = music_spec.leak_exclusions(sax)
        self.assertNotIn("saxophone", excl)
        self.assertIn("piano", excl)
        self.assertIn("trumpet", excl)
        self.assertEqual(music_spec.competing_instruments("a warm tenor sax line", sax), [])
        self.assertEqual(music_spec.competing_instruments("soft trumpet answers", sax),
                         ["trumpet"])

    def test_piano_and_cello_exclude_saxophone_in_cafe(self):
        for name in ("Piano", "Cello"):
            self.assertIn("saxophone", music_spec.leak_exclusions(music_spec.find_instrument(name)))

    def test_cafe_accents_keep_only_non_melodic(self):
        sax = music_spec.find_instrument("Saxophone")
        g = music_spec.find_genre("cafe")
        self.assertEqual(music_spec.accents_for(g["accents"], sax), g["accents"])

    def test_qc_lead_families(self):
        self.assertEqual(instrument_qc.lead_families("Saxophone"), ("reeds_brass",))
        self.assertEqual(instrument_qc.lead_families("Vibraphone"), ("mallet",))
        self.assertIn("drums", instrument_qc.GENRE_ALLOWED["cafe"])
        self.assertIn("Double bass", instrument_qc.GENRE_IGNORE_LABELS["cafe"])

    def test_family_matrix_ignores_labels(self):
        import numpy as np
        idx = {"Cello": 0, "Double bass": 1, "Saxophone": 2}
        probs = np.array([[0.0, 0.9, 0.5]])
        with patch.object(instrument_qc, "_label_index", return_value=idx):
            full = instrument_qc.family_matrix(probs)
            cafe = instrument_qc.family_matrix(probs, ("Double bass",))
        self.assertAlmostEqual(float(full["bowed"][0]), 0.9)
        self.assertAlmostEqual(float(cafe["bowed"][0]), 0.0)
        self.assertAlmostEqual(float(cafe["reeds_brass"][0]), 0.5)


class MusicProducerTests(unittest.TestCase):
    def _run(self, client, ctx=None):
        logs = []
        with patch("openai.OpenAI", return_value=client), \
                patch.object(suno_prompt, "to_english", side_effect=lambda t, *a, **k: t):
            out = suno_prompt.generate_suno_styles(ctx or _ctx(), API, log=logs.append,
                                                   project_title="Rainy Cafe")
        return out, logs

    def test_sax_cafe_valid_first_try(self):
        client = _client(_sax_form())
        out, _ = self._run(client)
        self.assertEqual(client.chat.completions.create.call_count, 1)
        self.assertEqual((out["genre"], out["instrument"]), ("cafe", "Saxophone"))
        self.assertEqual(out["prompt_version"], suno_prompt.PROMPT_VERSION)
        self.assertEqual(out["repairs"], 0)
        self.assertIn("listening_context", out["analysis"])
        st = out["styles"]
        self.assertTrue(st.startswith("Lead: solo tenor saxophone"))
        self.assertIn("single faint low drone beneath the saxophone", st)   # đơn âm
        self.assertIn("Tempo: 84 BPM", st)
        self.assertNotIn("listening_context", st)          # analysis không vào Styles
        self.assertLessEqual(len(st), suno_prompt.STYLES_MAX_CHARS)
        terms = [t.strip() for t in out["exclusions"].split(",")]
        self.assertNotIn("saxophone", terms)
        self.assertIn("vocals", terms)
        self.assertNotIn("drums", terms)                    # cafe có trống brush
        kwargs = client.chat.completions.create.call_args.kwargs
        self.assertEqual(kwargs["temperature"], 0.35)
        self.assertIn("Cafe jazz", kwargs["messages"][0]["content"])

    def test_repair_loop_sends_structured_errors(self):
        client = _client("not json at all", _sax_form(key="lovely"),
                         _sax_form(melody="sax with a soft trumpet reply"), _sax_form())
        out, logs = self._run(client)
        self.assertEqual(client.chat.completions.create.call_count, 4)
        self.assertEqual(out["repairs"], 3)
        last = client.chat.completions.create.call_args.kwargs["messages"]
        repair = last[-1]["content"]
        self.assertIn("VALIDATION FAILED (repair attempt 3/3)", repair)
        self.assertIn("trumpet", repair)
        self.assertTrue(any("sửa 3 lần" in m for m in logs))

    def test_gives_up_after_max_repairs(self):
        bad = _sax_form(key="nice")
        client = _client(bad, bad, bad, bad)
        out, _ = self._run(client)
        self.assertIsNone(out)
        self.assertEqual(client.chat.completions.create.call_count, 1 + suno_prompt.MAX_REPAIRS)

    def test_proxy_without_response_format(self):
        client = _client(RuntimeError("unsupported parameter: response_format"), _sax_form())
        out, _ = self._run(client)
        self.assertIsNotNone(out)
        calls = client.chat.completions.create.call_args_list
        self.assertIn("response_format", calls[0].kwargs)
        self.assertNotIn("response_format", calls[1].kwargs)

    def test_fenced_json_is_accepted(self):
        client = _client("```json\n" + json.dumps(_sax_form()) + "\n```")
        out, _ = self._run(client)
        self.assertIsNotNone(out)
        self.assertEqual(out["repairs"], 0)

    def test_fixed_params_say_max_mode_on(self):
        self.assertIn("Max Mode On", music_spec.SUNO_FIXED_PARAMS)
        self.assertNotIn("Max Mode Off", music_spec.SUNO_FIXED_PARAMS)


if __name__ == "__main__":
    unittest.main()
