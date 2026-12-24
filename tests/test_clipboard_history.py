"""Privacy and lifecycle tests; real Qt clipboard runs in an isolated GUI process."""

import importlib.util
import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

PLUGIN = Path(__file__).resolve().parents[1] / "host/plugins/clipboard_history.py"
spec = importlib.util.spec_from_file_location("clipboard_history", PLUGIN)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class Signal:
    def __init__(self):
        self.slots = []

    def connect(self, slot):
        self.slots.append(slot)

    def disconnect(self, slot):
        self.slots.remove(slot)

    def emit(self, *args):
        for slot in list(self.slots):
            slot(*args)


class Timer:
    def __init__(self):
        self.timeout, self.active = Signal(), False

    def setInterval(self, value):
        pass

    def setSingleShot(self, value):
        pass

    def start(self):
        self.active = True

    def stop(self):
        self.active = False

    def isActive(self):
        return self.active


class Watcher:
    def __init__(self):
        self.directoryChanged, self.fileChanged, self.paths = Signal(), Signal(), []

    def addPath(self, path):
        self.paths.append(path)

    def files(self):
        return self.paths


class Mime:
    def __init__(self, text="hello", formats=("text/plain",), text_type=True):
        self.value, self.types, self.text_type = text, formats, text_type

    def hasText(self):
        return self.text_type

    def formats(self):
        return self.types

    def text(self):
        return self.value


class Clipboard:
    def __init__(self):
        self.changed, self.mime, self.writes = Signal(), Mime(), []

    def mimeData(self, mode):
        return self.mime

    def setText(self, text, mode):
        self.writes.append(text)
        self.mime = Mime(text)
        self.changed.emit(mode)


class Gui:
    current = None

    @classmethod
    def instance(cls):
        return cls.current

    def clipboard(self):
        return self.clip


class Api:
    def __init__(self, directory, config=None):
        self.directory, self.config = Path(directory), config or {}
        self.notices, self.jobs, self.changes = [], [], 0

    def settings(self, _):
        return self.config

    def data_dir(self):
        return self.directory

    config_dir = data_dir

    def notify(self, *args):
        self.notices.append(args)

    def changed(self):
        self.changes += 1

    def run_in_background(self, work, done):
        self.jobs.append((work, done))

    def drain(self):
        while self.jobs:
            work, done = self.jobs.pop(0)
            try:
                result = work()
            except (OSError, ValueError, TypeError) as error:
                result = error
            done(result)


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.gui = Gui()
        self.gui.clip = Clipboard()
        Gui.current = self.gui
        for name, value in (
            ("QGuiApplication", Gui),
            ("QTimer", Timer),
            ("QFileSystemWatcher", Watcher),
        ):
            mock = patch.object(module, name, value)
            mock.start()
            self.addCleanup(mock.stop)
        self.api = Api(self.temp.name, {"capture": True})

    def make(self):
        self.history = module.ClipboardHistory(self.api)
        return self.history

    def capture(self, text="hello", **kwargs):
        self.gui.clip.mime = Mime(text, **kwargs)
        self.gui.clip.changed.emit(module.QClipboard.Clipboard)

    def test_explicit_opt_in_and_no_gui(self):
        for value in (None, False, "true", 1):
            self.api.config = {"capture": value}
            h = self.make()
            self.assertIsNone(h.clipboard)
            self.assertFalse(h.timer.active)
        Gui.current = object()
        self.api.config = {"capture": True}
        self.assertIsNone(self.make().clipboard)
        self.assertTrue(self.api.notices)

    def test_live_disable_stops_capture_and_all_timers(self):
        h = self.make()
        self.capture()
        before = self.api.changes
        self.api.config["enabled"] = False
        h.watcher.directoryChanged.emit(self.temp.name)
        self.assertIsNone(h.clipboard)
        self.capture("must not capture")
        h.reload_timer.stop()  # emulate single-shot firing
        h.reload_timer.timeout.emit()
        self.assertFalse(h.timer.active)
        self.assertFalse(h.reload_timer.active)
        self.assertEqual(self.api.changes, before + 1)
        self.assertEqual(h.candidates(), [])
        self.assertEqual(self.api.changes, before + 1)
        self.assertEqual(len(h.rows), 1)

    def test_policy_failure_invalidates_visible_history_until_recovery(self):
        h = self.make()
        self.capture()
        before = self.api.changes
        with patch.object(module, "invoke", side_effect=RuntimeError("unavailable")):
            h.refresh()
            self.assertFalse(h.settings["active"])
            self.assertEqual(h.candidates(), [])
            self.assertEqual(self.api.changes, before + 1)
        h.refresh()
        self.assertTrue(h.settings["active"])
        self.assertEqual(self.api.changes, before + 2)

    def test_text_privacy_selection_and_no_persistence(self):
        h = self.make()
        for text, kwargs in (
            ("", {}),
            ("  ", {}),
            ("secret", {"formats": ["x-kde-passwordManagerHint"]}),
            ("image", {"text_type": False}),
        ):
            self.capture(text, **kwargs)
        self.gui.clip.mime = Mime("selection")
        self.gui.clip.changed.emit(module.QClipboard.Selection)
        self.assertEqual(h.rows, [])
        self.api.config["selection"] = True
        h.refresh()
        self.gui.clip.changed.emit(module.QClipboard.Selection)
        self.assertEqual(h.rows[0]["text"], "selection")
        self.assertEqual(self.api.jobs, [])
        self.assertFalse(h.path.exists())

    def test_search_copy_dedupe_and_confirmation(self):
        h = self.make()
        self.capture("first")
        self.capture("second")
        row = h.candidates()[1]
        self.assertEqual(row["root"], "searching")
        self.assertIn("first", row["keywords"])
        h.perform(row, "copy", {})
        self.gui.clip.changed.emit(
            module.QClipboard.Clipboard
        )  # deferred ownership event
        self.assertEqual([r["text"] for r in h.rows], ["second", "first"])
        self.assertEqual(self.gui.clip.writes, ["first"])
        self.assertIn("prompt", h.perform(row, "delete", {}))
        self.assertEqual(len(h.rows), 2)
        h.perform(row, "delete", {"confirmed": True})
        self.assertEqual(len(h.rows), 1)
        self.assertIn("prompt", h.perform(row, "clear", {}))
        h.perform(row, "clear", {"confirmed": True})
        self.assertEqual(h.rows, [])

    def test_bounds_patterns_and_retention(self):
        self.api.config.update(
            max_items=2, max_bytes=6, max_item_bytes=4, excluded_patterns=["SECRET"]
        )
        h = self.make()
        for text in ("secret", "12345", "éé", "abc", "ab", "ab"):
            self.capture(text)
        self.assertEqual([r["text"] for r in h.rows], ["ab", "abc"])
        h.rows[0]["time"] = time.time() - 8 * 86400
        h.timer.timeout.emit()
        self.assertEqual([r["text"] for r in h.rows], ["abc"])

    def test_malformed_config_fails_closed(self):
        for key, value in (
            ("max_items", True),
            ("max_bytes", -1),
            ("retention_days", "7"),
            ("max_item_bytes", 999999999),
            ("excluded_patterns", "secret"),
            ("excluded_patterns", [None]),
        ):
            self.api.config = {"capture": True, key: value}
            self.assertFalse(self.make().settings["active"])

    def test_persistence_load_bounds_permissions_and_corruption(self):
        path = self.api.directory / "clipboard-history.json"
        path.write_text(
            json.dumps(
                [
                    None,
                    {"text": "old", "time": 0},
                    {"text": "ok", "time": time.time()},
                    {"text": "future", "time": time.time() + 1000},
                ]
            )
        )
        self.api.config["persist"] = True
        h = self.make()
        self.api.drain()
        self.assertEqual([r["text"] for r in h.rows], ["ok"])
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(list(path.parent.glob(".clipboard-*")), [])
        path.write_text("broken")
        h.stop()
        h = self.make()
        self.api.drain()
        self.capture("not written over corrupt file")
        self.api.drain()
        self.assertEqual(path.read_text(), "broken")
        self.assertTrue(self.api.notices)

    def test_clear_while_load_pending_and_write_failure(self):
        self.api.config["persist"] = True
        h = self.make()
        h.perform({"id": "clear"}, "clear", {"confirmed": True})
        h.received([{"text": "resurrect", "time": time.time()}], 0)
        self.assertEqual(h.rows, [])
        with patch.object(
            module.os, "replace", side_effect=OSError("sensitive content")
        ):
            self.api.drain()
        self.assertTrue(self.api.notices)
        self.assertNotIn("sensitive content", str(self.api.notices))

    def test_corrupt_pending_load_blocks_early_saves(self):
        path = self.api.directory / "clipboard-history.json"
        path.write_text("broken")
        self.api.config["persist"] = True
        h = self.make()
        self.capture("memory only")
        self.assertEqual(len(self.api.jobs), 1)
        self.api.drain()
        self.assertEqual(path.read_text(), "broken")
        self.assertTrue(h.load_failed)

    def test_disabling_persistence_cancels_queued_write(self):
        self.api.config["persist"] = True
        h = self.make()
        work, done = self.api.jobs.pop(0)
        done(work())
        self.api.config["persist"] = False
        h.refresh()
        self.api.drain()
        self.assertFalse(h.path.exists())

    def test_loaded_rows_are_validated_and_bounded(self):
        h = self.make()
        self.api.config.update(max_items=1, excluded_patterns=["secret"])
        h.refresh()
        result = h.bounded(
            [
                {"text": "huge timestamp", "time": 10**1000},
                {"text": "not finite", "time": float("nan")},
                {"text": "boolean", "time": True},
                {"text": "secret", "time": time.time()},
                {"text": "valid", "time": time.time()},
                {"text": "over count", "time": time.time()},
            ]
        )
        self.assertEqual([r["text"] for r in result], ["valid"])


class RealClipboardTest(unittest.TestCase):
    def test_offscreen_clipboard(self):
        code = f"""
import sys, tempfile
sys.path.insert(0, {str(Path(__file__).parent)!r})
from test_clipboard_history import Api, module
from PySide6.QtGui import QGuiApplication
from PySide6.QtCore import QEventLoop, QTimer
app = QGuiApplication([])
with tempfile.TemporaryDirectory() as directory:
    config = module.os.path.join(directory, 'config.yaml')
    module.os.close(module.os.open(config, module.os.O_CREAT | module.os.O_WRONLY, 0o600))
    h = module.ClipboardHistory(Api(directory, {{'capture': True}}))
    app.clipboard().setText('offscreen clipboard integration')
    app.processEvents()
    assert h.rows[0]['text'] == 'offscreen clipboard integration'
    assert h.perform(h.candidates()[0], 'copy', {{}})['close']
    QTimer.singleShot(150, lambda: h.api.config.update(enabled=False))
    with open(config, 'w') as stream:
        stream.write('changed')
    loop = QEventLoop()
    QTimer.singleShot(450, loop.quit)
    loop.exec()
    assert not h.timer.isActive() and h.clipboard is None
    assert not h.reload_timer.isActive()
    app.clipboard().setText('disabled must not capture')
    app.processEvents()
    assert len(h.rows) == 1
"""
        result = subprocess.run(
            [os.sys.executable, "-c", code],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
            env={**os.environ, "QT_QPA_PLATFORM": "offscreen"},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
