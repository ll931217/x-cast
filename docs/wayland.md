# Native Wayland

x-cast's PySide6 host runs on X11 and native Wayland. On Wayland it uses an
ordinary `xdg-shell` toplevel with app ID **`x-cast`**, a transparent background,
and the existing painted launcher card. It does **not** implement layer-shell.
X11 positioning, shaping and i3 focused-output lookup remain X11-only.

## Run

From a terminal inside your Wayland session, in the repository:

```sh
QT_QPA_PLATFORM=wayland bin/x-cast host
```

Keep the host running; in another terminal use `bin/x-cast toggle` (or `show`
and `hide`). Bind the absolute path to `bin/x-cast toggle` in your compositor.
Start the host once through session autostart, not once per keypress. The host
must inherit that session's `WAYLAND_DISPLAY` and `XDG_RUNTIME_DIR`.
`QT_QPA_PLATFORM=xcb` explicitly chooses X11/XWayland instead.

The Qt installation must include its Wayland platform plugin and its shared
library dependencies. Check the actual virtual environment, not system Qt:

```sh
.venv/bin/python -c 'from PySide6.QtCore import QLibraryInfo; from pathlib import Path; print(*Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.PluginsPath)).glob("platforms/*wayland*.so"), sep="\n")'
```

If plugin loading fails, launch with `QT_DEBUG_PLUGINS=1` to see missing shared
libraries. Do not point PySide6 at plugins from a different system Qt build.

## Compositor setup

Replace `/absolute/path/x-cast` below with your checkout path. These examples
do not edit your configuration automatically. Rules matching app ID/class can
also match x-cast's settings window, so adjust them if you want different rules
for settings. Compositor rules, unlike client coordinates, can control output,
floating placement and focus.

### Sway

In your Sway config:

```text
for_window [app_id="^x-cast$"] floating enable, border none, move position center
bindsym $mod+d exec /absolute/path/x-cast/bin/x-cast toggle
```

Reload your config. Verify app ID and native `xdg_shell` using
`swaymsg -t get_tree`. Optionally add an explicit output rule for your hardware;
the client itself cannot implement "screen under pointer" on Wayland.
Avoid a `no_focus` rule for x-cast. If focus is denied, select it through Sway's
normal focus commands; a socket-triggered show is not an activation token.

### Hyprland

Current Hyprland (0.55+) uses Lua; old `windowrulev2` snippets are not current
configuration syntax. In your Lua configuration:

```lua
hl.window_rule({
    name = "x-cast-launcher",
    match = { class = "^x-cast$" },
    float = true,
    center = true,
    border_size = 0,
    decorate = false,
})
hl.bind("SUPER + D", hl.dsp.exec_cmd("/absolute/path/x-cast/bin/x-cast toggle"))
```

Check `hyprctl clients` for class `x-cast` and native Wayland (not XWayland).
Use **window** rules, not layer rules: this host has no layer namespace.
Do not add `stay_focused = true` by default: it prevents the normal
click-away/focus-loss dismissal. Consult your installed version's documentation
if using Hyprland 0.54 or older, or an Omarchy wrapper around Hyprland's API.

### GNOME / KDE Plasma

Add a custom keyboard shortcut executing the absolute `bin/x-cast toggle` path
through GNOME Settings → Keyboard → Custom Shortcuts, or Plasma System Settings
→ Keyboard → Shortcuts (labels vary by version). Configure session autostart
for the host separately. No X11 `xdotool`, i3 configuration, or global keyboard
grab is needed.

GNOME owns placement and focus; there is no standard client API to force center,
always-on-top, or focus on every socket-triggered show. Use normal shell window
selection if focus-stealing protection intervenes. A shell extension would be
needed for tighter integration; none is installed by x-cast.

Plasma can additionally apply KWin Window Rules: detect the native x-cast window
and configure placement, output and Keep Above as desired. Verify the detected
application identity rather than copying X11 WM_CLASS rules blindly. Rules are
user policy, not guarantees supplied by this host.

## Limits

- No layer-shell, exclusive keyboard focus, input grab, blur integration, or
  guaranteed above-fullscreen stacking.
- No global coordinates, pointer-output lookup, or focused-output API for
  ordinary Wayland clients. Presentation-mode screen rectangles fall back to
  Qt's primary screen, but the host does not attempt absolute placement.
- Show/hide works; activation remains compositor-owned. The IPC protocol does
  not forward `xdg-activation` tokens, so focus cannot be guaranteed on remap.
- Transparent padding is part of the small rectangular toplevel, not a
  fullscreen click catcher. It is not guaranteed to pass clicks through.
- Clipboard access depends on compositor/seat focus policy. The smoke test's
  same-process Qt text roundtrip is not a test of clipboard history capture,
  persistence after exit, cross-application transfer, or automatic paste.
- This launcher fallback does not port the i3 window provider or hotkey setup
  to other compositors. Configure compositor shortcuts manually as above.

## Verification

```sh
.venv/bin/python -m unittest discover -s tests -p test_wayland.py -v
```

Deterministic policy tests cover Wayland screen fallback/no i3 calls/no masks
and the unchanged X11 screen/mask path. The integration test starts a private
headless Weston (`--renderer=pixman --fake-seat`, tested on Weston 15.0.1),
loads the real host with `QT_QPA_PLATFORM=wayland` and software Qt Quick,
asserts native platform/app ID, rendered frames plus a nonempty window capture,
show/hide/remap, and a Qt clipboard roundtrip. It uses isolated XDG directories
under `/tmp/opencode`, with bounded startup/host/shutdown timeouts and exact
owned-process cleanup. The live desktop is never contacted. It skips only when
Weston or the Qt Wayland plugin is missing; startup/runtime failures fail.
Set `X_CAST_WAYLAND_SCREENSHOT` to an absolute PNG path to retain the capture.
Headless Weston does not prove GNOME/KWin/Hyprland focus policy or hardware GPU
rendering, which need separate session testing.

Configuration references checked 2026-10-23:
[Sway manual](https://man.archlinux.org/man/sway.5.en),
[Hyprland window rules](https://wiki.hypr.land/Configuring/Basics/Window-Rules/),
[Hyprland bindings](https://wiki.hypr.land/Configuring/Basics/Binds/).
