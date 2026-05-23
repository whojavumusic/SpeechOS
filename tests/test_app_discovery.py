import unittest

from executors import app_discovery


class TestAppDiscovery(unittest.TestCase):
    def setUp(self):
        # Inject a fake index
        app_discovery._INDEX = [
            {
                "path": "/Applications/Ableton Live 12 Suite.app",
                "bundle_name": "Ableton Live 12 Suite",
                "display_names": ["Ableton Live 12 Suite", "Ableton Live", "Live"],
            },
            {
                "path": "/Applications/OtherApp.app",
                "bundle_name": "OtherApp",
                "display_names": ["OtherApp"],
            },
        ]

    def tearDown(self):
        app_discovery._INDEX = None

    def test_resolve_ableton(self):
        res = app_discovery.resolve_app("Ableton Live")
        self.assertIsNotNone(res)
        self.assertIn("Ableton", res["display_name"])
        self.assertTrue(res["path"].endswith("Ableton Live 12 Suite.app"))

    def test_resolve_short(self):
        res = app_discovery.resolve_app("Ableton")
        self.assertIsNotNone(res)
        self.assertIn("Ableton", res["display_name"])


if __name__ == "__main__":
    unittest.main()
