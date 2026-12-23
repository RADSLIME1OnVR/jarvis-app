// A box for more than one line. Tab goes on to the next thing instead of into the text.
import QtQuick
import QtQuick.Controls.Basic

TextArea {
    id: area
    property var look
    implicitHeight: Math.max(84, contentHeight + 22)
    placeholderTextColor: look.dim
    color: look.text; font.pixelSize: 14; wrapMode: Text.Wrap; padding: 11
    selectByMouse: true; selectionColor: look.accent; selectedTextColor: look.ink
    KeyNavigation.priority: KeyNavigation.BeforeItem
    KeyNavigation.tab: area.nextItemInFocusChain()
    background: Rectangle { radius: area.look.round; color: area.look.back; border { width: area.activeFocus ? 2 : 1; color: area.activeFocus ? area.look.accent : area.look.line } }
}
