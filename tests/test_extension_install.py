"""Offline fixtures mirror the catalog's <name>/{package.json,<command>.js} ZIP."""

import hashlib
import io
import json
import os
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import unittest
import urllib.request
import warnings
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "host"))
import extension_install as installer

REPO = Path(__file__).resolve().parents[1]
URL = "https://api.vicinae.com/v1/store/test/fixture/download"


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.config = self.root / "config"
        self.addCleanup(patch.stopall)
        patch.dict(os.environ, {"X_CAST_CONFIG_DIR": str(self.config)}).start()
        patch(
            "urllib.request.OpenerDirector.open",
            side_effect=AssertionError("network forbidden"),
        ).start()
        self.archive = self.root / "fixture.zip"
        self.original = {
            "name": "fixture",
            "commands": [
                {"name": "hello", "title": "Hello", "mode": "view"},
                {"name": "background", "mode": "no-view"},
            ],
            "scripts": {"postinstall": "touch SHOULD_NEVER_EXIST"},
        }
        self.files = [
            ("fixture/", ""),
            ("fixture/assets/", ""),
            ("fixture/assets/icon.png", b"image"),
            ("fixture/package.json", json.dumps(self.original)),
            (
                "fixture/hello.js",
                'module.exports = () => { throw Error("do not execute"); };',
            ),
            ("fixture/background.js", "module.exports = () => null;"),
        ]

    def make_zip(self, files=None, compression=zipfile.ZIP_DEFLATED):
        with (
            warnings.catch_warnings(),
            zipfile.ZipFile(self.archive, "w", compression=compression) as bundle,
        ):
            warnings.simplefilter("ignore", UserWarning)
            for name, data in self.files if files is None else files:
                bundle.writestr(name, data)
        return self.archive

    def fake_download(self, url, target):
        self.assertEqual(url, URL)
        shutil.copyfile(self.archive, target)
        return hashlib.sha256(self.archive.read_bytes()).hexdigest()

    def install(self, expected=None):
        with patch.object(installer, "download", side_effect=self.fake_download):
            return installer.install("test/fixture", expected)

    def assert_empty(self):
        extensions = self.config / "extensions"
        self.assertEqual(list(extensions.iterdir()) if extensions.exists() else [], [])

    def test_real_format_normalization_and_original_receipt(self):
        self.make_zip()
        digest = hashlib.sha256(self.archive.read_bytes()).hexdigest()
        destination, observed = self.install(digest.upper())
        self.assertEqual(observed, digest)
        self.assertEqual(destination, self.config / "extensions/test--fixture")
        manifest = json.loads((destination / "package.json").read_text())
        self.assertEqual(
            [c["source"] for c in manifest["commands"]], ["hello.js", "background.js"]
        )
        receipt = json.loads((destination / installer.RECEIPT).read_text())
        self.assertEqual(
            receipt,
            {"original_manifest": self.original, "download_url": URL, "sha256": digest},
        )
        self.assertEqual((destination / "assets/icon.png").read_bytes(), b"image")
        self.assertFalse((self.root / "SHOULD_NEVER_EXIST").exists())
        self.assertEqual(list(destination.parent.iterdir()), [destination])

    def test_root_manifest_and_explicit_compiled_source(self):
        self.original["commands"] = [{"name": "hello", "source": "dist/main.cjs"}]
        self.make_zip(
            [
                ("package.json", json.dumps(self.original)),
                ("dist/main.cjs", "module.exports = 1;"),
            ]
        )
        destination, _ = self.install()
        self.assertEqual(
            json.loads((destination / "package.json").read_text())["commands"][0][
                "source"
            ],
            "dist/main.cjs",
        )

    def test_no_overwrite_including_empty_directory_and_symlink(self):
        self.make_zip()
        destination = self.config / "extensions/test--fixture"
        destination.mkdir(parents=True)
        with self.assertRaisesRegex(installer.InstallError, "already exists"):
            self.install()
        (destination / "local-data").write_text("preserve")
        with self.assertRaises(installer.InstallError):
            self.install()
        self.assertEqual((destination / "local-data").read_text(), "preserve")
        (destination / "local-data").unlink()
        destination.rmdir()
        destination.symlink_to(self.root / "missing")
        with self.assertRaises(installer.InstallError):
            self.install()
        self.assertTrue(destination.is_symlink())

    def test_atomic_publication_and_race_do_not_replace(self):
        self.make_zip()
        publish = installer.publish

        def racing_publish(source, destination):
            self.assertTrue((source / "package.json").is_file())
            self.assertFalse(destination.exists())
            destination.mkdir()
            with self.assertRaises(FileExistsError):
                publish(source, destination)
            raise FileExistsError("another installer won")

        with (
            patch.object(installer, "publish", side_effect=racing_publish),
            self.assertRaises(FileExistsError),
        ):
            self.install()
        self.assertEqual(list((self.config / "extensions/test--fixture").iterdir()), [])
        self.assertEqual(len(list((self.config / "extensions").iterdir())), 1)

    def test_publication_failure_cleans_staging(self):
        self.make_zip()
        with (
            patch.object(installer, "publish", side_effect=OSError("disk failure")),
            self.assertRaisesRegex(OSError, "disk failure"),
        ):
            self.install()
        self.assert_empty()

    def test_hash_mismatch_before_extraction_and_invalid_hash(self):
        self.make_zip()
        with patch.object(installer, "unpack") as unpack:
            with self.assertRaisesRegex(installer.InstallError, "mismatch"):
                self.install("0" * 64)
            unpack.assert_not_called()
        self.assert_empty()
        for digest in ("", "f" * 63, "z" * 64):
            with self.subTest(digest=digest), self.assertRaises(installer.InstallError):
                self.install(digest)

    def test_reference_allowlist(self):
        for value in (
            "test/fixture",
            "vicinae://extensions/test/fixture",
            "https://www.vicinae.com/extensions/test/fixture",
            URL,
        ):
            self.assertEqual(installer.parse_reference(value), ("test", "fixture"))
        invalid = (
            "../fixture",
            "test/../fixture",
            "test/%2f",
            "-test/fixture",
            "t/" + "f" * 101,
            "http://www.vicinae.com/extensions/test/fixture",
            "https://evil.test/extensions/test/fixture",
            "https://api.vicinae.com.evil.test/extensions/test/fixture",
            "https://user@www.vicinae.com/extensions/test/fixture",
            "https://@www.vicinae.com/extensions/test/fixture",
            "https://www.vicinae.com:444/extensions/test/fixture",
            "test/fixture?x",
            "vicinae://extensions/test/fixture#x",
            "vicinae://extensions/test/fixture?x",
            "https://api.vicinae.com/wrong/path/test/fixture/download",
            "té/fixture",
        )
        for value in invalid:
            with self.subTest(value=value), self.assertRaises(ValueError):
                installer.parse_reference(value)

    def test_redirect_policy_rejects_before_following(self):
        handler = installer.OfficialRedirects()
        request = urllib.request.Request(URL)
        for url in (
            "http://api.vicinae.com/a",
            "https://evil.test/a",
            "file:///etc/passwd",
        ):
            with self.subTest(url=url), self.assertRaises(installer.InstallError):
                handler.redirect_request(request, None, 302, "Found", {}, url)
        self.assertEqual(
            handler.redirect_request(
                request, None, 302, "Found", {}, "https://api.vicinae.com/storage/a"
            ).full_url,
            "https://api.vicinae.com/storage/a",
        )

    def test_unsafe_archive_paths_and_duplicates(self):
        for path in (
            "../escape",
            "/absolute",
            "fixture/../escape",
            "fixture\\escape",
            "C:/escape",
            "fixture/./escape",
            "fixture//escape",
            "fixture/evil\nname",
        ):
            with self.subTest(path=path):
                self.make_zip(self.files + [(path, "bad")])
                with self.assertRaises(installer.InstallError):
                    self.install()
                self.assert_empty()
        for extra in (
            [("fixture/hello.js", "again")],
            [("fixture/HELLO.js", "again")],
            [("fixture/assets", "file")],
            [("fixture/file", "x"), ("fixture/file/child", "x")],
        ):
            with self.subTest(extra=extra):
                self.make_zip(self.files + extra)
                with self.assertRaises(installer.InstallError):
                    self.install()
                self.assert_empty()

    def test_nul_names_and_encrypted_entries(self):
        self.make_zip(self.files + [("fixture/evilXname", "bad")])
        # ZipFile.writestr sanitizes NULs itself; forge the raw directory/header names.
        self.archive.write_bytes(
            self.archive.read_bytes().replace(b"evilXname", b"evil\0name")
        )
        with self.assertRaisesRegex(installer.InstallError, "NUL"):
            self.install()
        self.assert_empty()
        self.make_zip()
        raw = bytearray(self.archive.read_bytes())
        for magic, offset in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
            start = 0
            while (start := raw.find(magic, start)) >= 0:
                raw[start + offset] |= 1
                start += 4
        self.archive.write_bytes(raw)
        with self.assertRaisesRegex(installer.InstallError, "encrypted"):
            self.install()
        self.assert_empty()

    def test_invalid_manifest_shapes_and_command_sources(self):
        variants = [
            [],
            {**self.original, "name": "wrong"},
            {**self.original, "commands": []},
            {**self.original, "commands": [{}]},
            {**self.original, "commands": [{"name": "hello"}, {"name": "hello"}]},
            {
                **self.original,
                "commands": [{"name": "missing", "source": "../hello.js"}],
            },
            {**self.original, "commands": [{"name": "missing", "source": "hello.tsx"}]},
        ]
        for manifest in variants:
            files = [
                (name, data)
                for name, data in self.files
                if name != "fixture/package.json"
            ]
            self.make_zip(files + [("fixture/package.json", json.dumps(manifest))])
            with (
                self.subTest(manifest=manifest),
                self.assertRaises(installer.InstallError),
            ):
                self.install()
            self.assert_empty()

    def test_links_special_files_and_unix_hardlink_metadata(self):
        for mode in (stat.S_IFLNK, stat.S_IFIFO, stat.S_IFCHR, stat.S_IFSOCK):
            info = zipfile.ZipInfo("fixture/link")
            info.create_system = 3
            info.external_attr = (mode | 0o777) << 16
            self.make_zip(self.files + [(info, "../../escape")])
            with self.subTest(mode=mode), self.assertRaises(installer.InstallError):
                self.install()
            self.assert_empty()
        for tag in (0x000D, 0x756E):
            info = zipfile.ZipInfo("fixture/link")
            info.extra = struct.pack("<HH", tag, 4) + b"link"
            self.make_zip(self.files + [(info, "data")])
            with self.assertRaisesRegex(installer.InstallError, "link"):
                self.install()
            self.assert_empty()

    def test_limits_and_archive_bomb(self):
        self.make_zip()
        for setting, limit in (
            ("MAX_DOWNLOAD", 10),
            ("MAX_TOTAL", 10),
            ("MAX_FILE", 10),
            ("MAX_ENTRIES", 2),
            ("MAX_MANIFEST", 10),
        ):
            with self.subTest(setting=setting), patch.object(installer, setting, limit):
                with self.assertRaises(installer.InstallError):
                    self.install()
                self.assert_empty()
        self.make_zip(self.files + [("fixture/bomb", b"0" * 1000000)])
        with self.assertRaisesRegex(installer.InstallError, "ratio"):
            self.install()
        self.assert_empty()

    def test_corrupt_unsupported_and_missing_compiled_bundles(self):
        self.archive.write_bytes(b"not a ZIP")
        with self.assertRaises(zipfile.BadZipFile):
            self.install()
        self.assert_empty()
        for files in (
            [("other/package.json", "{}")],
            [("fixture/package.json", "{")],
            [("fixture/package.json", json.dumps(self.original))],
            self.files + [("outside", "bad")],
            self.files + [("fixture/" + installer.RECEIPT, "bad")],
        ):
            self.make_zip(files)
            with self.subTest(files=files), self.assertRaises((ValueError, OSError)):
                self.install()
            self.assert_empty()
        self.make_zip(compression=zipfile.ZIP_BZIP2)
        with self.assertRaisesRegex(installer.InstallError, "compression"):
            self.install()
        self.assert_empty()

    def test_download_stream_limit_length_and_digest(self):
        def response(data, headers):
            result = io.BytesIO(data)
            result.headers = headers
            result.geturl = lambda: URL
            return result

        for headers, data in (
            ({"Content-Length": "100"}, b"data"),
            ({}, b"123456789"),
            ({"Content-Length": "invalid"}, b"data"),
        ):
            target = self.root / "download"
            target.unlink(missing_ok=True)
            opener = Mock()
            opener.open.return_value = response(data, headers)
            with (
                patch("urllib.request.build_opener", return_value=opener),
                patch.object(installer, "MAX_DOWNLOAD", 8),
                self.assertRaises(installer.InstallError),
            ):
                installer.download(URL, target)
        target.unlink(missing_ok=True)
        opener.open.return_value = response(b"data", {})
        with patch("urllib.request.build_opener", return_value=opener):
            self.assertEqual(
                installer.download(URL, target), hashlib.sha256(b"data").hexdigest()
            )

    def test_config_precedence(self):
        self.assertEqual(installer.config_directory(), self.config)
        with patch.dict(
            os.environ, {"X_CAST_CONFIG_DIR": "", "XDG_CONFIG_HOME": str(self.root)}
        ):
            self.assertEqual(installer.config_directory(), self.root / "x-cast")
        with patch.dict(
            os.environ,
            {"X_CAST_CONFIG_DIR": "", "XDG_CONFIG_HOME": "", "HOME": str(self.root)},
        ):
            self.assertEqual(installer.config_directory(), self.root / ".config/x-cast")

    def test_real_cli_help_failure_and_offline_success(self):
        for args, code, text in (
            (["--help"], 0, "extension install"),
            (["extension", "install", "--help"], 0, "--sha256"),
            (["extension", "install"], 2, "required"),
            (["extension", "wrong"], 1, "usage:"),
            (["extension", "install", "../bad"], 1, "installation failed"),
        ):
            result = subprocess.run(
                [str(REPO / "bin/x-cast"), *args],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, code, result.stderr)
            self.assertIn(text, result.stdout + result.stderr)
            self.assertNotIn("Traceback", result.stderr)
        self.make_zip()
        # Intercept HTTP in the child interpreter, not the installer or shell dispatch.
        (self.root / "sitecustomize.py").write_text("""
import io, os, urllib.request
class Response(io.BytesIO):
    headers = {}
    def geturl(self): return "https://api.vicinae.com/v1/store/test/fixture/download"
class Opener:
    def open(self, *args, **kwargs):
        with open(os.environ["FIXTURE_ZIP"], "rb") as f: return Response(f.read())
urllib.request.build_opener = lambda *args: Opener()
""")
        env = {
            **os.environ,
            "PYTHONPATH": str(self.root),
            "FIXTURE_ZIP": str(self.archive),
        }
        result = subprocess.run(
            [str(REPO / "bin/x-cast"), "extension", "install", "test/fixture"],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Installed files:", result.stdout)
        self.assertIn("SHA-256:", result.stdout)
        self.assertIn("unsandboxed", result.stderr)
        self.assertTrue(
            (self.config / "extensions/test--fixture/package.json").is_file()
        )


if __name__ == "__main__":
    unittest.main()
