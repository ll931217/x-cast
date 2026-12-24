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

The general form is `x-cast plugin install NAME DIRECTORY [ENTRY]`. The CLI runs
`blood build` in `DIRECTORY` with the optional entry point, validates the command
list and installs the executable as `~/.config/x-cast/native/NAME.blood-plugin`.
Use the same name to replace an installed plugin. Reinstall after source edits.
Installation and removal reload a running host. If the host is stopped, it
reads the updated list on startup.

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
