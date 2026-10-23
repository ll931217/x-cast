"""UI-thread side effects for the optional trusted extension runtime."""

import re
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

from PySide6.QtGui import QClipboard, QGuiApplication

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
        if not isinstance(frame, dict):
            raise TypeError("Invalid toast")
        identity = text(frame.get("id"), 128)
        if not identity:
            raise ValueError("Toast needs an identity")
        if frame.get("hide") is True:
            self.api.present(
                {
                    "toast": {
                        "id": identity,
                        "hide": True,
                        "title": "",
                        "style": "success",
                    }
                }
            )
            return
        style = frame.get("style", "success")
        if style not in ("success", "failure", "animated"):
            raise ValueError("Invalid toast style")
        self.api.present(
            {
                "toast": {
                    "id": identity,
                    "style": style,
                    "title": text(frame.get("title"), 2000),
                    "message": text(frame.get("message", ""), 2000),
                }
            }
        )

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
            elif method == "ui.close":
                self.api.present({"close": True})
                reply()
            elif method == "ui.hud":
                self.api.present({"close": True, "hud": text(args.get("text"), 2000)})
                reply()
            elif method == "ui.toast":
                self.toast(args)
                reply()
            elif method == "open":
                self.open_target(text(args.get("target")), reply)
            else:
                raise ValueError("Unsupported host operation")
        except (TypeError, ValueError, RuntimeError):
            # Operation arguments can contain clipboard content and credentials.
            reply(error="Host operation failed or is unsupported")

    def open_target(self, target, reply):
        if not target or any(ord(char) < 32 for char in target):
            raise ValueError("Invalid open target")
        parsed = urlsplit(target)
        if not parsed.scheme:
            if not Path(target).is_absolute():
                raise ValueError("Open paths must be absolute")
            target = Path(target).as_uri()
        elif parsed.scheme in ("javascript", "data", "about") or not re.fullmatch(
            r"[a-z][a-z0-9+.-]*", parsed.scheme
        ):
            raise ValueError("Unsupported open target")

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
