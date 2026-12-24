// The place he stands in on the home page. Painted once for each theme, so it costs nothing while it is there.
import QtQuick

Item {
    id: stage
    property var look
    clip: true
    Canvas {
        id: scene
        anchors.fill: parent
        Connections { target: stage.look; function onThemeChanged() { scene.requestPaint() } }
        onPaint: {
            const c = getContext("2d"), w = width, h = height
            c.reset()
            stage.look.tenna ? studio(c, w, h) : stage.look.ultron ? forge(c, w, h) : workshop(c, w, h)
            const back = stage.look.back, dim = c.createLinearGradient(0, 0, 0, 150)     // so the words on top can be read
            dim.addColorStop(0, Qt.rgba(back.r, back.g, back.b, 0.88)); dim.addColorStop(0.5, Qt.rgba(back.r, back.g, back.b, 0.6)); dim.addColorStop(1, Qt.rgba(back.r, back.g, back.b, 0))
            c.fillStyle = dim; c.fillRect(0, 0, w, 150)
        }

        function studio(c, w, h) {       // a TV studio: curtain, two spotlights and a checkered floor
            const floor = h * 0.72
            const wall = c.createLinearGradient(0, 0, 0, floor)
            wall.addColorStop(0, "#2a0a24"); wall.addColorStop(1, "#4a1233")
            c.fillStyle = wall; c.fillRect(0, 0, w, floor)
            for (let x = 0; x < w; x += 44) {
                const fold = c.createLinearGradient(x, 0, x + 44, 0)
                fold.addColorStop(0, "#00000000"); fold.addColorStop(0.5, "#40e0304a"); fold.addColorStop(1, "#60000000")
                c.fillStyle = fold; c.fillRect(x, 0, 44, floor)
            }
            const rows = [0, 0.1, 0.24, 0.45, 0.74, 1.12]
            for (let r = 0; r < rows.length - 1; r++) {
                const top = floor + (h - floor) * rows[r], bottom = floor + (h - floor) * rows[r + 1]
                const near = 1 + rows[r] * 1.7, nearer = 1 + rows[r + 1] * 1.7
                for (let n = -16; n < 16; n++) {
                    c.fillStyle = (n + r) % 2 ? "#5b2c7e" : "#2c1244"
                    c.beginPath()
                    c.moveTo(w / 2 + n * 52 * near, top); c.lineTo(w / 2 + (n + 1) * 52 * near, top)
                    c.lineTo(w / 2 + (n + 1) * 52 * nearer, bottom); c.lineTo(w / 2 + n * 52 * nearer, bottom)
                    c.fill()
                }
            }
            for (const [from, to] of [[w * 0.86, w * 0.36], [w * 0.98, w * 0.62]]) {
                const light = c.createLinearGradient(from, 0, to, h)
                light.addColorStop(0, "#50ffe98a"); light.addColorStop(1, "#05ffe98a")
                c.fillStyle = light
                c.beginPath(); c.moveTo(from - 8, 0); c.lineTo(from + 8, 0); c.lineTo(to + 130, h); c.lineTo(to - 130, h); c.fill()
            }
        }

        function workshop(c, w, h) {     // a drawing board with the rings of something being designed
            const back = c.createRadialGradient(w * 0.3, h * 0.62, 20, w * 0.3, h * 0.62, w * 0.8)
            back.addColorStop(0, "#12384c"); back.addColorStop(1, "#071219")
            c.fillStyle = back; c.fillRect(0, 0, w, h)
            c.lineWidth = 1
            for (let x = 0; x < w; x += 24) { c.strokeStyle = x % 120 ? "#0d5fd4ff" : "#205fd4ff"; c.beginPath(); c.moveTo(x + 0.5, 0); c.lineTo(x + 0.5, h); c.stroke() }
            for (let y = 0; y < h; y += 24) { c.strokeStyle = y % 120 ? "#0d5fd4ff" : "#205fd4ff"; c.beginPath(); c.moveTo(0, y + 0.5); c.lineTo(w, y + 0.5); c.stroke() }
            const x = w - 150, y = 96
            for (const [r, from, to, strength] of [[60, 0, 6.3, "#305fd4ff"], [96, 0.6, 3.9, "#505fd4ff"], [102, 2, 2.7, "#a05fd4ff"], [150, 1.2, 4.4, "#285fd4ff"], [210, 1.6, 3.6, "#205fd4ff"]]) {
                c.strokeStyle = strength; c.lineWidth = r === 102 ? 4 : 1.5
                c.beginPath(); c.arc(x, y, r, from, to); c.stroke()
            }
            c.strokeStyle = "#305fd4ff"; c.lineWidth = 1
            for (let a = 0; a < 6.28; a += 0.105) { c.beginPath(); c.moveTo(x + 120 * Math.cos(a), y + 120 * Math.sin(a)); c.lineTo(x + 126 * Math.cos(a), y + 126 * Math.sin(a)); c.stroke() }
        }

        function forge(c, w, h) {        // dark steel plates with the light of a forge behind them
            const back = c.createLinearGradient(0, 0, 0, h)
            back.addColorStop(0, "#161417"); back.addColorStop(1, "#2a1314")
            c.fillStyle = back; c.fillRect(0, 0, w, h)
            const fire = c.createRadialGradient(w * 0.24, h * 1.05, 10, w * 0.24, h * 1.05, w * 0.55)
            fire.addColorStop(0, "#b0ff3b2f"); fire.addColorStop(0.5, "#40a01a14"); fire.addColorStop(1, "#00000000")
            c.fillStyle = fire; c.fillRect(0, 0, w, h)
            const lean = h * 0.45
            for (let n = -1; n * 150 < w + lean; n++) {
                const x = n * 150
                const plate = c.createLinearGradient(x, 0, x + 150, 0)
                plate.addColorStop(0, "#22ffffff"); plate.addColorStop(0.03, "#07ffffff"); plate.addColorStop(1, "#38000000")
                c.fillStyle = plate
                c.beginPath(); c.moveTo(x, 0); c.lineTo(x + 146, 0); c.lineTo(x + 146 - lean, h); c.lineTo(x - lean, h); c.fill()
                c.strokeStyle = "#70000000"; c.lineWidth = 3
                c.beginPath(); c.moveTo(x + 148, 0); c.lineTo(x + 148 - lean, h); c.stroke()
            }
        }
    }
    Rectangle { anchors.fill: parent; color: "transparent"; border { width: 1; color: stage.look.line } }
}
