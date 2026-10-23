# Clipboard History

Disabled until **`capture: true` is explicitly configured**. No clipboard reads
or history-file reads occur without that opt-in. `enabled: false` also disables
capture. Uses Qt's regular clipboard change signal, never subprocess polling,
keyboard injection or automatic paste. Requires a Qt GUI application.

```yaml
plugins:
  clipboard-history:
    capture: true
    enabled: true
    persist: false
    selection: false
    max_items: 100
    max_bytes: 1048576
    max_item_bytes: 65536
    retention_days: 7
    excluded_patterns: ["my-private-prefix", "password="]
```

Only text is retained. Empty/whitespace content, oversized items and MIME
formats containing `password`, `concealed` or `sensitive` (including
`x-kde-passwordManagerHint`) are ignored. `excluded_patterns` are
**case-insensitive literal substrings**, not regular expressions, avoiding
unbounded regex execution in the UI thread. They apply to loaded history too.
These filters are best-effort, not a password detector. X11 does not reliably
identify the source application: there is no source-app exclusion claim.
Selection/PRIMARY monitoring requires the separate `selection: true` opt-in.
Images, rich-text formatting and files are not retained; MIME offers with a
plain-text representation can contribute that text only.

Captured items appear only while searching; full text is searchable, previews
are truncated. Enter copies through Qt; Delete and Clear History require
confirmation. Neither operation clears the system clipboard. No clipboard
content is included in notifications or diagnostic messages. Search results
necessarily expose captured content inside x-cast and its search IPC interface.

Default history is memory-only and is lost on exit. `persist: true` explicitly
permits **unencrypted plaintext** in `$XDG_DATA_HOME/x-cast/clipboard-history.json`
(normally `~/.local/share/x-cast`). Loading and atomic file writes run in the
background; replacement files have mode `0600`. Retention, count, item-byte and
total UTF-8 text-byte limits apply on load and capture. Defaults and maximums:
100/1000 items, 1/8 MiB total text, 64 KiB/1 MiB per item, 7/365 days. JSON
metadata is extra; input files above 64 MiB are rejected. Invalid bounds or
patterns pause capture and show a notification. Corrupt files are left intact
and writes are blocked until an explicitly confirmed deletion or restart.

Retention expires on capture/config changes and once per minute while active.
Config filesystem events immediately disconnect capture and stop retention;
a one-shot 250 ms reload accommodates the host's 150 ms config debounce.
Disabled operation has no periodic timers. Capture does not import the current
clipboard when enabled: only subsequent change events are recorded. Disabling
capture hides history but does not erase existing memory or disk data; disabling
persistence stops future saves but does not delete previously saved plaintext.
An already-running atomic write may finish. Clear history while persistence is
enabled to replace the saved history with an empty list. Deletion is not secure
disk erasure and cannot remove backups, swap or another clipboard manager's data.

Offscreen tests exercise real Qt clipboard signals, not cross-application X11
ownership/clipboard-manager interoperability. Those require a live desktop.
