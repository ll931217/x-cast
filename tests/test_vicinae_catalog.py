"""Execute only reviewed, external catalog sources against an inert JSONL host."""

import hashlib
import json
import os
import queue
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "extensions/runtime.mjs"
SOURCE = Path(os.environ.get("X_CAST_VICINAE_SOURCE", "/nonexistent-vicinae-source"))
PIN = "0e3953058fb787d2a96e5ac0cec462440c07cd07"
HASHES = {
    "kaomojis": "f41fefb4bbd94dc5d0265c3376e0dba01142f206c03664f1bc233836bca5e81a",
    "case-converter": "57ab8ca6aa5a8236357df5662556b6c0fe9f933d457fa9970d85650d0d14bc39",
    "spongebob-text-transformer": "e1dc5bd4d7ec184e9238f9da76ae6480f5ff26d042fa6cb381163525749c71d4",
}
NODE_READY = bool(shutil.which("node")) and all(
    (RUNTIME.parent / "node_modules" / package).is_dir()
    for package in ("react", "react-reconciler", "esbuild")
)


def git(*args):
    return subprocess.check_output(
        ["git", "-C", str(SOURCE), *args], text=True, stdin=subprocess.DEVNULL
    ).strip()


def source_hash(name):
    digest = hashlib.sha256()
    for filename in git("ls-files", f"extensions/{name}").splitlines():
        digest.update(filename.encode() + b"\0")
        digest.update((SOURCE / filename).read_bytes() + b"\0")
    return digest.hexdigest()


class InertHost:
    """No native APIs: only synthetic clipboard data and recorded host requests."""

    def __init__(self, test, directory, storage, command, preferences):
        self.test = test
        self.closed = False
        self.frames = []
        self.requests = []
        self.rows = []
        self.view = {}
        self.clipboard = "Hello World\nSecond Line"
        self.pending = queue.Queue()
        # unittest owns this context until all host processes have been cleaned up.
        self.stderr = test.enterContext(tempfile.TemporaryFile(mode="w+t"))  # noqa: SIM115
        self.process = subprocess.Popen(
            [shutil.which("node"), str(RUNTIME)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=self.stderr,
            text=True,
            bufsize=1,
            cwd=storage,
            env={
                "PATH": os.environ.get("PATH", ""),
                "HOME": str(storage),
                "XDG_CONFIG_HOME": str(storage),
                "XDG_DATA_HOME": str(storage),
                "XDG_CACHE_HOME": str(storage),
            },
        )
        test.addCleanup(self.close)
        self.reader = threading.Thread(target=self.read, daemon=True)
        self.reader.start()
        self.send(
            type="start",
            source=str(directory / "src" / f"{command}.tsx"),
            root=str(directory),
            extensionId=directory.name,
            storageDir=str(storage),
            commandName=command,
            commandMode="view",
            preferences=preferences,
        )

    def read(self):
        for line in self.process.stdout:
            try:
                self.pending.put(json.loads(line))
            except ValueError:
                self.pending.put({"type": "error", "message": "Invalid JSONL output"})
        self.pending.put({"type": "eof"})

    def send(self, **frame):
        self.process.stdin.write(json.dumps(frame) + "\n")
        self.process.stdin.flush()

    def service(self, frame):
        self.requests.append(frame)
        method, args = frame["method"], frame["args"]
        response = {"type": "response", "id": frame["id"], "ok": True, "data": None}
        if method == "clipboard.readText":
            response["data"] = self.clipboard
        elif method == "clipboard.copy":
            self.test.assertIsInstance(args["text"], str)
        elif method == "clipboard.paste":
            response["ok"] = False
            response["error"] = "Paste blocked by offline compatibility test host"
        elif method in {"ui.toast", "ui.hud", "ui.close", "ui.popToRoot"}:
            pass  # Recorded only; no window, clipboard, or native notification touched.
        else:
            self.test.fail(f"Unreviewed host request blocked: {method}")
        self.send(**response)

    def wait(self, predicate, allow_error=False):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if predicate():
                return
            try:
                frame = self.pending.get(timeout=0.1)
            except queue.Empty:
                continue
            self.frames.append(frame)
            kind = frame["type"]
            if kind == "request":
                self.service(frame)
            elif kind == "render":
                self.rows, self.view = frame["rows"], frame["view"]
            elif kind == "error" and not allow_error:
                self.test.fail(frame["message"])
            elif kind == "eof":
                self.stderr.seek(0)
                self.test.fail(
                    f"Runtime exited unexpectedly: {self.stderr.read()[-2000:]}"
                )
        self.test.fail(
            f"Expected catalog behavior not observed; frames: {self.frames[-3:]}"
        )

    def action(self, row, title=None, index=None):
        action = (
            row["actions"][index]
            if index is not None
            else next(action for action in row["actions"] if action["title"] == title)
        )
        self.send(type="action", id=action["id"])

    def copied(self, text):
        return any(
            frame["method"] == "clipboard.copy" and frame["args"].get("text") == text
            for frame in self.requests
        )

    def close(self):
        if self.closed:
            return
        self.closed = True
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=3)
        self.reader.join(timeout=3)
        self.process.stdin.close()
        self.process.stdout.close()
        self.stderr.close()


@unittest.skipUnless(NODE_READY, "Install optional extensions runtime dependencies")
@unittest.skipUnless(
    (SOURCE / "extensions/kaomojis/src/kaomoji.tsx").is_file(),
    "Set X_CAST_VICINAE_SOURCE to the pinned external Vicinae extensions clone",
)
class CatalogCompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.assertEqual(git("rev-parse", "HEAD"), PIN)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.storage = Path(self.temp.name)

    def host(self, name, command=None, preferences=None):
        self.assertEqual(
            source_hash(name), HASHES[name], "Source differs from reviewed pin"
        )
        self.addCleanup(lambda: self.assertEqual(source_hash(name), HASHES[name]))
        directory = SOURCE / "extensions" / name
        if preferences is None:
            manifest = json.loads((directory / "package.json").read_text())
            preferences = {
                entry["name"]: entry["default"]
                for entry in manifest.get("preferences", [])
                if "default" in entry
            }
        return InertHost(self, directory, self.storage, command or name, preferences)

    def test_kaomojis_search_copy_favorites_survive_process_restart(self):
        host = self.host("kaomojis", "kaomoji")
        host.wait(lambda: len(host.rows) > 2)
        favorite = host.rows[1]["title"]
        self.assertEqual(host.rows[0]["section"], "All Kaomojis")
        host.action(host.rows[1], "Copy Kaomoji")
        host.wait(lambda: host.copied(favorite))
        host.action(host.rows[1], "Add to Favorites")
        host.wait(lambda: host.rows[0]["section"] == "★ Favorites (1)")
        self.assertEqual(host.rows[0]["title"], favorite)
        host.send(type="search", query=favorite)
        host.wait(lambda: len(host.rows) == 1 and host.view["searchText"] == favorite)
        self.assertEqual(host.rows[0]["title"], favorite)
        host.close()
        restarted = self.host("kaomojis", "kaomoji")
        restarted.wait(
            lambda: restarted.rows and restarted.rows[0]["section"] == "★ Favorites (1)"
        )
        self.assertEqual(restarted.rows[0]["title"], favorite)
        restarted.action(restarted.rows[0], "Remove from Favorites")
        restarted.wait(
            lambda: all(row["section"] == "All Kaomojis" for row in restarted.rows)
        )
        restarted.close()
        clean = self.host("kaomojis", "kaomoji")
        clean.wait(lambda: len(clean.rows) > 2)
        self.assertTrue(all(row["section"] == "All Kaomojis" for row in clean.rows))

    def test_spongebob_search_transforms_copy_and_paste_is_explicitly_blocked(self):
        host = self.host("spongebob-text-transformer")
        host.wait(lambda: bool(host.rows))
        self.assertEqual(host.rows[0]["title"].lower(), "spongebob text transformer")
        query = "TeSt 123, MiXeD!"
        host.send(type="search", query=query)
        host.wait(lambda: host.rows[0]["title"].lower() == query.lower())
        row = host.rows[0]
        self.assertEqual(len(row["title"]), len(query))
        self.assertTrue(
            all(a.lower() == b.lower() for a, b in zip(row["title"], query))
        )
        self.assertEqual(
            row["icon"],
            str(SOURCE / "extensions/spongebob-text-transformer/assets/spongebob.jpg"),
        )
        host.action(row, index=0)
        host.wait(lambda: host.copied(row["title"]))
        host.action(row, index=1)
        host.wait(
            lambda: any(
                frame["type"] == "error" and "Paste blocked" in frame["message"]
                for frame in host.frames
            ),
            allow_error=True,
        )
        self.assertTrue(
            any(frame["method"] == "clipboard.paste" for frame in host.requests)
        )

    def test_case_converter_seed_clipboard_copy_and_pinned_cache_restart(self):
        directory = SOURCE / "extensions/case-converter"
        packages = ("change-case", "title-case", "sponge-case", "swap-case")
        missing = [
            package
            for package in packages
            if not any(
                (base / "node_modules" / package).is_dir()
                for base in (directory, SOURCE, RUNTIME.parent)
            )
        ]
        if missing:
            self.skipTest(
                "Optional external Case Converter dependencies absent: "
                + ", ".join(missing)
            )
        manifest = json.loads((directory / "package.json").read_text())
        preferences = {
            entry["name"]: entry["default"]
            for entry in manifest["preferences"]
            if "default" in entry
        }
        preferences.update(source="clipboard", action="copy", popToRoot=False)
        host = self.host("case-converter", preferences=preferences)
        expected = "hello_world\nsecond_line"
        host.wait(
            lambda: any(
                row["title"] == "Snake Case" and row["subtitle"] == expected
                for row in host.rows
            )
        )
        row = next(row for row in host.rows if row["title"] == "Snake Case")
        host.action(row, "Pin Case")
        host.wait(
            lambda: any(
                row["title"] == "Snake Case" and row["section"] == "Pinned"
                for row in host.rows
            )
        )
        row = next(row for row in host.rows if row["title"] == "Snake Case")
        host.action(row, "Copy to Clipboard")
        host.wait(
            lambda: (
                host.copied(expected)
                and any(frame["method"] == "ui.close" for frame in host.requests)
            )
        )
        self.assertTrue(
            any(frame["method"] == "clipboard.readText" for frame in host.requests)
        )
        host.close()
        restarted = self.host("case-converter", preferences=preferences)
        restarted.wait(
            lambda: any(
                row["title"] == "Snake Case"
                and row["section"] == "Pinned"
                and row["subtitle"] == expected
                for row in restarted.rows
            )
        )


if __name__ == "__main__":
    unittest.main()
