"""Backend policy plus a real, isolated Weston/Qt Wayland host smoke test."""

import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from PySide6.QtCore import QLibraryInfo, QRect

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "host"))
import apps


class WindowPolicyTests(unittest.TestCase):
    def setUp(self):
        self.qt_patch = patch.object(apps, "QGuiApplication")
        self.qt = self.qt_patch.start()
        self.addCleanup(self.qt_patch.stop)
        self.screen = MagicMock()
        self.screen.geometry.return_value = QRect(10, 20, 1920, 1080)
        self.qt.primaryScreen.return_value = self.screen
        self.qt.screenAt.return_value = self.screen
        self.host = apps.Host()

    def test_wayland_all_modes_use_primary_without_global_queries(self):
        for backend in ("wayland", "wayland-egl"):
            self.qt.platformName.return_value = backend
            with (
                patch.object(apps, "focused_output_screen") as focused,
                patch.object(apps, "QCursor") as cursor,
            ):
                for mode in ("primary-screen", "active-screen", "mouse-screen"):
                    self.assertEqual(
                        self.host.activeScreenRect(mode),
                        {"x": 10, "y": 20, "width": 1920, "height": 1080},
                    )
                focused.assert_not_called()
                cursor.pos.assert_not_called()
                self.qt.screenAt.assert_not_called()

    def test_wayland_focused_output_does_not_run_i3(self):
        self.qt.platformName.return_value = "wayland"
        with patch.object(apps.subprocess, "run") as run:
            self.assertIsNone(apps.focused_output_screen())
            run.assert_not_called()

    def test_x11_active_screen_preserves_i3_preference(self):
        self.qt.platformName.return_value = "xcb"
        with patch.object(
            apps, "focused_output_screen", return_value=self.screen
        ) as focused:
            self.host.activeScreenRect("active-screen")
            focused.assert_called_once_with()
            self.qt.screenAt.assert_not_called()

    def test_x11_missing_focused_output_falls_back_to_pointer_then_primary(self):
        self.qt.platformName.return_value = "xcb"
        with (
            patch.object(apps, "focused_output_screen", return_value=None),
            patch.object(apps, "QCursor"),
        ):
            self.host.activeScreenRect("active-screen")
            self.qt.screenAt.assert_called_once()
            self.qt.primaryScreen.assert_not_called()
            self.qt.screenAt.return_value = None
            self.host.activeScreenRect("mouse-screen")
            self.qt.primaryScreen.assert_called_once()

    def test_mask_only_applied_on_x11(self):
        window = MagicMock()
        with (
            patch.object(apps, "QWindow", MagicMock),
            patch.object(apps, "QPainterPath") as painter,
            patch.object(apps, "QRegion"),
        ):
            self.qt.platformName.return_value = "wayland"
            self.host.maskWindow(window, 0, 0, 100, 100, 8)
            painter.assert_not_called()
            window.setMask.assert_not_called()
            self.qt.platformName.return_value = "xcb"
            self.host.maskWindow(window, 0, 0, 100, 100, 8)
            painter.return_value.addRoundedRect.assert_called_once_with(
                0, 0, 100, 100, 8, 8
            )
            window.setMask.assert_called_once()


# Run the real entry point, wrapping only socket setup to schedule observations.
# All assertions execute in the Qt GUI thread; failures give the child a nonzero exit.
HOST_SMOKE = r"""
import sys
import traceback
from PySide6.QtCore import QObject, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest
import main

serve = main.serve
timers = []
def instrument(registry, path):
    server = serve(registry, path)
    def check():
        app = QGuiApplication.instance()
        try:
            assert app.platformName().startswith("wayland"), app.platformName()
            assert app.desktopFileName() == "x-cast"
            registry.call("x-cast", "show", [])
            windows = [w for w in app.allWindows() if w.objectName() == "launcherWindow"]
            assert len(windows) == 1, [w.objectName() for w in app.allWindows()]
            window = windows[0]
            frames = []
            window.frameSwapped.connect(lambda: frames.append(True))
            QTest.qWait(700)
            assert window.isVisible() and window.isExposed(), "launcher was not mapped"
            assert frames, "launcher did not render a frame"
            image = window.grabWindow()
            assert not image.isNull(), "launcher capture is empty"
            assert image.save(sys.argv[1]), "could not save rendered launcher"
            assert window.mask().isEmpty(), "X11 mask applied on Wayland"
            clipboard = app.clipboard()
            text = "x-cast native Wayland clipboard \u2713"
            clipboard.setText(text)
            QTest.qWait(100)
            assert clipboard.text() == text, "Qt clipboard roundtrip failed"
            registry.call("x-cast", "hide", [])
            QTest.qWait(100)
            assert not window.isVisible(), "launcher did not hide"
            registry.call("x-cast", "show", [])
            QTest.qWait(300)
            assert window.isVisible() and window.isExposed(), "launcher did not remap"
            registry.call("x-cast", "hide", [])
            print("PASS: platform=wayland app_id=x-cast rendered/show/hide/remap clipboard roundtrip", flush=True)
            app.exit(0)
        except BaseException:
            traceback.print_exc()
            app.exit(1)
    timer = QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(check)
    timer.start(500)
    timers.append(timer)
    return server
main.serve = instrument
main.main()
"""


class NativeWaylandTests(unittest.TestCase):
    def test_headless_weston_native_host(self):
        weston = shutil.which("weston")
        platforms = (
            Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.PluginsPath)) / "platforms"
        )
        if weston is None or not list(platforms.glob("*wayland*.so")):
            self.skipTest("Weston or Qt Wayland platform plugin is not installed")
        # Never inherit the live desktop's sockets, session bus, or XDG state.
        with tempfile.TemporaryDirectory(
            prefix="x-cast-wayland-", dir="/tmp/opencode"
        ) as tmp:
            root = Path(tmp)
            runtime = root / "runtime"
            runtime.mkdir(mode=0o700)
            env = {k: v for k, v in os.environ.items() if not k.startswith("QT_")}
            for key in (
                "DISPLAY",
                "WAYLAND_DISPLAY",
                "WAYLAND_SOCKET",
                "DBUS_SESSION_BUS_ADDRESS",
                "SWAYSOCK",
                "I3SOCK",
                "HYPRLAND_INSTANCE_SIGNATURE",
                "SESSION_MANAGER",
            ):
                env.pop(key, None)
            env.update(
                XDG_RUNTIME_DIR=str(runtime),
                XDG_CONFIG_HOME=str(root / "config"),
                XDG_DATA_HOME=str(root / "data"),
                XDG_CACHE_HOME=str(root / "cache"),
                X_CAST_CONFIG_DIR=str(root / "config" / "x-cast"),
                QT_QPA_PLATFORM="wayland",
                QT_QUICK_BACKEND="software",
                WAYLAND_DISPLAY="wayland-test",
                PYTHONPATH=str(ROOT / "host"),
            )
            with (root / "weston.log").open("w+") as log:
                compositor = subprocess.Popen(
                    [
                        weston,
                        "--backend=headless",
                        "--renderer=pixman",
                        "--width=1280",
                        "--height=800",
                        "--socket=wayland-test",
                        "--idle-time=0",
                        "--no-config",
                        "--fake-seat",
                    ],
                    env=env,
                    stdout=log,
                    stderr=log,
                )
                try:
                    deadline = time.monotonic() + 10
                    while not (runtime / "wayland-test").exists():
                        if compositor.poll() is not None or time.monotonic() > deadline:
                            log.seek(0)
                            self.fail("Weston did not start:\n" + log.read())
                        time.sleep(0.05)
                    result = subprocess.run(
                        [sys.executable, "-c", HOST_SMOKE, str(root / "launcher.png")],
                        cwd=ROOT,
                        env=env,
                        capture_output=True,
                        text=True,
                        timeout=25,
                        check=False,
                    )
                    self.assertEqual(
                        result.returncode, 0, result.stdout + result.stderr
                    )
                    self.assertIn("PASS: platform=wayland", result.stdout)
                    self.assertGreater((root / "launcher.png").stat().st_size, 1000)
                    if artifact := os.environ.get("X_CAST_WAYLAND_SCREENSHOT"):
                        shutil.copyfile(root / "launcher.png", artifact)
                    print(result.stdout.strip())
                finally:
                    # Exact owned process only; never pkill or touch the live compositor.
                    if compositor.poll() is None:
                        compositor.terminate()
                    try:
                        compositor.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        compositor.kill()
                        compositor.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
