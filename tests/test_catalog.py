import unittest

from actions.catalog import action_names, canonical_action, mcp_actions, planner_actions


class TestActionCatalog(unittest.TestCase):
    def test_catalog_exposes_safe_actions(self):
        names = action_names()
        self.assertIn("screen_vision", names)
        self.assertIn("open_app", names)
        self.assertIn("read_clipboard", names)
        self.assertNotIn("delete_file", names)
        self.assertNotIn("shutdown", names)

    def test_aliases(self):
        self.assertEqual(canonical_action("read_screen"), "screen_vision")
        self.assertEqual(canonical_action("search_web"), "web_search")

    def test_planner_and_mcp_visibility(self):
        planner = action_names(planner_actions())
        mcp = action_names(mcp_actions())
        self.assertIn("ask_user", planner)
        self.assertNotIn("ask_user", mcp)
        self.assertNotIn("say", planner)


if __name__ == "__main__":
    unittest.main()
