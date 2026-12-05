"""Resume the official Suno WAV export without re-rendering or calling Create."""
import io
import json
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

from backend.video import suno_service
from backend.video.suno_driver import (
    SunoDownloadLimit, SunoDriver, SunoError, SunoUIChanged, _SunoExportMissing,
    _write_download_file,
)


SOURCE = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
EXPORTED = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
REEXPORTED = "cccccccc-cccc-cccc-cccc-cccccccccccc"


class WavResumeTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.dest = Path(directory.name) / "track.wav"
        self.journal = self.dest.parent / "_studio_exports" / f"{SOURCE}.json"
        self.driver = SunoDriver(Mock(), dry_run=False, selectors={"test": []})
        self.open = Mock()
        self.export = Mock(return_value=EXPORTED)
        self.download = Mock(return_value=str(self.dest))
        self.driver._open_song_in_studio = self.open
        self.driver._studio_export_full_song = self.export
        self.driver._download_wav_current = self.download

    def test_download_failure_resumes_from_saved_export_on_new_driver(self):
        self.download.side_effect = TimeoutError("download interrupted")
        with self.assertRaises(TimeoutError):
            self.driver.download_wav(SOURCE, self.dest)
        self.assertEqual(json.loads(self.journal.read_text()),
                         {"source_song_id": SOURCE, "exported_song_id": EXPORTED})
        resumed = SunoDriver(Mock(), dry_run=False, selectors={"test": []})
        with patch.object(resumed, "_open_song_in_studio") as open_studio, \
                patch.object(resumed, "_studio_export_full_song") as export, \
                patch.object(resumed, "_download_wav_current", return_value=str(self.dest)) as download:
            self.assertEqual(resumed.download_wav(SOURCE, self.dest), str(self.dest))
        open_studio.assert_not_called()
        export.assert_not_called()
        download.assert_called_once_with(self.dest, EXPORTED, 180)

    def test_missing_export_is_rebuilt_from_original_only(self):
        self.driver.download_wav(SOURCE, self.dest)
        self.export.return_value = REEXPORTED
        self.download.side_effect = [_SunoExportMissing("gone"), str(self.dest)]
        self.driver.download_wav(SOURCE, self.dest)
        self.assertEqual(self.open.call_count, 2)
        self.assertEqual(self.open.call_args.args, (SOURCE,))
        self.assertEqual(json.loads(self.journal.read_text())["exported_song_id"], REEXPORTED)

    def test_limit_does_not_rerender(self):
        self.driver.download_wav(SOURCE, self.dest)
        self.download.side_effect = SunoDownloadLimit("quota")
        with self.assertRaises(SunoDownloadLimit):
            self.driver.download_wav(SOURCE, self.dest)
        self.open.assert_called_once()
        self.export.assert_called_once()

    def test_dry_run_and_original_song_are_never_downloaded(self):
        self.driver.dry_run = True
        with self.assertRaises(SunoError):
            self.driver.download_wav(SOURCE, self.dest)
        self.open.assert_not_called()
        self.driver.dry_run = False
        self.export.return_value = SOURCE
        with self.assertRaises(SunoUIChanged):
            self.driver.download_wav(SOURCE, self.dest)
        self.download.assert_not_called()
        self.assertFalse(self.journal.exists())

    def test_wrong_song_in_journal_is_ignored(self):
        self.journal.parent.mkdir()
        self.journal.write_text(json.dumps({"source_song_id": REEXPORTED,
                                            "exported_song_id": EXPORTED}))
        self.driver.download_wav(SOURCE, self.dest)
        self.open.assert_called_once()

    def test_failed_atomic_write_preserves_previous_file(self):
        self.dest.write_bytes(b"previous")
        with patch.object(Path, "replace", side_effect=PermissionError("locked")):
            with self.assertRaises(PermissionError):
                _write_download_file(self.dest, b"replacement")
        self.assertEqual(self.dest.read_bytes(), b"previous")
        self.assertEqual(list(self.dest.parent.glob("*.part")), [])

    def test_official_response_saves_complete_wav_once(self):
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav:
            wav.setparams((1, 2, 48000, 0, "NONE", "not compressed"))
            wav.writeframes(b"\x01\x00" * 1000)
        body = buffer.getvalue()
        browser = Mock()
        driver = SunoDriver(browser, dry_run=False, selectors={"test": []})
        good = Mock()
        good.fetch.return_value = SimpleNamespace(status=200, body=lambda: body)
        good.request.url = "https://cdn.example/track.wav?private-shared-query"
        truncated = Mock()
        truncated.fetch.return_value = SimpleNamespace(status=200, body=lambda: body[:-10])

        def click(_button):
            handler = browser.route.call_args.args[1]
            handler(truncated)
            self.assertFalse(self.dest.exists())
            handler(good)
            return True

        driver._real_click = click
        driver._capture_wav_click(Mock(), self.dest, timeout_sec=1)
        self.assertEqual(self.dest.read_bytes(), body)
        good.abort.assert_called_once()
        browser.unroute.assert_called_once()

    def test_batch_with_enough_songs_resumes_without_create_form_or_credit_check(self):
        class ReachedDownload(Exception):
            pass

        batch = SimpleNamespace(staging_dir=str(self.dest.parent))
        browser = MagicMock()
        browser.return_value.__enter__.return_value = browser.return_value
        with patch.object(suno_service, "_SunoBrowser", browser), \
                patch.object(suno_service, "_generated_enough", return_value=True), \
                patch.object(suno_service, "_mark_selection") as select_songs, \
                patch.object(suno_service, "_generate_until_target") as create, \
                patch.object(suno_service, "_download_and_validate",
                             side_effect=ReachedDownload) as download:
            with self.assertRaises(ReachedDownload):
                suno_service._drive_batch(Mock(), batch, {"keep_both_songs": True},
                                          False, Mock(), Mock())
        driver = browser.return_value.open.return_value
        driver.open_create_page.assert_not_called()
        driver.read_credits.assert_not_called()
        create.assert_not_called()
        select_songs.assert_called_once()
        download.assert_called_once()


if __name__ == "__main__":
    unittest.main()
