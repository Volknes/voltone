import QtQuick

// VOLTONE. - interfaz completa en Qt Quick (GPU).
Item {
    id: root
    focus: true
    property int page: 1          // 0 Biblioteca · 1 Reproduciendo · 2 Buscar · 3 Playlists · 4 Cola · 5 Historial · 6 Ajustes
    readonly property bool wide: width >= 1000
    readonly property bool side: width >= 860 && height >= 540
    readonly property real sideW: side ? 224 : 0
    readonly property real cx: sideW ? sideW + 32 : 16
    property string selPid: ""
    property bool volOpen: false
    property bool lyrMode: false
    function showVol() { volOpen = true; volTimer.restart() }
    function bumpVol(d) { ui.setVolume(ui.volume + d); showVol() }
    readonly property real barH: 92
    readonly property bool hideBar: page === 1 || side
    readonly property real topH: side ? 16 : 60
    readonly property var names: ["Biblioteca", "Reproduciendo", "Buscar", "Playlists", "Cola", "Historial", "Ajustes"]
    property string renamePid: ""

    function fmt(s) { s = Math.max(0, Math.floor(s)); var m = Math.floor(s / 60), r = s % 60; return m + ":" + (r < 10 ? "0" : "") + r }
    function mixc(a, b, t) { return Qt.rgba(a.r + (b.r - a.r) * t, a.g + (b.g - a.g) * t, a.b + (b.b - a.b) * t, a.a + (b.a - a.a) * t) }

    Keys.onPressed: function (e) {
        if (e.key === Qt.Key_Space) { ui.togglePause(); e.accepted = true }
        else if (e.key === Qt.Key_F) { fs.open(); e.accepted = true }
        else if (e.key === Qt.Key_K && (e.modifiers & Qt.ControlModifier)) { pal.show(); e.accepted = true }
        else if (e.key === Qt.Key_L) { root.lyrMode = !root.lyrMode; if (root.lyrMode) root.page = 1; e.accepted = true }
        else if (e.key === Qt.Key_V) { if (root.volOpen) root.volOpen = false; else root.showVol(); e.accepted = true }
        else if (root.volOpen && e.key === Qt.Key_Up) { root.bumpVol(5); e.accepted = true }
        else if (root.volOpen && e.key === Qt.Key_Down) { root.bumpVol(-5); e.accepted = true }
        else if (root.volOpen && e.key === Qt.Key_Escape) { root.volOpen = false; e.accepted = true }
        else if (e.key === Qt.Key_F12) { ui.toggleDiag(); e.accepted = true }
        else if (e.key === Qt.Key_Right) { if (e.modifiers & Qt.ControlModifier) ui.nextTrack(); else ui.seek(fx.pos + 5); e.accepted = true }
        else if (e.key === Qt.Key_Left) { if (e.modifiers & Qt.ControlModifier) ui.prevTrack(); else ui.seek(Math.max(0, fx.pos - 5)); e.accepted = true }
        else if (e.key >= Qt.Key_1 && e.key <= Qt.Key_7) { root.page = e.key - Qt.Key_1; e.accepted = true }
        else if (e.key === Qt.Key_F1) { ui.togglePause(); e.accepted = true }
        else if (e.key === Qt.Key_F2) { ui.prevTrack(); e.accepted = true }
        else if (e.key === Qt.Key_F3) { ui.nextTrack(); e.accepted = true }
        else if (e.key === Qt.Key_F4) { ui.toggleShuffle(); e.accepted = true }
        else if (e.key === Qt.Key_F5) { ui.cycleRepeat(); e.accepted = true }
        else if (e.key === Qt.Key_F8) { ui.toggleMute(); e.accepted = true }
        else if (e.key === Qt.Key_Comma && (e.modifiers & Qt.ControlModifier)) { root.page = 6; e.accepted = true }
    }
    Component.onCompleted: if (ui.firstRun) page = 3
    DropArea {
        anchors.fill: parent; z: 200
        onEntered: function (d) { d.accepted = d.hasUrls || d.hasText }
        onDropped: function (d) {
            root.page = 3
            if (d.hasUrls) { var l = []; for (var i = 0; i < d.urls.length; i++) l.push(d.urls[i].toString()); ui.dropUrls(l) }
            else if (d.hasText) ui.addPlaylist(d.text.trim())
        }
        Rectangle { anchors.fill: parent; visible: parent.containsDrag; color: "#99000000"; border.width: 3; border.color: fx.accent
            Text { anchors.centerIn: parent; text: "Suelta aquí tu CSV o enlace"; color: "white"; font.pixelSize: 26; font.bold: true } }
    }
    Connections { target: fx; function onSigFsClosed() { root.forceActiveFocus() } }

    Backdrop { anchors.fill: parent }
    MouseArea { anchors.fill: parent; onClicked: root.forceActiveFocus() }

    // ------------------------------------------------------------ barra de volumen (tecla V)
    Timer { id: volTimer; interval: 3000; onTriggered: root.volOpen = false }
    Panel {
        id: volPop
        z: 150; width: 360; height: 76
        x: (root.width - width) / 2; y: root.height - height - 28 - (root.hideBar ? 0 : 96)
        visible: opacity > 0.01; opacity: root.volOpen ? 1 : 0
        scale: root.volOpen ? 1 : 0.94
        Behavior on opacity { NumberAnimation { duration: 160 } }
        Behavior on scale { NumberAnimation { duration: 200; easing.type: Easing.OutBack } }
        Btn { kind: "vol"; width: 36; x: 14; anchors.verticalCenter: parent.verticalCenter; active: ui.opts.muted === true; onClicked: { ui.toggleMute(); root.showVol() } }
        SeekBar { x: 62; width: parent.width - 62 - 78; anchors.verticalCenter: parent.verticalCenter
            value: ui.volume / 100; onMoved: function (f) { ui.setVolume(Math.round(f * 100)); root.showVol() } }
        Text { anchors.right: parent.right; anchors.rightMargin: 18; anchors.verticalCenter: parent.verticalCenter; width: 48; horizontalAlignment: Text.AlignRight
            text: ui.volume + "%"; color: "white"; font.pixelSize: 18; font.weight: Font.Bold }
        MouseArea { anchors.fill: parent; z: -1; hoverEnabled: true; onPositionChanged: volTimer.restart()
            onWheel: function (w) { root.bumpVol(w.angleDelta.y > 0 ? 5 : -5) } }
    }

    // ------------------------------------------------------------ barra lateral
    Panel {
        visible: root.side
        x: 16; y: 16; width: root.sideW; height: root.height - 32
        Rectangle { x: 16; y: 20; width: 44; height: 44; radius: 12; color: Style.text
            Row { anchors.centerIn: parent; spacing: 3
                Repeater { model: [10, 16, 7, 12]
                    Rectangle { required property int modelData; width: 4; height: modelData; radius: 2; color: "#000"; anchors.bottom: parent.bottom } } } }
        Text { x: 70; y: 20; text: "VOLTONE."; color: "white"; font.pixelSize: 21; font.weight: Font.Black }
        Text { x: 71; y: 46; text: "M U S I C"; color: Style.muted; font.pixelSize: 9; font.weight: Font.Bold }
        Column {
            x: 12; y: 88; width: parent.width - 24; spacing: 6
            Repeater {
                model: ["Biblioteca", "Reproduciendo", "Buscar", "Playlists", "Cola", "Historial"]
                Rectangle {
                    required property string modelData
                    required property int index
                    width: parent.width; height: 42; radius: 21
                    color: root.page === index ? fx.accent : (nm.containsMouse ? "#1a1a1e" : "transparent")
                    border.width: root.page === index ? 0 : 1; border.color: nm.containsMouse ? Style.line : "transparent"
                    Behavior on color { ColorAnimation { duration: 160 } }
                    Text { x: 20; anchors.verticalCenter: parent.verticalCenter; text: modelData
                        color: root.page === index ? "#000" : Style.text2; font.pixelSize: 14; font.weight: root.page === index ? Font.Bold : Font.Medium }
                    MouseArea { id: nm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: root.page = index }
                }
            }
        }
        // mini reproductor
        Item {
            x: 14; width: parent.width - 28; height: 150
            anchors.bottom: parent.bottom; anchors.bottomMargin: 58
            Rectangle { x: 0; y: 0; width: 52; height: 52; radius: 10; color: Style.surface; clip: true
                Text { anchors.centerIn: parent; text: "♪"; color: Style.dim; font.pixelSize: 22 }
                Image { anchors.fill: parent; source: fx.cover >= 0 ? "image://cover/" + fx.cover : ""; fillMode: Image.PreserveAspectCrop; smooth: true; cache: false
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.page = 1 } } }
            Column { x: 62; y: 8; width: parent.width - 62; spacing: 2
                Text { width: parent.width; text: ui.nowTitle !== "" ? ui.nowTitle : "Nada sonando"; color: "white"; font.pixelSize: 13; font.weight: Font.DemiBold; elide: Text.ElideRight }
                Text { width: parent.width; text: ui.nowArtist; color: Style.muted; font.pixelSize: 11; elide: Text.ElideRight } }
            Row { y: 62; anchors.horizontalCenter: parent.horizontalCenter; spacing: 10
                Btn { kind: "prev"; width: 34; onClicked: ui.prevTrack(); anchors.verticalCenter: parent.verticalCenter }
                Btn { kind: fx.playing ? "pause" : "play"; big: true; width: 46; onClicked: ui.togglePause() }
                Btn { kind: "next"; width: 34; onClicked: ui.nextTrack(); anchors.verticalCenter: parent.verticalCenter } }
            Row { y: 116; spacing: 8; width: parent.width
                Btn { kind: "vol"; width: 30; active: ui.opts.muted === true; onClicked: ui.toggleMute(); anchors.verticalCenter: parent.verticalCenter }
                SeekBar { width: parent.width - 38; anchors.verticalCenter: parent.verticalCenter; value: ui.volume / 100; onMoved: function (f) { ui.setVolume(Math.round(f * 100)) } } }
        }
        Pill { x: 14; width: parent.width - 28; anchors.bottom: parent.bottom; anchors.bottomMargin: 14; text: "⚙  Ajustes"; active: root.page === 6; onClicked: root.page = 6 }
    }

    // ------------------------------------------------------------ páginas
    Item {
        id: pages
        x: root.cx; y: root.topH; width: root.width - root.cx - 16; height: root.height - root.topH - 16 - (root.hideBar ? 0 : root.barH + 12)
        Behavior on height { NumberAnimation { duration: Style.slow; easing.type: Easing.OutCubic } }

        // ---- Biblioteca
        Item {
            id: libPage
            width: parent.width; height: parent.height
            visible: opacity > 0.01; opacity: root.page === 0 ? 1 : 0
            y: root.page === 0 ? 0 : 18
            Behavior on opacity { NumberAnimation { duration: Style.mid } }
            Behavior on y { NumberAnimation { duration: Style.slow; easing.type: Easing.OutCubic } }
            readonly property bool twoCol: width >= 760
            readonly property real lw: twoCol ? Math.min(340, width * 0.30) : 0
            Panel {
                visible: libPage.twoCol
                width: libPage.lw; height: parent.height
                Rectangle { id: lcov; x: 20; y: 20; width: parent.width - 40; height: width; radius: 16; color: Style.surface; clip: true
                    Text { anchors.centerIn: parent; text: "♪"; color: Style.dim; font.pixelSize: parent.width / 4 }
                    Image { anchors.fill: parent; source: fx.cover >= 0 ? "image://cover/" + fx.cover : ""; fillMode: Image.PreserveAspectCrop; smooth: true; cache: false
                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.page = 1 } } }
                Column { x: 20; y: lcov.y + lcov.height + 14; width: parent.width - 40; spacing: 2
                    Text { width: parent.width; text: ui.nowArtist; color: Style.muted; font.pixelSize: 12; elide: Text.ElideRight }
                    Text { width: parent.width; text: ui.nowTitle !== "" ? ui.nowTitle : "Nada sonando"; color: "white"; font.pixelSize: 20; font.weight: Font.Bold; elide: Text.ElideRight } }
                Transport { x: 16; width: parent.width - 32; extras: false; y: lcov.y + lcov.height + 78 }
                Grid { x: 20; columns: 2; spacing: 8; width: parent.width - 40
                    anchors.bottom: parent.bottom; anchors.bottomMargin: 18
                    readonly property real cw: (width - 8) / 2
                    Pill { width: parent.cw; text: "Aleatorio"; active: ui.shuffle; onClicked: ui.toggleShuffle() }
                    Pill { width: parent.cw; text: ui.repeat === 2 ? "Repetir 1" : "Repetir"; active: ui.repeat > 0; onClicked: ui.cycleRepeat() }
                    Pill { width: parent.cw; text: "Silencio"; active: ui.opts.muted === true; onClicked: ui.toggleMute() }
                    Pill { width: parent.cw; text: "Actualizar"; onClicked: ui.refreshView() } }
            }
            Item {
                x: libPage.lw + (libPage.twoCol ? 16 : 0); width: parent.width - x; height: parent.height
                Panel {
                    id: vizPanel
                    visible: libPage.twoCol
                    width: parent.width; height: libPage.twoCol ? 150 : 0
                    Viz { anchors.fill: parent; anchors.margins: 20 }
                }
                Panel {
                    y: libPage.twoCol ? vizPanel.height + 16 : 0; width: parent.width; height: parent.height - y
                    Text { x: 22; y: 18; text: ui.viewTitle !== "" ? ui.viewTitle : "Biblioteca"; color: "white"; font.pixelSize: 20; font.weight: Font.Bold
                        width: parent.width - 440; elide: Text.ElideRight }
                    Text { x: 23; y: 46; text: ui.library.length + " canciones  ·  clic derecho: añadir a la cola"; color: Style.muted; font.pixelSize: 11 }
                    Field { id: flt; x: parent.width - 24 - 180; y: 18; width: 180; placeholder: "Filtrar lista…  ( / )"; onTextChanged: ui.setFilter(text) }
                    Pill { x: flt.x - 12 - width; y: 20; text: "＋ Añadir canción"; onClicked: addBox.visible = !addBox.visible }
                    Field { id: addBox; visible: false; x: 22; y: 74; width: parent.width - 44; placeholder: "Pega un enlace de YouTube o escribe qué buscar…  (Enter)"
                        onAccepted: function (t) { ui.addTrackLink(t); clear(); visible = false } }
                    TrackList { x: 12; y: addBox.visible ? 124 : 80; width: parent.width - 24; height: parent.height - y - 12; editable: true
                        model: ui.library; pid: ui.viewPid
                        emptyText: ui.playlists.length === 0 ? "Aún no tienes playlists. Ve a «Playlists» y pega un enlace de YouTube o Spotify." : ""
                        onActivated: function (r) { ui.playFrom(ui.viewPid, r) } }
                }
            }
        }

        // ---- Reproduciendo
        Item {
            id: nowPage
            width: parent.width; height: parent.height
            visible: opacity > 0.01; opacity: root.page === 1 ? 1 : 0
            y: root.page === 1 ? 0 : 18
            Behavior on opacity { NumberAnimation { duration: Style.mid } }
            Behavior on y { NumberAnimation { duration: Style.slow; easing.type: Easing.OutCubic } }
            Item {
                id: hero
                visible: !root.lyrMode
                x: 0; y: 0; width: root.wide ? parent.width * 0.56 : parent.width; height: parent.height
                readonly property real botH: 196
                readonly property real topPH: Math.max(220, height - botH - 12 - 44 - 12)
                Panel {
                    id: topP
                    width: parent.width; height: hero.topPH
                    readonly property real cs: Math.max(100, Math.min(height - 44, width * 0.40))
                    Rectangle { id: ncov; x: 22; y: (parent.height - topP.cs) / 2; width: topP.cs; height: topP.cs; radius: 18; color: Style.surface; clip: true
                        scale: 1.0 + 0.03 * fx.kick
                        Text { anchors.centerIn: parent; text: "♪"; color: Style.dim; font.pixelSize: parent.width / 3 }
                        Image { anchors.fill: parent; source: fx.cover >= 0 ? "image://cover/" + fx.cover : ""; fillMode: Image.PreserveAspectCrop; smooth: true; cache: false
                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: ui.togglePause() } } }
                    Column {
                        x: ncov.x + ncov.width + 26; width: parent.width - x - 24; anchors.verticalCenter: parent.verticalCenter; spacing: 8
                        Text { width: parent.width; text: ui.nowArtist; color: root.mixc(Qt.rgba(1, 1, 1, 0.55), fx.accent, 0.35); font.pixelSize: 13; elide: Text.ElideRight; visible: text !== "" }
                        Text { width: parent.width; text: ui.nowTitle !== "" ? ui.nowTitle : "Nada sonando"; color: "white"; font.pixelSize: 26; font.weight: Font.Bold; wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight }
                        Text { width: parent.width; text: ui.status; color: Style.muted; font.pixelSize: 12; elide: Text.ElideRight; visible: text !== "" }
                        Viz { width: parent.width; height: Math.max(40, Math.min(90, topP.height - 250)) }
                        Item { width: parent.width; height: 22
                            Text { x: 0; y: 4; text: root.fmt(fx.pos); color: Style.muted; font.pixelSize: 11 }
                            SeekBar { x: 42; width: parent.width - 84; value: fx.dur > 0 ? Math.max(0, Math.min(1, fx.pos / fx.dur)) : 0
                                onMoved: function (f) { if (fx.dur > 0) ui.seek(f * fx.dur) } }
                            Text { anchors.right: parent.right; y: 4; text: root.fmt(fx.dur); color: Style.muted; font.pixelSize: 11 } }
                        Row { spacing: 14
                            Btn { kind: "prev"; onClicked: ui.prevTrack(); anchors.verticalCenter: parent.verticalCenter }
                            Btn { kind: fx.playing ? "pause" : "play"; big: true; onClicked: ui.togglePause() }
                            Btn { kind: "next"; onClicked: ui.nextTrack(); anchors.verticalCenter: parent.verticalCenter } }
                        Flow { width: parent.width; spacing: 8
                            Pill { text: "Pantalla completa"; onClicked: fs.open() }
                            Pill { text: "Letra grande"; active: root.lyrMode; onClicked: root.lyrMode = !root.lyrMode }
                            Pill { text: ui.favMap[ui.nowId] === true ? "♥  Me gusta" : "♡  Me gusta"; active: ui.favMap[ui.nowId] === true; off: !ui.hasTrack; onClicked: ui.toggleFavNow() } }
                    }
                }
                Row {
                    y: hero.topPH + 12; width: parent.width; height: hero.botH; spacing: 12
                    readonly property real cw: (width - 24) / 3
                    Panel { width: parent.cw; height: parent.height
                        Text { x: 18; y: 16; text: "TONO"; color: Style.muted; font.pixelSize: 11; font.letterSpacing: 1.5; font.weight: Font.Bold }
                        Btn { kind: "text"; label: "−"; width: 34; x: 18; y: 62; onClicked: ui.setSemitones(ui.opts.semitones - 1) }
                        Btn { kind: "text"; label: "+"; width: 34; x: parent.width - 52; y: 62; onClicked: ui.setSemitones(ui.opts.semitones + 1) }
                        Text { x: 60; width: parent.width - 120; y: 52; horizontalAlignment: Text.AlignHCenter; text: (ui.opts.semitones > 0 ? "+" : "") + ui.opts.semitones
                            color: "white"; font.pixelSize: 36; font.weight: Font.Bold }
                        Text { x: 0; width: parent.width; y: 100; horizontalAlignment: Text.AlignHCenter; text: "semitonos"; color: Style.muted; font.pixelSize: 11 }
                        Pill { x: 16; width: parent.width - 32; anchors.bottom: parent.bottom; anchors.bottomMargin: 14; text: "Restablecer"; onClicked: ui.setSemitones(0) } }
                    Panel { width: parent.cw; height: parent.height
                        Text { x: 18; y: 16; text: "VELOCIDAD"; color: Style.muted; font.pixelSize: 11; font.letterSpacing: 1.5; font.weight: Font.Bold }
                        Text { x: 0; width: parent.width; y: 34; horizontalAlignment: Text.AlignHCenter; text: Number(ui.opts.speed).toFixed(2) + "×"; color: "white"; font.pixelSize: 32; font.weight: Font.Bold }
                        Text { x: 0; width: parent.width; y: 74; horizontalAlignment: Text.AlignHCenter; text: "de la original"; color: Style.muted; font.pixelSize: 11 }
                        SeekBar { x: 18; y: 94; width: parent.width - 36; value: (ui.opts.speed - 0.5) / 1.5; onMoved: function (f) { ui.setSpeed(0.5 + f * 1.5) } }
                        Row { x: 16; y: 116; spacing: 6
                            Pill { text: "0.75×"; pad: 18; onClicked: ui.setSpeed(0.75) }
                            Pill { text: "1×"; pad: 18; onClicked: ui.setSpeed(1.0) }
                            Pill { text: "1.25×"; pad: 18; onClicked: ui.setSpeed(1.25) } }
                        Pill { x: 16; width: parent.width - 32; anchors.bottom: parent.bottom; anchors.bottomMargin: 12; text: "Conservar tono"; solid: ui.opts.pitchFix === true; onClicked: ui.togglePitchFix() } }
                    Panel { width: parent.cw; height: parent.height
                        Text { x: 18; y: 16; text: "BUCLE A–B"; color: Style.muted; font.pixelSize: 11; font.letterSpacing: 1.5; font.weight: Font.Bold }
                        Text { x: 0; width: parent.width; y: 44; horizontalAlignment: Text.AlignHCenter; color: "white"; font.pixelSize: 22; font.weight: Font.Bold
                            text: ui.opts.loopA >= 0 ? (root.fmt(ui.opts.loopA) + " → " + (ui.opts.loopB >= 0 ? root.fmt(ui.opts.loopB) : "…")) : "—" }
                        Text { x: 0; width: parent.width; y: 82; horizontalAlignment: Text.AlignHCenter; text: "marca un tramo para repetirlo"; color: Style.muted; font.pixelSize: 11 }
                        Row { x: 16; y: 108; spacing: 8
                            Pill { text: "Marcar A"; width: (parent.parent.width - 40) / 2; onClicked: ui.markA() }
                            Pill { text: "Marcar B"; width: (parent.parent.width - 40) / 2; onClicked: ui.markB() } }
                        Pill { x: 16; width: parent.width - 32; anchors.bottom: parent.bottom; anchors.bottomMargin: 12; text: "Borrar bucle"; onClicked: ui.clearLoop() } }
                }
                Pill { y: parent.height - 36; text: "Mantener ajustes al cambiar de canción"; active: ui.opts.keepSettings === true
                    onClicked: ui.setOpt("keepSettings", !(ui.opts.keepSettings === true)) }
                Text { anchors.right: parent.right; y: parent.height - 26; text: "[ ] tono · , . velocidad · A / B bucle"; color: Style.dim; font.pixelSize: 11 }
            }
            // letra: texto abierto sobre el cristal, sin caja
            Item {
                visible: root.wide || root.lyrMode
                x: root.lyrMode ? 0 : hero.width + 28; y: 0; width: root.lyrMode ? parent.width : parent.width - hero.width - 28; height: parent.height
                Rectangle { anchors.fill: parent; radius: Style.radius; color: Qt.rgba(0, 0, 0, 0.55) }
                Row { visible: root.lyrMode; anchors.top: parent.top; anchors.right: parent.right; anchors.margins: 16; spacing: 8; z: 5
                    Pill { text: ui.favMap[ui.nowId] === true ? "♥" : "♡"; pad: 22; active: ui.favMap[ui.nowId] === true; onClicked: ui.toggleFavNow() }
                    Pill { text: "✕  Cerrar letra"; onClicked: root.lyrMode = false } }
                Text { visible: root.lyrMode; x: 24; y: 18; width: parent.width - 300; text: ui.nowTitle + (ui.nowArtist !== "" ? "  ·  " + ui.nowArtist : "")
                    color: Style.muted; font.pixelSize: 14; elide: Text.ElideRight }
                Text { visible: fx.lines.length === 0; anchors.centerIn: parent; text: ui.hasTrack ? "Sin letra sincronizada" : "Elige una canción"
                    color: Style.dim; font.pixelSize: 16 }
                ListView {
                    id: lyr
                    anchors.fill: parent; anchors.leftMargin: 8
                    clip: true; interactive: false; model: fx.lines
                    currentIndex: Math.max(0, fx.lineIdx)
                    highlightRangeMode: ListView.StrictlyEnforceRange
                    preferredHighlightBegin: height * 0.5 - 40; preferredHighlightEnd: height * 0.5 + 40
                    highlightMoveDuration: 650; highlightMoveVelocity: -1
                    readonly property real fontPx: root.lyrMode ? Math.max(30, Math.min(72, width / 13)) : Math.max(24, Math.min(44, width / 11))
                    delegate: Item {
                        id: lr
                        required property int index
                        required property string modelData
                        readonly property bool cur: index === lyr.currentIndex && fx.lineIdx >= 0
                        readonly property int d: Math.abs(index - Math.max(0, fx.lineIdx))
                        readonly property var words: modelData.split(" ")
                        readonly property real yy: y - lyr.contentY
                        readonly property real edge: Math.max(0, Math.min(1, Math.min(yy + height, lyr.height - yy) / 110))
                        width: lyr.width; height: fl.implicitHeight * 0.9 + 24
                        opacity: (cur ? 1.0 : Math.max(0.10, 0.48 - d * 0.12)) * edge
                        Behavior on opacity { NumberAnimation { duration: 380; easing.type: Easing.OutCubic } }
                        Flow {
                            id: fl
                            y: 12; width: parent.width / 0.9
                            transformOrigin: Item.TopLeft
                            scale: lr.cur ? 0.9 + 0.03 * fx.kick : 0.76
                            Behavior on scale { NumberAnimation { duration: 440; easing.type: Easing.OutBack; easing.overshoot: 1.2 } }
                            Repeater {
                                model: lr.words
                                Text {
                                    required property int index
                                    required property string modelData
                                    readonly property real wp: lr.cur ? Math.max(0, Math.min(1, fx.lineFrac * lr.words.length - index))
                                                                      : (lr.index < lyr.currentIndex ? 1 : 0)
                                    text: modelData + " "; font.pixelSize: lyr.fontPx; font.weight: Font.Bold
                                    color: root.mixc(Qt.rgba(1, 1, 1, 0.42), root.mixc(Qt.rgba(1, 1, 1, 1), fx.accent, 0.25), wp)
                                }
                            }
                        }
                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: ui.seekLine(lr.index) }
                    }
                }
            }
        }

        // ---- Buscar
        Panel {
            width: parent.width; height: parent.height
            visible: opacity > 0.01; opacity: root.page === 2 ? 1 : 0
            y: root.page === 2 ? 0 : 18
            Behavior on opacity { NumberAnimation { duration: Style.mid } }
            Behavior on y { NumberAnimation { duration: Style.slow; easing.type: Easing.OutCubic } }
            Field { id: sq; x: 20; y: 18; width: parent.width - 40 - 12 - sbtn.width; placeholder: "Ej: System of a Down Chop Suey…  (Enter para buscar)"; onAccepted: function (t) { ui.search(t) } }
            Pill { id: sbtn; x: parent.width - 20 - width; y: 20; text: "Buscar en YouTube"; solid: true; onClicked: ui.search(sq.text) }
            Text { x: 0; y: 70; width: parent.width; horizontalAlignment: Text.AlignHCenter; text: ui.searchStatus !== "" ? ui.searchStatus : "Reproduce una canción y aquí aparecerán recomendaciones similares."
                color: Style.muted; font.pixelSize: 12; elide: Text.ElideRight }
            TrackList { x: 12; y: 96; width: parent.width - 24; height: parent.height - 108
                model: ui.results; pid: "search_temp"; onActivated: function (r) { ui.playFrom("search_temp", r) } }
        }

        // ---- Playlists
        Item {
            width: parent.width; height: parent.height
            visible: opacity > 0.01; opacity: root.page === 3 ? 1 : 0
            y: root.page === 3 ? 0 : 18
            Behavior on opacity { NumberAnimation { duration: Style.mid } }
            Behavior on y { NumberAnimation { duration: Style.slow; easing.type: Easing.OutCubic } }
            Panel {
                id: addP
                width: parent.width; height: 172
                Text { x: 24; y: 16; text: "Agregar playlist"; color: "white"; font.pixelSize: 26; font.weight: Font.Bold }
                Text { x: 25; y: 56; text: "Pega un enlace de YouTube o de Spotify, o importa un CSV (botón «CSV…»), que no tiene límite de canciones."; color: Style.muted; font.pixelSize: 12
                    width: parent.width - 50; elide: Text.ElideRight }
                Row { x: 24; y: 82; spacing: 12; width: parent.width - 48
                    Field { id: pf; width: parent.width - 12 * 3 - 150 - 74 - 130; placeholder: "https://www.youtube.com/playlist?list=…  ·  https://open.spotify.com/playlist/…"
                        onAccepted: function (t) { ui.addPlaylist(t); clear() } }
                    Pill { text: "Agregar playlist"; solid: true; anchors.verticalCenter: parent.verticalCenter; onClicked: { ui.addPlaylist(pf.text); pf.clear() } }
                    Pill { text: "CSV…"; anchors.verticalCenter: parent.verticalCenter; onClicked: ui.pickCsv() }
                    Pill { text: "Nueva playlist"; anchors.verticalCenter: parent.verticalCenter; onClicked: ui.newPlaylist() } }
                Text { x: 25; y: 132; text: ui.status !== "" ? ui.status : (ui.playlists.length === 0 ? "Bienvenido: pega arriba el enlace de una playlist de YouTube o Spotify (o suelta un .csv) para empezar." : "")
                    color: Style.muted; font.pixelSize: 12; width: parent.width - 52; elide: Text.ElideRight }
            }
            Panel {
                y: addP.height + 16; width: parent.width; height: parent.height - y
                ListView {
                    x: 12; y: 12; width: parent.width - 24; height: parent.height - 12 - 64
                    clip: true; model: ui.playlists; boundsBehavior: Flickable.StopAtBounds
                    delegate: Item {
                        required property var modelData
                        readonly property bool cur: ui.playingPid === modelData.pid
                        readonly property bool sel: root.selPid === modelData.pid
                        width: ListView.view.width; height: 62
                        Rectangle { anchors.fill: parent; anchors.margins: 3; radius: 14
                            color: sel ? Qt.rgba(fx.accent.r, fx.accent.g, fx.accent.b, 0.20) : (cur ? Qt.rgba(fx.accent.r, fx.accent.g, fx.accent.b, 0.10) : (pm.containsMouse ? Qt.rgba(1, 1, 1, 0.06) : "transparent")) }
                        Rectangle { visible: cur; x: 3; y: 16; width: 3; height: parent.height - 32; radius: 2; color: fx.accent }
                        Image { x: 14; y: 8; width: 46; height: 46; fillMode: Image.PreserveAspectCrop; smooth: true; cache: false
                            source: modelData.thumb ? "image://thumb/" + modelData.thumb + "?" + ui.thumbRev : "" }
                        Column { x: 72; anchors.verticalCenter: parent.verticalCenter; spacing: 3; width: parent.width - 90
                            Text { width: parent.width; text: modelData.title; elide: Text.ElideRight; font.pixelSize: 15; font.weight: Font.DemiBold; color: cur ? fx.accent : Style.text }
                            Text { text: (modelData.count > 0 ? modelData.count + " canciones" : "sin leer todavía")
                                        + (modelData.local ? "  ·  local" : (modelData.edited ? "  ·  editada" : "")); font.pixelSize: 12; color: Style.muted } }
                        MouseArea { id: pm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: root.selPid = modelData.pid
                            onDoubleClicked: { ui.openPlaylist(modelData.pid); root.page = 0 } }
                    }
                }
                Row { x: 20; anchors.bottom: parent.bottom; anchors.bottomMargin: 14; spacing: 10
                    Pill { text: "Abrir"; off: root.selPid === ""; onClicked: { ui.openPlaylist(root.selPid); root.page = 0 } }
                    Pill { text: "Renombrar"; off: root.selPid === ""; onClicked: { for (var k = 0; k < ui.playlists.length; k++) if (ui.playlists[k].pid === root.selPid) renameField.text = ui.playlists[k].title; root.renamePid = root.selPid; renameField.focusInput() } }
                    Pill { text: "Actualizar"; off: root.selPid === ""; onClicked: ui.refreshPlaylist(root.selPid) } }
                Pill { anchors.right: parent.right; anchors.rightMargin: 20; anchors.bottom: parent.bottom; anchors.bottomMargin: 14
                    text: "Eliminar"; off: root.selPid === ""; onClicked: { ui.deletePlaylist(root.selPid); root.selPid = "" } }
            }
        }

        // ---- Cola
        Panel {
            width: parent.width; height: parent.height
            visible: opacity > 0.01; opacity: root.page === 4 ? 1 : 0
            y: root.page === 4 ? 0 : 18
            Behavior on opacity { NumberAnimation { duration: Style.mid } }
            Behavior on y { NumberAnimation { duration: Style.slow; easing.type: Easing.OutCubic } }
            Text { x: 22; y: 14; text: "Cola de reproducción"; color: "white"; font.pixelSize: 20; font.weight: Font.Bold }
            Text { x: 23; y: 44; text: ui.queue.length > 0 ? ui.queue.length + " en cola  ·  suena antes que el resto de la lista" : "Nada en cola"; color: Style.muted; font.pixelSize: 12 }
            Pill { anchors.right: parent.right; anchors.rightMargin: 20; y: 18; text: "Vaciar cola"; off: ui.queue.length === 0; onClicked: ui.clearQueue() }
            TrackList { id: qlist; x: 12; y: 76; width: parent.width - 24; height: parent.height - 76 - 100; isQueue: true; selectable: true
                model: ui.queue; emptyText: "La cola está vacía.\nEn Biblioteca o Buscar, pulsa Q sobre una canción\n(o clic derecho) para encolarla."
                onActivated: function (r) { ui.playQueue(r) } }
            Row { x: 20; anchors.bottom: parent.bottom; anchors.bottomMargin: 44; spacing: 10
                Pill { text: "Reproducir ahora"; solid: true; off: qlist.selRow < 0; onClicked: { ui.playQueue(qlist.selRow) } }
                Pill { text: "Subir"; off: qlist.selRow < 0; onClicked: { ui.moveQueue(qlist.selRow, -1); qlist.selRow = Math.max(0, qlist.selRow - 1) } }
                Pill { text: "Bajar"; off: qlist.selRow < 0; onClicked: { ui.moveQueue(qlist.selRow, 1); qlist.selRow = Math.min(ui.queue.length - 1, qlist.selRow + 1) } } }
            Pill { anchors.right: parent.right; anchors.rightMargin: 20; anchors.bottom: parent.bottom; anchors.bottomMargin: 44
                text: "Quitar"; off: qlist.selRow < 0; onClicked: { ui.removeQueue(qlist.selRow); qlist.selRow = -1 } }
            Text { x: 0; width: parent.width; anchors.bottom: parent.bottom; anchors.bottomMargin: 14; horizontalAlignment: Text.AlignHCenter
                text: "Doble clic reproducir  ·  ✕ quitar  ·  Subir / Bajar para reordenar"; color: Style.dim; font.pixelSize: 11 }
        }

        // ---- Historial
        Panel {
            width: parent.width; height: parent.height
            visible: opacity > 0.01; opacity: root.page === 5 ? 1 : 0
            y: root.page === 5 ? 0 : 18
            Behavior on opacity { NumberAnimation { duration: Style.mid } }
            Behavior on y { NumberAnimation { duration: Style.slow; easing.type: Easing.OutCubic } }
            Text { x: 22; y: 14; text: "Historial"; color: "white"; font.pixelSize: 20; font.weight: Font.Bold }
            Text { x: 23; y: 44; text: ui.history.length > 0 ? "Lo último que escuchaste" : "Aún no has escuchado nada"; color: Style.muted; font.pixelSize: 12 }
            Pill { anchors.right: parent.right; anchors.rightMargin: 20; y: 18; text: "Vaciar historial"; off: ui.history.length === 0; onClicked: ui.clearHistory() }
            TrackList { id: hlist; x: 12; y: 76; width: parent.width - 24; height: parent.height - 76 - 68; pid: "__hist"; selectable: true
                model: ui.history; onActivated: function (r) { ui.playHistory(r) } }
            Row { x: 20; anchors.bottom: parent.bottom; anchors.bottomMargin: 14; spacing: 10
                Pill { text: "Reproducir ahora"; solid: true; off: hlist.selRow < 0; onClicked: ui.playHistory(hlist.selRow) }
                Pill { text: "Quitar"; off: hlist.selRow < 0
                    onClicked: { if (hlist.selRow >= 0 && hlist.selRow < ui.history.length) ui.removeHistoryId(ui.history[hlist.selRow].id); hlist.selRow = -1 } } }
        }

        // ---- Ajustes
        Panel {
            width: parent.width; height: parent.height
            visible: opacity > 0.01; opacity: root.page === 6 ? 1 : 0
            y: root.page === 6 ? 0 : 18
            Behavior on opacity { NumberAnimation { duration: Style.mid } }
            Behavior on y { NumberAnimation { duration: Style.slow; easing.type: Easing.OutCubic } }
            Text { x: 24; y: 18; text: "Ajustes"; color: "white"; font.pixelSize: 24; font.weight: Font.Bold }
            Flickable {
                x: 12; y: 64; width: parent.width - 24; height: parent.height - 76
                contentHeight: sc.height + 20; clip: true; boundsBehavior: Flickable.StopAtBounds
                Column {
                    id: sc; x: 12; width: parent.width - 24; spacing: 6
                    Text { text: "APARIENCIA"; color: Style.muted; font.pixelSize: 11; font.letterSpacing: 1.5; topPadding: 4 }
                    Toggle { width: parent.width; label: "Color dinámico"; hint: "El acento sigue los colores de la portada"
                        on: ui.opts.dynamic === true; onToggled: function (v) { ui.setOpt("dynamic", v) } }
                    Flow { width: parent.width; spacing: 8; visible: ui.opts.dynamic !== true
                        Repeater { model: ui.accentNames
                            Chip { required property var modelData; text: modelData.name; swatch: modelData.color
                                selected: ui.opts.accent === modelData.name; onClicked: ui.setAccent(modelData.name) } } }
                    Toggle { width: parent.width; label: "Portadas a color"; hint: "Desactívalo para verlas en escala de grises"
                        on: ui.opts.colorArt === true; onToggled: function (v) { ui.setOpt("colorArt", v) } }
                    Toggle { width: parent.width; label: "Partículas y llamas"; on: ui.opts.particles === true
                        onToggled: function (v) { ui.setOpt("particles", v) } }
                    Toggle { width: parent.width; label: "Ráfagas al cambiar de canción"; on: ui.opts.splash === true
                        onToggled: function (v) { ui.setOpt("splash", v) } }
                    Toggle { width: parent.width; label: "Notificaciones de escritorio"; on: ui.opts.notifications === true
                        onToggled: function (v) { ui.setOpt("notifications", v) } }
                    Toggle { width: parent.width; label: "Mostrar lo que escucho en Discord"; on: ui.opts.discord === true
                        onToggled: function (v) { ui.setOpt("discord", v) } }
                    Text { text: "SONIDO"; color: Style.muted; font.pixelSize: 11; font.letterSpacing: 1.5; topPadding: 14 }
                    Flow { width: parent.width; spacing: 8
                        Text { text: "Ecualizador"; color: Style.text; font.pixelSize: 15; height: 34; verticalAlignment: Text.AlignVCenter; rightPadding: 8 }
                        Chip { text: "Plano"; onClicked: ui.setEq("plano") }
                        Chip { text: "Bajo"; onClicked: ui.setEq("bajo") }
                        Chip { text: "Voz"; onClicked: ui.setEq("voz") }
                        Chip { text: "Viva"; onClicked: ui.setEq("viva") } }
                    Flow { width: parent.width; spacing: 8
                        Text { text: "Tono  " + (ui.opts.semitones > 0 ? "+" : "") + ui.opts.semitones; color: Style.text; font.pixelSize: 15; height: 34; verticalAlignment: Text.AlignVCenter; rightPadding: 8 }
                        Chip { text: "−"; onClicked: ui.setSemitones(ui.opts.semitones - 1) }
                        Chip { text: "+"; onClicked: ui.setSemitones(ui.opts.semitones + 1) }
                        Chip { text: "0"; onClicked: ui.setSemitones(0) } }
                    Flow { width: parent.width; spacing: 8
                        Text { text: "Velocidad  " + Number(ui.opts.speed).toFixed(2) + "×"; color: Style.text; font.pixelSize: 15; height: 34; verticalAlignment: Text.AlignVCenter; rightPadding: 8 }
                        Chip { text: "0.75×"; onClicked: ui.setSpeed(0.75) }
                        Chip { text: "1×"; onClicked: ui.setSpeed(1.0) }
                        Chip { text: "1.25×"; onClicked: ui.setSpeed(1.25) }
                        Chip { text: "1.5×"; onClicked: ui.setSpeed(1.5) } }
                    Toggle { width: parent.width; label: "Conservar tono y velocidad"; hint: "Al cambiar de canción"
                        on: ui.opts.keepSettings === true; onToggled: function (v) { ui.setOpt("keepSettings", v) } }
                    Text { text: "TEMPORIZADOR DE SUEÑO"; color: Style.muted; font.pixelSize: 11; font.letterSpacing: 1.5; topPadding: 14 }
                    Flow { width: parent.width; spacing: 8
                        Chip { text: "Apagado"; onClicked: ui.setSleep(0) }
                        Chip { text: "15 min"; onClicked: ui.setSleep(15) }
                        Chip { text: "30 min"; onClicked: ui.setSleep(30) }
                        Chip { text: "60 min"; onClicked: ui.setSleep(60) } }
                    Text { text: "OTROS"; color: Style.muted; font.pixelSize: 11; font.letterSpacing: 1.5; topPadding: 14 }
                    Flow { width: parent.width; spacing: 8
                        Chip { text: "Restablecer ajustes"; onClicked: ui.resetSettings() }
                        Chip { text: "Diagnóstico (F12)"; onClicked: ui.toggleDiag() }
                        Chip { text: "Abrir ventana clásica"; onClicked: ui.openClassic() } }
                }
            }
        }
    }

    // ------------------------------------------------------------ renombrar playlist
    Rectangle {
        id: renameOverlay
        anchors.fill: parent; z: 50; visible: root.renamePid !== ""; color: "#99000000"
        MouseArea { anchors.fill: parent; onClicked: root.renamePid = "" }
        Rectangle {
            width: Math.min(440, parent.width - 48); height: 176; anchors.centerIn: parent; radius: 20
            color: Style.surface; border.width: 1; border.color: Style.line
            MouseArea { anchors.fill: parent }
            Text { x: 20; y: 18; text: "Renombrar playlist"; color: Style.text; font.pixelSize: 18; font.weight: Font.Bold }
            Field { id: renameField; x: 20; y: 56; width: parent.width - 40; placeholder: "Nombre de la playlist…"
                onAccepted: function (t) { ui.renamePlaylist(root.renamePid, t); root.renamePid = "" } }
            Row { x: 20; y: 112; spacing: 10
                Rectangle { width: 108; height: 38; radius: 19; color: fx.accent
                    Text { anchors.centerIn: parent; text: "Guardar"; color: "#000"; font.bold: true; font.pixelSize: 13 }
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                        onClicked: { ui.renamePlaylist(root.renamePid, renameField.text); root.renamePid = "" } } }
                Rectangle { width: 100; height: 38; radius: 19; color: Style.hover
                    Text { anchors.centerIn: parent; text: "Cancelar"; color: Style.text2; font.pixelSize: 13 }
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.renamePid = "" } }
            }
        }
    }

    // ------------------------------------------------------------ barra de reproducción
    Panel {
        id: bar
        readonly property bool compact: width < 760
        x: root.cx; width: root.width - root.cx - 16; height: root.barH
        y: root.hideBar ? root.height + 8 : root.height - 16 - root.barH
        Behavior on y { NumberAnimation { duration: Style.slow; easing.type: Easing.OutCubic } }
        Image {
            x: 16; y: 16; width: 60; height: 60
            source: fx.cover >= 0 ? "image://cover/" + fx.cover : ""; fillMode: Image.PreserveAspectCrop; smooth: true; cache: false
            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.page = 1 }
        }
        Column {
            x: 88; y: 22; width: bar.compact ? 120 : Math.max(80, Math.min(240, parent.width * 0.2)); spacing: 3
            Text { width: parent.width; text: ui.nowTitle !== "" ? ui.nowTitle : "Nada sonando"; color: "white"; font.pixelSize: 15; font.weight: Font.Bold; elide: Text.ElideRight }
            Text { width: parent.width; text: ui.nowArtist; color: Style.muted; font.pixelSize: 12; elide: Text.ElideRight }
        }
        Transport {
            anchors.horizontalCenter: bar.compact ? undefined : parent.horizontalCenter
            x: bar.compact ? 220 : 0
            y: 10
            width: bar.compact ? parent.width - 240 : Math.min(parent.width - 560, 620)
            extras: !bar.compact
        }
        Row {
            visible: !bar.compact
            anchors.right: parent.right; anchors.rightMargin: 18; y: 28; spacing: 10
            Btn { kind: "vol"; width: 32; height: 32; onClicked: ui.setVolume(ui.volume > 0 ? 0 : 70); anchors.verticalCenter: parent.verticalCenter }
            SeekBar { width: 110; anchors.verticalCenter: parent.verticalCenter; value: ui.volume / 100; onMoved: function (f) { ui.setVolume(Math.round(f * 100)) } }
            Btn { kind: "full"; width: 32; height: 32; onClicked: fs.open(); anchors.verticalCenter: parent.verticalCenter }
        }
    }

    // navegación superior cuando no hay barra lateral (modo compacto)
    Flickable {
        visible: !root.side
        x: 16; y: 12; width: root.width - 32; height: 40
        contentWidth: nav.width; clip: true; boundsBehavior: Flickable.StopAtBounds
        Row { id: nav; spacing: 8
            Repeater { model: root.names
                Chip { required property string modelData; required property int index; text: modelData; selected: root.page === index; onClicked: root.page = index } } }
    }

    Toast { }
    CommandPalette { id: pal
        onGoPage: function (p) { root.page = p }
        onFullscreen: fs.open()
        onLyrics: { root.lyrMode = true; root.page = 1 }
        onDismissed: root.forceActiveFocus() }
    Focus { id: fs; anchors.fill: parent }
    Flames { anchors.fill: parent; enabled: false }
}
