import QtQuick
import OmaHost
import qs.Commons
import qs.Commons as Commons

Item {
  id: page
  required property var backend
  property var themeData: null
  property var draft: ({})
  property var changes: ({})
  property var previewValues: ({})
  property string previewError: ""
  property string pendingPreset: ""
  property string draftPreset: ""
  property string error: ""
  property string status: ""
  property bool externalChange: false
  property bool saving: false
  readonly property bool dirty: pendingPreset.length > 0 || Object.keys(changes).length > 0
  readonly property color fg: Commons.Color.menu.text
  readonly property var colorFields: [
    { key: "background", title: "Background" }, { key: "text", title: "Text" },
    { key: "selectedText", title: "Accent" }, { key: "selectedBackground", title: "Selection" },
    { key: "border", title: "Border" }, { key: "error", title: "Error" }
  ]
  readonly property var sizeFields: [
    { key: "caption", title: "Caption" }, { key: "bodySmall", title: "Small text" },
    { key: "body", title: "Body" }, { key: "title", title: "Title" }, { key: "heading", title: "Heading" }
  ]

  function clone(value) { return JSON.parse(JSON.stringify(value)) }
  function accept(data) {
    page.themeData = data
    page.draft = clone(data.values)
    page.previewValues = clone(data.values)
    page.previewError = ""
    previewTimer.stop()
    page.draftPreset = data.preset
    page.pendingPreset = ""
    page.changes = ({})
    page.externalChange = false
    page.error = ""
  }
  function reload() {
    var result = page.backend.callSync("settings.getThemeSettings", null)
    if (result.ok) { page.accept(result.data); page.status = "" }
    else page.error = result.error
  }
  function choosePreset(preset) {
    var next = clone(page.draft)
    next.colors = clone(preset.colors)
    next.fromAlacritty = ""
    var patch = clone(page.changes)
    delete patch.colors
    delete patch.fromAlacritty
    page.draft = next
    page.changes = patch
    page.pendingPreset = preset.id
    page.draftPreset = preset.id
    page.previewValues = clone(next)
    page.error = ""
    page.status = ""
    previewTimer.restart()
  }
  function setField(section, key, value, numeric) {
    var next = clone(page.draft)
    var patch = clone(page.changes)
    var stored = numeric && /^\d+$/.test(value) ? Number(value) : value
    if (section) {
      next[section][key] = value
      if (!patch[section]) patch[section] = ({})
      patch[section][key] = stored
    } else {
      next[key] = value
      patch[key] = stored
    }
    page.draft = next
    page.changes = patch
    if (section === "colors") page.draftPreset = next.fromAlacritty ? "alacritty" : "custom"
    if (key === "fromAlacritty") page.draftPreset = value ? "alacritty" : "custom"
    page.status = ""
    page.error = ""
    page.previewError = ""
    previewTimer.restart()
  }
  function request() {
    var value = { revision: page.themeData.revision, patch: page.changes }
    if (page.pendingPreset) value.preset = page.pendingPreset
    return value
  }
  function updatePreview() {
    if (!page.themeData || !page.dirty) return
    var result = page.backend.callSync("settings.previewThemeSettings", page.request())
    if (result.ok) {
      page.previewValues = result.data.values
      var next = clone(page.draft)
      next.colors = clone(result.data.values.colors)
      page.draft = next
      page.previewError = ""
    } else page.previewError = result.error
  }
  function apply() {
    if (!page.themeData || !page.dirty || page.saving) return
    page.saving = true
    var result = page.backend.callSync("settings.updateThemeSettings", page.request())
    page.saving = false
    if (result.ok) { page.accept(result.data); page.status = "Saved to theme.yaml" }
    else { page.error = result.error; page.status = "" }
  }
  function previewColor(key) {
    var value = page.previewValues.colors ? page.previewValues.colors[key] : ""
    return typeof value === "string" && /^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$/.test(value)
      ? value : (page.themeData ? page.themeData.values.colors[key] : "#1a1b26")
  }
  function previewSize(key, fallback, section) {
    var source = section ? page.previewValues[section] : page.previewValues
    var value = source ? Number(source[key]) : fallback
    return isFinite(value) && value >= 0 ? value : fallback
  }
  function reveal(item, focused) {
    if (!page.visible || scroll.height <= 0) return
    if (focused && item.height > scroll.height - 16) item = focused
    var top = item.mapToItem(scroll.contentItem, 0, 0).y
    var next = scroll.contentY
    if (top < next + 8) next = top - 8
    else if (top + item.height > next + scroll.height - 8) next = top + item.height - scroll.height + 8
    scroll.contentY = Math.max(0, Math.min(scroll.contentHeight - scroll.height, next))
  }
  Timer { id: previewTimer; interval: 150; onTriggered: page.updatePreview() }
  Component.onCompleted: reload()
  onVisibleChanged: if (visible && !dirty) reload()
  Connections {
    target: HostConfig
    function onThemeChanged() {
      if (page.saving) return
      if (page.dirty) page.externalChange = true
      else page.reload()
    }
  }

  Flickable {
    id: scroll
    objectName: "themeScroll"
    anchors.top: parent.top
    anchors.left: parent.left
    anchors.right: parent.right
    anchors.bottom: footer.top
    anchors.bottomMargin: 14
    contentWidth: width
    contentHeight: content.implicitHeight
    clip: true
    boundsBehavior: Flickable.StopAtBounds
    Column {
      id: content
      width: scroll.width - 10
      spacing: 18

      Text {
        width: parent.width
        text: "Choose a palette, then adjust its details. Apply saves your changes and updates every window."
        textFormat: Text.PlainText
        wrapMode: Text.WordWrap
        color: page.fg
        opacity: 0.6
        font.family: Style.font.menuFamily
        font.pixelSize: Style.font.bodySmall
      }
      Text {
        width: parent.width
        visible: !page.themeData && !page.error
        text: "Loading theme settings…"
        textFormat: Text.PlainText
        color: page.fg
        font.family: Style.font.menuFamily
        font.pixelSize: Style.font.body
      }
      Grid {
        id: palettes
        width: parent.width
        columns: width >= 440 ? 2 : 1
        spacing: 10
        Repeater {
          model: page.themeData ? page.themeData.presets : []
          delegate: Rectangle {
            id: presetCard
            required property var modelData
            objectName: "themePreset_" + modelData.id
            readonly property bool chosen: page.draftPreset === modelData.id
            width: (palettes.width - (palettes.columns - 1) * palettes.spacing) / palettes.columns
            height: 78
            radius: 6
            color: modelData.colors.background
            border.width: chosen || activeFocus ? 2 : 1
            border.color: chosen || activeFocus ? Commons.Color.menu.selectedText : Util.alpha(page.fg, 0.20)
            activeFocusOnTab: true
            onActiveFocusChanged: if (activeFocus) page.reveal(presetCard)
            Accessible.role: Accessible.RadioButton
            Accessible.name: modelData.title
            Accessible.checkable: true
            Accessible.checked: chosen
            Keys.onReturnPressed: page.choosePreset(modelData)
            Keys.onSpacePressed: page.choosePreset(modelData)
            Text {
              anchors.left: parent.left
              anchors.top: parent.top
              anchors.margins: 12
              anchors.right: chosenMarker.left
              anchors.rightMargin: 6
              elide: Text.ElideRight
              text: presetCard.modelData.title
              textFormat: Text.PlainText
              color: presetCard.modelData.colors.text
              font.family: Style.font.menuFamily
              font.pixelSize: Math.min(Style.font.bodySmall, 18)
            }
            Text {
              id: chosenMarker
              anchors.top: parent.top
              anchors.right: parent.right
              anchors.margins: 12
              text: presetCard.chosen ? "Selected" : ""
              textFormat: Text.PlainText
              color: presetCard.modelData.colors.selectedText
              font.family: Style.font.menuFamily
              font.pixelSize: Math.min(Style.font.caption, 14)
            }
            Row {
              anchors.left: parent.left
              anchors.bottom: parent.bottom
              anchors.margins: 12
              spacing: 5
              Repeater {
                model: ["text", "selectedText", "selectedBackground", "border", "error"]
                delegate: Rectangle {
                  required property string modelData
                  width: 22
                  height: 9
                  radius: 2
                  color: presetCard.modelData.colors[modelData]
                }
              }
            }
            MouseArea {
              anchors.fill: parent
              cursorShape: Qt.PointingHandCursor
              onClicked: { presetCard.forceActiveFocus(); page.choosePreset(presetCard.modelData) }
            }
          }
        }
      }

      Rectangle {
        width: parent.width
        height: previewContent.implicitHeight + 24 + 2 * page.previewSize("gap", 10)
        color: Util.alpha(page.fg, 0.04)
        radius: 6
        Rectangle {
          objectName: "themePreviewCard"
          anchors.fill: parent
          anchors.margins: page.previewSize("gap", 10)
          radius: page.previewSize("cornerRadius", 8)
          color: page.previewColor("background")
          border.width: 1
          border.color: page.previewColor("border")
          Column {
            id: previewContent
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: 12
            spacing: 10
            Text {
              width: parent.width
              text: "PREVIEW"
              textFormat: Text.PlainText
              elide: Text.ElideRight
              color: page.previewColor("text")
              opacity: 0.55
              font.family: page.previewValues.font ? page.previewValues.font.family : Style.font.menuFamily
              font.pixelSize: page.previewSize("caption", 12, "font")
              font.letterSpacing: 1
            }
            Text {
              objectName: "themePreviewHeading"
              width: parent.width
              text: "Search for apps and commands…"
              textFormat: Text.PlainText
              elide: Text.ElideRight
              color: page.previewColor("text")
              font.family: page.previewValues.font ? page.previewValues.font.family : Style.font.menuFamily
              font.pixelSize: page.previewSize("heading", 20, "font")
            }
            Rectangle {
              width: parent.width
              height: Math.max(28, page.previewSize("body", 14, "font") + 14)
              radius: 4
              color: page.previewColor("selectedBackground")
              Text {
                objectName: "themePreviewBody"
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.margins: 9
                anchors.verticalCenter: parent.verticalCenter
                text: "Open Settings"
                textFormat: Text.PlainText
                elide: Text.ElideRight
                color: page.previewColor("selectedText")
                font.family: page.previewValues.font ? page.previewValues.font.family : Style.font.menuFamily
                font.pixelSize: page.previewSize("body", 14, "font")
              }
            }
          }
        }
      }

      Column {
        width: parent.width
        spacing: 10
        Text {
          text: "Colors"
          textFormat: Text.PlainText
          color: page.fg
          font.family: Style.font.menuFamily
          font.pixelSize: Style.font.body
          font.bold: true
        }
        Grid {
          id: colorsGrid
          width: parent.width
          columns: width >= 360 ? 2 : 1
          columnSpacing: 14
          rowSpacing: 10
          Repeater {
            model: page.colorFields
            delegate: ThemeField {
              required property var modelData
              objectName: "themeColor_" + modelData.key
              width: (colorsGrid.width - (colorsGrid.columns - 1) * colorsGrid.columnSpacing) / colorsGrid.columns
              label: modelData.title
              value: page.draft.colors ? String(page.draft.colors[modelData.key]) : ""
              placeholder: "#rrggbb"
              enabled: !!page.themeData
              onFocusRequested: function(item, input) { page.reveal(item, input) }
              onEdited: function(value) { page.setField("colors", modelData.key, value, false) }
            }
          }
        }
        Text {
          width: parent.width
          text: "Use #rgb, #rrggbb or #aarrggbb. Explicit colors override an imported palette."
          textFormat: Text.PlainText
          wrapMode: Text.WordWrap
          color: page.fg
          opacity: 0.55
          font.family: Style.font.menuFamily
          font.pixelSize: Style.font.caption
        }
      }
      Column {
        width: parent.width
        spacing: 12
        Text {
          text: "Fonts and layout"
          textFormat: Text.PlainText
          color: page.fg
          font.family: Style.font.menuFamily
          font.pixelSize: Style.font.body
          font.bold: true
        }
        ThemeField {
          objectName: "themeFontFamily"
          width: parent.width
          label: "Text font"
          value: page.draft.font ? page.draft.font.family : ""
          enabled: !!page.themeData
          onFocusRequested: function(item, input) { page.reveal(item, input) }
          onEdited: function(value) { page.setField("font", "family", value, false) }
        }
        ThemeField {
          objectName: "themeIconFamily"
          width: parent.width
          label: "Icon font"
          value: page.draft.font ? page.draft.font.iconFamily : ""
          hint: "Use an installed Nerd Font for launcher icons."
          enabled: !!page.themeData
          onFocusRequested: function(item, input) { page.reveal(item, input) }
          onEdited: function(value) { page.setField("font", "iconFamily", value, false) }
        }
        Grid {
          id: sizeGrid
          width: parent.width
          columns: width >= 360 ? 3 : 2
          columnSpacing: 12
          rowSpacing: 10
          Repeater {
            model: page.sizeFields
            delegate: ThemeField {
              required property var modelData
              objectName: "themeSize_" + modelData.key
              width: (sizeGrid.width - (sizeGrid.columns - 1) * sizeGrid.columnSpacing) / sizeGrid.columns
              label: modelData.title + " (px)"
              value: page.draft.font ? String(page.draft.font[modelData.key]) : ""
              numeric: true
              enabled: !!page.themeData
              onFocusRequested: function(item, input) { page.reveal(item, input) }
              onEdited: function(value) { page.setField("font", modelData.key, value, true) }
            }
          }
          ThemeField {
            objectName: "themeCornerRadius"
            width: (sizeGrid.width - (sizeGrid.columns - 1) * sizeGrid.columnSpacing) / sizeGrid.columns
            label: "Corner radius (px)"
            value: page.draft.cornerRadius === undefined ? "" : String(page.draft.cornerRadius)
            numeric: true
            enabled: !!page.themeData
            onFocusRequested: function(item, input) { page.reveal(item, input) }
            onEdited: function(value) { page.setField("", "cornerRadius", value, true) }
          }
          ThemeField {
            objectName: "themeGap"
            width: (sizeGrid.width - (sizeGrid.columns - 1) * sizeGrid.columnSpacing) / sizeGrid.columns
            label: "Screen gap (px)"
            value: page.draft.gap === undefined ? "" : String(page.draft.gap)
            numeric: true
            enabled: !!page.themeData
            onFocusRequested: function(item, input) { page.reveal(item, input) }
            onEdited: function(value) { page.setField("", "gap", value, true) }
          }
        }
        Text {
          width: parent.width
          text: "Font sizes: 8–48 px. Corner radius: 0–32 px. Screen gap: 0–64 px."
          textFormat: Text.PlainText
          wrapMode: Text.WordWrap
          color: page.fg
          opacity: 0.55
          font.family: Style.font.menuFamily
          font.pixelSize: Style.font.caption
        }
      }
      ThemeField {
        objectName: "themeAlacrittyPath"
        width: parent.width
        label: "Follow an Alacritty theme (optional)"
        value: page.draft.fromAlacritty || ""
        placeholder: "~/.config/alacritty/theme.toml"
        hint: "A new file replaces color overrides after Apply; fonts and layout stay. Clear the path to stop following it."
        enabled: !!page.themeData
        onFocusRequested: function(item, input) { page.reveal(item, input) }
        onEdited: function(value) { page.setField("", "fromAlacritty", value, false) }
      }
    }
  }
  Rectangle {
    anchors.top: scroll.top
    anchors.topMargin: scroll.visibleArea.yPosition * scroll.height
    anchors.right: parent.right
    width: 3
    height: Math.max(20, scroll.visibleArea.heightRatio * scroll.height)
    radius: 2
    color: Util.alpha(page.fg, 0.25)
    visible: scroll.contentHeight > scroll.height
  }
  Column {
    id: footer
    anchors.left: parent.left
    anchors.right: parent.right
    anchors.bottom: parent.bottom
    spacing: 8
    Text {
      objectName: "themeFeedback"
      width: parent.width
      visible: text.length > 0
      text: page.error || page.previewError || (page.externalChange ? "The theme changed outside this window. Reload before applying; this discards your draft." : page.status)
      textFormat: Text.PlainText
      wrapMode: Text.WordWrap
      maximumLineCount: 3
      elide: Text.ElideRight
      color: page.error || page.previewError || page.externalChange ? Commons.Color.menu.error : page.fg
      font.family: Style.font.menuFamily
      // Keep recovery messages usable even with an oversized theme font.
      font.pixelSize: Math.min(Style.font.bodySmall, 16)
    }
    Text {
      width: parent.width
      visible: page.dirty
      text: "Unsaved changes"
      textFormat: Text.PlainText
      elide: Text.ElideRight
      color: page.fg
      opacity: 0.55
      font.family: Style.font.menuFamily
      font.pixelSize: Math.min(Style.font.caption, 14)
    }
    Flow {
      width: parent.width
      spacing: 8
      SettingsButton {
        width: Math.min(implicitWidth, parent.width)
        objectName: "applyThemeButton"
        text: page.saving ? "Saving…" : "Apply theme"
        primary: true
        enabled: page.dirty && !page.saving && !page.externalChange
        onClicked: page.apply()
      }
      SettingsButton {
        width: Math.min(implicitWidth, parent.width)
        objectName: "discardThemeButton"
        text: page.externalChange || !page.themeData ? "Reload" : "Discard changes"
        enabled: page.dirty || page.externalChange || !page.themeData
        onClicked: page.reload()
      }
    }
  }
}
