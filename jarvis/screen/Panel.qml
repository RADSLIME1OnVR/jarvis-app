// What the screen shows. Jarvis writes a small file, and this reads it a few times a second.
import QtQuick 2.15

Item {
    id: panel
    property string file: ""
    property string mode: "off"     // listening, thinking, done or off
    property string heard: ""
    property string reply: ""
    property int number: -1
    readonly property bool shown: mode !== "off"
    property bool stays: false      // in the app's window, where it never goes away
    property string theme: "tenna"
    property var poses: ({})        // the user's own pictures: listening, thinking and talking
    width: drawing.width; height: drawing.height

    function show(news) {
        if (news.number === number) return
        heard = news.heard
        reply = news.reply
        mode = news.mode
        number = news.number     // last, because the drawings start moving when it changes
        // Long answers stay long enough to read. The others only end by themselves if Jarvis got stuck.
        hide.interval = mode === "listening" ? 15000 : mode === "thinking" ? 120000 : Math.min(30000, 4000 + 70 * reply.length)
        if (!stays) hide.restart()
    }

    function read() {
        var request = new XMLHttpRequest()
        request.onreadystatechange = function() {
            if (request.readyState !== XMLHttpRequest.DONE) return
            if (!request.responseText) return Qt.quit()     // Jarvis removes the file when he closes
            try { panel.show(JSON.parse(request.responseText)) } catch (halfWritten) {}
        }
        request.open("GET", panel.file)
        request.send()
    }

    Timer { interval: 150; repeat: true; running: panel.file !== ""; triggeredOnStart: true; onTriggered: panel.read() }
    Timer { id: hide; onTriggered: panel.mode = "off" }

    Loader {
        id: drawing
        // Set before it is made, so its first picture is already right.
        function draw() { setSource(({ jarvis: "IronMan.qml", ultron: "Ultron.qml" })[panel.theme] || "Tenna.qml", { panel: panel }) }
        Component.onCompleted: draw()
        Connections { target: panel; function onThemeChanged() { drawing.draw() } }
    }
}
