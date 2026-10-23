# Local SDK services (runtime integration contract)

`extensions/sdk-services.mjs` is an independent clean-room ESM module. It does not
execute catalog code, import the runtime, contact servers, or implement AI/telemetry.
The runtime must re-export its public names and call this before loading a command:

```js
configureServices({
  request, emit, extensionId, storageDir, assetsPath,
  preferences, commandName, commandMode,
});
```

`storageDir` is an absolute host-managed **base** directory; the module hashes the
stable extension identity into its private support directory. `assetsPath` is the
real absolute extension assets directory. `preferences` contains host-merged
string/boolean values; required preference validation remains the host's job.
`commandMode` accepts `view` or `no-view`; this does not itself enable command modes.
Configuration must precede command import for environment/preferences reads;
`new Cache()` may run earlier because it binds storage on first use.

## Host transport

`request(method, args)` returns a Promise resolving the actual host reply, rejecting
on host failure. The host must implement these operations, enforce live enablement,
validate arguments and apply its URL/application policy before executing effects:

| Method | Arguments / reply |
| --- | --- |
| `clipboard.readText` | `{}` → clipboard text (or missing text) |
| `clipboard.read` | `{}` → `{text?: string}` |
| `clipboard.copy`, `clipboard.paste` | `{text: string}` |
| `clipboard.clear` | `{}` |
| `ui.hud` | `{text: string}` |
| `ui.close` | `{}` |
| `open` | `{target: string}`; host decides permitted schemes/paths |
| `ui.toast` | `{type: "toast", id, style, title, message}` |

`emit(frame)` sends one-way updates: visible toast property mutations emit the same
toast frame and stable ID; hide emits `{type: "toast", id, hide: true}`. `show()`
requests `ui.toast` again, awaiting host acknowledgement. The host must update/hide
the matching native notification rather than create inert bookkeeping entries.
Toast styles are `success`, `failure`, `animated`. `showToast(options)` returns the
mutable `Toast`; the legacy `(style, title, message)` overload also works.

Clipboard strings and `{text}` are supported, not HTML/files/images, history
offsets (including zero), concealed copies or paste options. Toast action callbacks,
HUD/close options, opening with a named application, `showInFinder` and
`getSelectedText` explicitly reject. No unsupported capability silently succeeds.
Transport errors propagate; local validation/storage errors never include preference
values, clipboard contents, persisted values or filesystem paths.

## Persistence and environment

- `LocalStorage`: async `getItem`, `setItem`, `removeItem`, `allItems`, `clear`.
  Values are strings, finite numbers or booleans; absent keys return `undefined`.
  Map serialization safely roundtrips keys such as `__proto__`.
- `Cache`: synchronous `get`, `set`, `remove` (boolean), `clear`, `isEmpty` getter.
  Values are strings. Options: `namespace` (default empty) and positive integer
  `capacity` in bytes (default/max 10 MiB). UTF-8 key/value bytes count toward
  capacity; get/set refresh recency, least-recently-used entries are evicted.
  Oversized individual entries reject; unsupported options such as `onData` reject.
- Stores are separate hashed files per extension and kind/namespace, with atomic
  temporary-file/rename writes, fsync and mode `0600`; support directories use
  `0700`. Clear unlinks only its own store. Corrupt/oversized stores reject without
  overwriting data; explicit clear recovers. Serialized JSON is limited to 10 MiB
  including overhead, so practical maximum payload is slightly smaller.
- Operations serialize within one Node process (the async storage methods perform
  their bounded I/O synchronously); there is **no multi-process write lock**.
  The host must maintain one active command process per extension. This is durable
  local storage, not secure/encrypted storage or a sandbox against trusted code.
- `getPreferenceValues` returns a fresh copy. `environment` exposes real
  `assetsPath`, extension-scoped `supportPath` (created on access), `extensionName`,
  `commandName`, `commandMode`, actual Node `platform` and `isDevelopment: false`
  for the installed-command host. Appearance/version/locale fields are not invented.

## Catalog evidence and verification

The reviewed external checkout is
`/tmp/opencode/vicinae-audit-20261023-ll931217`, pinned at
`0e3953058fb787d2a96e5ac0cec462440c07cd07`. Static examples include
`extensions/agenda/src/lib/calendar.ts` (module-scope `Cache`, JSON string get/set),
`extensions/gpu-screen-recorder/src/main.tsx` (`namespace: "settings"`) and
`extensions/pass/src/pass.tsx` (animated/failure toast styles). This is compatibility
evidence for common call shapes, **not** proof those whole extensions run. No
upstream commands or dependencies were executed; no network lookup was performed.

```sh
node --test tests/sdk-services.test.mjs
node --check extensions/sdk-services.mjs
node --check extensions/sdk-services-storage.mjs
```

Tests use actual temporary files and a separate Node restart, plus deterministic
host transport mocks for request arguments, toast lifecycle and host failures.
They do not prove native UI/clipboard integration; the runtime/host integration
suite must do that. No TypeScript checker or SDK declarations are configured for
these `.mjs` modules.
