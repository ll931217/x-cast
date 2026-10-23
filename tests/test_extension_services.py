import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "host"))
import extension_services as services


class HostServicesTests(unittest.TestCase):
    def setUp(self):
        self.api, self.clipboard, self.reply = Mock(), Mock(), Mock()
        self.clipboard.text.return_value = "synthetic test clipboard"
        self.services = services.ExtensionServices(self.api, lambda: self.clipboard)

    def test_clipboard_roundtrip_and_clear(self):
        self.services.request("clipboard.readText", {}, self.reply)
        self.reply.assert_called_with("synthetic test clipboard")
        self.services.request("clipboard.read", {}, self.reply)
        self.reply.assert_called_with({"text": "synthetic test clipboard"})
        self.services.request("clipboard.copy", {"text": "new"}, self.reply)
        self.api.copy.assert_called_once_with("new")
        self.services.request("clipboard.clear", {}, self.reply)
        self.clipboard.clear.assert_called_once()

    def test_unsupported_paste_and_invalid_payloads_have_no_side_effects(self):
        for method, args in [
            ("clipboard.paste", {"text": "private"}),
            ("clipboard.copy", {"text": 12}),
            ("x", {}),
            ("ui.close", []),
        ]:
            self.services.request(method, args, self.reply)
            self.assertIn("error", self.reply.call_args.kwargs)
        self.api.copy.assert_not_called()
        self.api.present.assert_not_called()

    def test_native_outcomes_and_toast_lifecycle(self):
        for method, args in [
            ("ui.close", {}),
            ("ui.hud", {"text": "Copied"}),
            (
                "ui.toast",
                {
                    "id": "test",
                    "style": "animated",
                    "title": "Loading",
                    "message": "Working",
                },
            ),
        ]:
            self.services.request(method, args, self.reply)
            self.assertFalse(self.reply.call_args.kwargs)
        self.assertEqual(
            self.api.present.call_args.args[0]["toast"]["style"], "animated"
        )
        self.services.toast({"id": "test", "hide": True})
        self.assertTrue(self.api.present.call_args.args[0]["toast"]["hide"])

    def test_open_is_deferred_uses_argv_and_reports_errors(self):
        for target in (
            "https://example.com",
            "/tmp/a ; not a shell",
            "vscode://file/tmp/a",
        ):
            self.services.request("open", {"target": target}, self.reply)
            work, done = self.api.run_in_background.call_args.args
            with patch.object(
                services.subprocess, "run", return_value=SimpleNamespace(returncode=0)
            ) as run:
                done(work())
            self.assertEqual(run.call_args.args[0][0], "xdg-open")
            self.assertEqual(len(run.call_args.args[0]), 2)
            self.assertNotIn("shell", run.call_args.kwargs)
            self.assertIsNone(self.reply.call_args.kwargs["error"])
            done(RuntimeError("private"))
            self.assertEqual(
                self.reply.call_args.kwargs["error"], "Could not open extension target"
            )

    def test_invalid_open_and_large_text_fail_closed(self):
        self.api.run_in_background.reset_mock()
        for target in (
            "javascript:alert(1)",
            "data:text/plain,x",
            "relative.txt",
            "bad\nurl",
        ):
            self.services.request("open", {"target": target}, self.reply)
            self.assertIn("error", self.reply.call_args.kwargs)
        self.api.run_in_background.assert_not_called()
        self.services.request(
            "clipboard.copy", {"text": "x" * (services.MAX_TEXT + 1)}, self.reply
        )
        self.api.copy.assert_not_called()


if __name__ == "__main__":
    unittest.main()
