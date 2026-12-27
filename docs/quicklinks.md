# Quicklinks

Press Ctrl+, and search for **Add Quicklink** to enter a name and a URL.
Ctrl+O previews the encoded URL while you fill in arguments. Search for
**Edit Quicklink** to change one you created in Settings.

To manage links in YAML, add named HTTP or HTTPS links to `~/.config/x-cast/config.yaml`. Run
`bin/x-cast reload` from the checkout after saving.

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

Search by name or hostname, or choose **Quicklink** with Ctrl+P. Press Enter
on **Search GitHub**, enter the search term and press Enter. At the optional
`type` prompt, press Enter to use `repositories` or supply a different type.
The launcher opens the resulting URL with `xdg-open`. To inspect the URL
without opening it, choose **Copy URL** with Ctrl+K.

## Template rules

- `{query}` is a required argument in this example. `{type:repositories}`
  uses `repositories` when the corresponding value is empty or omitted.
- Use up to three distinct argument names. Names start with an ASCII letter
  or underscore and may also contain digits. Repeated names share one value
  and must have identical defaults.
- The launcher percent-encodes each inserted value once. For example, `a/b`
  becomes `a%2Fb`. Inserted text cannot introduce new placeholders.
- Use a fixed hostname. Credentials and placeholders in the authority are
  rejected. Keep secrets out of URLs, which may appear in search results
  and browser history.

Use stable, unique IDs such as `github-search`. Its command ID is
`quicklinks:github-search`. Invalid entries are skipped and the first valid
entry for each ID wins. Set `plugins.quicklinks.enabled: false` and reload
to disable all quicklinks. YAML entries take priority over editor entries with the same ID. The provider
uses the system URL handler and has no per-link browser setting.
