// The Iron Man look: a big turning reactor, and the words on a plate of glass that grows with the answer.
import QtQuick 2.15

Item {
    id: iron
    property var panel
    readonly property var deco: ({ from: 224, to: width - 58, level: 9, hatX: 104, hatY: height / 2 - 72, hatSize: 0.95, closeX: width - 10, closeY: 24, color: "#5fd4ff" })   // where decorations go
    readonly property bool busy: panel.mode === "thinking"
    readonly property bool listening: panel.mode === "listening"
    readonly property color glow: busy ? "#ffb347" : "#5fd4ff"
    readonly property int size: panel.reply.length > 420 ? 15 : panel.reply.length > 180 ? 17 : 20
    width: 700
    height: Math.max(196, Math.min(460, words.implicitHeight + 62))

    // He talks for about as long as the voice needs for the words.
    property bool talking: false
    Connections {
        target: iron.panel
        function onNumberChanged() {
            iron.talking = iron.panel.mode === "done" && iron.panel.reply !== ""
            if (iron.talking) { quiet.interval = Math.min(25000, 500 + 62 * iron.panel.reply.length); quiet.restart() }
        }
    }
    Timer { id: quiet; onTriggered: iron.talking = false }
    FontLoader { id: letters; source: "font/ChakraPetch-SemiBold.ttf" }

    Canvas {        // the glass: open around the reactor, with one cut corner and a scale along the bottom
        id: glass
        anchors { fill: parent; leftMargin: 84; topMargin: 14; bottomMargin: 14 }
        Connections { target: iron; function onGlowChanged() { glass.requestPaint() } }
        onHeightChanged: requestPaint()
        onPaint: {
            var c = getContext("2d"), w = width, h = height, cut = 26, r = 104, g = iron.glow
            var line = function(strength) { return Qt.rgba(g.r, g.g, g.b, strength) }
            c.reset()
            c.beginPath()
            c.moveTo(62, 1); c.lineTo(w - cut, 1); c.lineTo(w - 1, cut); c.lineTo(w - 1, h - 1); c.lineTo(62, h - 1); c.lineTo(0, h / 2)
            c.closePath()
            var back = c.createLinearGradient(0, 0, w, 0)
            back.addColorStop(0, "#f2071019"); back.addColorStop(0.55, "#ee081622"); back.addColorStop(1, "#d60a1c2a")
            c.fillStyle = back; c.fill()
            c.lineWidth = 1; c.strokeStyle = line(0.28)
            c.beginPath(); c.moveTo(r, 1); c.lineTo(w - cut, 1); c.lineTo(w - 1, cut); c.lineTo(w - 1, h - 1); c.lineTo(r, h - 1); c.stroke()
            c.lineWidth = 2; c.strokeStyle = line(1)
            c.beginPath(); c.moveTo(w - cut - 46, 1); c.lineTo(w - cut, 1); c.lineTo(w - 1, cut); c.lineTo(w - 1, cut + 24); c.stroke()
            c.lineWidth = 1
            for (var x = r + 8; x < w - 14; x += 8) {
                var tall = (x - r - 8) % 40 === 0
                c.strokeStyle = line(tall ? 0.6 : 0.25)
                c.beginPath(); c.moveTo(x + 0.5, h - 2); c.lineTo(x + 0.5, h - (tall ? 9 : 5)); c.stroke()
            }
        }
    }
    Rectangle { anchors.centerIn: reactor; width: 190; height: 190; radius: 95; color: "#f7050c13" }
    Canvas {        // the long arc that ties the reactor to the glass
        id: arc
        anchors.centerIn: reactor
        width: 196; height: 196
        Connections { target: iron; function onGlowChanged() { arc.requestPaint() } }
        onPaint: {
            var c = getContext("2d"), g = iron.glow
            c.reset()
            c.strokeStyle = Qt.rgba(g.r, g.g, g.b, 0.9); c.lineWidth = 2
            c.beginPath(); c.arc(98, 98, 95, -0.95, 0.95); c.stroke()
            c.strokeStyle = Qt.rgba(g.r, g.g, g.b, 0.25); c.lineWidth = 1
            c.beginPath(); c.arc(98, 98, 95, 1.05, 2 * Math.PI - 1.05); c.stroke()
        }
    }
    Reactor {
        id: reactor
        x: 28; anchors.verticalCenter: parent.verticalCenter
        scale: 1.22
        glow: iron.glow
        moving: iron.panel.shown
        busy: iron.busy
        pulsing: iron.listening || iron.talking
    }
    Item {
        id: top
        anchors { left: parent.left; leftMargin: 214; right: parent.right; rightMargin: 34; top: glass.top; topMargin: 16 }
        height: 22
        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: iron.listening ? "Listening" : iron.busy ? "Working on it" : "Jarvis"
            color: iron.glow
            font { family: letters.name; pixelSize: 19 }
        }
        Waves { anchors { right: parent.right; verticalCenter: parent.verticalCenter } glow: iron.glow; moving: iron.panel.shown && (iron.talking || iron.listening) }
    }
    Item {
        anchors { left: top.left; right: top.right; top: top.bottom; topMargin: 8; bottom: glass.bottom; bottomMargin: 14 }
        clip: true
        Column {
            id: words
            width: parent.width
            topPadding: 2; bottomPadding: 26
            spacing: 9
            Text {
                visible: text !== ""
                width: parent.width
                text: iron.panel.heard
                textFormat: Text.PlainText
                color: "#8fb1c4"
                font.pixelSize: 15
                elide: Text.ElideRight
                maximumLineCount: iron.panel.reply === "" ? 4 : 1
                wrapMode: Text.Wrap
            }
            Text {
                visible: text !== ""
                width: parent.width
                text: iron.panel.reply
                textFormat: Text.PlainText
                color: "#f1f9ff"
                font.pixelSize: iron.size
                lineHeight: 1.12
                elide: Text.ElideRight
                maximumLineCount: 16
                wrapMode: Text.Wrap
            }
        }
    }
}
