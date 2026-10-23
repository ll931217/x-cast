"""Loads Python plugins and exposes their providers to QML as JSON.

A plugin is a .py file in host/plugins/ (bundled) or ~/.config/x-cast/plugins/ with

    def register(api):
        api.add_provider(MyProvider())

A provider (duck-typed, see docs/plugins.md) has:
    id                                  "my-plugin"
    candidates() -> [dict]              rows for root search
    actions_for(candidate) -> [dict]    first is the primary action
    perform(candidate, action, ctx)     -> dict outcome or None; ctx has "query" and "arguments"
    fallbacks(query) -> [dict]          optional "Use ... with" rows
"""

import importlib.util
import json
import os
import re
import sys
import threading
import traceback
from pathlib import Path

from PySide6.QtCore import Property, QFileSystemWatcher, QObject, QTimer, Signal, Slot
from PySide6.QtGui import QGuiApplication

PROVIDER_ID = re.compile(r"^[a-z][a-z0-9-]*$")
MAX_ARGUMENTS = 3


def normalize_arguments(raw):
    """At most three {name, placeholder, type, optional, data} argument specs."""
    out = []
    for i, arg in enumerate((raw or [])[:MAX_ARGUMENTS]):
        if not isinstance(arg, dict):
            continue
        kind = (
            arg.get("type")
            if arg.get("type") in ("text", "password", "dropdown")
            else "text"
        )
        out.append(
            {
                "name": str(arg.get("name") or f"argument{i + 1}"),
                "placeholder": str(
                    arg.get("placeholder") or arg.get("name") or f"Argument {i + 1}"
                ),
                "type": kind,
                "optional": bool(arg.get("optional", False)),
                "data": [str(d) for d in arg.get("data", [])]
                if kind == "dropdown"
                else [],
            }
        )
    return out


def normalize_candidate(provider_id, raw, searching_only=False):
    """Fill in what root search needs. Ids are namespaced by provider so plugins cannot collide."""
    local = str(raw["id"])
    return {
        "id": f"{provider_id}:{local}",
        "type": "command",
        "title": str(raw.get("title") or local),
        "subtitle": str(raw.get("subtitle") or ""),
        "keywords": [str(k) for k in raw.get("keywords", [])],
        "typeLabel": str(raw.get("type_label") or "Command"),
        "iconName": str(raw.get("icon") or ""),
        "glyph": str(raw.get("glyph") or ""),
        "arguments": normalize_arguments(raw.get("arguments")),
        "category": str(raw.get("category") or ""),
        "section": str(raw.get("section") or ""),
        "data": raw.get("data"),
        "rootSearch": {
            "when": "searching" if searching_only else raw.get("root", "always")
        },
    }


class Api:
    """What a plugin's register(api) receives."""

    def __init__(self, host, plugin_name):
        self._host = host
        self.plugin_name = plugin_name

    def add_provider(self, provider):
        self._host.add_provider(provider, self.plugin_name)

    def settings(self, provider_id):
        """The plugin's section of config.yaml: `plugins: {<provider_id>: {...}}` (snake_case keys kept)."""
        return self._host.settings(provider_id)

    def config_dir(self):
        return self._host.config_dir

    def data_dir(self):
        """$XDG_DATA_HOME/x-cast as a Path, for state a plugin keeps."""
        return self._host.data_dir

    def watch(self, path):
        """Rebuild root search when `path` (file or directory) changes."""
        self._host.watch(path)

    def changed(self):
        """Rebuild root search now."""
        self._host.changed.emit()

    def notify(self, style, title):
        """A desktop notification. style: success | failure."""
        self._host.notice.emit(style, title)

    def present(self, outcome):
        """Deliver a validated asynchronous outcome to the native launcher."""
        self._host._validate_outcome(outcome)
        self._host.outcome.emit(json.dumps({"ok": True, "data": outcome}))

    def copy(self, text):
        """Put text on the native Qt clipboard on the UI thread."""
        if not self._host.copy(text):
            raise RuntimeError("Clipboard is unavailable")

    def run_in_background(self, work, done=None):
        """Run work() on a thread; done(result_or_exception) is called back on the main thread."""
        self._host.run_in_background(work, done)


class PluginHost(QObject):
    changed = Signal()
    notice = Signal(str, str)
    outcome = Signal(str)
    _finished = Signal(object, object)

    def __init__(self, config_dir, settings_source, parent=None):
        super().__init__(parent)
        self.config_dir = Path(config_dir)
        base = os.environ.get("XDG_DATA_HOME")
        self.data_dir = (
            Path(
                base
                if base and base.startswith("/")
                else Path.home() / ".local" / "share"
            )
            / "x-cast"
        )
        self._settings_source = settings_source
        self._providers = {}
        self._errors = []
        self._watcher = QFileSystemWatcher(self)
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(300)
        self._debounce.timeout.connect(self.changed.emit)
        self._watcher.fileChanged.connect(lambda _p: self._debounce.start())
        self._watcher.directoryChanged.connect(lambda _p: self._debounce.start())
        self._finished.connect(self._deliver)

    # ------------------------------------------------------------- loading

    def load_all(self, *directories):
        for directory in directories:
            directory = Path(directory)
            if not directory.is_dir():
                continue
            for path in sorted(directory.glob("*.py")):
                if not path.name.startswith("_"):
                    self.load(path)

    def load(self, path):
        name = "xcast_plugin_" + path.stem
        try:
            spec = importlib.util.spec_from_file_location(name, path)
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            spec.loader.exec_module(module)
            module.register(Api(self, path.stem))
        except Exception:  # noqa: BLE001 - isolate arbitrary third-party plugin code
            self._record(path.stem, "load", traceback.format_exc())

    def add_provider(self, provider, plugin_name):
        pid = str(getattr(provider, "id", ""))
        if not PROVIDER_ID.match(pid):
            raise ValueError(f"invalid provider id {pid!r}")
        if pid in self._providers:
            raise ValueError(f"provider {pid} is already registered")
        for method in ("candidates", "actions_for", "perform"):
            if not callable(getattr(provider, method, None)):
                raise TypeError(f"provider {pid} lacks {method}()")
        self._providers[pid] = provider

    def settings(self, provider_id):
        plugins = self._settings_source().get("plugins")
        section = plugins.get(provider_id) if isinstance(plugins, dict) else None
        return section if isinstance(section, dict) else {}

    def watch(self, path):
        path = str(path)
        if (
            Path(path).exists()
            and path not in self._watcher.files() + self._watcher.directories()
        ):
            self._watcher.addPath(path)

    def run_in_background(self, work, done):
        def runner():
            try:
                result = work()
            except Exception as e:  # noqa: BLE001 - deliver plugin worker failures to the UI
                result = e
            self._finished.emit(done, result)

        threading.Thread(target=runner, daemon=True).start()

    def _deliver(self, done, result):
        if done:
            try:
                done(result)
            except Exception:  # noqa: BLE001 - isolate plugin completion callbacks
                self._record("background", "done", traceback.format_exc())

    def _record(self, who, during, text):
        # Diagnostics must not grow without bound over repeated search refreshes.
        who, during, text = str(who)[:120], str(during)[:80], str(text)[:1000]
        self._errors.append({"plugin": who, "during": during, "error": text})
        del self._errors[:-100]
        print(f"x-cast: plugin {who} failed during {during}:\n{text}", file=sys.stderr)

    def _failure(self, provider_id, during, error, entry=None):
        # Exception messages, reprs and tracebacks can contain passwords/data.
        text = f"entry {entry}: " if entry is not None else ""
        text += f"plugin operation failed ({type(error).__name__[:120]})"
        self._record(provider_id, during, text)
        return text

    def _list(self, provider_id, during, invoke, normalize):
        """Contain invocation, normalization and strict serialization at the slot seam."""
        try:
            rows = invoke(self._providers[provider_id])
            if not isinstance(rows, list):
                raise TypeError("expected list")
            out = []
            for i, raw in enumerate(rows):
                try:
                    if not isinstance(raw, dict):
                        raise TypeError("expected object entry")
                    out.append(json.dumps(normalize(raw, i), allow_nan=False))
                except Exception as error:  # noqa: BLE001 - contain malformed plugin entries
                    self._failure(provider_id, during, error, i)
            return "[" + ",".join(out) + "]"
        except Exception as error:  # noqa: BLE001 - contain provider invocation failures
            self._failure(provider_id, during, error)
            return "[]"

    # ------------------------------------------------- the QML-facing surface

    @Property("QVariantMap", notify=changed)
    def activeView(self):
        """Optional native header state; providers own input/render ordering."""
        for pid, provider in self._providers.items():
            hook = getattr(provider, "view_info", None)
            if not callable(hook) or self.settings(pid).get("enabled", True) is False:
                continue
            try:
                info = hook()
                if not isinstance(info, dict):
                    raise TypeError("view_info must return an object")
                if not info:
                    continue
                result = {"providerId": pid}
                for key in ("searchText", "searchBarPlaceholder", "navigationTitle"):
                    if key in info:
                        if not isinstance(info[key], str) or len(info[key]) > 16000:
                            raise ValueError("Invalid native view text")
                        result[key] = info[key]
                if "isLoading" in info:
                    if not isinstance(info["isLoading"], bool):
                        raise ValueError("Invalid loading state")
                    result["isLoading"] = info["isLoading"]
                return result
            except Exception as error:  # noqa: BLE001 - contain plugin view metadata
                self._failure(pid, "view_info", error)
        return {}

    @Slot(result=str)
    def providers(self):
        out = []
        for pid, provider in self._providers.items():
            try:
                out.append(
                    json.dumps(
                        {
                            "id": pid,
                            "hasFallbacks": callable(
                                getattr(provider, "fallbacks", None)
                            ),
                            "hasFilters": callable(getattr(provider, "filters", None)),
                            "hasAnswers": callable(getattr(provider, "answers", None)),
                        },
                        allow_nan=False,
                    )
                )
            except Exception as error:  # noqa: BLE001 - contain plugin metadata failures
                self._failure(pid, "providers", error)
        return "[" + ",".join(out) + "]"

    @Slot(str, str, result=str)
    def answers(self, provider_id, query):
        return self._list(
            provider_id,
            "answers",
            lambda p: p.answers(query),
            lambda raw, i: normalize_candidate(
                provider_id, {"id": f"answer-{i}", **raw}
            ),
        )

    @Slot(str, result=bool)
    def copy(self, text):
        app = QGuiApplication.instance()
        if not isinstance(app, QGuiApplication):
            return False
        try:
            app.clipboard().setText(str(text))
            return True
        except RuntimeError:
            self._record("host", "copy", "Native clipboard is unavailable")
            return False

    @Slot(str, result=str)
    def filters(self, provider_id):
        return self._list(
            provider_id,
            "filters",
            lambda p: p.filters(),
            lambda raw, i: {
                "id": str(raw["id"]),
                "title": str(raw.get("title") or raw["id"]),
            },
        )

    @Slot(str, result=str)
    def candidates(self, provider_id):
        return self._list(
            provider_id,
            "candidates",
            lambda p: p.candidates(),
            lambda raw, i: normalize_candidate(provider_id, raw),
        )

    @Slot(str, str, result=str)
    def fallbacks(self, provider_id, query):
        def normalize(raw, i):
            candidate = normalize_candidate(
                provider_id, {"id": f"fallback-{i}", **raw}, searching_only=True
            )
            candidate["subtitle"] = str(raw.get("subtitle", query))
            candidate["typeLabel"] = str(raw.get("type_label") or "Fallback")
            return candidate

        return self._list(
            provider_id, "fallbacks", lambda p: p.fallbacks(query), normalize
        )

    @Slot(str, str, result=str)
    def actionsFor(self, provider_id, candidate_json):
        def invoke(provider):
            candidate = self._local(provider_id, self._decode(candidate_json))
            return provider.actions_for(candidate)

        def normalize(raw, i):
            if (
                not isinstance(raw.get("id"), str)
                or not raw["id"]
                or not isinstance(raw.get("title"), str)
                or not raw["title"]
            ):
                raise TypeError("action needs non-empty id and title strings")
            return raw

        return self._list(provider_id, "actions_for", invoke, normalize)

    @Slot(str, str, str, str, result=str)
    def perform(self, provider_id, candidate_json, action, ctx_json):
        invoked = False
        try:
            candidate = self._local(provider_id, self._decode(candidate_json))
            ctx = self._decode(ctx_json)
            if not isinstance(ctx, dict):
                raise TypeError("expected context object")
            if "query" in ctx and not isinstance(ctx["query"], str):
                raise TypeError("expected query string")
            if "arguments" in ctx and (
                not isinstance(ctx["arguments"], list)
                or not all(isinstance(a, str) for a in ctx["arguments"])
            ):
                raise TypeError("expected argument strings")
            perform = self._providers[provider_id].perform
            invoked = True
            outcome = perform(candidate, action, ctx)
            self._validate_outcome(outcome)
            return json.dumps(outcome, allow_nan=False)
        except Exception as error:  # noqa: BLE001 - provider side effects must never be retried
            detail = self._failure(provider_id, "perform", error)
            message = f"{str(provider_id)[:120]} perform failed: {detail}"
            if invoked:
                message += "; side effects may already have occurred"
            return json.dumps(
                {
                    "toast": {
                        "style": "failure",
                        "title": message,
                        "actions": [{"title": "Copy Error", "copy": message}],
                    }
                },
                allow_nan=False,
            )

    @staticmethod
    def _decode(text):
        def invalid_constant(value):
            raise ValueError("non-finite JSON number")

        return json.loads(text, parse_constant=invalid_constant)

    @staticmethod
    def _validate_outcome(outcome):
        # Unknown fields are deliberately retained for forward-compatible wire JSON.
        if outcome is None:
            return
        if not isinstance(outcome, dict):
            raise TypeError("expected outcome object or None")
        for key in ("close", "visit", "settings"):
            if key in outcome and not isinstance(outcome[key], bool):
                raise TypeError("expected outcome boolean")
        if "hud" in outcome and not isinstance(outcome["hud"], str):
            raise TypeError("expected HUD text")
        if "push" in outcome and not isinstance(outcome["push"], dict):
            raise TypeError("expected navigation object")
        if "prompt" in outcome:
            prompt = outcome["prompt"]
            if (
                not isinstance(prompt, dict)
                or prompt.get("kind") not in ("arguments", "confirmation")
                or ("title" in prompt and not isinstance(prompt["title"], str))
                or "close" in outcome
                or "visit" in outcome
            ):
                raise TypeError("invalid prompt outcome")
        if "toast" in outcome:
            toast = outcome["toast"]
            if (
                not isinstance(toast, dict)
                or toast.get("style") not in ("success", "failure", "animated")
                or not isinstance(toast.get("title"), str)
            ):
                raise TypeError("invalid toast")
            actions = toast.get("actions", [])
            if not isinstance(actions, list):
                raise TypeError("expected toast actions list")
            for action in actions:
                if (
                    not isinstance(action, dict)
                    or not isinstance(action.get("title"), str)
                    or not ("copy" in action or "open" in action)
                ):
                    raise TypeError("invalid toast action")
                for key in ("copy", "open"):
                    if key in action and not isinstance(action[key], str):
                        raise TypeError("expected toast action text")

    @staticmethod
    def _local(provider_id, candidate):
        """The candidate as the plugin made it: local id, its own data."""
        if not isinstance(candidate, dict) or not isinstance(candidate.get("id"), str):
            raise TypeError("expected candidate object with string id")
        local = dict(candidate)
        prefix = provider_id + ":"
        if local.get("id", "").startswith(prefix):
            local["id"] = local["id"][len(prefix) :]
        return local
