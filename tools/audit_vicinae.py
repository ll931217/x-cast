"""Offline, conservative text audit; never load or execute catalog code."""

import argparse
import hashlib
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

API_MODULES = {"@vicinae/api", "@raycast/api"}
SOURCE_SUFFIXES = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"}
TOKEN = re.compile(
    r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|`(?:\\.|[^`\\])*`'
)
IMPORT = re.compile(
    r"^[ \t]*import\s+(?P<clause>(?:type\s+)?(?:[\w$]+\s*,\s*)?"
    r"(?:\{[^}]*\}|\*\s+as\s+[\w$]+|[\w$]+))\s+from\s*['\"](?P<module>[^'\"]+)['\"]",
    re.MULTILINE,
)


def uncomment(source):
    """Keep positions and quoted text; regex literals/template interpolation are uncertain."""
    return TOKEN.sub(
        lambda m: (
            re.sub(r"[^\n]", " ", m[0]) if m[0].startswith(("//", "/*")) else m[0]
        ),
        source,
    )


def imports(source):
    """Extract multiline named imports, aliases and type markers, not a TS parser."""
    found = []
    for match in IMPORT.finditer(uncomment(source)):
        clause = match["clause"].strip()
        named = re.search(r"\{([^}]*)\}", clause, re.DOTALL)
        bindings = []
        if named:
            for part in named[1].split(","):
                part = part.strip()
                if not part:
                    continue
                typed = clause.startswith("type ") or part.startswith("type ")
                part = re.sub(r"^type\s+", "", part)
                pieces = re.split(r"\s+as\s+", part)
                bindings.append((pieces[0].strip(), pieces[-1].strip(), typed))
        # Non-named forms are reported explicitly, never silently treated as supported.
        remainder = re.sub(r"\{[^}]*\}", "", clause, flags=re.DOTALL).strip(" ,")
        if remainder == "type":
            remainder = ""
        found.append((match["module"], bindings, remainder))
    return found


def jsx_tags(source):
    """Yield opening tags and top-level attributes, skipping balanced JSX expressions."""
    source = uncomment(source)
    for match in re.finditer(r"<([A-Z][\w.]*)\b", source):
        i = match.end()
        attrs = set()
        spread = False
        while i < len(source):
            char = source[i]
            if char == ">" or source[i : i + 2] == "/>":
                break
            if char in "\"'`":
                quote = char
                i += 1
                while i < len(source) and source[i] != quote:
                    i += 2 if source[i] == "\\" else 1
            elif char == "{":
                spread |= bool(re.match(r"\{\s*\.\.\.", source[i:]))
                depth = 1
                i += 1
                while i < len(source) and depth:
                    if source[i] in "\"'`":
                        quote = source[i]
                        i += 1
                        while i < len(source) and source[i] != quote:
                            i += 2 if source[i] == "\\" else 1
                    elif source[i] == "{":
                        depth += 1
                    elif source[i] == "}":
                        depth -= 1
                    i += 1
                continue
            elif char.isalpha() or char == "_":
                attr = re.match(r"[\w:-]+", source[i:])[0]
                attrs.add(attr)
                i += len(attr)
                continue
            i += 1
        yield match[1], attrs - {"key", "ref", "children"}, spread


def runtime_support(path):
    source = path.read_text()
    table = re.search(r"const supported\s*=\s*\{([\s\S]*?)\n\};", source)
    if not table:
        raise ValueError(
            "Cannot extract runtime supported-prop table; use --support-json"
        )
    props = {}
    for match in re.finditer(
        r'(?m)^\s*(?:"([\w.]+)"|([\w.]+)):\s*\[([^]]*)\]', table[1]
    ):
        props[match[1] or match[2]] = re.findall(r'"([^\"]+)"', match[3])
    exports = re.findall(
        r"\bexport\s+(?:async\s+)?(?:const|function|class)\s+(\w+)", source
    )
    return {"exports": sorted(set(exports)), "props": props, "modes": ["view"]}


def audit_extension(root, support):
    manifest = json.loads((root / "package.json").read_text())
    api_imports, type_imports, members, components = set(), set(), set(), set()
    props, external, environment, uncertainty = set(), set(), set(), set()
    source_files = sorted(
        p
        for p in (root / "src").rglob("*")
        if p.suffix in SOURCE_SUFFIXES and p.is_file()
    )
    for path in source_files:
        source = uncomment(path.read_text(errors="replace"))
        aliases = {}
        for module, bindings, remainder in imports(source):
            if module not in API_MODULES:
                if not module.startswith((".", "/")):
                    external.add(module)
                continue
            if remainder:
                uncertainty.add("non-named SDK import")
            for original, local, typed in bindings:
                (type_imports if typed else api_imports).add(original)
                if not typed:
                    aliases[local] = original
        for local, original in aliases.items():
            for match in re.finditer(
                rf"\b{re.escape(local)}((?:\.[A-Za-z_$][\w$]*)+)", source
            ):
                members.add(original + match[1])
        for tag, attributes, spread in jsx_tags(source):
            base, *tail = tag.split(".")
            if base not in aliases:
                continue
            component = ".".join([aliases[base], *tail])
            components.add(component)
            props.update(f"{component}.{attr}" for attr in attributes)
            if spread:
                uncertainty.add("spread SDK component props")
        for label, pattern in {
            "process/environment": r"\bprocess\.(?:env|platform|arch)\b",
            "subprocess/system commands": r"(?:node:)?child_process|\b(?:execSync|execFile|spawnSync|spawn)\s*\(",
            "filesystem": r"['\"](?:node:)?fs(?:/promises)?['\"]",
            "network": r"\bfetch\s*\(|https?://|['\"](?:axios|node-fetch|got|undici)['\"]",
            "D-Bus": r"dbus|DBus",
        }.items():
            if re.search(pattern, source):
                environment.add(label)
        if re.search(r"\brequire\s*\(|\bimport\s*\(", source):
            uncertainty.add("dynamic import or require")
    missing_imports = sorted(api_imports - set(support["exports"]))
    missing_components = sorted(components - set(support["props"]))
    missing_props = sorted(
        prop
        for prop in props
        if (component := prop.rsplit(".", 1)[0]) in support["props"]
        and prop.rsplit(".", 1)[1] not in support["props"][component]
    )
    commands = manifest.get("commands", [])
    unsupported_modes = sorted(
        {c.get("mode", "view") for c in commands} - set(support.get("modes", ["view"]))
    )
    dependencies = sorted(
        set(manifest.get("dependencies", {})) - API_MODULES - {"react", "react-dom"}
    )
    required_preferences = sorted(
        p.get("name", "?")
        for p in manifest.get("preferences", [])
        + [p for c in commands for p in c.get("preferences", [])]
        if p.get("required")
    )
    blockers = {
        "missing_imports": missing_imports,
        "missing_components": missing_components,
        "unsupported_props": missing_props,
        "unsupported_modes": unsupported_modes,
    }
    return {
        "directory": root.name,
        "name": manifest.get("name", root.name),
        "license": manifest.get("license"),
        "license_files": sorted(
            p.name
            for p in root.iterdir()
            if p.name.upper().startswith(("LICENSE", "COPYING"))
        ),
        "commands": [
            {"name": c.get("name"), "mode": c.get("mode", "view")} for c in commands
        ],
        "source_files": len(source_files),
        "api_imports": sorted(api_imports),
        "type_imports": sorted(type_imports),
        "api_member_uses": sorted(members),
        "component_props": sorted(props),
        "external_imports": sorted(external),
        "dependencies_to_review": dependencies,
        "environment_signals": sorted(environment),
        "required_preferences": required_preferences,
        "blockers": blockers,
        "uncertainty": sorted(uncertainty),
        "status": "static-blockers"
        if any(blockers.values())
        else "no-detected-static-blockers-NOT-runtime-proof",
    }


def audit(catalog, support):
    extensions = [
        audit_extension(p.parent, support)
        for p in sorted((catalog / "extensions").glob("*/package.json"))
    ]
    if not extensions:
        raise ValueError("Expected catalog/extensions/*/package.json")
    commit = subprocess.run(
        ["git", "-C", str(catalog), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    counts = Counter(api for e in extensions for api in e["api_imports"])
    missing = Counter(
        api for e in extensions for api in e["blockers"]["missing_imports"]
    )
    modes = Counter(c["mode"] for e in extensions for c in e["commands"])
    return {
        "audit_kind": "STATIC source text inventory; NOT compilation, execution, security review or compatibility proof",
        "source_commit": commit.stdout.strip() if commit.returncode == 0 else None,
        "support": support,
        "limitations": [
            "Regex/brace scanning, not TypeScript parsing; comments in regex literals and template interpolation may confuse it.",
            "All src files included (even unreachable scripts); no dependency graph or transitive package audit.",
            "Members are inventory only: exported namespace does not prove member/enum semantics or valid prop values.",
            "Computed access, namespace imports, re-exports, dynamic code and spread props need manual inspection.",
            "Environment signals include URL literals; absence does not prove independence or safety.",
        ],
        "summary": {
            "extensions": len(extensions),
            "commands": sum(modes.values()),
            "command_modes": dict(sorted(modes.items())),
            "named_api_imports": sum(len(e["api_imports"]) for e in extensions),
            "api_import_extension_counts": dict(
                sorted(counts.items(), key=lambda x: (-x[1], x[0]))
            ),
            "missing_import_extension_counts": dict(
                sorted(missing.items(), key=lambda x: (-x[1], x[0]))
            ),
            "extensions_with_environment_signals": sum(
                bool(e["environment_signals"]) for e in extensions
            ),
            "extensions_with_static_blockers": sum(
                e["status"] == "static-blockers" for e in extensions
            ),
        },
        "extensions": extensions,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "catalog",
        type=Path,
        help="Existing vicinaehq/extensions clone (no downloads performed)",
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--runtime",
        type=Path,
        help="Read exports and supported prop table from runtime.mjs",
    )
    group.add_argument(
        "--support-json",
        type=Path,
        help='JSON: {"exports": [...], "props": {"List": [...]}, "modes": ["view"]}',
    )
    args = parser.parse_args()
    try:
        support = (
            runtime_support(args.runtime)
            if args.runtime
            else json.loads(args.support_json.read_text())
        )
        result = audit(args.catalog.resolve(), support)
        if args.runtime:
            result["runtime_sha256"] = hashlib.sha256(
                args.runtime.read_bytes()
            ).hexdigest()
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
