"""Opt-in, text-only Qt clipboard history. Only metadata crosses the policy bridge."""

import json
import math
import os
import tempfile
import time
import uuid

from PySide6.QtCore import QFileSystemWatcher, QTimer
from PySide6.QtGui import QClipboard, QGuiApplication

try:
    from native import invoke
except ModuleNotFoundError:
    from host.native import invoke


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
        was_active = self.settings.get("active")
        raw = self.api.settings(self.id)
        raw = raw if isinstance(raw, dict) else {}
        try:
            settings = invoke("clipboard", {"op": "settings", "raw": raw})
        except (OSError, TypeError, RuntimeError, ValueError):
            self.stop()
            self.settings = {"active": False, "persist": False}
            if was_active:
                self.api.changed()
            self.error("Invalid configuration; capture paused")
            return
        for message in settings["errors"]:
            self.error(message)
        settings["patterns"] = [p.casefold() for p in settings["patterns"]]
        changed = settings != self.settings
        self.settings = settings
        config = self.api.config_dir() / "config.yaml"
        if config.exists() and str(config) not in self.watcher.files():
            self.watcher.addPath(str(config))
        if not settings["active"]:
            self.stop()
            if was_active:
                self.api.changed()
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
        if was_active is False:
            self.api.changed()

    def bounded(self, rows):
        # The retention policy only needs metadata. Use ephemeral equality keys for
        # deduplication and Python's full Unicode casefold for exclusions.
        settings = self.settings
        if not settings["active"]:
            return []
        # A 64 MiB history file can contain millions of short or invalid
        # rows. Compact each batch together with survivors of prior batches.
        now = time.time()
        kept = []
        for offset in range(0, len(rows), 4096):
            kept = self._select(kept + rows[offset : offset + 4096], settings, now)
            if len(kept) == settings["max_items"]:
                break
        return [
            {"id": uuid.uuid4().hex, "text": row["text"], "time": row["time"]}
            for row in kept
        ]

    @staticmethod
    def _select(rows, settings, now):
        keys, valid, metadata = {}, [], []
        for row in rows:
            if not isinstance(row, dict):
                continue
            text, stamp = row.get("text"), row.get("time")
            if not isinstance(text, str) or type(stamp) not in (int, float):
                continue
            if abs(stamp) > 1e15 or not math.isfinite(stamp):
                continue
            if len(text) > settings["max_item_bytes"] or not text.strip():
                continue
            if settings["patterns"]:
                folded = text.casefold()
                if any(pattern in folded for pattern in settings["patterns"]):
                    continue
            valid.append(row)
            metadata.append(
                {
                    "key": keys.setdefault(text, len(keys)),
                    "size": len(text.encode("utf-8", errors="replace")),
                    "time": stamp,
                }
            )
        if not metadata:
            return []
        indices = invoke(
            "clipboard",
            {
                "op": "bounded",
                "settings": settings,
                "rows": metadata,
                "now": now,
            },
        )
        return [valid[i] for i in indices]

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
            if mime is None or not mime.hasText():
                return
            if not invoke(
                "clipboard",
                {
                    "op": "allowed",
                    "formats": mime.formats(),
                    "primary": mode == QClipboard.Selection,
                    "selection": self.settings["selection"],
                },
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
        except (OSError, RuntimeError, ValueError):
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
        template = invoke("clipboard", {"op": "candidates"})
        return [
            {
                **template["item"],
                "id": row["id"],
                "title": row["text"][: template["preview"]],
                "keywords": [row["text"]],
            }
            for row in self.rows
        ] + [template["clear"]]

    def actions_for(self, candidate):
        return invoke("clipboard", {"op": "actions", "id": candidate["id"]})

    def perform(self, candidate, action, ctx):
        self.refresh()
        reply = invoke(
            "clipboard",
            {
                "op": "perform",
                "active": self.settings["active"],
                "action": action,
                "id": candidate["id"],
                "ids": [row["id"] for row in self.rows],
                "confirmed": ctx.get("confirmed") is True,
                "available": self.clipboard is not None,
            },
        )
        if reply is None:
            return None
        if "keep" in reply:
            self.generation += 1
            self.load_failed = False
            self.rows = [self.rows[i] for i in reply["keep"]]
            self.save()
            self.api.changed()
        if "copy" in reply:
            # A synchronous clipboard signal must not capture our own copy.
            try:
                self.clipboard.changed.disconnect(self.capture)
                self.copying = self.rows[reply["copy"]]["text"]
                self.clipboard.setText(self.copying, QClipboard.Clipboard)
            except RuntimeError:
                self.copying = None
                return reply["failure"]
            finally:
                self.clipboard.changed.connect(self.capture)
        return reply["result"]


def register(api):
    api.add_provider(ClipboardHistory(api))
