"""Offline, conservative text audit; never load or execute catalog code."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

# The CLI can be run from outside the checkout as a standalone script.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from host.native import invoke
finally:
    sys.path.pop(0)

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


ENVIRONMENT = {
    "process/environment": r"\bprocess\.(?:env|platform|arch)\b",
    "subprocess/system commands": r"(?:node:)?child_process|\b(?:execSync|execFile|spawnSync|spawn)\s*\(",
    "filesystem": r"['\"](?:node:)?fs(?:/promises)?['\"]",
    "network": r"\bfetch\s*\(|https?://|['\"](?:axios|node-fetch|got|undici)['\"]",
    "D-Bus": r"dbus|DBus",
}


def scan_source(path):
    """Extract syntax only. Blood resolves aliases and SDK usage per source file."""
    source = uncomment(path.read_text(errors="replace"))
    declarations = []
    members = {}
    for module, bindings, remainder in imports(source):
        declarations.append(
            {
                "module": module,
                "unnamed": bool(remainder),
                "bindings": [
                    {"name": name, "local": local, "typed": typed}
                    for name, local, typed in bindings
                ],
            }
        )
        for _, local, typed in bindings:
            if not typed and local not in members:
                members[local] = re.findall(
                    rf"\b{re.escape(local)}((?:\.[A-Za-z_$][\w$]*)+)", source
                )
    return {
        "declarations": declarations,
        "members": members,
        "tags": [
            {"name": name, "attrs": sorted(attrs), "spread": spread}
            for name, attrs, spread in jsx_tags(source)
        ],
        "signals": [
            key for key, pattern in ENVIRONMENT.items() if re.search(pattern, source)
        ],
        "dynamic": bool(re.search(r"\brequire\s*\(|\bimport\s*\(", source)),
    }


def audit_extension(root, support):
    return invoke(
        "audit",
        {
            "op": "extension",
            "support": support,
            "directory": root.name,
            "manifest": json.loads((root / "package.json").read_text()),
            "files": [p.name for p in root.iterdir()],
            "sources": [
                scan_source(p)
                for p in sorted((root / "src").rglob("*"))
                if p.suffix in SOURCE_SUFFIXES and p.is_file()
            ],
        },
    )


def audit(catalog, support):
    extensions = [
        audit_extension(p.parent, support)
        for p in sorted((catalog / "extensions").glob("*/package.json"))
    ]
    result = invoke("audit", {"op": "summary", "extensions": extensions})
    commit = subprocess.run(
        ["git", "-C", str(catalog), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    return {
        **result,
        "source_commit": commit.stdout.strip() if commit.returncode == 0 else None,
        "support": support,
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
