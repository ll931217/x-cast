# Wayland

The launcher opens a native Blood UI floating panel. Blood uses layer-shell
when the compositor advertises it and an XDG toplevel otherwise. The
compositor controls placement, stacking and keyboard focus.

## Start the host

From the checkout in a Wayland terminal, build x-cast and start the host.
Blood UI needs a working Vulkan driver. The build downloads the pinned
Blood packages and `wgpu-native` into the checkout on first use.

```sh
make build
bin/x-cast host
```

Blood tries `WAYLAND_DISPLAY` first and falls back to X11 if `DISPLAY` is
set and the Wayland window cannot open. The host chooses the backend at
startup. To switch, stop the existing host with `bin/x-cast quit` and start
it again from the desired session. To test XWayland explicitly, run
`env -u WAYLAND_DISPLAY bin/x-cast host` with a working `DISPLAY`.

Keep the foreground host running. Open another terminal in the same session
with the same `XDG_RUNTIME_DIR` and try the following commands.

```sh
bin/x-cast show
bin/x-cast hide
bin/x-cast toggle
```

## Bind a shortcut

Configure your desktop to execute `/absolute/path/to/x-cast/bin/x-cast toggle`.
Replace the path with the location of your checkout. On Sway, for example,
add the following line to your compositor config and reload it.

```text
bindsym $mod+d exec /absolute/path/to/x-cast/bin/x-cast toggle
```

Blood derives the layer namespace or toplevel app ID from the opening title,
`x-cast`. Check which surface your compositor created before adding rules.
Ordinary window rules may have no effect on a layer surface.

## Hyprland

When both `HYPRLAND_INSTANCE_SIGNATURE` and `WAYLAND_DISPLAY` are present,
x-cast discovers mapped windows and numbered workspaces with `hyprctl -j`.
It uses Hyprland's Lua dispatchers for focus and **Move Here**. Select
`@firefox` to search windows or `#3` to find workspace 3. Each action looks
up the live target again before dispatch. The launcher ignores hidden
windows, its own panels and special workspace entries. Existing
`plugins.i3-windows` settings apply to both backends.

The layer requests overlay placement and exclusive keyboard input while
mapped, so typing works immediately after opening it from a shortcut.
Use compositor bindings for `x-cast toggle` and `x-cast power`. The i3
setup commands still manage only i3.

The Atria Wayland session keeps its tools in `~/.local/lib/atria-wayland/bin`.
The launcher prefers the session's `atria` executable and sends confirmed
power actions to the session's `atria-wayland-action` helper. That helper
owns lock readiness and suspension. If unavailable or unsuccessful, x-cast
shows an error and never falls back to i3lock or an unguarded suspend.

## Clipboard

Blood UI handles focused clipboard actions. Install `wl-clipboard` for
background copies and reads when the panel lacks focus. Optional
[clipboard history](clipboard.md) uses the compositor's
`ext-data-control-v1` protocol. Install `wayland-scanner` and
`wayland-protocols` containing `staging/ext-data-control/ext-data-control-v1.xml`
before building to enable that monitor. Other builds still support explicit
copy and paste.

## Verify in a disposable session

After `make bundle`, run the following inside a fresh headless Hyprland
with one output named `TEST`, no clients, no `DISPLAY` and a shared
throwaway `HOME` and `XDG_RUNTIME_DIR` made with `mktemp -d` in `/tmp`.
It requires wtype, jq, Alacritty and wl-clipboard. The script installs
mock power handlers in that temporary home and rejects normal sessions.

```sh
XCAST_TEST_BUNDLE="$PWD/.blood/native/bundle" bash integration/verify-hyprland.sh
```

For a manual check in a disposable session, follow these steps.

- Start the host, open the launcher from a shortcut, type a query without
  clicking and dismiss it with Esc.
- Start a terminal on a second workspace. Search for its title, focus it,
  then return to the original workspace and use **Move Here**.
- With opt-in history enabled, copy ordinary text and find it with `clip`.
  A synthetic `wl-copy --sensitive --paste-once` offer should remain
  available for one paste and stay out of history.
- Set Atria's private profile, copy synthetic text, and leave private mode.
  Only new copies made after resuming should appear.
