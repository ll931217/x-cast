"""Qt-free theme settings, palettes and lossless-key YAML persistence."""

import copy
import hashlib
import json
import math
import os
import re
import stat
import sys
import tempfile
import tomllib
from pathlib import Path

import yaml

COLOR_KEYS = {
    "background": "background",
    "text": "text",
    "selectedText": "selected_text",
    "selectedBackground": "selected_background",
    "border": "border",
    "error": "error",
}
FONT_KEYS = {
    "family": "family",
    "iconFamily": "icon_family",
    "caption": "caption",
    "bodySmall": "body_small",
    "body": "body",
    "title": "title",
    "heading": "heading",
}
THEME_KEYS = {
    "colors": "colors",
    "font": "font",
    "cornerRadius": "corner_radius",
    "gap": "gap",
    "fromAlacritty": "from_alacritty",
}
HEX = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
PALETTES = [
    ("tokyo-night", "Tokyo Night", "#1a1b26 #c0caf5 #7aa2f7 #2a2e45 #3b4261 #e06c75"),
    ("gruvbox", "Gruvbox", "#282828 #ebdbb2 #fabd2f #3c3836 #504945 #fb4934"),
    ("rose-pine", "Rosé Pine", "#191724 #e0def4 #c4a7e7 #26233a #403d52 #eb6f92"),
    (
        "flexoki-light",
        "Flexoki Light",
        "#fffcf0 #100f0f #205ea6 #e6e4d9 #cecdc3 #af3029",
    ),
    ("everforest", "Everforest", "#2d353b #d3c6aa #a7c080 #3d484d #475258 #e67e80"),
    ("github-dark", "GitHub Dark", "#0d1117 #e6edf3 #58a6ff #1f2937 #30363d #f85149"),
]
PRESETS = [
    {"id": id_, "title": title, "colors": dict(zip(COLOR_KEYS, colors.split()))}
    for id_, title, colors in PALETTES
]
DEFAULTS = {
    "colors": PRESETS[0]["colors"],
    "font": {
        "family": "Sans",
        "iconFamily": "JetBrainsMono Nerd Font",
        "caption": 12,
        "bodySmall": 13,
        "body": 14,
        "title": 16,
        "heading": 20,
    },
    "cornerRadius": 8,
    "gap": 10,
    "fromAlacritty": "",
}


def to_public(raw):
    """Convert ONLY schema keys; extension mappings and their keys stay untouched."""
    result = dict(raw)
    for public, disk in THEME_KEYS.items():
        if disk in raw:
            result.pop(disk, None)
            value = raw[disk]
            keys = (
                COLOR_KEYS
                if public == "colors"
                else FONT_KEYS
                if public == "font"
                else {}
            )
            if keys and isinstance(value, dict):
                value = dict(value)
                for camel, snake in keys.items():
                    if snake in raw[disk]:
                        value.pop(snake, None)
                        value[camel] = raw[disk][snake]
            result[public] = value
    return result


def revision(target, content):
    # A draft belongs to the resolved destination even when two files match.
    return hashlib.sha256(os.fsencode(target) + b"\0" + content).hexdigest()


class _ThemeLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        seen = set()
        for key_node, _ in node.value:
            if key_node.tag == "tag:yaml.org,2002:merge":
                continue  # YAML merge overrides are intentional, unlike duplicate literal keys.
            key = self.construct_object(key_node, deep=deep)
            try:
                if key in seen:
                    raise ValueError(f"theme.yaml contains duplicate key: {key}")
                seen.add(key)
            except TypeError as e:
                raise ValueError("theme.yaml contains an unhashable mapping key") from e
        return super().construct_mapping(node, deep=deep)


def read_theme(path):
    target = path.resolve()
    try:
        content = target.read_bytes()
    except FileNotFoundError:
        content = b""
    try:
        raw = yaml.load(content.decode("utf-8"), Loader=_ThemeLoader)
    except (UnicodeError, yaml.YAMLError) as e:
        raise ValueError(f"theme.yaml is not valid UTF-8 YAML: {e}") from e
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise TypeError("theme.yaml must contain a mapping")
    for key in ("colors", "font"):
        if key in raw and not isinstance(raw[key], dict):
            raise ValueError(f"theme.yaml {key} must be a mapping")
    return raw, revision(target, content)


def valid_value(key, value):
    if key in COLOR_KEYS:
        return isinstance(value, str) and HEX.fullmatch(value) is not None
    if key in ("family", "iconFamily"):
        return isinstance(value, str) and bool(value.strip())
    if key == "fromAlacritty":
        return isinstance(value, str) and "\x00" not in value and "://" not in value
    maximum = 32 if key == "cornerRadius" else 64 if key == "gap" else 48
    minimum = 0 if key in ("cornerRadius", "gap") else 8
    return type(value) is int and minimum <= value <= maximum


def current_value(key, value):
    """Read existing values like Style.qml, without imposing new-edit bounds."""
    if key in ("family", "iconFamily"):
        return isinstance(value, str) and bool(value)
    if key in (
        "caption",
        "bodySmall",
        "body",
        "title",
        "heading",
        "cornerRadius",
        "gap",
    ):
        if type(value) not in (int, float):
            return False
        try:
            finite = math.isfinite(value)
        except OverflowError:
            return False
        return finite and (value >= 0 if key in ("cornerRadius", "gap") else value > 0)
    return valid_value(key, value)


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate request key: {key}")
        result[key] = value
    return result


def _keys(value, allowed, label):
    if not isinstance(value, dict):
        raise TypeError(f"{label} must be an object")
    unknown = value.keys() - allowed
    if unknown:
        raise ValueError(f"Unknown {label} key: {min(unknown)}")


def parse_request(request_json):
    if not isinstance(request_json, str):
        raise TypeError("Request must be a JSON string")
    request = json.loads(request_json, object_pairs_hook=_object)
    _keys(request, {"revision", "preset", "patch"}, "request")
    if not isinstance(request.get("revision"), str) or not re.fullmatch(
        r"[0-9a-f]{64}", request["revision"]
    ):
        raise ValueError(
            "revision must be the token returned by getThemeSettings; refresh settings"
        )
    if "preset" in request and (
        not isinstance(request["preset"], str)
        or request["preset"] not in {p["id"] for p in PRESETS}
    ):
        raise ValueError("Unknown theme preset")
    patch = request.get("patch", {})
    _keys(patch, THEME_KEYS.keys(), "patch")
    for key, value in patch.items():
        if key in ("colors", "font"):
            _keys(value, (COLOR_KEYS if key == "colors" else FONT_KEYS).keys(), key)
            for field, item in value.items():
                if not valid_value(field, item):
                    raise ValueError(f"Invalid {key}.{field} value")
        elif not valid_value(key, value):
            raise ValueError(f"Invalid {key} value")
    return request


def alacritty_path(theme):
    value = theme.get("fromAlacritty")
    if not isinstance(value, str) or not value or "\x00" in value:
        return None
    try:
        return Path(value).expanduser()
    except RuntimeError:
        return None


MAX_ALACRITTY_BYTES = 1024 * 1024


def _read_alacritty(path):
    # Opening a FIFO can block before we get a chance to inspect the descriptor.
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOCTTY)
    with os.fdopen(fd, "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError("expected a regular file")
        data = stream.read(MAX_ALACRITTY_BYTES + 1)
    if len(data) > MAX_ALACRITTY_BYTES:
        raise ValueError("file exceeds 1 MiB")
    return tomllib.loads(data.decode("utf-8"))


def alacritty_colors(path, strict=False):
    """Read local TOML only; cursor is the accent, selection the highlight."""
    try:
        toml = _read_alacritty(path).get("colors", {})
    except (OSError, UnicodeError, ValueError) as e:
        if strict:
            raise ValueError(f"Cannot read local Alacritty TOML {path}: {e}") from e
        print(f"x-cast: cannot use Alacritty theme {path}: {e}", file=sys.stderr)
        return {}

    def pick(*keys):
        node = toml
        for key in keys:
            node = node.get(key, {}) if isinstance(node, dict) else {}
        return node if isinstance(node, str) and HEX.fullmatch(node) else None

    derived = {
        "background": pick("primary", "background"),
        "text": pick("primary", "foreground"),
        "selectedText": pick("cursor", "cursor") or pick("normal", "blue"),
        "selectedBackground": pick("selection", "background"),
        "border": pick("cursor", "cursor") or pick("normal", "black"),
        "error": pick("normal", "red"),
    }
    colors = {k: v for k, v in derived.items() if v}
    if strict and not colors:
        raise ValueError(
            "Alacritty TOML must contain usable colors (for example colors.primary.background)"
        )
    return colors


def resolve_theme(theme):
    """Resolve imports, ignoring malformed nested colors during live reload."""
    path = alacritty_path(theme)
    if path is None:
        return theme
    colors = alacritty_colors(path)
    explicit = theme.get("colors")
    if isinstance(explicit, dict):
        colors.update(explicit)
    return {**theme, "colors": colors}


def _canonical_keys(mapping, keys):
    """Normalize recognized aliases only; an existing snake-case key always wins."""
    result = dict(mapping)
    for camel, snake in keys.items():
        if camel != snake and camel in result:
            value = result.pop(camel)
            if snake not in result:
                result[snake] = value
    return result


def apply_request(raw, request):
    result = _canonical_keys(copy.deepcopy(raw), THEME_KEYS)
    for section, keys in (("colors", COLOR_KEYS), ("font", FONT_KEYS)):
        if isinstance(result.get(section), dict):
            # Copy the section so YAML aliases in unknown mappings stay unchanged.
            result[section] = _canonical_keys(result[section], keys)
    if "preset" in request:
        palette = next(p["colors"] for p in PRESETS if p["id"] == request["preset"])
        result["colors"] = {
            **result.get("colors", {}),
            **{COLOR_KEYS[k]: v for k, v in palette.items()},
        }
        result.pop("from_alacritty", None)
    patch = request.get("patch", {})
    if "fromAlacritty" in patch:
        source = patch["fromAlacritty"]
        old_source = result.get("from_alacritty", "")
        if source and source != old_source:
            path = alacritty_path({"fromAlacritty": source})
            if path is None:
                raise ValueError(f"Cannot expand local Alacritty path: {source}")
            alacritty_colors(path, strict=True)
            result["colors"] = {
                k: v
                for k, v in result.get("colors", {}).items()
                if k not in COLOR_KEYS.values()
            }
        elif not source and old_source:
            current = settings(result, "", resolve_theme)["values"]["colors"]
            result["colors"] = {
                **result.get("colors", {}),
                **{COLOR_KEYS[k]: v for k, v in current.items()},
            }
        if not source:
            result.pop("from_alacritty", None)
    for key, value in patch.items():
        if key == "fromAlacritty" and not value:
            continue
        if key in ("colors", "font"):
            mapping = COLOR_KEYS if key == "colors" else FONT_KEYS
            # Copy to break YAML aliases: editing one section must not mutate another.
            result[key] = {
                **result.get(key, {}),
                **{mapping[k]: v for k, v in value.items()},
            }
        else:
            result[THEME_KEYS[key]] = value
    return result


def write_theme(path, raw, expected_revision):
    """Atomically replace the resolved local target, never the theme.yaml symlink."""
    target = path.resolve()

    def check_current():
        # Check the destination as well as bytes: a retargeted symlink may have identical content.
        if path.resolve() != target:
            raise ValueError(
                "Theme revision conflict: theme.yaml target changed; refresh settings before saving"
            )
        for current in (path, target):
            if read_theme(current)[1] != expected_revision:
                raise ValueError(
                    "Theme revision conflict: theme.yaml changed; refresh settings before saving"
                )
        if path.resolve() != target:
            raise ValueError(
                "Theme revision conflict: theme.yaml target changed; refresh settings before saving"
            )

    check_current()
    text = yaml.safe_dump(raw, allow_unicode=True, sort_keys=False)
    mode = stat.S_IMODE(target.stat().st_mode) if target.exists() else 0o600
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=target.parent,
            prefix=".theme-",
            suffix=".yaml",
            delete=False,
        ) as stream:
            temporary = stream.name
            stream.write(text)
            stream.flush()
            os.fchmod(stream.fileno(), mode)
            os.fsync(stream.fileno())
        check_current()
        os.replace(temporary, target)
    finally:
        if temporary is not None and os.path.exists(temporary):
            os.unlink(temporary)
    return revision(target, text.encode("utf-8"))


def settings(raw, file_revision, resolve=resolve_theme):
    effective = resolve(to_public(raw))
    values = copy.deepcopy(DEFAULTS)
    for key in ("colors", "font"):
        mapping = effective.get(key)
        if isinstance(mapping, dict):
            for field in values[key]:
                if field in mapping and current_value(field, mapping[field]):
                    values[key][field] = mapping[field]
    for key in ("cornerRadius", "gap", "fromAlacritty"):
        if key in effective and current_value(key, effective[key]):
            values[key] = effective[key]
    preset = (
        "alacritty"
        if values["fromAlacritty"]
        else next(
            (
                p["id"]
                for p in PRESETS
                if {k: v.lower() for k, v in values["colors"].items()} == p["colors"]
            ),
            "custom",
        )
    )
    return {
        "values": values,
        "presets": copy.deepcopy(PRESETS),
        "preset": preset,
        "revision": file_revision,
    }
