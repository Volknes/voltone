import QtQuick
import QtQuick.Shapes

// Botón circular con iconos dibujados (sin depender de fuentes).
Item {
    id: b
    property string kind: "play"
    property bool active: false
    property bool big: false
    property string label: ""
    signal clicked()
    width: big ? 54 : 38
    height: width
    readonly property color ic: big ? "#000000" : (active ? fx.accent : Style.text)
    function poly(a) { var r = []; for (var i = 0; i < a.length; i += 2) r.push(Qt.point(a[i], a[i + 1])); r.push(Qt.point(a[0], a[1])); return r }
    Rectangle {
        anchors.fill: parent; radius: width / 2
        color: b.big ? fx.accent : (ma.containsMouse ? Style.hover : Style.surface)
        border.width: 1; border.color: b.active ? fx.accent : Style.line
        scale: ma.pressed ? 0.90 : (ma.containsMouse ? 1.07 : 1.0)
        Behavior on scale { NumberAnimation { duration: 140; easing.type: Easing.OutCubic } }
    }
    Shape {
        anchors.centerIn: parent; width: 24; height: 24
        visible: b.kind !== "shuffle" && b.kind !== "repeat" && b.kind !== "text"
        ShapePath { fillColor: b.ic; strokeColor: "transparent"
            PathPolyline { path: b.kind === "play" ? b.poly([8, 5, 19, 12, 8, 19]) : b.kind === "pause" ? b.poly([6, 5, 10, 5, 10, 19, 6, 19])
                : b.kind === "next" ? b.poly([5, 5, 15, 12, 5, 19]) : b.kind === "prev" ? b.poly([19, 5, 9, 12, 19, 19])
                : b.kind === "vol" ? b.poly([4, 9, 8, 9, 13, 5, 13, 19, 8, 15, 4, 15]) : b.kind === "full" ? b.poly([4, 4, 10, 4, 10, 6, 6, 6, 6, 10, 4, 10]) : b.poly([5, 5, 5, 5, 5, 5]) } }
        ShapePath { fillColor: b.kind === "pause" || b.kind === "next" || b.kind === "prev" || b.kind === "full" ? b.ic : "transparent"; strokeColor: "transparent"
            PathPolyline { path: b.kind === "pause" ? b.poly([14, 5, 18, 5, 18, 19, 14, 19]) : b.kind === "next" ? b.poly([17, 5, 19, 5, 19, 19, 17, 19])
                : b.kind === "prev" ? b.poly([5, 5, 7, 5, 7, 19, 5, 19]) : b.kind === "full" ? b.poly([20, 4, 20, 10, 18, 10, 18, 6, 14, 6, 14, 4]) : b.poly([5, 5, 5, 5, 5, 5]) } }
        ShapePath { fillColor: b.kind === "full" ? b.ic : "transparent"; strokeColor: "transparent"
            PathPolyline { path: b.kind === "full" ? b.poly([4, 20, 4, 14, 6, 14, 6, 18, 10, 18, 10, 20]) : b.poly([5, 5, 5, 5, 5, 5]) } }
        ShapePath { fillColor: b.kind === "full" ? b.ic : "transparent"; strokeColor: "transparent"
            PathPolyline { path: b.kind === "full" ? b.poly([20, 20, 14, 20, 14, 18, 18, 18, 18, 14, 20, 14]) : b.poly([5, 5, 5, 5, 5, 5]) } }
    }
    Text {
        anchors.centerIn: parent; visible: !(b.kind !== "shuffle" && b.kind !== "repeat" && b.kind !== "text")
        text: b.kind === "shuffle" ? "⇄" : b.kind === "repeat" ? "↻" : b.label
        color: b.ic; font.pixelSize: 18; font.bold: true
    }
    Text { visible: b.kind === "repeat" && b.label !== ""; text: b.label; color: b.ic; font.pixelSize: 9; font.bold: true; x: parent.width - 14; y: 6 }
    MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: b.clicked() }
}
