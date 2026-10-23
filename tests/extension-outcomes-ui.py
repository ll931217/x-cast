"""Asynchronous SDK outcomes in the isolated native Qt launcher."""

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location(
    "harness", ROOT / "tests/qml-integration.py"
)
harness = importlib.util.module_from_spec(spec)
spec.loader.exec_module(harness)


class ExtensionOutcomes(harness.LauncherIntegration):
    def test_native_extension_shortcut_dispatch(self):
        # Only the offered action is dispatched; no desktop key injection.
        self.js("""
          provider.actionsFor = function() { return [{id:"primary", title:"Primary"}, {id:"native-shortcut", title:"Shortcut", shortcut:"Ctrl Shift F"}] }
          provider.perform = function(candidate, action) { calls.push(action); return {close:false} }
          launcher.open(JSON.stringify({query:"native test"}))
        """)
        self.assertEqual(
            self.js("window.actionsForSelected()[1].shortcut"), "Ctrl Shift F"
        )
        self.js('window.handleKey({key:70, modifiers:0x06000000, text:""})')
        self.assertEqual(self.js("calls[0]"), "native-shortcut")

    def test_async_toast_identity_update_hide_and_close(self):
        api = harness.plugins.Api(self.plugins, "test")
        self.js('launcher.open("{}")')
        api.present({"toast": {"id": "one", "style": "animated", "title": "Loading"}})
        self.assertEqual(self.js("window.toast.style"), "animated")
        harness.QTest.qWait(2600)
        self.assertEqual(self.js("window.toast.id"), "one")
        api.present({"toast": {"id": "two", "style": "success", "title": "Done"}})
        api.present(
            {"toast": {"id": "one", "hide": True, "style": "success", "title": ""}}
        )
        self.assertEqual(self.js("window.toast.id"), "two")
        api.present(
            {"toast": {"id": "two", "hide": True, "style": "success", "title": ""}}
        )
        self.assertTrue(self.js("window.toast === null"))
        api.present({"close": True})
        self.assertFalse(self.root.property("opened"))


if __name__ == "__main__":
    unittest.main()
