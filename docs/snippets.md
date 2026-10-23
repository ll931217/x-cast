# Snippets

Search and copy named text snippets. Configure them in `config.yaml`:

```yaml
plugins:
  snippets:
    entries:
      - id: greeting
        name: Greeting
        keywords: [hello, email]
        text: |
          Hello {argument name="Who" default="World"},

          Sent on {date}.
```

Search by name/keywords, use Ctrl+P → Snippets to filter, Tab into argument pills,
and Enter to copy. Paste normally in your destination app. Changes reload live.
IDs must be unique and stable; first duplicate wins. Invalid entries are omitted.
At most 500 configured entries and 256 Ki characters per snippet are accepted.

Supported placeholders:

| Placeholder | Expansion |
|---|---|
| `{argument name="Who"}` | Required text argument; at most three distinct names |
| `{argument name="Who" default="World"}` | Optional argument using its default when empty |
| `{clipboard}` | Current clipboard text, read only when explicitly copying the snippet |
| `{uuid}` | One generated UUID, reused for repeated placeholders in that expansion |
| `{date}` | Local `YYYY-MM-DD` |
| `{time}` | Local `HH:MM:SS` |
| `{datetime}` | Local date/time with numeric UTC offset |
| `{cursor}` | Removed when copying; does not reposition the cursor |

Repeated arguments must use the same default. Substituted text is never evaluated
as a second template. Ordinary code braces and unrecognized placeholders are
preserved literally; double braces such as `{{date}}` remain literal too.

No automatic typing/expansion, snippet nesting, custom date formats, modifiers,
dropdown arguments, or GUI CRUD/import/export is implemented. These are not
claimed as Raycast-compatible. Snippets live in your config as plaintext: avoid
putting passwords in configuration. Clipboard contents are never indexed or
persisted by this provider. Disable with `plugins.snippets.enabled: false`.
