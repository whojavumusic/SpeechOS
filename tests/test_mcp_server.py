import unittest
from unittest.mock import patch

from mcp.server import _handle_jsonrpc, _handle_legacy


class TestMCPServer(unittest.TestCase):
    def test_legacy_action_request(self):
        with patch("mcp.server.execute_command", return_value=True):
            resp = _handle_legacy({"action": "open_app", "target": "Safari"})
        self.assertTrue(resp["ok"])
        self.assertEqual(resp["intent"]["action"], "open_app")
        self.assertTrue(resp["intent"]["suppress_tts"])

    def test_tools_list_contains_catalog_actions(self):
        resp = _handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        tools = resp["result"]["tools"]
        names = {tool["name"] for tool in tools}
        self.assertIn("screen_vision", names)
        self.assertNotIn("ask_user", names)

    def test_tools_call_executes_catalog_action(self):
        req = {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "read_screen", "arguments": {"question": "Read"}},
        }
        with patch("mcp.server.execute_command", return_value=True) as execute:
            resp = _handle_jsonrpc(req)
        self.assertFalse(resp["result"]["isError"])
        self.assertEqual(execute.call_args.args[0]["action"], "screen_vision")


if __name__ == "__main__":
    unittest.main()
