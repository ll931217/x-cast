# Clipboard access and history

Copy actions use GTK's regular clipboard. Paste the result in the destination
application yourself. A snippet containing `{clipboard}` reads the clipboard
through `xclip` when you run it, independently of history capture.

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

`capture: true` enables GTK clipboard monitoring. `selection: true` also
monitors PRIMARY where supported, which may capture text simply selected
with the mouse. Wayland compositor policies can limit what GTK receives.

Type a query to find history items. The launcher shows up to 160 characters
per preview and searches the full text. Press Enter to copy the item. Use
Ctrl+K to delete it or clear the history. Both deletion actions require
confirmation and leave the system clipboard alone.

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
