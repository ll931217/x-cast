import os
import subprocess
import tempfile
import unittest
from pathlib import Path

CLI = Path(__file__).resolve().parents[1] / "bin/x-cast"


class CliPlatformTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        commands = root / "bin"
        commands.mkdir()
        for name in ("nc", "xdg-open", "notify-send"):
            path = commands / name
            path.write_text("#!/bin/sh\necho ok\n")
            path.chmod(0o700)
        self.config = root / "custom-config"
        self.config.mkdir()
        (self.config / "config.yaml").write_text("")
        (self.config / "theme.yaml").write_text("")
        self.env = {
            **os.environ,
            "PATH": str(commands) + os.pathsep + os.environ["PATH"],
            "X_CAST_CONFIG_DIR": str(self.config),
            "XDG_RUNTIME_DIR": str(root),
        }
        self.env.pop("DISPLAY", None)
        self.env.pop("WAYLAND_DISPLAY", None)

    def run_cli(self, *args):
        return subprocess.run(
            [str(CLI), *args],
            env=self.env,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )

    def test_wayland_endpoint_needs_neither_display_nor_xclip(self):
        self.env["WAYLAND_DISPLAY"] = "isolated-doctor-test"
        result = self.run_cli("doctor")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("ok    desktop endpoint", result.stdout)
        self.assertIn("native Qt clipboard", result.stdout)
        self.assertNotIn("xclip", result.stdout)
        self.assertNotIn("FAIL", result.stdout)

    def test_x11_endpoint_still_passes(self):
        self.env["DISPLAY"] = ":isolated-doctor-test"
        result = self.run_cli("doctor")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_missing_display_fails_without_starting_host(self):
        result = self.run_cli("doctor")
        self.assertEqual(result.returncode, 1)
        self.assertIn("FAIL  desktop endpoint", result.stdout)
        self.assertFalse(list(Path(self.tmp.name).glob("*.sock")))

    def test_help_and_doctor_honor_custom_config(self):
        self.assertIn(str(self.config), self.run_cli("--help").stdout)
        self.env["WAYLAND_DISPLAY"] = "isolated-doctor-test"
        result = self.run_cli("doctor")
        self.assertIn(str(self.config / "config.yaml"), result.stdout)


if __name__ == "__main__":
    unittest.main()
