"""Searchable local emoji data; clipboard only, never synthetic paste."""

from pathlib import Path

try:
    from native import invoke
except ModuleNotFoundError:  # Standalone plugin imports from the repository root.
    from host.native import invoke

DATA_PATHS = (
    Path("/usr/share/unicode/emoji/emoji-test.txt"),
    Path("/usr/share/unicode/emoji-test.txt"),
    Path("/usr/share/rofi-emoji/all_emojis.txt"),
)


def parse_data(text, unicode_format=False):
    return invoke("emoji", {"op": "parse", "text": text, "unicode": unicode_format})


def load_data():
    for path in DATA_PATHS:
        try:
            rows = parse_data(
                path.read_text(encoding="utf-8"), path.name == "emoji-test.txt"
            )
        except (OSError, UnicodeError):
            continue
        if rows:
            return rows
    return invoke("emoji", {"op": "fallback"})


class EmojiPicker:
    id = "emoji-picker"

    def __init__(self, api):
        self.api, self.rows, self.loading = api, [], False
        self._filters, self._by_id = [], {}

    def enabled(self):
        return self.api.settings(self.id).get("enabled", True) is not False

    def candidates(self):
        if not self.enabled():
            return []
        if not self.rows and not self.loading:
            self.loading = True
            self.api.run_in_background(load_data, self.loaded)
        return self.rows

    def loaded(self, result):
        self.loading = False
        if isinstance(result, list):
            self._filters = invoke(
                "emoji",
                {"op": "filters", "categories": [row["category"] for row in result]},
            )
            self._by_id = {row["id"]: row["data"] for row in result}
            self.rows = result
            if self.enabled():
                self.api.changed()

    def filters(self):
        return self._filters if self.enabled() else []

    def actions_for(self, candidate):
        return invoke("emoji", {"op": "actions"}) if self.enabled() else []

    def perform(self, candidate, action, ctx):
        key = candidate.get("id")
        emoji = self._by_id.get(key, "") if isinstance(key, str) else ""
        outcome = invoke(
            "emoji",
            {
                "op": "perform",
                "action": action,
                "enabled": self.enabled(),
                "id": key,
                "emoji": emoji,
            },
        )
        if outcome and "copy" in outcome:
            self.api.copy(outcome.pop("copy"))
        return outcome


def register(api):
    api.add_provider(EmojiPicker(api))
