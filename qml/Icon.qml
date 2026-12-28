import QtQuick
import QtQuick.Shapes

// Íconos de línea dibujados acá (sin depender de fuentes). Lienzo de 20×20.
Item {
    id: ic
    property string name: "library"
    property color color: "white"
    width: 20; height: 20
    readonly property var paths: ({
        library: "M3 3 V17 M8 3 V17 M12 4 L17 16",
        now: "M10 2 A8 8 0 1 1 9.99 2 M8 7 L13 10 L8 13 Z",
        search: "M9 3 A6 6 0 1 1 8.99 3 M13.5 13.5 L18 18",
        playlists: "M3 5 H17 M3 10 H11 M3 15 H11 M15 9 V16 M13 14 L17 14",
        queue: "M7 5 H17 M7 10 H17 M7 15 H17 M3 5 H3.5 M3 10 H3.5 M3 15 H3.5",
        history: "M10 2 A8 8 0 1 1 9.99 2 M10 6 V10 L13 12"
    })
    Shape {
        anchors.fill: parent
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            strokeColor: ic.color; strokeWidth: 1.8; fillColor: "transparent"
            capStyle: ShapePath.RoundCap; joinStyle: ShapePath.RoundJoin
            PathSvg { path: ic.paths[ic.name] || "" }
        }
    }
}
