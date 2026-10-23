"""Configured HTTP(S) quicklinks, with up to three percent-encoded arguments.

[D] This first increment supports {name} and {name:default}, not the full
snippet placeholder language. URL authority cannot contain placeholders.
"""

import re
import subprocess
from urllib.parse import quote, urlsplit

PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)(?::([^{}]*))?\}")


def parse_link(entry):
    """Validate one configured link and derive its ordered argument pills."""
    if not isinstance(entry, dict):
        raise TypeError("Quicklink must be a mapping")
    for field in ("id", "name", "url"):
        if not isinstance(entry.get(field), str) or not entry[field].strip():
            raise ValueError("Quicklink needs a nonempty " + field)
    template = entry["url"]
    if any(ord(char) < 33 for char in template):
        raise ValueError(
            "Quicklink URL cannot contain whitespace or control characters"
        )
    parts = urlsplit(template)
    if parts.scheme not in ("https", "http") or not parts.hostname:
        raise ValueError("Quicklink URL must use HTTP or HTTPS")
    if (
        parts.username is not None
        or parts.password is not None
        or "{" in parts.netloc
        or "}" in parts.netloc
    ):
        raise ValueError("Quicklink authority cannot contain credentials or arguments")
    # Accessing port validates malformed and out-of-range port values.
    _ = parts.port
    remainder = PLACEHOLDER.sub("", template)
    if "{" in remainder or "}" in remainder:
        raise ValueError("Unsupported quicklink placeholder")
    arguments = {}
    for match in PLACEHOLDER.finditer(template):
        name, default = match.groups()
        if name in arguments and arguments[name] != default:
            raise ValueError("Repeated quicklink arguments must have the same default")
        arguments[name] = default
    if len(arguments) > 3:
        raise ValueError("Quicklinks support at most three arguments")
    return {
        "id": entry["id"],
        "title": entry["name"],
        "subtitle": template,
        "type_label": "Quicklink",
        "category": "quicklinks",
        "keywords": ["quicklink", parts.hostname],
        "arguments": [
            {
                "name": name,
                "placeholder": name,
                "type": "text",
                "optional": default is not None,
            }
            for name, default in arguments.items()
        ],
        "data": {"url": template, "defaults": arguments},
    }


def expand_link(data, values):
    """Expand once: argument contents never become executable placeholders."""
    replacements = {}
    for index, (name, default) in enumerate(data["defaults"].items()):
        value = values[index] if index < len(values) else ""
        if not isinstance(value, str):
            raise TypeError("Quicklink arguments must be text")
        value = value or default
        if value is None:
            raise ValueError(name + " is required")
        replacements[name] = quote(value, safe="")
    return PLACEHOLDER.sub(lambda match: replacements[match[1]], data["url"])


class Quicklinks:
    id = "quicklinks"

    def __init__(self, api):
        self.api = api

    def candidates(self):
        if self.api.settings(self.id).get("enabled", True) is False:
            return []
        entries = self.api.settings(self.id).get("entries", [])
        if not isinstance(entries, list):
            raise TypeError("plugins.quicklinks.entries must be a list")
        rows, seen = [], set()
        for entry in entries:
            try:
                row = parse_link(entry)
            except (TypeError, ValueError):
                continue
            if row["id"] not in seen:
                rows.append(row)
                seen.add(row["id"])
        return rows

    def filters(self):
        return [{"id": "quicklinks", "title": "Quicklinks"}]

    def actions_for(self, candidate):
        if self.api.settings(self.id).get("enabled", True) is False:
            return []
        return [
            {"id": "open", "title": "Open Quicklink"},
            {"id": "copy", "title": "Copy URL"},
        ]

    def perform(self, candidate, action, ctx):
        if action not in ("open", "copy"):
            return None
        if self.api.settings(self.id).get("enabled", True) is False:
            return {"toast": {"style": "failure", "title": "Quicklinks are disabled"}}
        try:
            url = expand_link(candidate["data"], ctx.get("arguments") or [])
        except (TypeError, ValueError) as error:
            return {"toast": {"style": "failure", "title": str(error)}}
        if action == "copy":
            self.api.copy(url)
            return {"close": True, "visit": True, "hud": "Copied URL"}

        def open_url():
            result = subprocess.run(
                ["xdg-open", url],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=15,
                check=False,
            )
            return result.returncode == 0

        def done(result):
            if result is not True:
                self.api.notify("failure", "Could not open quicklink")

        self.api.run_in_background(open_url, done)
        return {"close": True, "visit": True}


def register(api):
    api.add_provider(Quicklinks(api))
