import QtQuick

// Controles + progreso, reutilizable (barra inferior y pantalla Reproduciendo).
Column {
    id: tr
    property bool extras: true
    property bool large: false
    spacing: 4
    Row {
        anchors.horizontalCenter: parent.horizontalCenter; spacing: tr.large ? 18 : 12
        Btn { visible: tr.extras; kind: "shuffle"; active: ui.shuffle; onClicked: ui.toggleShuffle(); anchors.verticalCenter: parent.verticalCenter }
        Btn { kind: "prev"; onClicked: ui.prevTrack(); anchors.verticalCenter: parent.verticalCenter }
        Btn { kind: fx.playing ? "pause" : "play"; big: true; scale: tr.large ? 1.2 : 1; onClicked: ui.togglePause() }
        Btn { kind: "next"; onClicked: ui.nextTrack(); anchors.verticalCenter: parent.verticalCenter }
        Btn { visible: tr.extras; kind: "repeat"; active: ui.repeat > 0; label: ui.repeat === 2 ? "1" : ""; onClicked: ui.cycleRepeat(); anchors.verticalCenter: parent.verticalCenter }
    }
    Item {
        width: parent.width; height: 22
        Text { x: 0; y: 4; text: tr.fmt(fx.pos); color: Style.muted; font.pixelSize: 11 }
        SeekBar { x: 40; width: parent.width - 80; value: fx.dur > 0 ? Math.max(0, Math.min(1, fx.pos / fx.dur)) : 0
            onMoved: function (f) { if (fx.dur > 0) ui.seek(f * fx.dur) } }
        Text { anchors.right: parent.right; y: 4; text: tr.fmt(fx.dur); color: Style.muted; font.pixelSize: 11 }
    }
    function fmt(s) { s = Math.max(0, Math.floor(s)); var m = Math.floor(s / 60), r = s % 60; return m + ":" + (r < 10 ? "0" : "") + r }
}
