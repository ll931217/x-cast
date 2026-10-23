import json
import sys
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "host" / "plugins"))
import snippets


def entry(text="Hello", **extra):
    return {"id": "hello", "name": "Greeting", "text": text, **extra}


def expand(text, values=None, **options):
    return snippets.expand_text(
        snippets.parse_entry(entry(text))["data"], values or [], **options
    )


class SnippetTests(unittest.TestCase):
    def test_literal_code_braces_and_multiline(self):
        for text in [
            "function f() { return {x: 1}; }\n",
            "{unknown}",
            "{{date}}",
            "你好 👋",
        ]:
            self.assertEqual(expand(text, clipboard=Mock()), text)

    def test_arguments_repeat_defaults_and_literal_replacement(self):
        text = '{argument name="Who"} / {argument name="Who"} / {argument name="Place" default="World"}'
        self.assertEqual(
            expand(text, ["{date}"], clipboard=Mock()), "{date} / {date} / World"
        )
        row = snippets.parse_entry(entry(text))
        self.assertEqual(len(row["arguments"]), 2)
        self.assertTrue(row["arguments"][1]["optional"])

    def test_invalid_arguments(self):
        for token in [
            "{argument}",
            '{argument foo="a"}',
            '{argument name="x" name="y"}',
            '{argument name="unterminated}',
            '{argument name="a" default="1"} {argument name="a"}',
            " ".join(f'{{argument name="{i}"}}' for i in range(4)),
        ]:
            with self.subTest(token=token), self.assertRaises(ValueError):
                snippets.parse_entry(entry(token))

    def test_missing_and_empty_default(self):
        with self.assertRaises(ValueError):
            expand('{argument name="Who"}', clipboard=Mock())
        self.assertEqual(
            expand('{argument name="Who" default=""}', clipboard=Mock()), ""
        )
        with self.assertRaises(TypeError):
            expand('{argument name="Who"}', [12], clipboard=Mock())

    def test_clipboard_uuid_and_dates_share_snapshot(self):
        clipboard = Mock(return_value="private {date}")
        new_uuid = Mock(return_value="example-uuid")
        now = datetime(2026, 10, 23, 12, 34, 56, tzinfo=UTC)
        self.assertEqual(
            expand(
                "{clipboard}/{clipboard}/{uuid}/{uuid}/{date}/{time}/{datetime}/{cursor}",
                clipboard=clipboard,
                new_uuid=new_uuid,
                now=now,
            ),
            "private {date}/private {date}/example-uuid/example-uuid/2026-10-23/12:34:56/2026-10-23T12:34:56+0000/",
        )
        clipboard.assert_called_once()
        new_uuid.assert_called_once()

    def test_clipboard_not_read_for_plain_snippets(self):
        clipboard = Mock(side_effect=RuntimeError("unavailable"))
        self.assertEqual(expand("plain", clipboard=clipboard), "plain")
        clipboard.assert_not_called()

    def test_validation_and_size_bounds(self):
        for bad in (
            None,
            {},
            entry(text=1),
            entry(id=""),
            entry(keywords="word"),
            entry("a" * (snippets.MAX_TEXT + 1)),
        ):
            with self.assertRaises((ValueError, TypeError)):
                snippets.parse_entry(bad)
        with self.assertRaises(ValueError):
            expand("{clipboard}", clipboard=lambda: "a" * (snippets.MAX_TEXT + 1))

    def test_provider_live_config_copy_and_failure(self):
        api = Mock()
        api.settings.return_value = {
            "entries": [None, entry(), entry(name="Duplicate")]
        }
        provider = snippets.Snippets(api)
        [row] = provider.candidates()
        self.assertEqual(row["title"], "Greeting")
        self.assertTrue(provider.perform(row, "copy", {})["visit"])
        api.copy.assert_called_once_with("Hello")
        self.assertIsNone(provider.perform(row, "delete", {}))
        row = snippets.parse_entry(entry("{clipboard}"))
        with patch.object(
            snippets,
            "clipboard_text",
            side_effect=RuntimeError("Clipboard unavailable"),
        ):
            self.assertEqual(
                provider.perform(row, "copy", {})["toast"]["style"], "failure"
            )
        api.settings.return_value = {"entries": []}
        self.assertEqual(provider.candidates(), [])
        api.settings.return_value = {"entries": [entry()], "enabled": False}
        self.assertEqual(provider.candidates(), [])
        self.assertEqual(provider.actions_for(row), [])
        api.copy.reset_mock()
        self.assertEqual(provider.perform(row, "copy", {})["toast"]["style"], "failure")
        api.copy.assert_not_called()

    def test_real_host_load_copy(self):
        from PySide6.QtCore import QCoreApplication

        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "host"))
        import plugins

        app = QCoreApplication.instance() or QCoreApplication([])
        self.assertIsNotNone(app)
        config = {"plugins": {"snippets": {"entries": [entry()]}}}
        with tempfile.TemporaryDirectory() as directory:
            host = plugins.PluginHost(directory, lambda: config)
            host.load(Path(snippets.__file__))
            [row] = json.loads(host.candidates("snippets"))
            self.assertEqual(row["id"], "snippets:hello")
            with patch.object(host, "copy") as copy:
                result = json.loads(
                    host.perform("snippets", json.dumps(row), "copy", "{}")
                )
                self.assertEqual(result["hud"], "Copied snippet")
                copy.assert_called_once_with("Hello")


if __name__ == "__main__":
    unittest.main()
