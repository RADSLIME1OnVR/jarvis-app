// The window: above everything, also full-screen games. Clicks and keys go through it.
import QtQuick 2.15
import QtQuick.Window 2.15
import org.kde.layershell 1.0 as LayerShell

Window {
    id: window
    readonly property var given: Qt.application.arguments
    readonly property string place: given[given.length - 3]
    LayerShell.Window.scope: "jarvis"
    LayerShell.Window.layer: LayerShell.Window.LayerOverlay
    LayerShell.Window.keyboardInteractivity: LayerShell.Window.KeyboardInteractivityNone
    LayerShell.Window.exclusionZone: -1
    LayerShell.Window.anchors: (place.indexOf("top") >= 0 ? LayerShell.Window.AnchorTop : LayerShell.Window.AnchorBottom)
        | (place.indexOf("left") >= 0 ? LayerShell.Window.AnchorLeft : place.indexOf("right") >= 0 ? LayerShell.Window.AnchorRight : 0)
    flags: Qt.FramelessWindowHint | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus
    color: "transparent"
    width: panel.width + 48     // room to the edge of the screen; the taskbar needs more below
    height: panel.height + 130
    visible: panel.opacity > 0      // no window at all while there is nothing to show

    Panel {
        id: panel
        x: 24; y: 60
        file: window.given[window.given.length - 4]
        theme: window.given[window.given.length - 2]
        poses: JSON.parse(window.given[window.given.length - 1])
        opacity: shown || watching ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 220 } }
    }
}
