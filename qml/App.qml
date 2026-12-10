import QtQuick

// VOLTONE. - interfaz completa en Qt Quick (GPU).
Item {
    id: root
    focus: true
    property int page: 1          // 0 Biblioteca · 1 Reproduciendo · 2 Buscar · 3 Playlists · 4 Cola · 5 Historial · 6 Ajustes
    readonly property bool wide: width >= 1000
    readonly property bool side: width >= 860 && height >= 540
    readonly property real sideW: side ? 200 : 0
    readonly property real cx: sideW ? sideW + 32 : 16
    readonly property real barH: 92
    readonly property bool hideBar: page === 1
    readonly property real topH: side ? 16 : 60
    readonly property var names: ["Biblioteca", "Reproduciendo", "Buscar", "Playlists", "Cola", "Historial", "Ajustes"]
    property string renamePid: ""

    function fmt(s) { s = Math.max(0, Math.floor(s)); var m = Math.floor(s / 60), r = s % 60; return m + ":" + (r < 10 ? "0" : "") + r }
    function mixc(a, b, t) { return Qt.rgba(a.r + (b.r - a.r) * t, a.g + (b.g - a.g) * t, a.b + (b.b - a.b) * t, a.a + (b.a - a.a) * t) }

    Keys.onPressed: function (e) {
        if (e.key === Qt.Key_Space) { ui.togglePause(); e.accepted = true }
        else if (e.key === Qt.Key_F) { fs.open(); e.accepted = true }
        else if (e.key === Qt.Key_F12) { ui.toggleDiag(); e.accepted = true }
        else if (e.key === Qt.Key_Right) { if (e.modifiers & Qt.ControlModifier) ui.nextTrack(); else ui.seek(fx.pos + 5); e.accepted = true }
        else if (e.key === Qt.Key_Left) { if (e.modifiers & Qt.ControlModifier) ui.prevTrack(); else ui.seek(Math.max(0, fx.pos - 5)); e.accepted = true }
        else if (e.key >= Qt.Key_1 && e.key <= Qt.Key_7) { root.page = e.key - Qt.Key_1; e.accepted = true }
    }
    Connections { target: fx; function onSigFsClosed() { root.forceActiveFocus() } }

    Backdrop { anchors.fill: parent }
    MouseArea { anchors.fill: parent; onClicked: root.forceActiveFocus() }

    // ------------------------------------------------------------ barra lateral
    Panel {
        visible: root.side
        x: 16; y: 16; width: root.sideW; height: root.height - 32
        Text { x: 22; y: 22; text: "VOLTONE."; color: "white"; font.pixelSize: 22; font.weight: Font.Black; font.letterSpacing: 1 }
        Column {
            x: 12; y: 70; width: parent.width - 24; spacing: 4
            Repeater {
                model: root.names
                Rectangle {
                    required property string modelData
                    required property int index
                    width: parent.width; height: 42; radius: 21
                    color: root.page === index ? fx.accent : (nm.containsMouse ? "#1a1a1e" : "transparent")
                    border.width: root.page === index ? 0 : 1; border.color: nm.containsMouse ? Style.line : "transparent"
                    Behavior on color { ColorAnimation { duration: 160 } }
                    Text { x: 20; anchors.verticalCenter: parent.verticalCenter; text: modelData
                        color: root.page === index ? "#000" : Style.text2; font.pixelSize: 15; font.weight: root.page === index ? Font.Bold : Font.Medium }
                    MouseArea { id: nm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: root.page = index }
                }
            }
        }
        Column {
            x: 12; anchors.bottom: parent.bottom; anchors.bottomMargin: 14; width: parent.width - 24; spacing: 8
            Rectangle {
                width: parent.width; height: 38; radius: 19; color: fa.containsMouse ? Style.hover : Style.surface; border.width: 1; border.color: Style.line
                Text { anchors.centerIn: parent; text: "Pantalla completa"; color: Style.text2; font.pixelSize: 13 }
                MouseArea { id: fa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: fs.open() }
            }
        }
    }

    // ------------------------------------------------------------ páginas
    Item {
        id: pages
        x: root.cx; y: root.topH; width: root.width - root.cx - 16; height: root.height - root.topH - 16 - (root.hideBar ? 0 : root.barH + 12)
        Behavior on height { NumberAnimation { duration: Style.slow; easing.type: Easing.OutCubic } }

        // ---- Biblioteca
        Panel {
            width: parent.width; height: parent.height
            visible: opacity > 0.01; opacity: root.page === 0 ? 1 : 0
            y: root.page === 0 ? 0 : 18
            Behavior on opacity { NumberAnimation { duration: Style.mid } }
            Behavior on y { NumberAnimation { duration: Style.slow; easing.type: Easing.OutCubic } }
            readonly property real addX: Math.max(406, width - 290)
            Image {
                id: lcover
                x: 24; y: 22; width: 92; height: 92
                source: ui.library.length ? "image://thumb/" + ui.library[0].id + "?" + ui.thumbRev : ""
                sourceSize.width: 184; sourceSize.height: 184; smooth: true; cache: false
            }
            Text { x: 136; y: 24; text: "PLAYLIST"; color: fx.accent; font.pixelSize: 11; font.letterSpacing: 2; font.weight: Font.Bold }
            Text { x: 136; y: 40; text: ui.viewTitle !== "" ? ui.viewTitle : "Biblioteca"; color: "white"; font.pixelSize: 32; font.weight: Font.Black
                width: parent.width - 136 - 24; elide: Text.ElideRight }
            Text { x: 136; y: 82; text: ui.library.length + " canciones  ·  clic derecho: añadir a la cola"; color: Style.muted; font.pixelSize: 12 }
            Row { x: 136; y: 106; spacing: 10
                Rectangle { width: 130; height: 36; radius: 18; color: fx.accent
                    scale: pa.pressed ? 0.95 : 1; Behavior on scale { NumberAnimation { duration: 120 } }
                    Text { anchors.centerIn: parent; text: "▶  Reproducir"; color: "#000"; font.bold: true; font.pixelSize: 13 }
                    MouseArea { id: pa; anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                        onClicked: if (ui.library.length) ui.playFrom(ui.viewPid, ui.library[0].i) } }
                Rectangle { width: 130; height: 36; radius: 18; color: Style.surface; border.width: 1; border.color: ui.shuffle ? fx.accent : Style.line
                    scale: pb.pressed ? 0.95 : 1; Behavior on scale { NumberAnimation { duration: 120 } }
                    Text { anchors.centerIn: parent; text: "⇄  Aleatorio"; color: ui.shuffle ? fx.accent : Style.text2; font.pixelSize: 13 }
                    MouseArea { id: pb; anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                        onClicked: { if (!ui.shuffle) ui.toggleShuffle(); if (ui.library.length) ui.playFrom(ui.viewPid, ui.library[Math.floor(Math.random() * ui.library.length)].i) } } }
            }
            Field { id: flt; x: parent.width - 290; y: 28; width: 266; placeholder: "Filtrar…"; onTextChanged: ui.setFilter(text) }
            Field { id: addf; x: parent.addX; y: 74; width: Math.max(120, parent.width - parent.addX - 24)
                placeholder: "＋ Añadir enlace o búsqueda…"; onAccepted: function (t) { ui.addTrackLink(t); clear() } }
            TrackList { x: 12; y: 156; width: parent.width - 24; height: parent.height - 168; editable: true
                model: ui.library; pid: ui.viewPid; onActivated: function (r) { ui.playFrom(ui.viewPid, r) } }
        }

        // ---- Reproduciendo
        Item {
            id: nowPage
            width: parent.width; height: parent.height
            visible: opacity > 0.01; opacity: root.page === 1 ? 1 : 0
            y: root.page === 1 ? 0 : 18
            Behavior on opacity { NumberAnimation { duration: Style.mid } }
            Behavior on y { NumberAnimation { duration: Style.slow; easing.type: Easing.OutCubic } }
            Panel {
                id: hero
                x: 0; y: 0; width: root.wide ? parent.width * 0.46 : parent.width; height: parent.height
                tint: 1.6
                readonly property real cs: Math.max(120, Math.min(width * 0.50, height * 0.40))
                readonly property real cy: 40 + cs * 0.78
                Item {
                    id: stage
                    x: hero.width / 2; y: hero.cy; width: 0; height: 0
                    property real kk: fx.kick
                    scale: 1.0 + 0.035 * kk
                    // resplandor de color detrás de la portada
                    Rectangle {
                        anchors.centerIn: parent; width: hero.cs * 1.55; height: width; radius: width / 2
                        gradient: Gradient { GradientStop { position: 0.0; color: Style.tint(fx.accent, 0.0) } GradientStop { position: 1.0; color: Style.tint(fx.accent, 0.0) } }
                    }
                    Repeater {
                        model: 48
                        Item {
                            id: spoke
                            required property int index
                            readonly property real lv: fx.levels.length ? (fx.levels[index] || 0) : 0
                            rotation: index * 360 / 48
                            Rectangle {
                                x: -2; y: -(hero.cs * 0.58 + h)
                                readonly property real h: 4 + spoke.lv * hero.cs * 0.20
                                width: 4; height: h; radius: 2
                                color: root.mixc(fx.accent, fx.accent2, spoke.index / 48)
                                opacity: 0.35 + 0.65 * Math.min(1, spoke.lv * 1.4)
                            }
                        }
                    }
                    Image {
                        x: -hero.cs / 2; y: -hero.cs / 2; width: hero.cs; height: hero.cs
                        source: fx.cover >= 0 ? "image://cover/" + fx.cover : ""
                        fillMode: Image.PreserveAspectFit; smooth: true; cache: false
                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: ui.togglePause() }
                    }
                }
                Column {
                    x: 24; width: parent.width - 48
                    y: hero.cy + hero.cs * 0.80 + 8
                    spacing: 4
                    Text { width: parent.width; text: ui.nowTitle !== "" ? ui.nowTitle : "Nada sonando"; color: "white"; font.pixelSize: Math.max(22, Math.min(36, hero.cs / 7))
                        font.weight: Font.Bold; horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight }
                    Text { width: parent.width; text: ui.nowArtist; color: root.mixc(Qt.rgba(1, 1, 1, 0.55), fx.accent, 0.45); font.pixelSize: 17
                        horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight }
                }
                Transport { x: 28; width: parent.width - 56; y: parent.height - height - 22; large: true }
            }
            // letra: texto abierto sobre el cristal, sin caja
            Item {
                visible: root.wide
                x: hero.width + 28; y: 0; width: parent.width - hero.width - 28; height: parent.height
                Rectangle { anchors.fill: parent; radius: Style.radius; color: Qt.rgba(0, 0, 0, 0.55) }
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
                    readonly property real fontPx: Math.max(24, Math.min(44, width / 11))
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
                            scale: lr.cur ? 0.9 : 0.76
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
            Text { x: 24; y: 18; text: "Buscar en YouTube"; color: "white"; font.pixelSize: 24; font.weight: Font.Bold }
            Field { id: sq; x: 24; y: 62; width: parent.width - 48; placeholder: "Canción, artista o álbum…  (Enter para buscar)"; onAccepted: function (t) { ui.search(t) } }
            Text { x: 26; y: 110; text: ui.searchStatus; color: Style.muted; font.pixelSize: 12; width: parent.width - 52; elide: Text.ElideRight }
            TrackList { x: 12; y: 132; width: parent.width - 24; height: parent.height - 144
                model: ui.results; pid: "search_temp"; onActivated: function (r) { ui.playFrom("search_temp", r) } }
        }

        // ---- Playlists
        Panel {
            width: parent.width; height: parent.height
            visible: opacity > 0.01; opacity: root.page === 3 ? 1 : 0
            y: root.page === 3 ? 0 : 18
            Behavior on opacity { NumberAnimation { duration: Style.mid } }
            Behavior on y { NumberAnimation { duration: Style.slow; easing.type: Easing.OutCubic } }
            Text { x: 24; y: 18; text: "Playlists"; color: "white"; font.pixelSize: 24; font.weight: Font.Bold }
            Field { id: pf; x: 24; y: 62; width: parent.width - 48 - 120 - 96; placeholder: "Enlace de YouTube o Spotify, o ruta de un .csv"
                onAccepted: function (t) { ui.addPlaylist(t); clear() } }
            Rectangle { x: parent.width - 24 - 108 - 96; y: 62; width: 88; height: 40; radius: 20
                color: np.containsMouse ? Style.hover : Style.surface; border.width: 1; border.color: Style.line
                Text { anchors.centerIn: parent; text: "Nueva"; color: Style.text2; font.bold: true; font.pixelSize: 14 }
                MouseArea { id: np; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: ui.newPlaylist() } }
            Rectangle { x: parent.width - 24 - 108; y: 62; width: 108; height: 40; radius: 20; color: fx.accent
                Text { anchors.centerIn: parent; text: "Añadir"; color: "#000"; font.bold: true; font.pixelSize: 14 }
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: { ui.addPlaylist(pf.text); pf.clear() } } }
            Text { x: 26; y: 110; text: ui.status; color: Style.muted; font.pixelSize: 12; width: parent.width - 52; elide: Text.ElideRight }
            ListView {
                x: 12; y: 134; width: parent.width - 24; height: parent.height - 146
                clip: true; model: ui.playlists; boundsBehavior: Flickable.StopAtBounds
                delegate: Item {
                    required property var modelData
                    readonly property bool cur: ui.playingPid === modelData.pid
                    width: ListView.view.width; height: 62
                    Rectangle { anchors.fill: parent; anchors.margins: 3; radius: 14
                        color: cur ? Qt.rgba(fx.accent.r, fx.accent.g, fx.accent.b, 0.14) : (pm.containsMouse ? Qt.rgba(1, 1, 1, 0.06) : "transparent") }
                    Rectangle { visible: cur; x: 3; y: 16; width: 3; height: parent.height - 32; radius: 2; color: fx.accent }
                    Column { x: 22; anchors.verticalCenter: parent.verticalCenter; spacing: 3; width: parent.width - 44 - 44
                        Text { width: parent.width; text: modelData.title; elide: Text.ElideRight; font.pixelSize: 16; font.weight: Font.DemiBold; color: cur ? fx.accent : Style.text }
                        Text { text: (modelData.count > 0 ? modelData.count + " canciones" : "sin leer todavía")
                                    + (modelData.local ? "  ·  local" : (modelData.edited ? "  ·  editada" : "")); font.pixelSize: 12; color: Style.muted } }
                    MouseArea { id: pm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                        onClicked: { ui.openPlaylist(modelData.pid); root.page = 0 } }
                    Btn { kind: "text"; label: "✎"; width: 32; height: 32
                        anchors.right: parent.right; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter
                        onClicked: { root.renamePid = modelData.pid; renameField.text = modelData.title; renameField.focusInput() } }
                }
            }
        }

        // ---- Cola
        Panel {
            width: parent.width; height: parent.height
            visible: opacity > 0.01; opacity: root.page === 4 ? 1 : 0
            y: root.page === 4 ? 0 : 18
            Behavior on opacity { NumberAnimation { duration: Style.mid } }
            Behavior on y { NumberAnimation { duration: Style.slow; easing.type: Easing.OutCubic } }
            Text { x: 24; y: 18; text: "Cola"; color: "white"; font.pixelSize: 24; font.weight: Font.Bold }
            Text { x: 24; y: 52; text: ui.queue.length + " en cola  ·  suena antes que el resto de la lista"; color: Style.muted; font.pixelSize: 12 }
            Rectangle { x: parent.width - 24 - 100; y: 24; width: 100; height: 36; radius: 18; color: Style.surface; border.width: 1; border.color: Style.line
                Text { anchors.centerIn: parent; text: "Vaciar"; color: Style.text2; font.pixelSize: 13 }
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: ui.clearQueue() } }
            TrackList { x: 12; y: 84; width: parent.width - 24; height: parent.height - 96; isQueue: true
                model: ui.queue; onActivated: function (r) { ui.playQueue(r) } }
        }

        // ---- Historial
        Panel {
            width: parent.width; height: parent.height
            visible: opacity > 0.01; opacity: root.page === 5 ? 1 : 0
            y: root.page === 5 ? 0 : 18
            Behavior on opacity { NumberAnimation { duration: Style.mid } }
            Behavior on y { NumberAnimation { duration: Style.slow; easing.type: Easing.OutCubic } }
            Text { x: 24; y: 18; text: "Historial"; color: "white"; font.pixelSize: 24; font.weight: Font.Bold }
            Text { x: 24; y: 52; text: "Lo último que escuchaste"; color: Style.muted; font.pixelSize: 12 }
            Rectangle { x: parent.width - 24 - 100; y: 24; width: 100; height: 36; radius: 18; color: Style.surface; border.width: 1; border.color: Style.line
                Text { anchors.centerIn: parent; text: "Borrar"; color: Style.text2; font.pixelSize: 13 }
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: ui.clearHistory() } }
            TrackList { x: 12; y: 84; width: parent.width - 24; height: parent.height - 96; pid: "__hist"
                model: ui.history; onActivated: function (r) { ui.playHistory(r) } }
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

    Focus { id: fs; anchors.fill: parent }
    Flames { anchors.fill: parent; enabled: false }
}
