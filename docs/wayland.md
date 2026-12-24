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

## Desktop limits

- The i3 window provider skips discovery when `XDG_SESSION_TYPE=wayland`.
  Configure shortcuts in your compositor instead of running `setup i3` or
  `setup hotkeys`.
- Blood UI handles focused clipboard actions. Install `wl-clipboard` for
  background copies and reads when the panel lacks focus. Automatic
  [clipboard history](clipboard.md) watches X11 selections only.
- Check focus, remapping and cross-application paste in the target session.
  A successful ping only verifies communication with the host.
