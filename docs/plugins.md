# Native Blood plugins

A plugin is a Blood executable that contributes commands and actions to search.
It runs with your user permissions. Review the source and its dependencies before
installing. The Linux host checks for a regular ELF executable and launches
it through `/proc/self/fd`. This check rejects scripts and symlinks. It cannot
verify the source language or sandbox the executable. Installation builds the package and runs it to read its commands.

## Try the example

Build the launcher with `make build` from the checkout root. The example
uses the separate SDK workspace. The host handles [clipboard access](clipboard.md).
Then run

```sh
bin/x-cast plugin install greeting sdk/example
bin/x-cast run native-greeting:hello
```

Enter a name at the prompt and press Enter. The host puts the greeting on the
clipboard. You can also search for **Copy Greeting**. To remove the example, run

```sh
bin/x-cast plugin remove greeting
```

For local packages, use `x-cast plugin install NAME DIRECTORY [ENTRY]`. The CLI runs
`blood build` in `DIRECTORY` with the optional entry point, validates the command
list and installs the executable as `~/.config/x-cast/native/NAME.blood-plugin`.
Use the same name to replace an installed plugin. Reinstall after source edits.
Installation and removal reload a running host. If the host is stopped, it
reads the updated list on startup.

## Install from GitHub

Use the public GitHub folder containing the extension's `package.json` and
`src/`. Install only extensions you trust. The [converter](#what-converts)
supports a subset of Raycast and Vicinae commands.

```sh
url=https://github.com/raycast/extensions/tree/main/extensions/lichess-org
bin/x-cast plugin install "$url"
bin/x-cast run native-lichess-org:index
```

The general form is `x-cast plugin install [NAME] GITHUB_URL [--partial] [--replace]`.
The default name comes from the last folder or repository name, lowercased
with periods changed to hyphens. To choose a shorter name, run
`bin/x-cast plugin install chess "$url"` and use `native-chess:index`.

- Use `https://github.com/OWNER/REPO` for an extension at the repository root.
  For a subdirectory, use `https://github.com/OWNER/REPO/tree/REF/FOLDER`.
  The ref can be a branch or tag without slashes, or a full commit SHA.
  Omit query strings and fragments. For reproducible installs, use a full SHA.
- By default, an unsupported command stops installation. Add `--partial`
  to accept a subset. Review the skipped commands in the report.
- Add `--replace` to update an existing name. The previous executable stays
  in place until the replacement builds and passes command validation.
  Remove it with `bin/x-cast plugin remove lichess-org`.

The installer uses `curl` and public GitHub endpoints. It resolves the ref
once, prints the commit on success, and downloads the manifest and matching
command files into a temporary directory. It runs the local Blood converter
and compiler. It never runs npm, upstream scripts or downloaded Blood code.
Only the generated plugin executable is installed. For an editable copy,
use the local conversion workflow below.

## Convert a Raycast or Vicinae extension

Start with one local extension directory containing `package.json` and
`src/`. The converter reads source in Blood. It never runs JavaScript,
package scripts or npm installs. It needs the SDK beside the launcher in
`sdk/lib/` and Blood 0.0.22 on PATH to check generated packages.

For example, with a checkout of [Raycast Lichess](https://github.com/raycast/extensions/tree/5a2f945e0a90333efadb897ece2d6c71bebdec82/extensions/lichess-org),
run these commands from the x-cast root.

```sh
source_dir=../extensions/extensions/lichess-org
bin/x-cast plugin convert "$source_dir" --check
bin/x-cast plugin convert "$source_dir" ../lichess-blood
```

`--check` reports the supported commands without creating files. It exits
nonzero if any command needs manual work. Conversion uses the same rule.
For a mixed extension, add `--partial` after the output path to keep the
supported commands. Each skipped command gets a reason in the report.
If no commands qualify, x-cast writes nothing.

Use a new output directory with an existing parent. Conversion refuses to
overwrite previous work. It writes a self-contained Blood workspace,
an SDK copy, editable `src/main.blood` and `conversion.txt`. It runs
`blood check` there before reporting success. Review the generated handlers,
URLs and any external programs before installing. Keep the original
extension's license and attribution when distributing a port.

```sh
bin/x-cast plugin install lichess ../lichess-blood
bin/x-cast run native-lichess:index
```

### What converts

- Each command needs one matching `src/NAME.ts`, `.tsx`, `.js` or `.jsx`.
  Use named imports from `@raycast/api` or `@vicinae/api`. The converter
  checks the whole module and skips the command if it cannot translate a step.
- **No-view commands** can copy text, open an HTTP(S) URL with a fixed host,
  or show a HUD message through `notify-send`. Simple expressions support
  string literals, constants, templates, concatenation, argument references,
  trimming, case conversion and `encodeURIComponent`. The launcher closes
  on success. A HUD message can accompany a copy or URL action.
- **Arguments** support up to three text, password or dropdown fields.
  Dropdowns show their stored values. Omitted optional inputs become empty strings.
- **Static lists** become individual launcher commands. The converter keeps
  titles, subtitles, keywords and ordered copy/browser actions. Section names
  become keywords. It drops custom icons and layout. A literal item ID or key
  becomes a command suffix. Otherwise positions determine IDs, so review
  favorites and hotkeys after reordering items.
- **GNOME Settings** supports the fixed panel launches used by the
  [Vicinae extension](https://github.com/vicinaehq/extensions/tree/c27cc657ec6a16f24c8b202bfbd3d9c600fdf632/extensions/gnome-settings).
  These commands need `gnome-control-center` at runtime. Arbitrary subprocesses
  and shell commands are unsupported.

React state, dynamic list generation, forms, storage, preferences, network
calls, background schedules and imported helpers need a manual port to run natively.
Use the SDK below to add missing actions to the generated package.

## Vicinae bridge

Use the [bridge](../sdk/vicinae/src/main.blood) to launch commands that
already work in Vicinae, including [compatible Raycast extensions](https://docs.vicinae.com/extensions/raycast).
For example, search for **IT Tools** in x-cast and press Enter to open
its interactive list in Vicinae. Vicinae owns the extension runtime,
preferences, permissions and UI. Install only extensions you trust.

Start the Vicinae server and install at least one extension in Vicinae.
From the x-cast checkout with Blood and Clang available, run

```sh
vicinae cmd ls --json
bin/x-cast plugin install vicinae sdk/vicinae
```

The first command should list an entry like `@author/package:command`.
The bridge indexes these entries at startup and reload. Run
`bin/x-cast reload` after changing extensions or starting Vicinae if it
was offline. To disconnect, run `bin/x-cast plugin remove vicinae`.
This leaves Vicinae and its extensions installed.

The bridge rechecks each ID before calling `vicinae cmd launch`. It sends
only the command ID. Search text and arguments stay in x-cast, so commands
that require arguments at launch may fail. A successful handoff means
Vicinae accepted the command. The extension can still fail in Vicinae,
for example if it needs a macOS app. Tested with Vicinae 0.31.2 on X11.

## Write a plugin

Start with the [example](../sdk/example/src/main.blood) and the
[SDK types](../sdk/lib/src/sdk.blood). The [SDK workspace](../sdk/workspace.blood)
contains both the library and the example package. Keep the `xcast_sdk` dependency
available in your workspace when adapting the example.

The host starts a fresh process for each request. Read one JSON line with
`xcast_sdk.receive()`, write one reply to stdout and exit. Keep each request
under three seconds and each reply at or below 1 MiB. The host discards stderr.
Do not rely on process memory carrying over between calls.

1. For `commands`, return a nonempty list with `xcast_sdk.commands`. Each command
   needs a unique ID, a title and at least one action. The SDK supplies a default
   `run` action. Enter uses the first action. Ctrl+K exposes the others.
2. For `perform`, check `req.id`, `req.action` and the supplied `req.args` before
   running any effect. The command ID here is the local ID, such as `hello`.
   The host prefixes it as `native-NAME:ID` for search, hotkeys and CLI use.
3. Return `xcast_sdk.finish(xcast_sdk.Outcome { ... })`. Use `copy` for text,
   `url` for a URL or `error` for a failure. Successful
   outcomes default to `close: true` and `visit: true`, which hide the launcher
   and record the visit for ranking.
4. To require confirmation, return `confirm` with a question before doing the
   work. Only perform the operation when `req.confirmed` is true.

Use 1–64 lowercase ASCII letters, digits, underscores or hyphens for plugin,
command and action IDs. Action IDs must be unique within each command. The host
reserves `favorite-add`, `favorite-remove`, `favorite-up`, `favorite-down`,
`disable`, `set-alias`, `remove-alias` and `reset-ranking`. Commands can declare
up to three arguments. See `Argument` in the SDK for names, placeholders,
types, choices and optional values.

## Script Commands

Existing Raycast-format executable files can also run as commands. Put them in
`~/.config/x-cast/script-commands/` or set `plugins.script-commands.directories`
in `config.yaml`. The scan reads the top level of each directory and skips
template files and files over 2 MiB. A header can look like this

```text
# @raycast.schemaVersion 1
# @raycast.title Say Hello
# @raycast.mode compact
# @raycast.argument1 {"type":"text","placeholder":"Name"}
# @raycast.needsConfirmation true
```

The script runs in a separate worker with a 120-second timeout. It receives
positional arguments and reports the last output line through `notify-send`.
An `inline` script with a valid `@raycast.refreshTime` such as `5m` and no
arguments can run automatically during discovery. Its last output becomes the
subtitle. The minimum refresh interval is ten seconds. Only place trusted
executables in these directories.
