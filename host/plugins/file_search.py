"""Opt-in, bounded filename indexing; filesystem and process work stays off Qt."""

import fnmatch
import os
import subprocess
import time
from pathlib import Path

from PySide6.QtCore import QTimer

DEFAULT_EXCLUDES = ("node_modules", ".git", ".cache", "__pycache__")


def configuration(raw):
    """Keep good siblings; no filesystem access while reading live settings."""
    raw = raw if isinstance(raw, dict) else {}
    warnings = []

    def strings(key, default, limit):
        value = raw.get(key, default)
        if not isinstance(value, list):
            warnings.append(key)
            return tuple(default)
        valid = []
        for item in value[:limit]:
            if isinstance(item, str) and item.strip() and "\0" not in item:
                valid.append(item)
            else:
                warnings.append(key)
        if len(value) > limit:
            warnings.append(key)
        return tuple(dict.fromkeys(valid))

    def number(key, default, minimum, maximum):
        value = raw.get(key, default)
        if type(value) is not int or not minimum <= value <= maximum:
            warnings.append(key)
            return default
        return value

    roots = strings("roots", [], 64)
    if raw.get("enabled", True) is False:
        roots = ()
    excludes = strings("excludes", list(DEFAULT_EXCLUDES), 128)
    hidden = raw.get("include_hidden", False)
    if type(hidden) is not bool:
        hidden = False
        warnings.append("include_hidden")
    config = (
        roots,
        excludes,
        hidden,
        number("max_files", 10000, 1, 50000),
        number("max_entries", 100000, 1, 500000),
        number("refresh_seconds", 60, 5, 3600),
    )
    return config, bool(warnings)


def scan(config):
    """Return a bounded snapshot, with partial failures and truncation explicit."""
    roots, excludes, hidden, max_files, max_entries, _ = config
    rows, seen, visited = [], set(), set()
    errors, entries, limited = 0, 0, False
    deadline = time.monotonic() + 10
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
                try:
                    with os.scandir(directory) as children:
                        for entry in children:
                            entries += 1
                            if entries > max_entries or time.monotonic() >= deadline:
                                limited = True
                                break
                            path = Path(entry.path)
                            relative = path.relative_to(base).as_posix()
                            if (
                                (not hidden and entry.name.startswith("."))
                                or any(
                                    fnmatch.fnmatchcase(entry.name, pattern)
                                    or fnmatch.fnmatchcase(relative, pattern)
                                    for pattern in excludes
                                )
                                or entry.is_symlink()
                            ):
                                continue
                            try:
                                if entry.is_dir(follow_symlinks=False):
                                    pending.append(path)
                                elif entry.is_file(follow_symlinks=False):
                                    absolute = str(path)
                                    if absolute in seen:
                                        continue
                                    seen.add(absolute)
                                    rows.append(
                                        {
                                            "id": absolute,
                                            "title": entry.name,
                                            "subtitle": str(path.parent),
                                            "keywords": [absolute],
                                            "type_label": "File",
                                            "category": "files",
                                            "root": "searching",
                                            "data": {"path": absolute},
                                        }
                                    )
                                    if len(rows) >= max_files:
                                        limited = True
                                        break
                            except OSError:
                                errors += 1
                except OSError:
                    errors += 1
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
        return [{"id": "files", "title": "Files"}]

    def actions_for(self, candidate):
        return [
            {"id": "open", "title": "Open File"},
            {"id": "reveal", "title": "Reveal in File Manager"},
            {"id": "copy", "title": "Copy Absolute Path"},
        ]

    def perform(self, candidate, action, ctx):
        if action not in ("open", "reveal", "copy"):
            return None
        self.refresh()
        path = candidate.get("id")
        if (
            not isinstance(path, str)
            or path not in self.paths
            or candidate.get("data") != {"path": path}
        ):
            return {
                "toast": {
                    "style": "failure",
                    "title": "File index changed; search again",
                }
            }

        def work():
            if action == "copy":
                argv, payload = ["xclip", "-selection", "clipboard"], path.encode()
            else:
                target = Path(path).parent if action == "reveal" else Path(path)
                argv, payload = ["xdg-open", target.as_uri()], None
            result = subprocess.run(
                argv,
                input=payload,
                **({} if payload is not None else {"stdin": subprocess.DEVNULL}),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=15,
                check=False,
            )
            return result.returncode == 0

        def done(result):
            if result is not True:
                self.api.notify("failure", "Could not " + action + " file path")
            elif action == "copy":
                self.api.notify("success", "Copied absolute path")

        self.api.run_in_background(work, done)
        return {"close": True, "visit": True}


def register(api):
    api.add_provider(FileSearch(api))
