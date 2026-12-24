# Installing Vicinae catalog bundles

```sh
bin/x-cast extension install leonkohli/process-manager
bin/x-cast extension install https://www.vicinae.com/extensions/leonkohli/process-manager
bin/x-cast extension install vicinae://extensions/leonkohli/process-manager
bin/x-cast extension install owner/name --sha256 <64-hex-digits>
bin/x-cast extension install --help
```

**Trust warning:** extensions are arbitrary, unsandboxed Node code with your full
user permissions when run. Catalog presence and successful extraction do not prove
safety or runtime compatibility. Review code and dependencies before running it.
An already-enabled extension provider can discover newly installed files; disable
it before installation if you need to review files first.

The installer only downloads and writes files. It never starts the host, enables
the provider, launches a command, invokes npm/build scripts, or installs dependencies.
Execution requires the separately installed optional Node runtime and explicit
provider configuration described in [extensions.md](extensions.md). Missing SDK
features, commands/modes, services or external dependencies can still prevent an
installed extension from running. Installing files is **not** a compatibility claim.

## Location and preservation

Configuration directory precedence is `X_CAST_CONFIG_DIR`, then
`$XDG_CONFIG_HOME/x-cast`, then `~/.config/x-cast`. Files go into
`<config>/extensions/<owner>--<name>/`. This one-level package layout matches the
provider's collection discovery; it does not use an invisible owner/name nesting.
If you configured custom provider `directories`, include this collection or the
installed package root explicitly. A custom `X_CAST_CONFIG_DIR` must also be the
directory used by your running host.

Existing destinations (including symlinks and empty directories) are never
overwritten. There is deliberately no force/update flag: back up an old install
and its local data yourself before removing or moving it to update. Validation
and normalization happen in a private temporary directory, then Linux
`renameat2(RENAME_NOREPLACE)` publishes the complete package atomically. Concurrent
installs cannot overwrite one another. Failed downloads, checks or publication
leave no partial install; temporary staging is cleaned on ordinary errors (a
process crash can leave a hidden `.x-cast-install-*` staging folder).

The normalized `package.json` retains manifest fields and maps command `source`
to the bundled `<command>.js`. An explicitly declared existing `.js`, `.cjs` or
`.mjs` source is accepted when that root file is absent. The original manifest,
canonical download URL and downloaded archive SHA-256 are saved in
`.x-cast-install.json`. Manifest scripts are preserved as data, never invoked.

## Verified bundle format and network policy

Read-only inspection on 2026-10-23 of the catalog link
`https://api.vicinae.com/v1/store/leonkohli/process-manager/download` returned
HTTP 200, `Content-Type: application/zip`, and
`Content-Disposition: attachment; filename="process-manager-latest.zip"`.
The 447,026-byte ZIP contained `process-manager/package.json`, `processes.js`,
`kill.js`, and `assets/extension_icon.png`. The manifest had no command sources;
the JavaScript was already compiled CommonJS, with remaining SDK imports.
The observed archive SHA-256 was
`86bc0bb8aaa010e51afd313285fde46c812a1fdfb0f6591f389507f713aff2c4`.
That historical digest is evidence, not a pin for future mutable `latest` downloads.
No downloaded code was executed during inspection.

Downloads always start at the official API's `/v1/store/{owner}/{name}/download`.
Only HTTPS origins `api.vicinae.com`, `www.vicinae.com`, and `vicinae.com` on
the default/443 port are allowed, including every redirect. Other CDN origins
are rejected rather than silently trusted. Identifiers use 1–100 ASCII letters,
digits, underscores or hyphens, starting with a letter or digit. URL queries,
fragments, credentials, encoded separators and extra path components are rejected.

There is no signature verification or publisher identity attestation. HTTPS
authenticates the download server, not extension safety. The reported SHA-256
records exact downloaded bytes; `--sha256` verifies an independently obtained
expected value before extraction, but is not a signature or automatic trust check.

## Requirements, limits and errors

- Run `blood build` in the project root to build the CLI and bundle validator.
- The installer uses Python 3.11+ and the standard library for HTTPS and ZIP handling.
  The CLI prefers the project virtualenv, falling back to `python3`.
- Linux with libc/kernel support for `renameat2`; unsupported systems fail safely.
- ZIP only, stored or deflated entries, with a root manifest or a single
  `<name>/` wrapper. Other archive/build layouts fail explicitly.
- At most 32 MiB downloaded, 128 MiB expanded, 16 MiB per entry, 4,096 entries,
  and a 200:1 maximum per-entry expansion ratio. Downloads have a 30-second
  socket timeout. Manifests must fit discovery's 64 KiB and 100-command limits.
- Absolute/traversing/backslash paths, duplicate/case-colliding names,
  file/directory collisions, encrypted entries, links, special files and Unix
  link metadata are rejected. Extraction creates regular files only, ignoring
  archive permissions. Reserved receipt collisions also fail safely.
- Missing/malformed manifests, mismatched names, missing compiled command files,
  hash mismatches, HTTP failures and unsafe redirects return nonzero with an error.

Offline verification:

```sh
blood test src/bundles.blood && blood check && blood lint && blood build
python3 -m unittest discover -s tests -p test_extension_install.py
ruff check host/extension_install.py tests/test_extension_install.py
python3 -m py_compile host/extension_install.py tests/test_extension_install.py
bin/x-cast extension install --help
```
