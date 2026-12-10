import QtQuick
import QtQuick.Shapes

// Pantalla completa "Ahora suena": portada con anillo que late, título, progreso y letra karaoke.
Item {
    id: fs
    property real o: 0
    property bool closing: false
        visible: o > 0.001
    opacity: o
    Behavior on o { NumberAnimation { id: oAnim; duration: 300; easing.type: Easing.OutCubic } }
    onOChanged: if (closing && o < 0.012) { closing = false; fx.fsClosed() }
    function open() { closing = false; fs.forceActiveFocus(); o = 1 }
    function close() { if (o <= 0.001 || closing) return; closing = true; o = 0 }
    function mixc(a, b, t) { return Qt.rgba(a.r + (b.r - a.r) * t, a.g + (b.g - a.g) * t, a.b + (b.b - a.b) * t, a.a + (b.a - a.a) * t) }
    function fmt(s) { s = Math.max(0, Math.floor(s)); var m = Math.floor(s / 60), r = s % 60; return m + ":" + (r < 10 ? "0" : "") + r }

    readonly property bool hasLyrics: fx.lines.length > 0
    readonly property bool wide: hasLyrics && width >= 980
    readonly property real cs: wide ? Math.min(height * 0.44, width * 0.28)
                                    : hasLyrics ? Math.min(height * 0.25, width * 0.40)
                                                : Math.min(height * 0.42, width * 0.40)
    property real cx: wide ? width * 0.27 : width / 2
    property real cy: wide ? height * 0.38 : hasLyrics ? height * 0.22 : height * 0.36
    Behavior on cx { NumberAnimation { duration: 420; easing.type: Easing.OutCubic } }
    Behavior on cy { NumberAnimation { duration: 420; easing.type: Easing.OutCubic } }

    Keys.onPressed: function (e) {
        if (fs.o < 0.5) return
        if (e.key === Qt.Key_Escape || e.key === Qt.Key_F || e.key === Qt.Key_Return || e.key === Qt.Key_Enter) { fs.close(); e.accepted = true }
        else if (e.key === Qt.Key_Space) { fx.togglePause(); e.accepted = true }
        else if (e.key === Qt.Key_Right) { fx.nextTrack(); e.accepted = true }
        else if (e.key === Qt.Key_Left) { fx.prevTrack(); e.accepted = true }
    }

    Rectangle { anchors.fill: parent; color: "#000000" }
    Image {
        anchors.fill: parent
        fillMode: Image.PreserveAspectCrop; smooth: true; cache: false
        source: fx.cover >= 0 ? "image://cover/" + fx.cover : ""
        opacity: 0.5
    }
    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: Qt.rgba(0, 0, 0, 0.72) }
            GradientStop { position: 0.5; color: Qt.rgba(0, 0, 0, 0.82) }
            GradientStop { position: 1.0; color: Qt.rgba(0, 0, 0, 0.94) }
        }
    }
    MouseArea { anchors.fill: parent; onDoubleClicked: fs.close() }

    // ---------------------------------------------------------------- portada + anillo
    Item {
        id: stage
        x: fs.cx; y: fs.cy; width: 0; height: 0
        property real kk: 0
        SpringAnimation on kk { to: fx.kick; spring: 5.5; damping: 0.28; epsilon: 0.003; running: fs.visible }
        scale: 1.0 + 0.04 * kk

        // halo
        Shape {
            x: -fs.cs; y: -fs.cs; width: fs.cs * 2; height: fs.cs * 2
            ShapePath {
                strokeColor: "transparent"
                fillGradient: RadialGradient {
                    centerX: fs.cs; centerY: fs.cs; centerRadius: fs.cs * 0.98; focalX: fs.cs; focalY: fs.cs
                    GradientStop { position: 0.45; color: Qt.rgba(fx.accent.r, fx.accent.g, fx.accent.b, 0.10 + 0.30 * stage.kk) }
                    GradientStop { position: 1.0; color: Qt.rgba(fx.accent.r, fx.accent.g, fx.accent.b, 0.0) }
                }
                PathAngleArc { centerX: fs.cs; centerY: fs.cs; radiusX: fs.cs; radiusY: fs.cs; startAngle: 0; sweepAngle: 360 }
            }
        }

        // anillo de barras
        Repeater {
            model: 48
            Item {
                id: bar
                required property int index
                readonly property real lv: fx.levels.length ? (fx.levels[index] || 0) : 0
                rotation: index * 360 / 48
                Rectangle {
                    x: -2
                    y: -(fs.cs * 0.58 + h)
                    readonly property real h: 4 + bar.lv * fs.cs * 0.20
                    width: 4; height: h; radius: 2
                    color: fs.mixc(fx.accent, fx.accent2, bar.index / 48)
                    opacity: 0.35 + 0.65 * Math.min(1, bar.lv * 1.4)
                }
            }
        }

        // portada
        Image {
            id: art
            x: -fs.cs / 2; y: -fs.cs / 2; width: fs.cs; height: fs.cs
            source: fx.fsCover >= 0 ? "image://cover/" + fx.fsCover : ""
            fillMode: Image.PreserveAspectFit; smooth: true; cache: false
            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: fx.togglePause() }
        }
        Rectangle {          // pausa
            anchors.centerIn: art; width: 74; height: 74; radius: 37
            color: Qt.rgba(0, 0, 0, 0.55); opacity: fx.playing ? 0 : 1
            Behavior on opacity { NumberAnimation { duration: 180 } }
            Row {
                anchors.centerIn: parent; spacing: 9
                Rectangle { width: 9; height: 28; radius: 3; color: "white" }
                Rectangle { width: 9; height: 28; radius: 3; color: "white" }
            }
        }
    }

    // ---------------------------------------------------------------- título + progreso
    Column {
        id: info
        x: fs.cx - width / 2
        y: fs.cy + fs.cs * 0.80 + 18
        width: Math.min(fs.cs + 120, fs.width * 0.8)
        spacing: 6
        Text {
            width: parent.width; text: fx.fsTitle; color: "white"
            font.pixelSize: Math.max(20, Math.min(34, fs.cs / 8)); font.weight: Font.Bold
            horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight; maximumLineCount: 2; wrapMode: Text.Wrap
        }
        Text {
            width: parent.width; text: fx.fsArtist; color: fs.mixc(Qt.rgba(1, 1, 1, 0.55), fx.accent, 0.35)
            font.pixelSize: Math.max(14, Math.min(20, fs.cs / 14))
            horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight
        }
        Item { width: 1; height: 12 }
        Item {
            id: pbar
            width: parent.width; height: 22
            readonly property real frac: fx.dur > 0 ? Math.max(0, Math.min(1, fx.pos / fx.dur)) : 0
            Rectangle { x: 0; y: 9; width: parent.width; height: pma.containsMouse ? 6 : 4; radius: 3; color: Qt.rgba(1, 1, 1, 0.14)
                Behavior on height { NumberAnimation { duration: 120 } } }
            Rectangle { x: 0; y: 9; width: parent.width * pbar.frac; height: pma.containsMouse ? 6 : 4; radius: 3
                color: fs.mixc(fx.accent, fx.accent2, pbar.frac)
                Behavior on height { NumberAnimation { duration: 120 } } }
            Rectangle { x: parent.width * pbar.frac - 6; y: 5; width: 12; height: 12; radius: 6; color: "white"
                opacity: pma.containsMouse ? 1 : 0; Behavior on opacity { NumberAnimation { duration: 120 } } }
            MouseArea {
                id: pma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                onClicked: function (m) { if (fx.dur > 0) fx.seekTo(Math.max(0, Math.min(1, m.x / width)) * fx.dur) }
            }
        }
        Item {
            width: parent.width; height: 18
            Text { anchors.left: parent.left; text: fs.fmt(fx.pos); color: Qt.rgba(1, 1, 1, 0.5); font.pixelSize: 12 }
            Text { anchors.right: parent.right; text: fs.fmt(fx.dur); color: Qt.rgba(1, 1, 1, 0.5); font.pixelSize: 12 }
        }
    }

    // ---------------------------------------------------------------- letra
    ListView {
        id: lv
        visible: fs.hasLyrics
        x: fs.wide ? fs.width * 0.52 : fs.width * 0.09
        y: fs.wide ? fs.height * 0.07 : fs.height * 0.68
        width: fs.wide ? fs.width * 0.42 : fs.width * 0.82
        height: fs.wide ? fs.height * 0.86 : fs.height * 0.27
        Behavior on x { NumberAnimation { duration: 420; easing.type: Easing.OutCubic } }
        Behavior on y { NumberAnimation { duration: 420; easing.type: Easing.OutCubic } }
        clip: true
        interactive: false
        model: fx.lines
        currentIndex: Math.max(0, fx.lineIdx)
        highlightRangeMode: ListView.StrictlyEnforceRange
        preferredHighlightBegin: height * 0.5 - 50
        preferredHighlightEnd: height * 0.5 + 50
        highlightMoveDuration: 620
        highlightMoveVelocity: -1
        readonly property real fontPx: Math.max(22, Math.min(50, width / (fs.wide ? 12.5 : 15)))

        delegate: Item {
            id: row
            required property int index
            required property string modelData
            readonly property bool cur: index === lv.currentIndex && fx.lineIdx >= 0
            readonly property int d: Math.abs(index - Math.max(0, fx.lineIdx))
            readonly property var words: modelData.split(" ")
            readonly property real yy: y - lv.contentY
            readonly property real edge: Math.max(0, Math.min(1, Math.min(yy + height, lv.height - yy) / 90))
            width: lv.width
            height: flow.implicitHeight * 0.9 + 26
            opacity: (cur ? 1.0 : Math.max(0.10, 0.50 - d * 0.12)) * edge
            Behavior on opacity { NumberAnimation { duration: 380; easing.type: Easing.OutCubic } }
            Flow {
                id: flow
                y: 13
                width: parent.width / 0.9
                transformOrigin: Item.TopLeft
                scale: row.cur ? 0.9 : 0.78
                Behavior on scale { NumberAnimation { duration: 420; easing.type: Easing.OutBack; easing.overshoot: 1.2 } }
                Repeater {
                    model: row.words
                    Text {
                        required property int index
                        required property string modelData
                        readonly property real wp: row.cur ? Math.max(0, Math.min(1, fx.lineFrac * row.words.length - index))
                                                           : (row.index < lv.currentIndex ? 1 : 0)
                        text: modelData + " "
                        font.pixelSize: lv.fontPx
                        font.weight: Font.Bold
                        color: fs.mixc(Qt.rgba(1, 1, 1, 0.42), fs.mixc(Qt.rgba(1, 1, 1, 1), fx.accent, 0.22), wp)
                    }
                }
            }
            MouseArea {
                anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                onClicked: fx.seekLine(row.index)
            }
        }
    }

    Text {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom; anchors.bottomMargin: 16
        text: "Esc cerrar  ·  Espacio pausa  ·  ← → pista  ·  clic en la letra o en la barra para saltar"
        color: Qt.rgba(1, 1, 1, 0.28); font.pixelSize: 12
    }
}
