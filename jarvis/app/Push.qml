// A button.
import QtQuick
import QtQuick.Controls.Basic

Button {
    id: push
    property var look
    property bool main: false
    implicitHeight: 38
    leftPadding: 18; rightPadding: 18
    opacity: enabled ? 1 : 0.45
    contentItem: Text {
        text: push.text
        color: push.main ? push.look.ink : push.look.text
        font { family: push.look.title; pixelSize: push.look.tenna ? 21 : 14; bold: push.main }
        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
    }
    background: Rectangle {
        radius: push.look.round
        color: push.main ? (push.down ? Qt.darker(push.look.accent, 1.2) : push.hovered ? Qt.lighter(push.look.accent, 1.15) : push.look.accent)
            : push.down ? push.look.line : push.hovered ? Qt.lighter(push.look.card, 1.9) : push.look.card
        border { width: push.visualFocus ? 2 : 1; color: push.visualFocus ? "white" : push.main ? push.look.accent : push.look.line }
    }
    HoverHandler { cursorShape: Qt.PointingHandCursor }
}
