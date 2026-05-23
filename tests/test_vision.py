import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from vision import ollama_vision


class TestOllamaVision(unittest.TestCase):
    def test_answer_screen_cleans_temp_frames(self):
        created = []
        original_tempdir = tempfile.TemporaryDirectory

        class TrackingTempDir:
            def __init__(self, *args, **kwargs):
                self._inner = original_tempdir(*args, **kwargs)
                created.append(self._inner.name)

            def __enter__(self):
                return self._inner.__enter__()

            def __exit__(self, exc_type, exc, tb):
                return self._inner.__exit__(exc_type, exc, tb)

        def fake_capture(tmp_dir: Path):
            frame = tmp_dir / "frame.jpg"
            frame.write_bytes(b"image")
            return [frame]

        with patch("vision.ollama_vision.tempfile.TemporaryDirectory", TrackingTempDir):
            with patch("vision.ollama_vision._capture_screen_burst", side_effect=fake_capture):
                with patch("vision.ollama_vision._ask_ollama", return_value="Visible text."):
                    self.assertEqual(
                        ollama_vision.answer_screen("Read the screen"),
                        "Visible text.",
                    )

        self.assertTrue(created)
        self.assertFalse(Path(created[0]).exists())


if __name__ == "__main__":
    unittest.main()
