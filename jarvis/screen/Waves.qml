// Bars that move while he talks or listens, like a sound on a meter.
import QtQuick 2.15

Row {
    id: waves
    property color glow: "white"
    property bool moving: false
    property int bars: 28
    property real tallest: 22
    property int turn: 0
    height: tallest; spacing: 3
    Timer { interval: 95; repeat: true; running: waves.moving; onTriggered: waves.turn++ }
    Repeater {
        model: waves.bars
        Rectangle {
            readonly property real middle: 1 - Math.abs(index - waves.bars / 2) / (waves.bars / 2)
            width: 2; radius: 1
            // Reading turn makes every bar pick a new height with each step.
            height: waves.moving && waves.turn >= 0 ? 2 + (waves.tallest - 2) * Math.random() * (0.25 + 0.75 * middle) : 2
            anchors.verticalCenter: parent.verticalCenter
            color: waves.glow
            opacity: waves.moving ? 0.95 : 0.4
            Behavior on height { NumberAnimation { duration: 90 } }
        }
    }
}
