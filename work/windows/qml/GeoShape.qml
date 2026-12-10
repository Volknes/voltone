import QtQuick
import QtQuick.Shapes

// Figura geométrica con brillo. Se dibuja en la GPU; rotación/escala/opacidad son transformaciones del nodo.
Item {
    id: root
    property string kind: "ring"
    property color col: "white"
    width: 0
    height: 0
    readonly property bool isPoly: kind === "tri" || kind === "sq" || kind === "hex" || kind === "pent"
    function poly(k) {
        var n = k === "tri" ? 3 : k === "sq" ? 4 : k === "pent" ? 5 : 6
        var a0 = k === "tri" ? -90 : k === "sq" ? -45 : k === "pent" ? -90 : 0
        var pts = []
        for (var j = 0; j <= n; j++) {
            var a = (a0 + 360 * (j % n) / n) * Math.PI / 180
            pts.push(Qt.point(150 + 100 * Math.cos(a), 150 + 100 * Math.sin(a)))
        }
        return pts
    }
    function gcol(a) { return Qt.rgba(col.r, col.g, col.b, a) }

    Shape {
        x: -150; y: -150; width: 300; height: 300
        preferredRendererType: (fx.curveOK && Shape.CurveRenderer !== undefined) ? Shape.CurveRenderer : Shape.GeometryRenderer
        // halo del anillo
        ShapePath {
            strokeColor: "transparent"; strokeWidth: -1
            fillGradient: RadialGradient {
                centerX: 150; centerY: 150; centerRadius: 135; focalX: 150; focalY: 150
                GradientStop { position: 0.0; color: root.gcol(root.kind === "ring" ? 0.50 : 0.0) }
                GradientStop { position: 0.5; color: root.gcol(root.kind === "ring" ? 0.14 : 0.0) }
                GradientStop { position: 1.0; color: root.gcol(0.0) }
            }
            PathAngleArc { centerX: 150; centerY: 150; radiusX: 135; radiusY: 135; startAngle: 0; sweepAngle: 360 }
        }
        // círculo / anillo exterior
        ShapePath {
            strokeColor: (root.kind === "ring" || root.kind === "circ") ? root.col : "transparent"
            strokeWidth: 2.6
            fillGradient: RadialGradient {
                centerX: 150; centerY: 150; centerRadius: 100; focalX: 150; focalY: 150
                GradientStop { position: 0.0; color: root.gcol(root.kind === "circ" ? 0.50 : 0.0) }
                GradientStop { position: 0.6; color: root.gcol(root.kind === "circ" ? 0.14 : 0.0) }
                GradientStop { position: 1.0; color: root.gcol(0.0) }
            }
            PathAngleArc { centerX: 150; centerY: 150; radiusX: 100; radiusY: 100; startAngle: 0; sweepAngle: 360 }
        }
        // aro interior del anillo
        ShapePath {
            strokeColor: root.kind === "ring" ? root.gcol(0.55) : "transparent"
            strokeWidth: 1.8
            fillColor: "transparent"
            PathAngleArc { centerX: 150; centerY: 150; radiusX: 52; radiusY: 52; startAngle: 0; sweepAngle: 360 }
        }
        // polígonos
        ShapePath {
            strokeColor: root.isPoly ? root.col : "transparent"
            strokeWidth: 2.6
            fillGradient: RadialGradient {
                centerX: 150; centerY: 150; centerRadius: 150; focalX: 150; focalY: 150
                GradientStop { position: 0.0; color: root.gcol(root.isPoly ? 0.50 : 0.0) }
                GradientStop { position: 0.5; color: root.gcol(root.isPoly ? 0.14 : 0.0) }
                GradientStop { position: 1.0; color: root.gcol(0.0) }
            }
            PathPolyline { path: root.isPoly ? root.poly(root.kind) : [Qt.point(150, 150), Qt.point(150, 150)] }
        }
    }
}
