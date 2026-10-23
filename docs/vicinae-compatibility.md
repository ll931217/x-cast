# Vicinae catalog: measured gaps, not a compatibility promise

**The catalog is not currently supported as a whole.** This is a static source
inventory, not a successful build, runtime test, or security review. Even a clean
audit or a successful TSX transpilation cannot establish that an extension works.
See [the actual runtime contract](extensions.md) for the supported subset.

## Evidence and reproduction

Primary source: [vicinaehq/extensions](https://github.com/vicinaehq/extensions/tree/0e3953058fb787d2a96e5ac0cec462440c07cd07),
commit **`0e3953058fb787d2a96e5ac0cec462440c07cd07`**, upstream commit date
2026-10-13. Its README identifies `extensions/` as the source for official store
extensions. This is a pinned source snapshot related to
<https://www.vicinae.com/extensions>, **not a claim that today's website listings,
downloaded artifacts, or Raycast compatibility tracker are identical**.

The audit read manifests and all `src/` TS/JS files in a shallow clone. No extension
code, package install, lifecycle script, build, action, or upstream test was run.
The baseline runtime SHA-256 was
`cd7d593166b4a63a3d82d46d067d7c16f6b36b904dd0742cf5ceb8b977b3b12d`.
Runtime improvements can change results; regenerate instead of treating these
baseline figures as permanent.

```sh
# Use an already-reviewed local clone; the tool never fetches or installs.
.venv/bin/python tools/audit_vicinae.py /path/to/vicinaehq-extensions \
  --runtime extensions/runtime.mjs > /tmp/opencode/vicinae-audit.json
.venv/bin/python -m unittest discover -s tests -p test_catalog_audit.py
ruff check tools/audit_vicinae.py tests/test_catalog_audit.py
ruff format --check tools/audit_vicinae.py tests/test_catalog_audit.py
```

Alternatively `--support-json /path/to/support.json` accepts an explicit snapshot:
`{"exports":["List"],"props":{"List":["onSearchTextChange"]},"modes":["view"]}`.
Modes default to `view`; runtime extraction assumes `view`, matching the current
discovery contract. If discovery adds modes, supply them explicitly. Support
extraction recognizes the runtime's literal `const supported` table and direct
export declarations; it fails when the table is absent, not by executing JS.

JSON includes the source commit, runtime digest, support snapshot, per-extension
named/type imports, member-use inventory, JSX props, blockers, command modes,
dependencies, environment signals, license declarations and parsing uncertainty.
Output is deterministic for unchanged inputs (no timestamps or local paths).
`missing_import_extension_counts` counts extensions, not individual source lines.

## Baseline findings

Subsequent implementation now verifies **Number Converter** against its unmodified
upstream sources: all four bases, invalid/empty input, large integers, actual asset
paths and copy actions. Native Qt acceptance additionally checks its controlled
search field, placeholder, compact-mode visibility and converted result rows.
See [the executable test contract](extensions.md#verified-catalog-target-not-catalog-wide-compatibility).
This improves one target, not the other 101 entries. The baseline numbers below
are historical; regenerate the audit for the current adapter.

| Measurement | Count |
|---|---:|
| Extension manifests | 102 |
| Commands | 323 |
| View commands | 192 |
| No-view commands (not discovered by x-cast) | 131 |
| Named non-explicit-type API imports, summed per extension | 1,063 |
| Extensions with at least one detected static blocker | 102 |
| Extensions with environment/system/network signals | 93 |
| Extensions with additional declared dependencies to review | 41 |
| Extensions with required manifest preferences | 30 |

Environment signals overlap: subprocess/system commands **60**, URLs/network
**51**, filesystem **42**, process environment/platform **27**, D-Bus **5**. These
are text signals, not verified prerequisites; a documentation URL can count as
network, and indirect dependencies may evade detection. Do not launch the catalog
en masse: its commands include process control, OS settings, credential access,
and remote services. x-cast's process supervision is **not a sandbox**.

Most common missing named imports (extensions importing them):

| Missing import | Extensions | Representative upstream names |
|---|---:|---|
| `Icon` | 92 | `kaomojis`, `html-symbol-finder` |
| `showToast` | 88 | `arch-packages`, `bluetooth`, `bitwarden` |
| `Toast` | 80 | `kaomojis`, `agenda` |
| `Color` | 48 | See per-extension JSON inventory |
| `closeMainWindow` | 40 | See per-extension JSON inventory |
| `Clipboard` | 29 | `case-converter`, `bitwarden` |
| `LocalStorage` | 26 | `kaomojis`, `html-symbol-finder` |
| `Form` | 25 | `agenda`, `coffee`, `custom-commands` |
| `Cache`, `useNavigation` | 24 each | Navigation: `agenda`, `coffee`, `buku` |

These are **imports**, not proof every symbol is called at runtime. For example,
Kaomojis imports `Toast`/`showToast` but its inspected command does not call them.
Type declarations imported without `type` can inflate missing runtime imports;
the scanner separates only explicit type imports, not inferred type-only usage.

Important JSX gaps: `List.EmptyView` **63** extensions; item-detail component
**39**; dropdown **27**; `Form` **25**; `Action.Push` and `Action.SubmitForm`
**24** each. Unsupported baseline props include `List.searchBarPlaceholder`
**86**, `Action.icon` **80**, `List.Item.icon` **78**, `List.isLoading` **77**,
item accessories **62**, action shortcuts **59**, controlled search **26**.
Exporting names as inert stubs would not fix their behavior.

## Small authentic next targets

Source links below are relative to the pinned upstream commit above.

1. **`number-converter`**, four view commands, is the best initial target.
   [`src/converter-shared.tsx`](https://github.com/vicinaehq/extensions/blob/0e3953058fb787d2a96e5ac0cec462440c07cd07/extensions/number-converter/src/converter-shared.tsx)
   imports only `Action`, `ActionPanel`, `List` plus React. No required preference,
   additional declared dependency, or environment signal was found. **It uses
   List, not Form.** Exact static gaps: `List.EmptyView` (`title`, `description`),
   `List.searchText`, `List.searchBarPlaceholder`, `List.navigationTitle`, and
   `List.Item.icon` (bundled filenames). Implement real semantics/assets, not
   silent prop acceptance. Test search propagation, invalid/empty input, all four
   bases, BigInt values, and copy of each result. Also test native filtering:
   an input such as decimal `255` must not hide result titles `FF`/`377` simply
   because the host filters by the input string. Zero audit blockers alone does
   not cover that behavioral issue.
2. **`spongebob-text-transformer`** is another tiny offline candidate, with only
   React/API dependencies. Its 28-line command needs `List.searchBarPlaceholder`,
   `List.throttle`, item icon assets, and **`Action.Paste`**. Paste must restore the
   intended application's focus and inject text safely; copying is not equivalent.
   This makes number-converter a safer first runtime test.
3. **`kaomojis`** has local data and only an API dependency. In addition to list
   search/loading/icon props, implement persisted, extension-scoped
   `LocalStorage.getItem/setItem`, icon values `Emoji`/`Star`/`StarDisabled`,
   `Action.Paste`, action icons and shortcuts (including copy shortcut).
   Missing imported toast exports must be resolved honestly or the upstream
   source deliberately ported; do not confuse removing unused imports with API
   implementation. Verify favorites survive restart and check the 500-row cap.
4. **`html-symbol-finder`** is **not** the simplest target: storage, asset paths,
   frontmost-application query, paste, dropdown, item-detail/metadata, accessories,
   loading/filter controls, action styles/icons/shortcuts, plus `@raycast/utils`
   and `fuse.js`. Its `src/scripts/` dataset generators also need filesystem and
   `unidata16`; the static all-source scan intentionally includes them even if
   unreachable from the command. Resolve `~/` aliases and asset/dataset paths
   when preparing a reviewed local build.

After those narrow targets, prioritize storage/toasts/icons, then navigation and
native Form controls, then preference defaults/arguments and no-view lifecycle.
Grid, metadata, desktop integrations, SDK utilities, system binaries, accounts,
credentials and services require separate implementations and test fixtures.
Never imply broad compatibility just because common top-level exports exist.

For each supported upstream command, record: pinned source and dependencies;
reviewed permissions/prerequisites; launch/render/search results; actions and
error behavior; persistence; exit/restart/disable behavior; and a native Qt
integration test. Keep statuses separate: **audited**, **transpiled**, **executed**,
**behavior verified**. No upstream command was executed in this audit.

## Parsing and licensing boundaries

This deliberately small tool uses regex imports plus brace-aware JSX scanning,
**not a TypeScript parser**. It covers multiline/aliased named imports, explicit
type imports, nested expressions and spread-prop warnings in unit tests. It does
not resolve re-exports, local wrapper aliases, namespace/computed accesses,
dependency graphs, generics versus JSX, strings containing code, template
interpolation or regex literals reliably. All `src/` files are scanned, including
tests/scripts and dead code. Member uses are inventory, not member-level support
proof. Supported prop names do not prove value types, callbacks or UI fidelity.
Missing sources/unrecognized syntax can produce an empty inventory: that must
never become a positive compatibility result. Use an actual parser and per-command
dependency graph before relying on this inventory for release certification.

All 102 manifests declare **MIT**, but only 15 extension roots contain a
`LICENSE*`/`COPYING*` file; the repository root has no blanket LICENSE file in this
snapshot. The three named candidates `number-converter`, `kaomojis` and
`html-symbol-finder` lack separate root license files. The inspected
`extensions/coffee/LICENSE` is MIT, copyright 2026 Tiago Miguel, and requires
retaining copyright/permission notices. That file is **not** a license grant for
other authors' code/assets. Inspect each extension, asset provenance and dependency
license before copying or redistributing; manifest metadata alone is not a
blanket clearance. This change copies no upstream extension code or assets.
