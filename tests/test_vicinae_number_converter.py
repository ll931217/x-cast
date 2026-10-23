"""External-source compatibility evidence; never vendors catalog code or assets."""

import hashlib
import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path

import test_node_extensions as support
from PySide6.QtCore import QCoreApplication

ROOT = Path(os.environ.get("X_CAST_VICINAE_SOURCE", "/nonexistent-vicinae-source"))
SOURCE = ROOT / "extensions/number-converter"
if not SOURCE.is_dir():
    SOURCE = ROOT
AVAILABLE = (SOURCE / "src/converter-shared.tsx").is_file()
NODE_READY = (
    bool(shutil.which("node"))
    and (support.ext.RUNTIME.parent / "node_modules/react").is_dir()
)
PIN = "0e3953058fb787d2a96e5ac0cec462440c07cd07"
BUNDLE = Path(os.environ.get("X_CAST_VICINAE_BUNDLE", "/nonexistent-vicinae-bundle"))
BUNDLE_SHA256 = "35c6745755b7ba3fb280a24d6fe541d8ffbcacb0f55321028fa6fcdbe8a1824c"
REVIEWED_COMMANDS = {
    "convert-from-binary.js": "fdbe479b0a62ca6131e031e09f0fa346c775742aa8c9bf75425dc8deb8c7380e",
    "convert-from-decimal.js": "540aa3e6a96c511941ac30559272de7095babd1f11a7406213991b622d86cd3f",
    "convert-from-hex.js": "163e78436f8dddccf98d790b41029e469b7bc4f81ca5d3b2d8ef0eea13b671c0",
    "convert-from-octal.js": "4f3d53ed6cf441732999cdaee6aba7d9715e3ec7940bf24bb24e5756392f0665",
}


@unittest.skipUnless(NODE_READY, "Install optional extensions runtime dependencies")
class NativeViewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    setUp = support.ExtensionTests.setUp
    fixture = support.ExtensionTests.fixture
    background = support.ExtensionTests.background
    wait = support.ExtensionTests.wait

    def test_controlled_metadata_assets_and_programmatic_search(self):
        row = self.fixture("""
import {useState} from "react";
import {List, Action, ActionPanel} from "@vicinae/api";
export default function Command() {
  const [query, setQuery] = useState("seed");
  return <List searchText={query} onSearchTextChange={setQuery}
    searchBarPlaceholder="Number" navigationTitle="Converter">
    {query ? <List.Item title="FF" subtitle={query} icon="test.svg" actions={
      <ActionPanel><Action title="Clear" onAction={() => setQuery("")} /></ActionPanel>
    }/> : <List.EmptyView title="Empty" description="Enter a value"/>}
  </List>;
}
""")
        assets = Path(row["data"]["root"]) / "assets"
        assets.mkdir()
        icon = assets / "test.svg"
        icon.write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1"/>'
        )
        self.provider.launch(row)
        self.wait(lambda: bool(self.provider.rows))
        self.assertEqual(
            self.provider.view_info(),
            {
                "searchText": "seed",
                "searchBarPlaceholder": "Number",
                "navigationTitle": "Converter",
            },
        )
        self.assertEqual(self.provider.rows[0]["icon"], str(icon.resolve()))
        self.provider.answers("255")
        self.wait(lambda: self.provider.rows[0]["subtitle"] == "255")
        native = self.provider.answers("255")[1]
        self.assertEqual(native["title"], "FF")
        self.assertEqual(self.provider.view_info()["searchText"], "255")
        self.provider.perform(native, self.provider.actions_for(native)[0]["id"], {})
        self.wait(lambda: self.provider.rows[0]["title"] == "Empty")
        self.assertEqual(self.provider.rows[0]["subtitle"], "Enter a value")
        self.assertEqual(self.provider.view_info()["searchText"], "")
        self.provider.stop()
        self.assertEqual(self.provider.view_info(), {})

    def test_commonjs_default_wrapper_preserves_hooks_and_actions(self):
        row = self.fixture("""
const React = require("react");
const {List, Action, ActionPanel} = require("@vicinae/api");
function Command() {
  const [value, setValue] = React.useState(1);
  return React.createElement(List, {}, React.createElement(List.Item, {
    title: String(value), actions: React.createElement(ActionPanel, {},
      React.createElement(Action, {title: "Increment", onAction: () => setValue(value + 1)}),
      React.createElement(Action.CopyToClipboard, {content: String(value)}))
  }));
}
module.exports = {default: Command};
""")
        self.provider.launch(row)
        self.wait(lambda: bool(self.provider.rows))
        native = self.provider.rows[0]
        self.provider.perform(native, self.provider.actions_for(native)[0]["id"], {})
        self.wait(lambda: self.provider.rows[0]["title"] == "2")
        native = self.provider.rows[0]
        self.provider.perform(native, self.provider.actions_for(native)[1]["id"], {})
        self.wait(lambda: self.api.copy.called)
        self.api.copy.assert_called_once_with("2")
        self.provider.stop()

    def test_commonjs_nonfunction_default_is_rejected(self):
        row = self.fixture('module.exports = {default: {default: "not a component"}};')
        self.provider.launch(row)
        self.wait(lambda: bool(self.provider.error))
        self.assertIn("must default-export a React component", self.provider.error)

    def test_filtering_false_keeps_nonmatching_rows(self):
        row = self.fixture("""
import {List} from "@vicinae/api";
export default function Command() {
  return <List filtering={false}><List.Item title="FF" /></List>;
}
""")
        self.provider.launch(row)
        self.wait(lambda: bool(self.provider.rows))
        self.assertEqual(self.provider.answers("255")[1]["title"], "FF")
        self.provider.stop()

    @unittest.skipUnless(
        AVAILABLE, "Set X_CAST_VICINAE_SOURCE to an external Vicinae extensions clone"
    )
    def test_unmodified_number_converter_four_bases_bigint_and_copy(self):
        revision = subprocess.run(
            ["git", "-C", str(SOURCE), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
            stdin=subprocess.DEVNULL,
        ).stdout.strip()
        self.assertEqual(revision, PIN)
        status = subprocess.run(
            [
                "git",
                "-C",
                str(SOURCE),
                "status",
                "--porcelain",
                "--",
                "src",
                "assets",
                "package.json",
            ],
            capture_output=True,
            text=True,
            check=True,
            stdin=subprocess.DEVNULL,
        ).stdout
        self.assertEqual(
            status, "", "Compatibility source/assets/manifest must be unmodified"
        )
        files = list((SOURCE / "src").glob("*.tsx")) + list(
            (SOURCE / "assets").iterdir()
        )
        hashes = {
            p: hashlib.sha256(p.read_bytes()).hexdigest() for p in files if p.is_file()
        }
        self.assert_conversions(SOURCE)
        self.assertEqual(
            hashes, {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in hashes}
        )

    def assert_conversions(self, root):
        commands = support.ext.discover([str(root)])
        self.assertEqual(len(commands), 4)
        modes = [
            ("binary", 2, "Binary", "Binary"),
            ("octal", 8, "Octal", "Octal"),
            ("decimal", 10, "Decimal", "Decimal"),
            ("hex", 16, "Hexadecimal", "Hex"),
        ]
        labels = {
            2: ("Binary", "bi.png"),
            8: ("Octal", "oc.png"),
            10: ("Decimal", "de.png"),
            16: ("Hex", "he.png"),
        }
        for slug, base, label, menu in modes:
            with self.subTest(source=base):
                command = next(
                    row
                    for row in commands
                    if row["data"]["slug"] == "convert-from-" + slug
                )
                self.provider.launch(command)
                self.wait(
                    lambda label=label: (
                        self.provider.rows
                        and self.provider.rows[0]["title"]
                        == "Type " + label + " number"
                    )
                )
                self.assertEqual(
                    self.provider.view_info(),
                    {
                        "searchText": "",
                        "searchBarPlaceholder": "Enter " + label + " value",
                        "navigationTitle": "Convert from " + menu,
                    },
                )
                self.provider.answers("z!")
                self.wait(lambda: self.provider.rows[0]["title"] == "Invalid format")
                self.assertIn(label, self.provider.rows[0]["subtitle"])
                self.assertEqual(self.provider.actions_for(self.provider.rows[0]), [])
                for number in (0, 255, 2**128 + 123):
                    inputs = {
                        2: "0b" + format(number, "b"),
                        8: "0o" + format(number, "o"),
                        10: str(number),
                        16: "0x" + format(number, "X"),
                    }
                    rendered = {
                        2: format(number, "b").zfill(8),
                        8: format(number, "o"),
                        10: str(number),
                        16: format(number, "X"),
                    }
                    expected = [
                        rendered[target] for target in (2, 8, 10, 16) if target != base
                    ]
                    self.provider.answers(inputs[base])
                    self.wait(
                        lambda expected=expected: (
                            [row["title"] for row in self.provider.rows] == expected
                        )
                    )
                    visible = self.provider.answers(inputs[base])[1:]
                    self.assertEqual([row["title"] for row in visible], expected)
                    self.assertEqual(
                        self.provider.view_info()["searchText"], inputs[base]
                    )
                    for row, target in zip(
                        visible,
                        (value for value in labels if value != base),
                        strict=True,
                    ):
                        target_label, filename = labels[target]
                        self.assertEqual(row["subtitle"], "To " + target_label)
                        self.assertEqual(
                            row["icon"], str((root / "assets" / filename).resolve())
                        )
                        self.assertTrue(Path(row["icon"]).is_file())
                        self.assertEqual(row["section"], "From " + label)
                        self.api.copy.reset_mock()
                        self.provider.perform(
                            row, self.provider.actions_for(row)[0]["id"], {}
                        )
                        self.wait(lambda: self.api.copy.called)
                        self.api.copy.assert_called_once_with(row["title"])
                self.provider.answers("")
                self.wait(
                    lambda label=label: (
                        self.provider.rows[0]["title"] == "Type " + label + " number"
                    )
                )
                self.provider.stop()

    @unittest.skipUnless(
        (BUNDLE / ".x-cast-install.json").is_file(),
        "Set X_CAST_VICINAE_BUNDLE to the reviewed, privately installed number-converter",
    )
    def test_official_compiled_bundle_unmodified_and_source_consistent(self):
        receipt = json.loads((BUNDLE / ".x-cast-install.json").read_text())
        manifest = json.loads((BUNDLE / "package.json").read_text())
        self.assertEqual(receipt["sha256"], BUNDLE_SHA256)
        self.assertEqual(
            receipt["download_url"],
            "https://api.vicinae.com/v1/store/asd2003ru/number-converter/download",
        )
        self.assertEqual(manifest["license"], "MIT")
        self.assertEqual(manifest["preferences"], [])
        self.assertEqual(
            {command["source"] for command in manifest["commands"]},
            set(REVIEWED_COMMANDS),
        )
        self.assertTrue(
            all(command["mode"] == "view" for command in manifest["commands"])
        )
        # Only these fully reviewed offline BigInt/copy artifacts may execute.
        for filename, digest in REVIEWED_COMMANDS.items():
            self.assertEqual(
                hashlib.sha256((BUNDLE / filename).read_bytes()).hexdigest(), digest
            )
        files = [p for p in BUNDLE.rglob("*") if p.is_file()]
        hashes = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
        if AVAILABLE:
            self.assertEqual(
                receipt["original_manifest"],
                json.loads((SOURCE / "package.json").read_text()),
            )
            for asset in (BUNDLE / "assets").iterdir():
                self.assertEqual(
                    asset.read_bytes(), (SOURCE / "assets" / asset.name).read_bytes()
                )
        self.assert_conversions(BUNDLE)
        self.assertEqual(
            hashes, {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in hashes}
        )


if __name__ == "__main__":
    unittest.main()
