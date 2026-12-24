# x-cast

A Raycast-style launcher for X11 (i3) and native Wayland. It learns what you use, ranks results with a port of Raycast's root-search algorithm, and is configured with two YAML files.

* **Learns your habits.** Frecency and learned search terms: if you type `ff` and pick Firefox, `ff` keeps meaning Firefox.
* **Your shortcuts.** Give any app an alias, pin favorites, hide what you never use.
* **Keyboard-first.** Ctrl+K action panel, Ctrl+1–9 quick picks, search history on ↑, emacs-style navigation.
* **Light.** Plain Qt (PySide6), no Electron. The base launcher needs no Node; React extensions use an optional Node runtime. The window opens in about 45 ms on the original X11 setup.

<p align="center"><img src="docs/screenshots/hero.png" alt="x-cast listing applications" width="640"></p>

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/search.png" alt="Searching for 'term' ranks terminals first"></td>
    <td width="50%"><img src="docs/screenshots/actions.png" alt="The Ctrl+K action panel for Alacritty"></td>
  </tr>
  <tr>
    <td align="center"><b>Ranked search with web fallbacks</b></td>
    <td align="center"><b>Ctrl+K: actions for any result</b></td>
  </tr>
</table>

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/calculator.png" alt="The built-in calculator: the answer in large type, with history"></td>
    <td width="50%"><img src="docs/screenshots/plugins.png" alt="The Plugins page in the settings window"></td>
  </tr>
  <tr>
    <td align="center"><b>Calculator with history</b></td>
    <td align="center"><b>Add, turn off and remove plugins</b></td>
  </tr>
</table>

Six themes from `theme.yaml` (the palettes are in `docs/capture.sh`):

<img src="docs/screenshots/themes.png" alt="x-cast in six color themes">

## Install

Build the CLI and search engine with [Blood](https://github.com/anomalyco/blood) 0.0.22 and Clang 16 or newer. The Qt host still needs Python 3.11+, `nc` (netcat-openbsd), `xdg-open` and `notify-send`. Copy uses Qt's native clipboard on both X11 and Wayland.

```sh
git clone https://github.com/ll931217/x-cast.git && cd x-cast
uv sync
blood build
bin/x-cast setup i3      # symlink ~/.local/bin/x-cast, bind $mod+d (your old $mod+d line is commented out)
bin/x-cast ping          # start the host and wait for a reply
bin/x-cast doctor        # check the running host and dependencies
```

Reload i3, then press `$mod+d`. The host starts on first use and stays running.

For native Wayland, run `QT_QPA_PLATFORM=wayland bin/x-cast host` and configure a compositor shortcut. See [Wayland setup and limitations](docs/wayland.md): this is a native toplevel, not layer-shell; placement and focus remain compositor-owned.

## Productivity and extensions

| Capability | Setup and scope |
|---|---|
| Quicklinks | [Named URL templates and argument pills](docs/quicklinks.md) |
| Emoji and i3 switching | [Local emoji data; switch windows/workspaces](docs/productivity.md) |
| File search | [Opt-in roots and bounded background indexing](docs/file-search.md) |
| Clipboard history | [Explicit capture opt-in; memory-only unless persistence is enabled](docs/clipboard.md) |
| Snippets | [Search/copy text and placeholders](docs/snippets.md); no automatic typing |
| React/TypeScript extensions | [Optional trusted-code runtime](docs/extensions.md), [safe catalog installation](docs/install-extensions.md) |

**Vicinae catalog compatibility is incomplete.** Number Converter is the first authentic tested target; the rest of the catalog is not certified. See the [measured compatibility gaps](docs/vicinae-compatibility.md). Installing a bundle does not prove it works or enable the runtime.

## Configure

`~/.config/x-cast/config.yaml` and `theme.yaml` are created with every option and its default on first run. Saved changes apply live.

Open `x-cast settings` → **Appearance** to choose Tokyo Night, Gruvbox, Rosé Pine, Flexoki Light, Everforest or GitHub Dark. Preview colors, fonts, sizes, corner radius and screen gap. Choose **Apply theme** to save or **Discard changes** to restore the saved values. Use Tab to move between controls and Ctrl+Tab to switch pages.

You can also follow a local Alacritty TOML file. Choose a regular file up to 1 MiB. Switching to a different file replaces old color overrides and keeps your fonts and layout.

Applying a theme updates `theme.yaml` atomically and preserves unknown options. If the file is a symlink, x-cast updates its target and leaves the link intact. YAML formatting and comments may change. If the contents or symlink destination change while you edit, reload the settings before applying a new draft.

```yaml
# config.yaml
general:
  window_mode: compact      # expanded | compact
  ui_zoom: 1.2
fallbacks:
  - title: Search Kagi
    url: https://kagi.com/search?q={query}
```

```yaml
# theme.yaml
from_alacritty: ~/.config/alacritty/amp.toml   # optional: take the colors from an Alacritty theme
colors:
  background: "#1a1b26"
  selected_text: "#7aa2f7"
font:
  family: Sans
  icon_family: JetBrainsMono Nerd Font
corner_radius: 8
```

## Keyboard

| Key | Does |
|---|---|
| `↵` / `Ctrl+↵` / `Ctrl+Shift+↵` | Run the first, second or third action |
| `Ctrl+K` | Open the action panel |
| `Ctrl+1`…`9` | Pick a result |
| `↑` on an empty search | Search history |
| `Ctrl+↑` / `Ctrl+↓` | Jump between sections |
| `Ctrl+N` / `Ctrl+P` | Next / previous |
| `Ctrl+Shift+F` | Add to favorites (`Ctrl+Alt+↑↓` to reorder) |
| `Ctrl+Shift+C` | Copy desktop id |
| `Alt+Shift+D` | Disable a command |
| `Esc` / `Shift+Esc` | Back / back to root |
| `Ctrl +` / `Ctrl −` / `Ctrl 0` | Zoom |

## CLI

```
x-cast toggle | show | hide
x-cast run app:firefox
x-cast call system.info
x-cast host        # run in the foreground to see logs
x-cast doctor
```

## Develop

Run `blood build` after changing any Blood source or pulling updates. The tracked `bin/x-cast` symlink points to the generated `xcast` executable at the repository root. Keep the executable there so it can find the virtual environment and host scripts. Restart a running host after rebuilding so it picks up the new core.

- `src/cli.blood` handles the command line, setup and communication with the desktop host.
- `src/core.blood` dispatches requests for search, ranking, history, settings, themes, provider rows, actions and extension handling. The host runs one private `xcast core` process and replaces its candidate catalog when providers change. With clipboard history enabled, searchable text is part of that in-memory catalog.
- `host/` runs PySide6, file watchers, desktop operations and Python plugins. `plugin/` holds the QML interface, live JavaScript callbacks and display sessions. `extensions/` provides the optional Node and React runtime for trusted extensions.

Build before running the Python or Node tests. Both suites call the executable.

```sh
blood test && blood check && blood lint && blood build
node --test tests/*.test.js tests/*.test.mjs
.venv/bin/python -m unittest discover -s tests -p 'test_*.py'
.venv/bin/python tests/qml-integration.py  # isolated offscreen Qt; no live desktop needed
.venv/bin/python tests/features-ui.py
.venv/bin/python tests/extension-form-ui.py
.venv/bin/python tests/extension-outcomes-ui.py
tests/smoke.sh                # live check against the running host (shows and hides the window, never types)
docs/capture.sh               # regenerate docs/screenshots with a throwaway host (types into the launcher after checking focus)
```

Behaviour comes from a static reverse-engineering pass over Raycast; see `SPEC.md` and `reference/`. No Raycast code is included.

## Plugins and settings

- Add a plugin from the settings window (`x-cast settings`, Plugins page): paste a path or `https://` link to a `.py` file. Or drop the file in `~/.config/x-cast/plugins/`. Turn any plugin off with its button, or remove one you added. The `?` button opens [docs/plugins.md](docs/plugins.md). To turn one off in `config.yaml`: `plugins: {calculator: {enabled: false}}`; that wins over the button.
- A calculator is built in. Type `2+2`, `sqrt(16)*3`, `20% of 50` or `100 + 10%` and the answer shows above the results. The selected answer also shows in large type on the right, and copied calculations stay in a History list (last 20, in `~/.local/share/x-cast/calculator-history.json`). Enter copies it. For degrees, set `plugins: {calculator: {angle_unit: degrees}}` in `config.yaml`.
- Script Commands (Raycast format) work out of the box from `~/.config/x-cast/script-commands`.
- `x-cast settings` opens the settings window (also the "x-cast Settings" command). A value set in `config.yaml` wins and locks its row.
- Tab moves into argument pills. Ctrl+P opens the type filter. Ctrl+T opens the toast's actions.
- `navigation_bindings: vim-motions` gives Ctrl+J/K/H/L. The action panel then moves to Ctrl+Shift+K.
- Hotkeys: list `hotkeys: {"<commandId>": "$mod+Shift+f"}` in `config.yaml`, then run `x-cast setup hotkeys`. It writes `~/.config/x-cast/i3-hotkeys.conf`, includes it from your i3 config and reloads i3.
- Links: `x-cast setup links` registers `x-cast://run/<id>`, `x-cast://settings`, `x-cast://search?q=...` and `.rayconfig` files (`x-cast open <link>`). `raycast://extensions/<owner>/<ext>/<command>?arguments=...` and `raycast://script-commands/<command>` run the local command whose title has the same slug (`Say Hello` is `say-hello`), with the arguments given by name (`argument1`..`argument3`) or as an array. If nothing matches, or a required argument is missing, the launcher opens with the name as the query. Other `raycast://` links (built-ins like `confetti`) are refused, because x-cast has no Raycast extension runtime.
- `x-cast import file.rayconfig` imports the general settings from a Raycast export. Encrypted exports are refused; export again without a password. Quicklinks, snippets, notes and the rest are reported as not imported.
- With `from_alacritty`, the card outline uses the Alacritty cursor color.
