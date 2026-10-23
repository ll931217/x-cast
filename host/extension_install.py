"""Download and stage official Vicinae ZIPs without executing extension code."""

import argparse
import ctypes
import hashlib
import http.client
import json
import os
import re
import stat
import struct
import sys
import tempfile
import urllib.parse
import urllib.request
import zipfile
import zlib
from pathlib import Path, PurePosixPath

MAX_DOWNLOAD = 32 * 1024 * 1024
MAX_TOTAL = 128 * 1024 * 1024
MAX_FILE = 16 * 1024 * 1024
MAX_ENTRIES = 4096
MAX_RATIO = 200
MAX_MANIFEST = 64 * 1024
IDENTIFIER = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,99}\Z")
ORIGINS = {"api.vicinae.com", "www.vicinae.com", "vicinae.com"}
RECEIPT = ".x-cast-install.json"


class InstallError(ValueError):
    """An untrusted input or unsupported bundle was rejected."""


def official_url(url):
    parsed = urllib.parse.urlsplit(url)
    if (
        parsed.scheme != "https"
        or parsed.hostname not in ORIGINS
        or parsed.port not in (None, 443)
        or parsed.username is not None
        or parsed.password is not None
        or parsed.fragment
        or any(ord(c) < 33 or ord(c) == 127 for c in url)
        or "\\" in url
    ):
        raise InstallError(
            "download/redirect must use an official Vicinae HTTPS origin"
        )
    return parsed


def parse_reference(reference):
    if "://" not in reference:
        parts = reference.split("/")
    else:
        parsed = urllib.parse.urlsplit(reference)
        if parsed.query or parsed.fragment:
            raise InstallError("extension links must not contain a query or fragment")
        if parsed.scheme == "vicinae" and parsed.netloc == "extensions":
            parts = parsed.path.removeprefix("/").split("/")
        else:
            official_url(reference)
            parts = parsed.path.removeprefix("/").split("/")
            if parsed.hostname == "api.vicinae.com" and len(parts) == 5:
                if parts[:2] != ["v1", "store"] or parts[-1] != "download":
                    raise InstallError("expected an official extension download URL")
                parts = parts[2:4]
            elif parts[:1] == ["extensions"]:
                parts = parts[1:]
            else:
                raise InstallError("expected an official extension catalog URL")
    if len(parts) != 2 or not all(IDENTIFIER.fullmatch(p) for p in parts):
        raise InstallError(
            "expected owner/name (1–100 ASCII letters, digits, underscores or hyphens)"
        )
    return tuple(parts)


class OfficialRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        official_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(url, target):
    official_url(url)
    opener = urllib.request.build_opener(OfficialRedirects())
    request = urllib.request.Request(
        url, headers={"User-Agent": "x-cast-extension-installer/1"}
    )
    digest = hashlib.sha256()
    total = 0
    with opener.open(request, timeout=30) as response, target.open("xb") as output:
        official_url(response.geturl())
        length = response.headers.get("Content-Length")
        if length and (not length.isdecimal() or int(length) > MAX_DOWNLOAD):
            raise InstallError("download exceeds compressed size limit")
        while chunk := response.read(64 * 1024):
            total += len(chunk)
            if total > MAX_DOWNLOAD:
                raise InstallError("download exceeds compressed size limit")
            output.write(chunk)
            digest.update(chunk)
    return digest.hexdigest()


def safe_path(name):
    parts = name.removesuffix("/").split("/")
    if (
        not name
        or "\\" in name
        or len(name) > 512
        or any(p in ("", ".", "..") or ":" in p for p in parts)
        or any(ord(c) < 32 or ord(c) == 127 for c in name)
    ):
        raise InstallError(f"unsafe archive path: {name!r}")
    return PurePosixPath(*parts)


def validate_entry(info):
    if info.orig_filename != info.filename:
        raise InstallError("archive filename contains NUL")
    mode = info.external_attr >> 16
    kind = stat.S_IFMT(mode)
    if kind not in (0, stat.S_IFREG, stat.S_IFDIR):
        raise InstallError("archive links and special files are forbidden")
    if info.is_dir() != (kind == stat.S_IFDIR) and kind != 0:
        raise InstallError("archive entry type mismatch")
    if info.flag_bits & 1 or info.compress_type not in (
        zipfile.ZIP_STORED,
        zipfile.ZIP_DEFLATED,
    ):
        raise InstallError("encrypted or unsupported ZIP compression")
    extra = info.extra
    while extra:
        if len(extra) < 4:
            raise InstallError("malformed ZIP metadata")
        tag, size = struct.unpack("<HH", extra[:4])
        if tag in (0x000D, 0x756E) or size > len(extra) - 4:
            raise InstallError("unsupported Unix/link ZIP metadata")
        extra = extra[4 + size :]
    if (
        info.file_size > MAX_FILE
        or info.file_size < 0
        or info.file_size > max(info.compress_size, 1) * MAX_RATIO
    ):
        raise InstallError("archive file size or compression ratio limit exceeded")


def unpack(archive, destination):
    if archive.stat().st_size > MAX_DOWNLOAD:
        raise InstallError("download exceeds compressed size limit")
    with zipfile.ZipFile(archive) as bundle:
        entries = bundle.infolist()
        if len(entries) > MAX_ENTRIES:
            raise InstallError("archive entry count limit exceeded")
        seen = {}
        total = 0
        for entry in entries:
            path = safe_path(entry.filename)
            validate_entry(entry)
            key = str(path).casefold()
            if key in seen:
                raise InstallError("duplicate archive path")
            seen[key] = entry.is_dir()
            total += entry.file_size
            if total > MAX_TOTAL:
                raise InstallError("archive uncompressed size limit exceeded")
        for key in seen:
            if any(
                str(p) in seen and not seen[str(p)]
                for p in PurePosixPath(key).parents
                if str(p) != "."
            ):
                raise InstallError("archive file/directory collision")
        for entry in entries:
            target = destination.joinpath(*safe_path(entry.filename).parts)
            if entry.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            count = 0
            with bundle.open(entry) as source, target.open("xb") as output:
                while chunk := source.read(64 * 1024):
                    count += len(chunk)
                    if count > entry.file_size or count > MAX_FILE:
                        raise InstallError("archive expanded beyond declared size")
                    output.write(chunk)
            if count != entry.file_size:
                raise InstallError("truncated archive entry")


def normalize(payload, name, url, digest):
    root = payload if (payload / "package.json").is_file() else payload / name
    manifest_path = root / "package.json"
    if not manifest_path.is_file() or manifest_path.stat().st_size > MAX_MANIFEST:
        raise InstallError(
            "unsupported bundle: expected root or <name>/package.json (at most 64 KiB)"
        )
    if root != payload and list(payload.iterdir()) != [root]:
        raise InstallError("unsupported bundle: files outside extension root")
    original = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(original, dict) or original.get("name") != name:
        raise InstallError("bundle manifest name does not match requested extension")
    manifest = dict(original)
    commands = manifest.get("commands")
    if not isinstance(commands, list) or not 1 <= len(commands) <= 100:
        raise InstallError("unsupported bundle: expected 1–100 commands")
    names = set()
    for command in commands:
        command_name = command.get("name") if isinstance(command, dict) else None
        if (
            not isinstance(command_name, str)
            or not IDENTIFIER.fullmatch(command_name)
            or command_name in names
        ):
            raise InstallError("invalid or duplicate command name")
        names.add(command_name)
        source = f"{command_name}.js"
        if not (root / source).is_file():
            source = command.get("source", "")
            if not isinstance(source, str) or not source:
                raise InstallError(
                    f"unsupported bundle: missing compiled JavaScript for {command_name}"
                )
            source = str(safe_path(source))
            if (
                Path(source).suffix not in (".js", ".cjs", ".mjs")
                or not (root / source).is_file()
            ):
                raise InstallError(f"unsupported compiled command source: {source}")
        command["source"] = source
    normalized = json.dumps(manifest, indent=2) + "\n"
    if len(normalized.encode()) > MAX_MANIFEST:
        raise InstallError("normalized manifest exceeds discovery's 64 KiB limit")
    # Read the original again: command dictionaries in the normalized copy are mutable.
    receipt = {
        "download_url": url,
        "sha256": digest,
        "original_manifest": json.loads(manifest_path.read_text(encoding="utf-8")),
    }
    with (root / RECEIPT).open("x", encoding="utf-8") as output:
        json.dump(receipt, output, indent=2)
    manifest_path.write_text(normalized, encoding="utf-8")
    return root


def publish(source, destination):
    """Linux atomic no-replace rename, including when another installer wins a race."""
    libc = ctypes.CDLL(None, use_errno=True)
    rename = getattr(libc, "renameat2", None)
    if rename is None:
        raise InstallError("atomic installation requires Linux renameat2 support")
    rename.argtypes = [
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_uint,
    ]
    rename.restype = ctypes.c_int
    if rename(-100, os.fsencode(source), -100, os.fsencode(destination), 1):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), str(destination))


def config_directory():
    return Path(
        os.environ.get("X_CAST_CONFIG_DIR")
        or str(
            Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
            / "x-cast"
        )
    )


def install(reference, expected_sha256=None):
    owner, name = parse_reference(reference)
    if expected_sha256 is not None and not re.fullmatch(
        r"[a-fA-F0-9]{64}", expected_sha256
    ):
        raise InstallError(
            "expected SHA-256 must contain exactly 64 hexadecimal characters"
        )
    extensions = config_directory() / "extensions"
    extensions.mkdir(parents=True, exist_ok=True)
    destination = extensions / f"{owner}--{name}"
    if os.path.lexists(destination):
        raise InstallError(f"already exists (never overwritten): {destination}")
    url = f"https://api.vicinae.com/v1/store/{owner}/{name}/download"
    with tempfile.TemporaryDirectory(
        prefix=".x-cast-install-", dir=extensions
    ) as temporary:
        staging = Path(temporary)
        archive = staging / "bundle.zip"
        digest = download(url, archive)
        if expected_sha256 and digest != expected_sha256.lower():
            raise InstallError("SHA-256 mismatch; nothing installed")
        payload = staging / "payload"
        payload.mkdir()
        unpack(archive, payload)
        root = normalize(payload, name, url, digest)
        publish(root, destination)
    return destination, digest


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Install an official Vicinae bundle without executing it."
    )
    parser.add_argument(
        "reference",
        help="owner/name, official catalog HTTPS URL or vicinae://extensions/owner/name",
    )
    parser.add_argument(
        "--sha256", help="require this independently obtained bundle SHA-256"
    )
    args = parser.parse_args(argv)
    print(
        "Warning: extensions are unsandboxed code. Installation does not enable the runtime; "
        "an already-enabled runtime may discover this extension. Review before running.",
        file=sys.stderr,
    )
    try:
        destination, digest = install(args.reference, args.sha256)
    except (
        InstallError,
        OSError,
        ValueError,
        zipfile.BadZipFile,
        NotImplementedError,
        RuntimeError,
        EOFError,
        http.client.HTTPException,
        zlib.error,
    ) as error:
        print(f"x-cast: extension installation failed: {error}", file=sys.stderr)
        return 1
    print(
        f"Installed files: {destination}\nSHA-256: {digest}\n"
        "No code executed or dependencies installed. Runtime compatibility is not guaranteed."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
