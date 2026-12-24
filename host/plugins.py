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
import urllib.parse
import urllib.request
from pathlib import Path

from PySide6.QtCore import Property, QFileSystemWatcher, QObject, QTimer, Signal, Slot
from PySide6.QtGui import QGuiApplication

if __package__:
    from . import native
else:
    import native

PROVIDER_ID = re.compile(r"^[a-z][a-z0-9-]*$")
PLUGIN_FILE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*\.py$")
MAX_ARGUMENTS = 3
BATCH_BYTES = 8 << 20
BATCH_ROWS = 8192
MAX_PLUGIN_BYTES = 1 << 20
DOWNLOAD_SECONDS = 15
STATE_FILE = "plugin-state.json"


def _argument_input(arg):
    """Coerce Python-only values before the Blood decoder sees this slot."""
    if not isinstance(arg, dict):
        return None
    kind = arg.get("type")
    spec = {
        "name": str(arg.get("name") or ""),
        "placeholder": str(arg.get("placeholder") or ""),
        "type": kind if isinstance(kind, str) else "",
        "optional": bool(arg.get("optional")),
    }
    if kind == "dropdown":
        spec["data"] = [str(item) for item in arg.get("data", [])]
    return spec


def _candidate_input(raw, index, operation):
    # Never inspect unknown plugin fields or evaluate arguments beyond the cap.
    row = {"index": index, "data": raw.get("data")}
    if operation == "candidates" or "id" in raw:
        row["id"] = str(raw["id"])
    for key in ("title", "type_label", "icon", "glyph", "category", "section"):
        if value := raw.get(key):
            row[key] = str(value)
    if "subtitle" in raw:
        value = raw["subtitle"]
        row["subtitle"] = str(value if operation == "fallbacks" else value or "")
    if operation != "fallbacks" and "root" in raw:
        row["root"] = raw["root"]
    if "keywords" in raw:
        row["keywords"] = [str(item) for item in raw["keywords"]]
    if args := raw.get("arguments"):
        row["arguments"] = [_argument_input(arg) for arg in args[:MAX_ARGUMENTS]]
    return row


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
        encoded = self._host._validate_outcome(outcome)
        self._host.outcome.emit('{"ok":true,"data":' + encoded + "}")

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
    installed = Signal(str)  # JSON {ok, name?, error?} when an install attempt ends
    _finished = Signal(object, object)

    def __init__(self, config_dir, settings_source, parent=None):
        super().__init__(parent)
        self.config_dir = Path(config_dir)
        override = os.environ.get("X_CAST_DATA_DIR")
        base = os.environ.get("XDG_DATA_HOME")
        self.data_dir = (
            Path(override)
            if override
            else Path(
                base
                if base and base.startswith("/")
                else Path.home() / ".local" / "share"
            )
            / "x-cast"
        )
        self.plugin_dir = self.config_dir / "plugins"
        self._settings_source = settings_source
        self._providers = {}
        self._plugins = {}  # file stem -> {path, bundled, providers: [id], error}
        self._disabled = self._read_disabled()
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

    def load_all(self, *directories, bundled=False):
        for directory in directories:
            directory = Path(directory)
            if not directory.is_dir():
                continue
            for path in sorted(directory.glob("*.py")):
                if not path.name.startswith("_"):
                    self.load(path, bundled=bundled)

    def load(self, path, bundled=False):
        """Load one plugin file. Returns None, or the error text when it failed."""
        path = Path(path)
        entry = {"path": path, "bundled": bundled, "providers": [], "error": None}
        self._plugins[path.stem] = entry
        name = "xcast_plugin_" + path.stem
        try:
            spec = importlib.util.spec_from_file_location(name, path)
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            spec.loader.exec_module(module)
            module.register(Api(self, path.stem))
        except Exception:  # noqa: BLE001 - isolate third-party plugin code
            text = traceback.format_exc()
            entry["error"] = text.strip().splitlines()[-1]
            self._record(path.stem, "load", text)
            self._unload(path.stem, keep_entry=True)
            return entry["error"]
        return None

    def _unload(self, stem, keep_entry=False):
        entry = self._plugins.get(stem)
        if entry:
            for pid in entry["providers"]:
                self._providers.pop(pid, None)
            entry["providers"] = []
            if not keep_entry:
                del self._plugins[stem]
        sys.modules.pop("xcast_plugin_" + stem, None)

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
        if (
            plugin_name in self._plugins
        ):  # a provider added without a file is not listed
            self._plugins[plugin_name]["providers"].append(pid)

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

    def _candidate_batches(self, provider_id, during, query, entries):
        # Stay well below the transport limit even when defaults expand each row.
        header = json.dumps({"op": during, "provider": provider_id, "query": query})
        prefix = header[:-1] + ',"rows":['
        chunks = []

        def submit(batch):
            payload = prefix + ",".join(row for _, row in batch) + "]}"
            try:
                reply = native.request("plugin_api", payload).rstrip()
            except ValueError:  # Oversized entry.
                reply = ""
            if reply.startswith("[") and reply.endswith("]"):
                chunks.append(reply[1:-1])
                return
            if reply and json.loads(reply).get("error") != "invalid core request":
                raise RuntimeError("Plugin normalization unavailable")
            if len(batch) == 1:
                self._failure(provider_id, during, ValueError(), batch[0][0])
            else:
                # Isolate a decoder failure without calling the provider again.
                middle = len(batch) // 2
                submit(batch[:middle])
                submit(batch[middle:])

        batch = []
        size = 0
        for index, row in entries:
            cost = len(row) + len(header)
            if batch and (len(batch) == BATCH_ROWS or size + cost > BATCH_BYTES):
                submit(batch)
                batch = []
                size = 0
            batch.append((index, row))
            size += cost
        if batch:
            submit(batch)
        return "[" + ",".join(chunks) + "]"

    def _list(self, provider_id, during, invoke, normalize=None, *, query=""):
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
                    if normalize:
                        out.append(json.dumps(normalize(raw, i), allow_nan=False))
                    else:
                        row = _candidate_input(raw, i, during)
                        out.append((i, json.dumps(row, allow_nan=False)))
                except Exception as error:  # noqa: BLE001 - contain malformed plugin entries
                    self._failure(provider_id, during, error, i)
            if normalize is None:
                return self._candidate_batches(provider_id, during, query, out)
            return "[" + ",".join(out) + "]"
        except Exception as error:  # noqa: BLE001 - contain provider invocation failures
            self._failure(provider_id, during, error)
            return "[]"

    # ------------------------------------------- enabling, adding, removing

    def _state_path(self):
        return self.data_dir / STATE_FILE

    def _read_disabled(self):
        try:
            rows = json.loads(self._state_path().read_text()).get("disabled", [])
        except (OSError, ValueError, AttributeError):
            return set()
        return {r for r in rows if isinstance(r, str)}

    def _write_disabled(self):
        try:
            self.data_dir.mkdir(parents=True, exist_ok=True)
            self._state_path().write_text(
                json.dumps({"disabled": sorted(self._disabled)})
            )
        except OSError as e:
            self._record("host", "state", str(e))

    def locked(self, provider_id):
        """config.yaml `plugins: {<id>: {enabled: false}}` wins over the settings window."""
        return self.settings(provider_id).get("enabled") is False

    def enabled(self, provider_id):
        return not self.locked(provider_id) and provider_id not in self._disabled

    def _install_bytes(self, name, data):
        """Check and write a plugin file, then load it. Returns the result dict."""
        if not PLUGIN_FILE.match(name):
            return {
                "ok": False,
                "error": "the file name must be letters, digits and underscores, ending in .py",
            }
        stem = name[:-3]
        target = self.plugin_dir / name
        if stem in self._plugins or target.exists():
            return {
                "ok": False,
                "error": f"a plugin named {stem} is already installed; remove it first",
            }
        try:
            text = data.decode("utf-8")
            compile(text, name, "exec")
        except (UnicodeDecodeError, SyntaxError) as e:
            return {"ok": False, "error": f"not a valid Python file: {e}"}
        if not re.search(r"^def register\(", text, re.MULTILINE):
            return {
                "ok": False,
                "error": "no register(api) function; see docs/plugins.md",
            }
        self.plugin_dir.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        error = self.load(target)
        if error:
            self._unload(stem)
            target.unlink(missing_ok=True)
            return {"ok": False, "error": error}
        self.changed.emit()
        return {"ok": True, "name": stem}

    @staticmethod
    def _fetch(source):
        """(file name, bytes) for a local path or an http(s) URL. Runs on a worker thread."""
        source = source.strip()
        if re.match(r"^https?://", source, re.IGNORECASE):
            name = Path(urllib.parse.urlparse(source).path).name
            with urllib.request.urlopen(source, timeout=DOWNLOAD_SECONDS) as response:
                data = response.read(MAX_PLUGIN_BYTES + 1)
        else:
            path = Path(source).expanduser()
            name = path.name
            with open(path, "rb") as f:
                data = f.read(MAX_PLUGIN_BYTES + 1)
        if len(data) > MAX_PLUGIN_BYTES:
            raise ValueError(f"the file is larger than {MAX_PLUGIN_BYTES // 1024} KiB")
        return name, data

    def _finish_install(self, result):
        if isinstance(result, Exception):
            outcome = {"ok": False, "error": f"could not read it: {result}"}
        else:
            outcome = self._install_bytes(*result)
        self.installed.emit(json.dumps(outcome))

    @Slot(str)
    def install(self, source):
        """Add a plugin from a .py path or URL. The outcome arrives on `installed`."""
        if not source.strip():
            self.installed.emit(
                json.dumps(
                    {
                        "ok": False,
                        "error": "enter a path or an https:// link to a .py file",
                    }
                )
            )
            return
        self.run_in_background(lambda: self._fetch(source), self._finish_install)

    @Slot(str, result=str)
    def remove(self, name):
        """Delete a plugin you added. Bundled plugins can be turned off but not deleted."""
        entry = self._plugins.get(name)
        if entry is None:
            return json.dumps({"ok": False, "error": f"no plugin named {name}"})
        if entry["bundled"]:
            return json.dumps(
                {"ok": False, "error": f"{name} ships with x-cast; turn it off instead"}
            )
        ids = list(entry["providers"])
        self._unload(name)
        try:
            entry["path"].unlink(missing_ok=True)
        except OSError as e:
            return json.dumps({"ok": False, "error": str(e)})
        self._disabled.difference_update(ids)
        self._write_disabled()
        self.changed.emit()
        return json.dumps({"ok": True})

    @Slot(str, bool, result=str)
    def setEnabled(self, provider_id, enabled):
        if provider_id not in self._providers:
            return json.dumps({"ok": False, "error": f"no provider {provider_id}"})
        if self.locked(provider_id):
            return json.dumps(
                {
                    "ok": False,
                    "error": f"config.yaml turns {provider_id} off; edit it there",
                }
            )
        (self._disabled.discard if enabled else self._disabled.add)(provider_id)
        self._write_disabled()
        self.changed.emit()
        return json.dumps({"ok": True})

    @Slot(result=str)
    def plugins(self):
        """Every plugin file with its providers, for the settings window."""
        return json.dumps(
            [
                {
                    "name": stem,
                    "file": str(e["path"]),
                    "bundled": e["bundled"],
                    "error": e["error"],
                    "providers": [
                        {
                            "id": pid,
                            "enabled": self.enabled(pid),
                            "locked": self.locked(pid),
                        }
                        for pid in e["providers"]
                    ],
                }
                for stem, e in sorted(
                    self._plugins.items(), key=lambda kv: (not kv[1]["bundled"], kv[0])
                )
            ]
        )

    # ------------------------------------------------- the QML-facing surface

    @Property("QVariantMap", notify=changed)
    def activeView(self):
        """Optional native header state; providers own input/render ordering."""
        for pid, provider in self._providers.items():
            hook = getattr(provider, "view_info", None)
            if not callable(hook) or not self.enabled(pid):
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
            if not self.enabled(pid):
                continue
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
        return self._list(provider_id, "answers", lambda p: p.answers(query))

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
        return self._list(provider_id, "candidates", lambda p: p.candidates())

    @Slot(str, str, result=str)
    def fallbacks(self, provider_id, query):
        return self._list(
            provider_id, "fallbacks", lambda p: p.fallbacks(query), query=query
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
            return self._validate_outcome(outcome)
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
        # Serialize once so validation and delivery see identical plugin data.
        # JSON would otherwise silently convert a tuple of actions to a list.
        toast = outcome.get("toast") if isinstance(outcome, dict) else None
        if (
            isinstance(toast, dict)
            and "actions" in toast
            and not isinstance(toast["actions"], list)
        ):
            raise TypeError("expected toast actions list")
        encoded = json.dumps(outcome, allow_nan=False)
        payload = '{"op":"outcome","value":' + encoded + "}"
        if native.request("plugin_api", payload).rstrip() != "true":
            raise TypeError("invalid plugin outcome")
        return encoded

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
