import QtQuick

Item {
    id: t
    property string label: ""
    property string hint: ""
    property bool on: false
    signal toggled(bool value)
    height: 52
    Column { x: 4; anchors.verticalCenter: parent.verticalCenter; spacing: 2; width: parent.width - 70
        Text { text: t.label; color: Style.text; font.pixelSize: 15; font.weight: Font.Medium }
        Text { visible: t.hint !== ""; text: t.hint; color: Style.muted; font.pixelSize: 12; width: parent.width; elide: Text.ElideRight } }
    Rectangle {
        anchors.right: parent.right; anchors.rightMargin: 4; anchors.verticalCenter: parent.verticalCenter
        width: 46; height: 26; radius: 13; color: t.on ? fx.accent : Style.surface; border.width: 1; border.color: t.on ? fx.accent : Style.line
        Behavior on color { ColorAnimation { duration: 160 } }
        Rectangle { y: 3; x: t.on ? 23 : 3; width: 20; height: 20; radius: 10; color: t.on ? "#000" : "#c8c8cc"
            Behavior on x { NumberAnimation { duration: 180; easing.type: Easing.OutBack } } }
    }
    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: t.toggled(!t.on) }
}
