import QtQuick
import QtQuick.Particles

// Capa frontal transparente: brillo de lava + partículas, por encima de todos los paneles.
Item {
    id: fl
    property int frames: 0
    readonly property bool on: fx.particlesOn && fx.fxActive

    // brillo de lava
    Rectangle {
        id: lava
        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
        height: parent.height * Math.max(0.04, 0.035 + 0.06 * fx.glowH)
        visible: fl.on && fx.glow > 0.008
        gradient: Gradient {
            orientation: Gradient.Vertical
            GradientStop { position: 0.0; color: Qt.rgba(fx.accent.r, fx.accent.g, fx.accent.b, 0.0) }
            GradientStop { position: 0.55; color: Qt.rgba(fx.accent.r, fx.accent.g, fx.accent.b, 0.11 * fx.glow) }
            GradientStop { position: 0.88; color: Qt.rgba(fx.accent.r, fx.accent.g, fx.accent.b, 0.24 * fx.glow) }
            GradientStop { position: 1.0; color: Qt.rgba(1, 1, 1, 0.15 * fx.glow) }
        }
    }

    ParticleSystem { id: ps; running: fl.on || burstTimer.running || clearTimer.running }
    onOnChanged: if (!on) clearTimer.restart()
    Timer { id: clearTimer; interval: 1500; onTriggered: ps.reset() }

    ImageParticle {
        system: ps
        source: fx.glowImage
        color: fx.accent
        colorVariation: 0.18
        alpha: 0.0
        entryEffect: ImageParticle.Fade
    }

    // llamas desde el borde inferior, según la música
    Emitter {
        system: ps
        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
        height: 4
        enabled: fl.on && fx.glow > 0.05
        emitRate: Math.round((4 + 38 * fx.glow) * fx.density)
        lifeSpan: 900; lifeSpanVariation: 400
        size: 6; sizeVariation: 3; endSize: 1
        velocity: AngleDirection {
            angle: -90; angleVariation: 22
            magnitude: 40 + 110 * fx.glowH; magnitudeVariation: 35
        }
    }
    Wander { system: ps; xVariance: 55; pace: 140 }

    // ráfaga desde la portada / chispas suaves
    Emitter {
        id: burst
        system: ps
        enabled: false
        lifeSpan: 950; lifeSpanVariation: 400
        size: 6; sizeVariation: 3; endSize: 1
        shape: EllipseShape { fill: false }
        velocity: AngleDirection { angleVariation: 360; magnitude: 120; magnitudeVariation: 60 }
    }
    Timer { id: burstTimer; interval: 1400 }
    Connections {
        target: fx
        function onBurstRequested(x, y, w, h, count, speed) {
            burst.x = x; burst.y = y; burst.width = w; burst.height = h
            burst.velocity.magnitude = 120 * speed
            burst.burst(Math.round(count * fx.density))
            burstTimer.restart()
        }
    }

    // diagnóstico (F12)
    Rectangle {
        visible: fx.showDiag
        x: 10; y: 10
        width: dtxt.implicitWidth + 20; height: dtxt.implicitHeight + 14
        radius: 8; color: Qt.rgba(0, 0, 0, 0.82)
        border.color: Qt.rgba(1, 1, 1, 0.25)
        Text { id: dtxt; x: 10; y: 7; text: fx.diag; color: "#d8ffd8"; font.family: "monospace"; font.pixelSize: 12 }
    }
    Connections {
        target: fl.Window.window
        function onFrameSwapped() { fl.frames++ }
    }
    Timer {
        interval: 1000; repeat: true; running: fx.showDiag
        onTriggered: { fx.reportFps("front", fl.frames); fl.frames = 0 }
    }
}
