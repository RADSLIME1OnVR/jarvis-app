// The window on Windows: above everything but games in exclusive full screen. Clicks and keys go through it.
import QtQuick
import QtQuick.Window
import "../screen"

Window {
    id: window
    flags: Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus | Qt.Tool
    color: "transparent"
    readonly property real size: Math.min(Number(barSize) || 1, (Screen.width - 48) / panel.width)
    readonly property var spot: /^(\d+)% (\d+)%$/.exec(place)     // where the user put it: how far from the left and from the top
    readonly property real across: spot ? Math.min(100, spot[1]) / 100 : place.indexOf("left") >= 0 ? 0 : place.indexOf("right") >= 0 ? 1 : 0.5
    readonly property real down: spot ? Math.min(100, spot[2]) / 100 : place.indexOf("top") >= 0 ? 0 : 1
    width: panel.width * size + 48     // room to the edge of the screen
    height: panel.height * size + 100
    x: Screen.virtualX + across * (Screen.width - width)
    y: Screen.virtualY + down * (Screen.desktopAvailableHeight - height)
    visible: panel.opacity > 0      // no window at all while there is nothing to show

    Panel {
        id: panel
        x: 24; y: window.spot ? 20 + 40 * window.down : 60
        scale: window.size; transformOrigin: Item.TopLeft
        file: newsFile
        theme: window.themeName
        poses: JSON.parse(pictures)
        opacity: shown ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 220 } }
    }
    readonly property string themeName: theme
}
