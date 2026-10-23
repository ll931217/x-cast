# Quicklinks

Add named HTTP(S) links to `~/.config/x-cast/config.yaml`:

```yaml
plugins:
  quicklinks:
    entries:
      - id: github-search
        name: Search GitHub
        url: "https://github.com/search?q={query}&type={type:repositories}"
      - id: dashboard
        name: Open Dashboard
        url: "https://example.com/dashboard"
```

Saved configuration changes reload automatically. Search by name, add aliases or
favorites as for any other command, or choose Quicklinks in the Ctrl+P filter.
Press Tab to fill argument pills. Enter opens the URL; Ctrl+K offers Copy URL.

IDs must be unique and stable. Up to three distinct `{name}` or `{name:default}`
arguments are supported. Repeated names reuse the same value and must have the
same default. Empty inputs use their default, if provided. Values are always
percent-encoded and never interpreted as a second template or shell command.

Only HTTP(S) URLs are accepted. Credentials and placeholders in the URL authority
are rejected. Invalid entries are omitted; the first entry wins for duplicate IDs.
Disabling the provider uses `plugins.quicklinks.enabled: false`.

This first increment does **not** implement GUI creation/editing, import/export,
custom browser selection, favicons, or the full snippet placeholder language.
