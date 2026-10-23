import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "host" / "plugins"))
import quicklinks


def link(url="https://example.com/search?q={query}", **extra):
    return {"id": "search", "name": "Search Example", "url": url, **extra}


class QuicklinkTests(unittest.TestCase):
    def test_arguments_defaults_and_repetition(self):
        row = quicklinks.parse_link(
            link("https://example.com/{query}?q={query}&lang={lang:en}")
        )
        self.assertEqual([arg["name"] for arg in row["arguments"]], ["query", "lang"])
        self.assertFalse(row["arguments"][0]["optional"])
        self.assertTrue(row["arguments"][1]["optional"])
        self.assertEqual(
            quicklinks.expand_link(row["data"], ["a/b &🙂"]),
            "https://example.com/a%2Fb%20%26%F0%9F%99%82?q=a%2Fb%20%26%F0%9F%99%82&lang=en",
        )

    def test_argument_contents_are_not_reexpanded(self):
        row = quicklinks.parse_link(link())
        self.assertEqual(
            quicklinks.expand_link(row["data"], ["{query}"]),
            "https://example.com/search?q=%7Bquery%7D",
        )

    def test_invalid_entries(self):
        for entry in [
            None,
            {},
            link(id=3),
            link(name=""),
            link("file:///etc/passwd"),
            link("javascript:alert(1)"),
            link("https://{host}/"),
            link("https://user:password@example.com/"),
            link("https://example.com:99999/"),
            link("https://example.com/\n"),
            link("https://example.com/{bad name}"),
            link("https://example.com/{a}/{b}/{c}/{d}"),
            link("https://example.com/{a}/{a:default}"),
        ]:
            with self.subTest(entry=entry), self.assertRaises((TypeError, ValueError)):
                quicklinks.parse_link(entry)

    def test_required_and_empty_default(self):
        row = quicklinks.parse_link(link())
        for values in ([], [""], [12]):
            with self.assertRaises((TypeError, ValueError)):
                quicklinks.expand_link(row["data"], values)
        row = quicklinks.parse_link(link("https://example.com/{query:}"))
        self.assertEqual(
            quicklinks.expand_link(row["data"], []), "https://example.com/"
        )

    def test_provider_reload_and_invalid_siblings(self):
        api = Mock()
        api.settings.return_value = {"entries": [None, link(), link(name="Duplicate")]}
        provider = quicklinks.Quicklinks(api)
        self.assertEqual(len(provider.candidates()), 1)
        api.settings.return_value = {"entries": [link(name="Updated")]}
        self.assertEqual(provider.candidates()[0]["title"], "Updated")
        api.settings.return_value = {"entries": "bad"}
        with self.assertRaises(TypeError):
            provider.candidates()

    def test_copy_and_missing_argument_feedback(self):
        api = Mock()
        provider = quicklinks.Quicklinks(api)
        row = quicklinks.parse_link(link())
        outcome = provider.perform(row, "copy", {})
        self.assertEqual(outcome["toast"]["style"], "failure")
        api.copy.assert_not_called()
        self.assertTrue(
            provider.perform(row, "copy", {"arguments": ["hello world"]})["visit"]
        )
        api.copy.assert_called_once_with("https://example.com/search?q=hello%20world")
        self.assertIsNone(provider.perform(row, "delete", {}))

    def test_disable_expires_candidates_and_stale_actions(self):
        api = Mock()
        api.settings.return_value = {"entries": [link()], "enabled": False}
        provider = quicklinks.Quicklinks(api)
        row = quicklinks.parse_link(link())
        self.assertEqual(provider.candidates(), [])
        self.assertEqual(provider.actions_for(row), [])
        self.assertEqual(
            provider.perform(row, "copy", {"arguments": ["a"]})["toast"]["style"],
            "failure",
        )
        api.copy.assert_not_called()

    def test_open_is_deferred_and_reports_failure(self):
        api = Mock()
        provider = quicklinks.Quicklinks(api)
        row = quicklinks.parse_link(link())
        with patch.object(quicklinks.subprocess, "run") as run:
            self.assertTrue(
                provider.perform(row, "open", {"arguments": ["a;b"]})["close"]
            )
            run.assert_not_called()
            work, done = api.run_in_background.call_args.args
            run.return_value.returncode = 1
            done(work())
            self.assertEqual(
                run.call_args.args[0],
                ["xdg-open", "https://example.com/search?q=a%3Bb"],
            )
            api.notify.assert_called_once_with("failure", "Could not open quicklink")
            api.notify.reset_mock()
            done(RuntimeError("failure"))
            api.notify.assert_called_once()

    def test_register(self):
        api = Mock()
        quicklinks.register(api)
        self.assertIsInstance(api.add_provider.call_args.args[0], quicklinks.Quicklinks)

    def test_real_host_load_search_actions_and_copy(self):
        from PySide6.QtCore import QCoreApplication

        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "host"))
        import plugins

        app = QCoreApplication.instance() or QCoreApplication([])
        self.assertIsNotNone(app)
        config = {"plugins": {"quicklinks": {"entries": [link()]}}}
        with tempfile.TemporaryDirectory() as directory:
            host = plugins.PluginHost(directory, lambda: config)
            host.load(Path(quicklinks.__file__))
            [row] = json.loads(host.candidates("quicklinks"))
            self.assertEqual(row["id"], "quicklinks:search")
            self.assertEqual(row["title"], "Search Example")
            self.assertEqual(row["typeLabel"], "Quicklink")
            self.assertEqual(row["arguments"][0]["placeholder"], "query")
            actions = json.loads(host.actionsFor("quicklinks", json.dumps(row)))
            self.assertEqual(
                [a["title"] for a in actions], ["Open Quicklink", "Copy URL"]
            )
            with patch.object(host, "copy") as copy:
                outcome = json.loads(
                    host.perform(
                        "quicklinks",
                        json.dumps(row),
                        "copy",
                        '{"arguments":["a/b"]}',
                    )
                )
                self.assertEqual(outcome["hud"], "Copied URL")
                copy.assert_called_once_with("https://example.com/search?q=a%2Fb")
            config["plugins"]["quicklinks"]["entries"] = []
            self.assertEqual(json.loads(host.candidates("quicklinks")), [])


if __name__ == "__main__":
    unittest.main()
