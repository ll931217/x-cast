"""Desktop entries, icons and backend-aware window placement."""

import json
import os
import shutil
import subprocess
from pathlib import Path

from PySide6.QtCore import Property, QFileSystemWatcher, QObject, QTimer, Signal, Slot
from PySide6.QtGui import (
    QCursor,
    QGuiApplication,
    QIcon,
    QPainterPath,
    QRegion,
    QWindow,
)

try:
    from native import invoke
except ModuleNotFoundError:
    from host.native import invoke


def _environment():
    return {
        "home": str(Path.home()),
        "data_home": os.environ.get("XDG_DATA_HOME", ""),
        "data_dirs": os.environ.get("XDG_DATA_DIRS", ""),
        "desktop": os.environ.get("XDG_CURRENT_DESKTOP", ""),
    }


class AppLibrary(QObject):
    """What Launcher.qml expects as shell.appLibrary: sortedEntries, launch, iconSource, appsChanged."""

    appsChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._watcher = QFileSystemWatcher(self)
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(500)
        self._debounce.timeout.connect(self._rescan)
        self._watcher.directoryChanged.connect(lambda _p: self._debounce.start())
        self._load()

    def _load(self):
        library = invoke("apps", {"op": "scan", **_environment()})
        self._entries = {entry["id"]: entry for entry in library["entries"]}
        current = set(self._watcher.directories())
        wanted = set(library["directories"])
        if removed := current - wanted:
            self._watcher.removePaths(list(removed))
        if added := wanted - current:
            self._watcher.addPaths(list(added))

    def _rescan(self):
        self._load()
        self.appsChanged.emit()

    @Slot(str, result="QVariant")
    def sortedEntries(self, _query):
        return [{"entry": entry} for entry in self._entries.values()]

    @Slot(str, result=str)
    def iconSource(self, name):
        return icons.resolve(name)

    @Slot(str, str)
    def launch(self, entry_id, _title):
        entry = self._entries.get(entry_id)
        if entry is None:
            return
        cmd = invoke(
            "apps",
            {"op": "launch", "entry": entry, "gtk": bool(shutil.which("gtk-launch"))},
        )
        if cmd:
            subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )


class IconIndex:
    """name -> best file, built once from the icon themes.

    A Python QQuickImageProvider deadlocks: Qt loads images on its own thread
    while the main thread holds the GIL waiting on it. Plain file URLs avoid it.
    """

    def __init__(self):
        self._best = None

    def warm(self):
        if self._best is None:
            self._best = invoke(
                "apps", {"op": "icons", "theme": QIcon.themeName(), **_environment()}
            )

    def resolve(self, name):
        if not name:
            return ""
        if name.startswith("/"):
            return "file://" + name if os.path.exists(name) else ""
        self.warm()
        path = self._best.get(name) or self._best.get("application-x-executable")
        return "file://" + path if path else ""


icons = IconIndex()


def init_icon_theme():
    QIcon.setThemeName(invoke("apps", {"op": "theme", "home": str(Path.home())}))


class HostShell(QObject):
    """What Launcher.qml gets as `shell`."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._library = AppLibrary(self)

    @Property(QObject, constant=True)
    def appLibrary(self):
        return self._library


def focused_output_screen():
    """The screen showing i3's focused workspace (X11 only)."""
    if QGuiApplication.platformName().startswith("wayland"):
        return None
    try:
        out = subprocess.run(
            ["i3-msg", "-t", "get_workspaces"],
            capture_output=True,
            text=True,
            timeout=1,
            check=False,
        ).stdout
        name = next(w["output"] for w in json.loads(out) if w.get("focused"))
    except (OSError, subprocess.SubprocessError, ValueError, StopIteration, KeyError):
        return None
    return next((s for s in QGuiApplication.screens() if s.name() == name), None)


class Host(QObject):
    """X11 placement/shaping and a native Wayland toplevel fallback."""

    @Property(bool, constant=True)
    def nativeWayland(self):
        return QGuiApplication.platformName().startswith("wayland")

    @Slot(str, result="QVariant")
    def activeScreenRect(self, mode):
        screen = None
        # Wayland exposes neither a global cursor nor the focused output to
        # ordinary clients. This is an advisory fallback, not placement policy.
        if self.nativeWayland or mode == "primary-screen":
            screen = QGuiApplication.primaryScreen()
        elif mode == "active-screen":
            screen = focused_output_screen()
        if not self.nativeWayland:
            screen = (
                screen
                or QGuiApplication.screenAt(QCursor.pos())
                or QGuiApplication.primaryScreen()
            )
        if screen is None:
            return {"x": 0, "y": 0, "width": 0, "height": 0}
        g = screen.geometry()
        return {"x": g.x(), "y": g.y(), "width": g.width(), "height": g.height()}

    @Slot(QObject, int, int, int, int, int)
    def maskWindow(self, window, x, y, width, height, radius):
        # X11 needs a shape without a compositor; Wayland composites alpha and
        # QWindow masks are not the native surface's clipping mechanism.
        if self.nativeWayland or not isinstance(window, QWindow):
            return
        path = QPainterPath()
        path.addRoundedRect(x, y, width, height, radius, radius)
        window.setMask(QRegion(path.toFillPolygon().toPolygon()))
