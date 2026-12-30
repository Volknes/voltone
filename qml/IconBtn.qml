import QtQuick
import QtQuick.Shapes

// Botón redondo con ícono; el nombre aparece al pasar el mouse. Con «busy», un aro gira alrededor.
Item {
    id: b
    property string icon: "download"
    property string tip: ""
    property bool active: false
    property bool busy: false
    property bool off: false
    signal clicked()
    width: 40; height: 40
    opacity: off ? 0.4 : 1
    Rectangle {
        anchors.fill: parent; radius: width / 2
        color: b.active ? Qt.rgba(fx.accent.r, fx.accent.g, fx.accent.b, 0.22) : ma.containsMouse && !b.off ? Qt.rgba(1, 1, 1, 0.12) : "transparent"
        Behavior on color { ColorAnimation { duration: 140 } }
    }
    Icon {
        anchors.centerIn: parent; name: b.icon
        color: b.active ? fx.accent : ma.containsMouse && !b.off ? "white" : Style.text2
        scale: ma.pressed ? 0.88 : 1
        Behavior on scale { NumberAnimation { duration: 100 } }
    }
    Shape {
        id: ring
        anchors.fill: parent; visible: b.busy; preferredRendererType: Shape.CurveRenderer
        ShapePath {
            strokeColor: fx.accent; strokeWidth: 2; fillColor: "transparent"; capStyle: ShapePath.RoundCap
            PathAngleArc { centerX: 20; centerY: 20; radiusX: 18; radiusY: 18; startAngle: 0; sweepAngle: 100 }
        }
        RotationAnimator on rotation { running: b.busy; loops: Animation.Infinite; from: 0; to: 360; duration: 900 }
    }
    Text {
        anchors.horizontalCenter: parent.horizontalCenter; anchors.top: parent.bottom; anchors.topMargin: 3
        text: b.tip; color: Style.muted; font.pixelSize: 11
        opacity: b.busy || (ma.containsMouse && !b.off) ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 140 } }
    }
    MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: if (!b.off && !b.busy) b.clicked() }
}
