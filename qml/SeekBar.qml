import QtQuick

Item {
    id: s
    property real value: 0          // 0..1
    signal moved(real frac)
    height: 22
    Rectangle { x: 0; y: 9; width: parent.width; height: ma.containsMouse ? 6 : 4; radius: 3; color: Qt.rgba(1, 1, 1, 0.14)
        Behavior on height { NumberAnimation { duration: 120 } } }
    Rectangle { x: 0; y: 9; width: parent.width * s.value; height: ma.containsMouse ? 6 : 4; radius: 3
        gradient: Gradient { orientation: Gradient.Horizontal
            GradientStop { position: 0.0; color: fx.accent }
            GradientStop { position: 1.0; color: fx.accent2 } }
        Behavior on height { NumberAnimation { duration: 120 } } }
    Rectangle { x: parent.width * s.value - 6; y: 5; width: 12; height: 12; radius: 6; color: "white"
        opacity: ma.containsMouse ? 1 : 0; Behavior on opacity { NumberAnimation { duration: 120 } } }
    MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
        onClicked: function (m) { s.moved(Math.max(0, Math.min(1, m.x / width))) }
        onPositionChanged: function (m) { if (pressed) s.moved(Math.max(0, Math.min(1, m.x / width))) } }
}
