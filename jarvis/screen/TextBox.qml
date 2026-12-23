// A black text box with stars on its corners, in the style of the ones in Deltarune. Drawn from scratch.
import QtQuick 2.15

Item {
    id: box
    property string heard: ""
    property string reply: ""
    property int letters: reply.length      // how much of the reply shows so far
    property int room: 24                   // kept free for whoever stands in front of the box
    property int tallest: 330
    readonly property int pixel: 3
    readonly property int size: reply.length > 600 ? 16 : reply.length > 260 ? 22 : 32       // the font is made for multiples of 16
    // The whole answer has to fit, because it may not be said in words.
    height: Math.min(tallest, Math.max(150, words.implicitHeight + 62))

    FontLoader { id: letterShapes; source: "font/VT323.ttf" }

    Rectangle {     // the frame: white, with a gray line on the inside
        anchors { fill: parent; margins: 5 * box.pixel }
        color: "#8e8ea8"
        border { width: 2 * box.pixel; color: "white" }
        Rectangle { anchors { fill: parent; margins: 3 * box.pixel } color: "black" }
    }
    Repeater {
        model: 4
        Canvas {
            readonly property var rows: [
                "....W.........",
                "....W.........",
                "...WWg........",
                ".WWWWWWWg.....",
                "...WWgggWg....",
                "....W.gBBgg...",
                "....WgBBBgW...",
                "..W.gWBBgg.W..",
                "..W..ggggWWW..",
                "WWWWWggWg.....",
                "..W...gWg.....",
                "..W....W......"]
            width: 14 * box.pixel; height: 12 * box.pixel
            x: index % 2 ? box.width - width : 0
            y: index > 1 ? box.height - height : 0
            transform: Scale { origin { x: 7 * box.pixel; y: 6 * box.pixel } xScale: index % 2 ? -1 : 1; yScale: index > 1 ? -1 : 1 }
            onPaint: {
                var c = getContext("2d")
                c.reset()
                for (var y = 0; y < rows.length; y++)
                    for (var x = 0; x < rows[y].length; x++) {
                        var shade = rows[y][x]
                        if (shade === ".") continue
                        c.fillStyle = shade === "W" ? "white" : shade === "g" ? "#8e8ea8" : "#4a4ad0"
                        c.fillRect(x * box.pixel, y * box.pixel, box.pixel, box.pixel)
                    }
            }
        }
    }

    Column {
        id: words
        x: box.room; y: 34
        width: box.width - x - 40
        spacing: 2
        Text {
            visible: box.heard !== ""
            width: parent.width
            text: box.heard
            textFormat: Text.PlainText
            color: "#a99bd6"
            font { family: letterShapes.name; pixelSize: 22 }
            elide: Text.ElideRight
            wrapMode: Text.Wrap
            maximumLineCount: box.reply === "" ? 4 : 1
        }
        Item {
            visible: box.reply !== ""
            width: parent.width; height: full.height
            Text { text: "*"; color: "white"; font: full.font }
            Text {      // invisible, so the box has its size before the letters come
                id: full
                x: box.size; width: parent.width - x
                opacity: 0
                text: box.reply
                textFormat: Text.PlainText
                font { family: letterShapes.name; pixelSize: box.size; bold: true }
                wrapMode: Text.Wrap
            }
            Text {
                x: full.x; width: full.width
                // The rest is there in see-through letters, so words don't jump to the next line halfway.
                text: box.escaped(box.reply.slice(0, box.letters)) + "<font color=\"#00000000\">" + box.escaped(box.reply.slice(box.letters)) + "</font>"
                textFormat: Text.StyledText
                color: "white"
                font: full.font
                wrapMode: Text.Wrap
            }
        }
    }
    function escaped(text) { return text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/\n/g, "<br>") }
}
