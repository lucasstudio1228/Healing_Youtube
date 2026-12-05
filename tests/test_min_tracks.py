"""2026-12-02: bỏ luật bắt buộc 15 bài — Mix chạy được với bất kỳ số track ≥1.

Chỉ kiểm tra hằng số + bộ xếp playlist với library nhỏ (không đụng DB/backend thật).
"""
import random
import unittest

import audio_loader
import main as cli_main
import playlist_generator
from audio_loader import Track
from backend.routers import mixes


def _tracks(n: int, dur: float = 200.0) -> list[Track]:
    return [Track(path=f"t{i}.wav", name=f"t{i}", duration_seconds=dur,
                  sample_rate=48000, channels=2, format="WAV", is_lossy=False,
                  subtype="PCM_24") for i in range(n)]


class MinTracksRuleRemoved(unittest.TestCase):
    def test_minimum_is_one_everywhere(self):
        self.assertEqual(audio_loader.MIN_TRACKS, 1)
        self.assertEqual(cli_main.MIN_TRACKS, 1)
        self.assertEqual(mixes.MIN_TRACKS, 1)

    def test_empty_library_still_rejected(self):
        with self.assertRaises(ValueError):
            audio_loader.load_library([])

    def test_small_libraries_fill_target_duration(self):
        target = 30 * 60
        for n in (1, 2, 3, 5, 14):
            with self.subTest(n=n):
                pl = playlist_generator.generate_playlist(
                    _tracks(n), target_seconds=target, crossfade_sec=5,
                    rng=random.Random(n))
                self.assertTrue(pl)
                total = sum(t.duration_seconds - 5 for t in pl)
                self.assertGreaterEqual(total, target)
                if n >= 2:   # không phát 1 bài 2 lần liền nhau khi có lựa chọn khác
                    self.assertTrue(all(a.path != b.path for a, b in zip(pl, pl[1:])))


if __name__ == "__main__":
    unittest.main()
