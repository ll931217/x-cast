# File search

The bundled `file-search` provider indexes **filenames and paths**, not contents.
It supplies ordinary candidates to the existing root-search ranker (including
frecency), only while searching. Choose **Files** in the Ctrl+P filter.

## Opt in

Add folders to `~/.config/x-cast/config.yaml`:

```yaml
plugins:
  file-search:
    roots:
      - ~/Documents
      - /home/your-user/Projects
    excludes: [node_modules, .git, .cache, __pycache__, '*.tmp', 'reports/private']
    include_hidden: false
    max_files: 10000
    max_entries: 100000
    refresh_seconds: 60
```

**No folders are scanned by default.** [D] Unlike SPEC §8.6's original whole-home
default, indexing is opt-in for privacy and predictable startup cost. Start with
small local folders. Roots must be absolute or start with `~/`; relative roots
are skipped. No files or directories are created by indexing.

Changes to settings are noticed during candidate requests or within five seconds.
Old rows are discarded immediately when changed settings are observed, and
outdated background callbacks cannot republish them. Removing all roots disables
indexing, as does `plugins.file-search.enabled: false`. Invalid list entries are
skipped individually: one malformed or missing root does not prevent good siblings
from being indexed. Invalid scalar settings
use the defaults above and generate a notification.

## Bounds, exclusions and refresh

- Scans run on a worker; searches return the latest completed in-memory snapshot.
  At most one scan runs at once. First results appear after the first scan finishes.
- Default exclusions above apply when `excludes` is omitted. A supplied list
  **replaces** them; `[]` disables pattern exclusions. Patterns are case-sensitive
  `fnmatch` globs matched against each basename and root-relative POSIX path.
  Matching a directory prunes its subtree. These are not gitignore rules;
  `.gitignore`, `.ignore`, `.rayignore` and `CACHEDIR.TAG` are not read.
- Hidden entries/subtrees are skipped unless `include_hidden: true`. Explicit
  hidden root folders are allowed. Symlink files and directories are always
  skipped, including roots with a symlink component; no follow-symlinks option.
- Only regular files become rows; directories, sockets and devices do not.
  Overlapping roots are deduplicated by absolute path. Hard links remain separate.
- Limits apply across roots: `max_files` 1–50,000 (default 10,000), `max_entries`
  1–500,000 (default 100,000, including skipped files and directories), and a
  cooperative ten-second scan deadline. At most 64 roots and 128 patterns are
  accepted. A limit produces partial results and a notification; traversal order
  is filesystem order, not a promise of the globally best matching files.
- `refresh_seconds` is an integer 5–3,600 (default 60), measured after a scan
  finishes. A five-second Qt timer schedules periodic refresh, even while closed.
  Updates are polling, not recursive inotify. Failures are throttled to the refresh
  interval and repeated identical index warnings are suppressed until recovery.

## Actions and failures

Enter **opens** the file; the action panel also offers **Reveal in File Manager**
(opens the parent directory, without selecting a particular file) and **Copy
Absolute Path**. Open/reveal invoke `xdg-open` with a percent-encoded `file:` URI
as a single argv item, never a shell. Open/reveal require `xdg-open`, run in workers
with a 15-second timeout, and report missing programs, nonzero exits or timeouts
through desktop failure notifications. Dispatch closes the launcher and records
a visit before completion; an external application's later failure cannot be detected.

Copy uses the host's native Qt clipboard API on the GUI thread. It works on both
Wayland and X11 without `xclip` or a clipboard subprocess, and performs no file
I/O. Success closes the launcher, records a visit and shows a "Copied absolute
path" HUD. If the clipboard is unavailable, a failure toast keeps the launcher
open without recording a visit.

Actions reject paths no longer present in the current index, including after a
configuration change. Existing displayed snapshots may expire at the next scan;
search again if prompted. Like ordinary desktop launchers this is **not a security
sandbox**: files can disappear or be replaced between scanning and opening.
No file contents are read; indexed names/paths live only in process memory, but
normal launcher visit/history state may retain command identifiers (absolute paths).

Filesystem calls on slow mounts may exceed the cooperative deadline; they never
block Qt, but that worker cannot be cancelled until the OS call returns. Avoid
network/unresponsive roots. No persistent index, content extraction, previews,
Open With, trash, or special file-search detail UI is implemented in this increment.
