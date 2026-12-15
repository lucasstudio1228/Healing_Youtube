"""ChatGPT web viết TRỌN Styles + Exclude cho từng lượt Create (2026-12-15).

Không mở trình duyệt, không gọi API thật: phiên web là FakeSession, OpenAI là
MagicMock, to_english bị patch."""
import json
import re
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from backend.video import chatgpt_web as W
from backend.video import suno_prompt, suno_service
from backend.video import suno_web_plan as P

API = SimpleNamespace(api_key="sk-test", model="gpt-4.1", base_url=None,
                      to_client_kwargs=lambda: {})

KEYS = [("G major", "G – Em – C – D"), ("D major", "D – Bm – G – A"),
        ("A major", "A – F#m – D – E"), ("C major", "C – Am – F – G"),
        ("F major", "F – Dm – Bb – C"), ("E major", "E – C#m – A – B")]
DESCS = [
    "Flowing broken-chord arpeggios rise and fall like sunlight on water, a simple singable "
    "motif in the middle register returning with small changes, soft intro, two gentle "
    "sections, a brighter bridge and a long tender fade.",
    "Slow single-line melody high on the keyboard answered by calm low octaves, phrases of "
    "four bars that breathe between them, form A A B A with a quiet coda, warm close-miked "
    "sound with a light plate reverb.",
    "Lilting waltz figure in 3/4 with rolling left-hand patterns, a playful stepwise tune "
    "that climbs then settles, rondo-like form with three short returning themes, airy open "
    "stereo image and clean bright highs.",
    "Repeating ostinato of gentle block chords under a sparse pentatonic melody, call and "
    "response between registers, a journey from dawn stillness to a sunny midsection and "
    "back, soft hall ambience.",
    "Spacious rubato opening then a steady flowing pulse, melody built on wide sixths and "
    "tenths, theme and three variations each a little lighter, intimate felt-hammer warmth.",
    "Delicate high-register sparkle over mid-range chords, short motif developed through "
    "sequences, binary form with a repeated second half, fresh morning colour, crisp detail.",
]
EXCL = "vocals, guitar, harp, string section, synth pad, flute, bells, organ, choir, drums"


def song(n, *, lead="Solo acoustic piano, soft felt tone", bpm=65, key=None, chords=True,
         desc=None, extra="", exclude=EXCL):
    k, prog = key or KEYS[(n - 1) % len(KEYS)]
    styles = (f"{lead}, bright relaxing instrumental, {bpm} BPM, Key: {k}. "
              + (f"Chord progression: {prog}. " if chords else "")
              + (desc or DESCS[(n - 1) % len(DESCS)]) + extra
              + " Steady even dynamics, fresh natural mood.")
    return {"n": n, "lead": "piano", "key": k, "bpm": bpm, "concept": f"idea {n}",
            "styles": styles, "exclude": exclude}


def reply(songs, **extra):
    out = {"analysis": {"theme": "meadow", "purity_strategy": "piano alone"},
           "suno_params": {"weirdness": 25, "style_influence": 82},
           "user_style_tags": [], "user_exclude_tags": [], "songs": songs}
    out.update(extra)
    return out


class FakeSession:
    def __init__(self, *replies):
        self.replies = list(replies)
        self.asked = []

    def ask(self, text):
        self.asked.append(text)
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return "```json\n" + json.dumps(r) + "\n```"

    def close(self):
        pass


def ctx(instrument="Piano", purpose="Relaxing"):
    return json.dumps({"title": "Morning Meadow", "instrument": instrument,
                       "purpose": purpose, "description": "a sunny spring meadow"})


def run(*replies, count=3, spares=0, fallback=API, openai_client=None, **kw):
    sess = FakeSession(*replies)
    cfg = W.WebApiConfig(session=sess, fallback=fallback)
    logs = []
    with patch("openai.OpenAI", return_value=openai_client or MagicMock()), \
            patch.object(P, "to_english", side_effect=lambda t, *a, **k: t):
        out = P.generate_suno_plan_web(kw.pop("idea", ctx()), cfg, log=logs.append,
                                       project_title="Morning Meadow", count=count,
                                       spares=spares, **kw)
    return out, sess, logs


class DirectPlanTests(unittest.TestCase):
    def test_valid_plan_is_used_verbatim_with_mandatory_excludes(self):
        songs = [song(i) for i in range(1, 6)]
        out, sess, logs = run(reply(songs), count=3, spares=2)
        self.assertEqual(len(out["plan"]), 3)
        self.assertEqual(len(out["spares"]), 2)
        self.assertEqual(out["engine"], "chatgpt_web")
        self.assertEqual(out["suno_params"], {"weirdness": 25, "style_influence": 82})
        for i, item in enumerate(out["plan"]):
            self.assertEqual(item["request"], i + 1)
            self.assertEqual(item["styles"], songs[i]["styles"].strip())   # không thêm chữ
            low = item["exclusions"].lower()
            for t in ("vocals", "singing", "drums", "bass", "percussion", "guitar"):
                self.assertIn(t, low)
            self.assertNotIn("piano", low)
        self.assertIsNone(out["spares"][0]["request"])
        prompt = sess.asked[0]
        self.assertIn("Song #1: lead = solo acoustic piano", prompt)
        self.assertIn("62-68 BPM", prompt)
        self.assertIn("NEVER write negative phrases", prompt)
        self.assertFalse(re.search(r"[\u00c0-\u024f\u1e00-\u1eff]", prompt))  # không tiếng Việt
        self.assertEqual(len(sess.asked), 1)

    def test_extra_layers_and_negations_are_repaired(self):
        bad = song(2, extra=" Under it a soft drone pad, no drums.")
        out, sess, logs = run(reply([song(1), bad, song(3)]),
                              reply([song(1), song(2), song(3)]))
        self.assertEqual(out["repairs"], 1)
        self.assertIn("VALIDATION FAILED (repair attempt 1/3)", sess.asked[1])
        self.assertIn("extra layers", sess.asked[1])
        self.assertIn("negative phrases", sess.asked[1])
        self.assertNotIn("drone", " ".join(p["styles"] for p in out["plan"]))

    def test_other_instrument_and_bass_rejected(self):
        bad = song(1, extra=" A soft guitar and a warm bass line join later.")
        problems = P.validate_song(bad, P.build_slots(1, "single",
                                   suno_prompt.music_spec.find_instrument("Piano"), [])[0],
                                   suno_prompt.music_spec.find_genre("Relaxing"), (62, 68),
                                   [], [], False, False)
        txt = " ".join(problems)
        self.assertIn("other instruments", txt)
        self.assertIn("bass", txt)

    def test_monophonic_lead_must_not_have_chords(self):
        flute = song(1, lead="Solo Chinese bamboo flute, breathy airy tone",
                     exclude="vocals, piano, guitar, harp, string section, synth pad, bells, drums")
        spec = suno_prompt.music_spec.find_instrument("Bamboo Flute")
        slot = P.build_slots(1, "single", spec, [])[0]
        self.assertIn("MONOPHONIC", slot.describe())
        probs = P.validate_song(flute, slot, suno_prompt.music_spec.find_genre("Zen"),
                                (50, 66), [], [], False, False)
        self.assertTrue(any("monophonic" in p for p in probs))
        ok = song(1, lead="Solo Chinese bamboo flute, breathy airy tone", chords=False,
                  bpm=60, exclude="vocals, piano, guitar, harp, string section, synth pad, "
                                  "bells, drums")
        self.assertEqual(P.validate_song(ok, slot, suno_prompt.music_spec.find_genre("Zen"),
                                         (50, 66), [], [], False, False), [])

    def test_exclude_must_not_remove_lead_and_bpm_in_range(self):
        bad = song(1, bpm=80, exclude="vocals, piano, guitar, harp, string section, "
                                      "synth pad, bells")
        spec = suno_prompt.music_spec.find_instrument("Piano")
        probs = " ".join(P.validate_song(bad, P.build_slots(1, "single", spec, [])[0],
                                         suno_prompt.music_spec.find_genre("Relaxing"),
                                         (62, 68), [], [], False, False))
        self.assertIn("own lead", probs)
        self.assertIn("outside 62-68", probs)

    def test_similar_songs_and_same_key_rejected(self):
        same = song(2, key=KEYS[0], desc=DESCS[0])
        out, sess, _ = run(reply([song(1), same, song(3)]),
                           reply([song(1), song(2), song(3)]))
        self.assertIn("too similar", sess.asked[1])
        self.assertIn("same key", sess.asked[1])
        self.assertEqual(len({p["key"] for p in out["plan"]}), 3)

    def test_partial_after_repairs_asks_only_missing_songs(self):
        bad = song(2, extra=" With a soft synth pad.")
        out, sess, _ = run(*[reply([song(1), bad, song(3)])] * 4, reply([song(2)]))
        self.assertEqual([p["request"] for p in out["plan"]], [1, 2, 3])
        self.assertEqual(len(sess.asked), 5)
        self.assertIn("Write ONLY these 1 songs", sess.asked[4])
        self.assertIn("SONGS ALREADY WRITTEN", sess.asked[4])
        self.assertIn("Song #2:", sess.asked[4])

    def test_rotate_assigns_lead_per_song(self):
        guitar = song(2, lead="Solo nylon-string acoustic guitar, warm fingerpicked tone",
                      desc="Gentle travis-style picking with open ringing strings, a "
                           "folk-like tune that wanders and returns, verse and chorus with "
                           "an unhurried instrumental break, intimate wooden warmth.",
                      exclude="vocals, piano, harp, string section, synth pad, flute, bells, drums")
        out, sess, _ = run(reply([song(1), guitar, song(3)]), arrangement="rotate",
                           rotation=["Piano", "Acoustic Guitar"])
        self.assertIn("Song #2: lead = solo", sess.asked[0])
        self.assertIn("guitar", sess.asked[0].split("Song #2:")[1].split("\n")[0].lower())
        self.assertEqual([p["instrument"] for p in out["plan"]],
                         ["Piano", "Acoustic Guitar", "Piano"])

    def test_user_style_tags_required_and_user_excludes_merged(self):
        tagged = [song(i, extra=" Sunny morning glow.") for i in (1, 2, 3)]
        out, sess, _ = run(reply([song(1), song(2), song(3)]),
                           reply(tagged, user_style_tags=["sunny morning glow"],
                                 user_exclude_tags=["rain sounds"]),
                           style_hint="sunny morning glow", exclude_hint="rain sounds")
        self.assertIn("user_style_tags", sess.asked[1])
        self.assertEqual(out["user_style_tags"], ["sunny morning glow"])
        self.assertTrue(all("rain sounds" in p["exclusions"] for p in out["plan"]))

    def test_web_error_falls_back_to_api_with_same_request(self):
        api_client = MagicMock()
        api_client.chat.completions.create.return_value = SimpleNamespace(choices=[
            SimpleNamespace(message=SimpleNamespace(content=json.dumps(
                reply([song(1), song(2), song(3)]))))])
        out, _, logs = run(W.ChatGPTWebError("Chưa đăng nhập ChatGPT web"),
                           openai_client=api_client)
        self.assertEqual(out["engine"], "api")
        self.assertTrue(any("API dự phòng" in m for m in logs))
        sent = api_client.chat.completions.create.call_args.kwargs["messages"][1]["content"]
        self.assertIn("Song #1: lead", sent)

    def test_web_error_without_api_key_gives_none(self):
        out, _, logs = run(W.ChatGPTWebError("Chưa đăng nhập ChatGPT web"), fallback=None)
        self.assertIsNone(out)

    def test_direct_plan_disabled_in_tests_and_api_engine(self):
        self.assertFalse(P.direct_plan_enabled())
        with patch.dict("os.environ", {"MM_BLOCK_CHATGPT_WEB": "0",
                                       "MM_SUNO_PROMPT_ENGINE": "api"}):
            self.assertFalse(P.direct_plan_enabled())
        with patch.dict("os.environ", {"MM_BLOCK_CHATGPT_WEB": "0",
                                       "MM_SUNO_PROMPT_ENGINE": "chatgpt_web"}):
            self.assertTrue(P.direct_plan_enabled())

    def test_bpm_window(self):
        g = suno_prompt.music_spec.find_genre
        self.assertEqual(P.bpm_window(g("Relaxing"), 0), (62, 68))
        self.assertEqual(P.bpm_window(g("Lofi"), 0), (68, 88))
        self.assertEqual(P.bpm_window(g("Lofi"), 80), (77, 83))


class WiringTests(unittest.TestCase):
    def _prepare(self, res):
        project = SimpleNamespace(id=7, name="Morning Meadow")
        cfg = suno_service.resolve_batch_config({"max_create_actions": 3})
        arr = {"arrangement": "single", "bpm": 0, "rotate_instruments": []}
        with patch.object(P, "direct_plan_enabled", return_value=True), \
                patch.object(P, "generate_suno_plan_web", return_value=res) as gen, \
                patch("backend.project_settings.arrangement_of", return_value=arr), \
                patch("backend.project_settings.music_hints",
                      return_value={"style": "", "exclude": ""}), \
                patch("backend.video.prompt_workflow.project_context",
                      return_value={"music_idea": "", "instrument": "Piano",
                                    "purpose": "Relaxing"}), \
                patch("backend.video.prompt_catalog.project_brief",
                      return_value={"music": ""}), \
                patch("backend.video.prompt_catalog.claim_prompts", return_value={}), \
                patch("backend.core_bridge.get_api_config_from_db", return_value=API):
            out = suno_service.prepare_batch_prompts(project, cfg)
        return out, gen

    def test_prepare_uses_chatgpt_plan_and_spares(self):
        plan = [{"request": i + 1, "styles": song(i + 1)["styles"], "exclusions": EXCL,
                 "instrument": "Piano"} for i in range(3)]
        spares = [{"request": None, "spare": 1, "styles": song(4)["styles"],
                   "exclusions": EXCL, "instrument": "Piano"}]
        res = {"plan": plan, "spares": spares, "suno_params": {"weirdness": 24},
               "engine": "chatgpt_web", "bpm_range": [62, 68], "arrangement": "single"}
        out, gen = self._prepare(res)
        self.assertEqual(out["prompt_plan"], plan)
        self.assertEqual(out["prompt_engine"], P.PLAN_VERSION)
        self.assertEqual(out["spare_prompts"], spares)
        self.assertEqual(out["weirdness"], 24)
        self.assertEqual(gen.call_args.kwargs["count"], 3)
        self.assertEqual(gen.call_args.kwargs["spares"], suno_service.spare_prompt_count(3))
        # Bài bị loại → dùng prompt dự phòng ChatGPT đã viết, rồi mới tự biến tấu.
        fresh = suno_prompt.fresh_track_prompt(out, 1, [])
        self.assertEqual(fresh["styles"], spares[0]["styles"])
        fresh2 = suno_prompt.fresh_track_prompt(out, 1, [spares[0]["styles"]])
        self.assertNotEqual(fresh2["styles"], plan[1]["styles"])
        bpm = int(suno_prompt._BPM_RE.search(fresh2["styles"]).group(1))
        self.assertTrue(62 <= bpm <= 68)
        self.assertNotIn("drone", fresh2["styles"].lower())

    def test_prepare_fails_before_suno_when_chatgpt_cannot_write(self):
        with self.assertRaisesRegex(ValueError, "không tốn credit"):
            self._prepare(None)


if __name__ == "__main__":
    unittest.main()
