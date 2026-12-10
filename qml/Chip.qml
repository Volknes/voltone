import QtQuick

Rectangle {
    id: c
    property string text: ""
    property bool selected: false
    property color swatch: "transparent"
    signal clicked()
    scale: ma.pressed ? 0.94 : 1.0
    Behavior on scale { NumberAnimation { duration: 120; easing.type: Easing.OutCubic } }
    height: 34; width: lbl.implicitWidth + (swatch.a > 0 ? 44 : 30); radius: 17
    color: selected ? fx.accent : (ma.containsMouse ? Style.hover : Style.surface)
    border.width: 1; border.color: selected ? fx.accent : Style.line
    Behavior on color { ColorAnimation { duration: 140 } }
    Rectangle { visible: c.swatch.a > 0; x: 12; anchors.verticalCenter: parent.verticalCenter; width: 14; height: 14; radius: 7; color: c.swatch }
    Text { id: lbl; x: c.swatch.a > 0 ? 32 : 15; anchors.verticalCenter: parent.verticalCenter; text: c.text; font.pixelSize: 13
        color: c.selected ? "#000" : Style.text2; font.weight: c.selected ? Font.Bold : Font.Medium }
    MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: c.clicked() }
}
