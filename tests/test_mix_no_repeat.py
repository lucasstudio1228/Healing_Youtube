"""Mix KHÔNG lặp bài (2026-12-09): generate_playlist(unique=True) dùng mỗi bài
tối đa 1 lần — đủ target thì dừng, thiếu bài thì mix ngắn hơn chứ không lặp.
Mix của tool (core_bridge.run_mix_job) luôn gọi unique=True."""
from pathlib import Path
import random
import sys
import unittest

sys.path.insert(0, str(Path(__file__).parent.parent))

from audio_loader import Track  # noqa: E402
from playlist_generator import generate_playlist  # noqa: E402


def _tracks(n, dur=150.0):
    return [Track(path=f"t{i}.wav", name=f"t{i}", duration_seconds=dur,
                  sample_rate=48000, channels=2, format="WAV", is_lossy=False,
                  subtype="PCM_24") for i in range(n)]


class NoRepeatPlaylistTest(unittest.TestCase):
    def test_enough_tracks_stops_at_target_without_repeat(self):
        tr = _tracks(30)
        pl = generate_playlist(tr, 45 * 60, 5, rng=random.Random(1), unique=True)
        paths = [t.path for t in pl]
        self.assertEqual(len(paths), len(set(paths)))
        self.assertGreaterEqual(sum(145 for _ in pl), 45 * 60)
        self.assertLess(len(pl), 30)

    def test_too_few_tracks_gives_shorter_mix_not_repeats(self):
        tr = _tracks(8)
        pl = generate_playlist(tr, 45 * 60, 5, rng=random.Random(2), unique=True)
        self.assertEqual(sorted(t.path for t in pl), sorted(t.path for t in tr))

    def test_grouped_siblings_unique_and_apart(self):
        tr = _tracks(10)
        groups = {t.path: f"req{i // 2}" for i, t in enumerate(tr)}
        for seed in range(20):
            pl = generate_playlist(tr, 120 * 60, 5, rng=random.Random(seed),
                                   groups=groups, unique=True)
            paths = [t.path for t in pl]
            self.assertEqual(len(paths), 10)
            self.assertEqual(len(set(paths)), 10)
            for a, b in zip(pl, pl[1:]):
                self.assertNotEqual(groups[a.path], groups[b.path])

    def test_legacy_default_still_loops(self):
        pl = generate_playlist(_tracks(4), 3600, 5, rng=random.Random(3))
        self.assertGreater(len(pl), 4)

    def test_tool_mix_uses_unique(self):
        src = (Path(__file__).parent.parent / "backend" / "core_bridge.py").read_text(
            encoding="utf-8")
        self.assertIn("unique=True", src)


if __name__ == "__main__":
    unittest.main()
