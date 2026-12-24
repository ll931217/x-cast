# Launcher features and limits

The launcher and plugin SDK are written in Blood. Blood’s native `pkg/ui`
renders the X11 or Wayland panel through Vulkan. Blood decodes raster and
vector icons locally. Missing or rejected artwork uses a category icon.
The table describes current features and limitations.

| Area | Available | Remaining gaps |
| --- | --- | --- |
| [Quicklinks](quicklinks.md) | HTTP(S) templates, required arguments, defaults, copy and open | Graphical editor, import and export, browser selection |
| [Emoji and i3](productivity.md) | Local emoji search and copy, window and workspace focus | Emoji recents, preferred skin tone, continuous i3 event updates |
| [Plugins](plugins.md) | Native Blood SDK, local installation, [GitHub installation](plugins.md#install-from-github) for simple Raycast and Vicinae commands, actions, prompts and Script Commands | Dynamic extensions need a manual port. No Python plugin loader or Node extension runtime |
| [Files](file-search.md) | Opt-in name and path search, open, reveal and copy path | Content search, previews, persistent index and automatic rescanning |
| [Clipboard](clipboard.md) | Blood UI text transfers, Wayland background fallback, opt-in X11 history via XCB XFixes, exclusions, retention and optional plaintext storage | Images, source-app filters, encrypted history and automatic paste |
| [Snippets](snippets.md) | Named templates, text arguments and clipboard, date, time and UUID placeholders | Automatic expansion, nested templates and graphical editing |
| [Wayland](wayland.md) | Native Blood window and compositor shortcuts | Placement and activation depend on the compositor. X11 clipboard features require XWayland |

See the [setup guide](../README.md) for build commands and configuration.
Use `bin/x-cast reload` after editing YAML or changing indexed files.
