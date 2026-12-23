// The Iron Man look: a turning reactor and a dark panel of glass.
import QtQuick 2.15

Item {
    id: iron
    property var panel
    readonly property color glow: panel.mode === "thinking" ? "#ffb347" : "#5fd4ff"
    width: 640; height: 164

    Rectangle {
        anchors.fill: parent
        anchors.leftMargin: 70
        radius: 14
        border.width: 1
        border.color: Qt.rgba(iron.glow.r, iron.glow.g, iron.glow.b, 0.45)
        gradient: Gradient {
            GradientStop { position: 0; color: "#e6081420" }
            GradientStop { position: 1; color: "#e60b1e2e" }
        }
        Rectangle { x: 90; y: 0; width: 120; height: 2; color: iron.glow }
        Rectangle { x: parent.width - 150; y: parent.height - 2; width: 120; height: 2; color: iron.glow }
    }
    Rectangle { anchors.centerIn: reactor; width: 152; height: 152; radius: 76; color: "#f2081420" }
    Reactor {
        id: reactor
        x: 12; y: 12
        glow: iron.glow
        moving: iron.panel.shown
        busy: iron.panel.mode === "thinking"
        pulsing: iron.panel.mode !== "thinking"
    }
    Column {
        anchors { left: reactor.right; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: 26; rightMargin: 22 }
        spacing: 7
        Text {
            text: iron.panel.mode === "listening" ? "LISTENING" : iron.panel.mode === "thinking" ? "WORKING ON IT" : "J.A.R.V.I.S."
            color: iron.glow
            font { pixelSize: 13; letterSpacing: 4; bold: true }
        }
        Text {
            visible: text !== ""
            width: parent.width
            text: iron.panel.heard === "" ? "" : "\u201c" + iron.panel.heard + "\u201d"
            textFormat: Text.PlainText
            color: "#9fb9c8"
            font.pixelSize: 15
            elide: Text.ElideRight
            maximumLineCount: iron.panel.reply === "" ? 3 : 1
            wrapMode: Text.Wrap
        }
        Text {
            visible: text !== ""
            width: parent.width
            text: iron.panel.reply
            textFormat: Text.PlainText
            color: "#eef8ff"
            font.pixelSize: 18
            elide: Text.ElideRight
            maximumLineCount: 3
            wrapMode: Text.Wrap
        }
    }
}
