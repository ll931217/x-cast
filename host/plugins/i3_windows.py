"""Read-only i3 discovery and narrowly scoped, asynchronous focus actions."""

import json
import shutil
import subprocess

from PySide6.QtCore import QTimer
from PySide6.QtGui import QGuiApplication

try:
    from native import invoke
except ModuleNotFoundError:  # Standalone plugin imports from the repository root.
    from host.native import invoke


def valid_id(value):
    return invoke("windows", {"op": "valid_id", "value": value})


def workspace_name(value):
    return invoke("windows", {"op": "workspace_name", "value": value})


def parse_snapshot(tree, workspaces):
    """Flatten Python object graphs for JSON, including shared or cyclic i3 nodes."""
    if not isinstance(tree, dict) or not isinstance(workspaces, list):
        raise TypeError("Invalid i3 tree or workspaces")
    nodes, stack, seen = [], [(tree, 0)], set()
    while stack:
        node, parent = stack.pop()
        if not isinstance(node, dict) or id(node) in seen:
            continue
        if len(seen) > 20000:
            raise ValueError("i3 tree is too large")
        seen.add(id(node))
        nodes.append(
            {
                "parent": parent,
                "type": node.get("type"),
                "name": node.get("name"),
                "window": node.get("window"),
                "id": node.get("id"),
                "window_properties": node.get("window_properties"),
                "app_id": node.get("app_id"),
            }
        )
        for key in ("nodes", "floating_nodes"):
            children = node.get(key)
            if isinstance(children, list):
                stack.extend((child, len(nodes)) for child in reversed(children))
    return invoke(
        "windows", {"op": "snapshot", "nodes": nodes, "workspaces": workspaces}
    )


def focus_command(data):
    if not isinstance(data, dict):
        raise TypeError("Invalid target")
    command = invoke("windows", {"op": "focus", "data": data})
    if command is None:
        raise ValueError("Invalid target")
    return command


def request(executable, *arguments):
    result = subprocess.run(
        [executable, *arguments],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=2,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError("i3 request failed")
    return json.loads(result.stdout)


def launcher_visible():
    app = QGuiApplication.instance()
    # The host owns only launcher/settings surfaces. Waiting for all of them is
    # safer than stealing focus from a still-visible launcher or modal dialog.
    return isinstance(app, QGuiApplication) and any(
        w.isVisible() for w in app.topLevelWindows()
    )


class I3Windows:
    id = "i3-windows"

    def __init__(self, api):
        self.api, self.rows, self.busy = api, [], False
        self.executable = shutil.which("i3-msg")
        self.timer = QTimer()
        self.timer.setInterval(3000)
        self.timer.timeout.connect(self.refresh)

    def enabled(self):
        app = QGuiApplication.instance()
        native_wayland = isinstance(
            app, QGuiApplication
        ) and app.platformName().startswith("wayland")
        return (
            not native_wayland
            and self.api.settings(self.id).get("enabled", True) is not False
        )

    def candidates(self):
        if not self.enabled():
            self.timer.stop()
            return []
        if self.executable and not self.timer.isActive():
            self.timer.start()
            self.refresh()
        return self.rows if self.executable else []

    def refresh(self):
        if not self.enabled():
            self.timer.stop()
            return
        if self.busy or not self.executable:
            return
        self.busy = True

        def work():
            return parse_snapshot(
                request(self.executable, "-t", "get_tree"),
                request(self.executable, "-t", "get_workspaces"),
            )

        self.api.run_in_background(work, self.loaded)

    def loaded(self, result):
        self.busy = False
        rows = result if isinstance(result, list) and self.enabled() else []
        if rows != self.rows:
            self.rows = rows
            self.api.changed()

    def filters(self):
        return invoke("windows", {"op": "filters"}) if self.enabled() else []

    def actions_for(self, candidate):
        return invoke("windows", {"op": "actions"}) if self.enabled() else []

    def perform(self, candidate, action, ctx):
        outcome = invoke(
            "windows",
            {
                "op": "perform",
                "action": action,
                "enabled": self.enabled() and bool(self.executable),
                "id": candidate.get("id"),
                "data": candidate.get("data"),
                "targets": {row["id"]: row["data"] for row in self.rows},
            },
        )
        if outcome and "command" in outcome:
            command = outcome.pop("command")
            QTimer.singleShot(50, lambda: self.defer_focus(command, 20))
        return outcome

    def defer_focus(self, command, attempts):
        if not self.enabled():
            return
        if launcher_visible():
            if attempts:
                QTimer.singleShot(50, lambda: self.defer_focus(command, attempts - 1))
            else:
                self.api.notify("failure", "Hide x-cast before switching windows")
            return

        def work():
            result = request(self.executable, command)
            return invoke("windows", {"op": "succeeded", "results": result})

        def done(result):
            if result is not True:
                self.api.notify(
                    "failure", "Could not switch i3 target; it may have closed"
                )

        self.api.run_in_background(work, done)


def register(api):
    api.add_provider(I3Windows(api))
