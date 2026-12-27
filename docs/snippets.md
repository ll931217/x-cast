# Snippets

Add named text snippets to `~/.config/x-cast/config.yaml`, then run
`bin/x-cast reload` from the checkout.

```yaml
plugins:
  snippets:
    entries:
      - id: greeting
        name: Greeting
        keywords: [hello, email]
        text: |-
          Hello {argument name="Who"},

          Sent on {date}.
```

Search by name or keyword. Ctrl+P and **Snippet** narrow the results. Press
Enter on **Greeting**, supply a name and press Enter again. The launcher
copies the expanded text to the clipboard. Paste it in the destination app.

## Placeholders

| Placeholder | Expansion |
| --- | --- |
| `{argument name="Who"}` | Required text argument |
| `{argument name="Who" default="World"}` | Uses `World` for an empty or omitted value |
| `{clipboard}` | Current text from the regular clipboard |
| `{uuid}` | One UUID reused throughout this expansion |
| `{date}` | Local `YYYY-MM-DD` |
| `{time}` | Local `HH:MM:SS` |
| `{datetime}` | Local date and time with numeric UTC offset |
| `{cursor}` | Removed without moving the cursor |

Use up to three distinct argument names. Repeated names must have identical
defaults. Substitutions are literal. Ordinary braces, unknown placeholders
and double braces such as `{{date}}` are preserved. Date and time values
come from the local `date` command.

The launcher reads `{clipboard}` only when you run the snippet, after checking
arguments. This works independently of [clipboard history](clipboard.md).
If history capture is enabled, it can retain the expanded text you copy.
Store no secrets in snippets. The YAML file is plaintext, and search results
can expose snippet templates through the local IPC API.

The provider considers the first 500 entries and keeps the first valid entry
for each ID. Both the template and the expanded text are limited to 262,144
characters. Set `plugins.snippets.enabled: false` and reload to disable
snippets. Automatic typing, nested expansion and custom date formats are unavailable.

Press Ctrl+, and search for **Add Snippet** to create an entry. Search for
**Edit Snippet** to change an entry created in Settings. The launcher stores
these in plaintext in `shortcuts.json` beside the YAML file. Ctrl+O previews
the expansion with placeholders for clipboard contents and generated UUIDs.
