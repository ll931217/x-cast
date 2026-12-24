"""Search and copy text snippets without injecting keystrokes into other apps."""

import uuid
from datetime import datetime

try:
    from native import invoke
except ModuleNotFoundError:
    from host.native import invoke

MAX_TEXT = 262144


def parse_entry(entry):
    return invoke("snippets", {"op": "parse", "entry": entry})


def expand_text(data, values, clipboard, now=None, new_uuid=None):
    """Read each requested desktop value once, after validating the arguments."""
    payload = {"op": "expand", "data": data, "values": values}
    result = invoke("snippets", payload)
    if isinstance(result, str):
        return result
    needed = result["need"]
    now = now or datetime.now().astimezone()
    formats = {
        "date": "%Y-%m-%d",
        "time": "%H:%M:%S",
        "datetime": "%Y-%m-%dT%H:%M:%S%z",
    }
    tokens = {
        name: now.strftime(fmt) for name, fmt in formats.items() if name in needed
    }
    if "clipboard" in needed:
        tokens["clipboard"] = clipboard()
    if "uuid" in needed:
        tokens["uuid"] = str((new_uuid or uuid.uuid4)())
    return invoke("snippets", {**payload, "tokens": tokens})


def clipboard_text():
    from PySide6.QtGui import QGuiApplication

    app = QGuiApplication.instance()
    if not isinstance(app, QGuiApplication):
        raise TypeError("Clipboard requires a desktop session")
    return app.clipboard().text()


class Snippets:
    id = "snippets"

    def __init__(self, api):
        self.api = api

    def candidates(self):
        if self.api.settings(self.id).get("enabled", True) is False:
            return []
        entries = self.api.settings(self.id).get("entries", [])
        if not isinstance(entries, list):
            raise TypeError("plugins.snippets.entries must be a list")
        return invoke(self.id, {"op": "candidates", "entries": entries})

    def filters(self):
        return [{"id": "snippets", "title": "Snippets"}]

    def actions_for(self, candidate):
        if self.api.settings(self.id).get("enabled", True) is False:
            return []
        return [{"id": "copy", "title": "Copy Snippet"}]

    def perform(self, candidate, action, ctx):
        if action != "copy":
            return None
        if self.api.settings(self.id).get("enabled", True) is False:
            return {"toast": {"style": "failure", "title": "Snippets are disabled"}}
        try:
            text = expand_text(
                candidate["data"], ctx.get("arguments") or [], clipboard_text
            )
        except (ValueError, TypeError, RuntimeError) as error:
            return {"toast": {"style": "failure", "title": str(error)}}
        self.api.copy(text)
        return {"close": True, "visit": True, "hud": "Copied snippet"}


def register(api):
    api.add_provider(Snippets(api))
