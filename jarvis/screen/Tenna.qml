// A TV show host, drawn from scratch as a fan tribute to Tenna from Deltarune.
// Every part is painted once and then only moved. Only the static on his screen is painted again and again.
import QtQuick 2.15

Item {
    id: show
    property var panel
    // Where decorations go. His own pictures move their heads, so only the drawing gets a hat.
    readonly property var deco: ({ from: sign.x + sign.width + 12, to: width - 22, level: box.y - 5, hatX: 118, hatY: height - 236, hatSize: pictures ? 0 : 1, closeX: width - 16, closeY: box.y - 22, color: "#ffe14d" })
    readonly property bool listening: panel.mode === "listening"
    readonly property bool thinking: panel.mode === "thinking"
    readonly property bool talking: panel.mode === "done" && talk.running
    readonly property bool moving: panel.shown
    readonly property bool pictures: panel.poses.talking !== undefined
    width: 800; height: 366

    Connections {
        target: show.panel
        function onNumberChanged() {
            if (show.panel.mode !== "done") { show.before = ""; return }
            // An answer that is still being written goes on where it was.
            const longer = show.before !== "" && show.panel.reply.startsWith(show.before)
            if (longer && show.panel.reply === show.before) return
            show.letters = longer ? Math.min(show.letters, show.before.length) : 0
            show.before = show.panel.reply
            talk.interval = Math.max(700, 65 * (show.panel.reply.length - show.letters))
            talk.restart()
            if (!longer) jump.restart()
        }
    }
    Timer { id: talk }
    // Letters appear one by one, as in the game. blips.py keeps the same pace.
    property int letters: 0
    property string before: ""     // the answer it was showing
    Timer { interval: 30; repeat: true; running: show.panel.mode === "done" && show.letters < show.panel.reply.length; onTriggered: show.letters++ }

    TextBox {
        id: box
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; leftMargin: 150 }
        room: show.pictures ? 74 : 100
        heard: show.panel.heard
        reply: show.panel.reply
        letters: show.panel.mode === "done" ? show.letters : show.panel.reply.length
    }
    Item {      // the sign of the show, with bulbs that take turns
        id: sign
        anchors { left: box.left; leftMargin: box.room - 6; bottom: box.top; bottomMargin: -10 }
        width: Math.ceil((title.implicitWidth + 44) / 12) * 12 + 6; height: 54
        property int turn: 0
        Timer { interval: show.thinking ? 160 : 420; repeat: true; running: show.moving; onTriggered: sign.turn++ }
        Rectangle { anchors.fill: parent; color: "#7a0f1b" }
        Rectangle { anchors { fill: parent; margins: 9 } color: "#c41c2b" }
        Repeater {
            readonly property int across: Math.round((sign.width - 6) / 12)
            model: across * 2 + 6
            Rectangle {
                readonly property int across: Math.round((sign.width - 6) / 12)
                readonly property bool side: index >= across * 2 + 2
                width: 6; height: 6
                x: side ? (index % 2 ? sign.width - 8 : 2) : (index % (across + 1)) * 12 + (index % (across + 1) === across ? -1 : 0)
                y: side ? 14 + 12 * Math.floor((index - across * 2 - 2) / 2) : index > across ? sign.height - 8 : 2
                color: (index + sign.turn) % 2 ? "#fff3a8" : "#d98a1f"
            }
        }
        Text {
        id: title
        anchors.centerIn: parent
        text: show.listening ? "YOU'RE ON THE AIR!" : show.thinking ? "ONE MOMENT, FOLKS!" : show.panel.sign || "IT'S TV TIME!"
        color: "#ffe34d"
        style: Text.Outline
        styleColor: "#4b0710"
        font { pixelSize: 21; bold: true; italic: true; letterSpacing: 2 }
        SequentialAnimation on scale {
            running: show.moving; loops: Animation.Infinite; alwaysRunToEnd: true
            NumberAnimation { to: 1.03; duration: 350 }
            NumberAnimation { to: 1; duration: 350 }
        }
        }
    }

    // The user's own pictures, if there are any.
    Item {
        id: actor
        visible: show.pictures
        width: 240; height: 264
        y: show.height - height
        readonly property var now: !show.pictures ? [] : show.listening ? show.panel.poses.listening : show.thinking ? show.panel.poses.thinking : show.panel.poses.talking
        property int turn: 0
        onNowChanged: { turn = 0; pop.restart() }
        Timer { interval: 900; repeat: true; running: show.pictures && show.moving && show.talking; onTriggered: { actor.turn++; pop.restart() } }
        transform: Scale {
            id: squash
            origin { x: 120; y: 264 }
        }
        SequentialAnimation {   // a squash and a stretch with every new pose
            id: pop
            ParallelAnimation {
                NumberAnimation { target: squash; property: "yScale"; from: 0.86; to: 1.05; duration: 110 }
                NumberAnimation { target: squash; property: "xScale"; from: 1.12; to: 0.97; duration: 110 }
            }
            ParallelAnimation {
                NumberAnimation { target: squash; property: "yScale"; to: 1; duration: 120 }
                NumberAnimation { target: squash; property: "xScale"; to: 1; duration: 120 }
            }
        }
        SequentialAnimation on x {      // trembling while he thinks
            running: show.pictures && show.moving && show.thinking; loops: Animation.Infinite; alwaysRunToEnd: true
            NumberAnimation { to: 2; duration: 60 }
            NumberAnimation { to: -2; duration: 60 }
            NumberAnimation { to: 0; duration: 60 }
        }
        SequentialAnimation on rotation {       // and a little bounce with his words
            running: show.pictures && show.moving && show.talking; loops: Animation.Infinite; alwaysRunToEnd: true
            NumberAnimation { to: 1.6; duration: 130 }
            NumberAnimation { to: -1.6; duration: 130 }
            NumberAnimation { to: 0; duration: 65 }
        }
        transformOrigin: Item.Bottom
        Repeater {
            model: show.pictures ? show.panel.poses.all : []
            Image {     // all of them are loaded once, so a new pose never flickers
                source: modelData
                visible: actor.now.length > 0 && actor.now[actor.turn % actor.now.length] === modelData
                anchors { bottom: parent.bottom; horizontalCenter: parent.horizontalCenter }
                // One scale for every pose, or his size would change when he moves.
                width: implicitWidth * show.panel.poses.scale; height: implicitHeight * show.panel.poses.scale
                smooth: true; mipmap: true
            }
        }
    }

    Item {
        id: host
        visible: !show.pictures
        width: 240; height: 262
        y: show.height - height
        transformOrigin: Item.Bottom
        // He squashes and stretches when he has something to say.
        SequentialAnimation {
            id: jump
            NumberAnimation { target: host; property: "scale"; to: 0.9; duration: 90 }
            NumberAnimation { target: host; property: "scale"; to: 1.06; duration: 130 }
            NumberAnimation { target: host; property: "scale"; to: 1; duration: 160; easing.type: Easing.OutBounce }
        }

        Canvas {        // red tailcoat, white shirt, yellow tie
            anchors.fill: parent
            onPaint: {
                var c = getContext("2d")
                c.reset()
                c.lineJoin = "round"; c.lineWidth = 3; c.strokeStyle = "#2a0a12"
                function shape(color, points) {
                    c.beginPath(); c.moveTo(points[0], points[1])
                    for (var i = 2; i < points.length; i += 2) c.lineTo(points[i], points[i + 1])
                    c.closePath(); c.fillStyle = color; c.fill(); c.stroke()
                }
                shape("#d3202f", [66, 186, 108, 174, 134, 174, 176, 186, 196, 262, 46, 262])
                shape("white", [100, 174, 142, 174, 121, 246])
                shape("#ffd92e", [113, 178, 129, 178, 133, 226, 121, 244, 109, 226])
                shape("#a5141f", [100, 174, 121, 246, 96, 226, 84, 184])
                shape("#a5141f", [142, 174, 121, 246, 146, 226, 158, 184])
                c.fillStyle = "#ffd92e"; c.font = "bold 20px sans-serif"
                c.fillText("TV", 156, 224)
            }
        }

        Item {
            id: head
            x: 34; y: 58; width: 174; height: 122
            transformOrigin: Item.Bottom
            rotation: show.listening ? 7 : 0
            Behavior on rotation { NumberAnimation { duration: 180; easing.type: Easing.OutBack } }
            SequentialAnimation on scale {
                running: !show.pictures && show.moving && show.talking; loops: Animation.Infinite; alwaysRunToEnd: true
                NumberAnimation { to: 1.045; duration: 130 }
                NumberAnimation { to: 1; duration: 130 }
            }

            Repeater {      // the antennas bend with his mood
                model: 2
                Item {
                    x: index ? 104 : 66; y: 6; width: 4; height: 1
                    rotation: (index ? 1 : -1) * (show.thinking ? 52 : show.listening ? 12 : 27)
                    Behavior on rotation { NumberAnimation { duration: 260; easing.type: Easing.OutBack } }
                    Item {
                        SequentialAnimation on rotation {
                            running: !show.pictures && show.moving; loops: Animation.Infinite
                            NumberAnimation { from: -5; to: 5; duration: show.thinking ? 120 : 420; easing.type: Easing.InOutSine }
                            NumberAnimation { from: 5; to: -5; duration: show.thinking ? 120 : 420; easing.type: Easing.InOutSine }
                        }
                        Rectangle { x: -1; y: -52; width: 6; height: 56; radius: 3; color: "#7b68a6"; border { width: 1; color: "#2f2347" } }
                        Rectangle { x: -7; y: -64; width: 18; height: 18; radius: 9; color: "#c9b8ee"; border { width: 3; color: "#2f2347" } }
                    }
                }
            }
            Rectangle { x: 10; y: 0; width: 164; height: 116; radius: 12; color: "#8d78bd"; border { width: 3; color: "#2f2347" } }
            Rectangle { x: 0; y: 6; width: 164; height: 116; radius: 12; color: "#c9b8ee"; border { width: 3; color: "#2f2347" } }
            Rectangle {
                id: glass
                x: 13; y: 18; width: 138; height: 92; radius: 9
                color: show.thinking ? "#3d3d46" : "white"
                border { width: 3; color: "#2f2347" }

                Canvas {        // static, while he thinks
                    id: snow
                    anchors { fill: parent; margins: 5 }
                    visible: show.thinking
                    onPaint: {
                        var c = getContext("2d")
                        for (var y = 0; y < height; y += 6)
                            for (var x = 0; x < width; x += 6) {
                                var light = 0.2 + Math.random() * 0.75
                                c.fillStyle = Qt.rgba(light, light, light, 1)
                                c.fillRect(x, y, 6, 6)
                            }
                    }
                    Timer { interval: 90; repeat: true; running: !show.pictures && show.moving && show.thinking; triggeredOnStart: true; onTriggered: snow.requestPaint() }
                }

                Canvas {        // the grin
                    id: grin
                    visible: !show.thinking
                    x: 12; y: 42; width: 114; height: 46
                    transformOrigin: Item.Top
                    function outline(c) {
                        c.beginPath()
                        c.moveTo(4, 5); c.quadraticCurveTo(57, 24, 110, 5)
                        c.quadraticCurveTo(100, 44, 57, 44); c.quadraticCurveTo(14, 44, 4, 5)
                        c.closePath()
                    }
                    onPaint: {
                        var c = getContext("2d")
                        c.reset()
                        outline(c)
                        c.fillStyle = "#1b1020"; c.fill()
                        c.save(); c.clip()
                        c.fillStyle = "#e0475a"; c.beginPath(); c.arc(57, 50, 17, 0, 2 * Math.PI); c.fill()
                        c.fillStyle = "white"; c.strokeStyle = "#1b1020"; c.lineWidth = 2
                        for (var i = 0; i < 9; i++) {
                            var x = 3 + i * 12, y = 14 - Math.pow((i - 4) / 4, 2) * 9
                            c.fillRect(x, y - 12, 12, 24); c.strokeRect(x, y - 12, 12, 24)
                        }
                        c.restore()
                        outline(c)
                        c.lineWidth = 3; c.strokeStyle = "#1b1020"; c.lineJoin = "round"; c.stroke()
                    }
                    SequentialAnimation {
                        running: !show.pictures && show.moving && show.talking; loops: Animation.Infinite; alwaysRunToEnd: true
                        NumberAnimation { target: grin; property: "scale"; to: 0.82; duration: 85 }
                        NumberAnimation { target: grin; property: "scale"; to: 1; duration: 85 }
                    }
                }
            }
            Canvas {        // the long nose, which is gone while his screen shows static
                x: 74; y: 24; width: 130; height: 46
                visible: !show.thinking
                onPaint: {
                    var c = getContext("2d")
                    c.reset()
                    c.beginPath()
                    c.moveTo(6, 30); c.quadraticCurveTo(4, 14, 22, 12)
                    c.lineTo(112, 5); c.quadraticCurveTo(126, 7, 117, 16)
                    c.lineTo(30, 40); c.quadraticCurveTo(10, 42, 6, 30)
                    c.closePath()
                    c.fillStyle = "white"; c.fill()
                    c.lineWidth = 3; c.strokeStyle = "#1b1020"; c.lineJoin = "round"; c.stroke()
                }
            }
        }

        component Glove: Canvas {
            width: 54; height: 54
            onPaint: {
                var c = getContext("2d")
                c.reset()
                c.fillStyle = "white"; c.strokeStyle = "#1b1020"; c.lineWidth = 3
                function finger(x, y, w, h, turn) {
                    c.save(); c.translate(x, y); c.rotate(turn); c.beginPath()
                    c.moveTo(-w / 2, 0); c.lineTo(-w / 2, -h); c.arc(0, -h, w / 2, Math.PI, 0); c.lineTo(w / 2, 0)
                    c.fill(); c.stroke(); c.restore()
                }
                finger(17, 28, 10, 13, -0.5); finger(26, 26, 10, 16, -0.05); finger(35, 28, 10, 13, 0.4); finger(39, 38, 10, 9, 1.2)
                c.beginPath(); c.arc(27, 35, 14, 0, 2 * Math.PI); c.fill(); c.stroke()
                c.fillRect(17, 25, 20, 14)
            }
        }
        Glove {     // cupped beside his head while he listens, and waving when he talks
            x: show.listening ? 2 : 4
            y: show.listening ? 92 : 178
            rotation: show.listening ? 38 : -14
            Behavior on y { NumberAnimation { duration: 200; easing.type: Easing.OutBack } }
            Behavior on rotation { NumberAnimation { duration: 200 } }
        }
        Glove {
            id: right
            x: 184; y: show.panel.mode === "done" ? 132 : 200
            Behavior on y { NumberAnimation { duration: 200; easing.type: Easing.OutBack } }
            transformOrigin: Item.Bottom
            SequentialAnimation on rotation {
                running: !show.pictures && show.moving && show.talking; loops: Animation.Infinite; alwaysRunToEnd: true
                NumberAnimation { to: 24; duration: 180 }
                NumberAnimation { to: -10; duration: 180 }
            }
        }
    }
}
