import unittest

from intent.router import is_echo_or_status, route


class TestRouter(unittest.TestCase):
    def test_explicit_open_rule(self):
        r = route("open Safari")
        self.assertEqual(r.mode, "rule")

    def test_polite_open_rule(self):
        r = route("can you open Safari")
        self.assertEqual(r.mode, "rule")

    def test_question_goes_to_agent(self):
        r = route("what is the capital of France?")
        self.assertEqual(r.mode, "agent")
        self.assertEqual(r.reason, "question_or_conversation")

    def test_screen_vision_fast_path(self):
        r = route("Can you read what's written on the screen?")
        self.assertEqual(r.mode, "rule")
        self.assertEqual(r.reason, "screen_vision_fast_path")

    def test_vague_video_agent(self):
        r = route("open that video with the girl falling at the beach")
        self.assertEqual(r.mode, "agent")

    def test_vague_song_agent(self):
        r = route("play that song that goes boom boom pow")
        self.assertEqual(r.mode, "agent")

    def test_short_unknown(self):
        r = route("hello")
        self.assertIn(r.mode, ("unknown", "agent"))

    def test_echo_status_ignored(self):
        self.assertTrue(is_echo_or_status("Failed to open Safari for me."))
        r = route("Failed to open YouTube.")
        self.assertEqual(r.mode, "unknown")
        self.assertEqual(r.reason, "echo_or_status")


if __name__ == "__main__":
    unittest.main()
