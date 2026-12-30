// The X on his chat bar. It is drawn in a small window of its own, because clicks go through the bar itself.
import QtQuick 2.15

Rectangle {
    id: cross
    property color accent: "#5fd4ff"
    signal clicked()
    readonly property alias hovered: mouse.containsMouse
    implicitWidth: 26; implicitHeight: 26
    radius: width / 2
    color: mouse.containsMouse ? "#c0392b" : "#e6101418"
    border { width: 1; color: mouse.containsMouse ? "#ff8a7a" : cross.accent }
    Repeater {
        model: 2
        Rectangle { anchors.centerIn: parent; width: cross.width * 0.46; height: Math.max(1.5, cross.width / 14); radius: 1; rotation: index ? 45 : -45; color: "white"; antialiasing: true }
    }
    MouseArea { id: mouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: cross.clicked() }
}
