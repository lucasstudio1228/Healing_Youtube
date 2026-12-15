"""Premaster tự động trước Mix (2026-12-15): notch đỉnh AI, khớp tone theo project,
dynamic EQ, de-clip, limiter true-peak, tham chiếu tone lưu cho vá mix; De-Hum,
De-Click, dither TPDF, true-peak 8×, đối chiếu ffmpeg ebur128 (từ bài XONE).

Âm thanh tổng hợp trong thư mục tạm; ffmpeg thật (bỏ qua nếu thiếu); cấu hình
master trỏ sang file tạm — không đụng data/ thật, không backend/mạng.
"""
from pathlib import Path
import json
import shutil
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).parent.parent))
from backend import loudness_balance as lb  # noqa: E402
from backend import mastering_service as ms  # noqa: E402
from backend import premaster as pm  # noqa: E402

SR = 48000
HAS_FFMPEG = shutil.which("ffmpeg") is not None


def _music(sec: float = 12, seed: int = 0, bright: float = 1.0,
           tones: tuple = (), clip: bool = False) -> np.ndarray:
    """Nhiễu hồng (giống phổ nhạc) + vài sin hẹp. bright>1 → dải cao to hơn."""
    rng = np.random.default_rng(seed)
    n = int(sec * SR)
    spec = np.fft.rfft(rng.standard_normal(n))
    f = np.fft.rfftfreq(n, 1 / SR)
    shape = 1 / np.sqrt(np.maximum(f, 20))
    shape *= np.where(f > 2500, bright, 1.0)
    x = np.fft.irfft(spec * shape, n)
    x = 0.1 * x / np.std(x)
    t = np.arange(n) / SR
    for fq, amp in tones:
        x += amp * np.sin(2 * np.pi * fq * t)
    if clip:
        x = x * 4.0
        x = np.clip(x, -1.0, 1.0)
    return np.stack([x, x * 0.95], 1).astype(np.float32)


def _tonal(sec: float = 10, seed: int = 9) -> np.ndarray:
    """Hợp âm 3 nốt có hài (đoán trước được như piano/pad) — nhiễu hồng thì
    phần dư LPC quá lớn, click bị chìm, không giống nhạc thật."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(sec * SR)) / SR
    x = sum(0.08 / k * np.sin(2 * np.pi * f0 * k * t + rng.uniform(0, 6))
            for f0 in (220.0, 277.18, 329.63) for k in range(1, 7))
    x = x + 0.003 * rng.standard_normal(len(t))
    return np.stack([x, 0.95 * x], 1).astype(np.float32)


def _prom_at(audio: np.ndarray, freq: float) -> float:
    st = pm.analyze(audio, SR)
    hit = [p for p in st["peaks"] if abs(p[0] - freq) <= 2]
    return hit[0][1] if hit else 0.0


class PremasterUnitTests(unittest.TestCase):
    def test_ai_grid_peak_notched_but_musical_peak_kept(self):
        # 4000 Hz = bội số 200 Hz (dấu vết deconvolution); 4130 Hz lệch lưới, chỉ 1 bài.
        x = _music(tones=((4000.0, 0.004), (4130.0, 0.004)))
        st = pm.analyze(x, SR)
        plan = pm.plan(st, {}, [])
        freqs = [n["freq_hz"] for n in plan["notches"]]
        self.assertTrue(any(abs(f - 4000) <= 2 for f in freqs), freqs)
        self.assertFalse(any(abs(f - 4130) <= 2 for f in freqs), freqs)
        y, rep = pm.process(x, SR, st, plan)
        self.assertEqual(y.shape, x.shape)
        self.assertGreaterEqual(rep["notches"], 1)
        self.assertLess(_prom_at(y, 4000), _prom_at(x, 4000) - 5)
        self.assertGreater(_prom_at(y, 4130), _prom_at(x, 4130) - 2)

    def test_peak_shared_by_other_tracks_is_artifact(self):
        a = pm.analyze(_music(seed=1, tones=((5310.0, 0.004),)), SR)
        peers = [pm.public(pm.analyze(_music(seed=s, tones=((5310.0, 0.004),)), SR))
                 for s in (2, 3)]
        self.assertTrue(any(abs(n["freq_hz"] - 5310) <= 2
                            for n in pm.plan(a, {}, peers)["notches"]))
        self.assertFalse(any(abs(n["freq_hz"] - 5310) <= 2
                             for n in pm.plan(a, {}, peers[:1])["notches"]))

    def test_tone_match_pulls_bright_track_toward_project(self):
        tracks = [_music(seed=s) for s in range(3)] + [_music(seed=9, bright=3.0)]
        stats = [pm.analyze(t, SR) for t in tracks]
        ref = pm.project_reference([pm.public(s) for s in stats])
        bright = stats[-1]
        plan = pm.plan(bright, ref, [pm.public(s) for s in stats[:-1]])
        centers = np.array(bright["centers"])
        tone = np.array(plan["tone_db"])
        self.assertLess(tone[(centers > 4000) & (centers < 12000)].mean(), -1.5)
        self.assertGreaterEqual(tone.min(), -4.0 - 1e-6)          # cắt tối đa 4 dB
        y, _ = pm.process(tracks[-1], SR, bright, plan)
        dev = lambda s: np.abs(np.array(s["profile"]) - np.array(ref["profile"]))[
            (centers >= 60) & (centers <= 14000)].mean()
        self.assertLess(dev(pm.analyze(y, SR)), dev(bright) - 0.5)

    def test_clean_track_passes_nearly_unchanged(self):
        x = _music(seed=4)
        st = pm.analyze(x, SR)
        plan = pm.plan(st, pm.project_reference([pm.public(st)]), [])
        self.assertFalse(plan["declip"])
        self.assertFalse(plan["muffled"])
        y, _ = pm.process(x, SR, st, plan)
        band = slice(SR, -SR)
        err = np.sum((y[band] - x[band]) ** 2) / np.sum(x[band] ** 2)
        self.assertLess(10 * np.log10(err), -15)                 # thay đổi rất nhỏ

    def test_muffled_track_flagged_and_not_boosted(self):
        x = _music(seed=5)
        spec = np.fft.rfft(x, axis=0)                 # bài «đục»: hết nội dung trên 4.5 kHz
        spec[np.fft.rfftfreq(len(x), 1 / SR) > 4500] *= 1e-5
        x = np.fft.irfft(spec, len(x), axis=0).astype(np.float32)
        stats = [pm.analyze(_music(seed=s), SR) for s in range(3)] + [pm.analyze(x, SR)]
        ref = pm.project_reference([pm.public(s) for s in stats])
        plan = pm.plan(stats[-1], ref, [])
        self.assertTrue(plan["muffled"])
        centers = np.array(stats[-1]["centers"])
        self.assertLessEqual(max(np.array(plan["tone_db"])[centers > 6000]), 0.0)

    def test_true_peak_limiter_catches_intersample_peaks(self):
        t = np.arange(SR * 2) / SR
        x = np.sin(2 * np.pi * (SR / 4) * t + np.pi / 4).astype(np.float32) * 0.95
        x = np.stack([x, x], 1)
        self.assertGreater(lb.true_peak_db(x), 20 * np.log10(np.abs(x).max()) + 2)
        y, red = lb.limit(x, SR, -1.0)
        self.assertGreater(red, 0)
        self.assertLessEqual(lb.true_peak_db(y), -1.0 + 0.05)


class XoneItemsTests(unittest.TestCase):
    """2026-12-15 bổ sung từ bài XONE: De-Hum, De-Click, dither TPDF, TP 8×."""

    def test_dehum_notches_mains_series_but_keeps_note(self):
        # 50/100/150 Hz đứng yên = ù điện; 349.23 Hz (F4 ngân suốt bài) = nhạc.
        x = _music(sec=40, seed=5, tones=((50.0, 0.02), (100.0, 0.01), (150.0, 0.006),
                                          (349.23, 0.02)))
        st = pm.analyze(x, SR)
        self.assertIsNotNone(st["hum"])
        self.assertEqual(st["hum"]["base"], 50.0)
        ks = [ln[0] for ln in st["hum"]["lines"]]
        self.assertEqual(ks[:3], [1, 2, 3])
        hum = [n for n in pm.plan(st, {}, [])["notches"] if n["why"] == "hum"]
        freqs = [n["freq_hz"] for n in hum]
        self.assertTrue(all(abs(f - 349.23) > 1 for f in freqs), freqs)
        y, rep = pm.process(x, SR, st, pm.plan(st, {}, []))
        self.assertEqual(len(rep["hum_freqs"]), len(hum))

        def level(sig, f):
            spec = np.abs(np.fft.rfft(sig[:, 0] * np.hanning(len(sig))))
            fr = np.fft.rfftfreq(len(sig), 1 / SR)
            return 20 * np.log10(spec[np.argmin(np.abs(fr - f))])
        self.assertLess(level(y, 50.0), level(x, 50.0) - 10)
        self.assertGreater(level(y, 349.23), level(x, 349.23) - 1)

    def test_no_hum_on_clean_or_short_audio(self):
        self.assertIsNone(pm.analyze(_music(sec=40, seed=6), SR)["hum"])
        self.assertIsNone(pm.analyze(_music(sec=12, seed=6, tones=((50.0, 0.02),)), SR)["hum"])

    def test_isolated_high_harmonic_is_music_not_hum(self):
        # 50 Hz + 350 Hz (7×50) mà KHÔNG có 100–300 → 350 là nốt nhạc, giữ.
        x = _music(sec=40, seed=8, tones=((50.0, 0.02), (350.0, 0.02)))
        st = pm.analyze(x, SR)
        self.assertEqual([ln[0] for ln in st["hum"]["lines"]], [1])

    def test_declick_repairs_clicks_and_leaves_clean_audio_bit_exact(self):
        clean = _tonal()
        y, rep = pm.declick(clean, SR)
        self.assertEqual(rep["clicks"], 0)
        self.assertTrue(np.array_equal(y, clean))
        rng = np.random.default_rng(3)
        x = clean.copy()
        pos = np.linspace(SR, 9 * SR, 10).astype(int)
        for p_ in pos:
            n = 30
            x[p_:p_ + n] += (0.3 * rng.uniform(0.5, 1, n) *
                             np.sign(rng.standard_normal(n)))[:, None].astype(np.float32)
        y, rep = pm.declick(x, SR)
        self.assertGreaterEqual(rep["clicks"], 8)
        err_in = err_out = 0.0
        for p_ in pos:
            w = slice(p_ - 10, p_ + 60)
            err_in += float(((x[w] - clean[w]) ** 2).sum())
            err_out += float(((y[w] - clean[w]) ** 2).sum())
        self.assertLess(10 * np.log10(err_out / err_in), -10)
        changed = np.any(y != x, axis=1).sum()
        self.assertLess(changed, 10 * 200)          # chỉ vá vài ms quanh click

    def test_tpdf_dither_is_one_lsb_and_deterministic(self):
        with tempfile.TemporaryDirectory() as d:
            silent = np.zeros((SR, 2), np.float32)
            a, b = Path(d) / "a.wav", Path(d) / "b.wav"
            ms._write_pcm24_tpdf(a, silent, SR)
            ms._write_pcm24_tpdf(b, silent, SR)
            self.assertEqual(a.read_bytes(), b.read_bytes())
            self.assertEqual(sf.info(str(a)).subtype, "PCM_24")
            y, _ = sf.read(str(a), dtype="int32")
            lsb = y // 256                          # int32 → đơn vị LSB 24-bit
            self.assertLessEqual(int(np.abs(lsb).max()), 1)
            self.assertGreater(float(np.mean(lsb != 0)), 0.2)

    def test_true_peak_8x_at_least_4x(self):
        t = np.arange(SR) / SR
        x = np.sin(2 * np.pi * 11025.0 * t + 0.3).astype(np.float32) * 0.9
        self.assertGreaterEqual(lb.true_peak_db(x, 8), lb.true_peak_db(x, 4) - 0.01)


class _TempCfg(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.d = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        p = mock.patch.object(ms, "CONFIG_FILE", self.d / "master_config.json")
        p.start()
        self.addCleanup(p.stop)

    def song(self, name: str, audio: np.ndarray, gain: float = 1.0) -> str:
        path = self.d / f"{name}.wav"
        sf.write(str(path), audio * gain, SR, subtype="PCM_24")
        return str(path)


@unittest.skipUnless(HAS_FFMPEG, "máy không có ffmpeg")
class PremasterPipelineTests(_TempCfg):
    def test_master_many_premasters_whole_project(self):
        paths = [self.song("a", _music(seed=1, tones=((4000.0, 0.004),)), 0.5),
                 self.song("b", _music(seed=2), 2.0),
                 self.song("c", _music(seed=3, bright=3.0)),
                 self.song("d", _music(seed=4, clip=True))]
        res = ms.master_many(paths, ms.load_config())
        for p in paths:
            r = res[p]
            self.assertEqual(r["status"], "done", r.get("error"))
            self.assertAlmostEqual(r["after"]["lufs"], -16.0, delta=0.3)
            self.assertLessEqual(r["after"]["tp"], -0.95)
            self.assertNotIn("error", r["premaster"] or {})
            self.assertEqual(sf.info(r["path"]).subtype, "PCM_24")
            ver = r["after"]["verify"]          # đối chiếu độc lập ffmpeg ebur128
            self.assertTrue(ver["ok"], ver)
            self.assertLessEqual(ver["dev_lu"], 0.15)
            json.dumps(r)
        self.assertGreaterEqual(res[paths[0]]["premaster"]["notches"], 1)
        self.assertTrue(res[paths[3]]["premaster"]["declip"])
        self.assertGreater(res[paths[2]]["premaster"]["tone_max_db"], 1.0)
        ref_file = self.d / "mastered" / pm.TONE_REF_NAME
        ref = json.loads(ref_file.read_text("utf-8"))
        self.assertEqual(sorted(ref["basis"]), ["a.wav", "b.wav", "c.wav", "d.wav"])
        self.assertIn("premaster:", (self.d / "mastered" / ms.LOG_NAME).read_text("utf-8"))
        # Chạy lại → bộ đệm; thêm 1 bài (vá mix) → giữ NGUYÊN tham chiếu cũ.
        again = ms.master_many(paths, ms.load_config())
        self.assertEqual({r["status"] for r in again.values()}, {"cached"})
        new = self.song("e", _music(seed=7))
        out = ms.master_many(paths[:3] + [new], ms.load_config())
        self.assertEqual(out[new]["status"], "done")
        ref2 = json.loads(ref_file.read_text("utf-8"))
        self.assertEqual(ref2["reference"], ref["reference"])
        self.assertIn("e.wav", ref2["tracks"])

    def test_premaster_disabled_uses_classic_chain(self):
        (self.d / "master_config.json").write_text(
            json.dumps({"premaster": {"enabled": False}}), encoding="utf-8")
        src = self.song("x", _music(seed=1), 0.3)
        res = ms.master_file(Path(src))
        self.assertEqual(res["status"], "done", res.get("error"))
        self.assertIsNone(res["premaster"])
        self.assertFalse((self.d / "mastered" / pm.TONE_REF_NAME).exists())


if __name__ == "__main__":
    unittest.main()
