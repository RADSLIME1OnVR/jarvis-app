// The window: a list of pages on the left, and the open page on the right.
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic
import QtQuick.Dialogs
import "../screen"

ApplicationWindow {
    id: window
    width: 1120; height: 760
    minimumWidth: 900; minimumHeight: 620
    visible: true
    title: he
    color: look.back
    onVisibilityChanged: jarvis.visibleNow(window.visibility !== Window.Hidden && window.visibility !== Window.Minimized)

    Look { id: look; theme: jarvis.theme }
    property int page: startPage
    readonly property var doing: jarvis.status
    readonly property var themes: [["tenna", "Tenna", "TV host, talking sounds, showman"], ["jarvis", "Jarvis", "Iron Man reactor, spoken words, butler"], ["ultron", "Ultron", "Red-eyed robot, deep voice, sarcastic"]]
    readonly property string he: themes.find(t => t[0] === look.theme)[1]
    readonly property var names: ["Home", "Chat", "Themes", "Look", "Voice", "Personality", "Brain", "Memory", "Games", "Routines", "Experimental", "Privacy", "Updates"]
    readonly property var groups: [["", ["Home", "Chat"]], ["Who he is", ["Themes", "Personality", "Voice", "Brain", "Memory"]], ["What he does", ["Games", "Routines", "Experimental"]], ["The app", ["Look", "Privacy", "Updates"]]]
    // To the running Jarvis, who remembers the conversation. When he is off, only the command itself is done.
    function tell(words) { if (doing.running && jarvis.tell(words)) page = names.indexOf("Chat"); else if (!doing.running) jarvis.command(words) }
    function settingsOf(title) { const found = jarvis.pages.find(p => p.title === title); return found ? found.rows : [] }

    Rectangle {
        id: side
        width: 216
        anchors { left: parent.left; top: parent.top; bottom: parent.bottom }
        color: look.side
        Season { anchors.fill: parent; season: jarvis.season; many: 0; size: 0.62; drop: 6; to: width; level: -2 }
        Row {
            id: sign
            x: 18; y: jarvis.season === "" ? 18 : 24; spacing: 10
            Image { source: "icon.svg"; sourceSize { width: 38; height: 38 } anchors.verticalCenter: parent.verticalCenter }
            Text { text: window.he; color: look.accent; anchors.verticalCenter: parent.verticalCenter; font { family: look.title; pixelSize: look.big } }
        }
        Flickable {
            anchors { left: parent.left; right: parent.right; top: sign.bottom; topMargin: jarvis.season === "" ? 14 : 8; bottom: power.top; bottomMargin: 8 }
            contentHeight: pages.height; clip: true; boundsBehavior: Flickable.StopAtBounds
            Column {
                id: pages
                width: parent.width
                Repeater {
                    model: window.groups
                    Column {
                        id: group
                        required property var modelData
                        width: pages.width
                        Text { leftPadding: 20; topPadding: 12; bottomPadding: 4; visible: text !== ""; text: group.modelData[0]; color: look.dim; opacity: 0.75; font.pixelSize: 12 }
                        Repeater {
                            model: group.modelData[1]
                            AbstractButton {
                                id: entry
                                required property string modelData
                                readonly property int number: window.names.indexOf(modelData)
                                readonly property bool open: window.page === number
                                width: pages.width; height: 34
                                onClicked: window.page = number
                                Accessible.name: modelData
                                background: Rectangle {
                                    color: entry.open ? look.strong : entry.hovered ? look.card : "transparent"
                                    border { width: entry.visualFocus ? 2 : 0; color: "white" }
                                }
                                contentItem: Text { leftPadding: 20; text: entry.modelData; color: entry.open ? "white" : look.text; opacity: entry.open || entry.hovered ? 1 : 0.8; verticalAlignment: Text.AlignVCenter; font { family: look.title; pixelSize: look.entry } }
                                HoverHandler { cursorShape: Qt.PointingHandCursor }
                            }
                        }
                    }
                }
            }
        }
        // On and off, from every page.
        Rectangle {
            id: power
            anchors { left: parent.left; right: parent.right; bottom: foot.top; margins: 12; bottomMargin: 6 }
            height: 88; radius: look.round; color: look.card
            border { width: 1; color: look.line }
            Rectangle {
                id: lamp
                x: 14; y: 18; width: 10; height: 10; radius: look.tenna ? 0 : 5
                color: doing.starting ? "#f0b429" : !doing.running ? look.dim : doing.lesson ? look.accent : doing.muted ? "#e5534b" : "#4cc38a"
            }
            Text {
                anchors { left: lamp.right; leftMargin: 9; right: turn.left; verticalCenter: lamp.verticalCenter }
                text: doing.starting ? "Waking up" : !doing.running ? "Off" : doing.lesson ? "Learning..." : doing.muted ? "Muted" : doing.watching ? "Watching your screen" : doing.gaming ? "Gaming mode" : "Listening"
                color: look.text; font.pixelSize: 14; elide: Text.ElideRight
            }
            Toggle {
                id: turn
                look: window.look; width: 50; height: 26
                anchors { right: parent.right; rightMargin: 12; verticalCenter: lamp.verticalCenter }
                checked: !!doing.running || !!doing.starting
                Accessible.name: "Turn him on or off"
                onToggled: {
                    checked ? jarvis.start("") : jarvis.stop()
                    checked = Qt.binding(() => !!doing.running || !!doing.starting)
                }
            }
            AbstractButton {
                id: mute
                enabled: !!doing.running && !doing.lesson
                anchors { left: parent.left; right: parent.horizontalCenter; bottom: parent.bottom; margins: 8; rightMargin: 3 }
                height: 32; opacity: enabled ? 1 : 0.4
                onClicked: jarvis.toggleMute()
                Accessible.name: contentItem.text + " the microphone"
                background: Rectangle { radius: look.round; color: mute.hovered ? look.line : "transparent"; border { width: mute.visualFocus ? 2 : 1; color: mute.visualFocus ? "white" : look.line } }
                contentItem: Text { text: doing.muted ? "Unmute" : "Mute"; color: look.text; font.pixelSize: 13; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                HoverHandler { cursorShape: Qt.PointingHandCursor }
            }
            AbstractButton {        // the window's own X only closes the window, and he goes on listening
                id: closing
                anchors { left: parent.horizontalCenter; right: parent.right; bottom: parent.bottom; margins: 8; leftMargin: 3 }
                height: 32
                onClicked: jarvis.closeAll()
                Accessible.name: "Turn " + window.he + " off and close this window"
                ToolTip { visible: closing.hovered; delay: 400; text: closing.Accessible.name }
                background: Rectangle { radius: look.round; color: closing.hovered ? "#c0392b" : "transparent"; border { width: closing.visualFocus ? 2 : 1; color: closing.visualFocus ? "white" : closing.hovered ? "#c0392b" : look.line } }
                contentItem: Text { text: "Close"; color: closing.hovered ? "white" : look.text; font.pixelSize: 13; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                HoverHandler { cursorShape: Qt.PointingHandCursor }
            }
        }
        Item {
            id: foot
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
            height: 36
            AbstractButton {
                id: file
                x: 12; anchors.verticalCenter: parent.verticalCenter
                leftPadding: 6; rightPadding: 6; height: 26
                onClicked: jarvis.openConfig()
                Accessible.name: "Open the config file"
                background: Rectangle { radius: look.round; color: file.hovered ? look.card : "transparent"; border { width: file.visualFocus ? 2 : 0; color: "white" } }
                contentItem: Text { text: "Config file..."; color: look.dim; font.pixelSize: 13; verticalAlignment: Text.AlignVCenter }
                HoverHandler { cursorShape: Qt.PointingHandCursor }
            }
            Text { anchors { right: parent.right; rightMargin: 16; verticalCenter: parent.verticalCenter } text: jarvis.version; color: look.dim; font.pixelSize: 13 }
        }
    }

    Loader {
        id: body
        anchors { left: side.right; right: parent.right; top: parent.top; bottom: parent.bottom }
        sourceComponent: ({ "Home": home, "Chat": chatPage, "Memory": memory, "Routines": routinesPage, "Updates": updates })[window.names[window.page]] || plain
    }

    // ---- the conversation
    Component { id: chatPage; Chat { look: window.look; he: window.he; doing: window.doing; talk: jarvis.talk } }

    // ---- a page with only settings
    component Page: ScrollView {
        id: scroll
        property string title
        property string about: ""
        default property alias content: column.data
        contentWidth: availableWidth
        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
        Item {
            width: scroll.availableWidth
            implicitHeight: column.implicitHeight + 60
            ColumnLayout {
                id: column
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: 30 }
                spacing: 10
                Text { visible: text !== ""; text: scroll.title; color: look.accent; font { family: look.title; pixelSize: look.big } }
                Text { visible: text !== ""; text: scroll.about; color: look.dim; font.pixelSize: 14; wrapMode: Text.Wrap; Layout.fillWidth: true; Layout.bottomMargin: 6 }
            }
        }
    }
    component Settings: Rectangle {
        id: rows
        visible: all.length > 0
        Layout.fillWidth: true
        implicitHeight: list.implicitHeight
        color: look.card; radius: look.round
        border { width: 1; color: look.line }
        property string of
        property var all: window.settingsOf(of)
        ColumnLayout {
            id: list
            anchors { left: parent.left; right: parent.right }
            spacing: 0
            Repeater {
                // Only the values change when something is saved, so the page keeps its place.
                model: 0
                readonly property int needed: rows.all.length
                onNeededChanged: model = needed
                Component.onCompleted: model = needed
                delegate: SettingRow { required property int index; first: index === 0; look: window.look; setting: rows.all[index] || ({ kind: "none", label: "", help: "", value: "", choices: [] }); Layout.fillWidth: true }
            }
        }
    }
    property alias look: look

    Component {
        id: plain
        Page {
            id: only
            title: window.names[window.page]
            about: ({
                "Themes": "A theme changes his look, his voice and his personality. You can also say “" + window.he + ", change into " + (look.ultron ? "Jarvis" : "Ultron") + "”.",
                "Look": "Changes work from your next command, without a restart.",
                "Voice": look.tenna ? "In the Tenna theme he makes talking sounds and you read his answers. When you can't see him, he uses words." : "",
                "Brain": "For questions and chats. It runs on this PC, with Ollama.",
                "Games": "In gaming mode he uses less of the PC and stays quiet unless you ask him something.",
                "Experimental": "New things to try. They may still change, and some may not work well yet.",
                "Privacy": "Nothing he hears leaves this PC. Only searches and the weather use the internet."
            })[title] || ""
            ThemePicker { visible: only.title === "Themes"; Layout.fillWidth: true; Layout.bottomMargin: 6 }
            Card {
                visible: only.title === "Personality"; Layout.fillWidth: true
                Label { text: "What this theme tells him"; color: look.dim; font.pixelSize: 13 }
                Label { text: "“" + jarvis.themeInstructions + "”"; font.pixelSize: 15 }
                Label { color: look.dim; font.pixelSize: 13; text: "Every theme remembers its own personality. Pick one below for " + window.he + "." }
            }
            SetupCard { visible: only.title === "Brain" && Qt.platform.os === "windows" && (jarvis.brain === "" || jarvis.setup.running); Layout.fillWidth: true }
            BrainCard { visible: only.title === "Brain" && !(Qt.platform.os === "windows" && jarvis.brain === ""); Layout.fillWidth: true }
            SpotCard { visible: only.title === "Look"; Layout.fillWidth: true }
            VoiceCard { visible: only.title === "Voice"; Layout.fillWidth: true }
            Settings { of: only.title }
            OwnFiles { visible: only.title === "Themes"; Layout.fillWidth: true }
            Table {
                visible: only.title === "Games"; Layout.fillWidth: true; Layout.topMargin: 14
                look: window.look; section: "when_playing"; title: "When a game starts"
                help: "Things he does by himself. Write the name of the game as it is in Steam. Add the word closed for when it ends."
                first: "Terraria"; second: "set the volume to 40, open Discord"
            }
            Table {
                visible: only.title === "Games"; Layout.fillWidth: true; Layout.topMargin: 14
                look: window.look; section: "game_commands"; title: "Your own commands in a game"
                help: "They only work in that game. Write the game, a colon, and what you say. On the right, what he does, such as press H."
                first: "Terraria: heal me"; second: "press H"
            }
            HistoryCard { visible: only.title === "Privacy"; Layout.fillWidth: true }
        }
    }

    component Card: Rectangle {
        default property alias content: inside.data
        color: look.card; radius: look.round
        border { width: 1; color: look.line }
        implicitHeight: inside.implicitHeight + 30
        ColumnLayout { id: inside; anchors { left: parent.left; right: parent.right; top: parent.top; margins: 15 } spacing: 10 }
    }
    component Label: Text { color: look.text; font.pixelSize: 14; wrapMode: Text.Wrap; Layout.fillWidth: true }

    component ThemePicker: RowLayout {
        spacing: 12
        Repeater {
            model: window.themes
            AbstractButton {
                id: choice
                required property var modelData
                readonly property bool chosen: jarvis.theme === modelData[0]
                Layout.fillWidth: true; Layout.preferredWidth: 1
                implicitHeight: 196
                onClicked: jarvis.becomes(modelData[0])
                Accessible.name: modelData[1] + " theme"
                Look { id: own; theme: choice.modelData[0] }
                background: Rectangle { color: own.back; radius: own.round; border { width: choice.chosen || choice.visualFocus ? 3 : 1; color: choice.visualFocus ? "white" : choice.chosen || choice.hovered ? own.accent : own.line } }
                contentItem: Item {
                    clip: true
                    Panel {
                        id: small
                        // Off, so the picture stands still.
                        theme: choice.modelData[0]; poses: jarvis.pictures; stays: true
                        season: jarvis.season; sign: jarvis.seasonSign; still: true
                        reply: ({ tenna: "It's TV time!", jarvis: "At your service.", ultron: "There are no strings on me." })[choice.modelData[0]]
                        transformOrigin: Item.BottomLeft
                        scale: (parent.width - 16) / Math.max(1, width)
                        x: 8; y: 120 - height - (theme === "tenna" ? 0 : 60 - height * scale / 2)
                    }
                    Rectangle { anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 3 } height: 66; color: own.side }
                    Text { x: 16; y: parent.height - 62; text: choice.modelData[1] + (choice.chosen ? ", on now" : ""); color: own.accent; font { family: own.title; pixelSize: own.middle } }
                    Text { x: 16; y: parent.height - 32; width: parent.width - 28; elide: Text.ElideRight; text: choice.modelData[2]; color: own.dim; font.pixelSize: 13 }
                }
                HoverHandler { cursorShape: Qt.PointingHandCursor }
            }
        }
    }

    component OwnFiles: Card {
        Label { text: "Your own pictures and sounds for the Tenna theme" }
        Label { color: look.dim; font.pixelSize: 13; text: "Pictures are a zip file with listening.png, thinking.png, talking-1.png and so on. A sound can be one recording with many talking sounds in a row." }
        Flow {
            Layout.fillWidth: true; spacing: 8
            Push { look: window.look; text: "Pick pictures..."; onClicked: pickPictures.open() }
            Push { look: window.look; text: "Pick a sound..."; onClicked: pickSound.open() }
            Push { look: window.look; text: "Usual pictures"; onClicked: jarvis.usualPictures() }
            Push { look: window.look; text: "Usual sounds"; onClicked: jarvis.usualSounds() }
        }
    }
    FileDialog { id: pickPictures; title: "Pictures for the Tenna theme"; nameFilters: ["Zip files (*.zip)"]; onAccepted: jarvis.usePictures(selectedFile) }
    FileDialog { id: pickSound; title: "Talking sounds for the Tenna theme"; nameFilters: ["Sounds (*.mp3 *.wav *.ogg *.flac *.opus)"]; onAccepted: jarvis.useSounds(selectedFile) }

    // A small picture of the screen, in which the user drags him to his spot.
    component SpotCard: Card {
        id: spot
        readonly property var rows: window.settingsOf("Look")
        function now(name, usual) { const found = rows.find(r => r.name === name); return found ? found.value : usual }
        readonly property string place: now("place", "bottom")
        readonly property real size: Number(now("size", 1)) || 1
        readonly property var own: /^(\d+)% (\d+)%$/.exec(place)
        readonly property real across: own ? own[1] / 100 : place.indexOf("left") >= 0 ? 0 : place.indexOf("right") >= 0 ? 1 : 0.5
        readonly property real down: own ? own[2] / 100 : place.indexOf("top") >= 0 ? 0 : 1
        Label { text: "His spot on your screen"; color: look.accent; font { family: look.title; pixelSize: look.middle } }
        Label { color: look.dim; font.pixelSize: 13; text: "Drag him where you want him. He shows up there right away if he is on. You can also say “" + window.he + ", make yourself smaller” or “move the chat bar to the top left”." }
        Rectangle {
            id: small
            readonly property real part: width / Math.max(1, Screen.width)
            Layout.alignment: Qt.AlignHCenter
            Layout.fillWidth: true; Layout.maximumWidth: 460
            Layout.preferredHeight: width * Screen.height / Math.max(1, Screen.width)
            color: look.back; radius: look.tenna ? 0 : 6
            border { width: 2; color: look.line }
            Rectangle {     // the middle, which he snaps to
                visible: finger.drag.active; anchors.horizontalCenter: parent.horizontalCenter; width: 1; height: parent.height; color: look.line
            }
            Rectangle {
                id: bar
                readonly property real roomX: small.width - width - 8
                readonly property real roomY: small.height - height - 8
                width: Math.min(small.width - 8, (look.tenna ? 800 : 700) * spot.size * small.part)
                height: Math.min(small.height - 8, (look.tenna ? 366 : 196) * spot.size * small.part)
                radius: look.tenna ? 0 : 5
                color: finger.containsMouse || finger.drag.active || activeFocus ? look.accent : look.card
                border { width: 2; color: look.accent }
                Binding on x { when: !finger.drag.active; value: 4 + spot.across * bar.roomX; restoreMode: Binding.RestoreNone }
                Binding on y { when: !finger.drag.active; value: 4 + spot.down * bar.roomY; restoreMode: Binding.RestoreNone }
                Text { anchors.centerIn: parent; text: window.he; color: finger.containsMouse || finger.drag.active || bar.activeFocus ? look.ink : look.text; font { family: look.title; pixelSize: Math.max(9, Math.min(18, bar.height * 0.4)) } }
                activeFocusOnTab: true
                Accessible.role: Accessible.Button; Accessible.name: "His spot. Move it with the arrow keys."
                function keep(across, down) {
                    if (Math.abs(across - 50) < 4) across = 50
                    jarvis.arrange("place", Math.round(Math.max(0, Math.min(100, across))) + "% " + Math.round(Math.max(0, Math.min(100, down))) + "%")
                }
                Keys.onPressed: event => {
                    const x = event.key === Qt.Key_Left ? -5 : event.key === Qt.Key_Right ? 5 : 0, y = event.key === Qt.Key_Up ? -5 : event.key === Qt.Key_Down ? 5 : 0
                    if (!x && !y) return
                    event.accepted = true
                    jarvis.arrange("place", Math.round(Math.max(0, Math.min(100, 100 * spot.across + x))) + "% " + Math.round(Math.max(0, Math.min(100, 100 * spot.down + y))) + "%")
                }
                MouseArea {
                    id: finger
                    anchors.fill: parent
                    hoverEnabled: true
                    preventStealing: true       // or the page would scroll
                    cursorShape: drag.active ? Qt.ClosedHandCursor : Qt.OpenHandCursor
                    drag { target: bar; threshold: 2; minimumX: 4; maximumX: 4 + bar.roomX; minimumY: 4; maximumY: 4 + bar.roomY }
                    property real atX: 0
                    property real atY: 0
                    onPositionChanged: if (drag.active) { atX = bar.x; atY = bar.y }
                    onReleased: if (atX || atY) { bar.keep(bar.roomX > 0 ? 100 * (atX - 4) / bar.roomX : 50, 100 * (atY - 4) / Math.max(1, bar.roomY)); atX = atY = 0 }
                }
            }
        }
    }

    // He shows a sentence, the user reads it, and he finds out how to listen best.
    component VoiceCard: Card {
        id: teach
        readonly property var now: jarvis.reading
        readonly property bool busy: now.step === "wait" || now.step === "say" || now.step === "got"
        Label { text: "Teach him your voice"; color: look.accent; font { family: look.title; pixelSize: look.middle } }
        Label {
            visible: now.step === ""
            text: "Read 12 short sentences out loud, the way you normally talk. He tries eight ways of listening and keeps the one that gets you right most often. Do it again when you have a cold or a new microphone. It takes about two minutes, and nothing you say is saved. Meanwhile he doesn't react to his name, so he won't really open Steam when you read it."
        }
        Label { visible: now.step === "" && jarvis.voiceKnown !== ""; color: look.dim; font.pixelSize: 13; text: jarvis.voiceKnown }
        Label { visible: now.step === "say" || now.step === "got"; color: look.dim; font.pixelSize: 13; text: "Sentence " + now.number + " of " + now.of + (now.step === "got" ? ". Got it..." : now.again ? ". That sounded like something else, so please read it once more:" : ". Read this out loud:") }
        Label { visible: now.step === "say" || now.step === "got"; opacity: now.step === "got" ? 0.5 : 1; text: "“" + now.sentence + "”"; font.pixelSize: 22 }
        Label { visible: now.step === "wait" || now.step === "done" || now.step === "problem"; text: now.text || ""; textFormat: Text.PlainText }
        Flow {
            Layout.fillWidth: true; spacing: 8
            Push { look: window.look; main: true; visible: !teach.busy; text: now.step === "problem" ? "Try again" : now.step === "done" ? "Done" : jarvis.voiceKnown ? "Do it again" : "Start"; onClicked: now.step === "done" ? jarvis.endReading() : jarvis.readToHim() }
            Push { look: window.look; visible: teach.busy; text: "Stop"; onClicked: jarvis.endReading() }
            Push { look: window.look; visible: now.step === "" && jarvis.voiceKnown !== ""; text: "Forget it"; onClicked: jarvis.forgetVoice() }
        }
    }

    component BrainCard: Card {
        Label { text: jarvis.brain ? "The brain is on: " + jarvis.brain : "The brain is off. He can open apps and type, but not answer questions." }
        Label { visible: jarvis.brainCheck !== ""; text: jarvis.brainCheck }
        Label { visible: jarvis.smarterBrain; text: "Your graphics card has room for a smarter brain. It's a free 6.6 GB download. In games he keeps using the small one." }
        Push { look: window.look; main: true; visible: jarvis.smarterBrain; text: "Make him smarter..."; onClicked: jarvis.setUpBrain() }
        Row {
            spacing: 8
            Push { look: window.look; main: !jarvis.brain; text: jarvis.brain ? "Fix it..." : "Set it up..."; onClicked: jarvis.setUpBrain() }
            Push { look: window.look; visible: jarvis.brain !== ""; text: "Where does it run?"; onClicked: jarvis.checkBrain() }
            Push { look: window.look; visible: jarvis.brain !== ""; text: "Turn it off"; onClicked: jarvis.brainOff() }
        }
        Label { color: look.dim; font.pixelSize: 13; text: Qt.platform.os === "windows" ? "This opens a window that checks the brain and says what is wrong." : jarvis.brain ? "Fixing it opens a terminal. If the brain isn't on your graphics card, that installs the part it needs." : "Setting it up opens a terminal, because installing Ollama needs your password. Restart him afterwards." }
    }

    // One button for everything he needs. Only on Windows.
    component SetupCard: Card {
        property bool skippable: false
        readonly property var now: jarvis.setup
        Label { text: now.running ? "Setting everything up" : "Get him ready"; color: look.accent; font { family: look.title; pixelSize: look.middle } }
        Label { visible: !now.running; text: "One click downloads and installs everything: his hearing, his voice and his brain. He picks the brain that fits this PC. It's free, downloads up to 6 GB, and can take a while. He turns on by himself when it's done." }
        Label { visible: now.pc !== ""; color: look.dim; font.pixelSize: 13; text: now.pc }
        Label { visible: now.running; text: now.text }
        Rectangle {
            visible: now.running
            Layout.fillWidth: true; implicitHeight: 14; radius: look.round; color: look.back
            border { width: 1; color: look.line }
            Rectangle { x: 2; y: 2; height: 10; radius: look.round; width: Math.max(0, (parent.width - 4) * now.part); color: look.accent; Behavior on width { NumberAnimation { duration: 300 } } }
        }
        Label { visible: now.running; color: look.dim; font.pixelSize: 13; text: "Keep this window open and the PC on. If it stops halfway, click the button again and it mostly goes on where it was." }
        Label { visible: now.problem !== ""; text: now.problem; textFormat: Text.PlainText }
        Flow {
            visible: !now.running
            Layout.fillWidth: true; spacing: 8
            Push { look: window.look; main: true; text: now.problem !== "" ? "Try again" : "Set everything up"; onClicked: jarvis.setUp() }
            Push { look: window.look; visible: skippable; text: "Skip the brain (not recommended)"; onClicked: jarvis.skipSetup() }
        }
    }

    component TestCard: Card {
        readonly property string step: jarvis.test
        readonly property bool windows: Qt.platform.os === "windows"
        readonly property bool hearing: step === "name" || step === "quiet" || step === "unclear" || step === "muted" || step === "gone"
        Label { text: step === "done" ? "Everything works" : hearing ? "Quick test: can he hear you?" : "Quick test: can you hear him?"; color: look.accent; font { family: look.title; pixelSize: look.middle } }
        Label {
            text: ({
                "name": "Say “Hey Jarvis” out loud, the way you normally talk.",
                "quiet": "He hears nothing, or almost nothing. Check that the right microphone is picked" + (windows ? ", and that Windows lets desktop apps use it" : "") + ". Then turn him off and on, and say “Hey Jarvis” again.",
                "unclear": "The microphone works, but he hasn't heard his name yet. Say “Hey Jarvis” again, a bit closer or slower.",
                "muted": "His microphone is off. Click “Unmute the microphone” at the bottom left.",
                "gone": "He turned off. That usually means he found no microphone. Plug one in, then turn him on again.",
                "sound": "He heard you. Now listen...",
                "heard": "He just made a sound. Did you hear it?",
                "silent": "Check that the right speakers or headphones are picked, and that the volume is up. His own volume is on the Voice page.",
                "done": "Say “Hey Jarvis” any time. You can close this window, and he keeps listening."
            })[step] || ""
        }
        Flow {
            Layout.fillWidth: true; spacing: 8
            Push { look: window.look; main: true; visible: step === "heard"; text: "Yes, I heard him"; onClicked: jarvis.heardIt(true) }
            Push { look: window.look; visible: step === "heard"; text: "No"; onClicked: jarvis.heardIt(false) }
            Push { look: window.look; main: true; visible: step === "silent"; text: "Play it again"; onClicked: jarvis.playSound() }
            Push { look: window.look; visible: step === "quiet" || step === "silent" || step === "gone"; text: "Sound settings"; onClicked: jarvis.openSoundSettings("sound") }
            Push { look: window.look; visible: windows && step === "quiet"; text: "Allow the microphone"; onClicked: jarvis.openSoundSettings("allow") }
            Push { look: window.look; main: step === "done"; visible: step !== "sound" && step !== "heard"; text: step === "done" ? "Done" : "Skip the test"; onClicked: jarvis.endTest() }
        }
    }

    component AskCard: Card {
        Label { text: "How should he act?"; color: look.accent; font { family: look.title; pixelSize: look.middle } }
        Label { text: "Tell him in your own words how you want your assistant to be. He keeps to it in every answer." }
        LongField { id: wish; look: window.look; Layout.fillWidth: true; placeholderText: "For example: Be sarcastic but helpful. Keep answers short. Call me boss."; Accessible.name: "How should he act?" }
        Flow {
            Layout.fillWidth: true; spacing: 8
            Push { look: window.look; main: true; text: "Save"; enabled: wish.text.trim() !== ""; onClicked: jarvis.actLike(wish.text) }
            Push { look: window.look; text: "Skip (not recommended)"; onClicked: jarvis.actLike("") }
        }
    }

    component HistoryCard: Card {
        property string past: jarvis.past()
        RowLayout {
            Label { text: "What he heard and answered" }
            Push { look: window.look; text: "Refresh"; onClicked: parent.parent.parent.past = jarvis.past() }
        }
        TextEdit { text: parent.parent.past; readOnly: true; selectByMouse: true; color: look.dim; font { family: "monospace"; pixelSize: 12 } wrapMode: Text.Wrap; Layout.fillWidth: true; textFormat: Text.PlainText }
    }

    // ---- home
    Component {
        id: home
        Page {
            title: ""
            Stage {
                id: stage
                look: window.look
                Layout.fillWidth: true
                implicitHeight: jarvis.season ? 474 : 430
                Season {
                    anchors.fill: parent
                    season: jarvis.season; moving: window.active
                    many: 34; calm: 0.7; size: 1.05; drop: 15; to: width; level: -2
                }
                Column {
                    x: 24; y: 46; width: parent.width - 48; spacing: 4
                    Text { text: doing.starting ? "Waking up..." : !doing.running ? window.he + " is off" : doing.lesson ? "Learning your voice" : doing.muted ? "The microphone is off" : doing.watching ? "Listening, and watching your screen" : doing.gaming ? "Listening, in gaming mode" : "Listening"; color: look.accent; font { family: look.title; pixelSize: look.big } }
                    Text {
                        width: parent.width; wrapMode: Text.Wrap; color: look.text; opacity: 0.85; font.pixelSize: 14
                        text: doing.starting ? "The first time, he downloads his speech models, so it can take a few minutes."
                            : jarvis.setup.running ? "He turns on by himself when this is done."
                            : jarvis.needsSetup ? "He needs to be set up once. After that you can just talk to him."
                            : !doing.running ? "Turn him on, and close this window. He stays in the background."
                            : "Say “" + window.he + ", open Discord”. He runs in the background, so close this window whenever you like. It is only for changing him."
                    }
                    Item { width: 1; height: 6 }
                    Push { visible: !doing.running && !jarvis.needsSetup && !jarvis.setup.running; look: window.look; main: true; enabled: !doing.starting; text: "Turn him on"; onClicked: jarvis.start("") }
                }
                Item {
                    anchors { fill: parent; topMargin: jarvis.season ? 164 : 124; bottomMargin: 12; leftMargin: 20; rightMargin: 20 }
                    clip: true
                    Panel {
                        id: hero
                        theme: jarvis.theme
                        poses: jarvis.pictures
                        season: jarvis.season; sign: jarvis.seasonSign; still: !window.active
                        transformOrigin: Item.Bottom
                        scale: Math.min(1, parent.width / Math.max(1, width), parent.height / Math.max(1, look.tenna ? 290 : height))
                        x: (parent.width - width) / 2
                        y: look.tenna ? parent.height - height : parent.height - height - (parent.height - height * scale) / 2
                        stays: true
                        property int turn: 0
                        function refresh() {
                            const on = doing.running, busy = on && (doing.mode === "listening" || doing.mode === "thinking")
                            const words = !on ? (doing.starting ? "One moment. I'm getting ready." : "Zzz...") : doing.reply || (look.tenna ? "Your host is ready, folks!" : look.ultron ? "There are no strings on me." : "At your service.")
                            const next = [busy ? doing.mode : "done", on ? doing.heard || "" : "", busy ? "" : words]
                            if (mode === next[0] && heard === next[1] && reply === next[2]) return
                            show({ number: ++turn, mode: next[0], heard: next[1], reply: next[2] })
                        }
                        Component.onCompleted: refresh()
                        onThemeChanged: refresh()
                    }
                }
                Connections { target: jarvis; function onNews() { hero.refresh() } }
            }
            RowLayout {
                visible: !jarvis.needsSetup && !jarvis.setup.running
                spacing: 8
                Field {
                    id: typed
                    look: window.look; Layout.fillWidth: true; implicitHeight: 46; font.pixelSize: 15
                    placeholderText: doing.running ? "Type to him: open Steam and Discord" : "Type a command: open Steam and Discord"
                    onAccepted: go.clicked()
                }
                Push { id: go; look: window.look; main: true; implicitHeight: 46; text: "Send"; enabled: typed.text.trim() !== "" && !waiting && !doing.starting; property bool waiting: false; onClicked: if (enabled) { if (!doing.running) { waiting = true; answer.text = "..." } window.tell(typed.text); typed.text = "" } }
            }
            Label { id: answer; visible: text !== "" && !doing.running; textFormat: Text.PlainText }
            Connections { target: jarvis; function onAnswered(command, words) { go.waiting = false; answer.text = words } }
            Flow {
                visible: !!doing.running
                Layout.fillWidth: true; spacing: 8
                Push { look: window.look; text: doing.gaming ? "Leave gaming mode" : "Gaming mode"; onClicked: jarvis.gaming(!doing.gaming) }
                Repeater {
                    model: ["Good morning", "What can you do?", "What should I play?", "Let's play trivia"]
                    Push { required property string modelData; look: window.look; text: modelData; onClicked: window.tell(modelData) }
                }
                Push { look: window.look; visible: jarvis.test === ""; text: "Test him"; onClicked: jarvis.startTest() }
                Push { look: window.look; visible: jarvis.voiceKnown === ""; text: "Teach him my voice"; onClicked: window.page = window.names.indexOf("Voice") }
            }
            Card {
                visible: jarvis.season !== "" && !jarvis.needsSetup && !jarvis.setup.running
                Layout.fillWidth: true
                RowLayout {
                    spacing: 12
                    Label { id: festive; text: jarvis.seasonLine || jarvis.seasonName + " decorations are up."; font.pixelSize: 15 }
                    Push { look: window.look; text: "Tell me a joke"; onClicked: festive.text = jarvis.seasonJoke() }
                }
            }
            SetupCard { visible: jarvis.needsSetup || jarvis.setup.running; skippable: true; Layout.fillWidth: true }
            TestCard { visible: jarvis.test !== ""; Layout.fillWidth: true }
            AskCard { visible: jarvis.asksHowToAct && !jarvis.setup.running && (jarvis.test === "" || jarvis.test === "done"); Layout.fillWidth: true }
            Card {
                visible: !jarvis.inMenu
                Layout.fillWidth: true
                RowLayout {
                    spacing: 12
                    Label { text: "Add him to your app menu, so you can open this window like any other app." }
                    Push { look: window.look; text: "Add"; onClicked: jarvis.addToMenu() }
                }
            }
            Card {
                Layout.fillWidth: true
                RowLayout {
                    Label { text: "Start him with my PC. He runs in the background and comes back by himself if he crashes." }
                    Toggle { look: window.look; Layout.preferredWidth: 50; checked: jarvis.startsWithPc; onToggled: jarvis.startWithPc(checked); Accessible.name: "Start him with my PC" }
                }
            }
        }
    }

    Component {
        id: memory
        Page {
            title: "Memory"
            about: "What he knows about you. It is only on this PC, and he adds to it while you talk."
            Label { text: "Important memories"; font.family: look.title; font.pixelSize: look.middle; color: look.accent }
            Label { visible: jarvis.facts.length === 0; text: "Nothing yet. Tell him something, or add it here." }
            Repeater {
                model: jarvis.facts
                Card {
                    required property int index
                    required property string modelData
                    Layout.fillWidth: true
                    RowLayout {
                        Label { text: modelData; textFormat: Text.PlainText }
                        Push { look: window.look; text: "Forget"; onClicked: jarvis.forget(index, modelData) }
                    }
                }
            }
            RowLayout {
                spacing: 8
                Field { id: fact; look: window.look; Layout.fillWidth: true; placeholderText: "My favorite game is Terraria"; onAccepted: add.clicked() }
                Push { id: add; look: window.look; main: true; text: "Remember"; enabled: fact.text.trim() !== ""; onClicked: if (enabled) { jarvis.remember(fact.text); fact.text = "" } }
            }
            Label { text: "This chat"; font.family: look.title; font.pixelSize: look.middle; color: look.accent; Layout.topMargin: 18 }
            Label { color: look.dim; font.pixelSize: 13; text: "Temporary. He forgets these half an hour after you stop talking, unless you keep them." }
            Label { visible: jarvis.chatNotes.length === 0; text: "Nothing right now." }
            Repeater {
                model: jarvis.chatNotes
                Card {
                    required property int index
                    required property string modelData
                    Layout.fillWidth: true
                    RowLayout {
                        spacing: 8
                        Label { text: modelData; textFormat: Text.PlainText }
                        Push { look: window.look; text: "Keep"; onClicked: jarvis.keepNote(index, modelData) }
                        Push { look: window.look; text: "Forget"; onClicked: jarvis.forgetNote(index, modelData) }
                    }
                }
            }
        }
    }

    Component {
        id: routinesPage
        Page {
            title: "Routines and nicknames"
            Table {
                look: window.look; section: "routines"; title: "Routines"; Layout.fillWidth: true
                help: "Say the words on the left, and he does everything on the right. Put commas between the steps."
                first: "movie night"; second: "open Firefox, set the volume to 60"
            }
            Table {
                look: window.look; section: "aliases"; title: "Nicknames for apps"; Layout.fillWidth: true; Layout.topMargin: 18
                help: "What you say, and the app he should open."
                first: "music"; second: "spotify"
            }
            Table {
                look: window.look; section: "playlists"; title: "Spotify playlists"; Layout.fillWidth: true; Layout.topMargin: 18
                help: "What you call it, and its link. In Spotify: the three dots, Share, Copy link."
                first: "gym"; second: "https://open.spotify.com/playlist/..."
            }
            Text { text: "Focus mode and plugins"; color: look.accent; font { family: look.title; pixelSize: look.middle } Layout.topMargin: 18 }
            Settings { of: "Routines" }
            Push { look: window.look; text: "Open the plugins folder"; onClicked: jarvis.openPlugins() }
        }
    }

    Component {
        id: updates
        Page {
            title: "Updates"
            about: "You have version " + jarvis.version + "."
            Card {
                Layout.fillWidth: true
                Label { id: outcome; text: "Get the newest version. It takes about a minute, and your settings stay." }
                Flow {
                    Layout.fillWidth: true; spacing: 8
                    Push { id: get; property bool busy: false; look: window.look; main: true; enabled: !busy; text: busy ? "Updating..." : "Update"; onClicked: { busy = true; jarvis.update() } }
                    Push { look: window.look; visible: jarvis.canUndo; enabled: !get.busy; text: "Go back to the version before"; onClicked: { get.busy = true; jarvis.undoUpdate() } }
                    Push { look: window.look; text: "Restart Jarvis"; enabled: !get.busy; onClicked: jarvis.restart() }
                }
                Connections { target: jarvis; function onUpdated(worked, text) { get.busy = false; outcome.text = text } }
            }
            Card {
                Layout.fillWidth: true
                Label { text: "New PC or laptop? Save one file with my settings, what I remember, your lists and your Tenna pictures. Install me there, then load the file here on this page. It works between Linux and Windows, and nothing goes online." }
                Flow {
                    Layout.fillWidth: true; spacing: 8
                    Push { look: window.look; text: "Save a backup..."; onClicked: saveBackup.open() }
                    Push { look: window.look; text: "Load a backup..."; onClicked: loadBackup.open() }
                    Push { look: window.look; visible: jarvis.canUndoBackup; text: "Undo loading"; onClicked: jarvis.undoBackup() }
                }
                Label { opacity: 0.7; text: "The file holds personal things, so keep it to yourself, and only load one that you saved." }
                FileDialog { id: saveBackup; title: "Save a backup"; fileMode: FileDialog.SaveFile; defaultSuffix: "zip"; nameFilters: ["Jarvis backup (*.zip)"]; onAccepted: jarvis.saveBackup(selectedFile) }
                FileDialog { id: loadBackup; title: "Load a backup"; nameFilters: ["Jarvis backup (*.zip)"]; onAccepted: jarvis.loadBackup(selectedFile) }
            }
            Card {
                Layout.fillWidth: true
                Label { text: "Something not working? This tests his hearing, voice, brain and permissions, and says what is wrong. It changes nothing." }
                Repeater {
                    model: jarvis.checks
                    RowLayout {
                        required property var modelData
                        Layout.fillWidth: true; spacing: 10
                        Rectangle { Layout.alignment: Qt.AlignTop; Layout.topMargin: 6; width: 9; height: 9; radius: 5; color: ({ "ok": "#4cc38a", "warning": "#f0b429", "broken": "#e5534b" })[modelData.state] }
                        Label { Layout.preferredWidth: 150; Layout.fillWidth: false; Layout.alignment: Qt.AlignTop; text: modelData.part }
                        Label { Layout.fillWidth: true; text: (modelData.state === "ok" ? "" : modelData.state === "broken" ? "Not working. " : "Note: ") + modelData.text }
                    }
                }
                Push { look: window.look; enabled: !jarvis.lookingAround; text: jarvis.lookingAround ? "Checking, up to a minute..." : jarvis.checks.length ? "Check again" : "Run diagnostics"; onClicked: jarvis.checkAll() }
            }
        }
    }

    // ---- short messages at the bottom
    Rectangle {
        id: toast
        anchors { horizontalCenter: body.horizontalCenter; bottom: parent.bottom; bottomMargin: 22 }
        width: Math.min(body.width - 60, words.implicitWidth + 36); height: words.height + 22
        color: look.strong; radius: look.round
        border { width: 1; color: look.accent }
        opacity: 0
        visible: opacity > 0
        Text { id: words; anchors.centerIn: parent; width: Math.min(implicitWidth, body.width - 96); wrapMode: Text.Wrap; color: "white"; font.pixelSize: 14; textFormat: Text.PlainText }
        Behavior on opacity { NumberAnimation { duration: 150 } }
        Timer { id: away; onTriggered: toast.opacity = 0 }
        Connections { target: jarvis; function onSaid(text) { words.text = text; toast.opacity = 1; away.interval = 3000 + 50 * text.length; away.restart() } }
    }
}
