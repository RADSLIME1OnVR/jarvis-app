// The window on Windows: above everything but games in exclusive full screen. Clicks and keys go through it.
import QtQuick
import QtQuick.Window
import "../screen"

Window {
    id: window
    flags: Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus | Qt.Tool
    color: "transparent"
    width: panel.width + 48     // room to the edge of the screen
    height: panel.height + 100
    x: Screen.virtualX + (place.indexOf("left") >= 0 ? 0 : place.indexOf("right") >= 0 ? Screen.width - width : (Screen.width - width) / 2)
    y: Screen.virtualY + (place.indexOf("top") >= 0 ? 0 : Screen.desktopAvailableHeight - height)
    visible: panel.opacity > 0      // no window at all while there is nothing to show

    Panel {
        id: panel
        x: 24; y: 60
        file: newsFile
        theme: window.themeName
        poses: JSON.parse(pictures)
        opacity: shown ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 220 } }
    }
    readonly property string themeName: theme
}
