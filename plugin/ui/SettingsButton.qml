import QtQuick
import qs.Commons
import qs.Commons as Commons

Rectangle {
  id: button
  property string text: ""
  property bool primary: false
  signal clicked()
  implicitWidth: label.implicitWidth + 26
  implicitHeight: Math.max(32, label.implicitHeight + 14)
  radius: 5
  activeFocusOnTab: enabled
  opacity: enabled ? 1 : 0.4
  color: primary ? Util.alpha(Commons.Color.menu.selectedText, mouse.pressed ? 0.32 : 0.20)
                 : Util.alpha(Commons.Color.menu.text, mouse.pressed ? 0.14 : mouse.containsMouse ? 0.10 : 0.06)
  border.width: 1
  border.color: activeFocus ? Commons.Color.menu.selectedText : Util.alpha(Commons.Color.menu.text, 0.16)
  Accessible.role: Accessible.Button
  Accessible.name: text
  Keys.onReturnPressed: clicked()
  Keys.onSpacePressed: clicked()
  Text {
    id: label
    anchors.centerIn: parent
    width: Math.max(0, parent.width - 26)
    horizontalAlignment: Text.AlignHCenter
    elide: Text.ElideRight
    text: button.text
    textFormat: Text.PlainText
    color: Commons.Color.menu.text
    font.family: Style.font.menuFamily
    // Stable settings chrome; the preview still renders the requested theme size.
    font.pixelSize: Math.min(Style.font.bodySmall, 18)
  }
  MouseArea {
    id: mouse
    anchors.fill: parent
    hoverEnabled: true
    cursorShape: Qt.PointingHandCursor
    onClicked: { button.forceActiveFocus(); button.clicked() }
  }
}
