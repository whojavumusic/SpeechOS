import unittest

from agent.planner import (
    _extract_json,
    _looks_like_non_action_question,
    parse_plan_response,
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


if __name__ == "__main__":
    unittest.main()
