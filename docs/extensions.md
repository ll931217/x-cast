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
new view. Editing search filters rows and calls `onSearchTextChange`. Root rows
remain available: this is an active provider view, not a pushed navigation page.
Use **Exit Extension / Back to Root** to tear down the process. Closing/hiding
the launcher alone does not exit the extension. Selecting another extension
replaces it. A failed command offers **Restart Extension**; it is never retried
automatically. Native QML renders all rows and the action panel.

The bridge runs pipes/builds/callbacks off the GUI thread, draining events with
a Qt timer. Requests time out after 15 seconds; protocol frames are limited to
256 KiB, native views to 500 rows, and input/event queues are bounded. Exit,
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
- `List`, `List.Item` (string title/subtitle), `List.Section` (title),
  `List.onSearchTextChange`; native case-insensitive title/subtitle filtering.
- `ActionPanel`, `ActionPanel.Section` (children only, no section captions),
  `Action` (`title`, `onAction`, including
  async callbacks); `Action.CopyToClipboard` (string `content`, optional `onCopy`);
  `Action.OpenInBrowser` (HTTP/HTTPS `url`). Clipboard uses the host's xclip path;
  opening uses xdg-open. Actions stay in the launcher rather than auto-closing.
- `getPreferenceValues()` returns configured extension-name preferences. Manifest
  preference defaults, secure storage and preference editing are not implemented.
- `Detail` exposes its markdown **as plain native row subtitle text**, not a
  markdown renderer. No metadata, links, images or layout fidelity is promised.

Missing imports/components fail visibly, not as inert successful stubs. Explicitly
rejected props include icons, accessories, item detail, selection callbacks,
pagination and load-more. All props outside the supported subset above (plus
React children and item IDs) fail explicitly, including layout/loading/shortcut
props. No Form, Grid, navigation stack, dropdown,
menu-bar commands, no-view commands, launch arguments/context, SDK utilities,
storage, OAuth, networking SDK, AI, store downloads or extension deep links.
Only `view` manifest commands are discovered. TS is transpiled, **not type-checked**;
there are no SDK declaration files or configured TypeScript checker here.

Scoped verification:

```sh
.venv/bin/python -m unittest discover -s tests -p test_node_extensions.py
node --check extensions/runtime.mjs
```

The real TSX tests skip explicitly if optional Node dependencies are absent.
