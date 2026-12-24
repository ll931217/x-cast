"""Configured HTTP(S) quicklinks, with up to three percent-encoded arguments.

[D] This first increment supports {name} and {name:default}, not the full
snippet placeholder language. URL authority cannot contain placeholders.
"""

import subprocess

try:
    from native import invoke
except ModuleNotFoundError:
    from host.native import invoke


def parse_link(entry):
    return invoke("quicklinks", {"op": "parse", "entry": entry})


def expand_link(data, values):
    return invoke("quicklinks", {"op": "expand", "data": data, "values": values})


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
        return invoke(self.id, {"op": "candidates", "entries": entries})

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
