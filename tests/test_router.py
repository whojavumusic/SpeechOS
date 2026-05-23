import unittest

from intent.router import (
    PrefixTrie,
    is_echo_or_status,
    route,
    _RULE_PREFIXES_TRIE,
    _has_rule_prefix,
)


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

    def test_volume_with_number_rule(self):
        """Test that volume commands with numbers are routed to rules."""
        r = route("volume 50")
        self.assertEqual(r.mode, "rule")
        r = route("set volume to 80")
        self.assertEqual(r.mode, "rule")

    def test_screenshot_exact_match(self):
        """Test that screenshot commands are recognized."""
        r = route("screenshot")
        self.assertEqual(r.mode, "rule")
        r = route("take screenshot")
        self.assertEqual(r.mode, "rule")
        r = route("take a screenshot")
        self.assertEqual(r.mode, "rule")


class TestPrefixTrie(unittest.TestCase):
    """Tests for the PrefixTrie data structure."""

    def test_simple_prefix(self):
        trie = PrefixTrie(("open ", "close "))
        self.assertTrue(trie.has_prefix("open Safari"))
        self.assertTrue(trie.has_prefix("close app"))
        self.assertFalse(trie.has_prefix("search for"))

    def test_exact_match(self):
        trie = PrefixTrie(("test",))
        trie.add_exact_match("screenshot")
        self.assertTrue(trie.has_prefix("screenshot"))
        self.assertTrue(trie.has_prefix("test something"))

    def test_nested_prefixes(self):
        """Test that shorter prefixes match before longer ones."""
        trie = PrefixTrie(("search ", "search for "))
        self.assertTrue(trie.has_prefix("search weather"))
        self.assertTrue(trie.has_prefix("search for files"))

    def test_empty_text(self):
        trie = PrefixTrie(("open ",))
        self.assertFalse(trie.has_prefix(""))

    def test_partial_match_not_at_boundary(self):
        """Test that partial matches only count if at prefix boundary."""
        trie = PrefixTrie(("open ",))
        # "op" is not a complete prefix
        self.assertFalse(trie.has_prefix("op"))
        # "open " is a complete prefix
        self.assertTrue(trie.has_prefix("open "))

    def test_has_rule_prefix_with_trie(self):
        """Test that _has_rule_prefix uses the trie correctly."""
        # Common commands should match
        self.assertTrue(_has_rule_prefix("open safari"))
        self.assertTrue(_has_rule_prefix("close notes"))
        self.assertTrue(_has_rule_prefix("search for weather"))

        # Volume with number should match
        self.assertTrue(_has_rule_prefix("volume 50"))
        self.assertTrue(_has_rule_prefix("set volume to 80"))

        # Unknown commands should not match
        self.assertFalse(_has_rule_prefix("hello world"))
        self.assertFalse(_has_rule_prefix("play that song"))


if __name__ == "__main__":
    unittest.main()
