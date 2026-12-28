import QtQuick
import QtQuick.Shapes

// Fondo: la portada desenfocada (se prepara una vez por canción) con deriva lenta y un velo suave.
Item {
    id: bg
    property real ft: 0                 // tiempo virtual de la deriva
    property int frames: 0
    clip: true

    Rectangle { anchors.fill: parent; color: Qt.rgba(5 / 255, 5 / 255, 8 / 255, fx.winOpacity) }

    Item {
        id: art
        width: bg.width * 1.16; height: bg.height * 1.16
        x: -bg.width * 0.08 + Math.sin(bg.ft * 0.07) * bg.width * 0.07
        y: -bg.height * 0.08 + Math.cos(bg.ft * 0.05) * bg.height * 0.07
        Image {
            anchors.fill: parent; smooth: true; cache: false
            source: fx.prevCover >= 0 ? "image://cover/blur/" + fx.prevCover : ""
            opacity: 1.0 - fx.coverMix
            visible: opacity > 0.01
        }
        Image {
            anchors.fill: parent; smooth: true; cache: false
            source: fx.cover >= 0 ? "image://cover/blur/" + fx.cover : ""
            opacity: fx.cover >= 0 ? (fx.prevCover >= 0 ? fx.coverMix : 1.0) : 0
        }
    }

    // velo: más oscuro abajo, y se aclara un poco cuando la música sube
    Rectangle {
        id: veil
        anchors.fill: parent
        readonly property real lift: 0.10 * Math.min(1.0, fx.hype * 1.8)
        gradient: Gradient {
            GradientStop { position: 0.0; color: Qt.rgba(5 / 255, 5 / 255, 8 / 255, 0.48 - veil.lift) }
            GradientStop { position: 1.0; color: Qt.rgba(5 / 255, 5 / 255, 8 / 255, 0.82 - veil.lift) }
        }
    }

    // dos luces difusas con el color de acento, que laten con el ritmo
    component Glow: Shape {
        id: gl
        property color col: "white"
        property real r: 200
        width: r * 2; height: r * 2
        ShapePath {
            strokeColor: "transparent"
            fillGradient: RadialGradient {
                centerX: gl.r; centerY: gl.r; centerRadius: gl.r; focalX: gl.r; focalY: gl.r
                GradientStop { position: 0.0; color: Qt.rgba(gl.col.r, gl.col.g, gl.col.b, 0.20) }
                GradientStop { position: 1.0; color: Qt.rgba(gl.col.r, gl.col.g, gl.col.b, 0.0) }
            }
            PathAngleArc { centerX: gl.r; centerY: gl.r; radiusX: gl.r; radiusY: gl.r; startAngle: 0; sweepAngle: 360 }
        }
    }
    Glow {
        col: fx.accent; r: Math.max(1, bg.height * 0.62)
        x: bg.width * 0.12 - r + Math.sin(bg.ft * 0.11) * 60; y: -r * 0.55
        opacity: 0.6 + 0.4 * Math.min(1, fx.kick)
    }
    Glow {
        col: fx.accent2; r: Math.max(1, bg.height * 0.70)
        x: bg.width * 0.88 - r; y: bg.height - r * 0.75 + Math.cos(bg.ft * 0.09) * 50
        opacity: 0.55 + 0.45 * Math.min(1, fx.kick)
    }

    Timer {
        interval: fx.fast ? 50 : 150
        repeat: true
        running: fx.awake && !fx.frozen
        onTriggered: bg.ft += interval / 1000
    }

    // fps reales de esta capa (diagnóstico F12)
    Connections {
        target: bg.Window.window
        function onFrameSwapped() { bg.frames++ }
    }
    Timer {
        interval: 1000; repeat: true; running: fx.showDiag
        onTriggered: { fx.reportFps("bg", bg.frames); bg.frames = 0 }
    }
}
