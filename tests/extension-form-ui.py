"""Native form checks: .venv/bin/python tests/extension-form-ui.py.

Run separately from unittest discovery, whose QCoreApplication cannot host UI.
QtTest targets only the temporary offscreen test window; no desktop input is used.
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "host"))
ISOLATED = tempfile.TemporaryDirectory(prefix="x-cast-form-")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QUICK_CONTROLS_STYLE"] = "Basic"
os.environ["X_CAST_CONFIG_DIR"] = ISOLATED.name + "/config"
os.environ["XDG_DATA_HOME"] = ISOLATED.name + "/data"
os.environ["XDG_CACHE_HOME"] = ISOLATED.name + "/cache"

import qsshim
import userconfig
from PySide6.QtCore import QObject, Qt, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import (
    QQmlComponent,
    QQmlEngine,
    qmlRegisterSingletonInstance,
)
from PySide6.QtQuick import QQuickItem  # noqa: F401
from PySide6.QtTest import QTest


class ExtensionFormUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication([])
        qsshim.register()
        cls.config = userconfig.HostConfig()
        qmlRegisterSingletonInstance(
            userconfig.HostConfig, "OmaHost", 1, 0, "HostConfig", cls.config
        )
        cls.engine = QQmlEngine()
        cls.engine.addImportPath(str(ROOT / "host/qml"))
        cls.warnings = []
        cls.engine.warnings.connect(
            lambda errors: cls.warnings.extend(e.toString() for e in errors)
        )
        scaffold = Path(ISOLATED.name) / "FormWindow.qml"
        scaffold.write_text(
            "import QtQuick\nimport QtQuick.Window\n"
            f'import "{(ROOT / "plugin/ui").as_uri()}" as UI\n'
            "Window { width: 480; height: 300; visible: true\n"
            'UI.ExtensionForm { objectName: "form"; anchors.fill: parent } }\n'
        )
        cls.component = QQmlComponent(cls.engine, QUrl.fromLocalFile(str(scaffold)))
        cls.window = cls.component.create()
        if cls.window is None:
            raise AssertionError(
                "\n".join(e.toString() for e in cls.component.errors())
            )
        cls.form = cls.window.findChild(QObject, "form")
        cls.engine.globalObject().setProperty("form", cls.engine.newQObject(cls.form))
        cls.edits, cls.submits, cls.cancels = [], [], []
        cls.form.fieldEdited.connect(lambda key, value: cls.edits.append((key, value)))
        cls.form.submitted.connect(lambda value: cls.submits.append(value))
        cls.form.cancelled.connect(lambda: cls.cancels.append(True))
        cls.window.requestActivate()
        QTest.qWait(30)

    @classmethod
    def tearDownClass(cls):
        cls.window.close()
        cls.window.deleteLater()
        cls.app.processEvents()

    def js(self, code):
        result = self.engine.evaluate(code)
        self.assertFalse(result.isError(), result.toString())
        self.app.processEvents()
        return result.toVariant()

    def setUp(self):
        self.js("form.fields = []; form.values = ({})")
        self.fields = [
            {
                "id": "name",
                "type": "TextField",
                "title": "Name",
                "placeholder": "Your name",
            },
            {"id": "secret", "type": "PasswordField", "title": "Secret"},
            {"id": "notes", "type": "TextArea", "title": "Notes"},
            {"id": "enabled", "type": "Checkbox", "title": "Enabled", "value": False},
            {
                "id": "choice",
                "type": "Dropdown",
                "title": "Choice",
                "value": "a",
                "options": [
                    {"title": "Alpha", "value": "a"},
                    {"title": "Beta", "value": "b"},
                ],
            },
        ]
        self.set_fields()
        self.edits.clear()
        self.submits.clear()
        self.cancels.clear()

    def tearDown(self):
        self.assertEqual(self.warnings, [])

    def set_fields(self):
        self.js("form.fields = " + json.dumps(self.fields))

    def control(self, key):
        item = self.find_item("formField:" + key)
        self.assertIsNotNone(item, key)
        return item

    def find_item(self, name):
        def visit(item):
            if item.objectName() == name:
                return item
            for child in item.childItems():
                found = visit(child)
                if found is not None:
                    return found
            return None

        return visit(self.form)

    def focus(self, key):
        self.control(key).forceActiveFocus()
        self.app.processEvents()

    def type_text(self, key, text):
        self.focus(key)
        QTest.keyClick(self.window, Qt.Key_A, Qt.ControlModifier)
        self.keys(text)
        self.app.processEvents()

    def keys(self, text):
        for char in text:
            QTest.keyClick(self.window, char)

    def test_native_editing_password_tab_dropdown_and_submit(self):
        self.js("form.focusFirst()")
        self.assertTrue(self.control("name").property("activeFocus"))
        self.keys("Ada")
        QTest.keyClick(self.window, Qt.Key_Tab)
        self.assertTrue(self.control("secret").property("activeFocus"))
        self.keys("private")
        self.engine.globalObject().setProperty(
            "passwordInput", self.engine.newQObject(self.control("secret"))
        )
        self.assertEqual(self.js("passwordInput.echoMode"), 2)
        self.assertNotEqual(self.control("secret").property("displayText"), "private")
        QTest.keyClick(self.window, Qt.Key_Tab)
        self.assertTrue(self.control("notes").property("activeFocus"))
        self.keys("line one")
        QTest.keyClick(self.window, Qt.Key_Return)
        self.keys("line two")
        QTest.keyClick(self.window, Qt.Key_Tab)
        self.assertTrue(self.control("enabled").property("activeFocus"))
        QTest.keyClick(self.window, Qt.Key_Space)
        QTest.keyClick(self.window, Qt.Key_Tab)
        self.assertTrue(self.control("choice").property("activeFocus"))
        QTest.keyClick(self.window, Qt.Key_Down)
        self.assertEqual(self.control("choice").property("currentValue"), "b")
        QTest.keyClick(self.window, Qt.Key_Return, Qt.ControlModifier)
        self.assertEqual(
            self.submits,
            [
                {
                    "name": "Ada",
                    "secret": "private",
                    "notes": "line one\nline two",
                    "enabled": True,
                    "choice": "b",
                }
            ],
        )
        QTest.keyClick(self.window, Qt.Key_Escape)
        self.assertEqual(len(self.cancels), 1)
        self.focus("notes")
        QTest.keyClick(self.window, Qt.Key_Backtab, Qt.ShiftModifier)
        self.assertTrue(self.control("secret").property("activeFocus"))
        self.focus("notes")
        QTest.keyClick(self.window, Qt.Key_Return, Qt.ControlModifier)
        self.assertEqual(len(self.submits), 2)
        self.assertEqual(self.submits[1]["notes"], "line one\nline two")
        before = len(self.edits)
        self.js('form.values = ({enabled: true, choice: "b"})')
        self.js('form.values = ({enabled: false, choice: "a"})')
        self.assertFalse(self.control("enabled").property("checked"))
        self.assertEqual(self.control("choice").property("currentValue"), "a")
        self.assertEqual(len(self.edits), before)
        self.assertFalse(self.window.grabWindow().isNull())

    def test_metadata_reorder_and_controlled_updates_do_not_echo_or_reset(self):
        self.type_text("name", "local")
        self.type_text("notes", "draft")
        count = len(self.edits)
        self.fields[0]["title"] = "Renamed"
        self.fields[0]["error"] = "Name is invalid"
        self.fields.reverse()
        self.set_fields()
        self.assertEqual(self.control("name").property("text"), "local")
        self.assertEqual(self.control("notes").property("text"), "draft")
        self.assertEqual(len(self.edits), count)
        error = self.find_item("formError:name")
        self.assertEqual(error.property("text"), "Name is invalid")
        self.assertTrue(error.property("visible"))
        self.js("form.submit()")
        self.assertEqual(self.submits, [])
        self.assertTrue(self.control("name").property("activeFocus"))
        self.focus("notes")
        self.js('form.values = ({name: "remote", notes: "server"})')
        self.assertEqual(self.control("notes").property("text"), "server")
        self.assertEqual(len(self.edits), count)
        self.type_text("notes", "new draft")
        count = len(self.edits)
        self.js('form.values = ({name: "remote", notes: "server"})')
        self.assertEqual(self.control("notes").property("text"), "new draft")
        self.assertEqual(len(self.edits), count)
        self.fields = [f for f in self.fields if f["id"] != "secret"]
        for field in self.fields:
            field.pop("error", None)
        self.set_fields()
        self.js("form.submit()")
        self.assertNotIn("secret", self.submits[0])
        self.assertEqual(self.submits[0]["notes"], "new draft")

    def test_field_value_updates_and_unsupported_controls(self):
        self.type_text("name", "local")
        self.fields[0]["value"] = "controlled"
        before = len(self.edits)
        self.set_fields()
        self.assertEqual(self.control("name").property("text"), "controlled")
        self.assertEqual(len(self.edits), before)
        self.fields.append({"id": "date", "type": "DatePicker", "title": "Date"})
        self.set_fields()
        self.assertIn(
            "Unsupported form control",
            self.find_item("formError:date").property("text"),
        )
        self.js("form.submit()")
        self.assertEqual(self.submits, [])


if __name__ == "__main__":
    unittest.main()
