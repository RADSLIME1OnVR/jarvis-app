// One setting: what it is on the left, and the control for it on the right or below.
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic

Rectangle {
    id: row
    property var look
    property var setting
    readonly property bool wide: setting.kind === "long"
    property bool first: false
    function keep(value) { row.setting.name === "place" || row.setting.name === "size" ? jarvis.arrange(row.setting.name, value) : jarvis.set(row.setting.name, value) }
    color: "transparent"
    Rectangle { visible: !row.first; width: parent.width - 32; x: 16; height: 1; color: row.look.line; opacity: 0.6 }
    implicitHeight: grid.implicitHeight + 26

    GridLayout {
        id: grid
        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: 16 }
        columns: row.wide ? 1 : 2
        columnSpacing: 20; rowSpacing: 10
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 2
            Text { text: row.setting.label; color: row.look.text; font.pixelSize: 15; Layout.fillWidth: true; wrapMode: Text.Wrap }
            Text { visible: text !== ""; text: row.setting.help; color: row.look.dim; font.pixelSize: 13; Layout.fillWidth: true; wrapMode: Text.Wrap }
        }
        Loader {
            Layout.alignment: Qt.AlignRight
            Layout.fillWidth: row.wide
            Layout.preferredWidth: row.setting.kind === "switch" ? 50 : row.wide ? -1 : 300
            sourceComponent: ({ "switch": onOff, "choice": choice, "slider": amount, "text": words, "list": words, "long": manyWords })[row.setting.kind]
        }
    }
    Component { id: onOff; Toggle { look: row.look; checked: row.setting.value; onToggled: jarvis.set(row.setting.name, checked); Accessible.name: row.setting.label } }
    Component { id: choice; Picker { look: row.look; choices: row.setting.choices; value: row.setting.value; free: row.setting.other; onPicked: value => row.keep(value); Accessible.name: row.setting.label } }
    Component {
        id: words
        Field {
            look: row.look; text: row.setting.value; Accessible.name: row.setting.label
            onEditingFinished: if (text !== row.setting.value) jarvis.set(row.setting.name, text)
        }
    }
    Component {
        id: manyWords
        LongField {
            look: row.look
            text: row.setting.value
            placeholderText: "For example: Keep answers short. Call me boss."
            function keep() { if (text !== row.setting.value) jarvis.set(row.setting.name, text.replace(/\s+/g, " ")) }
            onActiveFocusChanged: if (!activeFocus) keep()
            Component.onDestruction: keep()
        }
    }
    Component {
        id: amount
        RowLayout {
            spacing: 12
            Slider {
                id: slider
                Layout.fillWidth: true
                from: row.setting.low || 0; to: row.setting.high || 1; stepSize: 0.05
                value: row.setting.value
                Accessible.name: row.setting.label
                onPressedChanged: if (!pressed && Math.abs(value - row.setting.value) > 0.001) row.keep(value.toFixed(2))
                Keys.onReleased: if (Math.abs(value - row.setting.value) > 0.001) row.keep(value.toFixed(2))
                background: Rectangle {
                    x: slider.leftPadding; y: slider.topPadding + slider.availableHeight / 2 - 3
                    width: slider.availableWidth; height: 6; radius: row.look.tenna ? 0 : 3; color: row.look.line
                    Rectangle { width: slider.visualPosition * parent.width; height: 6; radius: parent.radius; color: row.look.accent }
                }
                handle: Rectangle {
                    x: slider.leftPadding + slider.visualPosition * (slider.availableWidth - width); y: slider.topPadding + slider.availableHeight / 2 - 9
                    width: 18; height: 18; radius: row.look.tenna ? 0 : 9; color: "white"
                    border { width: slider.visualFocus ? 3 : 0; color: row.look.accent }
                }
            }
            Text { text: Math.round(slider.value * 100) + "%"; color: row.look.text; font.pixelSize: 14; Layout.preferredWidth: 42; horizontalAlignment: Text.AlignRight }
        }
    }
}
