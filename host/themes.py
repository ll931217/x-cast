"""Qt-free theme settings, palettes and lossless-key YAML persistence."""

import hashlib
import math
import os
import re
import stat
import sys
import tempfile
import tomllib
from functools import cache
from pathlib import Path

import yaml

if __package__:
    from .native import invoke
else:
    from native import invoke

# Retained for the public re-export in userconfig.
HEX = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")


@cache
def _schema():
    return invoke("themes", {"op": "schema"})


def _translate(mapping, keys, *, public):
    """Copy the section to isolate YAML aliases. On collisions the disk key wins."""
    result = dict(mapping)
    for camel, snake in keys.items():
        if camel == snake:
            continue
        if public and snake in result:
            result[camel] = result.pop(snake)
        elif not public and camel in result:
            result.setdefault(snake, result.pop(camel))
    return result


def _convert(raw, *, public):
    schema = _schema()
    result = _translate(raw, schema["theme"], public=public)
    for section in ("colors", "font"):
        if isinstance(result.get(section), dict):
            result[section] = _translate(
                result[section], schema[section], public=public
            )
    return result


def to_public(raw):
    return _convert(raw, public=True)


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


def parse_request(request_json):
    if not isinstance(request_json, str):
        raise TypeError("Request must be a JSON string")
    return invoke("themes", {"op": "validate", "raw": request_json})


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

    # TOML can include dates and nonfinite floats, neither valid on the JSON pipe.
    colors = {}
    if isinstance(toml, dict):
        for group, entries in toml.items():
            if isinstance(entries, dict):
                colors[group] = {k: v for k, v in entries.items() if isinstance(v, str)}
    return invoke("themes", {"op": "import", "colors": colors, "strict": strict})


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


def apply_request(raw, request):
    result = _convert(raw, public=False)
    schema = _schema()
    previous = result.get("from_alacritty", "")
    plan = invoke(
        "themes",
        {
            "op": "plan",
            "request": request,
            "previous": previous if isinstance(previous, str) else "",
        },
    )
    patch = dict(request.get("patch", {}))
    palette = plan["palette"]
    if plan["action"] == "import":
        path = alacritty_path(patch)
        if path is None:
            raise ValueError(
                f"Cannot expand local Alacritty path: {patch['fromAlacritty']}"
            )
        alacritty_colors(path, strict=True)
        colors = result.setdefault("colors", {})
        for key in schema["colors"].values():
            colors.pop(key, None)
    elif plan["action"] == "freeze":
        palette = settings(result, "")["values"]["colors"]
    if plan["clearSource"]:
        result.pop("from_alacritty", None)
        patch.pop("fromAlacritty", None)
    if palette:
        patch["colors"] = {**palette, **patch.get("colors", {})}
    for key, value in patch.items():
        if key in ("colors", "font"):
            result.setdefault(key, {}).update(
                _translate(value, schema[key], public=False)
            )
        else:
            result[schema["theme"][key]] = value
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


def _scalar(value):
    # Unknown YAML types and nonfinite numbers cannot be represented in JSON.
    if isinstance(value, str):
        return value
    if type(value) in (int, float):
        try:
            if math.isfinite(value):
                return value
        except OverflowError:
            pass
    return None


def settings(raw, file_revision, resolve=resolve_theme):
    effective = resolve(to_public(raw))
    schema = _schema()
    values = {}
    for key in schema["theme"]:
        value = effective.get(key)
        if key in ("colors", "font") and isinstance(value, dict):
            values[key] = {field: _scalar(value.get(field)) for field in schema[key]}
        else:
            values[key] = _scalar(value)
    return invoke(
        "themes", {"op": "settings", "values": values, "revision": file_revision}
    )
