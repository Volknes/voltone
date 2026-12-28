import QtQuick

// Pestaña «Sonido» de Reproduciendo: tono, velocidad y repetición de un tramo.
Flickable {
    id: sp
    contentHeight: body.height + 24
    clip: true
    boundsBehavior: Flickable.StopAtBounds

    function fmt(s) { s = Math.max(0, Math.floor(s)); var m = Math.floor(s / 60), r = s % 60; return m + ":" + (r < 10 ? "0" : "") + r }

    // control deslizante: se rellena desde «origin» hasta el valor
    component Slide: Item {
        id: sl
        property real value: 0
        property real origin: 0
        signal moved(real frac)
        height: 28
        Rectangle { y: 11; width: parent.width; height: 6; radius: 3; color: Qt.rgba(1, 1, 1, 0.12) }
        Rectangle { y: 11; height: 6; radius: 3; color: fx.accent
            x: parent.width * Math.min(sl.value, sl.origin); width: parent.width * Math.abs(sl.value - sl.origin) }
        Rectangle { visible: sl.origin > 0; x: parent.width * sl.origin - 1; y: 7; width: 2; height: 14; color: Qt.rgba(1, 1, 1, 0.3) }
        Rectangle { x: (parent.width - width) * sl.value; anchors.verticalCenter: parent.verticalCenter
            width: 18; height: 18; radius: 9; color: "white"; scale: ma.pressed ? 1.25 : ma.containsMouse ? 1.12 : 1
            Behavior on scale { NumberAnimation { duration: 120 } } }
        MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; preventStealing: true; cursorShape: Qt.PointingHandCursor
            function send(x) { sl.moved(Math.max(0, Math.min(1, x / width))) }
            onPressed: function (m) { send(m.x) }
            onPositionChanged: function (m) { if (pressed) send(m.x) } }
    }

    // opción de texto, sin cajas
    component Choice: Rectangle {
        id: ch
        property string text: ""
        property bool selected: false
        signal clicked()
        width: lbl.implicitWidth + 28; height: 32; radius: 16
        color: selected ? fx.accent : chm.containsMouse ? Qt.rgba(1, 1, 1, 0.12) : Qt.rgba(1, 1, 1, 0.06)
        Behavior on color { ColorAnimation { duration: 140 } }
        Text { id: lbl; anchors.centerIn: parent; text: ch.text; font.pixelSize: 13; font.weight: Font.DemiBold; color: ch.selected ? "#000" : Style.text2 }
        MouseArea { id: chm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: ch.clicked() }
    }

    component Head: Item {
        property string title: ""
        property string value: ""
        width: parent.width; height: 40
        Text { anchors.bottom: parent.bottom; anchors.bottomMargin: 4; text: parent.title; color: Style.muted; font.pixelSize: 14; font.weight: Font.Medium }
        Text { anchors.right: parent.right; anchors.bottom: parent.bottom; text: parent.value; color: "white"; font.pixelSize: 30; font.weight: Font.Light }
    }

    component Line: Rectangle { width: parent.width; height: 1; color: Qt.rgba(1, 1, 1, 0.09) }

    Column {
        id: body
        x: Math.max(24, (sp.width - width) / 2); y: Math.max(8, (sp.height - height) / 2)
        width: Math.min(520, sp.width - 48); spacing: 14

        Head { title: "Tono"; value: (ui.opts.semitones > 0 ? "+" : "") + ui.opts.semitones + " st" }
        Slide { width: parent.width; origin: 0.5; value: (ui.opts.semitones + 12) / 24
            onMoved: function (f) { var n = Math.round(f * 24) - 12; if (n !== ui.opts.semitones) ui.setSemitones(n) } }
        Row { spacing: 8
            Choice { text: "− 1"; onClicked: ui.setSemitones(ui.opts.semitones - 1) }
            Choice { text: "Original"; selected: ui.opts.semitones === 0; onClicked: ui.setSemitones(0) }
            Choice { text: "+ 1"; onClicked: ui.setSemitones(ui.opts.semitones + 1) } }

        Line {}
        Head { title: "Velocidad"; value: Number(ui.opts.speed).toFixed(2) + "×" }
        Slide { width: parent.width; origin: 1 / 3; value: (ui.opts.speed - 0.5) / 1.5
            onMoved: function (f) { ui.setSpeed(0.5 + f * 1.5) } }
        Row { spacing: 8
            Repeater { model: [0.75, 1, 1.25, 1.5]
                Choice { required property real modelData; text: modelData + "×"; selected: Math.abs(ui.opts.speed - modelData) < 0.01
                    onClicked: ui.setSpeed(modelData) } } }

        Line {}
        Head { title: "Repetir un tramo"
            value: ui.opts.loopA >= 0 ? sp.fmt(ui.opts.loopA) + " – " + (ui.opts.loopB >= 0 ? sp.fmt(ui.opts.loopB) : "…") : "" }
        Item {          // la canción entera, con el tramo marcado
            width: parent.width; height: 14
            readonly property real d: Math.max(1, fx.dur)
            Rectangle { y: 4; width: parent.width; height: 6; radius: 3; color: Qt.rgba(1, 1, 1, 0.12) }
            Rectangle { visible: ui.opts.loopA >= 0 && ui.opts.loopB >= 0; y: 4; height: 6; radius: 3; color: fx.accent
                x: parent.width * Math.min(1, ui.opts.loopA / parent.d); width: parent.width * Math.min(1, Math.max(0, ui.opts.loopB - ui.opts.loopA) / parent.d) }
            Rectangle { visible: ui.opts.loopA >= 0; x: (parent.width - 2) * Math.min(1, ui.opts.loopA / parent.d); width: 2; height: 14; color: fx.accent }
            Rectangle { x: (parent.width - 2) * Math.min(1, fx.pos / parent.d); y: 2; width: 2; height: 10; color: "white" }
        }
        Row { spacing: 8
            Choice { text: "Inicio aquí"; selected: ui.opts.loopA >= 0; onClicked: ui.markA() }
            Choice { text: "Fin aquí"; selected: ui.opts.loopB >= 0; onClicked: ui.markB() }
            Choice { text: "Quitar"; visible: ui.opts.loopA >= 0; onClicked: ui.clearLoop() } }

        Line {}
        Toggle { width: parent.width; label: "Conservar el tono al cambiar la velocidad"; on: ui.opts.pitchFix === true; onToggled: ui.togglePitchFix() }
        Toggle { width: parent.width; label: "Mantener estos ajustes en la próxima canción"; on: ui.opts.keepSettings === true
            onToggled: function (v) { ui.setOpt("keepSettings", v) } }
    }
}
