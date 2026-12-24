# Working on x-cast

Read [README.md](README.md), [the feature summary](docs/feature-roadmap.md)
and [the verification guide](.agents/skills/verify-changes/SKILL.md).
[SPEC.md](SPEC.md) and the reference directory preserve the original
clean-room research and historical proposals. Section 2.0 records the
current architecture.

## Ground rules

- Keep all launcher, SDK and test sources in Blood. Build with the version
  pinned in `workspace.blood`. Use `make deps` to fetch the pinned Blood
  packages and wgpu-native locally. Treat `pkg/` as generated dependencies.
  Run `make check lint test build` and `make integration` for desktop changes.
- Never copy or redistribute application assets or code from Raycast.app.
  Never call Raycast servers. Keep telemetry and AI features out of the launcher.
- Preserve the search algorithm documented in [the backend reference](reference/02-backend.md).
  Check ranking, history, aliases and disabled commands when changing search.
- Keep clipboard capture opt-in. Treat settings, arguments, clipboard contents,
  plugin data and search terms as private.
- Use isolated XDG directories and a private display for desktop tests.
  Avoid sending test keys to a live desktop.

## Source map

The CLI starts in `src/cli.blood`. The resident host connects the socket
and Blood UI event loop in `src/runtime.blood`. The native X11/Wayland panel
lives in `src/window.blood`. Blood decodes icons in `src/icon_decode.blood`
and extends the pinned SVG renderer in `extensions/svg/`. Clipboard actions
use Blood UI in `src/selection.blood` and `wl-clipboard` for background
Wayland requests. Opt-in history uses XCB XFixes. Search and action routing live
in `src/host.blood` and keyboard interaction in `src/interaction.blood`.
Built-ins live in the catalog modules. Persistence lives in the store modules.

See [the plugin guide](docs/plugins.md) for the SDK, compiled example and
Script Commands. The [integration package](integration/src/main.blood) runs
an isolated launcher and exercises the installed example.
