// A robot with red eyes, drawn from scratch as a fan tribute to Ultron from the Avengers.
import QtQuick 2.15

Item {
    id: ultron
    property var panel
    readonly property var deco: ({ from: 176, to: width - 52, level: 17, hatX: 92, hatY: height / 2 - 66, hatSize: 1.05, closeX: width - 10, closeY: 24, color: "#ff4a3d" })     // where decorations go
    readonly property bool busy: panel.mode === "thinking"
    readonly property bool awake: panel.mode !== "off"
    readonly property color glow: "#ff3b2f"
    property real talk: 0       // how far the mouth is open
    property real light: 1      // how bright the eyes are
    width: 700
    height: Math.max(184, Math.min(460, words.implicitHeight + 62))
    FontLoader { id: letters; source: "font/SairaCondensed-SemiBold.ttf" }

    // He talks for about as long as the voice needs for the words.
    property bool talking: false
    Connections {
        target: ultron.panel
        function onModeChanged() { ultron.listen() }
        function onReplyChanged() { ultron.listen() }
    }
    Component.onCompleted: listen()
    function listen() {
        talking = panel.mode === "done" && panel.reply !== ""
        if (talking) { quiet.interval = Math.min(20000, 600 + 65 * panel.reply.length); quiet.restart() }
    }
    Timer { id: quiet; onTriggered: ultron.talking = false }
    Timer {
        interval: 110; repeat: true; running: ultron.talking && ultron.panel.shown
        onTriggered: ultron.talk = 0.15 + 0.85 * Math.random()
        onRunningChanged: if (!running) ultron.talk = 0
    }
    SequentialAnimation on light {
        running: ultron.awake && !ultron.talking
        loops: Animation.Infinite
        NumberAnimation { from: 1; to: 0.45; duration: ultron.busy ? 220 : 1100; easing.type: Easing.InOutSine }
        NumberAnimation { from: 0.45; to: 1; duration: ultron.busy ? 220 : 1100; easing.type: Easing.InOutSine }
    }
    onTalkingChanged: if (talking) light = 1

    Canvas {        // the plate behind the words, with cut corners
        onHeightChanged: requestPaint()
        anchors { fill: parent; leftMargin: 72; topMargin: 20; bottomMargin: 6 }
        onPaint: {
            const c = getContext("2d"), w = width, h = height, cut = 22
            c.reset()
            c.beginPath()
            c.moveTo(1, 1); c.lineTo(w - cut, 1); c.lineTo(w - 1, cut); c.lineTo(w - 1, h - 1); c.lineTo(cut, h - 1); c.lineTo(1, h - cut); c.closePath()
            const steel = c.createLinearGradient(0, 0, 0, h)
            steel.addColorStop(0, "#f0201e22"); steel.addColorStop(1, "#f00d0c0f")
            c.fillStyle = steel; c.fill()
            c.strokeStyle = "#8a5b5e66"; c.lineWidth = 2; c.stroke()
            c.strokeStyle = "#ff3b2f"; c.lineWidth = 3
            c.strokeStyle = "#55ff3b2f"; c.lineWidth = 1        // cracks that glow, as if something is breaking out
            for (const crack of [[[w, h * 0.62], [w - 34, h * 0.7], [w - 52, h * 0.86], [w - 96, h - 1]], [[w - 34, h * 0.7], [w - 22, h * 0.88], [w - 30, h - 1]]]) {
                c.beginPath(); crack.forEach((p, i) => i ? c.lineTo(p[0], p[1]) : c.moveTo(p[0], p[1])); c.stroke()
            }
            c.strokeStyle = "#ff3b2f"; c.lineWidth = 3
            c.beginPath(); c.moveTo(w - cut - 130, 2); c.lineTo(w - cut, 2); c.lineTo(w - 2, cut); c.lineTo(w - 2, cut + 34); c.stroke()
        }
    }

    Item {
        id: head
        x: 4; anchors.verticalCenter: parent.verticalCenter; width: 164; height: 184

        Canvas {        // the metal: painted once
            anchors.fill: parent
            function half(c, points, fill, line) {      // the same shape on both sides of his face
                for (const side of [1, -1]) {
                    c.beginPath()
                    const x = p => 82 + side * (p[0] || -0.7)       // a little past the middle, or a seam would show
                    points.forEach((p, i) => i ? c.lineTo(x(p), p[1]) : c.moveTo(x(p), p[1]))
                    c.closePath(); c.fillStyle = fill; c.fill()
                    if (line) { c.strokeStyle = line; c.lineWidth = 1.5; c.stroke() }
                }
            }
            onPaint: {
                const c = getContext("2d")
                c.reset()
                const metal = c.createLinearGradient(20, 0, 144, 184)
                metal.addColorStop(0, "#c3c8d1"); metal.addColorStop(0.45, "#7f8590"); metal.addColorStop(1, "#3d4048")
                const dark = "#1c1d22", edge = "#17181c"
                half(c, [[20, 150], [44, 142], [54, 183], [0, 183], [0, 150]], "#2b2d33", edge)      // neck
                half(c, [[52, 62], [72, 26], [76, 74], [66, 112], [54, 116]], "#5b606b", edge)       // the fins on the sides
                half(c, [[0, 6], [26, 9], [48, 28], [58, 62], [55, 104], [42, 140], [22, 164], [0, 170]], metal, edge)      // skull
                half(c, [[0, 4], [7, 5], [6, 50], [0, 62]], "#a9afba", edge)                         // ridge
                half(c, [[12, 12], [26, 16], [42, 34], [48, 58], [12, 50]], "#989eaa", "#4d515b")    // forehead
                half(c, [[7, 56], [52, 66], [53, 78], [38, 90], [12, 82]], dark, edge)               // eye sockets
                half(c, [[3, 60], [55, 58], [56, 68], [10, 66]], "#b9bec8", edge)                    // angry brows
                half(c, [[0, 78], [7, 82], [10, 106], [0, 110]], "#8d939e", "#4d515b")               // nose
                half(c, [[52, 84], [40, 94], [30, 116], [40, 138], [54, 104]], "#a4aab5", "#4d515b") // cheeks
                half(c, [[0, 116], [28, 114], [34, 126], [24, 146], [0, 150]], dark, edge)           // mouth
                half(c, [[0, 154], [20, 150], [18, 163], [0, 169]], "#9aa0ab", "#4d515b")            // chin
                c.strokeStyle = "#5a5e68"; c.lineWidth = 1.5
                for (const side of [1, -1]) { c.beginPath(); c.moveTo(82 + side * 30, 40); c.lineTo(82 + side * 44, 48); c.moveTo(82 + side * 33, 104); c.lineTo(82 + side * 46, 98); c.stroke() }
            }
        }
        Canvas {        // the light in his eyes
            anchors.fill: parent
            opacity: ultron.light
            onPaint: {
                const c = getContext("2d")
                c.reset()
                for (const side of [1, -1]) {
                    const x = 82 + side * 30, y = 76
                    const shine = c.createRadialGradient(x, y, 1, x, y, 30)
                    shine.addColorStop(0, "#c0ff3b2f"); shine.addColorStop(1, "#00ff3b2f")
                    c.fillStyle = shine; c.fillRect(x - 30, y - 30, 60, 60)
                    c.beginPath(); c.moveTo(82 + side * 15, 74); c.lineTo(82 + side * 47, 72); c.lineTo(82 + side * 38, 83); c.lineTo(82 + side * 19, 80); c.closePath()
                    c.fillStyle = "#ff3b2f"; c.fill()
                    c.beginPath(); c.moveTo(82 + side * 20, 75.5); c.lineTo(82 + side * 42, 74.5); c.lineTo(82 + side * 36, 79.5); c.lineTo(82 + side * 23, 78.5); c.closePath()
                    c.fillStyle = "#ffe3d6"; c.fill()
                }
            }
        }
        Row {           // the light behind his teeth
            anchors.horizontalCenter: parent.horizontalCenter
            y: 131 - height / 2; height: 24; spacing: 3
            Repeater {
                model: 9
                Rectangle {
                    required property int index
                    readonly property real edge: Math.abs(index - 4) / 4
                    width: 3; radius: 1
                    height: (22 - 11 * edge) * (0.22 + 0.78 * ultron.talk)
                    anchors.verticalCenter: parent.verticalCenter
                    color: ultron.talk > 0.5 ? "#ffb09a" : ultron.glow
                    opacity: ultron.talking ? 1 : 0.65
                    Behavior on height { NumberAnimation { duration: 90 } }
                }
            }
        }
    }

    Column {
        id: words
        anchors { left: head.right; right: parent.right; leftMargin: 14; rightMargin: 28; verticalCenter: parent.verticalCenter; verticalCenterOffset: 7 }
        spacing: 7
        Text {
            text: ultron.panel.mode === "listening" ? "I am listening" : ultron.busy ? "Calculating" : "Ultron"
            color: ultron.glow
            font { family: letters.name; pixelSize: 24 }
        }
        Text {
            visible: text !== ""
            width: parent.width
            text: ultron.panel.heard
            textFormat: Text.PlainText
            color: "#a9a2a6"
            font.pixelSize: 15
            elide: Text.ElideRight
            maximumLineCount: ultron.panel.reply === "" ? 3 : 1
            wrapMode: Text.Wrap
        }
        Text {
            visible: text !== ""
            width: parent.width
            text: ultron.panel.reply
            textFormat: Text.PlainText
            color: "#fbf1ef"
            font.pixelSize: ultron.panel.reply.length > 420 ? 15 : ultron.panel.reply.length > 180 ? 17 : 20
            elide: Text.ElideRight
            maximumLineCount: 16
            wrapMode: Text.Wrap
        }
    }
}
