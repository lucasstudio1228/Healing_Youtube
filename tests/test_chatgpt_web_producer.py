"""AI Music Producer qua ChatGPT WEB (2026-11-30, port từ tool Cover nhạc).

Không mở trình duyệt, không gọi API thật: phiên web là FakeSession, OpenAI là
MagicMock, to_english bị patch."""
import json
import os
import re
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from backend.video import chatgpt_web as W
from backend.video import suno_prompt
from backend.video import suno_service

from tests.test_cafe_producer import API, _client, _ctx, _sax_form

_VI = re.compile(r"[ăâđêôơưàáạảãèéẹẻẽìíịỉĩòóọỏõùúụủũỳýỵỷỹ]", re.I)


class FakeSession:
    """Đứng thay ChatGPTWebSession: trả lần lượt các câu trả lời đã soạn."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.asked: list[str] = []
        self.closed = False

    def ask(self, text):
        self.asked.append(text)
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r if isinstance(r, str) else "```json\n" + json.dumps(r) + "\n```"

    def close(self):
        self.closed = True


def _web(*replies, fallback=API):
    return W.WebApiConfig(session=FakeSession(*replies), fallback=fallback)


class ModelPickTests(unittest.TestCase):
    def test_strongest_model_menu_style_1(self):
        names = ["GPT-5.6 Instant", "GPT-6", "GPT-6.2 Thinking", "GPT-6.2 mini",
                 "GPT-5 | Leaving on Dec 1"]
        self.assertEqual(W.pick_strongest(names), 2)

    def test_strongest_model_menu_style_2(self):
        names = ["Default", "GPT-6.2 Astra", "GPT-6.2 Sol", "GPT-6.1 Terra"]
        self.assertEqual(W.pick_strongest(names), 1)
        self.assertIsNone(W.pick_strongest([]))

    def test_blocked_while_testing_and_env_override(self):
        self.assertTrue(W.blocked())
        with patch.dict(os.environ, {"MM_BLOCK_CHATGPT_WEB": "1"}):
            self.assertTrue(W.blocked())
        with patch.dict(os.environ, {"MM_BLOCK_CHATGPT_WEB": "0"}):
            self.assertFalse(W.blocked())

    def test_real_session_refuses_in_tests(self):
        with self.assertRaises(W.ChatGPTWebError):
            W.ChatGPTWebSession().ask("hello")


class WebClientTests(unittest.TestCase):
    def test_prompt_wrappers_are_english(self):
        for text in (W.build_prompt("SYS", "DATA"), W.build_plain_prompt("SYS", "DATA")):
            self.assertIsNone(_VI.search(text), text)
            self.assertIn("SYS", text)
            self.assertIn("DATA", text)

    def test_json_mode_strips_fence_and_merges_system(self):
        sess = FakeSession('Sure!\n```json\n{"a": 1}\n```')
        client = W.openai_client(W.WebApiConfig(session=sess))
        resp = client.chat.completions.create(
            model="x", response_format={"type": "json_object"},
            messages=[{"role": "system", "content": "RULES"},
                      {"role": "user", "content": "TASK"}])
        self.assertEqual(json.loads(resp.choices[0].message.content), {"a": 1})
        self.assertIn("RULES", sess.asked[0])
        self.assertIn("TASK", sess.asked[0])
        self.assertIn("```json", sess.asked[0])

    def test_repair_turns_are_retold_in_one_message(self):
        sess = FakeSession('{"ok": true}')
        client = W.WebChatClient(sess)
        client.chat.completions.create(
            response_format={"type": "json_object"},
            messages=[{"role": "system", "content": "S"},
                      {"role": "user", "content": "FIRST"},
                      {"role": "assistant", "content": "{\"bad\": 1}"},
                      {"role": "user", "content": "VALIDATION FAILED"}])
        asked = sess.asked[0]
        self.assertLess(asked.index("FIRST"), asked.index("YOUR PREVIOUS ANSWER"))
        self.assertLess(asked.index("YOUR PREVIOUS ANSWER"), asked.index("VALIDATION FAILED"))

    def test_plain_mode(self):
        sess = FakeSession("```\nhello world\n```")
        resp = W.WebChatClient(sess).create(messages=[{"role": "user", "content": "x"}])
        self.assertEqual(resp.choices[0].message.content, "hello world")


class WebProducerTests(unittest.TestCase):
    def _run(self, cfg, openai_client=None):
        logs = []
        with patch("openai.OpenAI", return_value=openai_client or MagicMock()), \
                patch.object(suno_prompt, "to_english", side_effect=lambda t, *a, **k: t):
            out = suno_prompt.generate_suno_styles(_ctx(), cfg, log=logs.append,
                                                   project_title="Rainy Cafe")
        return out, logs

    def test_web_answer_used_with_clamped_slider_params(self):
        form = _sax_form(suno_params={"weirdness": 90, "style_influence": "78"})
        cfg = _web(form)
        api_client = MagicMock()
        out, logs = self._run(cfg, api_client)
        self.assertEqual(out["engine"], "chatgpt_web")
        self.assertEqual(out["suno_params"], {"weirdness": 40, "style_influence": 78})
        self.assertEqual(api_client.chat.completions.create.call_count, 0)   # không tốn API
        self.assertNotIn("suno_params", out["styles"])
        self.assertNotIn("weirdness", out["styles"].lower())
        self.assertTrue(any("ChatGPT web" in m for m in logs))
        self.assertIsNone(_VI.search(cfg.session.asked[0]))                  # prompt EN

    def test_web_repair_loop(self):
        cfg = _web(_sax_form(key="lovely"), _sax_form())
        out, _ = self._run(cfg)
        self.assertEqual(out["repairs"], 1)
        self.assertIn("VALIDATION FAILED (repair attempt 1/3)", cfg.session.asked[1])

    def test_web_error_falls_back_to_api(self):
        cfg = _web(W.ChatGPTWebError("Chưa đăng nhập ChatGPT web"))
        api_client = _client(_sax_form())
        out, logs = self._run(cfg, api_client)
        self.assertIsNotNone(out)
        self.assertEqual(out["engine"], "api")
        self.assertEqual(api_client.chat.completions.create.call_count, 1)
        self.assertTrue(any("API dự phòng" in m for m in logs))

    def test_web_error_without_api_key_gives_none(self):
        cfg = _web(W.ChatGPTWebError("Chưa đăng nhập ChatGPT web"),
                   fallback=SimpleNamespace(api_key="", model="", to_client_kwargs=dict))
        out, _ = self._run(cfg)
        self.assertIsNone(out)

    def test_bad_params_are_dropped(self):
        self.assertEqual(suno_prompt.suno_params_from({"suno_params": "high"}), {})
        self.assertEqual(suno_prompt.suno_params_from(
            {"suno_params": {"weirdness": True, "style_influence": 10}}),
            {"style_influence": 70})

    def test_api_path_still_works(self):
        out, _ = self._run(API, _client(_sax_form()))
        self.assertEqual(out["engine"], "api")


class ProducerConfigTests(unittest.TestCase):
    def test_tests_keep_api_config(self):
        self.assertIs(suno_prompt.producer_api_config(API), API)

    def test_web_config_when_allowed(self):
        with patch.dict(os.environ, {"MM_BLOCK_CHATGPT_WEB": "0",
                                     "MM_SUNO_PROMPT_ENGINE": ""}):
            cfg = suno_prompt.producer_api_config(API, manual=True)
        self.assertIsInstance(cfg, W.WebApiConfig)
        self.assertIs(cfg.fallback, API)
        self.assertEqual(cfg.session.login_wait, W.LOGIN_WAIT_MANUAL)
        suno_prompt.close_producer(cfg)                      # chưa mở trình duyệt: an toàn

    def test_engine_api_override(self):
        with patch.dict(os.environ, {"MM_BLOCK_CHATGPT_WEB": "0",
                                     "MM_SUNO_PROMPT_ENGINE": "api"}):
            self.assertIs(suno_prompt.producer_api_config(API), API)

    def test_close_producer_closes_web_only(self):
        sess = FakeSession()
        suno_prompt.close_producer(W.WebApiConfig(session=sess))
        self.assertTrue(sess.closed)
        suno_prompt.close_producer(API)                      # không lỗi


class SliderOverrideTests(unittest.TestCase):
    def test_sliders_supplied_flag(self):
        self.assertFalse(suno_service.resolve_batch_config({})["sliders_supplied"])
        cfg = suno_service.resolve_batch_config({"weirdness": 33, "style_influence": 80})
        self.assertTrue(cfg["sliders_supplied"])
        self.assertEqual((cfg["weirdness"], cfg["style_influence"]), (33, 80))

    def test_start_body_accepts_and_validates_sliders(self):
        from pydantic import ValidationError
        from backend.routers.suno import StartBody
        self.assertEqual(StartBody(weirdness=28).overrides(), {"weirdness": 28})
        with self.assertRaises(ValidationError):
            StartBody(style_influence=150)


if __name__ == "__main__":
    unittest.main()
