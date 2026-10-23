"""Searchable local emoji data; clipboard only, never synthetic paste."""

import re
from pathlib import Path

DATA_PATHS = (
    Path("/usr/share/unicode/emoji/emoji-test.txt"),
    Path("/usr/share/unicode/emoji-test.txt"),
    Path("/usr/share/rofi-emoji/all_emojis.txt"),
)
# Independently curated fallback, not a claim of complete Unicode coverage.
# emoji | group | English name | familiar search aliases
CURATED = """😀|Smileys & Emotion|grinning face|happy smile grin
😂|Smileys & Emotion|face with tears of joy|lol laugh joy
🤣|Smileys & Emotion|rolling on the floor laughing|rofl lmao
😊|Smileys & Emotion|smiling face with smiling eyes|blush happy
😍|Smileys & Emotion|smiling face with heart eyes|love crush
🥰|Smileys & Emotion|smiling face with hearts|love affection
😎|Smileys & Emotion|smiling face with sunglasses|cool
🤔|Smileys & Emotion|thinking face|hmm ponder
😢|Smileys & Emotion|crying face|sad tear
😭|Smileys & Emotion|loudly crying face|sob sad
😡|Smileys & Emotion|enraged face|angry rage
🥳|Smileys & Emotion|partying face|celebrate birthday
😴|Smileys & Emotion|sleeping face|sleep tired
🤦|People & Body|person facepalming|facepalm fail
🤷|People & Body|person shrugging|shrug idk
👍|People & Body|thumbs up|+1 thumbsup yes good approve
👎|People & Body|thumbs down|-1 thumbsdown no
👋|People & Body|waving hand|wave hello goodbye
👏|People & Body|clapping hands|clap applause
🙏|People & Body|folded hands|pray please thanks
💪|People & Body|flexed biceps|strong muscle
👀|People & Body|eyes|look watching
❤️|Smileys & Emotion|red heart|love heart
💔|Smileys & Emotion|broken heart|sad heartbreak
🔥|Travel & Places|fire|lit hot flame
✨|Activities|sparkles|magic shiny
🎉|Activities|party popper|tada celebrate congratulations
🎂|Food & Drink|birthday cake|birthday dessert
☕|Food & Drink|hot beverage|coffee tea
🍕|Food & Drink|pizza|food slice
🍺|Food & Drink|beer mug|drink cheers
🌱|Animals & Nature|seedling|plant growth
🌻|Animals & Nature|sunflower|flower sun
🐈|Animals & Nature|cat|kitty meow
🐕|Animals & Nature|dog|puppy woof
🌍|Travel & Places|globe showing Europe Africa|earth world planet
🚀|Travel & Places|rocket|launch space ship
🏠|Travel & Places|house|home
💻|Objects|laptop|computer code work
📌|Objects|pushpin|pin reminder
📅|Objects|calendar|date schedule
📝|Objects|memo|note write pencil
💡|Objects|light bulb|idea lightbulb
🔒|Objects|locked|lock secure privacy
🔑|Objects|key|password unlock
🔧|Objects|wrench|tool fix settings
✅|Symbols|check mark button|check done yes success
❌|Symbols|cross mark|no error cancel failure
⚠️|Symbols|warning|alert caution
💯|Symbols|hundred points|100 perfect
♻️|Symbols|recycling symbol|recycle environment
🏳️‍🌈|Flags|rainbow flag|pride lgbtq
🇺🇦|Flags|flag Ukraine|ukraine
"""
ALIASES = {
    "👍": ["+1", "thumbsup", ":thumbsup:"],
    "👎": ["-1", "thumbsdown"],
    "🎉": ["tada", ":tada:"],
    "❤️": ["heart", ":heart:"],
    "😂": ["lol", "joy", ":joy:"],
    "🚀": ["shipit", "launch"],
}


def parse_data(text, unicode_format=False):
    """Read fully-qualified Unicode sequences or rofi-emoji TSV, skipping bad rows."""
    rows, seen, group = [], set(), "Emoji"
    for line in text.splitlines():
        if unicode_format:
            if line.startswith("# group:"):
                group = line.partition(":")[2].strip()
            match = re.match(
                r"^([0-9A-F ]+)\s*; fully-qualified\s*# \S+ E[\d.]+ (.+)$", line
            )
            if not match:
                continue
            try:
                emoji = "".join(chr(int(cp, 16)) for cp in match[1].split())
            except (ValueError, OverflowError):
                continue
            name, aliases = match[2], []
        else:
            parts = line.split("\t")
            if len(parts) < 4:
                continue
            emoji, group, _, name = parts[:4]
            aliases = parts[4].split(" | ") if len(parts) > 4 else []
        if not emoji or not name or emoji in seen:
            continue
        seen.add(emoji)
        slug = name.replace(" ", "_").replace("-", "_")
        rows.append(
            {
                "id": "-".join(f"{ord(c):x}" for c in emoji),
                "title": emoji + "  " + name,
                "subtitle": group + " · Copy emoji",
                "keywords": [
                    "emoji",
                    name,
                    slug,
                    ":" + slug + ":",
                    *aliases,
                    *ALIASES.get(emoji, []),
                ],
                "type_label": "Emoji",
                "category": "emoji-" + group,
                "root": "searching",
                "data": emoji,
            }
        )
    return rows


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
    text = "\n".join(
        "\t".join([emoji, group, "", name, aliases.replace(" ", " | ")])
        for emoji, group, name, aliases in (
            line.split("|") for line in CURATED.splitlines()
        )
    )
    return parse_data(text)


class EmojiPicker:
    id = "emoji-picker"

    def __init__(self, api):
        self.api, self.rows, self.loading = api, [], False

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
            self.rows = result
            if self.enabled():
                self.api.changed()

    def filters(self):
        if not self.enabled():
            return []
        return [
            {"id": key, "title": "Emoji: " + key[6:]}
            for key in sorted({r["category"] for r in self.rows})
        ]

    def actions_for(self, candidate):
        return [{"id": "copy", "title": "Copy Emoji"}] if self.enabled() else []

    def perform(self, candidate, action, ctx):
        if action != "copy":
            return None
        if not self.enabled():
            return {"toast": {"style": "failure", "title": "Emoji picker is disabled"}}
        row = next((r for r in self.rows if r["id"] == candidate.get("id")), None)
        if row is None:
            return {
                "toast": {"style": "failure", "title": "Emoji is no longer available"}
            }
        self.api.copy(row["data"])
        return {"close": True, "visit": True, "hud": "Copied emoji"}


def register(api):
    api.add_provider(EmojiPicker(api))
