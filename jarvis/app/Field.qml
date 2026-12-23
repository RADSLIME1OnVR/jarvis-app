// A line to type in. "done" comes when the user is finished with it.
import QtQuick
import QtQuick.Controls.Basic

TextField {
    id: line
    property var look
    implicitHeight: 38
    color: look.text
    placeholderTextColor: look.dim
    selectionColor: look.accent; selectedTextColor: look.ink
    selectByMouse: true
    font.pixelSize: 14
    leftPadding: 12
    background: Rectangle { radius: line.look.round; color: line.look.back; border { width: line.activeFocus ? 2 : 1; color: line.activeFocus ? line.look.accent : line.look.line } }
}
