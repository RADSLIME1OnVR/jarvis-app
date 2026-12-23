// A list to pick from. With "free", the user can also type something else.
import QtQuick
import QtQuick.Controls.Basic

ComboBox {
    id: picker
    property var look
    property var choices: []        // [value, label]
    property string value: ""
    property bool free: false
    signal picked(string value)
    implicitHeight: 38
    editable: free
    model: choices.map(c => c[1])
    currentIndex: choices.findIndex(c => c[0] === value)
    onActivated: index => picked(choices[index][0])
    Component.onCompleted: if (free && currentIndex < 0) editText = value
    font.pixelSize: 14
    contentItem: TextField {
        text: picker.editable ? picker.editText : shorter.elidedText
        TextMetrics { id: shorter; font: picker.font; text: picker.displayText; elide: Text.ElideRight; elideWidth: picker.width - 54 }
        readOnly: !picker.editable
        enabled: picker.editable
        color: picker.look.text
        selectionColor: picker.look.accent; selectedTextColor: picker.look.ink
        font: picker.font
        leftPadding: 12; rightPadding: 28
        verticalAlignment: Text.AlignVCenter
        background: null
        onEditingFinished: if (picker.editable && text.trim() !== "" && picker.choices.findIndex(c => c[1] === text) < 0 && text !== picker.value) picker.picked(text)
    }
    indicator: Text { x: picker.width - 24; anchors.verticalCenter: parent.verticalCenter; text: "▾"; color: picker.look.accent; font.pixelSize: 16 }
    background: Rectangle { radius: picker.look.round; color: picker.look.back; border { width: picker.activeFocus ? 2 : 1; color: picker.activeFocus ? picker.look.accent : picker.look.line } }
    delegate: ItemDelegate {
        id: option
        required property int index
        required property string modelData
        width: ListView.view.width
        highlighted: picker.highlightedIndex === index
        contentItem: Text { text: option.modelData; color: option.highlighted ? picker.look.ink : picker.look.text; font.pixelSize: 14; elide: Text.ElideRight; verticalAlignment: Text.AlignVCenter }
        background: Rectangle { color: option.highlighted ? picker.look.accent : "transparent" }
    }
    popup: Popup {
        y: picker.height + 3
        width: Math.max(picker.width, 260)
        height: Math.min(contentItem.implicitHeight + 8, 340)
        padding: 4
        contentItem: ListView { clip: true; implicitHeight: contentHeight; model: picker.popup.visible ? picker.delegateModel : null; currentIndex: picker.highlightedIndex; ScrollBar.vertical: ScrollBar {} }
        background: Rectangle { color: picker.look.card; radius: picker.look.round; border { width: 1; color: picker.look.accent } }
    }
}
