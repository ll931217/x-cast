import QtQuick
import qs.Commons
import qs.Commons as Commons

// A labelled text field that stages changes; persistence belongs to the page.
Item {
  id: field
  property string label: ""
  property string value: ""
  property string placeholder: ""
  property string hint: ""
  property bool numeric: false
  signal edited(string value)
  signal focusRequested(var item, var input)
  implicitHeight: caption.implicitHeight + 6 + box.height + (hintText.visible ? hintText.implicitHeight + 6 : 0)

  Text {
    id: caption
    width: parent.width
    text: field.label
    textFormat: Text.PlainText
    color: Commons.Color.menu.text
    font.family: Style.font.menuFamily
    font.pixelSize: Style.font.bodySmall
    elide: Text.ElideRight
  }
  Rectangle {
    id: box
    anchors.top: caption.bottom
    anchors.topMargin: 6
    width: parent.width
    height: Math.max(32, Style.font.body + 14)
    radius: 5
    color: Util.alpha(Commons.Color.menu.text, 0.05)
    border.width: 1
    border.color: input.activeFocus ? Commons.Color.menu.selectedText : Util.alpha(Commons.Color.menu.text, 0.18)
    Text {
      anchors.fill: input
      visible: !input.text && !input.activeFocus
      text: field.placeholder
      textFormat: Text.PlainText
      verticalAlignment: Text.AlignVCenter
      elide: Text.ElideRight
      color: Commons.Color.menu.text
      opacity: 0.4
      font: input.font
    }
    TextInput {
      id: input
      objectName: field.objectName ? field.objectName + "Input" : ""
      anchors.fill: parent
      anchors.leftMargin: 10
      anchors.rightMargin: 10
      text: field.value
      verticalAlignment: TextInput.AlignVCenter
      selectByMouse: true
      activeFocusOnTab: true
      clip: true
      color: Commons.Color.menu.text
      selectionColor: Commons.Color.menu.selectedBackground
      selectedTextColor: Commons.Color.menu.selectedText
      font.family: Style.font.menuFamily
      font.pixelSize: Style.font.body
      inputMethodHints: field.numeric ? Qt.ImhDigitsOnly : Qt.ImhNone
      Accessible.name: field.label
      onTextEdited: field.edited(text)
      onActiveFocusChanged: if (activeFocus) field.focusRequested(field, input)
    }
  }
  Text {
    id: hintText
    anchors.top: box.bottom
    anchors.topMargin: 6
    width: parent.width
    text: field.hint
    textFormat: Text.PlainText
    visible: text.length > 0
    wrapMode: Text.WordWrap
    color: Commons.Color.menu.text
    opacity: 0.55
    font.family: Style.font.menuFamily
    font.pixelSize: Style.font.caption
  }
}
