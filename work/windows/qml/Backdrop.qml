import QtQuick

// Fondo: portada (fundido cruzado) + velo + figuras que laten con el kick. Todo en la GPU.
Item {
    id: bg
    property real ft: 0                 // tiempo virtual de las figuras
    property int frames: 0

    Rectangle { anchors.fill: parent; color: Qt.rgba(5 / 255, 5 / 255, 8 / 255, fx.winOpacity) }

    Image {
        id: oldImg
        anchors.fill: parent
        fillMode: Image.PreserveAspectCrop
        smooth: true; cache: false; asynchronous: false
        source: fx.prevCover >= 0 ? "image://cover/" + fx.prevCover : ""
        opacity: 1.0 - fx.coverMix
        visible: opacity > 0.01
    }
    Image {
        anchors.fill: parent
        fillMode: Image.PreserveAspectCrop
        smooth: true; cache: false; asynchronous: false
        source: fx.cover >= 0 ? "image://cover/" + fx.cover : ""
        opacity: fx.cover >= 0 ? (fx.prevCover >= 0 ? fx.coverMix : 1.0) : 0
    }

    // velo: se aclara con el "hype" de la música
    Rectangle {
        anchors.fill: parent
        color: Qt.rgba(5 / 255, 5 / 255, 8 / 255, Math.max(0.23, 0.98 - 0.50 * Math.min(1.0, fx.hype * 1.8)))
    }

    Repeater {
        model: fx.shapes
        GeoShape {
            id: sh
            required property var modelData
            kind: modelData.k
            col: modelData.i % 2 === 0 ? fx.accent : fx.accent2
                        property real spin: 0
            readonly property real px: { var v = (modelData.x + modelData.vx * bg.ft) % 1.0; return v < 0 ? v + 1 : v }
            readonly property real py: { var v = (modelData.y + modelData.vy * bg.ft) % 1.0; return v < 0 ? v + 1 : v }
            readonly property real fade: Math.max(0, Math.min(1, Math.min(px, 1 - px, py, 1 - py) / 0.13))
            readonly property real kc: Math.max(-0.3, Math.min(1.5, ks))
            readonly property real sz: Math.min(bg.width, bg.height) * modelData.s
                                      * (1.0 + 0.06 * Math.sin(bg.ft * 0.55 + modelData.ph) + modelData.g * kc)
            x: px * bg.width
            y: py * bg.height
            scale: Math.max(0.01, sz / 100)
            rotation: modelData.rot + modelData.vr * bg.ft + spin
            opacity: Math.min(1, (94 + 128 * Math.max(0, Math.min(1.3, ks))) / 255 * fade * modelData.d)
            visible: fade > 0.002

            readonly property real ks: fx.kick
            Timer { id: unspin; interval: 90; onTriggered: sh.spin = 0 }
            Connections {
                target: fx
                function onKickHit(v) {
                    sh.spin = (Math.random() < 0.5 ? -1 : 1) * 5.0 * v * sh.modelData.d
                    unspin.restart()
                }
            }
        }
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
