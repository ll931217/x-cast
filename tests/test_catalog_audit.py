"""Static catalog audit tests: no upstream imports, builds or lifecycle hooks."""

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "audit_vicinae", Path(__file__).resolve().parents[1] / "tools" / "audit_vicinae.py"
)
audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit)


class CatalogAuditTests(unittest.TestCase):
    def test_multiline_aliases_comments_and_type_imports(self):
        source = """
// import { Evil } from "@vicinae/api";
import {
  List as Results, /* comment */ Action,
  type LaunchProps as Props,
} from "@vicinae/api";
import type { Image as Artwork } from '@raycast/api';
import React, { useState as state } from "react";
"""
        found = audit.imports(source)
        self.assertEqual(
            found[0],
            (
                "@vicinae/api",
                [
                    ("List", "Results", False),
                    ("Action", "Action", False),
                    ("LaunchProps", "Props", True),
                ],
                "",
            ),
        )
        self.assertEqual(found[1], ("@raycast/api", [("Image", "Artwork", True)], ""))
        self.assertEqual(found[2], ("react", [("useState", "state", False)], "React"))

    def test_side_effect_import_does_not_consume_next_import(self):
        found = audit.imports("""import "setup"
import { List as L } from "@vicinae/api"
import * as SDK from "@raycast/api"
""")
        self.assertEqual(found[0][1], [("List", "L", False)])
        self.assertEqual(found[1], ("@raycast/api", [], "* as SDK"))

    def test_jsx_nested_expressions_greater_than_and_spreads(self):
        source = """<Results
 searchText={count > 1 ? "x>y" : ""}
 onSearchTextChange={(value) => { set({value}); }}
 {...props} isLoading
><Results.Item title="A > B" key="a" actions={
 <Action title="Copy" onAction={() => copy()} />
}/></Results>"""
        tags = list(audit.jsx_tags(source))
        self.assertEqual(
            tags[0],
            ("Results", {"searchText", "onSearchTextChange", "isLoading"}, True),
        )
        self.assertEqual(tags[1], ("Results.Item", {"title", "actions"}, False))
        self.assertEqual(tags[2], ("Action", {"title", "onAction"}, False))

    def fixture(self, base, source):
        root = base / "extensions" / "example"
        (root / "src").mkdir(parents=True)
        (root / "package.json").write_text(
            json.dumps(
                {
                    "name": "example",
                    "license": "MIT",
                    "commands": [
                        {"name": "index", "mode": "view"},
                        {"name": "bg", "mode": "no-view"},
                    ],
                    "scripts": {"postinstall": "THIS MUST NEVER BE EXECUTED"},
                    "dependencies": {"@vicinae/api": "1", "fuse.js": "1"},
                    "preferences": [{"name": "token", "required": True}],
                }
            )
        )
        (root / "src" / "index.tsx").write_text(source)
        return root

    def test_extension_blockers_and_member_inventory(self):
        with tempfile.TemporaryDirectory() as temp:
            root = self.fixture(
                Path(temp),
                """import {
 List as L, Action as A, LocalStorage, type LaunchProps,
} from "@vicinae/api";
LocalStorage.getItem("key");
const x = <L searchText=""><L.EmptyView title="Empty"/><L.Item title="X" icon="x"/></L>;
""",
            )
            support = {
                "exports": ["List", "Action"],
                "props": {"List": [], "List.Item": ["title"]},
                "modes": ["view"],
            }
            result = audit.audit_extension(root, support)
            self.assertEqual(
                result["blockers"],
                {
                    "missing_imports": ["LocalStorage"],
                    "missing_components": ["List.EmptyView"],
                    "unsupported_props": ["List.Item.icon", "List.searchText"],
                    "unsupported_modes": ["no-view"],
                },
            )
            self.assertIn("LocalStorage.getItem", result["api_member_uses"])
            self.assertEqual(result["type_imports"], ["LaunchProps"])
            self.assertEqual(result["required_preferences"], ["token"])
            self.assertEqual(result["dependencies_to_review"], ["fuse.js"])
            self.assertEqual(result["environment_signals"], [])

    def test_uncertainty_and_environment_signals(self):
        with tempfile.TemporaryDirectory() as temp:
            root = self.fixture(
                Path(temp),
                """import * as SDK from "@vicinae/api";
import { List } from "@raycast/api";
import { exec } from "node:child_process";
const x = <List {...props} />;
fetch(process.env.URL); import("dynamic");
""",
            )
            result = audit.audit_extension(
                root, {"exports": ["List"], "props": {"List": []}}
            )
            self.assertEqual(
                result["uncertainty"],
                [
                    "dynamic import or require",
                    "non-named SDK import",
                    "spread SDK component props",
                ],
            )
            self.assertEqual(
                result["environment_signals"],
                ["network", "process/environment", "subprocess/system commands"],
            )

    def test_determinism_and_no_runtime_proof_claim(self):
        with tempfile.TemporaryDirectory() as temp:
            root = self.fixture(
                Path(temp), 'import { List } from "@vicinae/api";\nconst x = <List/>;'
            )
            manifest = json.loads((root / "package.json").read_text())
            manifest["commands"] = manifest["commands"][:1]
            (root / "package.json").write_text(json.dumps(manifest))
            support = {"exports": ["List"], "props": {"List": []}}
            first = audit.audit(Path(temp), support)
            self.assertEqual(first, audit.audit(Path(temp), support))
            self.assertIn("NOT-runtime-proof", first["extensions"][0]["status"])
            self.assertIsNone(first["source_commit"])
            self.assertEqual(first["summary"]["command_modes"], {"view": 1})

    def test_runtime_support_extraction_and_fail_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            runtime = Path(temp) / "runtime.mjs"
            runtime.write_text("""export const List = component("List");
export async function showToast() {}
const supported = {
 List: ["searchText"],
 "List.Item": ["title", "actions"],
};
""")
            self.assertEqual(
                audit.runtime_support(runtime),
                {
                    "exports": ["List", "showToast"],
                    "props": {
                        "List": ["searchText"],
                        "List.Item": ["title", "actions"],
                    },
                    "modes": ["view"],
                },
            )
            runtime.write_text("export const List = {};")
            with self.assertRaisesRegex(ValueError, "support-json"):
                audit.runtime_support(runtime)


if __name__ == "__main__":
    unittest.main()
