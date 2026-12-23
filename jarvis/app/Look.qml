// The colors and letters of the two themes.
import QtQuick

QtObject {
    property bool tenna: true
    readonly property color back: tenna ? "#150b1f" : "#060e15"
    readonly property color side: tenna ? "#21122f" : "#0a1822"
    readonly property color card: tenna ? "#0b0611" : "#0d202d"
    readonly property color line: tenna ? "#4b2f69" : "#1d4257"
    readonly property color accent: tenna ? "#ffe34d" : "#5fd4ff"
    readonly property color strong: tenna ? "#d3202f" : "#14506b"
    readonly property color text: "#ffffff"
    readonly property color dim: tenna ? "#bda9e8" : "#8fb4c6"
    readonly property color ink: "#120a18"
    readonly property int round: tenna ? 0 : 9
    readonly property string title: tenna ? pixels.name : Qt.application.font.family
    readonly property FontLoader pixels: FontLoader { source: "../screen/font/VT323.ttf" }
    readonly property int big: tenna ? 34 : 25
    readonly property int middle: tenna ? 24 : 17
}
