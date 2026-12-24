# Wayland

The launcher uses a GTK 3 top-level window. The compositor controls focus,
placement, output selection and stacking. A shortcut that shows the window
may still leave focus on the previous application.

## Start the host

From a terminal inside the Wayland session, build x-cast and start the host
with GTK's Wayland backend. Use a GTK 3 installation with Wayland support.

```sh
blood build
GDK_BACKEND=wayland bin/x-cast host
```

If a host is already running, restart it to change backends. Setting
`GDK_BACKEND` on a client that talks to the existing host leaves the host's
backend unchanged. Keep the foreground host running and use another terminal
in the same session to try

```sh
bin/x-cast show
bin/x-cast hide
bin/x-cast toggle
```

The host needs the session's `WAYLAND_DISPLAY` and `XDG_RUNTIME_DIR`.
Clients must share the host's runtime directory. For an XWayland session
with `DISPLAY` set, `GDK_BACKEND=x11` selects GTK's X11 backend.

## Bind a shortcut

Configure your desktop to execute `/absolute/path/to/x-cast/bin/x-cast toggle`.
Replace the path with the location of your checkout. On Sway, for example,
add the following line to your compositor config and reload it.

```text
bindsym $mod+d exec /absolute/path/to/x-cast/bin/x-cast toggle
```

For floating or centering rules, inspect the window identity in your compositor.
Use ordinary window rules. The launcher has no layer-shell surface. If the
window appears behind another application, check the compositor's focus and
stacking policies.

## Desktop limits

- The i3 window provider skips discovery when `XDG_SESSION_TYPE=wayland`.
  Configure shortcuts in your compositor instead of running `setup i3` or
  `setup hotkeys`.
- GTK provides regular clipboard copy. Wayland may restrict clipboard access
  while the launcher lacks focus. The `{clipboard}` snippet placeholder uses
  the X11 utility `xclip` and depends on XWayland clipboard sharing.
- Check focus, remapping and cross-application paste in the target session.
  A successful ping only verifies communication with the host.
