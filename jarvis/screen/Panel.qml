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
    property bool watching: false   // he follows what is on the user's screen
    property bool still: false      // decorations that don't move
    property bool stays: false      // in the app's window, where it never goes away
    property string theme: "tenna"
    property string season: ""       // which decorations are up, if any
    property string sign: ""         // what Tenna's sign says then
    property var poses: ({})        // the user's own pictures: listening, thinking and talking
    width: drawing.width; height: drawing.height

    function show(news) {
        if (news.number === number) return
        if (news.season !== undefined) { season = news.season; sign = news.sign }     // the app sets these itself
        watching = news.watching === true
        heard = news.heard
        reply = news.reply
        mode = news.mode
        number = news.number     // last, because the drawings start moving when it changes
        // Long answers stay long enough to read. The others only end by themselves if Jarvis got stuck.
        hide.interval = mode === "listening" ? 15000 : mode === "thinking" ? 120000 : Math.min(30000, 4000 + 70 * reply.length)
        if (!stays) hide.restart()
    }

    // Where the X goes, and it stays while the mouse is on it.
    readonly property var corner: drawing.item ? drawing.item.deco : null
    function hold(wanted) { if (!stays) { hide.stop(); if (!wanted) { hide.interval = 4000; hide.restart() } } }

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
        opacity: panel.shown || panel.stays ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 220 } }
        // Set before it is made, so its first picture is already right.
        function draw() { setSource(({ jarvis: "IronMan.qml", ultron: "Ultron.qml" })[panel.theme] || "Tenna.qml", { panel: panel }) }
        Component.onCompleted: draw()
        Connections { target: panel; function onThemeChanged() { drawing.draw() } }
    }
    Rectangle {
        visible: panel.watching
        anchors { bottom: parent.bottom; horizontalCenter: parent.horizontalCenter; bottomMargin: panel.shown ? -34 : 0 }
        width: eye.width + 34; height: 26; radius: 13
        color: "#cc101418"; border { color: "#ff5a5a"; width: 1 }
        Rectangle { x: 11; anchors.verticalCenter: parent.verticalCenter; width: 8; height: 8; radius: 4; color: "#ff5a5a" }
        Text { id: eye; x: 25; anchors.verticalCenter: parent.verticalCenter; text: "Watching"; color: "white"; font.pixelSize: 13 }
    }
    Season {
        visible: panel.shown || panel.stays
        readonly property var spot: drawing.item ? drawing.item.deco : null
        anchors.fill: parent
        season: spot ? panel.season : ""
        moving: panel.shown && !panel.still
        from: spot ? spot.from : 0; to: spot ? spot.to : 0; level: spot ? spot.level : 0
        drop: 7; size: 0.72; calm: 0.55
        hat: !!spot && spot.hatSize > 0; hatX: spot ? spot.hatX : 0; hatY: spot ? spot.hatY : 0; hatSize: spot ? Math.max(0.1, spot.hatSize) : 1
        many: 14
    }
}
