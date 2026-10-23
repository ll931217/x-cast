# Optional local React extensions (experimental)

This is a genuine React 18 reconciler and TypeScript/TSX build runtime, **not full
Raycast or Vicinae compatibility**. It uses no webview, Raycast services, telemetry
or AI. Install its optional dependencies from this repository:

```sh
cd extensions
npm install --package-lock=false
```

Node must be on the host PATH. Enable only code you trust in `config.yaml`:

```yaml
plugins:
  node-extensions:
    enabled: true
    directories: ["/home/me/.config/x-cast/extensions"]
    preferences:
      my-extension:
        greeting: Hello
```

Directories may be extension roots (containing `package.json`) or collections
with one level of extension subdirectories. Without `directories`, the provider
uses the config directory's `extensions` folder. Dependencies of extensions must
already be installed locally; x-cast does not fetch extensions or install them.
Restart the host after enabling or installing the runtime.

Manifest discovery runs in a background worker, never inside the GUI's candidate
callback. Initial results arrive asynchronously. Later provider refreshes reuse
the snapshot for five seconds, then schedule a rescan; directory configuration
changes clear it immediately. Results from obsolete configurations or before a
disable/re-enable cycle are discarded. Scans inspect at most 32 configured roots,
200 immediate entries per collection, 200 manifests overall, 64 KiB per manifest,
100 commands per manifest and 2,000 commands overall. Malformed sibling manifests,
directories and commands are skipped individually.

## Trust and lifecycle

**Enabling this provider grants local extension code your user's full OS
permissions. It is not a sandbox.** Node code can read files, run processes and
make network requests. Review the extension and its dependencies first. The
adapter itself never contacts Raycast, Vicinae or telemetry services. The host
cannot enforce that restriction against arbitrary trusted Node code.

Select the command in ordinary root search. Its native List rows appear above
root results; the previous command-search query initially does not filter the
new view. Editing search calls `onSearchTextChange`; uncontrolled lists use native
substring filtering unless `filtering={false}`. Controlled lists leave result
selection to the extension (so entering `255` does not hide its `FF` result). Root rows
remain available: this is an active provider view, not a pushed navigation page.
Use **Exit Extension / Back to Root** to tear down the process. Closing/hiding
the launcher alone does not exit the extension. Selecting another extension
replaces it. A failed command offers **Restart Extension**; it is never retried
automatically. Native QML renders all rows and the action panel.

The bridge runs pipes/builds/callbacks off the GUI thread, draining events with
a Qt timer. Requests time out after 15 seconds; protocol frames are limited to
256 KiB, native views to the first 500 rows that fit that frame budget, and
input/event queues are bounded. Narrow search to reach later results. Exit,
replacement and host shutdown kill the command process. This is process
supervision, not descendant-process containment or a security boundary.
Every active-view timer tick checks live enablement before draining effects;
disabling stops the command and discards queued clipboard/browser requests.
Browser-launch failures (including missing xdg-open and timeouts) produce failure
notifications, and browser subprocesses inherit no input stream.

## Minimal extension

`package.json`:

```json
{"name":"my-extension","commands":[{"name":"hello","title":"Hello","mode":"view"}]}
```

`src/hello.tsx` (or set a command's explicit `source` relative to its root):

```tsx
import { useState } from "react";
import { List, ActionPanel, Action, getPreferenceValues } from "@raycast/api";

export default function Command() {
  const [count, setCount] = useState(0);
  const { greeting } = getPreferenceValues<{ greeting: string }>();
  return <List><List.Item title={`${greeting}: ${count}`} actions={
    <ActionPanel>
      <Action title="Increment" onAction={() => setCount(count + 1)} />
      <Action.CopyToClipboard content={String(count)} />
      <Action.OpenInBrowser url="https://example.com" />
    </ActionPanel>
  } /></List>;
}
```

## Supported subset and explicit gaps

Both `@raycast/api` and `@vicinae/api` alias the same clean-room adapter:

- React function components, state, effects, refs and normal React composition;
  esbuild transpiles local TS/TSX and bundles resolvable extension dependencies.
- Reviewed compiled CommonJS commands can use static `require()` for React, its
  JSX runtime and the API adapter. Static ESM proxy modules keep one React instance;
  both a default function and the common `{default: Component}` wrapper are accepted.
  Non-function entry points fail. This is not arbitrary dynamic-require, native
  module, or universal CommonJS package compatibility.
- `List`, `List.Item` (string title/subtitle), `List.Section` (title),
  `List.onSearchTextChange`, controlled `searchText`, `searchBarPlaceholder`,
  `navigationTitle`, boolean `filtering`, native loading feedback and throttled
  search callbacks (`throttle={true}` limits callbacks to ten per second).
- `List.EmptyView` becomes a plain native title/description row with no extension
  actions, only when no item rows exist. There is no special empty-state layout.
- `List.Item.icon` and action icons accept public `Icon` names, local assets and
  supported image descriptors. Original SVGs and documented letter fallbacks
  replace vendor artwork. `Color` and raster masks are supported; remote icons,
  local tinting and SVG masking reject explicitly. See [presentation details](sdk-presentation.md).
- `ActionPanel`, `ActionPanel.Section` (children only, no section captions),
  `Action` (`title`, `onAction`, including
  async callbacks); `Action.CopyToClipboard` (string `content`, optional `onCopy`);
  `Action.OpenInBrowser` (HTTP/HTTPS `url`). Letter/digit shortcuts with Ctrl/Cmd,
  Shift and Alt/Opt modifiers are displayed and dispatched natively (Cmd maps to
  Ctrl on Linux). `Action.Paste` is offered but explicitly reports unsupported
  automatic paste; it never silently copies instead. Clipboard uses Qt's API;
  opening uses xdg-open. Actions stay in the launcher rather than auto-closing.
- `getPreferenceValues()` returns configured extension-name preferences. Manifest
  preference defaults, secure storage and preference editing are not implemented.
- Persistent extension-scoped `LocalStorage`, namespaced LRU `Cache`, environment
  paths, clipboard read/copy/clear, open, HUD, close and mutable toasts use real
  local state/native host requests. Replies are processed while async callbacks
  await them. See [service contracts and limitations](sdk-services.md).
- `Detail` exposes its markdown **as plain native row subtitle text**, not a
  markdown renderer. No metadata, links, images or layout fidelity is promised.

Missing imports/components fail visibly, not as inert successful stubs. Explicitly
rejected props include unsupported image descriptors, accessories, item detail, selection callbacks,
pagination and load-more. All props outside the supported subset above (plus
React children and item IDs) fail explicitly. No extension Form integration (native
controls are tested separately), Grid, navigation stack, dropdown,
menu-bar commands, no-view commands, launch arguments/context, SDK utilities,
OAuth, networking SDK, AI, store downloads or extension deep links.
Only `view` manifest commands are discovered. TS is transpiled, **not type-checked**;
there are no SDK declaration files or configured TypeScript checker here.

### Native view metadata contract

Render frames include `view` metadata; the provider exposes `view_info()` as
`{searchText, searchBarPlaceholder, navigationTitle, isLoading}` while a view is active, or
`{}` before any metadata/input is available and after exit/error. Search text reflects
the controlled React prop, or the latest input for an uncontrolled list. A mounted
list's initial controlled value is not overwritten by the root command query.
Programmatic React search changes are reflected in this metadata.

The bridge tags search messages/render metadata with revisions and preserves
newer pending user input when older frames arrive. Native UI integrations must
only assign a changed search field, never turn every metadata refresh into a new
input event; otherwise that UI layer can create feedback loops. Placeholder and
navigation title are native header metadata, not a webview or pushed navigation.

## Verified catalog target (not catalog-wide compatibility)

The audit baseline at Vicinae extensions revision
`0e3953058fb787d2a96e5ac0cec462440c07cd07` statically blocked all 102 entries.
Authentic tested targets include **Number Converter**, using unmodified TSX and
the official compiled catalog bundle, plus **Kaomojis** (search/copy/persistent
favorites) and **SpongeBob Text Transformer** (search/transform/copy). Paste is
explicitly unsupported. Case Converter remains unverified, with absent external
dependencies and additional SDK/UI gaps. See the [catalog evidence matrix](vicinae-tested-extensions.md).
This is not SDK-wide compatibility or support for the entire catalog.

The Number Converter external-source integration test verifies all four commands, blank/invalid
input, zero, 255, 128-bit-plus values, prefixes, native metadata, original asset
paths and copying every generated result. It hashes the source/assets before and
after to confirm the test did not modify them. It runs offline without extension
dependency installation; React and the API alias come from this optional runtime.
Neither third-party source nor third-party assets are vendored here.

The official `asd2003ru/number-converter` bundle reviewed on 2026-10-23 has archive
SHA-256 `35c6745755b7ba3fb280a24d6fe541d8ffbcacb0f55321028fa6fcdbe8a1824c`.
It is MIT-licensed, declares no preferences, and its four reviewed command files
only import React/the adapter, perform BigInt conversions and offer copy actions.
It was installed using `x-cast extension install` into a fresh private temporary
`X_CAST_CONFIG_DIR`, never the live configuration. Installation/download is not
offline; execution tests are offline and install no extension dependencies.

The optional artifact test requires `X_CAST_VICINAE_BUNDLE` to point to the
normalized installed extension root (the directory containing its package and
`.x-cast-install.json`). It checks the receipt and all four reviewed command hashes
**before executing anything**, and tests the same four-base/BigInt/empty-state/
metadata/asset/36-copy vector set as the source test. It hashes every installed
file before/after to ensure upstream code, assets and the install receipt remain
unchanged. With both environment variables set, it also checks the original
manifest and all five assets exactly match the pinned source checkout. This is
behavioral/source-asset consistency, not a reproducible-build claim. New bundle
versions require review and an explicit hash update before this test runs them.

Scoped verification:

```sh
.venv/bin/python -m unittest discover -s tests -p test_node_extensions.py
X_CAST_VICINAE_SOURCE=/path/to/external/vicinae-extensions-clone \
  X_CAST_VICINAE_BUNDLE=/path/to/private/config/extensions/asd2003ru--number-converter \
  .venv/bin/python -m unittest discover -s tests -p test_vicinae_number_converter.py
node --check extensions/runtime.mjs
```

The real runtime tests skip explicitly if optional Node dependencies are absent.
Source/artifact tests independently skip when their respective environment paths
are absent/unavailable. `X_CAST_VICINAE_SOURCE` may point to the clone root or its
number-converter directory. No other downloaded catalog extensions are executed.
