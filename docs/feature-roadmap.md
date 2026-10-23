# Vicinae feature-gap roadmap

User-selected order (2026-10-23): **3 → 5 → 1 → 2 → 4** from the original proposal.

| Order | Implemented increment | Remaining scope |
|---|---|---|
| 3: Productivity | [Quicklinks](quicklinks.md), [emoji and i3 window/workspace switching](productivity.md) | Quicklink GUI CRUD/import/export; emoji recents/skin-tone preference |
| 5: Extensions | [React/TSX native views](extensions.md), [safe catalog bundle installer](install-extensions.md), real Number Converter tests | Most Vicinae SDK APIs/catalog entries; no full compatibility claim |
| 1: Files | [Opt-in bounded background filename/path index](file-search.md), open/reveal/copy | Content search, persistent index, previews |
| 2: Clipboard | [Opt-in text capture](clipboard.md), retention/exclusions, confirmed delete/clear, optional private-mode plaintext file | Images, source-app exclusions, automatic paste, encryption |
| 4: Snippets | [Search/copy and basic placeholders](snippets.md) | Automatic expansion, full placeholder language, GUI CRUD/import/export |

The optional Node dependency was approved as part of implementing all five areas.
The base Qt/Python launcher still runs without it. Catalog API/platform blockers
are tracked in [vicinae-compatibility.md](vicinae-compatibility.md); installation
and static analysis alone are not runtime proof.

Additional request: [native Wayland toplevel support](wayland.md), tested with an
isolated headless Weston compositor. Layer-shell and guaranteed focus/placement
are not implemented. Clipboard operations now use Qt instead of X11 tools.

Keep increments small, verify and commit each independently, and preserve existing
uncommitted theme/settings work. Do not replace the Qt/Python host merely to match
another project's implementation. No telemetry or AI features.
