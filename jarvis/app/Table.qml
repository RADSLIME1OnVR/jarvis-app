// A small list the user fills in: something he says, and what it stands for.
import QtQuick
import QtQuick.Layouts

ColumnLayout {
    id: table
    property var look
    property string section
    property string title
    property string help
    property string first
    property string second
    property var rows: []
    function read() { rows = jarvis.table(section) }
    Component.onCompleted: read()
    Connections { target: jarvis; function onChanged() { table.read() } }
    spacing: 8

    Text { text: table.title; color: table.look.accent; font { family: table.look.title; pixelSize: table.look.middle } }
    Text { text: table.help; color: table.look.dim; font.pixelSize: 13; Layout.fillWidth: true; wrapMode: Text.Wrap }
    Repeater {
        model: table.rows
        RowLayout {
            required property var modelData
            spacing: 8
            Text { text: "“" + modelData[0] + "”"; color: table.look.text; font.pixelSize: 14; Layout.preferredWidth: 230; elide: Text.ElideRight }
            Field { id: words; look: table.look; text: modelData[1]; Layout.fillWidth: true; onEditingFinished: if (text !== modelData[1]) jarvis.saveRow(table.section, modelData[0], text) }
            Push { look: table.look; text: "Remove"; onClicked: jarvis.removeRow(table.section, modelData[0]) }
        }
    }
    RowLayout {
        spacing: 8
        Field { id: name; look: table.look; placeholderText: table.first; Layout.preferredWidth: 230 }
        Field { id: meaning; look: table.look; placeholderText: table.second; Layout.fillWidth: true; onAccepted: add.clicked() }
        Push {
            id: add
            look: table.look; text: "Add"; main: true
            enabled: name.text.trim() !== "" && meaning.text.trim() !== ""
            onClicked: { jarvis.saveRow(table.section, name.text, meaning.text); name.text = ""; meaning.text = "" }
        }
    }
}
