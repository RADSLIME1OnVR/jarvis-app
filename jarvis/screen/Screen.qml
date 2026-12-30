// The window: above everything, also full-screen games. Clicks and keys go through it, except on the X.
import QtQuick 2.15
import QtQuick.Window 2.15
import org.kde.layershell 1.0 as LayerShell

Window {
    id: window
    readonly property var given: Qt.application.arguments
    readonly property string place: given[given.length - 3]
    readonly property real size: Math.min(Number(given[given.length - 5]) || 1, (Screen.width - 48) / panel.width)
    // "30% 10%" is a spot the user picked: how far from the left and from the top. The window reaches from the nearest corner
    // to there, because not every version of the layer shell can keep a distance.
    readonly property var spot: /^(\d+)% (\d+)%$/.exec(place)
    readonly property real across: spot ? Math.min(100, spot[1]) / 100 : place.indexOf("left") >= 0 ? 0 : place.indexOf("right") >= 0 ? 1 : 0.5
    readonly property real down: spot ? Math.min(100, spot[2]) / 100 : place.indexOf("top") >= 0 ? 0 : 1
    readonly property bool onTop: down <= 0.5
    readonly property real sideGap: spot && across !== 0.5 ? Math.max(24, Math.min(across, 1 - across) * (Screen.width - panel.width * size)) : 24
    readonly property real endGap: spot ? Math.max(onTop ? 12 : 44, Math.min(down, 1 - down) * (Screen.height - (panel.theme === "tenna" ? 366 : 196) * size)) : onTop ? 60 : 70
    LayerShell.Window.scope: "jarvis"
    LayerShell.Window.layer: LayerShell.Window.LayerOverlay
    LayerShell.Window.keyboardInteractivity: LayerShell.Window.KeyboardInteractivityNone
    LayerShell.Window.exclusionZone: -1
    LayerShell.Window.anchors: (onTop ? LayerShell.Window.AnchorTop : LayerShell.Window.AnchorBottom)
        | (across < 0.5 ? LayerShell.Window.AnchorLeft : across > 0.5 ? LayerShell.Window.AnchorRight : 0)
    flags: Qt.FramelessWindowHint | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus
    color: "transparent"
    width: panel.width * size + sideGap + 24
    height: panel.height * size + endGap + (onTop ? 70 : 60)     // hats stick out above, and the sign for watching below
    visible: panel.opacity > 0      // no window at all while there is nothing to show

    Panel {
        id: panel
        x: window.across > 0.5 ? 24 : window.sideGap; y: window.onTop ? window.endGap : 60
        scale: window.size; transformOrigin: Item.TopLeft
        file: window.given[window.given.length - 4]
        theme: window.given[window.given.length - 2]
        poses: JSON.parse(window.given[window.given.length - 1])
        opacity: shown || watching ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 220 } }
    }

    // The X, which turns him off. It needs a distance from the edges, so on an older KDE without that there is none.
    Window {
        id: closing
        readonly property real big: Math.round(26 * Math.max(0.85, window.size))
        readonly property real left: (window.across < 0.5 ? 0 : window.across > 0.5 ? Screen.width - window.width : (Screen.width - window.width) / 2) + panel.x + (panel.corner ? panel.corner.closeX : 0) * window.size - big / 2
        readonly property real up: panel.y + (panel.corner ? panel.corner.closeY : 0) * window.size - big / 2       // from the top of the other window
        readonly property bool possible: LayerShell.Window.margins !== undefined
        function settle() {
            if (possible) LayerShell.Window.margins = { left: Math.round(left), right: 0, top: window.onTop ? Math.round(up) : 0, bottom: window.onTop ? 0 : Math.round(window.height - up - big) }
        }
        onLeftChanged: settle()
        onUpChanged: settle()
        Component.onCompleted: settle()
        Connections { target: window; function onHeightChanged() { closing.settle() } }
        LayerShell.Window.scope: "jarvis"
        LayerShell.Window.layer: LayerShell.Window.LayerOverlay
        LayerShell.Window.keyboardInteractivity: LayerShell.Window.KeyboardInteractivityNone
        LayerShell.Window.exclusionZone: -1
        LayerShell.Window.anchors: (window.onTop ? LayerShell.Window.AnchorTop : LayerShell.Window.AnchorBottom) | LayerShell.Window.AnchorLeft
        flags: Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus
        color: "transparent"
        width: big; height: big
        visible: possible && panel.shown && !!panel.corner && window.visible && panel.opacity > 0.3     // after the other one, so it is on top
        CloseX { anchors.fill: parent; accent: panel.corner ? panel.corner.color : "white"; onHoveredChanged: panel.hold(hovered); onClicked: Qt.exit(7) }
    }
}
