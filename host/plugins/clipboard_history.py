"""Opt-in, text-only Qt clipboard history. No subprocesses or paste injection."""

import json
import math
import os
import re
import tempfile
import time
import uuid

from PySide6.QtCore import QFileSystemWatcher, QTimer
from PySide6.QtGui import QClipboard, QGuiApplication


class ClipboardHistory:
    id = "clipboard-history"

    def __init__(self, api):
        self.api, self.rows, self.settings = api, [], {}
        self.clipboard = None
        self.busy, self.pending, self.loaded = False, False, False
        self.loading = False
        self.errors = set()
        self.generation, self.copying, self.load_failed = 0, None, False
        self.path = api.data_dir() / "clipboard-history.json"
        self.timer = QTimer()
        self.timer.setInterval(60_000)
        self.timer.timeout.connect(self.expire)
        self.reload_timer = QTimer()
        self.reload_timer.setSingleShot(True)
        self.reload_timer.setInterval(250)
        self.reload_timer.timeout.connect(self.refresh)
        self.watcher = QFileSystemWatcher()
        directory = api.config_dir()
        if directory.exists():
            self.watcher.addPath(str(directory))
        self.watcher.directoryChanged.connect(self.config_changed)
        self.watcher.fileChanged.connect(self.config_changed)
        self.refresh()

    def error(self, message):
        if message not in self.errors:
            self.errors.add(message)
            self.api.notify("failure", "Clipboard History: " + message)

    def stop(self):
        self.timer.stop()
        if self.clipboard is not None:
            self.clipboard.changed.disconnect(self.capture)
            self.clipboard = None

    def config_changed(self, *_):
        self.stop()
        self.reload_timer.start()

    def refresh(self):
        if self.reload_timer.isActive():
            return
        raw = self.api.settings(self.id)
        raw = raw if isinstance(raw, dict) else {}
        settings = {
            key: raw.get(key) is True for key in ("capture", "persist", "selection")
        }
        settings["enabled"] = raw.get("enabled", True) is True
        valid = True
        for key, default, maximum in (
            ("max_items", 100, 1000),
            ("max_bytes", 1048576, 8388608),
            ("max_item_bytes", 65536, 1048576),
            ("retention_days", 7, 365),
        ):
            value = raw.get(key, default)
            if type(value) is not int or not 1 <= value <= maximum:
                self.error("Invalid " + key + "; capture paused")
                valid = False
                value = default
            settings[key] = value
        patterns = raw.get("excluded_patterns", [])
        if (
            not isinstance(patterns, list)
            or len(patterns) > 100
            or any(not isinstance(p, str) or len(p) > 256 for p in patterns)
        ):
            patterns, valid = [], False
        try:
            # Literal substrings, not regex: avoids catastrophic backtracking on the UI thread.
            settings["patterns"] = tuple(p.casefold() for p in patterns)
        except (TypeError, AttributeError):
            valid = False
        if not valid:
            self.error("Invalid configuration; capture paused")
        settings["active"] = valid and settings["enabled"] and settings["capture"]
        changed = settings != self.settings
        self.settings = settings
        config = self.api.config_dir() / "config.yaml"
        if config.exists() and str(config) not in self.watcher.files():
            self.watcher.addPath(str(config))
        if not settings["active"]:
            self.stop()
            return
        app = QGuiApplication.instance()
        if not isinstance(app, QGuiApplication):
            self.error("A Qt GUI application is required")
            return
        if self.clipboard is None:
            self.clipboard = app.clipboard()
            self.clipboard.changed.connect(self.capture)
        self.timer.start()
        if settings["persist"] and not self.loaded:
            self.loaded = True
            self.loading = True
            generation = self.generation
            self.api.run_in_background(
                self.read, lambda result: self.received(result, generation)
            )
        if changed:
            self.expire()

    def bounded(self, rows):
        out, seen, size = [], set(), 0
        now = time.time()
        for row in rows:
            if not isinstance(row, dict):
                continue
            text, stamp = row.get("text"), row.get("time")
            if not isinstance(text, str) or type(stamp) not in (int, float):
                continue
            if (
                abs(stamp) > 1e15
                or not math.isfinite(stamp)
                or not now - self.settings["retention_days"] * 86400 <= stamp <= now
            ):
                continue
            if len(text) > self.settings["max_item_bytes"]:
                continue
            count = len(text.encode("utf-8", errors="replace"))
            folded = text.casefold()
            if (
                not text.strip()
                or text in seen
                or count > self.settings["max_item_bytes"]
                or any(p in folded for p in self.settings["patterns"])
            ):
                continue
            if size + count > self.settings["max_bytes"]:
                continue
            seen.add(text)
            size += count
            out.append({"id": uuid.uuid4().hex, "text": text, "time": stamp})
            if len(out) >= self.settings["max_items"]:
                break
        return out

    def expire(self):
        rows = self.bounded(self.rows)
        # Preserve opaque IDs for displayed snapshots and pending confirmations.
        ids = {r["text"]: r["id"] for r in self.rows}
        for row in rows:
            row["id"] = ids[row["text"]]
        if rows != self.rows:
            self.rows = rows
            self.save()
            self.api.changed()

    def capture(self, mode):
        if self.reload_timer.isActive():
            return
        self.refresh()
        if self.clipboard is None or mode not in (
            (QClipboard.Clipboard, QClipboard.Selection)
            if self.settings["selection"]
            else (QClipboard.Clipboard,)
        ):
            return
        try:
            mime = self.clipboard.mimeData(mode)
            if (
                mime is None
                or not mime.hasText()
                or any(
                    re.search("password|concealed|sensitive", name, re.IGNORECASE)
                    for name in mime.formats()
                )
            ):
                return
            text = mime.text()
            if text == self.copying:
                return
            self.copying = None
            if self.rows and self.rows[0]["text"] == text:
                return
            rows = self.bounded([{"text": text, "time": time.time()}] + self.rows)
            if [r["text"] for r in rows] == [r["text"] for r in self.rows]:
                return
            self.rows = rows
            self.save()
            self.api.changed()
        except (RuntimeError, ValueError):
            self.error("Could not read clipboard")

    def read(self):
        try:
            if self.path.stat().st_size > 64 * 1024 * 1024:
                raise ValueError()
            with self.path.open("rb") as stream:
                content = stream.read(64 * 1024 * 1024 + 1)
            if len(content) > 64 * 1024 * 1024:
                raise ValueError()
            rows = json.loads(content)
            if not isinstance(rows, list):
                raise TypeError()
            return self.bounded(rows)
        except FileNotFoundError:
            return []

    def received(self, result, generation):
        self.loading = False
        if generation != self.generation:
            self.save()
            return
        if isinstance(result, Exception):
            self.load_failed = True
            self.error("Could not load history; file left unchanged")
            return
        if not self.settings["active"] or not self.settings["persist"]:
            return
        self.rows = self.bounded(self.rows + result)
        self.save()
        self.api.changed()

    def save(self):
        if (
            self.load_failed
            or not self.settings.get("persist")
            or not self.settings.get("active")
        ):
            return
        if self.busy or self.loading:
            self.pending = True
            return
        self.busy = True
        rows = [dict(r) for r in self.rows]

        def work():
            if not self.settings.get("persist") or not self.settings.get("active"):
                return
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, name = tempfile.mkstemp(prefix=".clipboard-", dir=self.path.parent)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as stream:
                    os.fchmod(stream.fileno(), 0o600)
                    json.dump(rows, stream, ensure_ascii=True)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(name, self.path)
            finally:
                if os.path.exists(name):
                    os.unlink(name)

        def done(result):
            self.busy = False
            if isinstance(result, Exception):
                self.error("Could not save history")
            if self.pending:
                self.pending = False
                self.save()

        self.api.run_in_background(work, done)

    def candidates(self):
        self.refresh()
        if not self.settings["active"]:
            return []
        return [
            {
                "id": r["id"],
                "title": r["text"][:160],
                "keywords": [r["text"]],
                "subtitle": "Clipboard History",
                "type_label": "Clipboard",
                "root": "searching",
            }
            for r in self.rows
        ] + [{"id": "clear", "title": "Clear Clipboard History"}]

    def actions_for(self, candidate):
        if candidate["id"] == "clear":
            return [{"id": "clear", "title": "Clear History"}]
        return [
            {"id": "copy", "title": "Copy"},
            {"id": "delete", "title": "Delete"},
            {"id": "clear", "title": "Clear History"},
        ]

    def perform(self, candidate, action, ctx):
        self.refresh()
        if not self.settings["active"]:
            return {
                "toast": {"style": "failure", "title": "Clipboard capture is disabled"}
            }
        if action in ("delete", "clear"):
            if ctx.get("confirmed") is not True:
                return {
                    "prompt": {
                        "kind": "confirmation",
                        "title": "Delete clipboard history?",
                    }
                }
            self.generation += 1
            self.load_failed = False
            self.rows = (
                []
                if action == "clear"
                else [r for r in self.rows if r["id"] != candidate["id"]]
            )
            self.save()
            self.api.changed()
            return {"toast": {"style": "success", "title": "History deleted"}}
        if action != "copy":
            return None
        row = next((r for r in self.rows if r["id"] == candidate["id"]), None)
        if row is None or self.clipboard is None:
            return {
                "toast": {
                    "style": "failure",
                    "title": "Clipboard item is no longer available",
                }
            }
        try:
            # Signal may be delivered synchronously: disconnect to avoid recording our own copy.
            self.clipboard.changed.disconnect(self.capture)
            self.copying = row["text"]
            self.clipboard.setText(row["text"], QClipboard.Clipboard)
        except RuntimeError:
            return {
                "toast": {"style": "failure", "title": "Could not copy clipboard item"}
            }
        finally:
            self.clipboard.changed.connect(self.capture)
        return {"close": True, "hud": "Copied clipboard item"}


def register(api):
    api.add_provider(ClipboardHistory(api))
