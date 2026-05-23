import unittest
from unittest.mock import patch, MagicMock
import urllib.error

from agent.planner import (
    _extract_json,
    _looks_like_non_action_question,
    parse_plan_response,
    plan,
    PLANNER_TIMEOUT_SEC,
)
from agent.tools import ALLOWED_TOOLS


class TestAgentPlanner(unittest.TestCase):
    def test_extract_json_raw(self):
        data = _extract_json('{"status": "plan", "steps": []}')
        self.assertEqual(data["status"], "plan")

    def test_extract_json_markdown_wrapped(self):
        text = 'Here is the plan:\n{"status": "done", "steps": [], "summary": "ok"}'
        data = _extract_json(text)
        self.assertEqual(data["status"], "done")

    def test_parse_plan_response(self):
        p = parse_plan_response(
            {"status": "clarify", "question": "Which one?", "steps": []}
        )
        self.assertEqual(p["status"], "clarify")
        self.assertEqual(p["question"], "Which one?")

    def test_non_action_question_hint(self):
        self.assertTrue(_looks_like_non_action_question("How many apps do I have?"))
        self.assertFalse(_looks_like_non_action_question("open Safari"))

    def test_agent_cannot_narrate_steps(self):
        self.assertNotIn("say", ALLOWED_TOOLS)

    def test_planner_timeout_default(self):
        """Test that PLANNER_TIMEOUT_SEC has a reasonable default."""
        self.assertGreater(PLANNER_TIMEOUT_SEC, 0)
        self.assertLessEqual(PLANNER_TIMEOUT_SEC, 120)  # Should be reasonable

    def test_planner_timeout_error_handling(self):
        """Test that planner handles timeout errors correctly."""
        with patch("agent.planner._ollama_chat") as mock_chat:
            # Simulate a timeout
            mock_chat.side_effect = TimeoutError("Request timed out")
            
            result = plan("test request", {})
            
            self.assertEqual(result["status"], "error")
            self.assertEqual(result["steps"], [])
            self.assertTrue(result.get("timed_out", False))
            self.assertIn("timeout", result.get("error", "").lower())

    def test_planner_url_error_handling(self):
        """Test that planner handles URL errors correctly."""
        with patch("agent.planner._ollama_chat") as mock_chat:
            # Simulate a network error
            mock_chat.side_effect = urllib.error.URLError("Connection refused")
            
            result = plan("test request", {})
            
            self.assertEqual(result["status"], "error")
            self.assertEqual(result["steps"], [])
            self.assertFalse(result.get("timed_out", False))
            self.assertIn("unavailable", result.get("error", "").lower())

    def test_planner_custom_timeout(self):
        """Test that custom timeout parameter is respected."""
        with patch("agent.planner._ollama_chat") as mock_chat:
            mock_chat.return_value = '{"status": "done", "steps": [], "summary": "ok"}'
            
            plan("test request", {}, timeout=15)
            
            # Verify _ollama_chat was called with the custom timeout
            mock_chat.assert_called_once()
            call_kwargs = mock_chat.call_args[1]
            self.assertEqual(call_kwargs["timeout"], 15)

    def test_parse_plan_response_with_timeout_flag(self):
        """Test that parse_plan_response handles timeout flag correctly."""
        data = {
            "status": "error",
            "steps": [],
            "summary": "",
            "question": "",
            "error": "timeout",
            "timed_out": True,
        }
        parsed = parse_plan_response(data)
        self.assertEqual(parsed["status"], "error")
        # Note: parse_plan_response normalizes, so timed_out is not in normalized output
        # but the raw data should still have it for loop.py to check


if __name__ == "__main__":
    unittest.main()
