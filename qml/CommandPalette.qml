import QtQuick

// Paleta de comandos (Ctrl + K): escribe y la app hace lo que sea.
Item {
    id: pal
    property bool open: false
    property var results: []
    property int cur: 0
    signal goPage(int p)
    signal fullscreen()
    signal lyrics()
    signal dismissed()
    anchors.fill: parent
    z: 300
    visible: opacity > 0.01
    opacity: open ? 1 : 0
    Behavior on opacity { NumberAnimation { duration: 140 } }

    readonly property var base: [
        { t: "Ir a Biblioteca", s: "Navegación", f: function () { pal.goPage(0) } },
        { t: "Ir a Reproduciendo", s: "Navegación", f: function () { pal.goPage(1) } },
        { t: "Ir a Buscar", s: "Navegación", f: function () { pal.goPage(2) } },
        { t: "Ir a Playlists", s: "Navegación", f: function () { pal.goPage(3) } },
        { t: "Ir a Cola", s: "Navegación", f: function () { pal.goPage(4) } },
        { t: "Ir a Historial", s: "Navegación", f: function () { pal.goPage(5) } },
        { t: "Abrir Ajustes", s: "Navegación", f: function () { pal.goPage(6) } },
        { t: "Pausar / Reproducir", s: "Control", f: function () { ui.togglePause() } },
        { t: "Siguiente canción", s: "Control", f: function () { ui.nextTrack() } },
        { t: "Canción anterior", s: "Control", f: function () { ui.prevTrack() } },
        { t: "Aleatorio", s: "Control", f: function () { ui.toggleShuffle() } },
        { t: "Repetir", s: "Control", f: function () { ui.cycleRepeat() } },
        { t: "Silenciar", s: "Control", f: function () { ui.toggleMute() } },
        { t: "Me gusta: añadir o quitar la canción actual", s: "Control", f: function () { ui.toggleFavNow() } },
        { t: "Pantalla completa", s: "Vista", f: function () { pal.fullscreen() } },
        { t: "Letra grande", s: "Vista", f: function () { pal.lyrics() } },
        { t: "Importar un CSV…", s: "Playlists", f: function () { ui.pickCsv() } }
    ]

    function show() { open = true; ti.text = ""; rebuild(); ti.forceActiveFocus() }
    function hide() { open = false; ti.focus = false; dismissed() }
    function match(t, toks) { t = t.toLowerCase(); for (var i = 0; i < toks.length; i++) if (t.indexOf(toks[i]) < 0) return false; return true }
    function mkPlay(pid, i) { return function () { ui.playFrom(pid, i) } }
    function mkOpen(pid) { return function () { ui.openPlaylist(pid); pal.goPage(0) } }
    function rebuild() {
        var qs = ti.text.trim(), toks = qs.toLowerCase().split(" ").filter(function (x) { return x !== "" }), out = [], i
        for (i = 0; i < base.length; i++)
            if (!toks.length || match(base[i].t + " " + base[i].s, toks)) out.push(base[i])
        var pls = ui.playlists
        for (i = 0; i < pls.length; i++)
            if (!toks.length || match("playlist abrir " + pls[i].title, toks))
                out.push({ t: "Abrir playlist: " + pls[i].title, s: pls[i].count + " canciones", f: mkOpen(pls[i].pid) })
        if (qs.length >= 2) {
            var tr = ui.searchAll(qs)
            for (i = 0; i < tr.length; i++)
                out.push({ t: tr[i].title, s: "Reproducir · " + tr[i].artist, f: mkPlay(tr[i].pid, tr[i].i) })
            out.push({ t: "Buscar en YouTube: " + qs, s: "Búsqueda", f: function () { ui.search(qs); pal.goPage(2) } })
        }
        results = out
        cur = 0
        list.positionViewAtBeginning()
    }
    function run() {
        if (!results.length) return
        var r = results[Math.min(cur, results.length - 1)]
        hide()
        r.f()
    }

    Rectangle { anchors.fill: parent; color: "#B3000000"
        MouseArea { anchors.fill: parent; onClicked: pal.hide() } }
    Panel {
        id: box
        width: Math.min(640, pal.width - 32); height: Math.min(480, pal.height - 80)
        x: (pal.width - width) / 2; y: Math.max(40, pal.height * 0.14)
        scale: pal.open ? 1 : 0.96
        Behavior on scale { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
        Text { x: 22; y: 22; text: "›"; color: fx.accent; font.pixelSize: 24; font.weight: Font.Bold }
        TextInput {
            id: ti; x: 50; y: 20; width: parent.width - 74; height: 30
            color: "white"; font.pixelSize: 18; clip: true; selectByMouse: true
            selectionColor: fx.accent; selectedTextColor: "#000"
            onTextChanged: pal.rebuild()
            onAccepted: pal.run()
            Keys.onUpPressed: pal.cur = Math.max(0, pal.cur - 1)
            Keys.onDownPressed: pal.cur = Math.min(pal.results.length - 1, pal.cur + 1)
            Keys.onEscapePressed: pal.hide()
            Text { visible: ti.text === ""; text: "Escribe un comando, una canción o una playlist…"; color: Style.dim; font: ti.font }
        }
        Rectangle { x: 18; y: 62; width: parent.width - 36; height: 1; color: Style.line }
        ListView {
            id: list
            x: 10; y: 70; width: parent.width - 20; height: parent.height - 80
            clip: true; model: pal.results; currentIndex: pal.cur
            boundsBehavior: Flickable.StopAtBounds
            onCurrentIndexChanged: positionViewAtIndex(currentIndex, ListView.Contain)
            delegate: Item {
                required property var modelData
                required property int index
                width: list.width; height: 46
                Rectangle { anchors.fill: parent; anchors.margins: 2; radius: 12
                    color: index === pal.cur ? Qt.rgba(fx.accent.r, fx.accent.g, fx.accent.b, 0.22) : "transparent" }
                Text { x: 16; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 190; text: modelData.t
                    color: "white"; font.pixelSize: 14; font.weight: Font.Medium; elide: Text.ElideRight }
                Text { anchors.right: parent.right; anchors.rightMargin: 16; anchors.verticalCenter: parent.verticalCenter; width: 160
                    horizontalAlignment: Text.AlignRight; text: modelData.s; color: Style.muted; font.pixelSize: 11; elide: Text.ElideRight }
                MouseArea { anchors.fill: parent; hoverEnabled: true; onPositionChanged: pal.cur = index
                    onClicked: { pal.cur = index; pal.run() } }
            }
            Text { visible: pal.results.length === 0; anchors.centerIn: parent; text: "Sin resultados"; color: Style.dim; font.pixelSize: 14 }
        }
    }
}
