"""Calculator: when the query is a math expression, the answer appears above the results.

    2+2          4              sqrt(16) * 3      12            2^10     1024
    20% of 50    10             100 + 10%         110           10 % 3   1  (modulo)
    sin(30)      0.5 with `angle_unit: degrees`

Enter copies the answer. Settings (config.yaml):  plugins: {calculator: {angle_unit: radians | degrees}}
A bare number or a word is never an answer, so searching for "7-zip" or "e" is unaffected.
Blood parses the bounded arithmetic grammar and formats results.
"""

import json

try:
    from native import invoke
except ModuleNotFoundError:
    from host.native import invoke

HISTORY_LIMIT = 20


def evaluate(text, degrees=False):
    """Return the formatted answer and expression, or None for a search."""
    return invoke("calculator", {"query": text, "degrees": degrees})


def format_number(value):
    """Keep the plugin's public formatting hook for callers of evaluate()."""
    return str(value)


class Calculator:
    id = "calculator"

    def __init__(self, api):
        self.api = api
        self.history_file = api.data_dir() / "calculator-history.json"
        self.history = self.load_history()

    def load_history(self):
        try:
            rows = json.loads(self.history_file.read_text())
        except (OSError, ValueError):
            return []
        if not isinstance(rows, list):
            return []
        return [
            r
            for r in rows
            if isinstance(r, dict)
            and isinstance(r.get("expression"), str)
            and isinstance(r.get("answer"), str)
        ][:HISTORY_LIMIT]

    def remember(self, expression, answer):
        self.history = (
            [{"expression": expression, "answer": answer}]
            + [r for r in self.history if r["expression"] != expression]
        )[:HISTORY_LIMIT]
        try:
            self.history_file.parent.mkdir(parents=True, exist_ok=True)
            self.history_file.write_text(json.dumps(self.history))
        except OSError:
            pass  # history is a convenience; copying still works

    def degrees(self):
        return str(self.api.settings(self.id).get("angle_unit", "radians")) == "degrees"

    def candidates(self):
        return []

    def answers(self, query):
        found = evaluate(query, self.degrees())
        if not found:
            return []
        answer, expression = found
        rows = [
            {
                "id": "answer",
                "title": answer,
                "subtitle": expression + " =",
                "type_label": "Calculator",
                "glyph": "",
                "keywords": [],
                "data": {"answer": answer, "expression": expression},
            }
        ]
        for i, past in enumerate(
            r for r in self.history if r["expression"] != expression
        ):
            rows.append(
                {
                    "id": f"history-{i}",
                    "title": past["answer"],
                    "subtitle": past["expression"] + " =",
                    "type_label": "History",
                    "glyph": "\uf1da",
                    "section": "History",
                    "keywords": [],
                    "data": dict(past),
                }
            )
        return rows

    def actions_for(self, candidate):
        return [
            {"id": "copy", "title": "Copy Answer", "icon": ""},
            {"id": "copy-equation", "title": "Copy Expression and Answer", "icon": ""},
        ]

    def perform(self, candidate, action, ctx):
        data = candidate["data"]
        if action == "copy":
            text = data["answer"]
        elif action == "copy-equation":
            text = f"{data['expression']} = {data['answer']}"
        else:
            return None
        self.api.copy(text)
        self.remember(data["expression"], data["answer"])
        return {"close": True, "hud": "Copied " + text}


def register(api):
    api.add_provider(Calculator(api))
