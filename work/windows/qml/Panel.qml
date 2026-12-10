import QtQuick

// Cristal oscuro: negro translúcido, brillo de acento arriba, línea gris teñida y sombra dura gris.
Item {
    id: p
    property real radius: Style.radius
    property real alpha: Style.glassAlpha
    property real tint: 1.0
    default property alias content: inner.data
    Rectangle { x: 3; y: 4; width: parent.width; height: parent.height; radius: p.radius; color: Style.shadow; opacity: 0.5 }
    Rectangle {
        anchors.fill: parent; radius: p.radius; color: Qt.rgba(0, 0, 0, p.alpha)
        border.width: 1; border.color: Style.edge(fx.accent)
        Rectangle {
            anchors.fill: parent; anchors.margins: 1; radius: p.radius - 1
            gradient: Gradient {
                GradientStop { position: 0.0; color: Style.tint(fx.accent, 0.13 * p.tint) }
                GradientStop { position: 0.55; color: Style.tint(fx.accent, 0.0) }
                GradientStop { position: 1.0; color: Style.tint(fx.accent2, 0.05 * p.tint) }
            }
        }
    }
    Item { id: inner; anchors.fill: parent }
}
