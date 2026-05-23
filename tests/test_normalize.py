import unittest

from intent.normalize import normalize_open_target


class TestNormalize(unittest.TestCase):
    def test_safari_for_me(self):
        self.assertEqual(normalize_open_target("Safari for me."), "Safari")

    def test_youtube(self):
        self.assertEqual(normalize_open_target("YouTube"), "YouTube")

    def test_chrome_please(self):
        self.assertEqual(normalize_open_target("chrome please"), "Google Chrome")

    def test_trailing_punct(self):
        self.assertEqual(normalize_open_target("Notes."), "Notes")

    def test_multi_word_app(self):
        self.assertEqual(normalize_open_target("Ableton Live"), "Ableton Live")


if __name__ == "__main__":
    unittest.main()
