"""UI-thread side effects for the optional trusted extension runtime."""

import subprocess
from pathlib import Path
from urllib.parse import urlsplit

from PySide6.QtGui import QClipboard, QGuiApplication

try:
    from native import invoke
except ModuleNotFoundError:
    from host.native import invoke

MAX_TEXT = 32768


def text(value, limit=MAX_TEXT):
    if not isinstance(value, str):
        raise TypeError("Expected text")
    if len(value) > limit:
        raise ValueError("Extension text exceeds the host limit")
    return value


def native_clipboard():
    app = QGuiApplication.instance()
    if not isinstance(app, QGuiApplication):
        raise TypeError("Native clipboard requires a GUI session")
    return app.clipboard()


class ExtensionServices:
    def __init__(self, api, clipboard=native_clipboard):
        self.api, self.clipboard = api, clipboard

    def toast(self, frame):
        self.api.present(invoke("services", {"method": "ui.toast", "args": frame}))

    def request(self, method, args, reply):
        """reply(data=None, error=None); async actions acknowledge only on completion."""
        try:
            if not isinstance(args, dict):
                raise TypeError("Host operation needs an argument object")
            if method in ("clipboard.readText", "clipboard.read"):
                value = text(self.clipboard().text(QClipboard.Clipboard))
                reply(value if method.endswith("readText") else {"text": value})
            elif method == "clipboard.copy":
                self.api.copy(text(args.get("text")))
                reply()
            elif method == "clipboard.clear":
                self.clipboard().clear(QClipboard.Clipboard)
                reply()
            elif method == "clipboard.paste":
                reply(
                    error="Automatic paste is unavailable; use Copy and paste in the destination app"
                )
            elif method in ("ui.close", "ui.hud", "ui.toast"):
                self.api.present(invoke("services", {"method": method, "args": args}))
                reply()
            elif method == "open":
                self.open_target(text(args.get("target")), reply)
            else:
                raise ValueError("Unsupported host operation")
        except (TypeError, ValueError, RuntimeError):
            # Operation arguments can contain clipboard content and credentials.
            reply(error="Host operation failed or is unsupported")

    def open_target(self, target, reply):
        # Retain urllib's authority checks and pathlib's POSIX path normalization.
        if target.startswith("/"):
            target = str(Path(target))
        else:
            urlsplit(target)
        target = invoke("services", {"method": "open", "args": {"target": target}})

        def work():
            return (
                subprocess.run(
                    ["xdg-open", target],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=10,
                    check=False,
                ).returncode
                == 0
            )

        def done(result):
            reply(error=None if result is True else "Could not open extension target")

        self.api.run_in_background(work, done)
