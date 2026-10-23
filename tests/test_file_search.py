import importlib.util
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication

HOST = Path(__file__).resolve().parents[1] / "host"
sys.path.insert(0, str(HOST))
import plugins

SPEC = importlib.util.spec_from_file_location(
    "file_search", HOST / "plugins/file_search.py"
)
files = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(files)
APP = QCoreApplication.instance() or QCoreApplication([])


class FakeApi:
    def __init__(self, settings):
        self.config = settings
        self.jobs, self.notices = [], []
        self.changes = 0
        self.copied = []
        self.copy_error = None

    def settings(self, provider):
        return self.config

    def run_in_background(self, work, done):
        self.jobs.append((work, done))

    def finish(self):
        work, done = self.jobs.pop(0)
        try:
            result = work()
        except (OSError, subprocess.SubprocessError) as error:
            result = error
        done(result)

    def changed(self):
        self.changes += 1

    def notify(self, style, message):
        self.notices.append((style, message))

    def copy(self, text):
        if self.copy_error:
            raise self.copy_error
        self.copied.append(text)


class FileSearchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def make(self, name):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("private contents never indexed")
        return path

    def scan(self, **settings):
        config, _ = files.configuration({"roots": [str(self.root)], **settings})
        return files.scan(config)

    def provider(self, **settings):
        api = FakeApi({"roots": [str(self.root)], **settings})
        provider = files.FileSearch(api)
        self.addCleanup(provider.timer.stop)
        return api, provider

    def test_default_is_opt_in_and_never_starts_work(self):
        api = FakeApi({})
        provider = files.FileSearch(api)
        self.addCleanup(provider.timer.stop)
        self.assertEqual(provider.candidates(), [])
        self.assertEqual(api.jobs, [])

    def test_disabled_provider_stops_scans_and_expires_actions(self):
        self.make("private.txt")
        api, provider = self.provider(enabled=False)
        self.assertEqual(provider.candidates(), [])
        self.assertEqual(api.jobs, [])
        api.config["enabled"] = True
        provider.candidates()
        api.finish()
        row = provider.rows[0]
        api.config["enabled"] = False
        self.assertEqual(provider.perform(row, "open", {})["toast"]["style"], "failure")
        self.assertEqual(provider.candidates(), [])
        self.assertEqual(api.jobs, [])

    def test_recursive_rows_are_rankable_absolute_and_deduplicated(self):
        path = self.make("Reports/annual report.txt")
        rows, errors, limited = self.scan(roots=[str(self.root), str(path.parent)])
        self.assertEqual((errors, limited, len(rows)), (0, False, 1))
        row = rows[0]
        self.assertEqual(row["id"], str(path))
        self.assertEqual(row["title"], path.name)
        self.assertEqual(row["keywords"], [str(path)])
        self.assertEqual(row["root"], "searching")
        self.assertEqual(row["type_label"], "File")
        self.assertNotIn("contents", json.dumps(row))

    def test_hidden_defaults_exclusions_and_no_symlinks(self):
        self.make("visible.txt")
        self.make(".secret/hidden.txt")
        self.make("node_modules/dependency.txt")
        self.make("real/nested.txt")
        (self.root / "linked").symlink_to(self.root / "real", target_is_directory=True)
        (self.root / "loop").symlink_to(self.root, target_is_directory=True)
        (self.root / "alias.txt").symlink_to(self.root / "visible.txt")
        rows, errors, limited = self.scan()
        self.assertEqual({r["title"] for r in rows}, {"visible.txt", "nested.txt"})
        self.assertEqual((errors, limited), (0, False))
        rows, _, _ = self.scan(include_hidden=True)
        self.assertIn("hidden.txt", {r["title"] for r in rows})
        rows, _, _ = self.scan(excludes=["real", "*.txt"])
        self.assertEqual(rows, [])

    def test_relative_exclusion_prunes_directory_and_root_symlink_is_rejected(self):
        self.make("reports/private/secret.txt")
        self.make("reports/public.txt")
        rows, _, _ = self.scan(excludes=["reports/private"])
        self.assertEqual([r["title"] for r in rows], ["public.txt"])
        link = self.root / "linked"
        link.symlink_to(self.root / "reports", target_is_directory=True)
        self.assertEqual(self.scan(roots=[str(link)])[1], 1)
        self.assertEqual(self.scan(roots=[str(link / "private")])[1], 1)

    def test_malformed_siblings_and_missing_roots_preserve_valid_files(self):
        self.make("good.txt")
        api, provider = self.provider(
            roots=[
                None,
                3,
                "\0bad",
                "relative",
                str(self.root / "missing"),
                str(self.root),
            ],
            excludes=[False, "*.tmp"],
        )
        api.finish()
        self.assertEqual([r["title"] for r in provider.candidates()], ["good.txt"])
        self.assertTrue(any("settings" in text for _, text in api.notices))
        self.assertTrue(any("inaccessible" in text for _, text in api.notices))

    def test_config_bounds_and_invalid_values_use_safe_defaults(self):
        for raw in (None, [], "bad", {"roots": "bad"}):
            config, _ = files.configuration(raw)
            self.assertEqual(config[0], ())
        config, invalid = files.configuration(
            {
                "max_files": True,
                "max_entries": 500001,
                "refresh_seconds": 0,
                "include_hidden": "yes",
                "excludes": None,
            }
        )
        self.assertTrue(invalid)
        self.assertEqual(config[1:], (files.DEFAULT_EXCLUDES, False, 10000, 100000, 60))

    def test_count_entry_and_time_limits(self):
        for index in range(5):
            self.make(str(index) + ".txt")
        rows, _, limited = self.scan(max_files=2)
        self.assertEqual((len(rows), limited), (2, True))
        rows, _, limited = self.scan(max_entries=1)
        self.assertEqual((len(rows), limited), (1, True))
        with patch.object(files.time, "monotonic", side_effect=[0, 11]):
            self.assertEqual(self.scan(), ([], 0, True))

    def test_unreadable_root_reports_without_disabling_good_sibling(self):
        self.make("good.txt")
        original = files.os.scandir

        def denied(path):
            if str(path).endswith("denied"):
                raise PermissionError("do not leak paths")
            return original(path)

        (self.root / "denied").mkdir()
        with patch.object(files.os, "scandir", side_effect=denied):
            rows, errors, _ = self.scan()
        self.assertEqual((len(rows), errors), (1, 1))

    def test_background_only_and_refresh_retains_previous_snapshot(self):
        self.make("old.txt")
        api, provider = self.provider()
        with patch.object(files.os, "scandir", side_effect=AssertionError("UI IO")):
            self.assertEqual(provider.candidates(), [])
            self.assertEqual(len(api.jobs), 1)
        api.finish()
        self.make("new.txt")
        provider.last_scan -= 61
        self.assertEqual(len(provider.candidates()), 1)
        self.assertEqual(len(api.jobs), 1)
        api.finish()
        self.assertEqual(len(provider.candidates()), 2)

    def test_stale_callback_and_repeated_config_changes(self):
        self.make("old.txt")
        api, provider = self.provider()
        old_work, old_done = api.jobs.pop()
        old_result = old_work()
        api.config = {"roots": []}
        self.assertEqual(provider.candidates(), [])
        api.config = {"roots": [str(self.root)]}
        provider.candidates()
        old_done(old_result)
        self.assertEqual(provider.rows, [])
        self.assertEqual(len(api.jobs), 1)
        api.finish()
        row = provider.rows[0]
        api.config = {"roots": []}
        self.assertEqual(provider.perform(row, "open", {})["toast"]["style"], "failure")
        self.assertEqual(provider.rows, [])

    def test_callback_detects_config_change_without_candidates_call(self):
        self.make("old.txt")
        api, provider = self.provider()
        api.config = {"roots": []}
        api.finish()
        self.assertEqual(provider.rows, [])
        self.assertGreater(api.changes, 0)

    def test_scan_exception_is_reported_and_throttled(self):
        api, provider = self.provider()
        with patch.object(files, "scan", side_effect=OSError("private")):
            api.finish()
        self.assertIn("OSError", api.notices[-1][1])
        provider.candidates()
        self.assertEqual(api.jobs, [])
        self.assertNotIn("private", str(api.notices))

    def test_open_and_reveal_are_deferred_argv_uri(self):
        path = self.make("-a #;$(bad).txt")
        api, provider = self.provider()
        api.finish()
        row = provider.rows[0]
        for action in ("open", "reveal"):
            with (
                self.subTest(action=action),
                patch.object(
                    files.subprocess, "run", return_value=SimpleNamespace(returncode=0)
                ) as run,
            ):
                self.assertTrue(provider.perform(row, action, {})["close"])
                run.assert_not_called()
                api.finish()
                argv = run.call_args.args[0]
                target = path.parent if action == "reveal" else path
                self.assertEqual(argv, ["xdg-open", target.as_uri()])
                self.assertNotIn("shell", run.call_args.kwargs)
        self.assertIsNone(provider.perform(row, "unknown", {}))

    def test_native_copy_is_immediate_without_subprocess_or_filesystem_io(self):
        path = self.make("absolute path.txt")
        api, provider = self.provider()
        api.finish()
        with (
            patch.object(files.subprocess, "run") as run,
            patch.object(files.os, "scandir", side_effect=AssertionError("GUI IO")),
            patch.object(Path, "stat", side_effect=AssertionError("GUI IO")),
            patch("builtins.open", side_effect=AssertionError("GUI IO")),
        ):
            outcome = provider.perform(provider.rows[0], "copy", {})
            run.assert_not_called()
        self.assertEqual(api.copied, [str(path)])
        self.assertEqual(api.jobs, [])
        self.assertEqual(
            outcome, {"close": True, "visit": True, "hud": "Copied absolute path"}
        )

    def test_native_copy_failure_keeps_launcher_open_without_visit(self):
        self.make("file.txt")
        api, provider = self.provider()
        api.finish()
        api.copy_error = RuntimeError("Clipboard unavailable")
        with patch.object(files.subprocess, "run") as run:
            outcome = provider.perform(provider.rows[0], "copy", {})
            run.assert_not_called()
        self.assertEqual(outcome["toast"]["style"], "failure")
        self.assertNotIn("close", outcome)
        self.assertNotIn("visit", outcome)
        self.assertEqual((api.jobs, api.copied), ([], []))

    def test_subprocess_failures_are_reported_for_every_action(self):
        self.make("file.txt")
        api, provider = self.provider()
        api.finish()
        for action in ("open", "reveal"):
            for failure in (
                FileNotFoundError(),
                subprocess.TimeoutExpired("tool", 15),
                None,
            ):
                with patch.object(
                    files.subprocess,
                    "run",
                    side_effect=failure,
                    return_value=SimpleNamespace(returncode=1),
                ):
                    provider.perform(provider.rows[0], action, {})
                    api.finish()
                    self.assertEqual(api.notices[-1][0], "failure")

    def test_actual_plugin_host_load_and_normalization(self):
        self.make("host.txt")
        host = plugins.PluginHost(
            self.root, lambda: {"plugins": {"file-search": {"roots": [str(self.root)]}}}
        )
        host.load(HOST / "plugins/file_search.py")
        provider = host._providers["file-search"]
        self.addCleanup(provider.timer.stop)
        deadline = time.monotonic() + 3
        while provider.running and time.monotonic() < deadline:
            APP.processEvents()
            time.sleep(0.005)
        self.assertFalse(provider.running)
        [row] = json.loads(host.candidates("file-search"))
        self.assertEqual(row["id"], "file-search:" + str(self.root / "host.txt"))
        self.assertEqual(row["rootSearch"], {"when": "searching"})
        actions = json.loads(host.actionsFor("file-search", json.dumps(row)))
        self.assertEqual([a["id"] for a in actions], ["open", "reveal", "copy"])
        self.assertEqual(host._errors, [])


if __name__ == "__main__":
    unittest.main()
