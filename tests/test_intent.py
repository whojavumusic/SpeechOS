import unittest

from intent.rules import parse_intent, resolve_app_name


class TestIntent(unittest.TestCase):
    def test_open_app(self):
        intent = parse_intent("open Safari")
        self.assertEqual(intent["action"], "open_app")
        self.assertEqual(intent["target"], "Safari")

    def test_open_alias(self):
        intent = parse_intent("open chrome")
        self.assertEqual(intent["action"], "open_app")
        self.assertEqual(intent["target"], "Google Chrome")

    def test_close_app(self):
        intent = parse_intent("close Notes")
        self.assertEqual(intent["action"], "close_app")

    def test_web_search(self):
        intent = parse_intent("search for weather today")
        self.assertEqual(intent["action"], "web_search")
        self.assertIn("weather", intent["target"])

    def test_run_shell(self):
        intent = parse_intent("run pwd")
        self.assertEqual(intent["action"], "run_shell")

    def test_unknown(self):
        intent = parse_intent("hello world")
        self.assertEqual(intent["action"], "unknown")

    def test_screen_vision(self):
        intent = parse_intent("Can you read what's written on the screen?")
        self.assertEqual(intent["action"], "screen_vision")
        intent = parse_intent("Can you see this?")
        self.assertEqual(intent["action"], "screen_vision")

    def test_safe_desktop_action(self):
        intent = parse_intent("read clipboard")
        self.assertEqual(intent["action"], "read_clipboard")

    def test_resolve_alias(self):
        self.assertEqual(resolve_app_name("chrome"), "Google Chrome")


if __name__ == "__main__":
    unittest.main()
