"""Isolated productivity provider tests: never contact a live window manager."""

import importlib.util
import json
import subprocess
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication

APP = QCoreApplication.instance() or QCoreApplication([])
ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(
        name, ROOT / "host/plugins" / (name + ".py")
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


emoji = load("emoji_picker")
i3 = load("i3_windows")
TREE = {
    "type": "workspace",
    "name": "1: code",
    "nodes": [
        {
            "id": 42,
            "window": 100,
            "name": "Editor",
            "window_properties": {"class": "Code"},
        },
        {
            "id": 43,
            "window": 101,
            "name": "Launcher",
            "window_properties": {"class": "x-cast"},
        },
    ],
    "floating_nodes": [{"id": 44, "window": 102, "name": "Terminal"}],
}
WORKSPACES = [{"name": "1: code", "output": "HDMI-1", "focused": True}]


class FakeAPI:
    def __init__(self):
        self.config, self.jobs, self.copies, self.notices, self.providers = (
            {},
            [],
            [],
            [],
            [],
        )
        self.changes = 0

    def settings(self, provider):
        return self.config.get(provider, {})

    def run_in_background(self, work, done):
        self.jobs.append((work, done))

    def finish(self):
        work, done = self.jobs.pop(0)
        try:
            result = work()
        except Exception as error:  # noqa: BLE001 - mirror host background delivery
            result = error
        done(result)

    def changed(self):
        self.changes += 1

    def copy(self, value):
        self.copies.append(value)

    def notify(self, *notice):
        self.notices.append(notice)

    def add_provider(self, provider):
        self.providers.append(provider)


class EmojiTests(unittest.TestCase):
    def setUp(self):
        self.api = FakeAPI()
        self.provider = emoji.EmojiPicker(self.api)

    def test_import_and_registration_do_no_io(self):
        with patch("subprocess.run") as run, patch.object(Path, "read_text") as read:
            load("emoji_picker").register(self.api)
        run.assert_not_called()
        read.assert_not_called()
        self.assertFalse(self.api.jobs)

    def test_fallback_aliases_filters_and_copy(self):
        with patch.object(emoji, "DATA_PATHS", ()):
            self.assertEqual(self.provider.candidates(), [])
            self.provider.candidates()
            self.assertEqual(len(self.api.jobs), 1)
            self.api.finish()
        self.assertGreaterEqual(len(self.provider.rows), 50)
        row = next(r for r in self.provider.rows if r["data"] == "👍")
        self.assertIn(":thumbsup:", row["keywords"])
        self.assertIn("+1", row["keywords"])
        self.assertEqual(row["root"], "searching")
        self.assertIn(row["category"], [f["id"] for f in self.provider.filters()])
        self.assertEqual(self.provider.actions_for(row)[0]["id"], "copy")
        outcome = self.provider.perform({**row, "data": "tampered"}, "copy", {})
        self.assertTrue(outcome["close"])
        self.assertEqual(self.api.copies, ["👍"])
        self.assertIsNone(self.provider.perform(row, "paste", {}))

    def test_unicode_sequences_duplicates_and_malformed_lines(self):
        rows = emoji.parse_data(
            """# group: Flags
1F3F3 FE0F 200D 1F308 ; fully-qualified # 🏳️‍🌈 E4.0 rainbow flag
1F3F3 FE0F 200D 1F308 ; fully-qualified # 🏳️‍🌈 E4.0 rainbow flag
110000 ; fully-qualified # x E1.0 invalid
1F600 ; unqualified # 😀 E1.0 not fully qualified
bad data""",
            True,
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["data"], "🏳️‍🌈")
        self.assertIn(":rainbow_flag:", rows[0]["keywords"])
        self.assertEqual(rows[0]["category"], "emoji-Flags")
        self.assertEqual(emoji.parse_data("broken\n\tgroup\t\tmissing emoji"), [])

    def test_rofi_data_and_unreadable_source_fallthrough(self):
        with (
            patch.object(emoji, "DATA_PATHS", (Path("missing"), Path("data"))),
            patch.object(
                Path,
                "read_text",
                side_effect=[
                    OSError(),
                    "🎉\tActivities\tparty\tparty popper\tcelebrate | yay",
                ],
            ),
        ):
            [row] = emoji.load_data()
        self.assertIn("yay", row["keywords"])
        self.assertIn("tada", row["keywords"])

    def test_disable_is_dynamic_and_stale_actions_fail(self):
        self.api.config[self.provider.id] = {"enabled": False}
        self.assertEqual(self.provider.candidates(), [])
        self.assertFalse(self.api.jobs)
        self.assertEqual(self.provider.filters(), [])
        self.assertEqual(self.provider.actions_for({}), [])
        self.assertEqual(
            self.provider.perform({}, "copy", {})["toast"]["style"], "failure"
        )
        self.api.config.clear()
        self.provider.candidates()
        self.assertEqual(len(self.api.jobs), 1)
        self.provider.loaded(RuntimeError())
        self.assertFalse(self.provider.loading)
        self.assertEqual(
            self.provider.perform({}, "copy", {})["toast"]["style"], "failure"
        )


class I3Tests(unittest.TestCase):
    def setUp(self):
        self.api = FakeAPI()
        with patch.object(i3.shutil, "which", return_value="/usr/bin/i3-msg"):
            self.provider = i3.I3Windows(self.api)
        self.addCleanup(self.provider.timer.stop)

    def test_import_registration_and_disabled_have_no_background_activity(self):
        with patch("subprocess.run") as run:
            module = load("i3_windows")
            module.register(self.api)
            self.api.config[self.provider.id] = {"enabled": False}
            self.assertEqual(self.provider.candidates(), [])
            self.provider.refresh()
        run.assert_not_called()
        self.assertFalse(self.api.jobs)
        self.assertFalse(self.provider.timer.isActive())
        self.assertEqual(self.provider.filters(), [])

    def test_missing_binary(self):
        self.provider.executable = None
        self.assertEqual(self.provider.candidates(), [])
        self.assertFalse(self.api.jobs)

    def test_native_wayland_never_starts_i3_polling(self):
        class WaylandGui:
            @staticmethod
            def instance():
                return WaylandGui()

            def platformName(self):
                return "wayland"

        with patch.object(i3, "QGuiApplication", WaylandGui):
            self.assertEqual(self.provider.candidates(), [])
            self.provider.refresh()
            self.assertEqual(self.provider.filters(), [])
        self.assertEqual(self.api.jobs, [])
        self.assertFalse(self.provider.timer.isActive())

    def test_polling_is_background_bounded_and_recovers_from_failure(self):
        with patch.object(i3, "request", side_effect=[TREE, WORKSPACES]) as request:
            self.assertEqual(self.provider.candidates(), [])
            self.provider.refresh()
            request.assert_not_called()
            self.assertEqual(len(self.api.jobs), 1)
            self.api.finish()
        self.assertEqual(len(self.provider.rows), 3)
        self.assertEqual(self.api.changes, 1)
        with patch.object(i3, "request", side_effect=ValueError("bad JSON")):
            self.provider.refresh()
            self.api.finish()
        self.assertFalse(self.provider.busy)
        self.assertEqual(self.provider.rows, [])
        self.api.config[self.provider.id] = {"enabled": False}
        self.provider.refresh()
        self.assertFalse(self.provider.timer.isActive())

    def test_tree_validation_floating_windows_and_cycles(self):
        rows = i3.parse_snapshot(TREE, WORKSPACES)
        self.assertEqual(
            {r["id"] for r in rows}, {"window-42", "window-44", "workspace-1: code"}
        )
        self.assertIn("1: code", rows[0]["subtitle"])
        for tree, workspaces in (([], []), ({}, {}), (None, [])):
            with self.assertRaises(TypeError):
                i3.parse_snapshot(tree, workspaces)
        malformed = {
            "nodes": [
                None,
                "bad",
                {"id": True, "window": 5},
                {"id": 1, "window": 5, "window_properties": []},
            ],
            "floating_nodes": "bad",
        }
        malformed["nodes"].append(malformed)
        self.assertEqual(len(i3.parse_snapshot(malformed, [None, {"name": "\n"}])), 1)

    def test_commands_are_typed_and_workspace_quoting_roundtrips(self):
        self.assertEqual(
            i3.focus_command({"kind": "window", "id": 42}), "[con_id=42] focus"
        )
        for value in (True, "42] kill;", -1, 0, 2**63, None, 1.5):
            with self.assertRaises(ValueError):
                i3.focus_command({"kind": "window", "id": value})
        for name in (
            "dev; exec touch /tmp/pwn",
            'a"; kill; workspace "b',
            "back\\slash",
            "日本語",
            "a,b",
            "--next",
        ):
            command = i3.focus_command({"kind": "workspace", "name": name})
            self.assertEqual(
                json.loads(command.removeprefix("workspace --no-auto-back-and-forth ")),
                name,
            )
        for name in ("", "bad\nname", 3, "x" * 1025):
            with self.assertRaises(ValueError):
                i3.focus_command({"kind": "workspace", "name": name})

    def test_request_uses_argv_timeout_and_handles_failures(self):
        command = i3.focus_command({"kind": "workspace", "name": 'a"; kill'})
        with patch.object(
            i3.subprocess,
            "run",
            return_value=SimpleNamespace(returncode=0, stdout='[{"success":true}]'),
        ) as run:
            self.assertEqual(i3.request("i3-msg", command), [{"success": True}])
        self.assertEqual(run.call_args.args[0], ["i3-msg", command])
        self.assertEqual(run.call_args.kwargs["timeout"], 2)
        self.assertNotIn("shell", run.call_args.kwargs)
        for result in (
            SimpleNamespace(returncode=1, stdout="[]"),
            SimpleNamespace(returncode=0, stdout="bad"),
        ):
            with (
                patch.object(i3.subprocess, "run", return_value=result),
                self.assertRaises((RuntimeError, ValueError)),
            ):
                i3.request("i3-msg", "-t", "get_tree")
        with (
            patch.object(
                i3.subprocess, "run", side_effect=subprocess.TimeoutExpired("i3-msg", 2)
            ),
            self.assertRaises(subprocess.TimeoutExpired),
        ):
            i3.request("i3-msg", "-t", "get_tree")

    def test_focus_waits_until_hidden_and_reports_failures(self):
        self.provider.rows = i3.parse_snapshot(TREE, WORKSPACES)
        row = next(row for row in self.provider.rows if row["id"] == "window-42")
        pending = []
        with patch.object(
            i3.QTimer, "singleShot", side_effect=lambda delay, fn: pending.append(fn)
        ):
            self.assertTrue(self.provider.perform(row, "focus", {})["close"])
            self.assertFalse(self.api.jobs)
            with patch.object(i3, "launcher_visible", return_value=True):
                pending.pop(0)()
                self.assertFalse(self.api.jobs)
                self.provider.defer_focus("unused", 0)
            with patch.object(i3, "launcher_visible", return_value=False):
                pending.pop(0)()
        with patch.object(i3, "request", return_value=[{"success": True}]) as request:
            self.api.finish()
            request.assert_called_once_with("/usr/bin/i3-msg", "[con_id=42] focus")
        for result in ([{"success": False}], [], {}, RuntimeError("socket gone")):
            with (
                patch.object(i3, "launcher_visible", return_value=False),
                patch.object(i3, "request", return_value=result),
            ):
                self.provider.defer_focus("[con_id=42] focus", 1)
                self.api.finish()
            self.assertEqual(self.api.notices[-1][0], "failure")
        self.assertEqual(
            self.provider.perform({**row, "data": {"id": "kill"}}, "focus", {})[
                "toast"
            ]["style"],
            "failure",
        )
        self.api.config[self.provider.id] = {"enabled": False}
        self.provider.defer_focus("unused", 1)
        self.assertFalse(self.api.jobs)


if __name__ == "__main__":
    unittest.main()
