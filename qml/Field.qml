import QtQuick

Rectangle {
    id: f
    property alias text: ti.text
    property string placeholder: ""
    signal accepted(string text)
    height: 40; radius: 20; color: Style.surface
    border.width: 1; border.color: ti.activeFocus ? fx.accent : Style.line
    Behavior on border.color { ColorAnimation { duration: 150 } }
    Text { x: 16; anchors.verticalCenter: parent.verticalCenter; text: f.placeholder; color: Style.dim; font.pixelSize: 14
        visible: ti.text === "" && !ti.activeFocus; width: parent.width - 32; elide: Text.ElideRight }
    TextInput {
        id: ti; x: 16; width: parent.width - 32; anchors.verticalCenter: parent.verticalCenter
        color: Style.text; font.pixelSize: 14; clip: true; selectByMouse: true
        selectionColor: fx.accent; selectedTextColor: "#000"
        onAccepted: f.accepted(text)
        Keys.onEscapePressed: focus = false
    }
    function clear() { ti.text = "" }
    function focusInput() { ti.forceActiveFocus() }
}
