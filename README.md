# x-cast

A keyboard launcher for Linux written in [Blood](https://github.com/anomalyco/blood)
with a GTK 3 window. Search desktop applications, switch i3 windows, open
quicklinks, copy snippets or emoji, and run local commands. Ranking uses past
launches and the queries that led to them.

![x-cast showing numbered application results with Firefox selected](docs/screenshots/hero.png)

## Build and run

Use Blood 0.0.22 and development libraries for GTK 3, GDK 3, GdkPixbuf,
GLib, GObject and Fontconfig. Run these commands from your desktop session
in the repository root.

```sh
blood build
bin/x-cast ping
bin/x-cast show
```

`bin/x-cast` points to the generated `xcast` executable. The CLI starts a
resident host on demand. Run `bin/x-cast host` in a terminal to see startup
errors when no host is running. After rebuilding, run `bin/x-cast quit` and
then `bin/x-cast ping` to start the new binary. Use `bin/x-cast doctor` to
check the display, helper programs, config files and connection.

On i3, `bin/x-cast setup i3` creates a link in `~/.local/bin` and adds a
`$mod+d` binding to your i3 config. It backs up the config and comments out
the previous `bindsym $mod+d` line when adding the binding. Reload i3 to
activate it. For other desktops, bind the absolute path to `bin/x-cast toggle`
in your shortcut settings. See [Wayland setup](docs/wayland.md).

Keep `assets/` beside the compiled `xcast` executable when moving it.
The launcher loads its icon and registers Anton and OpenMono privately for
its own process. The [font files](assets/fonts) come from
[Blood’s typefaces](https://github.com/anomalyco/blood/tree/625e8c74f8938a2f727e59770f5039bdccac9a8c/site/vendor/landing-base/public/fonts)
and include both SIL Open Font licenses.

## Upgrading from the earlier host

Stop the previous host before starting the new binary. Existing settings and
history stay in the XDG directories. Python and React/Node plugins are no
longer loaded. Port their commands with the [Blood SDK](docs/plugins.md).
Script Commands remain ordinary executables and use their own interpreters.

## Keyboard

| Keys | Action |
| --- | --- |
| ↑ or ↓ | Select a result or scroll a confirmation |
| Page Up or Page Down | Move by one page |
| Enter | Run the selected action, supply required arguments or accept a prompt |
| Tab or Shift+Tab | Move to the next or previous result |
| Ctrl+K | Open actions, including favorites and aliases (Ctrl+Shift+K with Vim navigation) |
| Ctrl+P | Choose a search filter |
| Ctrl+1 through Ctrl+9 | Pick a visible result |
| Ctrl+, | Open settings, including theme presets and Manage Commands |
| Esc | Go back or hide the launcher |

## Configure

The host creates `config.yaml` and `theme.yaml` in `~/.config/x-cast/` on first
use. `XDG_CONFIG_HOME` changes the base directory. `X_CAST_CONFIG_DIR` overrides
the entire x-cast config directory. After editing, run `bin/x-cast reload`.

For example, this `config.yaml` enables file search in one folder, switches the
calculator to degrees and defines two commands.

```yaml
general:
  root_search_sensitivity: medium
  ui_zoom: 1.1
plugins:
  file-search:
    roots: ["~/Documents"]
    include_hidden: false
    max_files: 10000
  calculator:
    angle_unit: degrees
  quicklinks:
    entries:
      - id: github
        name: Search GitHub
        url: "https://github.com/search?q={query}"
  snippets:
    entries:
      - id: hello
        name: Greeting
        text: "Hi {argument name=person}!"
fallbacks:
  - title: Search Kagi
    url: "https://kagi.com/search?q={query}"
```

- File search indexes names and paths only in configured roots. Start with
  small local directories. Symlinks are skipped.
- Type `2+2`, `sqrt(16)*3` or `20% of 50` and press Enter to copy the result.
  The calculator saves up to 20 copied calculations in
  `~/.local/share/x-cast/calculator-history.json` by default.
- Quicklinks accept HTTP(S) templates with up to three arguments. Values are
  URL-encoded. `xdg-open` handles URLs and files. Omit `fallbacks` to use
  Google and DuckDuckGo, or set `fallbacks: []` to disable web search rows.
- Snippets can include `{date}`, `{time}`, `{datetime}`, `{uuid}` and
  `{clipboard}`. GTK reads the clipboard only when that placeholder is used or history capture is enabled. See
  [clipboard access and history](docs/clipboard.md).
- Emoji search uses local Unicode or rofi-emoji data when available and a
  smaller built-in list otherwise. Switching windows and workspaces needs
  `i3-msg` and an active i3 session.
- Set `enabled: false` under a built-in provider such as `emoji-picker` or
  `script-commands` to disable it. See [Blood plugins and Script Commands](docs/plugins.md)
  to add commands of your own.

### Appearance

New profiles use the Blood theme. To switch an existing profile, press
**Ctrl+,**, type **Blood** and press **Enter**. Selecting a preset replaces
the current palette and clears any Alacritty import. The position indicator
and selection transitions follow GTK’s animation setting.

Edit `theme.yaml` to override the defaults below. To import a local
Alacritty palette, set `from_alacritty` to its TOML file. Explicit colors
take priority.

```yaml
colors:
  background: "#0a0a0a"
  text: "#ffffff"
  selected_text: "#ff465a"
  selected_background: "#281216"
  border: "#303030"
  error: "#ff6170"
font:
  family: OpenMono Kinky
  body: 15
```

## CLI

```sh
bin/x-cast toggle
bin/x-cast settings
bin/x-cast call system.info
bin/x-cast call rootSearch.search '{"query":"term"}'
bin/x-cast run app:firefox
bin/x-cast open 'x-cast://search?q=terminal'
```

For per-command i3 shortcuts, add `hotkeys: {"app:firefox": "$mod+Shift+f"}`
to `config.yaml` and run `bin/x-cast setup hotkeys`. This writes
`i3-hotkeys.conf`, includes it from your i3 config and reloads i3.
`bin/x-cast setup links` registers desktop link handlers via `xdg-mime`.

## Develop

```sh
blood check
blood lint
blood test
blood build
```

The native test engine supports the desktop and process services used by
the launcher. The [plugin SDK](sdk/lib/src/sdk.blood) and
[example plugin](sdk/example/src/main.blood) share a separate Blood workspace.

Run `(cd integration && blood run)` after building to exercise the launcher
and a compiled plugin on an isolated X11 display. See the [verification
guide](.agents/skills/verify-changes/SKILL.md) for test dependencies.
