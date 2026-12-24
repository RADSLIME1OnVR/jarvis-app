// Decorations for the time of the year: a garland, a hat, and something that falls. Everything is painted once and then only moved.
import QtQuick 2.15

Item {
    id: deco
    property string season: ""
    property bool moving: false     // nothing moves while nobody is looking
    property real from: 0           // the garland hangs from here...
    property real to: width
    property real level: 0         // and at this height
    property real drop: 14          // how deep each bow hangs
    property real size: 1           // of what hangs on it
    property bool hat: false        // where his head is
    property real hatX: 0
    property real hatY: 0
    property real hatSize: 1
    property real calm: 1           // less than 1 makes the falling things fainter, so words stay readable
    property int many: 16           // how many things fall
    property real floor: height     // and how far
    visible: season !== ""

    readonly property var kinds: ({
        "christmas": { hangs: "bulb", colors: ["#ff4d4d", "#ffd34d", "#4ddb7a", "#58b7ff"], wire: "#2f6b3c", falls: "snow" },
        "new year": { hangs: "flag", colors: ["#ffd76a", "#ffffff", "#8fd3ff", "#ff8fc7"], wire: "#c9a94a", falls: "confetti" },
        "winter": { hangs: "icicle", colors: ["#e8f7ff", "#bfe6ff"], wire: "#e8f7ff", falls: "snow" },
        "valentine": { hangs: "heart", colors: ["#ff5c8a", "#ff9dbb", "#e8305f"], wire: "#b8476a", falls: "heart" },
        "spring": { hangs: "flower", colors: ["#ffb3d1", "#fff0a8", "#c9b3ff"], wire: "#5da05a", falls: "petal" },
        "easter": { hangs: "egg", colors: ["#ffb3d1", "#a8e6cf", "#ffe08a", "#b8c8ff"], wire: "#5da05a", falls: "petal" },
        "summer": { hangs: "flag", colors: ["#ffb52e", "#35c9b5", "#ff6f59", "#ffe08a"], wire: "#d9b36c", falls: "glint" },
        "halloween": { hangs: "pumpkin", colors: ["#ff8a1f", "#9b5cff", "#ff8a1f"], wire: "#5b4a68", falls: "bat" },
        "autumn": { hangs: "leaf", colors: ["#e0782a", "#c94a2a", "#e8b04a"], wire: "#7a5a3a", falls: "leaf" }
    })
    readonly property var kind: kinds[season] || kinds["winter"]

    // Shapes around 0,0, about 14 wide.
    function shape(c, name, color) {
        c.fillStyle = color; c.strokeStyle = color; c.lineWidth = 1.5
        c.beginPath()
        if (name === "bulb") {
            c.fillStyle = "#3a3a3a"; c.fillRect(-2.5, -1, 5, 4)
            c.fillStyle = color; c.beginPath(); c.moveTo(-3, 3); c.bezierCurveTo(-8, 9, -4, 16, 0, 18); c.bezierCurveTo(4, 16, 8, 9, 3, 3); c.fill()
            c.fillStyle = "#90ffffff"; c.beginPath(); c.arc(-1.8, 8, 1.6, 0, 7); c.fill()
        } else if (name === "flag") {
            c.moveTo(-8, 0); c.lineTo(8, 0); c.lineTo(0, 17); c.closePath(); c.fill()
        } else if (name === "icicle") {
            c.moveTo(-5, 0); c.lineTo(5, 0); c.lineTo(0, 22); c.closePath(); c.fill()
        } else if (name === "heart") {
            c.moveTo(0, 14); c.bezierCurveTo(-13, 5, -7, -4, 0, 2); c.bezierCurveTo(7, -4, 13, 5, 0, 14); c.fill()
        } else if (name === "flower") {
            for (var i = 0; i < 5; i++) { c.beginPath(); c.arc(4.6 * Math.cos(i * 1.257), 7 + 4.6 * Math.sin(i * 1.257), 3.6, 0, 7); c.fill() }
            c.fillStyle = "#f2b01e"; c.beginPath(); c.arc(0, 7, 2.8, 0, 7); c.fill()
        } else if (name === "egg") {
            c.moveTo(0, 0); c.bezierCurveTo(5, 0, 9, 8, 7, 13); c.bezierCurveTo(5, 19, -5, 19, -7, 13); c.bezierCurveTo(-9, 8, -5, 0, 0, 0); c.fill()
            c.strokeStyle = "#b0ffffff"; c.beginPath(); c.moveTo(-7, 9); c.lineTo(-3.5, 12); c.lineTo(0, 9); c.lineTo(3.5, 12); c.lineTo(7, 9); c.stroke()
        } else if (name === "pumpkin") {
            c.fillStyle = "#4f7a35"; c.fillRect(-1.5, -1, 3, 5)
            c.fillStyle = color
            for (var j = -1; j < 2; j++) { c.save(); c.translate(j * 4.5, 10); c.scale(0.8, 1); c.beginPath(); c.arc(0, 0, 7, 0, 7); c.fill(); c.restore() }
            c.fillStyle = "#2a1408"
            c.beginPath(); c.moveTo(-6, 9); c.lineTo(-2, 9); c.lineTo(-4, 5.5); c.fill()
            c.beginPath(); c.moveTo(6, 9); c.lineTo(2, 9); c.lineTo(4, 5.5); c.fill()
            c.beginPath(); c.moveTo(-6, 11); c.lineTo(6, 11); c.lineTo(3, 14.5); c.lineTo(-3, 14.5); c.fill()
        } else if (name === "leaf") {
            c.moveTo(0, 0); c.bezierCurveTo(9, 4, 7, 13, 0, 17); c.bezierCurveTo(-7, 13, -9, 4, 0, 0); c.fill()
            c.strokeStyle = "#50301505"; c.beginPath(); c.moveTo(0, 1); c.lineTo(0, 20); c.stroke()
        } else if (name === "snow") {
            c.arc(0, 0, 4, 0, 7); c.fill()
        } else if (name === "confetti") {
            c.fillRect(-3, -5, 6, 10)
        } else if (name === "petal") {
            c.moveTo(0, -6); c.bezierCurveTo(6, -3, 5, 5, 0, 7); c.bezierCurveTo(-5, 5, -6, -3, 0, -6); c.fill()
        } else if (name === "glint") {
            c.moveTo(0, -8); c.lineTo(1.7, -1.7); c.lineTo(8, 0); c.lineTo(1.7, 1.7); c.lineTo(0, 8); c.lineTo(-1.7, 1.7); c.lineTo(-8, 0); c.lineTo(-1.7, -1.7); c.fill()
        } else if (name === "bat") {
            c.moveTo(0, -2); c.lineTo(2, -5); c.lineTo(3, -1); c.bezierCurveTo(6, -6, 11, -5, 13, 0); c.bezierCurveTo(9, -1, 8, 2, 7, 4); c.bezierCurveTo(4, 1, 2, 3, 0, 6)
            c.bezierCurveTo(-2, 3, -4, 1, -7, 4); c.bezierCurveTo(-8, 2, -9, -1, -13, 0); c.bezierCurveTo(-11, -5, -6, -6, -3, -1); c.lineTo(-2, -5); c.closePath(); c.fill()
        }
    }

    // ---- what falls, behind the rest
    Repeater {
        model: deco.season === "" ? 0 : deco.many
        Item {
            id: bit
            readonly property real chance: (index * 0.618 + 0.13) % 1       // spread out evenly, and the same every time
            readonly property real other: (index * 0.414 + 0.37) % 1
            readonly property bool flying: deco.kind.falls === "bat" || deco.kind.falls === "glint"
            x: deco.width * (index + 0.5) / deco.many
            y: deco.floor * other
            opacity: 0.35 + 0.5 * chance
            Canvas {
                id: drawn
                opacity: deco.calm
                x: -16; y: -16; width: 32; height: 32
                scale: deco.kind.falls === "snow" ? 0.35 + 0.75 * bit.other : 0.6 + 0.5 * bit.other
                rotation: deco.kind.falls === "bat" ? 0 : 360 * bit.chance
                onPaint: { var c = getContext("2d"); c.reset(); c.translate(16, 16); deco.shape(c, deco.kind.falls, deco.kind.falls === "snow" ? "#ffffff" : deco.kind.falls === "bat" ? "#b79be0" : deco.kind.colors[index % deco.kind.colors.length]) }
                Connections { target: deco; function onSeasonChanged() { drawn.requestPaint() } }
            }
            property real start: deco.floor * other
            SequentialAnimation on y {
                running: deco.moving && deco.visible && !bit.flying; loops: Animation.Infinite
                NumberAnimation { from: bit.start; to: deco.floor; duration: 9000 * (1 - bit.other) * (0.8 + bit.chance) }
                NumberAnimation { from: 0; to: bit.start; duration: 9000 * bit.other * (0.8 + bit.chance) }
            }
            SequentialAnimation on opacity {
                running: deco.moving && deco.visible && bit.flying; loops: Animation.Infinite
                NumberAnimation { to: 0.15; duration: 900 + 1500 * bit.chance }
                NumberAnimation { to: 0.9; duration: 900 + 1500 * bit.chance }
            }
            SequentialAnimation on x {
                running: deco.moving && deco.visible; loops: Animation.Infinite
                readonly property real middle: deco.width * (index + 0.5) / deco.many
                NumberAnimation { to: deco.width * (index + 0.5) / deco.many + 14 + 14 * bit.chance; duration: 1700 + 1300 * bit.chance; easing.type: Easing.InOutSine }
                NumberAnimation { to: deco.width * (index + 0.5) / deco.many - 14 - 14 * bit.chance; duration: 1700 + 1300 * bit.chance; easing.type: Easing.InOutSine }
            }
        }
    }

    // ---- the garland: a wire, and two turns of what hangs on it, so they can twinkle
    readonly property int bows: Math.max(1, Math.round((to - from) / 110))
    function hang(c, turn) {
        c.reset()
        if (season === "" || to <= from) return
        var wide = (to - from) / bows, name = kind.hangs
        if (turn === 2) {
            c.strokeStyle = kind.wire; c.lineWidth = 2
            c.beginPath(); c.moveTo(4, 3)
            if (name === "icicle") c.lineTo(4 + to - from, 3)
            else for (var b = 0; b < bows; b++) c.quadraticCurveTo(4 + wide * (b + 0.5), 3 + 2 * drop, 4 + wide * (b + 1), 3)
            c.stroke()
            return
        }
        for (var i = 0; i < bows * 4; i++) {
            if (i % 2 !== turn) continue
            var t = (i % 4 + 0.5) / 4, x = wide * (Math.floor(i / 4) + t), y = name === "icicle" ? 0 : 4 * drop * t * (1 - t)
            c.save()
            c.translate(4 + x, 3 + y); c.scale(size, size * (name === "icicle" ? 0.6 + 0.6 * ((i * 0.618) % 1) : 1))
            shape(c, name, kind.colors[i % kind.colors.length])
            c.restore()
        }
    }
    property int turn: 0
    Timer { interval: 650; repeat: true; running: deco.moving && deco.visible && deco.kind.hangs === "bulb"; onTriggered: deco.turn++ }
    Repeater {
        model: [2, 0, 1]
        Canvas {
            id: line
            x: deco.from - 4; y: deco.level; width: Math.max(1, deco.to - deco.from + 8); height: 2 * deco.drop + 30 * deco.size
            opacity: deco.kind.hangs !== "bulb" || modelData === 2 || !deco.moving || (deco.turn + modelData) % 2 ? 1 : 0.35
            Behavior on opacity { NumberAnimation { duration: 250 } }
            onPaint: deco.hang(getContext("2d"), modelData)
            onWidthChanged: requestPaint()
            Connections { target: deco; function onSeasonChanged() { line.requestPaint() } }
        }
    }

    // ---- the hat
    readonly property bool dressed: hat && ["christmas", "winter", "new year", "halloween", "summer"].indexOf(season) >= 0
    Canvas {
        id: worn
        visible: deco.dressed
        x: deco.hatX - 60; y: deco.hatY - 78; width: 130; height: 96
        scale: deco.hatSize; transformOrigin: Item.Bottom
        rotation: -9
        Connections { target: deco; function onSeasonChanged() { worn.requestPaint() } }
        onPaint: {
            var c = getContext("2d"), s = deco.season
            c.reset(); c.lineJoin = "round"
            function pom(x, y, r, color) { c.fillStyle = color; c.beginPath(); c.arc(x, y, r, 0, 7); c.fill() }
            if (s === "christmas" || s === "winter") {
                var cloth = c.createLinearGradient(20, 0, 100, 80)
                cloth.addColorStop(0, s === "christmas" ? "#e23a42" : "#5aa9e0"); cloth.addColorStop(1, s === "christmas" ? "#9c141d" : "#28629a")
                c.fillStyle = cloth
                c.beginPath(); c.moveTo(18, 76); c.bezierCurveTo(24, 34, 46, 10, 76, 10); c.bezierCurveTo(98, 12, 112, 30, 116, 50); c.bezierCurveTo(104, 40, 96, 38, 90, 42); c.bezierCurveTo(98, 52, 102, 64, 102, 76); c.closePath(); c.fill()
                c.strokeStyle = "#30000000"; c.lineWidth = 2
                c.beginPath(); c.moveTo(90, 42); c.bezierCurveTo(80, 38, 70, 40, 62, 46); c.stroke()
                for (var i = 0; i < 9; i++) pom(14 + i * 11.5, 80 - 3 * Math.sin(i / 8 * 3.14), 9, i % 2 ? "#ffffff" : "#f1f4f8")
                pom(116, 54, 10, "#ffffff"); pom(113, 51, 4, "#f1f4f8")
            } else if (s === "new year") {
                c.beginPath(); c.moveTo(60, 8); c.lineTo(92, 84); c.quadraticCurveTo(60, 94, 28, 84); c.closePath()
                c.fillStyle = "#6a4bd6"; c.fill(); c.save(); c.clip()
                c.strokeStyle = "#ffd76a"; c.lineWidth = 7
                for (var n = 0; n < 5; n++) { c.beginPath(); c.moveTo(14, 34 + n * 20); c.lineTo(104, 14 + n * 20); c.stroke() }
                c.restore()
                for (var k = 0; k < 8; k++) { c.strokeStyle = k % 2 ? "#ffd76a" : "#ff8fc7"; c.lineWidth = 3; c.beginPath(); c.moveTo(60, 10); c.lineTo(60 + 11 * Math.cos(k * 0.785), 10 + 9 * Math.sin(k * 0.785)); c.stroke() }
            } else if (s === "halloween") {
                c.fillStyle = "#2b1b3d"; c.strokeStyle = "#7a4fb0"; c.lineWidth = 1.5
                c.beginPath(); c.moveTo(30, 78); c.bezierCurveTo(40, 50, 46, 26, 74, 6); c.bezierCurveTo(70, 20, 80, 26, 76, 36); c.bezierCurveTo(82, 52, 86, 66, 92, 78); c.closePath(); c.fill(); c.stroke()
                c.beginPath(); c.save(); c.translate(61, 80); c.scale(1, 0.2); c.arc(0, 0, 58, 0, 7); c.restore(); c.fill(); c.stroke()
                c.fillStyle = "#ff8a1f"; c.beginPath(); c.moveTo(33, 68); c.lineTo(88, 68); c.lineTo(92, 78); c.quadraticCurveTo(61, 84, 30, 78); c.closePath(); c.fill()
                c.strokeStyle = "#ffe08a"; c.lineWidth = 3; c.strokeRect(54, 68, 14, 11)
            } else if (s === "summer") {
                c.fillStyle = "#e2bd72"; c.strokeStyle = "#a9803a"; c.lineWidth = 1.5
                c.beginPath(); c.moveTo(32, 78); c.bezierCurveTo(32, 34, 90, 34, 90, 78); c.closePath(); c.fill(); c.stroke()
                c.beginPath(); c.save(); c.translate(61, 80); c.scale(1, 0.18); c.arc(0, 0, 58, 0, 7); c.restore(); c.fill(); c.stroke()
                c.fillStyle = "#e0503c"; c.beginPath(); c.moveTo(32, 66); c.lineTo(90, 66); c.lineTo(90, 77); c.quadraticCurveTo(61, 82, 32, 77); c.closePath(); c.fill()
            }
        }
    }
}
