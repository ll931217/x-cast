# Vicinae feature-gap roadmap

User-selected order (2026-10-23): **3 → 5 → 1 → 2 → 4** from the original proposal.

1. **Productivity tools:** quicklinks, emoji picker, i3 window/workspace switching.
   - Initial quicklink provider: implemented; see [quicklinks.md](quicklinks.md).
   - Quicklink editing/import/export, emoji picker and i3 switching: pending.
2. **Extension compatibility:** design and implement a local React/TypeScript runtime.
   Requires a design checkpoint and permission before introducing Node or dependencies.
   Preserve clean-room rules; no Raycast server calls or universal compatibility claims.
3. **File search:** configurable roots, background indexing, open/reveal/copy actions.
4. **Clipboard history:** opt-in collection, retention, exclusions, deletion controls.
5. **Snippets:** search/copy first; automatic expansion as a separate increment.

Keep increments small, verify and commit each independently, and preserve existing
uncommitted theme/settings work. Do not replace the Qt/Python host merely to match
another project's implementation. No telemetry or AI features.
