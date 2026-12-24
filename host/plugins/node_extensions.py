"""Optional trusted local React commands, rendered as native provider answers."""

import json
import os
import queue
import selectors
import shutil
import subprocess
import threading
import time
from contextlib import suppress
from itertools import islice
from pathlib import Path

from extension_services import ExtensionServices
from PySide6.QtCore import QCoreApplication, QTimer

RUNTIME = Path(__file__).resolve().parents[2] / "extensions" / "runtime.mjs"
LIMIT = 262144


def discover(directories):
    """Bound directory entries, manifest bytes, commands and total returned rows."""
    rows, remaining = [], 200
    for directory in directories[:32]:
        try:
            base = Path(directory).expanduser()
            if (base / "package.json").is_file():
                manifests = [base / "package.json"]
            else:
                with os.scandir(base) as entries:
                    manifests = [
                        Path(entry.path) / "package.json"
                        for entry in islice(entries, 200)
                        if entry.is_dir()
                    ]
        except (OSError, ValueError, TypeError, RuntimeError):
            continue
        for manifest in manifests[:remaining]:
            remaining -= 1
            try:
                with manifest.open("rb") as stream:
                    raw = stream.read(65537)
                if len(raw) > 65536:
                    continue
                package = json.loads(raw)
                commands = package.get("commands", [])
                if not isinstance(package.get("name"), str) or not isinstance(
                    commands, list
                ):
                    continue
                for command in commands[:100]:
                    try:
                        row = discover_command(manifest, package["name"], command)
                        if row:
                            rows.append(row)
                        if len(rows) == 2000:
                            return rows
                    except (
                        OSError,
                        ValueError,
                        KeyError,
                        TypeError,
                        AttributeError,
                        RuntimeError,
                    ):
                        continue
            except (OSError, ValueError, TypeError, AttributeError, RuntimeError):
                continue
        if remaining <= 0:
            break
    return rows


def discover_command(manifest, name, command):
    if command.get("mode", "view") != "view":
        return None
    slug = command["name"]
    if not isinstance(slug, str) or not slug:
        return None
    source = command.get("source", "src/" + slug + ".tsx")
    entry = (manifest.parent / source).resolve()
    if not entry.is_relative_to(manifest.parent.resolve()) or not entry.is_file():
        return None
    return {
        "id": str(manifest.resolve()) + ":" + slug,
        "title": command.get("title", slug),
        "subtitle": name,
        "type_label": "Local Extension",
        "data": {
            "source": str(entry),
            "root": str(manifest.parent.resolve()),
            "name": name,
            "slug": slug,
        },
    }


def supervise(argv, initial, commands, events, stopped, timeout=15, responses=None):
    """Only worker thread touches pipes; GUI gets bounded, parsed frames."""
    process = None
    try:
        process = subprocess.Popen(
            argv,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            bufsize=0,
        )
        first = initial
        os.set_blocking(process.stdin.fileno(), False)
        outbound = b""
        pending, deadline, buffer = False, time.monotonic() + timeout, b""
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            while not stopped.is_set():
                if responses is not None and not outbound:
                    try:
                        payload = json.dumps(responses.get_nowait()).encode() + b"\n"
                        if len(payload) > LIMIT:
                            raise ValueError("Response frame exceeds limit")
                        outbound = payload
                    except queue.Empty:
                        pass
                if not pending and not outbound:
                    message, first = first, None
                    if message is None:
                        try:
                            message = commands.get_nowait()
                        except queue.Empty:
                            message = None
                    if message is not None:
                        payload = json.dumps(message).encode() + b"\n"
                        if len(payload) > LIMIT:
                            raise ValueError("Input frame exceeds limit")
                        outbound = payload
                        pending, deadline = True, time.monotonic() + timeout
                if outbound:
                    try:
                        written = os.write(process.stdin.fileno(), outbound)
                        outbound = outbound[written:]
                    except BlockingIOError:
                        pass
                if pending and time.monotonic() > deadline:
                    raise TimeoutError("Extension command timed out")
                if not selector.select(0.05):
                    continue
                chunk = os.read(process.stdout.fileno(), 65536)
                if not chunk:
                    raise RuntimeError("Extension process exited")
                buffer += chunk
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    if len(line) > LIMIT:
                        raise ValueError("Extension output exceeds limit")
                    frame = json.loads(line)
                    if not isinstance(frame, dict):
                        raise TypeError("Invalid extension frame")
                    if frame.get("type") == "done":
                        pending = False
                    elif frame.get("type") in (
                        "render",
                        "copy",
                        "open",
                        "error",
                        "request",
                        "toast",
                        "complete",
                    ):
                        events.put_nowait(frame)
                    else:
                        raise ValueError("Unknown extension frame")
                if len(buffer) > LIMIT:
                    raise ValueError("Extension output exceeds limit")
    except (OSError, ValueError, TypeError, RuntimeError, queue.Full) as error:
        if not stopped.is_set():
            try:
                events.put_nowait({"type": "error", "message": str(error)[:2000]})
            except queue.Full:
                # Make failure observable even after an output flood.
                with suppress(queue.Empty):
                    events.get_nowait()
                events.put_nowait(
                    {"type": "error", "message": "Extension output queue full"}
                )
    finally:
        if process is not None:
            if process.poll() is None:
                process.kill()
            process.wait()
            process.stdin.close()
            process.stdout.close()


class NodeExtensions:
    id = "node-extensions"

    def __init__(self, api):
        self.api = api
        self.services = ExtensionServices(api)
        self.responses = queue.Queue(maxsize=64)
        self.rows, self.active, self.error = [], None, ""
        self.commands = queue.Queue(maxsize=32)
        self.events = queue.Queue(maxsize=64)
        self.stopped = threading.Event()
        self.query = None
        self.view, self.search_revision = {}, 0
        self.discovered, self.discovery_key = [], None
        self.discovery_busy, self.discovery_at = False, 0
        self.discovery_generation = 0
        self.timer = QTimer()
        self.timer.setInterval(40)
        self.timer.timeout.connect(self.poll)
        app = QCoreApplication.instance()
        if app:
            app.aboutToQuit.connect(self.stop)

    def directories(self):
        directories = self.api.settings(self.id).get(
            "directories", [str(self.api.config_dir() / "extensions")]
        )
        if not isinstance(directories, list):
            raise TypeError("Extension directories must be a list")
        return tuple(value for value in directories[:32] if isinstance(value, str))

    def candidates(self):
        settings = self.api.settings(self.id)
        if settings.get("enabled") is not True:
            if self.active:
                self.stop()
            self.discovered, self.discovery_key = [], None
            self.discovery_generation += 1
            return []
        key = self.directories()
        if key != self.discovery_key:
            self.discovered, self.discovery_key, self.discovery_at = [], key, 0
            self.discovery_generation += 1
        if not self.discovery_busy and (
            not self.discovery_at or time.monotonic() - self.discovery_at > 5
        ):
            self.discovery_busy = True
            generation = self.discovery_generation

            def done(result):
                self.discovery_busy = False
                if (
                    self.api.settings(self.id).get("enabled") is True
                    and generation == self.discovery_generation
                    and key == self.discovery_key
                    and key == self.directories()
                ):
                    self.discovered = result if isinstance(result, list) else []
                    self.discovery_at = time.monotonic()
                self.api.changed()

            self.api.run_in_background(lambda: discover(key), done)
        return list(self.discovered)

    def answers(self, query):
        if not self.active:
            return []
        effective = "" if query == self.active.get("activation_query", "") else query
        if query != self.query:
            initial_activation = self.query is None and query == self.active.get(
                "activation_query", ""
            )
            self.query = query
            if not initial_activation:
                self.search_revision += 1
                self.view["searchText"] = effective
                self.send(
                    {
                        "type": "search",
                        "query": effective,
                        "revision": self.search_revision,
                    }
                )
        header = [
            {
                "id": "exit",
                "title": "Exit Extension / Back to Root",
                "subtitle": self.active["title"],
                "data": {"exit": True},
            }
        ]
        if self.error:
            return header + [
                {
                    "id": "error",
                    "title": "Extension failed",
                    "subtitle": self.error,
                    "data": {"error": True},
                }
            ]
        # Activating a root-search match must expose the new view immediately;
        # the launcher retains its previous query until the user edits it.
        needle = effective.casefold()
        rows = [
            row
            for row in self.rows
            if not self.view.get("filtering", True)
            or needle in (row["title"] + " " + row.get("subtitle", "")).casefold()
            or needle in row["data"].get("keywords", "").casefold()
        ]
        return header + rows

    def view_info(self):
        """Native header state; pending input wins over older render metadata."""
        if not self.active or self.error or not self.view:
            return {}
        return {
            **{
                key: self.view.get(key, "")
                for key in ("searchText", "searchBarPlaceholder", "navigationTitle")
            },
            **({"isLoading": True} if self.view.get("isLoading") is True else {}),
        }

    def actions_for(self, candidate):
        data = candidate.get("data") or {}
        if data.get("exit"):
            return [{"id": "exit", "title": "Exit Extension"}]
        if data.get("error"):
            return [{"id": "restart", "title": "Restart Extension"}]
        if "actions" in data:
            return data["actions"]
        return [{"id": "launch", "title": "Open Local Extension"}]

    def perform(self, candidate, action, ctx):
        if self.api.settings(self.id).get("enabled") is not True:
            return {
                "toast": {"style": "failure", "title": "Local extensions are disabled"}
            }
        if action == "exit":
            self.stop()
            self.api.changed()
        elif action in ("launch", "restart"):
            target = self.active if action == "restart" else candidate
            if target:
                self.launch({**target, "activation_query": ctx.get("query", "")})
        elif self.active and action in {a["id"] for a in self.actions_for(candidate)}:
            self.send({"type": "action", "id": action})
        else:
            return None
        return {"close": False, "visit": action == "launch"}

    def launch(self, candidate):
        self.stop()
        self.active, self.error, self.query = candidate, "", None
        self.commands, self.events = queue.Queue(maxsize=32), queue.Queue(maxsize=64)
        self.responses = queue.Queue(maxsize=64)
        self.stopped = threading.Event()
        settings = self.api.settings(self.id)
        data = candidate["data"]
        initial = {
            "type": "start",
            "source": data["source"],
            "root": data.get("root", str(Path(data["source"]).parent.parent)),
            "preferences": settings.get("preferences", {}).get(data["name"], {}),
            "extensionId": data.get("root", data["name"]),
            "storageDir": str(self.api.data_dir() / "extension-storage"),
            "commandName": data.get("slug", "main"),
            "commandMode": data.get("mode", "view"),
        }
        argv = [shutil.which("node") or "node", str(RUNTIME)]
        commands, events, stopped = self.commands, self.events, self.stopped
        responses = self.responses
        self.api.run_in_background(
            lambda: supervise(
                argv, initial, commands, events, stopped, responses=responses
            )
        )
        self.timer.start()
        self.api.changed()

    def stop(self):
        self.stopped.set()
        self.timer.stop()
        self.active, self.rows, self.error = None, [], ""
        self.view, self.search_revision = {}, 0
        self.events = queue.Queue(maxsize=64)

    def send(self, message):
        if self.error:
            return
        try:
            self.commands.put_nowait(message)
        except queue.Full:
            self.fail("Extension input queue full")

    def fail(self, message):
        self.error, self.rows = str(message)[:2000], []
        self.stopped.set()
        self.timer.stop()
        self.api.notify("failure", "Local extension failed: " + self.error)
        self.api.changed()

    def poll(self):
        if self.api.settings(self.id).get("enabled") is not True:
            self.stop()
            self.discovered, self.discovery_key = [], None
            self.discovery_generation += 1
            self.api.changed()
            return
        if self.error:
            return
        for _ in range(64):
            try:
                frame = self.events.get_nowait()
            except queue.Empty:
                return
            try:
                kind = frame["type"]
                if kind == "request":
                    identity = frame["id"]
                    if not isinstance(identity, str) or len(identity) > 128:
                        raise ValueError("Invalid request identity")
                    responses, stopped = self.responses, self.stopped

                    def reply(
                        data=None,
                        error=None,
                        identity=identity,
                        responses=responses,
                        stopped=stopped,
                    ):
                        if stopped.is_set():
                            return
                        try:
                            responses.put_nowait(
                                {
                                    "type": "response",
                                    "id": identity,
                                    "ok": error is None,
                                    "data": data,
                                    "error": error,
                                }
                            )
                        except queue.Full:
                            self.fail("Extension response queue full")

                    self.services.request(frame["method"], frame["args"], reply)
                elif kind == "toast":
                    self.services.toast(frame)
                elif kind == "complete":
                    self.stop()
                    self.api.changed()
                    return
                elif kind == "error":
                    self.fail(frame["message"])
                    return
                if kind == "render":
                    view = frame.get("view", {})
                    if not isinstance(view, dict):
                        raise TypeError("Invalid view metadata")
                    if view.get("revision", 0) < self.search_revision:
                        view = {**view, "searchText": self.view.get("searchText", "")}
                    self.view = view
                    rows = frame["rows"]
                    if not isinstance(rows, list) or len(rows) > 500:
                        raise ValueError("Invalid render rows")
                    if any(
                        not isinstance(row, dict)
                        or not isinstance(row.get("keywords", ""), str)
                        for row in rows
                    ):
                        raise TypeError("Invalid render row or keywords")
                    self.rows = [
                        {
                            "id": row["id"],
                            "title": row["title"],
                            "subtitle": row.get("subtitle", ""),
                            "section": row.get("section", ""),
                            "icon": row.get("icon", ""),
                            "data": {
                                "actions": row["actions"],
                                "keywords": row.get("keywords", ""),
                            },
                        }
                        for row in rows
                    ]
                    self.api.changed()
                elif kind == "copy":
                    self.api.copy(frame["text"])
                elif kind == "open":
                    from urllib.parse import urlsplit

                    if urlsplit(frame["url"]).scheme not in ("http", "https"):
                        raise ValueError("Only HTTP(S) browser actions supported")
                    self.api.run_in_background(
                        lambda url=frame["url"]: subprocess.run(
                            ["xdg-open", url],
                            timeout=15,
                            check=False,
                            stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                        ),
                        lambda result: (
                            self.api.notify("failure", "Could not open extension URL")
                            if isinstance(result, Exception) or result.returncode != 0
                            else None
                        ),
                    )
            except (KeyError, TypeError, ValueError, RuntimeError) as error:
                self.fail("Extension event failed: " + str(error))
                return


def register(api):
    api.add_provider(NodeExtensions(api))
