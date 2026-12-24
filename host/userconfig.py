"""~/.config/x-cast/config.yaml and theme.yaml, parsed once and re-sent to QML on every save."""

import json
import os
import re
import sys
from pathlib import Path

import yaml
from PySide6.QtCore import Property, QFileSystemWatcher, QObject, QTimer, Signal, Slot

if __package__:
    from . import themes
else:
    import themes

CONFIG_EXAMPLE = """\
# x-cast options. Every key is optional; delete a line to get its default back.
# Saved changes apply live.

log_level: info                   # trace | debug | info | warning | error | fatal
keep_visible_on_focus_loss: false # keep the window open when it loses focus (for debugging)

# These are the defaults. The settings window (x-cast settings) changes them; a value
# uncommented here wins over the window and locks that row.
# general:
#   window_mode: expanded           # expanded | compact (compact shows only the search box until you type)
#   window_presentation_mode: mouse-screen  # mouse-screen | active-screen | primary-screen
#   pop_to_root_timeout: 90         # seconds before a hidden launcher returns to the root view; 0 = always
#   escape_key_behavior: pop-back-or-close  # pop-back-or-close | close-and-pop-to-root
#   navigation_bindings: emacs      # emacs | vim-motions (Ctrl+J/K/H/L; actions move to Ctrl+Shift+K)
#   root_search_sensitivity: medium # low | medium | high
#   ui_zoom: 1                      # scales the whole window

# "Use <query> with..." rows. {query} is replaced by the URL-encoded search text.
# Leave commented out to keep Google and DuckDuckGo.
# fallbacks:
#   - title: Search Google
#     url: https://www.google.com/search?q={query}
#   - title: Search Kagi
#     url: https://kagi.com/search?q={query}
"""

THEME_EXAMPLE = """\
# x-cast theme. Every key is optional; delete a line to get its default back.
# Colors are #rgb, #rrggbb or #aarrggbb. Saved changes apply live.

# Take the colors from an Alacritty theme file (and follow it when it changes).
# Anything under `colors:` below still wins over the imported value.
# from_alacritty: ~/.config/alacritty/amp.toml

colors:
  background: "#1a1b26"
  text: "#c0caf5"
  selected_text: "#7aa2f7"        # accent: search icon, caret, selection text
  selected_background: "#2a2e45"
  border: "#3b4261"
  error: "#e06c75"

font:
  family: Sans
  icon_family: JetBrainsMono Nerd Font   # any Nerd Font; draws the icons
  caption: 12
  body_small: 13
  body: 14
  title: 16
  heading: 20

corner_radius: 8
gap: 10                           # minimum space between the card and the window edge
"""


def config_dir():
    override = os.environ.get("X_CAST_CONFIG_DIR")
    if override:
        return Path(override)
    base = os.environ.get("XDG_CONFIG_HOME")
    base = base if base and base.startswith("/") else str(Path.home() / ".config")
    return Path(base) / "x-cast"


def camelize(value):
    if isinstance(value, dict):
        # Plugin configuration belongs to providers; their keys and user IDs
        # are opaque, unlike the host's camelCase QML settings.
        return {
            re.sub(r"_([a-z0-9])", lambda m: m.group(1).upper(), str(k)): (
                v if k == "plugins" else camelize(v)
            )
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [camelize(v) for v in value]
    return value


def load(path, previous, convert=camelize):
    """Parsed mapping, {} when the file is absent or empty, `previous` when it is unreadable."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    except OSError as e:
        print(f"x-cast: cannot read {path}: {e}", file=sys.stderr)
        return previous
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as e:
        print(f"x-cast: ignoring {path}, it is not valid YAML: {e}", file=sys.stderr)
        return previous
    if data is None:
        return {}
    if not isinstance(data, dict):
        print(
            f"x-cast: ignoring {path}, the top level must be a mapping", file=sys.stderr
        )
        return previous
    return convert(data)


# Preserve existing imports/callers while keeping theme logic usable without Qt.
HEX = themes.HEX
alacritty_path = themes.alacritty_path
alacritty_colors = themes.alacritty_colors
resolve_theme = themes.resolve_theme


def write_examples(directory):
    directory.mkdir(parents=True, exist_ok=True)
    for name, text in (("config.yaml", CONFIG_EXAMPLE), ("theme.yaml", THEME_EXAMPLE)):
        target = directory / name
        if not target.exists():
            target.write_text(text, encoding="utf-8")


class HostConfig(QObject):
    configChanged = Signal()
    themeChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._dir = config_dir()
        write_examples(self._dir)
        self._config = load(self._dir / "config.yaml", {})
        self._raw_theme = load(self._dir / "theme.yaml", {}, themes.to_public)
        self._theme = resolve_theme(self._raw_theme)
        self._watcher = QFileSystemWatcher(self)
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(150)
        self._debounce.timeout.connect(self._reload)
        self._watcher.fileChanged.connect(lambda _p: self._debounce.start())
        self._watcher.directoryChanged.connect(lambda _p: self._debounce.start())
        self._rewatch()

    def _rewatch(self):
        watched = self._watcher.files() + self._watcher.directories()
        if watched:
            self._watcher.removePaths(watched)
        self._watcher.addPath(str(self._dir))
        for name in ("config.yaml", "theme.yaml"):
            if (self._dir / name).exists():
                self._watcher.addPath(str(self._dir / name))
        imported = alacritty_path(self._raw_theme)
        if imported and imported.exists():
            self._watcher.addPath(str(imported))

    def _reload(self):
        config = load(self._dir / "config.yaml", self._config)
        raw_theme = load(self._dir / "theme.yaml", self._raw_theme, themes.to_public)
        raw_changed = raw_theme != self._raw_theme
        self._raw_theme = raw_theme
        theme = resolve_theme(self._raw_theme)
        if config != self._config:
            self._config = config
            self.configChanged.emit()
        if theme != self._theme or raw_changed:
            self._theme = theme
            self.themeChanged.emit()
        self._rewatch()

    @Slot(result=str)
    def getThemeSettings(self):
        try:
            raw, revision = themes.read_theme(self._dir / "theme.yaml")
            return json.dumps(
                {"ok": True, "data": themes.settings(raw, revision, resolve_theme)}
            )
        except (OSError, ValueError, TypeError) as e:
            return json.dumps({"ok": False, "error": str(e)})

    def _prepare_theme_settings(self, request_json):
        request = themes.parse_request(request_json)
        path = self._dir / "theme.yaml"
        raw, revision = themes.read_theme(path)
        if revision != request["revision"]:
            raise ValueError(
                "Theme revision conflict: theme.yaml changed; refresh settings before saving"
            )
        updated = themes.apply_request(raw, request)
        data = themes.settings(updated, revision, resolve_theme)
        # Resolve and serialize before any write: failures leave file and state intact.
        json.dumps(data)
        return path, updated, data

    @Slot(str, result=str)
    def previewThemeSettings(self, request_json):
        try:
            _path, _updated, data = self._prepare_theme_settings(request_json)
            return json.dumps({"ok": True, "data": data})
        except (OSError, ValueError, TypeError, yaml.YAMLError) as e:
            return json.dumps({"ok": False, "error": str(e)})

    @Slot(str, result=str)
    def updateThemeSettings(self, request_json):
        try:
            path, updated, data = self._prepare_theme_settings(request_json)
            data["revision"] = themes.write_theme(path, updated, data["revision"])
            self._reload()
            return json.dumps({"ok": True, "data": data})
        except (OSError, ValueError, TypeError, yaml.YAMLError) as e:
            return json.dumps({"ok": False, "error": str(e)})

    config = Property("QVariantMap", lambda s: s._config, notify=configChanged)
    theme = Property("QVariantMap", lambda s: s._theme, notify=themeChanged)
