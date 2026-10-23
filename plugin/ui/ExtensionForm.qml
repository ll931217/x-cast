import QtQuick
import QtQuick.Controls
import qs.Commons as Commons

// Host values are inputs, never mutated; local edits survive metadata refreshes.
FocusScope {
  id: form
  property var fields: []
  property var values: ({})
  readonly property var currentValues: _draft
  property var _draft: ({})
  property var _hostValues: ({})
  signal fieldEdited(string id, var value)
  signal submitted(var values)
  signal cancelled()
  clip: true
  implicitHeight: column.implicitHeight

  function supported(type) {
    return ["TextField", "PasswordField", "TextArea", "Checkbox", "Dropdown"].indexOf(type) >= 0;
  }
  function reconcile() {
    var next = {}, host = {};
    for (var i = 0; i < fields.length; i++) {
      var f = fields[i], key = f.id;
      var incoming = Object.prototype.hasOwnProperty.call(values || {}, key) ? values[key] : f.value;
      if (incoming === undefined) incoming = f.type === "Checkbox" ? false : "";
      host[key] = incoming;
      next[key] = !Object.prototype.hasOwnProperty.call(_draft, key) || _hostValues[key] !== incoming ? incoming : _draft[key];
    }
    _hostValues = host;
    _draft = next;
  }
  function edit(key, value) {
    if (_draft[key] === value) return;
    var next = Object.assign({}, _draft);
    next[key] = value;
    _draft = next;
    fieldEdited(key, value);
  }
  function focusFirst() {
    if (rows.count) rows.itemAt(0).focusInput();
  }
  function submit() {
    for (var i = 0; i < fields.length; i++) {
      if (fields[i].error || !supported(fields[i].type)) {
        rows.itemAt(i).focusInput();
        return;
      }
    }
    submitted(Object.assign({}, _draft));
  }
  onFieldsChanged: reconcile()
  onValuesChanged: reconcile()
  Component.onCompleted: reconcile()
  Keys.priority: Keys.BeforeItem
  Keys.onPressed: event => handleKey(event)
  function handleKey(event) {
    if (event.key === Qt.Key_Escape) {
      cancelled(); event.accepted = true;
    } else if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && (event.modifiers & Qt.ControlModifier)) {
      submit(); event.accepted = true;
    }
  }

  ScrollView {
    id: scroll
    anchors.fill: parent
    contentWidth: availableWidth
    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
    Column {
      id: column
      width: scroll.availableWidth
      spacing: 14
      Repeater {
        id: rows
        model: form.fields.length
        delegate: Column {
          id: row
          required property int index
          readonly property var field: form.fields[index]
          readonly property string kind: field.type || ""
          readonly property string error: form.supported(kind) ? (field.error || "") : "Unsupported form control: " + kind
          width: column.width
          spacing: 5
          function focusInput() {
            if (input.item) {
              var target = input.item.item || input.item;
              target.forceActiveFocus(Qt.TabFocusReason);
            }
          }
          function reveal() {
            var y = mapToItem(column, 0, 0).y;
            var flick = scroll.contentItem;
            if (y < flick.contentY) flick.contentY = y;
            else if (y + height > flick.contentY + scroll.height)
              flick.contentY = Math.min(y + height - scroll.height, Math.max(0, column.height - scroll.height));
          }
          Text {
            width: parent.width
            text: row.field.title || row.field.id
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            color: Commons.Color.menu.text
            font.family: Commons.Style.font.menuFamily
            font.pixelSize: Commons.Style.font.bodySmall
          }
          Loader {
            id: input
            width: parent.width
            sourceComponent: row.kind === "Checkbox" ? checkbox : row.kind === "Dropdown" ? dropdown : form.supported(row.kind) ? textControl : null
          }
          Text {
            objectName: "formError:" + row.field.id
            width: parent.width
            visible: text.length > 0
            text: row.error
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            color: Commons.Color.menu.error
            font.family: Commons.Style.font.menuFamily
            font.pixelSize: Commons.Style.font.caption
            Accessible.role: Accessible.StaticText
            Accessible.name: text
          }
          Component {
            id: textControl
            Loader {
              id: editor
              readonly property var value: form._draft[row.field.id]
              property bool syncing: false
              sourceComponent: row.kind === "TextArea" ? multiline : singleline
              function sync() {
                if (!item) return;
                var text = value === undefined ? "" : String(value);
                if (item.text === text) return;
                syncing = true;
                item.text = text;
                syncing = false;
              }
              onLoaded: sync()
              onValueChanged: sync()
              Component {
                id: singleline
                TextField {
                  Keys.onPressed: event => form.handleKey(event)
                  objectName: "formField:" + row.field.id
                  width: editor.width
                  placeholderText: row.field.placeholder || ""
                  echoMode: row.kind === "PasswordField" ? TextInput.Password : TextInput.Normal
                  inputMethodHints: row.kind === "PasswordField" ? Qt.ImhSensitiveData | Qt.ImhNoPredictiveText : Qt.ImhNone
                  selectByMouse: true
                  activeFocusOnTab: true
                  color: Commons.Color.menu.text
                  placeholderTextColor: Commons.Util.alpha(Commons.Color.menu.text, 0.45)
                  selectionColor: Commons.Color.menu.selectedBackground
                  selectedTextColor: Commons.Color.menu.selectedText
                  font.family: Commons.Style.font.menuFamily
                  font.pixelSize: Commons.Style.font.body
                  Accessible.name: row.field.title || row.field.id
                  Accessible.description: row.error
                  onTextEdited: form.edit(row.field.id, text)
                  onActiveFocusChanged: if (activeFocus) row.reveal()
                  background: Rectangle {
                    radius: 5
                    color: Commons.Util.alpha(Commons.Color.menu.text, 0.05)
                    border.color: row.error ? Commons.Color.menu.error : parent.activeFocus ? Commons.Color.menu.selectedText : Commons.Color.menu.border
                    implicitHeight: Math.max(36, Commons.Style.font.body + 18)
                  }
                }
              }
              Component {
                id: multiline
                TextArea {
                  Keys.onPressed: event => form.handleKey(event)
                  objectName: "formField:" + row.field.id
                  width: editor.width
                  height: Math.max(100, implicitHeight)
                  placeholderText: row.field.placeholder || ""
                  wrapMode: TextEdit.Wrap
                  selectByMouse: true
                  activeFocusOnTab: true
                  tabStopDistance: 40
                  color: Commons.Color.menu.text
                  placeholderTextColor: Commons.Util.alpha(Commons.Color.menu.text, 0.45)
                  selectionColor: Commons.Color.menu.selectedBackground
                  selectedTextColor: Commons.Color.menu.selectedText
                  font.family: Commons.Style.font.menuFamily
                  font.pixelSize: Commons.Style.font.body
                  Accessible.name: row.field.title || row.field.id
                  Accessible.description: row.error
                  onTextChanged: if (activeFocus && !editor.syncing) form.edit(row.field.id, text)
                  onActiveFocusChanged: if (activeFocus) row.reveal()
                  Keys.onTabPressed: event => { nextItemInFocusChain().forceActiveFocus(Qt.TabFocusReason); event.accepted = true; }
                  Keys.onBacktabPressed: event => { nextItemInFocusChain(false).forceActiveFocus(Qt.BacktabFocusReason); event.accepted = true; }
                  background: Rectangle {
                    radius: 5
                    color: Commons.Util.alpha(Commons.Color.menu.text, 0.05)
                    border.color: row.error ? Commons.Color.menu.error : parent.activeFocus ? Commons.Color.menu.selectedText : Commons.Color.menu.border
                  }
                }
              }
            }
          }
          Component {
            id: checkbox
            CheckBox {
              Keys.onPressed: event => form.handleKey(event)
              objectName: "formField:" + row.field.id
              checked: Boolean(form._draft[row.field.id])
              text: row.field.placeholder || row.field.title || row.field.id
              font.family: Commons.Style.font.menuFamily
              font.pixelSize: Commons.Style.font.body
              palette.windowText: Commons.Color.menu.text
              palette.highlight: Commons.Color.menu.selectedText
              Accessible.name: row.field.title || row.field.id
              Accessible.description: row.error
              onToggled: form.edit(row.field.id, checked)
              onActiveFocusChanged: if (activeFocus) row.reveal()
            }
          }
          Component {
            id: dropdown
            ComboBox {
              Keys.onPressed: event => form.handleKey(event)
              objectName: "formField:" + row.field.id
              model: row.field.options || []
              textRole: "title"
              valueRole: "value"
              currentIndex: {
                for (var i = 0; i < count; i++)
                  if (model[i].value === form._draft[row.field.id]) return i;
                return -1;
              }
              displayText: currentIndex < 0 ? (row.field.placeholder || "Select…") : currentText
              font.family: Commons.Style.font.menuFamily
              font.pixelSize: Commons.Style.font.body
              palette.button: Commons.Color.menu.background
              palette.buttonText: Commons.Color.menu.text
              palette.text: Commons.Color.menu.text
              palette.base: Commons.Color.menu.background
              palette.highlight: Commons.Color.menu.selectedBackground
              palette.highlightedText: Commons.Color.menu.selectedText
              Accessible.name: row.field.title || row.field.id
              Accessible.description: row.error
              onActivated: form.edit(row.field.id, currentValue)
              onActiveFocusChanged: if (activeFocus) row.reveal()
            }
          }
        }
      }
    }
  }
}
