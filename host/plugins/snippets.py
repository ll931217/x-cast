"""Search and copy text snippets without injecting keystrokes into other apps."""

import re
import shlex
import uuid
from datetime import datetime

TOKEN = re.compile(
    r"(?<!\{)\{(clipboard|uuid|date|time|datetime|cursor|argument(?:\s+[^{}\n]*)?)\}(?!\})"
)
MAX_TEXT = 262144
MAX_ENTRIES = 500


def argument_spec(token):
    """The supported grammar is {argument name="Who" default="World"}."""
    options = {}
    for word in shlex.split(token)[1:]:
        key, separator, value = word.partition("=")
        if not separator or key not in ("name", "default") or key in options:
            raise ValueError("Invalid snippet argument option")
        options[key] = value
    if not options.get("name"):
        raise ValueError("Snippet arguments need a name")
    return options


def parse_entry(entry):
    if not isinstance(entry, dict):
        raise TypeError("Snippet must be a mapping")
    for field in ("id", "name", "text"):
        if not isinstance(entry.get(field), str) or not entry[field]:
            raise ValueError("Snippet needs " + field)
    if len(entry["text"]) > MAX_TEXT:
        raise ValueError("Snippet is too large")
    arguments = {}
    for match in TOKEN.finditer(entry["text"]):
        if match[1].startswith("argument"):
            spec = argument_spec(match[1])
            name = spec["name"]
            if name in arguments and arguments[name] != spec:
                raise ValueError(
                    "Repeated snippet arguments must have the same default"
                )
            arguments[name] = spec
    if len(arguments) > 3:
        raise ValueError("Snippets support at most three arguments")
    keywords = entry.get("keywords", [])
    if not isinstance(keywords, list) or not all(isinstance(k, str) for k in keywords):
        raise ValueError("Snippet keywords must be a list of text")
    return {
        "id": entry["id"],
        "title": entry["name"],
        "subtitle": "Copy text snippet",
        "type_label": "Snippet",
        "category": "snippets",
        "keywords": keywords,
        "arguments": [
            {
                "name": name,
                "placeholder": name,
                "type": "text",
                "optional": "default" in spec,
            }
            for name, spec in arguments.items()
        ],
        "data": {"text": entry["text"], "arguments": list(arguments.values())},
    }


def expand_text(data, values, clipboard, now=None, new_uuid=None):
    """Evaluate only known placeholders; arbitrary code braces remain literal."""
    replacements = {}
    for index, spec in enumerate(data["arguments"]):
        value = values[index] if index < len(values) else ""
        if not isinstance(value, str):
            raise TypeError("Snippet arguments must be text")
        if not value:
            if "default" not in spec:
                raise ValueError(spec["name"] + " is required")
            value = spec["default"]
        replacements[spec["name"]] = value
    now = now or datetime.now().astimezone()
    formats = {
        "date": "%Y-%m-%d",
        "time": "%H:%M:%S",
        "datetime": "%Y-%m-%dT%H:%M:%S%z",
    }
    cached = {}

    def substitute(match):
        token = match[1]
        if token.startswith("argument"):
            return replacements[argument_spec(token)["name"]]
        if token == "cursor":
            return ""
        if token in formats:
            return now.strftime(formats[token])
        if token not in cached:
            cached[token] = (
                clipboard() if token == "clipboard" else str((new_uuid or uuid.uuid4)())
            )
        return cached[token]

    result = TOKEN.sub(substitute, data["text"])
    if len(result) > MAX_TEXT:
        raise ValueError("Expanded snippet is too large")
    return result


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
        rows, seen = [], set()
        for entry in entries[:MAX_ENTRIES]:
            try:
                row = parse_entry(entry)
            except (ValueError, TypeError):
                continue
            if row["id"] not in seen:
                rows.append(row)
                seen.add(row["id"])
        return rows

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
