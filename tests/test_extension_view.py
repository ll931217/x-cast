import sys
import tempfile
import unittest
from pathlib import Path

from PySide6.QtCore import QCoreApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "host"))
import plugins

APP = QCoreApplication.instance() or QCoreApplication([])


class ViewProvider:
    id = "view-probe"

    def __init__(self):
        self.view = {}

    def candidates(self):
        return []

    def actions_for(self, candidate):
        return []

    def perform(self, candidate, action, ctx):
        return None

    def view_info(self):
        return self.view


class ExtensionViewTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.config = {}
        self.host = plugins.PluginHost(directory.name, lambda: self.config)
        self.provider = ViewProvider()
        self.host.add_provider(self.provider, "test")

    def test_header_metadata_is_sanitized_and_reactive(self):
        self.assertEqual(self.host.activeView, {})
        self.provider.view = {
            "searchText": "255",
            "searchBarPlaceholder": "Number",
            "navigationTitle": "Converter",
            "ignored": object(),
        }
        self.assertEqual(
            self.host.activeView,
            {
                "providerId": "view-probe",
                "searchText": "255",
                "searchBarPlaceholder": "Number",
                "navigationTitle": "Converter",
            },
        )
        self.provider.view["searchText"] = ""
        self.assertEqual(self.host.activeView["searchText"], "")

    def test_disabled_provider_cannot_control_header(self):
        self.provider.view = {"searchText": "private"}
        self.config = {"plugins": {"view-probe": {"enabled": False}}}
        self.assertEqual(self.host.activeView, {})

    def test_malformed_metadata_is_contained_without_private_contents(self):
        for value in ([], {"searchText": object()}, {"navigationTitle": "x" * 16001}):
            self.provider.view = value
            self.assertEqual(self.host.activeView, {})
        self.assertEqual(len(self.host._errors), 3)
        self.assertTrue(
            all("view_info" == item["during"] for item in self.host._errors)
        )


if __name__ == "__main__":
    unittest.main()
