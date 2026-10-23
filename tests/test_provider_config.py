import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "host"))
import userconfig


class ProviderConfigTests(unittest.TestCase):
    def test_plugin_keys_ids_and_nested_preferences_are_opaque(self):
        plugins = {
            "file-search": {"max_files": 12, "include_hidden": True},
            "clipboard-history": {"excluded_patterns": ["secret"]},
            "node-extensions": {"preferences": {"my_command": {"api_key": "value"}}},
        }
        raw = {"general": {"window_mode": "compact"}, "plugins": plugins}
        result = userconfig.camelize(raw)
        self.assertEqual(result["plugins"], plugins)
        self.assertEqual(result["general"], {"windowMode": "compact"})
        self.assertEqual(raw["general"], {"window_mode": "compact"})

    def test_real_yaml_loader_preserves_plugin_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.yaml"
            path.write_text(
                "general:\n  ui_zoom: 1.2\nplugins:\n  file-search:\n"
                "    max_files: 2\n    include_hidden: true\n"
            )
            loaded = userconfig.load(path, {})
        self.assertEqual(loaded["general"]["uiZoom"], 1.2)
        self.assertEqual(loaded["plugins"]["file-search"]["max_files"], 2)
        self.assertTrue(loaded["plugins"]["file-search"]["include_hidden"])


if __name__ == "__main__":
    unittest.main()
