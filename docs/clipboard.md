# Clipboard access and history

Copy actions put text on the regular clipboard. Paste it in the destination
application yourself. A snippet containing `{clipboard}` reads the clipboard
when you run it. Both actions work with history disabled.

On X11, the resident Blood window serves copied text even while hidden.
Quitting the host can discard that text unless a clipboard manager saves it.
Blood UI supports up to 4 MiB of UTF-8 text per native transfer. The history
limits below apply separately.

On Wayland, Blood UI handles focused copies and reads current clipboard
offers. A background action may lack an input event or access to the offer.
Install `wl-clipboard` for background copies and unfocused
snippet reads. The actual window backend determines which path runs, including
when [Wayland falls back to X11](wayland.md).

## Enable history

History is off by default. To record subsequent text changes, add this
section to `~/.config/x-cast/config.yaml` and run `bin/x-cast reload`.

```yaml
plugins:
  clipboard-history:
    capture: true
    persist: false
    selection: false
    max_items: 100
    max_bytes: 1048576
    max_item_bytes: 65536
    retention_days: 7
    excluded_patterns: ["my-private-prefix", "password="]
```

With `capture: true`, x-cast uses XCB and XFixes on X11 or the first
Wayland seat's [data-control protocol](wayland.md#clipboard) when
`WAYLAND_DISPLAY` is set. Missing data-control support pauses history.
Both backends skip the selection present when monitoring starts and check
the full list of advertised formats before requesting text. Set
`selection: true` to also monitor PRIMARY, which may record text simply
selected with the mouse.

Type `clip` to see the newest items first, or use `clip invoice` to search
only history. The shortcut appears in Ctrl+/ when capture is enabled.
For a punctuation shortcut, set `search_prefixes.clipboard` in the config.
An empty string disables the shortcut. The launcher shows up to 160 characters
per preview and searches the full text. Press Enter to copy the item. Use
Ctrl+K to delete it or clear the history. Both deletion actions require
confirmation and leave the system clipboard alone.

## Desktop profiles

Atria creates `$XDG_RUNTIME_DIR/atria/private` to pause capture and hide
history, then removes the file to resume. The host checks the marker at
startup, on reload, during polling and before recording a clipboard or
primary selection. Both transitions work even if Atria cannot deliver
`x-cast call desktop.syncPrivacy`.

Entering private mode disconnects both selection watchers, dismisses the launcher
and invalidates old result references. Previously captured items remain in
memory and reappear after resuming. The host skips text already on the
clipboard when monitoring resumes.

## Privacy and limits

**Captured text is searchable through the launcher and its local IPC API.**
Keep capture disabled if your clipboard regularly carries secrets. The filter
skips blank or oversized text and ignores clipboard offers with format names
containing `password`, `concealed` or `sensitive`. Applications may expose
secrets as ordinary text. `excluded_patterns` matches case-insensitive literal
substrings, including when loading saved entries. Use up to 100 patterns
of at most 256 characters each.

| Limit | Default | Maximum |
| --- | ---: | ---: |
| Items | 100 | 1,000 |
| Total UTF-8 text | 1 MiB | 8 MiB |
| One item | 64 KiB | 1 MiB |
| Retention | 7 days | 365 days |

Use positive integers for all limits. Invalid limits or patterns pause capture.

The default history stays in the host's memory. `persist: true` stores
**unencrypted plaintext** in `$XDG_DATA_HOME/x-cast/clipboard-history.json`,
normally `~/.local/share/x-cast/clipboard-history.json`. The host replaces the
file atomically with owner-only permissions. It rejects input files larger
than 64 MiB and blocks ordinary writes after a load failure.

Disabling capture hides existing history. Disabling persistence stops future
saves. Neither setting deletes previously saved text. To empty the saved file,
use **Clear Clipboard History** with capture and persistence still enabled,
then turn off capture and reload. Clearing history cannot remove backups or
copies retained by other clipboard managers.
