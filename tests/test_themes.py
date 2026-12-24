import json
import os
import random
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml
from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "host"))
from userconfig import HostConfig

app = QCoreApplication.instance() or QCoreApplication([])


class ThemeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.directory = Path(self.tmp.name)
        self.env = patch.dict(os.environ, {"X_CAST_CONFIG_DIR": self.tmp.name})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.path = self.directory / "theme.yaml"
        self.hosts = []
        self.addCleanup(self.dispose)
        self.host = self.new_host()

    def dispose(self):
        for host in self.hosts:
            host.deleteLater()
        app.sendPostedEvents()
        app.processEvents()

    def new_host(self):
        host = HostConfig()
        self.hosts.append(host)
        return host

    def settings(self, host=None):
        result = json.loads((host or self.host).getThemeSettings())
        self.assertTrue(result["ok"], result)
        return result["data"]

    def update(self, **changes):
        request = {"revision": self.settings()["revision"], **changes}
        return json.loads(self.host.updateThemeSettings(json.dumps(request)))

    def test_current_external_values_are_reported_without_write_bounds_or_rewriting(
        self,
    ):
        raw = {
            "font": {
                "body": 64,
                "caption": 2.5,
                "body_small": 7,
                "title": 80,
                "heading": 96,
                "family": " ",
            },
            "corner_radius": 60,
            "gap": 128,
            "future_key": {"keep_me": True},
        }
        self.path.write_text(yaml.safe_dump(raw))
        host = self.new_host()
        before = self.path.read_bytes()
        data = self.settings(host)
        self.assertEqual(data["values"]["font"]["body"], 64)
        self.assertEqual(data["values"]["font"]["caption"], 2.5)
        self.assertEqual(data["values"]["font"]["bodySmall"], 7)
        self.assertEqual(data["values"]["font"]["title"], 80)
        self.assertEqual(data["values"]["font"]["heading"], 96)
        self.assertEqual(data["values"]["font"]["family"], " ")
        self.assertEqual(
            (data["values"]["cornerRadius"], data["values"]["gap"]), (60, 128)
        )
        self.assertEqual(host.theme["font"]["body"], 64)
        self.assertEqual(self.path.read_bytes(), before)
        result = self.update(patch={"colors": {"text": "#abc"}})
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["data"]["values"]["font"], data["values"]["font"])
        self.assertEqual(result["data"]["values"]["cornerRadius"], 60)
        self.assertEqual(result["data"]["values"]["gap"], 128)
        saved = yaml.safe_load(self.path.read_text())
        for key, value in raw.items():
            self.assertEqual(saved[key], value)
        for invalid in ({"font": {"body": 64}}, {"cornerRadius": 60}, {"gap": 128}):
            self.assertFalse(self.update(patch=invalid)["ok"])

    def test_current_nonfinite_or_non_numeric_sizes_fall_back_without_rewriting(self):
        for invalid in (
            float("inf"),
            float("-inf"),
            float("nan"),
            -2,
            True,
            "64",
            None,
        ):
            with self.subTest(invalid=invalid):
                self.path.write_text(
                    yaml.safe_dump(
                        {
                            "font": {"body": invalid},
                            "corner_radius": invalid,
                            "gap": invalid,
                        }
                    )
                )
                before = self.path.read_bytes()
                values = self.settings()["values"]
                self.assertEqual(values["font"]["body"], 14)
                self.assertEqual((values["cornerRadius"], values["gap"]), (8, 10))
                self.assertEqual(self.path.read_bytes(), before)
        self.path.write_text("font: {body: 0}\ncorner_radius: 0\ngap: 0\n")
        values = self.settings()["values"]
        self.assertEqual(values["font"]["body"], 14)
        self.assertEqual((values["cornerRadius"], values["gap"]), (0, 0))

    def test_preview_new_import_resolves_without_writes_state_changes_or_signals(self):
        source = self.directory / "preview.toml"
        source.write_text(
            '[colors.primary]\nbackground = "#112233"\nforeground = "#abcdef"\n'
        )
        before = {p.name: p.read_bytes() for p in self.directory.iterdir()}
        state = self.host.theme
        signals = []
        self.host.themeChanged.connect(lambda: signals.append(True))
        initial = self.settings()
        request = json.dumps(
            {
                "revision": initial["revision"],
                "preset": "gruvbox",
                "patch": {"fromAlacritty": str(source), "colors": {"text": "#123"}},
            }
        )
        result = json.loads(self.host.previewThemeSettings(request))
        self.assertTrue(result["ok"], result)
        data = result["data"]
        self.assertEqual(set(data), {"values", "preset", "presets", "revision"})
        self.assertEqual(data["revision"], initial["revision"])
        self.assertEqual(data["presets"], initial["presets"])
        self.assertEqual(data["preset"], "alacritty")
        self.assertEqual(data["values"]["colors"]["background"], "#112233")
        self.assertEqual(data["values"]["colors"]["text"], "#123")
        self.assertEqual(data["values"]["fromAlacritty"], str(source))
        self.assertEqual(
            {p.name: p.read_bytes() for p in self.directory.iterdir()}, before
        )
        self.assertEqual(self.host.theme, state)
        self.assertEqual(signals, [])
        self.assertEqual(self.settings(), initial)
        updated = json.loads(self.host.updateThemeSettings(request))
        self.assertTrue(updated["ok"], updated)
        self.assertEqual(updated["data"]["values"], data["values"])
        self.assertEqual(updated["data"]["preset"], data["preset"])
        self.assertGreaterEqual(
            self.host.metaObject().indexOfMethod("previewThemeSettings(QString)"), 0
        )

    def test_invalid_preview_is_safe_and_checks_revision_and_current_yaml(self):
        revision = self.settings()["revision"]
        state = self.host.theme
        signals = []
        self.host.themeChanged.connect(lambda: signals.append(True))
        requests = ["not json", "null"]
        requests += [
            json.dumps({"revision": revision, **changes})
            for changes in (
                {"preset": "unknown"},
                {"patch": {"font": {"body": 64}}},
                {"patch": {"cornerRadius": 60}},
                {"patch": {"gap": 128}},
                {"patch": {"fromAlacritty": str(self.directory / "missing.toml")}},
                {"patch": {"colors": {"text": "red"}}},
                {"patch": {"font": {"body": True}}},
            )
        ]
        before = self.path.read_bytes()
        for request in requests:
            with self.subTest(request=request):
                result = json.loads(self.host.previewThemeSettings(request))
                self.assertFalse(result["ok"], result)
                self.assertTrue(result["error"])
                self.assertEqual(self.path.read_bytes(), before)
                self.assertEqual(self.host.theme, state)
        request = json.dumps({"revision": revision, "patch": {"gap": 12}})
        self.path.write_text("gap: 29\n")
        result = json.loads(self.host.previewThemeSettings(request))
        self.assertFalse(result["ok"], result)
        self.assertIn("conflict", result["error"])
        self.assertEqual(self.path.read_text(), "gap: 29\n")
        self.path.write_text("colors: [")
        result = json.loads(self.host.previewThemeSettings(request))
        self.assertFalse(result["ok"], result)
        self.assertEqual(self.path.read_text(), "colors: [")
        self.assertEqual(self.host.theme, state)
        self.assertEqual(signals, [])

    def test_seeded_valid_patch_roundtrips_preserve_unknown_keys(self):
        rng = random.Random(20261020)
        unknown = {
            "future_root": {"snake_key": [{"bodySmall": 77, "fromAlacritty": "keep"}]}
        }
        self.path.write_text(
            yaml.safe_dump(
                {
                    **unknown,
                    "colors": {"future_color": {"selectedText": "keep"}},
                    "font": {"future_font": {"iconFamily": "keep"}},
                }
            )
        )
        color_keys = [
            "background",
            "text",
            "selectedText",
            "selectedBackground",
            "border",
            "error",
        ]
        font_sizes = ["caption", "bodySmall", "body", "title", "heading"]
        for case in range(20):
            with self.subTest(case=case):
                colors = {
                    key: "#"
                    + "".join(
                        rng.choice("0123456789abcdefABCDEF")
                        for _ in range(rng.choice((3, 6, 8)))
                    )
                    for key in rng.sample(color_keys, rng.randint(1, len(color_keys)))
                }
                fonts = {
                    key: rng.randint(8, 48)
                    for key in rng.sample(font_sizes, rng.randint(1, len(font_sizes)))
                }
                fonts.update(family=f"Family {case}", iconFamily=f"Icons {case}")
                patch_values = {
                    "colors": colors,
                    "font": fonts,
                    "cornerRadius": rng.randint(0, 32),
                    "gap": rng.randint(0, 64),
                }
                before = self.path.read_bytes()
                revision = self.settings()["revision"]
                request = json.dumps({"revision": revision, "patch": patch_values})
                preview = json.loads(self.host.previewThemeSettings(request))
                self.assertTrue(preview["ok"], preview)
                self.assertEqual(preview["data"]["revision"], revision)
                self.assertEqual(self.path.read_bytes(), before)
                result = json.loads(self.host.updateThemeSettings(request))
                self.assertTrue(result["ok"], result)
                self.assertEqual(result["data"]["values"], preview["data"]["values"])
                for section in ("colors", "font"):
                    for key, value in patch_values[section].items():
                        self.assertEqual(result["data"]["values"][section][key], value)
                for key in ("cornerRadius", "gap"):
                    self.assertEqual(result["data"]["values"][key], patch_values[key])
                self.assertEqual(self.settings(self.new_host()), result["data"])
                saved = yaml.safe_load(self.path.read_text())
                self.assertEqual(saved["future_root"], unknown["future_root"])
                self.assertEqual(
                    saved["colors"]["future_color"], {"selectedText": "keep"}
                )
                self.assertEqual(saved["font"]["future_font"], {"iconFamily": "keep"})

    def test_preset_persists_preserving_fonts_layout_and_unknown_keys(self):
        original = {
            "from_alacritty": "/old/theme.toml",
            "font": {
                "family": "Test Sans",
                "body_small": 17,
                "future_font_key": {"keep_me": 1},
            },
            "corner_radius": 3,
            "gap": 4,
            "colors": {"text": "#123", "future_color_key": {"keep_me": 2}},
            "future_root_key": {"snake_case_key": [{"another_key": True}]},
        }
        self.path.write_text(yaml.safe_dump(original))
        self.path.chmod(0o640)
        signals = []
        self.host.themeChanged.connect(lambda: signals.append(True))
        result = self.update(preset="gruvbox", patch={"colors": {"border": "#abc"}})
        self.assertTrue(result["ok"], result)
        data = result["data"]
        self.assertEqual(data["preset"], "custom")
        self.assertEqual(data["values"]["colors"]["background"], "#282828")
        self.assertEqual(data["values"]["colors"]["border"], "#abc")
        self.assertEqual(data["values"]["font"]["bodySmall"], 17)
        saved = yaml.safe_load(self.path.read_text())
        self.assertNotIn("from_alacritty", saved)
        for key in ("font", "corner_radius", "gap", "future_root_key"):
            self.assertEqual(saved[key], original[key])
        self.assertEqual(saved["colors"]["future_color_key"], {"keep_me": 2})
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o640)
        self.assertEqual(signals, [True])
        self.assertEqual(self.host.theme["colors"]["background"], "#282828")
        self.assertEqual(self.settings(self.new_host()), data)

    def test_custom_patch_validates_and_persists_zero_and_color_formats(self):
        for color in ("#abc", "#A1b2C3", "#80112233"):
            result = self.update(
                patch={
                    "colors": {"selectedText": color},
                    "font": {
                        "family": "Example",
                        "iconFamily": "Icons",
                        "bodySmall": 48,
                    },
                    "cornerRadius": 0,
                    "gap": 0,
                }
            )
            self.assertTrue(result["ok"], result)
            values = result["data"]["values"]
            self.assertEqual(values["colors"]["selectedText"], color)
            self.assertEqual((values["cornerRadius"], values["gap"]), (0, 0))
            self.assertEqual(self.host.theme["cornerRadius"], 0)
            self.assertEqual(self.settings(self.new_host())["values"], values)
        raw = yaml.safe_load(self.path.read_text())
        self.assertEqual(raw["font"]["body_small"], 48)
        self.assertNotIn("bodySmall", raw["font"])
        self.assertEqual(raw["colors"]["selected_text"], "#80112233")

    def test_alacritty_new_source_clears_old_overrides_same_source_preserves(self):
        source = self.directory / "source.toml"
        source.write_text(
            '[colors.primary]\nbackground = "#112233"\nforeground = "#abcdef"\n'
        )
        other = self.directory / "other.toml"
        other.write_text(
            '[colors.primary]\nbackground = "#445566"\nforeground = "#fedcba"\n'
        )
        self.path.write_text(
            yaml.safe_dump(
                {
                    "colors": {
                        "background": "#999999",
                        "future_color": {"keep_me": True},
                    },
                    "font": {"family": "Keep Me"},
                    "gap": 0,
                }
            )
        )
        result = self.update(
            patch={"fromAlacritty": str(source), "colors": {"text": "#123"}}
        )
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["data"]["preset"], "alacritty")
        self.assertEqual(result["data"]["values"]["colors"]["background"], "#112233")
        self.assertEqual(result["data"]["values"]["colors"]["text"], "#123")
        result = self.update(patch={"fromAlacritty": str(source)})
        self.assertEqual(result["data"]["values"]["colors"]["text"], "#123")
        source.write_text(
            '[colors.primary]\nbackground = "#222333"\nforeground = "#bbbccc"\n'
        )
        self.assertEqual(self.settings()["values"]["colors"]["background"], "#222333")
        result = self.update(patch={"fromAlacritty": str(other)})
        self.assertEqual(result["data"]["values"]["colors"]["text"], "#fedcba")
        self.assertEqual(
            yaml.safe_load(self.path.read_text())["colors"]["future_color"],
            {"keep_me": True},
        )
        self.assertEqual(result["data"]["values"]["font"]["family"], "Keep Me")
        current = result["data"]["values"]["colors"]
        result = self.update(patch={"fromAlacritty": ""})
        self.assertEqual(result["data"]["values"]["colors"], current)
        self.assertEqual(result["data"]["preset"], "custom")
        self.assertNotIn("from_alacritty", yaml.safe_load(self.path.read_text()))
        other.write_text('[colors.primary]\nbackground = "#000000"\n')
        self.assertEqual(self.settings()["values"]["colors"], current)

    def test_invalid_requests_do_not_mutate_file_state_or_emit(self):
        before = self.path.read_bytes()
        state = self.host.theme
        signals = []
        self.host.themeChanged.connect(lambda: signals.append(True))
        revision = self.settings()["revision"]
        patches = [
            None,
            [],
            {"unknown_key": 1},
            {"colors": []},
            {"font": None},
            {"colors": {"selected_text": "#abc"}},
            {"colors": {"text": 123}},
            {"colors": {"text": "red"}},
            {"colors": {"text": "#12345"}},
            {"colors": {"text": "#123\n"}},
            {"font": {"body_small": 12}},
            {"font": {"family": "  "}},
            {"font": {"iconFamily": ""}},
            {"font": {"body": 7}},
            {"font": {"caption": 49}},
            {"font": {"title": True}},
            {"font": {"heading": 16.0}},
            {"cornerRadius": -1},
            {"cornerRadius": 33},
            {"gap": True},
            {"gap": 65},
            {"fromAlacritty": 1},
            {"fromAlacritty": "https://example.com/theme.toml"},
            {"fromAlacritty": "\x00"},
        ]
        requests = [
            "not json",
            "[]",
            "null",
            "{}",
            json.dumps({"revision": revision, "preset": "missing"}),
            json.dumps({"revision": revision, "preset": []}),
            json.dumps({"revision": revision, "unknown": 1}),
            f'{{"revision":"{revision}","patch":{{"gap":1,"gap":2}}}}',
        ]
        requests += [
            json.dumps({"revision": revision, "patch": value}) for value in patches
        ]
        for request in requests:
            with self.subTest(request=request):
                result = json.loads(self.host.updateThemeSettings(request))
                self.assertFalse(result["ok"], result)
                self.assertTrue(result["error"])
                self.assertEqual(self.path.read_bytes(), before)
                self.assertEqual(self.host.theme, state)
        self.assertEqual(signals, [])

    def test_invalid_local_imports_do_not_mutate(self):
        before = self.path.read_bytes()
        for text in (
            "not toml = [",
            '[colors.primary]\nbackground = "red"',
            "[other]\nvalue = 1",
        ):
            source = self.directory / "bad.toml"
            source.write_text(text)
            result = self.update(patch={"fromAlacritty": str(source)})
            self.assertFalse(result["ok"], result)
            self.assertIn("Alacritty", result["error"])
            self.assertEqual(self.path.read_bytes(), before)
        for source in (
            self.directory / "missing.toml",
            self.directory,
            Path("~x_cast_nonexistent_user_4c91/theme.toml"),
        ):
            result = self.update(patch={"fromAlacritty": str(source)})
            self.assertFalse(result["ok"], result)
            self.assertEqual(self.path.read_bytes(), before)

    def test_retarget_before_apply_rejects_identical_contents(self):
        first = self.directory / "first.yaml"
        second = self.directory / "second.yaml"
        self.path.rename(first)
        original = first.read_bytes()
        second.write_bytes(original)
        self.path.symlink_to(first)
        request = json.dumps(
            {"revision": self.settings()["revision"], "patch": {"gap": 17}}
        )
        self.path.unlink()
        self.path.symlink_to(second)
        for operation in (
            self.host.previewThemeSettings,
            self.host.updateThemeSettings,
        ):
            result = json.loads(operation(request))
            self.assertFalse(result["ok"], result)
            self.assertIn("conflict", result["error"])
        self.assertEqual(first.read_bytes(), original)
        self.assertEqual(second.read_bytes(), original)

    def test_import_rejects_fifo_and_oversize_before_parsing(self):
        fifo = self.directory / "pipe"
        os.mkfifo(fifo)
        large = self.directory / "large.toml"
        large.write_bytes(
            b'[colors.primary]\nbackground = "#123456"\n#' + b"x" * (1024 * 1024)
        )
        before = self.path.read_bytes()
        revision = self.settings()["revision"]
        for source, reason in ((large, "1 MiB"), (fifo, "regular file")):
            request = json.dumps(
                {"revision": revision, "patch": {"fromAlacritty": str(source)}}
            )
            for operation in (
                self.host.previewThemeSettings,
                self.host.updateThemeSettings,
            ):
                result = json.loads(operation(request))
                self.assertFalse(result["ok"], result)
                self.assertIn(reason, result["error"])
                self.assertEqual(self.path.read_bytes(), before)

    def test_manual_edit_conflicts_even_after_watcher_reload(self):
        revision = self.settings()["revision"]
        manual = self.path.read_text() + "\n# manual edit\nfuture_key: {keep_me: 42}\n"
        self.path.write_text(manual)
        loop = QEventLoop()
        QTimer.singleShot(400, loop.quit)
        loop.exec()
        result = json.loads(
            self.host.updateThemeSettings(
                json.dumps({"revision": revision, "patch": {"gap": 9}})
            )
        )
        self.assertFalse(result["ok"], result)
        self.assertIn("conflict", result["error"])
        self.assertEqual(self.path.read_text(), manual)
        self.assertTrue(self.update(patch={"gap": 9})["ok"])
        self.assertEqual(
            yaml.safe_load(self.path.read_text())["future_key"], {"keep_me": 42}
        )

    def test_invalid_yaml_and_unreadable_file_are_not_overwritten(self):
        revision = self.settings()["revision"]
        for invalid in ("colors: [", "[]", "colors: []", "font: wrong", "colors: null"):
            self.path.write_text(invalid)
            before = self.path.read_bytes()
            result = json.loads(self.host.getThemeSettings())
            self.assertFalse(result["ok"], result)
            result = json.loads(
                self.host.updateThemeSettings(
                    json.dumps({"revision": revision, "preset": "gruvbox"})
                )
            )
            self.assertFalse(result["ok"], result)
            self.assertEqual(self.path.read_bytes(), before)
        with patch.object(
            Path, "read_bytes", side_effect=PermissionError("cannot read theme.yaml")
        ):
            result = json.loads(self.host.getThemeSettings())
            self.assertFalse(result["ok"], result)
            self.assertIn("cannot read", result["error"])
            result = json.loads(
                self.host.updateThemeSettings(
                    json.dumps({"revision": revision, "preset": "gruvbox"})
                )
            )
            self.assertFalse(result["ok"], result)

    def test_atomic_replace_failure_keeps_file_and_state(self):
        before = self.path.read_bytes()
        state = self.host.theme
        revision = self.settings()["revision"]
        signals = []
        self.host.themeChanged.connect(lambda: signals.append(True))
        with patch("os.replace", side_effect=OSError("replace failed")):
            result = self.update(preset="github-dark")
        self.assertFalse(result["ok"], result)
        self.assertIn("replace failed", result["error"])
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.host.theme, state)
        self.assertEqual(self.settings()["revision"], revision)
        self.assertEqual(signals, [])
        self.assertEqual(
            sorted(p.name for p in self.directory.iterdir()),
            ["config.yaml", "theme.yaml"],
        )
        # A following successful replacement is still watched.
        self.assertTrue(self.update(preset="github-dark")["ok"])
        self.path.write_text("gap: 19\n")
        loop = QEventLoop()
        QTimer.singleShot(400, loop.quit)
        loop.exec()
        self.assertEqual(self.host.theme["gap"], 19)

    def test_raw_only_change_emits_and_import_is_watched(self):
        source = self.directory / "source.toml"
        source.write_text('[colors.primary]\nbackground = "#112233"\n')
        self.assertTrue(self.update(patch={"fromAlacritty": str(source)})["ok"])
        signals = []
        self.host.themeChanged.connect(lambda: signals.append(True))
        self.assertTrue(self.update(patch={"colors": {"background": "#112233"}})["ok"])
        self.assertEqual(signals, [True])
        source.write_text(
            '[colors.primary]\nbackground = "#445566"\nforeground = "#abcdef"\n'
        )
        loop = QEventLoop()
        QTimer.singleShot(400, loop.quit)
        loop.exec()
        self.assertEqual(self.host.theme["colors"]["background"], "#112233")
        self.assertEqual(self.host.theme["colors"]["text"], "#abcdef")

    def test_theme_reload_tolerates_malformed_nested_colors(self):
        source = self.directory / "source.toml"
        source.write_text('[colors.primary]\nbackground = "#112233"\n')
        self.path.write_text(
            yaml.safe_dump({"from_alacritty": str(source), "colors": "bad"})
        )
        host = self.new_host()
        self.assertEqual(host.theme["colors"]["background"], "#112233")
        self.assertFalse(json.loads(host.getThemeSettings())["ok"])

    def test_presets_match_capture_palettes_and_public_qt_signatures(self):
        expected = [
            "#1a1b26 #c0caf5 #7aa2f7 #2a2e45 #3b4261 #e06c75",
            "#282828 #ebdbb2 #fabd2f #3c3836 #504945 #fb4934",
            "#191724 #e0def4 #c4a7e7 #26233a #403d52 #eb6f92",
            "#fffcf0 #100f0f #205ea6 #e6e4d9 #cecdc3 #af3029",
            "#2d353b #d3c6aa #a7c080 #3d484d #475258 #e67e80",
            "#0d1117 #e6edf3 #58a6ff #1f2937 #30363d #f85149",
        ]
        for preset, colors in zip(self.settings()["presets"], expected):
            result = self.update(preset=preset["id"])
            self.assertTrue(result["ok"], result)
            self.assertEqual(result["data"]["preset"], preset["id"])
            self.assertEqual(
                list(result["data"]["values"]["colors"].values()), colors.split()
            )
        meta = self.host.metaObject()
        for signature in ("getThemeSettings()", "updateThemeSettings(QString)"):
            self.assertGreaterEqual(meta.indexOfMethod(signature), 0)

    def test_duplicate_yaml_keys_are_rejected_not_silently_lost(self):
        revision = self.settings()["revision"]
        self.path.write_text("future_key: first\nfuture_key: second\n")
        before = self.path.read_bytes()
        result = json.loads(self.host.getThemeSettings())
        self.assertFalse(result["ok"], result)
        self.assertIn("duplicate", result["error"].lower())
        result = json.loads(
            self.host.updateThemeSettings(
                json.dumps({"revision": revision, "preset": "gruvbox"})
            )
        )
        self.assertFalse(result["ok"], result)
        self.assertEqual(self.path.read_bytes(), before)

    def test_manual_edit_during_atomic_save_is_not_overwritten(self):
        state = self.host.theme
        manual = b"gap: 29\nfuture_key: preserved\n"
        real_fsync = os.fsync

        def edit_during_save(fd):
            self.path.write_bytes(manual)
            real_fsync(fd)

        with patch("os.fsync", side_effect=edit_during_save):
            result = self.update(preset="gruvbox")
        self.assertFalse(result["ok"], result)
        self.assertIn("conflict", result["error"])
        self.assertEqual(self.path.read_bytes(), manual)
        self.assertEqual(self.host.theme, state)
        self.assertEqual(
            sorted(p.name for p in self.directory.iterdir()),
            ["config.yaml", "theme.yaml"],
        )

    def test_symlink_save_preserves_link_and_atomically_replaces_target(self):
        target_dir = self.directory / "shared"
        target_dir.mkdir()
        target = target_dir / "palette.yaml"
        self.path.rename(target)
        self.path.symlink_to(Path("shared") / "palette.yaml")
        target.chmod(0o640)
        link = os.readlink(self.path)
        inode = target.stat().st_ino
        real_replace = os.replace
        replacements = []

        def replace(source, destination):
            replacements.append((Path(source).parent, Path(destination)))
            real_replace(source, destination)

        with patch("os.replace", side_effect=replace):
            result = self.update(preset="everforest", patch={"gap": 0})
        self.assertTrue(result["ok"], result)
        self.assertTrue(self.path.is_symlink())
        self.assertEqual(os.readlink(self.path), link)
        self.assertEqual(replacements, [(target_dir, target)])
        self.assertNotEqual(target.stat().st_ino, inode)
        self.assertEqual(target.stat().st_mode & 0o777, 0o640)
        self.assertEqual(yaml.safe_load(target.read_text())["gap"], 0)
        self.assertEqual(self.settings(self.new_host()), result["data"])
        self.assertEqual(list(target_dir.iterdir()), [target])

    def test_symlink_retarget_during_save_conflicts_even_with_identical_bytes(self):
        target = self.directory / "first.yaml"
        other = self.directory / "second.yaml"
        self.path.rename(target)
        original = target.read_bytes()
        other.write_bytes(original)
        self.path.symlink_to(target.name)
        state = self.host.theme
        signals = []
        self.host.themeChanged.connect(lambda: signals.append(True))
        real_fsync = os.fsync

        def retarget(fd):
            self.path.unlink()
            self.path.symlink_to(other.name)
            real_fsync(fd)

        with patch("os.fsync", side_effect=retarget):
            result = self.update(preset="gruvbox")
        self.assertFalse(result["ok"], result)
        self.assertIn("conflict", result["error"])
        self.assertTrue(self.path.is_symlink())
        self.assertEqual(self.path.resolve(), other)
        self.assertEqual(target.read_bytes(), original)
        self.assertEqual(other.read_bytes(), original)
        self.assertEqual(self.host.theme, state)
        self.assertEqual(signals, [])
        self.assertFalse(list(self.directory.glob(".theme-*")))

    def test_symlink_target_manual_edits_and_invalid_yaml_are_not_overwritten(self):
        target = self.directory / "target.yaml"
        self.path.rename(target)
        self.path.symlink_to(target.name)
        revision = self.settings()["revision"]
        target.write_text("gap: 21\n")
        request = json.dumps({"revision": revision, "preset": "gruvbox"})
        result = json.loads(self.host.updateThemeSettings(request))
        self.assertFalse(result["ok"], result)
        self.assertIn("conflict", result["error"])
        self.assertEqual(target.read_text(), "gap: 21\n")
        state = self.host.theme
        real_fsync = os.fsync
        for manual in ("gap: 29\n", "colors: [", "font: invalid"):
            with self.subTest(manual=manual):
                target.write_text("gap: 21\n")

                def edit_target(fd, manual=manual):
                    target.write_text(manual)
                    real_fsync(fd)

                with patch("os.fsync", side_effect=edit_target):
                    result = self.update(preset="gruvbox")
                self.assertFalse(result["ok"], result)
                self.assertTrue(self.path.is_symlink())
                self.assertEqual(target.read_text(), manual)
                self.assertEqual(self.host.theme, state)
                self.assertFalse(list(self.directory.glob(".theme-*")))
                # Already-invalid current raw must also be rejected before writing.
                if manual != "gap: 29\n":
                    result = json.loads(self.host.updateThemeSettings(request))
                    self.assertFalse(result["ok"], result)
                    self.assertEqual(target.read_text(), manual)

    def test_snake_keys_win_collisions_and_known_camel_aliases_are_removed(self):
        source = self.directory / "source.toml"
        source.write_text('[colors.primary]\nbackground = "#112233"\n')
        raw = {
            "from_alacritty": str(source),
            "fromAlacritty": "/unused/camel.toml",
            "corner_radius": 4,
            "cornerRadius": {"extension_key": "discard recognized alias"},
            "font": {"body_small": 15, "bodySmall": 40},
            "colors": {
                "selected_text": "#123",
                "selectedText": "#456",
                "selected_background": "#abcdef",
                "selectedBackground": "#fedcba",
            },
            "unknown_mapping": {
                "cornerRadius": 7,
                "fromAlacritty": "untouched",
                "bodySmall": {"selected_text": "not migrated"},
            },
        }
        self.path.write_text(yaml.safe_dump(raw))
        data = self.settings()
        self.assertEqual(data["values"]["cornerRadius"], 4)
        self.assertEqual(data["values"]["font"]["bodySmall"], 15)
        self.assertEqual(data["values"]["colors"]["selectedText"], "#123")
        result = self.update(patch={"fromAlacritty": "", "gap": 12})
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["data"]["values"]["colors"], data["values"]["colors"])
        saved = yaml.safe_load(self.path.read_text())
        self.assertNotIn("from_alacritty", saved)
        self.assertNotIn("fromAlacritty", saved)
        self.assertNotIn("cornerRadius", saved)
        self.assertEqual(saved["corner_radius"], 4)
        self.assertEqual(saved["font"], {"body_small": 15})
        self.assertNotIn("selectedText", saved["colors"])
        self.assertNotIn("selectedBackground", saved["colors"])
        self.assertEqual(saved["unknown_mapping"], raw["unknown_mapping"])

    def test_camel_authored_preset_removes_import_and_normalizes_known_keys_only(self):
        source = self.directory / "source.toml"
        source.write_text('[colors.primary]\nbackground = "#112233"\n')
        raw = {
            "fromAlacritty": str(source),
            "cornerRadius": 5,
            "gap": 0,
            "colors": {
                "selectedText": "#123",
                "selectedBackground": "#456",
                "future_color": {"selectedText": "keep"},
            },
            "font": {
                "family": "Keep",
                "iconFamily": "Icons",
                "bodySmall": 17,
                "future_font": {"bodySmall": 44},
            },
            "unknown_mapping": {"fromAlacritty": "keep", "corner_radius": 32},
        }
        self.path.write_text(yaml.safe_dump(raw))
        result = self.update(preset="gruvbox")
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["data"]["preset"], "gruvbox")
        self.assertEqual(result["data"]["values"]["fromAlacritty"], "")
        self.assertEqual(result["data"]["values"]["font"]["bodySmall"], 17)
        saved = yaml.safe_load(self.path.read_text())
        self.assertNotIn("fromAlacritty", saved)
        self.assertNotIn("from_alacritty", saved)
        self.assertNotIn("cornerRadius", saved)
        self.assertEqual(saved["corner_radius"], 5)
        self.assertEqual(
            saved["font"],
            {
                "family": "Keep",
                "icon_family": "Icons",
                "body_small": 17,
                "future_font": {"bodySmall": 44},
            },
        )
        self.assertNotIn("selectedText", saved["colors"])
        self.assertNotIn("selectedBackground", saved["colors"])
        self.assertEqual(saved["colors"]["future_color"], raw["colors"]["future_color"])
        self.assertEqual(saved["unknown_mapping"], raw["unknown_mapping"])
        self.assertEqual(self.settings(self.new_host()), result["data"])

    def test_clearing_camel_import_freezes_effective_palette(self):
        source = self.directory / "source.toml"
        source.write_text(
            '[colors.primary]\nbackground = "#112233"\nforeground = "#abcdef"\n'
        )
        self.path.write_text(
            yaml.safe_dump(
                {
                    "fromAlacritty": str(source),
                    "colors": {"selectedText": "#123"},
                    "font": {"iconFamily": "Keep Icons"},
                }
            )
        )
        colors = self.settings()["values"]["colors"]
        result = self.update(patch={"fromAlacritty": ""})
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["data"]["values"]["fromAlacritty"], "")
        self.assertEqual(result["data"]["values"]["colors"], colors)
        saved = yaml.safe_load(self.path.read_text())
        self.assertNotIn("fromAlacritty", saved)
        self.assertNotIn("from_alacritty", saved)
        source.write_text(
            '[colors.primary]\nbackground = "#445566"\nforeground = "#fedcba"\n'
        )
        self.assertEqual(self.settings(self.new_host())["values"]["colors"], colors)

    def test_camel_font_edit_removes_stale_alias_without_migrating_unknown_yaml_aliases(
        self,
    ):
        font = {
            "bodySmall": 40,
            "iconFamily": "Old Icons",
            "future_key": {"bodySmall": 41},
        }
        raw = {"font": font, "future_mapping": font}
        self.path.write_text(yaml.safe_dump(raw))
        result = self.update(
            patch={"font": {"bodySmall": 19, "iconFamily": "New Icons"}}
        )
        self.assertTrue(result["ok"], result)
        saved = yaml.safe_load(self.path.read_text())
        self.assertEqual(
            saved["font"],
            {
                "body_small": 19,
                "icon_family": "New Icons",
                "future_key": {"bodySmall": 41},
            },
        )
        self.assertEqual(saved["future_mapping"], font)
        del saved["font"]["body_small"]
        del saved["font"]["icon_family"]
        self.path.write_text(yaml.safe_dump(saved))
        values = self.settings()["values"]
        self.assertEqual(values["font"]["bodySmall"], 13)
        self.assertEqual(values["font"]["iconFamily"], "JetBrainsMono Nerd Font")

    def test_yaml_aliases_and_unknown_keys_are_not_changed_by_edits(self):
        self.path.write_text(
            'colors: &palette\n  text: "#123"\n  future_key: {keep_me: yes}\n'
            "future_mapping: *palette\nfont: &fonts\n  family: Original\n"
            "future_fonts: *fonts\n"
        )
        before = yaml.safe_load(self.path.read_text())
        result = self.update(preset="gruvbox", patch={"font": {"family": "Changed"}})
        self.assertTrue(result["ok"], result)
        after = yaml.safe_load(self.path.read_text())
        self.assertEqual(after["future_mapping"], before["future_mapping"])
        self.assertEqual(after["future_fonts"], before["future_fonts"])
        self.assertEqual(after["colors"]["future_key"], before["colors"]["future_key"])
        self.assertEqual(after["font"]["family"], "Changed")

    def test_public_snapshot_defaults_and_presets(self):
        self.path.write_text("{}\n")
        data = self.settings()
        self.assertEqual(set(data), {"values", "presets", "preset", "revision"})
        self.assertEqual(data["preset"], "tokyo-night")
        self.assertRegex(data["revision"], r"^[0-9a-f]{64}$")
        self.assertEqual(
            data["values"],
            {
                "colors": {
                    "background": "#1a1b26",
                    "text": "#c0caf5",
                    "selectedText": "#7aa2f7",
                    "selectedBackground": "#2a2e45",
                    "border": "#3b4261",
                    "error": "#e06c75",
                },
                "font": {
                    "family": "Sans",
                    "iconFamily": "JetBrainsMono Nerd Font",
                    "caption": 12,
                    "bodySmall": 13,
                    "body": 14,
                    "title": 16,
                    "heading": 20,
                },
                "cornerRadius": 8,
                "gap": 10,
                "fromAlacritty": "",
            },
        )
        self.assertEqual(
            [p["id"] for p in data["presets"]],
            [
                "tokyo-night",
                "gruvbox",
                "rose-pine",
                "flexoki-light",
                "everforest",
                "github-dark",
            ],
        )
        self.assertTrue(
            all(set(p) == {"id", "title", "colors"} for p in data["presets"])
        )


if __name__ == "__main__":
    unittest.main()
