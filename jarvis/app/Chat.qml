// The conversation, spoken and typed, with a line to type in.
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic

Item {
    id: page
    property var look
    property string he
    property var doing: ({})
    property var talk: []
    readonly property bool on: !!doing.running && !!doing.ready
    readonly property bool busy: doing.mode === "thinking" || doing.mode === "writing"
    onTalkChanged: sort()
    onDoingChanged: sort()
    Component.onCompleted: { sort(); line.forceActiveFocus() }

    // Changes only the bubbles that are new, so the list keeps its place.
    function sort() {
        const rows = talk.slice()
        if (on && busy) rows.push({ who: "him", words: doing.mode === "writing" && doing.reply ? doing.reply : "...", at: "" })
        for (let i = 0; i < rows.length; i++) {
            if (i >= bubbles.count) bubbles.append(rows[i])
            else if (bubbles.get(i).words !== rows[i].words || bubbles.get(i).who !== rows[i].who || bubbles.get(i).at !== rows[i].at) bubbles.set(i, rows[i])
        }
        if (bubbles.count > rows.length) bubbles.remove(rows.length, bubbles.count - rows.length)
        if (list.follows) Qt.callLater(list.positionViewAtEnd)
    }
    function send() {
        if (!on || line.text.trim() === "") return
        if (jarvis.tell(line.text)) { line.text = ""; list.follows = true }
    }
    ListModel { id: bubbles }

    ColumnLayout {
        anchors { fill: parent; margins: 30 }
        spacing: 12
        RowLayout {
            spacing: 8
            Text { text: "Chat"; Layout.fillWidth: true; color: page.look.accent; font { family: page.look.title; pixelSize: page.look.big } }
            Push { id: copy; property int shown: jarvis.oddChats; look: page.look; visible: shown > 0; text: "Copy odd chats (" + shown + ")"; onClicked: { jarvis.copyOdd(); shown = Qt.binding(() => jarvis.oddChats) } }
            Push { look: page.look; visible: bubbles.count > 0; text: "That was weird"; onClicked: { jarvis.saveOdd(); copy.shown = Qt.binding(() => jarvis.oddChats) } }
        }
        ListView {
            id: list
            property bool follows: true     // stays at the newest message, unless the user scrolls up
            Layout.fillWidth: true; Layout.fillHeight: true
            clip: true; spacing: 10
            model: bubbles
            boundsBehavior: Flickable.StopAtBounds
            onMovementEnded: follows = atYEnd
            onContentHeightChanged: if (follows) Qt.callLater(positionViewAtEnd)
            onHeightChanged: if (follows) Qt.callLater(positionViewAtEnd)
            ScrollBar.vertical: ScrollBar { onPressedChanged: if (!pressed) list.follows = list.atYEnd }
            delegate: Item {
                id: row
                required property string who
                required property string words
                required property string at
                readonly property bool mine: who === "you"
                width: list.width; height: bubble.height
                Rectangle {
                    id: bubble
                    anchors.right: row.mine ? parent.right : undefined
                    anchors.rightMargin: 14
                    width: Math.min(row.width * 0.78, Math.max(words.implicitWidth, name.implicitWidth) + 28)
                    height: name.height + words.height + 22
                    radius: page.look.round
                    color: row.mine ? page.look.strong : page.look.card
                    border { width: row.mine ? 0 : 1; color: page.look.line }
                    Text {
                        id: name
                        x: 14; y: 8
                        text: (row.mine ? "You" : page.he) + (row.at ? "  " + row.at : "")
                        color: row.mine ? "white" : page.look.accent; opacity: row.mine ? 0.75 : 1
                        font.pixelSize: 12
                    }
                    TextEdit {
                        id: words
                        x: 14; y: name.y + name.height + 3; width: bubble.width - 28
                        text: row.words; textFormat: TextEdit.PlainText
                        color: page.look.text; font.pixelSize: 15
                        wrapMode: TextEdit.Wrap
                        readOnly: true; selectByMouse: true
                        selectionColor: page.look.accent; selectedTextColor: page.look.ink
                    }
                }
            }
            Text {
                anchors.centerIn: parent; width: parent.width * 0.7
                visible: bubbles.count === 0
                text: !page.on ? (page.doing.starting || page.doing.running ? "One moment, he is waking up." : page.he + " is off. Turn him on to chat with him.")
                    : "Type here or just talk. Everything you two say shows up on this page until he closes."
                color: page.look.dim; font.pixelSize: 15; wrapMode: Text.Wrap; horizontalAlignment: Text.AlignHCenter
            }
        }
        RowLayout {
            spacing: 8
            Field {
                id: line
                look: page.look; Layout.fillWidth: true; implicitHeight: 44
                enabled: page.on
                maximumLength: 4000
                placeholderText: page.on ? "Ask him something, or give him a command" : ""
                onAccepted: page.send()
            }
            Push { look: page.look; main: true; visible: page.on; implicitHeight: 44; text: "Send"; enabled: line.text.trim() !== ""; onClicked: page.send() }
            Push { look: page.look; main: true; visible: !page.on; implicitHeight: 44; text: "Turn on"; enabled: !page.doing.running && !page.doing.starting; onClicked: jarvis.start("") }
        }
        Text { text: "He doesn't say typed answers out loud."; color: page.look.dim; font.pixelSize: 12 }
    }
}
