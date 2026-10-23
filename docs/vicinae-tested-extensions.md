# Vicinae catalog compatibility evidence

These are **external-source integration tests**, not a claim that the entire
Vicinae SDK or catalog works. No upstream command source or asset is vendored.
The tests execute authentic, unmodified commands from
[`vicinaehq/extensions`](https://github.com/vicinaehq/extensions) at revision
`0e3953058fb787d2a96e5ac0cec462440c07cd07`.

## Reproduce

Install the optional local runtime dependencies following `docs/extensions.md`.
Provide your own reviewed checkout at the revision above, then run from the
project root:

```sh
X_CAST_VICINAE_SOURCE=/path/to/vicinae-extensions \
  python3 -m unittest discover -s tests -p test_vicinae_catalog.py -v
ruff check tests/test_vicinae_catalog.py
ruff format --check tests/test_vicinae_catalog.py
python3 -m py_compile tests/test_vicinae_catalog.py
```

Missing source or runtime dependencies produce explicit skips. Case Converter
also needs its upstream dependencies available in its own checkout, the checkout
root, or `extensions/node_modules`: `change-case`, `title-case`, `sponge-case`,
and `swap-case`. The tests neither download nor install dependencies. A dependency
skip is **not** compatibility evidence.

## Target API and behavior matrix

| Authentic command | Required API surface | Behavioral assertions |
| --- | --- | --- |
| `kaomojis/src/kaomoji.tsx` | Controlled List search, loading flag, sections, built-in icons, Action panels, action icons/shortcuts, Copy/Paste actions, LocalStorage | Real catalog rows; exact Unicode copy request; substring search returns the selected kaomoji; favorites reorder into their own section; favorite addition and removal survive separate Node processes. |
| `spongebob-text-transformer/src/spongebob-text-transformer.tsx` | List search/throttle, local asset icon, Copy/Paste actions | Default transformation; typed mixed-case text preserves each character modulo casing, punctuation and length; exact displayed result copied; asset path resolves to the genuine checkout asset; Paste receives an explicit host rejection. |
| `case-converter/src/case-converter.tsx` | Preferences before module evaluation, Cache, clipboard read/copy, HUD/close notifications, List details/keywords, sections, action icons/style, frontmost-app lookup and pop-to-root exports | Seed clipboard `Hello World\nSecond Line` becomes `hello_world\nsecond_line`; authentic Snake Case copy handler requests that exact text and closes the mock window; pinning persists across Node processes. |

SpongeBob casing is genuinely random upstream. Tests assert its semantic
invariants and exact rendered-to-copied agreement, not a fabricated deterministic
letter pattern. Case Converter runs with `source=clipboard`, `action=copy`, and
`popToRoot=false`; its other preferences come from the authentic manifest.
Frontmost-app lookup may explicitly reject: the genuine command catches this and
continues with copy. Selected-text acquisition and real paste are not verified.

## Safety boundary

`tests/test_vicinae_catalog.py` talks directly to `extensions/runtime.mjs` over
JSONL. The host services only reviewed request names. It supplies a synthetic
clipboard string, records copy/toast/HUD/close requests without native effects,
and rejects paste with `Paste blocked by offline compatibility test host`.
Any other host request fails the test. This verifies runtime rendering and
command semantics, **not** real clipboard, desktop paste, native UI presentation,
window discovery, or end-to-end launcher integration.

Each test uses fresh temporary HOME/XDG/storage paths and a reduced child
environment, without desktop display variables or inherited credentials. The
only process controlled by the harness is its own Node child. No catalog process
manager, network command, credential reader, or arbitrary command runner is
launched. The reviewed commands have no direct network/process-control imports;
this harness is not a security sandbox for arbitrary extensions.

The start frame includes `root`, `source`, `extensionId`, `storageDir`,
`commandName`, `commandMode`, and preferences. Host requests have
`{type:"request", id, method, args}` and receive
`{type:"response", id, ok:true, data}` or `{type:"response", id, ok:false, error}`. The runtime must
continue processing response frames while an async action awaits a host request.

## Source integrity

The test checks the exact Git HEAD and a pinned SHA-256 before execution and in
cleanup afterward, including failed runs. For each command directory, the digest
is computed in `git ls-files` order over repeated
`repository-relative filename + NUL + file bytes + NUL`. It covers all tracked
files, including manifests, helper sources and assets; optional `node_modules`
are not part of this source digest.

| Directory | Tracked files | SHA-256 |
| --- | ---: | --- |
| `extensions/kaomojis` | 7 | `f41fefb4bbd94dc5d0265c3376e0dba01142f206c03664f1bc233836bca5e81a` |
| `extensions/case-converter` | 9 | `57ab8ca6aa5a8236357df5662556b6c0fe9f933d457fa9970d85650d0d14bc39` |
| `extensions/spongebob-text-transformer` | 10 | `e1dc5bd4d7ec184e9238f9da76ae6480f5ff26d042fa6cb381163525749c71d4` |

## Recorded verification status

Integration execution: **2 passed, 1 skipped**. Kaomojis search, exact copy, and
persistent favorite addition/removal pass across fresh Node processes. SpongeBob
search, transformation, genuine local image, exact copy and explicit paste
rejection pass. Case Converter is not verified: its four external dependencies
are absent, and its detail/style/navigation surface still needs integration.
Pre/post source hashes remain unchanged. The matrix lists target prerequisites,
not a claim that every API listed is already implemented. Native form controls
are separately tested but not yet connected to extension commands.

No project Python type-checker is configured for this test; `py_compile` checks
syntax only and is not a static type check.
