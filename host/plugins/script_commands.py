"""Script Commands: Raycast-style scripts in a folder become root-search commands.

Scripts live in ~/.config/x-cast/script-commands (non-recursive). Metadata is read from
`# @raycast.<key> <value>` comment lines (also `//`, `REM`, `::`), the same as Raycast's
format, so scripts from raycast/script-commands work unchanged.

Supported: title, mode, packageName, icon, description, currentDirectoryPath, argument1..3.
[D] compact, silent and fullOutput run in the background and report the last output line as a
notification. `inline` shows the last output line as the row's subtitle and re-runs it every
`refreshTime` (10s, 5m, 1h, 1d; at least 10s). `needsConfirmation true` asks for explicit
confirmation bound to this command and its arguments.
"""

import os
import subprocess
import time
from pathlib import Path

try:
    from native import invoke
except ModuleNotFoundError:
    from host.native import invoke

MAX_BYTES = 2 * 1024 * 1024
TIMEOUT_SECONDS = 120


def parse_refresh(value):
    """Seconds between inline runs, or None when missing or invalid."""
    return invoke("scripts", {"op": "refresh", "value": value or ""})


def parse_header(text):
    """Read metadata from the leading comment block with lower-case keys."""
    return invoke("scripts", {"op": "header", "text": text})


def parse_script(path, text):
    """A command description, or None when the file is not a valid script command."""
    return invoke("scripts", {"op": "parse", "path": str(path), "text": text})


def scan(directory):
    found = []
    for path in sorted(Path(directory).glob("*")):
        try:
            if (
                ".template." in path.name
                or not path.is_file()
                or not os.access(path, os.X_OK)
                or not 0 < path.stat().st_size <= MAX_BYTES
            ):
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        script = parse_script(path, text)
        if script:
            found.append(script)
    return found


def build_args(script, values):
    """Return positional arguments or raise ValueError with a user-facing message."""
    result = invoke("scripts", {"op": "arguments", "script": script, "values": values})
    if "toast" in result:
        raise ValueError(result["toast"]["title"])
    return result["args"]


def last_line(output):
    return invoke("scripts", {"op": "lastLine", "output": output})


def run_script(script, args):
    """Return the process status and a message for the notification or inline row."""
    cwd = (Path(script["path"]).parent / script["cwd"]).resolve()
    result = {"op": "result", "title": script["title"]}
    try:
        done = subprocess.run(
            [script["path"], *args],
            cwd=cwd,
            capture_output=True,
            check=False,
            text=True,
            errors="replace",
            timeout=TIMEOUT_SECONDS,
            stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired:
        result["timeout"] = TIMEOUT_SECONDS
        return False, invoke("scripts", result)
    result.update(code=done.returncode, stdout=done.stdout, stderr=done.stderr)
    return done.returncode == 0, invoke("scripts", result)


class ScriptCommands:
    id = "script-commands"

    def __init__(self, api):
        self.api = api
        self.inline = {}  # path -> (finished at, text)
        self.running = set()  # inline paths being refreshed
        configured = api.settings(self.id).get("directories")
        self.directories = (
            [Path(d).expanduser() for d in configured]
            if isinstance(configured, list) and configured
            else [api.config_dir() / "script-commands"]
        )
        for directory in self.directories:
            directory.mkdir(parents=True, exist_ok=True)
            api.watch(directory)

    def candidates(self):
        scripts = [
            script for directory in self.directories for script in scan(directory)
        ]
        for script in scripts:
            if script["mode"] == "inline":
                self.refresh_inline(script)
        output = {path: message for path, (_, message) in self.inline.items()}
        return invoke(
            "scripts", {"op": "candidates", "scripts": scripts, "output": output}
        )

    def refresh_inline(self, script):
        path = script["path"]
        last = self.inline.get(path, (0, ""))[0]
        if path in self.running or time.time() - last < script["refresh"]:
            return
        self.running.add(path)

        def done(result):
            self.running.discard(path)
            message = result[1] if isinstance(result, tuple) else str(result)
            self.inline[path] = (time.time(), message)
            self.api.changed()

        self.api.run_in_background(lambda: run_script(script, []), done)

    def filters(self):
        packages = [s["package"] for d in self.directories for s in scan(d)]
        return invoke("scripts", {"op": "filters", "packages": packages})

    def actions_for(self, candidate):
        return invoke("scripts", {"op": "actions"})

    def perform(self, candidate, action, ctx):
        script = candidate.get("data")
        outcome = invoke(
            "scripts",
            {
                "op": "perform",
                "script": script,
                "action": action,
                "confirmed": ctx.get("confirmed", False),
                "values": ctx.get("arguments") or [],
            },
        )
        if not outcome or "args" not in outcome:
            return outcome
        args = outcome.pop("args")

        def done(result):
            ok, message = result if isinstance(result, tuple) else (False, str(result))
            self.api.notify("success" if ok else "failure", message)

        self.api.run_in_background(lambda: run_script(script, args), done)
        return outcome


def register(api):
    api.add_provider(ScriptCommands(api))
