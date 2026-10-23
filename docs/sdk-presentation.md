# SDK presentation adapter

`extensions/sdk-presentation.mjs` is independent synchronous ESM, using only Node built-ins.
It neither executes extensions nor performs GUI, network, font-installation or system-action I/O.

## Stable runtime interface

```js
import { Icon, Color, Image, configurePresentation, resolveIcon } from "./sdk-presentation.mjs";

configurePresentation({ assetsPath: "/extension/assets", cacheDir: "/private/runtime/cache" });
const { icon, glyph } = resolveIcon({
  source: Icon.Star,
  tintColor: Color.Yellow,
  mask: Image.Mask.Circle,
});
// icon: absolute SVG filename; glyph: absent for tinted or masked descriptors.
```

- `resolveIcon(input)` returns **`{ icon: absoluteFilePath, glyph?: string }`**, never a URL or empty sentinel.
  Callers should catch errors and report presentation degradation. Missing/absent icons should be handled
  before calling this function. Use `icon` for native image rows, accessories and previews.
- `glyph`, when present, is a single Nerd Font-compatible string for text-only native action panels.
  Currently supplied for Star, CopyClipboard, Folder, Terminal and Trash. No fonts are bundled or required
  for the file-based SVG path; do not stringify the entire result into a text label.
- `Icon` is a frozen finite object of 983 public SDK identifiers. Its values deliberately equal their
  property names (`Icon.Star === "Star"`): they are adapter tokens, not vendor filenames/kebab-case strings.
  Unknown names throw. Unknown properties are `undefined`, not permissive proxies. `Icon.Copy` is not a
  public name; use `Icon.CopyClipboard`.
- `Color` is a frozen palette of real hex strings: Blue, Green, Magenta, Orange, Purple, Red, Yellow,
  PrimaryText and SecondaryText. These are x-cast's fixed dark-surface palette, not proprietary palette values.
- `Image.Mask.Circle` (`"circle"`) and `Image.Mask.RoundedRectangle` (`"roundedRectangle"`) apply actual SVG
  clip paths. Descriptors accept only `source`, `tintColor`, and `mask`. Nullish optional fields mean omitted.
- `configurePresentation` accepts either/both absolute paths and retains other settings. Configure once per
  isolated command worker; it is module-global, not a multi-tenant context. Default assets are the cwd;
  default cache is the OS temporary directory under `x-cast-<uid>/sdk-presentation-v1`.

## Original artwork and public-name provenance

The catalog is the union of public npm declaration identifiers from `@vicinae/api@0.29.2`
(`dist/api/icon.d.ts`) and `@raycast/api@2.9.0` (`Icon` enum), inspected on 2026-10-24.
Only names were used; no implementation, icons, fonts or vendor artwork were copied.
The pinned source `/tmp/opencode/vicinae-audit-20261023-ll931217/extensions` contained 204 distinct
`Icon.*` references; every one is a known enum name in this module, including legacy Raycast names.
Their presence is presentation coverage, not evidence that those extensions otherwise work.

Original line drawings cover Star/StarDisabled/Stars, Emoji, CopyClipboard/Clipboard/Duplicate,
Check/Checkmark/CheckCircle, XMarkCircle, Plus/Minus, Circle/CircleFilled, Trash, Folder,
BlankDocument/Document, Terminal, Clock, Eye/EyeDisabled, Lock/LockDisabled, Person, MagnifyingGlass,
Play/Pause/Stop, Warning, Globe/Globe01, AppWindow/Window, ArrowClockwise, ArrowRight,
Download/Upload, Pencil and Cog/Gear. Disabled variants of drawn icons get an actual slash.

**Other known names intentionally render a letter tile**, not a pretend matching icon: up to three
capital initials derived from camel-case words, using the system sans-serif font. For example Python is
`P`, ArrowLeft is `AL`. The SVG title preserves the entire identifier. Every name has a distinct cached
asset even when initials coincide. Brand/logo identifiers also use these original tiles, never vendor logos.

## Asset policy, bounds and explicit limitations

- Plain relative strings resolve inside `assetsPath`; `..` segments and symlinks escaping its real path
  are rejected. Symlinks contained within assets are allowed. Existing absolute paths are allowed outside
  assets; extensions already run trusted with user privileges. Absolute assets do not require assetsPath
  to exist. This is path hygiene, **not a security sandbox**.
- Local SVG, PNG, JPEG, GIF and WebP files must be regular files no larger than 2 MiB. Unmodified local
  assets return their canonical absolute path, without copying/sanitizing their contents. Renderers must
  treat extension-supplied SVGs as trusted extension assets, not as sanitized hostile uploads.
- Named icons accept `#RGB`, `#RRGGBB` or `#RRGGBBAA` tint values. XML text/attributes are escaped;
  CSS expressions, color names, dynamic color objects and attribute injection are rejected.
- Named masks work with/without tints. Local raster masks embed bounded, signature-checked base64 data
  in self-contained clipped SVGs. Raster bytes are not fully decoded/validated by this module.
  Local asset tinting and local SVG masking throw explicitly (no insecure SVG rewriting).
- HTTP(S), data/file URIs, URL objects, themed source objects, fileIcon descriptors, fallback fields,
  additional descriptor fields and unknown masks throw explicitly. No image is fetched implicitly.
- Generated output is at most 4 MiB per SVG and 2,048 entries per cache namespace. Cache filenames are
  content hashes, directory mode is 0700, and new files are 0600. Cache symlinks/tampering are rejected;
  writes use exclusive creation. Cache exhaustion throws; there is no hidden eviction. Hosts may remove
  their own worker cache after stopping the worker. Already-cached icons remain usable at the limit.

## Verification

```sh
node --test tests/sdk-presentation.test.mjs
node --check extensions/sdk-presentation.mjs
node --check tests/sdk-presentation.test.mjs
```

Tests use temporary directories, cover all 983 names with distinct assets, common original drawings,
hex tints, masks, XML escaping, path/symlink rules, bounds, invalid descriptors and cache tampering.
No configured JS type-checker exists; syntax checking is not type checking. This adapter has no GUI;
runtime/native-host rendering verification belongs to its integration layer.
