"""Native UI acceptance tests; separate process avoids QCore/QGui conflicts.

Run .venv/bin/python tests/features-ui.py. Reuses the existing isolated Qt harness;
never writes the live desktop clipboard, config, or socket.
"""

import importlib.util
import json
import os
import shutil
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
NUMBER_SOURCE = (
    Path(os.environ.get("X_CAST_VICINAE_SOURCE", "/nonexistent-vicinae-source"))
    / "extensions/number-converter"
)
spec = importlib.util.spec_from_file_location(
    "qml_harness", ROOT / "tests" / "qml-integration.py"
)
harness = importlib.util.module_from_spec(spec)
spec.loader.exec_module(harness)


class FeatureUi(harness.LauncherIntegration):
    def setUp(self):
        super().setUp()
        # HUD notices are routed through execDetached; keep tests off the desktop.
        original = harness.qsshim.subprocess.Popen

        def spawn(command, *args, **kwargs):
            if command[0] == "notify-send":
                return None
            return original(command, *args, **kwargs)

        detached = patch.object(harness.qsshim.subprocess, "Popen", side_effect=spawn)
        detached.start()
        self.addCleanup(detached.stop)

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        extension = Path(harness.ISOLATED.name) / "extension"
        extension.mkdir()
        (extension / "src").mkdir()
        (extension / "package.json").write_text(
            json.dumps(
                {
                    "name": "acceptance",
                    "commands": [{"name": "main", "title": "Acceptance Extension"}],
                }
            )
        )
        (extension / "src/main.tsx").write_text("""
import {useState} from "react";
import {List, ActionPanel, Action} from "@raycast/api";
export default function Command() {
  const [count, setCount] = useState<number>(0);
  const [query, setQuery] = useState("");
  return <List searchText={query} onSearchTextChange={setQuery}
    searchBarPlaceholder="Native Test" navigationTitle="Native Extension"><List.Item title={`Native Count ${count}`} actions={<ActionPanel>
    <Action title="Increment" onAction={() => setCount(count + 1)} />
    <Action.CopyToClipboard title="Copy" content={`value ${count}`} />
    <Action title="Clear Search" onAction={() => setQuery("")} />
  </ActionPanel>} /></List>;
}
""")
        cls.user._config = {
            "plugins": {
                "quicklinks": {
                    "entries": [
                        {
                            "id": "acceptance",
                            "name": "Acceptance Quicklink",
                            "url": "https://example.com/?q={query}",
                        }
                    ]
                },
                "snippets": {
                    "entries": [
                        {
                            "id": "acceptance",
                            "name": "Acceptance Snippet",
                            "text": 'Hello {argument name="Who" default="World"}',
                        }
                    ]
                },
                "node-extensions": {"enabled": True, "directories": [str(extension)]},
            },
        }
        if NUMBER_SOURCE.is_dir():
            cls.user._config["plugins"]["node-extensions"]["directories"].append(
                str(NUMBER_SOURCE)
            )
        for name in ("quicklinks", "snippets", "node_extensions"):
            cls.plugins.load(ROOT / "host" / "plugins" / (name + ".py"))
        cls.js(
            "backend.providerRegistry.order = []; backend.providerRegistry.providers = {}; backend.registerProviders(); backend.rebuildCandidates()"
        )

    def test_quicklink_argument_pill_and_copy_action(self):
        self.js('launcher.open(JSON.stringify({query:"Acceptance Quicklink"}))')
        self.assertEqual(self.js("window.selectedRow.title"), "Acceptance Quicklink")
        self.assertEqual(self.js("window.selectedRow.itemId"), "quicklinks:acceptance")
        self.assertTrue(self.root.property("opened"))
        self.assertEqual(self.js("window.argSpecs[0].placeholder"), "query")
        with patch.object(self.plugins, "copy") as copy:
            self.js('window.argValues = ["hello & world"]; window.performNth(1)')
            copy.assert_called_once_with("https://example.com/?q=hello%20%26%20world")
        self.assertFalse(self.root.property("opened"))

    @unittest.skipUnless(
        shutil.which("node") and (ROOT / "extensions/node_modules/react").exists(),
        "Install optional extension dependencies",
    )
    def test_real_tsx_native_view_survives_empty_query_and_executes_actions(self):
        provider = self.plugins._providers["node-extensions"]
        self.addCleanup(provider.stop)
        for _ in range(400):
            self.js("backend.rebuildCandidates()")
            self.js('launcher.open(JSON.stringify({query:"Acceptance Extension"}))')
            if self.js(
                'window.selectedRow && window.selectedRow.title === "Acceptance Extension"'
            ):
                break
            harness.QTest.qWait(10)
        self.assertEqual(self.js("window.selectedRow.title"), "Acceptance Extension")
        self.js('window.performNth(0); window.setQuery("")')
        for _ in range(800):
            if provider.rows:
                break
            harness.QTest.qWait(10)
        self.assertFalse(provider.error, provider.error)
        self.assertTrue(provider.rows)
        self.js("window.rebuild(true); window.select(1)")
        self.assertEqual(self.js("window.selectedRow.title"), "Native Count 0")
        self.assertTrue(self.root.property("opened"))
        self.assertEqual(self.js("window.placeholder"), "Native Test")
        self.assertEqual(
            self.js("window.extensionView.navigationTitle"), "Native Extension"
        )
        self.js("window.performNth(0)")
        for _ in range(800):
            if provider.rows and provider.rows[0]["title"] == "Native Count 1":
                break
            harness.QTest.qWait(10)
        self.assertFalse(provider.error, provider.error)
        self.js("window.rebuild(true); window.select(1)")
        self.assertEqual(self.js("window.selectedRow.title"), "Native Count 1")
        with patch.object(self.plugins, "copy") as copy:
            self.js("window.performNth(1)")
            for _ in range(800):
                if copy.called:
                    break
                harness.QTest.qWait(10)
            copy.assert_called_once_with("value 1")
        previous_render = provider.rows[0]["id"]
        self.js('window.setQuery("255")')
        for _ in range(800):
            if (
                provider.rows[0]["id"] != previous_render
                and provider.view_info().get("searchText") == "255"
            ):
                break
            harness.QTest.qWait(10)
        self.js("window.rebuild(true); window.select(1); window.performNth(2)")
        for _ in range(800):
            if self.js("window.query") == "":
                break
            harness.QTest.qWait(10)
        self.assertEqual(self.js("window.query"), "")
        self.js("window.rebuild(true); window.select(0)")
        self.assertEqual(self.js("window.actionsForSelected()[0].id"), "exit")
        self.js("window.performNth(0)")
        self.assertIsNone(provider.active)

    @unittest.skipUnless(
        NUMBER_SOURCE.is_dir() and shutil.which("node"),
        "Set X_CAST_VICINAE_SOURCE for native catalog verification",
    )
    def test_unmodified_catalog_converter_in_native_launcher(self):
        provider = self.plugins._providers["node-extensions"]
        self.addCleanup(provider.stop)
        self.rpc("settings.updateGeneralSettings", {"windowMode": "compact"})
        self.addCleanup(
            self.rpc, "settings.updateGeneralSettings", {"windowMode": "expanded"}
        )
        for _ in range(400):
            self.js("backend.rebuildCandidates()")
            self.js('launcher.open(JSON.stringify({query:"Convert from Decimal"}))')
            if self.js(
                'window.selectedRow && window.selectedRow.title === "Convert from Decimal"'
            ):
                break
            harness.QTest.qWait(10)
        self.assertEqual(self.js("window.selectedRow.title"), "Convert from Decimal")
        self.js("window.performNth(0)")
        for _ in range(800):
            if self.js("window.placeholder") == "Enter Decimal value":
                break
            harness.QTest.qWait(10)
        self.assertFalse(provider.error, provider.error)
        self.assertEqual(self.js("window.query"), "")
        self.assertEqual(self.js("window.placeholder"), "Enter Decimal value")
        self.assertFalse(self.js("window.compact"))
        self.js('window.setQuery("255")')
        expected = ["11111111", "377", "FF"]
        for _ in range(800):
            if [row["title"] for row in provider.rows] == expected:
                break
            harness.QTest.qWait(10)
        self.assertEqual([row["title"] for row in provider.rows], expected)
        self.assertEqual(self.js("window.query"), "255")
        self.js("window.rebuild(true)")
        for index, title in enumerate(expected):
            self.js(f"window.select({index + 2})")
            self.assertEqual(self.js("window.selectedRow.title"), title)
            self.assertIn("/assets/", self.js("window.selectedRow.iconName"))
            with patch.object(self.plugins, "copy") as copy:
                self.js("window.performNth(0)")
                for _ in range(800):
                    if copy.called:
                        break
                    harness.QTest.qWait(10)
                copy.assert_called_once_with(title)
        self.js("window.select(0); window.performNth(0)")
        self.assertIsNone(provider.active)

    def test_snippet_default_copy_and_filter(self):
        self.js('launcher.open(JSON.stringify({query:"Acceptance Snippet"}))')
        self.assertEqual(self.js("window.selectedRow.title"), "Acceptance Snippet")
        self.assertEqual(self.js("window.selectedRow.itemId"), "snippets:acceptance")
        self.assertTrue(self.js("window.argSpecs[0].optional"))
        with patch.object(self.plugins, "copy") as copy:
            self.js("window.performNth(0)")
            copy.assert_called_once_with("Hello World")
        self.assertFalse(self.root.property("opened"))


def load_tests(loader, tests, pattern):
    # Inherited harness tests are run separately by qml-integration.py.
    return unittest.TestSuite(
        FeatureUi(name) for name in FeatureUi.__dict__ if name.startswith("test_")
    )


if __name__ == "__main__":
    unittest.main()
