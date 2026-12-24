"""Opt-in, bounded filename indexing; filesystem and process work stays off Qt."""

import os
import subprocess
import time
from pathlib import Path

from PySide6.QtCore import QTimer

try:
    from native import invoke
except ModuleNotFoundError:
    from host.native import invoke

DEFAULT_EXCLUDES = ("node_modules", ".git", ".cache", "__pycache__")
BATCH_SIZE = 128


def configuration(raw):
    settings = invoke("files", {"op": "config", "settings": raw})
    return (
        tuple(settings["roots"]),
        tuple(settings["excludes"]),
        settings["include_hidden"],
        settings["max_files"],
        settings["max_entries"],
        settings["refresh_seconds"],
    ), settings["invalid"]


def scan(config):
    """Return a bounded snapshot, with partial failures and truncation explicit."""
    roots, excludes, hidden, max_files, max_entries, _ = config
    rows, seen, visited = [], set(), set()
    errors, entries, limited = 0, 0, False
    deadline = time.monotonic() + 10

    def collect():
        if not batch:
            return False
        result = invoke(
            "files",
            {
                "op": "batch",
                "batch": {
                    "base": str(base),
                    "directory": str(directory),
                    "hidden": hidden,
                    "excludes": excludes,
                    "entries": batch,
                },
            },
        )
        batch.clear()
        pending.extend(Path(path) for path in result["directories"])
        for row in result["rows"]:
            if row["id"] not in seen:
                seen.add(row["id"])
                rows.append(row)
                if len(rows) == max_files:
                    return True
        return False

    for root in roots:
        try:
            base = Path(root).expanduser()
            if not base.is_absolute():
                errors += 1
                continue
            base = Path(os.path.abspath(base))
            if any(p.is_symlink() for p in (base, *base.parents)):
                errors += 1
                continue
            if not base.is_dir():
                errors += 1
                continue
            pending = [base]
            while pending and not limited:
                directory = pending.pop()
                if directory in visited:
                    continue
                visited.add(directory)
                batch = []
                try:
                    with os.scandir(directory) as children:
                        for entry in children:
                            entries += 1
                            if entries > max_entries or time.monotonic() >= deadline:
                                limited = True
                                break
                            try:
                                if entry.is_symlink():
                                    continue
                                is_dir = entry.is_dir(follow_symlinks=False)
                                if not is_dir and not entry.is_file(
                                    follow_symlinks=False
                                ):
                                    continue
                                # Skip non-UTF-8 filenames instead of corrupting their paths.
                                entry.name.encode("utf-8")
                                batch.append({"name": entry.name, "directory": is_dir})
                                if len(batch) >= BATCH_SIZE and collect():
                                    limited = True
                                    break
                            except (OSError, UnicodeError):
                                errors += 1
                except OSError:
                    errors += 1
                if collect():
                    limited = True
        except (OSError, ValueError, RuntimeError):
            errors += 1
        if limited:
            break
    return rows, errors, limited


class FileSearch:
    id = "file-search"

    def __init__(self, api):
        self.api = api
        self.rows = []
        self.paths = set()
        self.config = None
        self.generation = 0
        self.running = False
        self.last_scan = float("-inf")
        self.status = set()
        self.timer = QTimer()
        self.timer.setInterval(5000)
        self.timer.timeout.connect(self.refresh)
        self.timer.start()
        self.refresh()

    def refresh(self):
        config, invalid = configuration(self.api.settings(self.id))
        if config != self.config:
            self.config = config
            self.generation += 1
            self.rows, self.paths = [], set()
            self.last_scan = float("-inf")
            if self.generation > 1:
                self.api.changed()
        if invalid:
            self.report("Some file-search settings were ignored; check configuration")
        if self.running or time.monotonic() - self.last_scan < config[-1]:
            return
        if not config[0]:
            return
        self.running = True
        generation = self.generation

        def done(result):
            self.running = False
            current, _ = configuration(self.api.settings(self.id))
            if current != config or generation != self.generation:
                self.refresh()
                self.api.changed()
                return
            self.last_scan = time.monotonic()
            if isinstance(result, Exception):
                self.report("File indexing failed (" + type(result).__name__ + ")")
                return
            self.rows, errors, limited = result
            self.paths = {row["id"] for row in self.rows}
            message = ""
            if errors:
                message = (
                    f"File indexing skipped {errors} inaccessible roots or entries"
                )
            if limited:
                message += ("; " if message else "") + "File index limit reached"
            if message:
                self.report(message)
            elif not invalid:
                self.status.clear()
            self.api.changed()

        self.api.run_in_background(lambda: scan(config), done)

    def report(self, message):
        if message not in self.status:
            self.status.add(message)
            self.api.notify("failure", message)

    def candidates(self):
        self.refresh()
        return self.rows

    def filters(self):
        return invoke("files", {"op": "filters"})

    def actions_for(self, candidate):
        return invoke("files", {"op": "actions"})

    def perform(self, candidate, action, ctx):
        self.refresh()
        path = candidate.get("id")
        result = invoke(
            "files",
            {
                "op": "perform",
                "action": action,
                "path": path if isinstance(path, str) and path in self.paths else "",
                "data": candidate.get("data"),
            },
        )
        if not result or "toast" in result:
            return result
        if action == "copy":
            try:
                self.api.copy(path)
            except RuntimeError:
                return {
                    "toast": {"style": "failure", "title": "Could not copy file path"}
                }
            return result

        uri = result.pop("uri")

        def work():
            process = subprocess.run(
                ["xdg-open", uri],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=15,
                check=False,
            )
            return process.returncode == 0

        def done(result):
            if result is not True:
                self.api.notify("failure", "Could not " + action + " file path")

        self.api.run_in_background(work, done)
        return result


def register(api):
    api.add_provider(FileSearch(api))
