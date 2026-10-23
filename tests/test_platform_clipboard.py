"""Native clipboard tests; no dependency on an X11 clipboard utility."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PySide6.QtCore import QCoreApplication

HOST = Path(__file__).resolve().parents[1] / "host"
sys.path.insert(0, str(HOST))
import plugins

APP = QCoreApplication.instance() or QCoreApplication([])


class PlatformClipboardTests(unittest.TestCase):
    def test_without_gui_refuses_copy_and_api_reports_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            host = plugins.PluginHost(directory, dict)
            with patch.object(plugins.QGuiApplication, "instance", return_value=None):
                self.assertFalse(host.copy("private contents"))
                with self.assertRaisesRegex(RuntimeError, "Clipboard is unavailable"):
                    plugins.Api(host, "test").copy("private contents")

    def test_api_checks_native_clipboard_result(self):
        host = Mock()
        host.copy.return_value = True
        self.assertIsNone(plugins.Api(host, "test").copy("hello"))
        host.copy.assert_called_once_with("hello")
        host.copy.return_value = False
        with self.assertRaises(RuntimeError):
            plugins.Api(host, "test").copy("hello")

    def test_real_offscreen_clipboard_and_qml_slot(self):
        code = f"""
import sys, tempfile
sys.path.insert(0, {str(HOST)!r})
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlEngine
import plugins
app = QGuiApplication([])
with tempfile.TemporaryDirectory() as directory:
    host = plugins.PluginHost(directory, lambda: {{}})
    assert host.copy("Unicode 🙂 ; $(never a shell)")
    assert app.clipboard().text() == "Unicode 🙂 ; $(never a shell)"
    engine = QQmlEngine()
    engine.globalObject().setProperty("clipboardHost", engine.newQObject(host))
    result = engine.evaluate('clipboardHost.copy("native slot")')
    assert not result.isError() and result.toBool()
    assert app.clipboard().text() == "native slot"
"""
        result = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
            env={**os.environ, "QT_QPA_PLATFORM": "offscreen"},
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
