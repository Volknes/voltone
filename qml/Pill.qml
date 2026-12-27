import QtQuick

// Botón en píldora con sombra dura (mismo uso que los botones del modo clásico).
Item {
    id: p
    property string text: ""
    property bool solid: false
    property bool active: false
    property bool off: false
    property real pad: 32
    signal clicked()
    implicitWidth: lb.implicitWidth + pad
    width: implicitWidth
    height: 36
    opacity: off ? 0.4 : 1
    Rectangle { x: 2; y: 3; width: parent.width; height: parent.height; radius: height / 2; color: Style.shadow; opacity: 0.55 }
    Rectangle {
        anchors.fill: parent; radius: height / 2
        color: p.solid ? fx.accent : (p.active ? Style.mix(Style.surface, fx.accent, 0.22) : (ma.containsMouse && !p.off ? Style.hover : Style.surface))
        border.width: 1; border.color: p.active ? fx.accent : Style.line
        scale: ma.pressed && !p.off ? 0.96 : 1
        Behavior on scale { NumberAnimation { duration: 110 } }
        Behavior on color { ColorAnimation { duration: 140 } }
        Text { id: lb; anchors.centerIn: parent; text: p.text; font.pixelSize: 13; font.weight: Font.DemiBold
            color: p.solid ? "#000" : (p.active ? fx.accent : Style.text2) }
    }
    MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; cursorShape: p.off ? Qt.ArrowCursor : Qt.PointingHandCursor
        onClicked: if (!p.off) p.clicked() }
}
