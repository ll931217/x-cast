# x-cast

A keyboard launcher for Linux written in [Blood](https://github.com/anomalyco/blood).
Blood’s native `pkg/ui` draws the panel on X11 or Wayland through Vulkan.
Search desktop applications, switch i3 or Hyprland windows, open
quicklinks, copy snippets or emoji, and run local commands. Ranking uses past
launches and the queries that led to them.

[![x-cast demo showing app search, favorites, calculations and converted Raycast and Vicinae commands](docs/ad/preview.webp)](https://raw.githubusercontent.com/ll931217/x-cast/main/docs/ad/x-cast.mp4)

[Download the 26-second demo with sound (MP4)](https://raw.githubusercontent.com/ll931217/x-cast/main/docs/ad/x-cast.mp4)
· 1080p at 60 fps · [Bloodshot source](docs/ad/xcast_spot.blood)

## Install from GitHub

The [installer](install.sh) downloads the latest [prebuilt Linux release](https://github.com/ll931217/x-cast/releases/latest)
and checks its SHA-256 digest before extracting it. The launcher needs x86-64
with AVX2, glibc 2.38 or newer and a working Vulkan driver. Run the command
as your desktop user. No compiler is required to run x-cast.

```sh
curl -fsSL https://raw.githubusercontent.com/ll931217/x-cast/main/install.sh | bash
```

Open the launcher with `~/.local/bin/x-cast show`. Use `~/.local/bin/x-cast`
where the source checkout examples below use `bin/x-cast`.

For a fresh i3 setup on Arch, Debian or Ubuntu, use the following command
instead. It requests system packages through `sudo`, backs up the i3 config
and binds **Mod+d**. Reload i3 with **Mod+Shift+c**.

```sh
curl -fsSL https://raw.githubusercontent.com/ll931217/x-cast/main/install.sh | bash -s -- --deps --i3
```

- Omit `--i3` to leave shortcuts alone. Omit `--deps` if the desktop libraries
  and helpers are already installed.
- Add `--with-compiler` to build or convert plugins. This downloads a private
  copy of Blood. Include `--deps` to install Clang as well.
- Add `--plugin https://github.com/raycast/extensions/tree/main/extensions/lichess-org`
  after `bash -s --` to install [Lichess](#install-an-extension-from-github).
  This includes `--with-compiler` automatically.
- If `~/.local/bin/x-cast` links to a development checkout, add `--replace-link`
  to switch to the installer. The checkout stays intact.

Rerun the installer to update. It reuses unchanged releases, keeps previous
versions under `~/.local/opt/x-cast/` and switches the link after checking
that the release executables start. Run `~/.local/bin/x-cast quit` after an
update so the next launch starts the new version.

## Build and run

The build targets x86-64 Linux. Use Blood 0.0.22, GNU Make, Clang 19 or
newer, `curl`, `sha256sum`, `bsdtar`, `patch` and a working Vulkan driver.

- Install development libraries for Wayland, X11, XRandR, XCB (including
  RandR and XFixes), xkbcommon, FreeType, HarfBuzz, Fontconfig, GLib and
  GObject. Install Pango, Cairo and a color emoji font for emoji textures. Noto Sans
  CJK TC supplies Chinese, Japanese and Korean text when installed.
- On X11, `xdotool` sets the window class to `x-cast` when the host starts.
  Blood UI handles text copies and snippet reads. Install `wl-clipboard`
  for [background actions on Wayland](docs/clipboard.md). Only the X11
  integration tests need `xclip`.
  Opt-in history watches X11 selections via XCB and XFixes. Native
  [Wayland history](docs/wayland.md#clipboard) requires data-control support.
- For desktop entries, install `gio` from GLib. If unavailable, x-cast
  falls back to parsing the desktop entry’s `Exec` arguments.

From the repository root in a desktop session, run

```sh
make build
bin/x-cast ping
bin/x-cast show
```

The first build downloads and verifies the pinned Blood sources in `pkg/`
and wgpu-native in `.blood/native/`. Make builds Blood UI in the local
workspace and supplies its compiler wrapper. The build installs nothing
system-wide. Keep `assets/` and `.blood/native/` in place and rebuild after
moving the checkout.

`bin/x-cast` points to the generated `xcast` client. Keep it beside
`xcast-host`, the resident process that loads the graphics libraries.
The client starts the host on demand. Subsequent shortcuts contact it
through a local socket. The host prepares the search panel when it hides
and refreshes scripts and windows on reopen before handling input.

Run `bin/x-cast host` in a terminal to see startup
errors when no host is running. After rebuilding, run `bin/x-cast quit` and
then `bin/x-cast ping` to start the new binary. Use `bin/x-cast doctor` to
check the display, helper programs, config files and connection.

On i3, `bin/x-cast setup i3` creates a link in `~/.local/bin` and adds a
`$mod+d` binding to your i3 config. It backs up the config and comments out
the previous `bindsym $mod+d` line when adding the binding. Reload i3 to
activate it. For other desktops, bind the absolute path to `bin/x-cast toggle`
in your shortcut settings. See [Wayland setup](docs/wayland.md).

The launcher loads its icon and registers Anton and OpenMono privately for
its own process. The [font files](assets/fonts) come from
[Blood’s typefaces](https://github.com/anomalyco/blood/tree/625e8c74f8938a2f727e59770f5039bdccac9a8c/site/vendor/landing-base/public/fonts)
and include both SIL Open Font licenses.

Blood decodes PNG, JPEG, WebP, XPM, ICO, SVG and SVGZ icons in process.
The [SVG extensions](extensions/svg) handle theme styles, radial gradients,
clipping, masks, filters and tiled fills. Simple ASCII labels use OpenMono.
The renderer targets static icons. It skips artwork that requires external
resources or animation. If an icon fails to load, x-cast uses a category icon.

## Install an extension from GitHub

Plugin installation compiles the plugin locally. If you installed the prebuilt
launcher without Blood and Clang, add them once with the same installer.

```sh
curl -fsSL https://raw.githubusercontent.com/ll931217/x-cast/main/install.sh | bash -s -- --deps --with-compiler
```

x-cast converts [selected Raycast and Vicinae commands](docs/plugins.md#what-converts)
into native Blood plugins. They run without Node, Raycast or Vicinae.
The demo shows Raycast’s Lichess and Vicinae’s GNOME Settings.
GNOME Settings requires `gnome-control-center` to open its panels.

Give x-cast the [GitHub folder URL](docs/plugins.md#install-from-github).
For example, install Lichess and search for **Play Game**.

```sh
bin/x-cast plugin install https://github.com/raycast/extensions/tree/main/extensions/lichess-org
```

The installer converts the command to Blood, builds it and reloads the
launcher. Use `bin/x-cast plugin remove lichess-org` to uninstall it.

## Upgrading from the earlier host

Stop the previous host before starting the new binary. Existing settings and
history stay in the XDG directories. Python and React/Node plugins are no
longer loaded. For Raycast or Vicinae source, check which commands can be
[converted to Blood](docs/plugins.md#convert-a-raycast-or-vicinae-extension).
The converter supports simple no-view commands and static lists, including
lists built with `.map()` over literal data. Interactive React views and
custom backend logic need a manual port.

```sh
bin/x-cast plugin convert ./my-extension --check
bin/x-cast plugin convert ./my-extension ./my-plugin
# Review ./my-plugin/src/main.blood before installing.
bin/x-cast plugin install my-plugin ./my-plugin
```

Script Commands remain ordinary executables and use their own interpreters.

## Keyboard

| Keys | Action |
| --- | --- |
| ↑ or ↓ | Select a result or scroll a confirmation |
| Page Up or Page Down | Move by one page |
| Enter | Run the selected action, supply required arguments or accept a prompt |
| Tab or Shift+Tab | Move to the next or previous result |
| Ctrl+K | Open actions, including favorites and aliases (Ctrl+Shift+K with Vim navigation) |
| Ctrl+P or Ctrl+G | Choose or clear a search filter |
| Ctrl+/ | Search keyboard shortcuts and prefixes |
| Ctrl+O | Toggle the selected result’s preview |
| Ctrl+Page Up or Ctrl+Page Down | Scroll the preview |
| Ctrl+Shift+F | Add or remove the selected favorite |
| Ctrl+Alt+↑ or Ctrl+Alt+↓ | Reorder a favorite |
| Ctrl+Z | Undo the last command disable or favorite removal |
| Ctrl+1 through Ctrl+9 | Pick a visible result |
| Ctrl+, | Open settings, including theme presets and Manage Commands |
| Esc | Go back or hide the launcher |

Press **Ctrl+K** on an application to set an alias, reorder favorites or copy its desktop ID.
On i3 and Hyprland, open windows appear in the action menu. Search **Running applications**
in Settings to choose whether Enter launches an app or focuses its most recently
focused matching window. See [window switching](docs/productivity.md).

![WezTerm actions with shortcuts for favorites and disabling a command](docs/screenshots/actions.png)

### Search and previews

![x-cast highlighting the term match in WezTerm above other results](docs/screenshots/hero.png)

Hold Ctrl to highlight the numbered results. Press **Ctrl+/** from search to
find shortcuts by action or key. The help list also shows your configured
search prefixes.

| Example | Search |
| --- | --- |
| `@firefox` | Open windows |
| `#3` | Active workspaces |
| `clip invoice` | [Clipboard history](docs/clipboard.md) when capture is enabled |
| `palette` | Desktop actions, ordered by the focused app when Atria is running |
| `ssh prod` | Explicit Host aliases from `~/.ssh/config` |
| `git app` | Local repositories and worktrees |
| `docker web` | Running and stopped Docker containers |
| `timeline project` | Atria windows, notifications, jobs and opted-in clipboard history |
| `/invoice` | Files in indexed directories |
| `:rocket` | Emoji |
| `=20% of 145` | Calculator |
| `>deploy` | Script Commands |
| `;hello` | Snippets |
| `?docker` | Configured web engines |

Open the palette with `x-cast search 'palette '`. The SSH, Git and Docker
pickers work without Atria. Use each keyword alone to list all entries,
or add a search term. SSH and Git open Alacritty. Git checks up to two
levels under `~/Projects`, `~/GitHub`, `~/.t3/projects` and `~/.t3/worktrees`.
Press Enter on a container to choose logs, inspect, start, stop or restart.
Logs and inspect keep the terminal open. Changes require a second Enter
to confirm. Escape cancels.

x-cast asks `~/.local/bin/atria api v1 capabilities` which desktop commands
are available when opening or reloading the launcher. It accepts known
actions only and falls back to the legacy CLI for older installations.
Try `>audio`, `>notifications` or `remind 20m Take a break`.
The launcher passes the reminder as literal text and omits it from search
history. Try `>palette`, `>scene`, `>inspector` or `>media` for desktop
controls. `>focus` starts a 25-minute focus session.

Enter `timeline` to see recent items, then type to filter them locally.
x-cast keeps the desktop snapshot in memory and excludes these searches
from launcher history. Private profiles hide timeline, SSH, Git and Docker
results. The palette skips context lookup and only offers profile, audio
and media controls when available.
The [clipboard capture settings](docs/clipboard.md) still govern clipboard
history and retention.

x-cast picks up Atria’s session colors, supported fonts and reduced motion
on reload. Set `plugins.atria.theme` to `false` to keep your own theme,
or `plugins.atria.enabled` to `false` to disable the integration.

An exact alias takes priority over a prefix. Start with a backslash to
search literally, for example `\?docker`. A Ctrl+P filter takes priority over
prefixes. Click the filter by the search box or press **Ctrl+G** to clear
it and keep the search text. Scoped searches exclude unrelated web results.

Customize a prefix in `config.yaml` with one distinct ASCII punctuation
character. An empty string disables it. Run `bin/x-cast reload` after changes.

```yaml
search_prefixes:
  windows: "@"
  workspaces: "#"
  files: "/"
  emoji: ":"
  calculator: "="
  scripts: ">"
  snippets: ";"
  web: "?"
```

Press **Ctrl+O** to inspect the selected result. Use **Ctrl+Page Up/Down**
to scroll the preview. On narrow displays the preview occupies the list
area. Press Ctrl+O again to return to the list. Applications show matched
windows and available actions. The calculator shows history and converts
unsigned integers to hex and binary. Clipboard entries show the captured
text and timestamp only when you have enabled history. File previews
read up to 64 KiB from an indexed regular file. Template previews update
as you enter arguments and leave private or generated values as placeholders.

### Edit settings from the launcher

Press **Ctrl+,** and search by name, category, description or current value.
Highlight a theme to preview it, press Enter to apply it or Esc to leave it
unchanged. Settings marked **YAML** are controlled by your configuration.

Search for **Add Quicklink**, **Add Snippet** or **Add Hotkey** and follow the
two prompts. Search for **Edit** to change an existing launcher-created
entry. Clear its value and type `DELETE` at the confirmation to remove it.
Find a command ID in its Ctrl+O preview. The editor excludes temporary
clipboard entries and i3 targets. It saves entries in plaintext in
`shortcuts.json` beside
`config.yaml`. Keep secrets out of both files. YAML entries remain managed
in YAML and take precedence. Links and snippets refresh immediately. To
apply a hotkey to i3, run `bin/x-cast setup hotkeys` after saving.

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
- Type `2+2`, `sqrt(16)*3` or `20% of 145` and press Enter to copy the result.
  The calculator saves up to 20 copied calculations in
  `~/.local/share/x-cast/calculator-history.json` by default.
- Quicklinks accept HTTP(S) templates with up to three arguments. Values are
  URL-encoded. `xdg-open` handles URLs and files. Omit `fallbacks` to use
  Google and DuckDuckGo, or set `fallbacks: []` to disable web search rows.
- Snippets can include `{date}`, `{time}`, `{datetime}`, `{uuid}` and
  `{clipboard}`. The host reads the clipboard when expanding that placeholder
  or capturing opt-in [clipboard history](docs/clipboard.md).
- Emoji search uses local Unicode or rofi-emoji data when available and a
  smaller built-in list otherwise. Switching windows and workspaces needs
  `i3-msg` on i3 or `hyprctl` on [Hyprland](docs/wayland.md#hyprland).
- Set `enabled: false` under a built-in provider such as `emoji-picker` or
  `script-commands` to disable it. See [Blood plugins and Script Commands](docs/plugins.md)
  to add commands of your own.

![The calculator shows 29 for 20% of 145 and offers to copy the result](docs/screenshots/calculator.png)

### Appearance

New profiles use the Blood theme. To switch an existing profile, press
**Ctrl+,**, type **Blood** and press **Enter**. Selecting a preset replaces
the current palette and clears any Alacritty import.

Selection takes effect immediately, even while the red marker moves.
Press **Enter** at any point to run the highlighted result. A star marks
favorites. To turn off all transitions, including previews, menus, filters,
feedback and theme changes, set `X_CAST_REDUCED_MOTION=1` in the host
environment and restart the host.

![Settings with the Blood theme active and controls for navigation, search and zoom](docs/screenshots/settings.png)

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
bin/x-cast power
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

### i3 power menu

To open the power menu with Super+Shift+Q, add this binding to your i3
config or replace the existing binding for that shortcut, then reload i3.

```i3
bindsym Mod4+Shift+q exec --no-startup-id $HOME/.local/bin/x-cast power
```

Type to filter the menu or use the arrow keys. Lock starts immediately.
Suspend, Logout, Reboot and Shutdown open a confirmation with the action
highlighted. Press Enter again to confirm or Esc to cancel.

With Atria, the menu can show active recordings, tracked job counts and
warnings from the previous shutdown. These hints depend on local session
data and journal access. Save your work before confirming. On Atria
Wayland, the session helper handles transitions and verifies the lock
before requesting suspend.

Lock and Suspend use `~/.local/bin/desktop-lock` when installed, so they
share the desktop shortcut’s lock screen. Standalone installations use
`i3lock`. If locking fails or takes longer than five seconds, x-cast
cancels the suspend request.

After you confirm Logout, Reboot or Shutdown, x-cast hides the menu and
runs `~/.local/bin/atria-power-transition` with `logout`, `reboot` or
`poweroff` respectively. When that helper is unavailable, x-cast looks
for the existing `~/.local/bin/atria-transition` login symlink instead.
It runs at most one animation. After at most three seconds,
x-cast asks i3 to exit or systemd to perform the selected power action.
If the request fails, the menu reopens with an error.

## Develop

```sh
make check lint test build
make integration
```

`make test` runs the native launcher and SVG renderer tests. Make applies
the [patches](patches) and local Blood extensions to a fresh copy of the
pinned SVG package. Edits under `pkg/svg/` are overwritten on regeneration.
The [plugin SDK](sdk/lib/src/sdk.blood) and
[example plugin](sdk/example/src/main.blood) share a separate Blood workspace.

`make integration` tests the launcher, the SDK example and a converted
extension on a private X11 display with software Vulkan.
See the [verification guide](.agents/skills/verify-changes/SKILL.md)
for test dependencies.

### Publish a release

Run `make dist` to test the archive locally. It writes
`x-cast-linux-x86_64.tar.gz` and its `.sha256` file under `.blood/native/`.
The archive includes the launcher, graphics library, fonts, icons, SDK and
license notices.

To publish, set a new version in `package.blood` and merge it into `main`.
Run [Publish Linux release](https://github.com/ll931217/x-cast/actions/workflows/release.yml)
on `main`. The workflow checks and tests the code, packages the executable,
tests a clean extraction and publishes both files under the matching version tag.
