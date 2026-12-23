// An on and off switch.
import QtQuick
import QtQuick.Controls.Basic

Switch {
    id: toggle
    property var look
    padding: 0
    indicator: Rectangle {
        implicitWidth: 50; implicitHeight: 26
        radius: toggle.look.tenna ? 0 : 13
        color: toggle.checked ? toggle.look.accent : toggle.look.back
        border { width: toggle.visualFocus ? 2 : 1; color: toggle.visualFocus ? "white" : toggle.checked ? toggle.look.accent : toggle.look.line }
        Rectangle {
            x: toggle.checked ? 27 : 4; y: 4; width: 18; height: 18
            radius: toggle.look.tenna ? 0 : 9
            color: toggle.checked ? toggle.look.ink : toggle.look.dim
            Behavior on x { NumberAnimation { duration: 90 } }
        }
    }
    contentItem: Item {}
    HoverHandler { cursorShape: Qt.PointingHandCursor }
}
