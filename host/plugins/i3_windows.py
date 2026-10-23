"""Read-only i3 discovery and narrowly scoped, asynchronous focus actions."""

import json
import shutil
import subprocess

from PySide6.QtCore import QTimer
from PySide6.QtGui import QGuiApplication


def valid_id(value):
    return type(value) is int and 0 < value < 2**63


def workspace_name(value):
    return (
        isinstance(value, str)
        and 0 < len(value) <= 1024
        and not any(ord(c) < 32 for c in value)
    )


def parse_snapshot(tree, workspaces):
    if not isinstance(tree, dict) or not isinstance(workspaces, list):
        raise TypeError("Invalid i3 tree or workspaces")
    rows, stack, seen = [], [(tree, "")], set()
    while stack:
        node, workspace = stack.pop()
        if not isinstance(node, dict):
            continue
        if len(seen) > 20000:
            raise ValueError("i3 tree is too large")
        if id(node) in seen:
            continue
        seen.add(id(node))
        if node.get("type") == "workspace" and isinstance(node.get("name"), str):
            workspace = node["name"]
        props = node.get("window_properties")
        props = props if isinstance(props, dict) else {}
        app = str(
            props.get("class") or props.get("instance") or node.get("app_id") or ""
        )
        title = (
            node.get("name") if isinstance(node.get("name"), str) else "Untitled window"
        )
        own = any(
            "x-cast" in str(v).lower() or "xcast" in str(v).lower()
            for v in (
                app,
                props.get("instance", ""),
            )
        )
        if valid_id(node.get("window")) and valid_id(node.get("id")) and not own:
            rows.append(
                {
                    "id": "window-" + str(node["id"]),
                    "title": title,
                    "subtitle": app + " · " + workspace,
                    "keywords": ["window", app, workspace],
                    "category": "i3-windows",
                    "type_label": "Window",
                    "data": {"kind": "window", "id": node["id"]},
                }
            )
        for key in ("nodes", "floating_nodes"):
            children = node.get(key)
            if isinstance(children, list):
                stack.extend((child, workspace) for child in reversed(children))
    for workspace in workspaces:
        if not isinstance(workspace, dict) or not workspace_name(workspace.get("name")):
            continue
        name = workspace["name"]
        rows.append(
            {
                "id": "workspace-" + name,
                "title": "Workspace " + name,
                "subtitle": str(workspace.get("output") or "")
                + (" · focused" if workspace.get("focused") is True else ""),
                "keywords": ["workspace", name],
                "category": "i3-workspaces",
                "type_label": "Workspace",
                "data": {"kind": "workspace", "name": name},
            }
        )
    return list({row["id"]: row for row in rows}.values())


def focus_command(data):
    if not isinstance(data, dict):
        raise TypeError("Invalid target")
    if data.get("kind") == "window" and valid_id(data.get("id")):
        return f"[con_id={data['id']}] focus"
    if data.get("kind") == "workspace" and workspace_name(data.get("name")):
        return "workspace --no-auto-back-and-forth " + json.dumps(
            data["name"], ensure_ascii=False
        )
    raise ValueError("Invalid target")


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
        if not self.enabled():
            return []
        return [
            {"id": "i3-windows", "title": "i3 Windows"},
            {"id": "i3-workspaces", "title": "i3 Workspaces"},
        ]

    def actions_for(self, candidate):
        return [{"id": "focus", "title": "Switch To"}] if self.enabled() else []

    def perform(self, candidate, action, ctx):
        if action != "focus":
            return None
        row = next(
            (
                r
                for r in self.rows
                if r["id"] == candidate.get("id") and r["data"] == candidate.get("data")
            ),
            None,
        )
        if not self.enabled() or not self.executable or row is None:
            return {
                "toast": {
                    "style": "failure",
                    "title": "i3 target is no longer available",
                }
            }
        try:
            command = focus_command(row["data"])
        except ValueError:
            return {"toast": {"style": "failure", "title": "Invalid i3 target"}}
        QTimer.singleShot(50, lambda: self.defer_focus(command, 20))
        return {"close": True, "visit": True}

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
            return (
                isinstance(result, list)
                and bool(result)
                and all(
                    isinstance(r, dict) and r.get("success") is True for r in result
                )
            )

        def done(result):
            if result is not True:
                self.api.notify(
                    "failure", "Could not switch i3 target; it may have closed"
                )

        self.api.run_in_background(work, done)


def register(api):
    api.add_provider(I3Windows(api))
