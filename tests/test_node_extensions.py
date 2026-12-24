import json
import queue
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PySide6.QtCore import QCoreApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "host" / "plugins"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "host"))
import node_extensions as ext

FIXTURE = """
import { useEffect, useState } from "react";
import { List, ActionPanel, Action, getPreferenceValues } from "@raycast/api";
export default function Command() {
  const [count, setCount] = useState<number>(0);
  const [query, setQuery] = useState("");
  useEffect(() => { setCount(1); }, []);
  return <List onSearchTextChange={setQuery}><List.Section title="Example">
    <List.Item title={`Count ${count}`} subtitle={query || getPreferenceValues().label}
      actions={<ActionPanel>
        <Action title="Increment" onAction={() => setCount(count + 1)} />
        <Action.CopyToClipboard title="Copy" content={`value ${count}`} />
        <Action.OpenInBrowser url="https://example.com/" />
      </ActionPanel>} />
  </List.Section></List>;
}
"""


class ExtensionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.api = Mock()
        self.api.config_dir.return_value = self.root
        self.api.data_dir.return_value = self.root / "data"
        self.settings = {
            "enabled": True,
            "preferences": {"fixture": {"label": "hello"}},
        }
        self.api.settings.side_effect = lambda _: self.settings
        self.completions = queue.Queue()
        self.api.run_in_background.side_effect = self.background
        self.provider = ext.NodeExtensions(self.api)
        self.addCleanup(self.provider.stop)

    def fixture(self, content=FIXTURE):
        directory = self.root / "extensions" / "fixture"
        directory.mkdir(parents=True)
        (directory / "src").mkdir()
        (directory / "src" / "main.tsx").write_text(content)
        (directory / "package.json").write_text(
            json.dumps(
                {"name": "fixture", "commands": [{"name": "main", "title": "Fixture"}]}
            )
        )
        self.wait(lambda: bool(self.provider.candidates()))
        return self.provider.candidates()[0]

    def background(self, work, done=None):
        def run():
            try:
                result = work()
            except (
                OSError,
                ValueError,
                RuntimeError,
                ext.subprocess.SubprocessError,
            ) as error:
                result = error
            if done:
                self.completions.put((done, result))

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        self.addCleanup(lambda: thread.join(3))

    def wait(self, predicate):
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            self.app.processEvents()
            while not self.completions.empty():
                done, result = self.completions.get_nowait()
                done(result)
            if predicate():
                return
            if self.provider.error:
                self.fail(self.provider.error)
            time.sleep(0.01)
        self.fail("No expected extension response")

    def test_opt_in_and_manifest_discovery(self):
        row = self.fixture()
        self.assertEqual(row["title"], "Fixture")
        self.assertIsNone(self.provider.perform(row, "favorite-add", {}))
        self.settings["enabled"] = False
        self.assertEqual(self.provider.candidates(), [])
        self.assertIn(
            "disabled", self.provider.perform(row, "launch", {})["toast"]["title"]
        )

    def test_invalid_render_row_is_rejected_before_filtering(self):
        for row in (None, {"keywords": 42}):
            with self.subTest(row=row):
                self.provider.error = ""
                self.provider.events.put({"type": "render", "rows": [row]})
                self.provider.poll()
                self.assertIn("Invalid render row", self.provider.error)
                self.assertEqual(self.provider.rows, [])

    def test_old_render_cannot_rewind_newer_search_metadata(self):
        self.provider.active = {
            "title": "Controlled",
            "activation_query": "Root command",
        }
        self.provider.view = {"searchText": "seed", "filtering": False}
        self.provider.answers("Root command")
        self.assertEqual(self.provider.view_info()["searchText"], "seed")
        self.assertTrue(self.provider.commands.empty())
        self.provider.answers("2")
        self.provider.answers("255")
        self.provider.events.put(
            {
                "type": "render",
                "rows": [],
                "view": {
                    "searchText": "2",
                    "searchBarPlaceholder": "Number",
                    "navigationTitle": "Convert",
                    "filtering": False,
                    "revision": 1,
                },
            }
        )
        self.provider.poll()
        self.assertEqual(self.provider.view_info()["searchText"], "255")
        count = self.provider.commands.qsize()
        self.provider.answers("255")
        self.assertEqual(self.provider.commands.qsize(), count)
        self.provider.events.put(
            {"type": "render", "rows": [], "view": {"searchText": "FF", "revision": 2}}
        )
        self.provider.poll()
        self.assertEqual(self.provider.view_info()["searchText"], "FF")

    def test_discovery_is_deferred_cached_refreshed_and_stale_safe(self):
        self.api.run_in_background.side_effect = None
        with patch.object(ext, "discover") as scan:
            self.assertEqual(self.provider.candidates(), [])
            self.provider.candidates()
            scan.assert_not_called()
            self.api.run_in_background.assert_called_once()
            work, done = self.api.run_in_background.call_args.args
            work()
            scan.assert_called_once()
        self.settings["directories"] = [None, 12, str(self.root / "other")]
        self.assertEqual(self.provider.candidates(), [])
        done([{"id": "stale"}])
        self.assertEqual(self.provider.discovered, [])
        self.provider.candidates()
        _, done = self.api.run_in_background.call_args.args
        done([{"id": "fresh"}])
        self.assertEqual(self.provider.candidates(), [{"id": "fresh"}])
        count = self.api.run_in_background.call_count
        self.provider.discovery_at -= 6
        self.provider.candidates()
        self.assertEqual(self.api.run_in_background.call_count, count + 1)
        _, done = self.api.run_in_background.call_args.args
        self.settings["enabled"] = False
        self.provider.candidates()
        self.settings["enabled"] = True
        self.provider.candidates()
        done([{"id": "expired"}])
        self.assertEqual(self.provider.discovered, [])

    def test_discovery_skips_malformed_siblings(self):
        row = self.fixture()
        base = self.root / "extensions"
        manifest = base / "fixture/package.json"
        manifest.write_text(
            json.dumps(
                {
                    "name": "fixture",
                    "commands": [
                        None,
                        {},
                        {"name": []},
                        {"name": "bad", "source": 123},
                        {"name": "main", "title": "Fixture"},
                    ],
                }
            )
        )
        for index, content in enumerate(
            ["bad JSON", "[]", '{"name":"bad","commands":{}}', "x" * 65537]
        ):
            sibling = base / str(index)
            sibling.mkdir()
            (sibling / "package.json").write_text(content)
        (base / "plain-file").write_text("not a directory")
        directories = [
            None,
            "\0bad",
            "~x-cast-nonexistent-test-user",
            str(base / "missing"),
            str(base),
        ]
        self.assertEqual(ext.discover(directories), [row])

    def test_disable_tick_drops_pending_effects_without_candidate_refresh(self):
        self.provider.active = {"title": "Active"}
        stopped = self.provider.stopped
        self.provider.timer.start()
        self.provider.events.put({"type": "copy", "text": "do not copy"})
        self.provider.events.put({"type": "open", "url": "https://example.com"})
        self.settings["enabled"] = False
        self.provider.poll()
        self.assertTrue(stopped.is_set())
        self.assertIsNone(self.provider.active)
        self.assertFalse(self.provider.timer.isActive())
        self.api.copy.assert_not_called()
        self.api.run_in_background.assert_not_called()
        self.settings["enabled"] = True
        self.provider.poll()
        self.api.copy.assert_not_called()

    def test_native_clipboard_failure_is_visible(self):
        self.api.copy.side_effect = RuntimeError("Clipboard is unavailable")
        self.provider.events.put({"type": "copy", "text": "private text"})
        self.provider.poll()
        self.assertIn("Clipboard is unavailable", self.provider.error)
        self.assertNotIn("private text", self.provider.error)
        self.assertFalse(self.provider.timer.isActive())
        self.assertTrue(self.api.notify.called)

    def test_browser_failure_feedback_and_detached_stdin(self):
        self.api.run_in_background.side_effect = None
        failures = [
            Mock(returncode=1),
            FileNotFoundError(),
            ext.subprocess.TimeoutExpired("xdg-open", 15),
        ]
        for failure in failures:
            self.provider.events.put({"type": "open", "url": "https://example.com"})
            self.provider.poll()
            work, done = self.api.run_in_background.call_args.args
            with patch.object(ext.subprocess, "run") as opener:
                if isinstance(failure, Exception):
                    opener.side_effect = failure
                    with self.assertRaises(type(failure)):
                        work()
                    done(failure)
                else:
                    opener.return_value = failure
                    done(work())
                self.assertEqual(
                    opener.call_args.kwargs["stdin"], ext.subprocess.DEVNULL
                )
            self.api.notify.assert_called_with(
                "failure", "Could not open extension URL"
            )
        self.api.notify.reset_mock()
        done(Mock(returncode=0))
        self.api.notify.assert_not_called()

    def test_full_event_queue_can_be_drained_concurrently(self):
        events = Mock()
        events.put_nowait.side_effect = [queue.Full(), None]
        events.get_nowait.side_effect = queue.Empty()
        ext.supervise(
            [sys.executable, "-c", "print('bad', flush=True)"],
            {},
            queue.Queue(),
            events,
            threading.Event(),
        )
        self.assertEqual(events.put_nowait.call_count, 2)

    @unittest.skipUnless(
        shutil.which("node") and (ext.RUNTIME.parent / "node_modules/react").exists(),
        "Install optional extensions dependencies",
    )
    def test_real_tsx_effect_state_search_clipboard_and_restart(self):
        row = self.fixture()
        self.api.run_in_background.side_effect = self.background
        self.provider.perform(row, "launch", {"query": "Fixture"})
        self.wait(
            lambda: self.provider.rows and self.provider.rows[0]["title"] == "Count 1"
        )
        self.assertEqual(self.provider.answers("Fixture")[1]["subtitle"], "hello")
        self.provider.answers("typed")
        self.wait(lambda: self.provider.rows[0]["subtitle"] == "typed")
        native = self.provider.rows[0]
        actions = self.provider.actions_for(native)
        self.provider.perform(native, actions[0]["id"], {})
        self.wait(lambda: self.provider.rows[0]["title"] == "Count 2")
        native = self.provider.rows[0]
        self.provider.perform(native, self.provider.actions_for(native)[1]["id"], {})
        self.wait(lambda: self.api.copy.called)
        self.api.copy.assert_called_once_with("value 2")
        with patch.object(ext.subprocess, "run") as opener:
            opener.return_value.returncode = 0
            self.provider.perform(
                native, self.provider.actions_for(native)[2]["id"], {}
            )
            self.wait(lambda: opener.called)
            self.assertEqual(
                opener.call_args.args[0], ["xdg-open", "https://example.com/"]
            )
        # A stale action must fail explicitly, never invoke another callback.
        self.provider.perform({"data": {"actions": actions}}, actions[0]["id"], {})
        deadline = time.monotonic() + 3
        while not self.provider.error and time.monotonic() < deadline:
            self.provider.poll()
            time.sleep(0.01)
        self.assertIn("Expired action", self.provider.error)
        self.provider.perform({"data": {"error": True}}, "restart", {})
        self.wait(
            lambda: self.provider.rows and self.provider.rows[0]["title"] == "Count 1"
        )
        self.assertNotEqual(
            actions[0]["id"], self.provider.actions_for(self.provider.rows[0])[0]["id"]
        )
        self.provider.perform({"data": {"exit": True}}, "exit", {})
        self.assertEqual(self.provider.answers(""), [])

    @unittest.skipUnless(
        shutil.which("node") and (ext.RUNTIME.parent / "node_modules/react").exists(),
        "Install optional extensions dependencies",
    )
    def test_unsupported_component_is_visible_error(self):
        row = self.fixture("export default function Command() { return <form />; }")
        self.api.run_in_background.side_effect = self.background
        self.provider.launch(row)
        deadline = time.monotonic() + 8
        while not self.provider.error and time.monotonic() < deadline:
            self.provider.poll()
            time.sleep(0.01)
        self.assertIn("Unsupported component", self.provider.error)
        self.assertEqual(self.provider.answers("")[1]["title"], "Extension failed")

    def test_protocol_failures_and_timeout(self):
        cases = [
            ("print('not-json', flush=True)", "Expecting value"),
            ("print('[]', flush=True)", "Invalid extension frame"),
            ("print('x'*262145, flush=True)", "exceeds limit"),
            ("import time; time.sleep(2)", "timed out"),
            ("pass", "process exited"),
        ]
        for script, message in cases:
            with self.subTest(message=message):
                events = queue.Queue(maxsize=64)
                ext.supervise(
                    [sys.executable, "-c", script],
                    {"type": "start"},
                    queue.Queue(),
                    events,
                    threading.Event(),
                    timeout=0.15,
                )
                self.assertIn(message, events.get(timeout=1)["message"])

    def test_large_input_cannot_block_teardown(self):
        for size, message in [
            (200000, "timed out"),
            (ext.LIMIT, "Input frame exceeds"),
        ]:
            events = queue.Queue(maxsize=64)
            ext.supervise(
                [sys.executable, "-c", "import time; time.sleep(2)"],
                {"source": "x" * size},
                queue.Queue(),
                events,
                threading.Event(),
                timeout=0.15,
            )
            self.assertIn(message, events.get(timeout=1)["message"])

    @unittest.skipUnless(
        shutil.which("node") and (ext.RUNTIME.parent / "node_modules/react").exists(),
        "Install optional extensions dependencies",
    )
    def test_vicinae_alias_detail_and_async_action(self):
        row = self.fixture("""
import { Detail, ActionPanel, Action } from "@vicinae/api";
import { useState } from "react";
export default function Command() {
  const [body, setBody] = useState("# Plain markdown");
  return <Detail markdown={body} actions={<ActionPanel>
    <Action title="Async" onAction={async () => {
      await new Promise(resolve => setTimeout(resolve, 10)); setBody("Updated");
    }} />
  </ActionPanel>} />;
}
""")
        self.api.run_in_background.side_effect = self.background
        self.provider.launch(row)
        self.wait(lambda: bool(self.provider.rows))
        native = self.provider.rows[0]
        self.assertEqual(native["subtitle"], "# Plain markdown")
        self.provider.perform(native, self.provider.actions_for(native)[0]["id"], {})
        self.wait(lambda: self.provider.rows[0]["subtitle"] == "Updated")
        self.provider.stop()

    @unittest.skipUnless(
        shutil.which("node") and (ext.RUNTIME.parent / "node_modules/react").exists(),
        "Install optional extensions dependencies",
    )
    def test_list_detail_keyword_search_and_return_to_root(self):
        row = self.fixture("""
import { List, Action, ActionPanel, popToRoot } from "@vicinae/api";
export default function Command() {
  return <List isShowingDetail>
    <List.Item title="Item" keywords={["Alias"]} detail={<List.Item.Detail markdown="Body" />}
      actions={<ActionPanel>
        <Action title="Reset" style={Action.Style.Destructive} onAction={popToRoot} />
      </ActionPanel>} />
  </List>;
}
""")
        self.api.run_in_background.side_effect = self.background
        self.provider.launch(row)
        self.wait(lambda: bool(self.provider.rows))
        native = self.provider.rows[0]
        self.assertEqual(self.provider.answers("alias")[1:], [native])
        self.assertEqual(self.provider.answers("unmatched")[1:], [])
        self.wait(
            lambda: self.provider.view.get("revision") == self.provider.search_revision
        )
        native = self.provider.rows[0]
        self.assertEqual(native["subtitle"], "Body")
        action = self.provider.actions_for(native)[0]
        self.assertEqual(action["title"], "⚠ Reset")
        self.provider.perform(native, action["id"], {})
        self.wait(lambda: self.provider.active is None)
        self.assertEqual(self.provider.answers(""), [])

    def test_restart_isolates_worker_channels(self):
        row = self.fixture()
        self.api.run_in_background.side_effect = None
        self.provider.launch(row)
        old_work = self.api.run_in_background.call_args.args[0]
        old_events, old_stop = self.provider.events, self.provider.stopped
        self.provider.launch(row)
        self.assertTrue(old_stop.is_set())
        self.assertIsNot(old_events, self.provider.events)
        # Even if the old queued worker starts late, it owns its original stop flag.
        with patch.object(ext, "supervise") as worker:
            old_work()
            self.assertIs(worker.call_args.args[-1], old_stop)

    @unittest.skipUnless(shutil.which("node"), "Node is required")
    def test_awaited_host_reply_does_not_deadlock_command(self):
        row = self.fixture("""
import {List, ActionPanel, Action, Clipboard, LocalStorage} from "@vicinae/api";
import {useState} from "react";
export default function Command() {
  const [title, setTitle] = useState("Ready");
  return <List><List.Item title={title} actions={<ActionPanel>
    <Action title="Await host" onAction={async () => {
      await Clipboard.copy("synthetic");
      await LocalStorage.setItem("saved", "yes");
      setTitle(await LocalStorage.getItem("saved"));
    }} />
  </ActionPanel>} /></List>;
}
""")
        self.provider.launch(row)
        self.wait(lambda: bool(self.provider.rows))
        native = self.provider.rows[0]
        self.provider.perform(native, self.provider.actions_for(native)[0]["id"], {})
        self.wait(lambda: self.provider.rows[0]["title"] == "yes")
        self.api.copy.assert_called_once_with("synthetic")

    @unittest.skipUnless(
        shutil.which("node") and (ext.RUNTIME.parent / "node_modules/react").exists(),
        "Install optional extensions dependencies",
    )
    def test_unchanged_search_keeps_displayed_actions_valid(self):
        row = self.fixture()
        self.provider.launch(row)
        self.wait(
            lambda: self.provider.rows and self.provider.rows[0]["title"] == "Count 1"
        )
        native = self.provider.rows[0]
        self.provider.send({"type": "search", "query": "", "revision": 1})
        self.provider.perform(native, self.provider.actions_for(native)[0]["id"], {})
        self.wait(lambda: self.provider.rows[0]["title"] == "Count 2")

    def test_frame_limit_applies_to_lines_not_combined_pipe_chunks(self):
        events = queue.Queue(maxsize=64)
        script = """
import json, sys
sys.stdin.readline()
for _ in range(2):
    print(json.dumps({"type":"render", "rows":[], "padding":"x" * 262080}), flush=True)
print('{"type":"done"}', flush=True)
"""
        ext.supervise(
            [sys.executable, "-c", script], {}, queue.Queue(), events, threading.Event()
        )
        self.assertEqual(events.get_nowait()["type"], "render")
        self.assertEqual(events.get_nowait()["type"], "render")
        self.assertIn("process exited", events.get_nowait()["message"])


if __name__ == "__main__":
    unittest.main()
