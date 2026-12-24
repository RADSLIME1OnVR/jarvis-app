// The colors and letters of the themes.
import QtQuick

QtObject {
    property string theme: "tenna"
    readonly property bool tenna: theme === "tenna"
    readonly property bool ultron: theme === "ultron"
    readonly property color back: tenna ? "#150b1f" : ultron ? "#0c0c0e" : "#060e15"
    readonly property color side: tenna ? "#21122f" : ultron ? "#141315" : "#0a1822"
    readonly property color card: tenna ? "#0b0611" : ultron ? "#1b191c" : "#0d202d"
    readonly property color line: tenna ? "#4b2f69" : ultron ? "#4a2a2c" : "#1d4257"
    readonly property color accent: tenna ? "#ffe34d" : ultron ? "#ff5a4d" : "#5fd4ff"
    readonly property color strong: tenna ? "#d3202f" : ultron ? "#7d1a18" : "#14506b"
    readonly property color text: "#ffffff"
    readonly property color dim: tenna ? "#bda9e8" : ultron ? "#b5a7a8" : "#8fb4c6"
    readonly property color ink: "#120a18"
    readonly property int round: tenna ? 0 : ultron ? 2 : 6
    readonly property string title: (tenna ? pixels : ultron ? steel : glass).name
    readonly property FontLoader pixels: FontLoader { source: "../screen/font/VT323.ttf" }
    readonly property FontLoader glass: FontLoader { source: "../screen/font/ChakraPetch-SemiBold.ttf" }
    readonly property FontLoader steel: FontLoader { source: "../screen/font/SairaCondensed-SemiBold.ttf" }
    readonly property int big: tenna ? 36 : ultron ? 34 : 28
    readonly property int middle: tenna ? 24 : ultron ? 22 : 18
    readonly property int entry: tenna ? 22 : ultron ? 19 : 15      // buttons and the list of pages
}
