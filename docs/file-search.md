# File search

File search is opt-in. It matches regular files by name and path. It does
not read file contents for indexing. Start with small local directories in
`~/.config/x-cast/config.yaml`.

```yaml
plugins:
  file-search:
    roots: ["~/Documents", "~/Projects"]
    excludes: [node_modules, .git, .cache, __pycache__, "*.tmp", "reports/private"]
    include_hidden: false
    max_files: 10000
    max_entries: 100000
```

Run `bin/x-cast reload` from the checkout after changing the settings or
adding, moving or deleting files. The host builds the in-memory index at
startup and on reload. There is no periodic scan or file watcher. Remove
all roots or set `plugins.file-search.enabled: false` and reload to disable it.

## Find and open a file

Type part of a filename or path. Ctrl+P and **File** narrow the results.
Press Enter to open the file. Ctrl+K also offers **Reveal in File Manager**
and **Copy Absolute Path**. Reveal opens the parent directory without
selecting a file. Copy puts the full path on the [clipboard](clipboard.md).

Open and reveal pass a percent-encoded `file:` URI to `xdg-open`. The host
rechecks the path and rejects a missing file or symlink. The file can still
change after that check. Starting `xdg-open` cannot establish whether the
destination application successfully opened the file.

## Scope and limits

- Roots must be absolute or begin with `~/`. The scan skips inaccessible
  directories, symlinks and roots containing symlink components. Explicit
  hidden roots work. By default, dotfiles and hidden subdirectories are skipped.
- The default exclusions are `node_modules`, `.git`, `.cache` and `__pycache__`.
  An explicit list replaces those defaults. Use `[]` for no pattern exclusions.
- Patterns are case-sensitive globs matched against each basename and each
  root-relative path. Wildcards can match slashes. A matching directory
  excludes its subtree. The scan ignores `.gitignore` rules.
- The provider accepts up to 64 roots and 128 exclusions. The defaults above
  count up to 10,000 files and 100,000 entries across all roots, including
  skipped entries in the latter count. The maximums are 50,000 files and
  500,000 entries.
- The scan checks a ten-second time budget between batches. Reaching a limit
  leaves a partial index. A slow filesystem call can exceed the budget and
  delay startup or reload. Avoid unresponsive or remote mounts.

Search results expose file paths through the local IPC API. Visits, favorites
and aliases can retain absolute paths in command IDs after the index is gone.
Use `/invoice` to search for a file and Ctrl+O to preview it. The preview
shows its path, size and modification time, plus UTF-8 text for regular
files up to 64 KiB. Ctrl+Page Up and Ctrl+Page Down scroll the preview.
There is no persistent content index, trash action or app chooser.
