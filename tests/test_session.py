import unittest

from audio.session import (
    is_sleep_phrase,
    is_wake_in_transcript,
    normalize_text,
    strip_wake_prefix,
    JarvisSession,
    SessionState,
)


class TestSession(unittest.TestCase):
    def test_strip_wake_prefix(self):
        self.assertEqual(strip_wake_prefix("Jarvis open Safari"), "open Safari")
        self.assertEqual(strip_wake_prefix("jarvis, close notes"), "close notes")

    def test_sleep_phrase(self):
        self.assertTrue(is_sleep_phrase("bye jarvis"))
        self.assertTrue(is_sleep_phrase("Goodbye Jarvis"))
        self.assertFalse(is_sleep_phrase("open safari"))

    def test_wake_in_transcript(self):
        self.assertTrue(is_wake_in_transcript("hey jarvis"))
        self.assertTrue(is_wake_in_transcript("jarvis"))

    def test_normalize(self):
        self.assertEqual(normalize_text("  Bye, Jarvis! "), "bye jarvis")

    def test_session_timeout(self):
        s = JarvisSession()
        s.activate()
        self.assertEqual(s.state, SessionState.ACTIVE)
        s.deactivate()
        self.assertEqual(s.state, SessionState.SLEEPING)


if __name__ == "__main__":
    unittest.main()
