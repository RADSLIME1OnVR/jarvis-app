// The round, turning part. Every ring is painted once and then only turned, which costs very little.
import QtQuick 2.15

Item {
    id: reactor
    property color glow: "#5fd4ff"
    property bool busy: false       // turn faster while thinking
    property bool pulsing: false    // breathe while listening or talking
    property bool moving: true
    width: 140; height: 140

    onGlowChanged: { outer.requestPaint(); middle.requestPaint(); ticks.requestPaint(); core.requestPaint() }

    function ring(context, radius, thickness, pieces, gap, strength) {
        context.reset()
        context.translate(width / 2, height / 2)
        context.strokeStyle = Qt.rgba(glow.r, glow.g, glow.b, strength)
        context.lineWidth = thickness
        for (var i = 0; i < pieces; i++) {
            var start = i * 2 * Math.PI / pieces
            context.beginPath()
            context.arc(0, 0, radius, start, start + 2 * Math.PI / pieces - gap)
            context.stroke()
        }
    }

    Canvas {
        id: ticks
        anchors.fill: parent
        onPaint: reactor.ring(getContext("2d"), 66, 4, 60, 0.075, 0.45)
    }
    Canvas {
        id: outer
        anchors.fill: parent
        onPaint: reactor.ring(getContext("2d"), 56, 3, 3, 0.5, 0.95)
        RotationAnimator on rotation {
            from: 0; to: 360; loops: Animation.Infinite; running: reactor.moving
            duration: reactor.busy ? 1500 : 9000
        }
    }
    Canvas {
        id: middle
        anchors.fill: parent
        onPaint: reactor.ring(getContext("2d"), 43, 7, 10, 0.16, 0.7)
        RotationAnimator on rotation {
            from: 360; to: 0; loops: Animation.Infinite; running: reactor.moving
            duration: reactor.busy ? 2500 : 14000
        }
    }
    Canvas {
        id: core
        anchors.fill: parent
        onPaint: {
            var context = getContext("2d")
            context.reset()
            var light = context.createRadialGradient(70, 70, 2, 70, 70, 34)
            light.addColorStop(0, Qt.rgba(1, 1, 1, 0.95))
            light.addColorStop(0.35, Qt.rgba(reactor.glow.r, reactor.glow.g, reactor.glow.b, 0.85))
            light.addColorStop(1, Qt.rgba(reactor.glow.r, reactor.glow.g, reactor.glow.b, 0))
            context.fillStyle = light
            context.fillRect(0, 0, width, height)
        }
        SequentialAnimation on scale {
            running: reactor.moving && reactor.pulsing
            loops: Animation.Infinite
            alwaysRunToEnd: true
            NumberAnimation { from: 0.8; to: 1.15; duration: 450; easing.type: Easing.InOutSine }
            NumberAnimation { from: 1.15; to: 0.8; duration: 450; easing.type: Easing.InOutSine }
        }
    }
}
