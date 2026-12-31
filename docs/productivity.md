# Emoji and desktop switching

Both providers are built into x-cast and enabled by default. In
`~/.config/x-cast/config.yaml`, set either `enabled` value to `false` to
disable that provider. Run `bin/x-cast reload` from the checkout after editing.

```yaml
plugins:
  emoji-picker:
    enabled: true
  i3-windows:
    enabled: true
```

## Emoji

Search for `rocket`, `thumbsup`, `:rainbow_flag:` or another name or alias.
Use Ctrl+P and choose **Emoji** to narrow the results. Press Enter to copy
the complete Unicode sequence to the [clipboard](clipboard.md), then paste
in the destination app.

The launcher loads the first usable local dataset in this order.

1. `/usr/share/unicode/emoji/emoji-test.txt`
2. `/usr/share/unicode/emoji-test.txt`
3. `/usr/share/rofi-emoji/all_emojis.txt`

If none is available, a smaller built-in list supplies common emoji. The
installed data determines the available sequences and names. Fonts determine
how they display. Run `bin/x-cast reload` after changing the data. There is
no separate recents list or preferred skin tone setting.

## Windows and workspaces

Use an X11 i3 session with `i3-msg` on `PATH` and an accessible i3 socket,
or a [Hyprland session](wayland.md#hyprland) with `hyprctl`. Both use the
same provider settings. Other Wayland sessions skip i3 discovery.

Search by window title, application class or workspace name. Type
`@firefox` to limit the search to windows. Ctrl+P offers
**Window** and **Workspace** when those results exist. Press Enter to switch.
The launcher includes floating and tiled windows and skips its own windows.

Opening the launcher refreshes the desktop snapshot and
[Script Commands](plugins.md#script-commands). There is no continuous i3
event subscription. If a target disappears, reopen the launcher to refresh
the list. Failed discovery can leave the list empty.

Before switching, x-cast requests a fresh snapshot and checks that the chosen
target still matches. Each `i3-msg` or `hyprctl` invocation has a two-second timeout.
Workspace switching suppresses i3's automatic back-and-forth behavior. A
workspace that vanishes between validation and the switch can still be
recreated by i3.

Applications show their matching window count. Ctrl+O lists the titles
and workspaces. Use Ctrl+K to focus a particular window, or choose
**New Window** if the desktop entry advertises a `new-window` action.
For an individual window result, Ctrl+K → **Move Here** moves it to the
current workspace.

By default Enter launches the application. Search Settings for **Running
applications** to prefer focusing an existing window. The launcher uses
the compositor’s focus order and falls back to launching if no window matches.
To manage that preference in YAML, set `plugins.i3-windows.focus_running`
to `true` or `false` and reload.
