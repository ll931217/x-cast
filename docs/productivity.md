# Productivity providers

Bundled Python providers load automatically on host restart. They use the normal
root-search ranking, favorites, aliases and Ctrl+P filters described in
[plugins.md](plugins.md). No additional Python dependencies are required.

```yaml
plugins:
  emoji-picker:
    enabled: true
  i3-windows:
    enabled: true
```

Both default to enabled. Settings are read dynamically: saving `enabled: false`
removes rows and prevents actions and new background work without restarting.
An already-running request may finish, but cannot restore disabled i3 rows.
Re-enabling resumes discovery on the next candidate refresh.

## Emoji picker

Type an English name (`rocket`), an alias (`thumbsup`, `+1`, `tada`, `lol`) or a
colon-style shortcode (`:thumbsup:`, `:rainbow_flag:`). Ctrl+P offers emoji group
filters after the initial asynchronous data load. Emoji rows appear only while
searching, avoiding thousands of entries on an empty root. Enter runs **Copy
Emoji**, puts the exact Unicode sequence on the clipboard through the host
(`xclip`), and hides the launcher. Paste yourself; no keys or automatic paste
are generated. Font support determines whether a sequence renders correctly.

Data is loaded locally, on a background thread, from the first usable source:

1. `/usr/share/unicode/emoji/emoji-test.txt`
2. `/usr/share/unicode/emoji-test.txt`
3. `/usr/share/rofi-emoji/all_emojis.txt`

Unicode data includes every fully-qualified sequence in that installed version
(including skin tones, flags and joined sequences). Rofi's complete installed
TSV supplies groups, English names and richer aliases; it is present on the
development system. Neither format is downloaded or bundled. Coverage and emoji
version therefore depend on system packages. Malformed entries are skipped.
Without usable system data, `emoji_picker.py` contains an independently curated
53-entry practical fallback spanning faces, gestures, food, objects, symbols and
flags. That fallback is **not** the complete Unicode emoji inventory. Name-based
underscore shortcodes and common aliases are added to every data source; GitHub
shortcode parity and localized names are not promised. Restart after updating
system emoji data; there is no skin-tone preference or recents store yet.

## i3 windows and workspaces

Requires X11, `i3-msg` on PATH and an accessible i3 socket. Native Wayland disables
this provider without starting its polling timer. On other X11 window managers,
missing tools or connection/JSON errors simply produce no rows. No IPC is sent
on module import or registration. The first enabled candidate refresh begins a
three-second Qt timer; at most one discovery job runs at once. Every IPC request
has a two-second subprocess timeout. Tree and workspace reads happen only on a
background thread, never on the UI thread. Disabled providers do not poll.

Search window titles, application classes or workspace names; Ctrl+P offers
**i3 Windows** and **i3 Workspaces**. Both normal and floating containers are
included; x-cast surfaces are excluded. Enter runs **Switch To**. It hides the
launcher first, then checks Qt window visibility at 50 ms intervals for at most
about one second before issuing focus. A still-visible host surface aborts with
a notification rather than stealing focus. Settings dialogs must also be hidden.
Closed targets and rejected commands report failure, with no automatic retries.

Only existing discovered targets can be selected. Numeric container IDs must be
positive integers, not strings or booleans. Workspace names are JSON-quoted in a
single i3 command argument; no shell is used. Workspace switching disables i3's
auto-back-and-forth behavior. No close, kill, move, resize, workspace creation UI,
or arbitrary i3 command action is provided. A workspace disappearing between
poll and switch can still be recreated by i3's normal workspace command.
Discovery is a periodically refreshed snapshot, not an i3 event subscription.
