import QtQuick

// Lista de canciones con miniatura. Clic: reproducir; clic derecho: añadir a la cola (o quitar, en la cola).
Item {
    id: tl
    property var model: []
    property string pid: ""
    property bool isQueue: false
    property string emptyText: ""
    property string emptyTitle: "Nada por aquí todavía"
    property string emptyIcon: "library"
    property string emptyAction: ""
    signal emptyClicked()
    property bool editable: false
    property bool selectable: false
    property int selRow: -1
    onModelChanged: selRow = -1
    signal activated(int row)
    ListView {
        id: lv
        anchors.fill: parent
        clip: true
        model: tl.model
        boundsBehavior: Flickable.StopAtBounds
        populate: Transition { ParallelAnimation {
            NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 320 }
            NumberAnimation { property: "x"; from: 28; to: 0; duration: 380; easing.type: Easing.OutCubic } } }
        add: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 240 } }
        cacheBuffer: 400
        delegate: Item {
            id: row
            required property var modelData
            required property int index
            readonly property bool cur: !tl.isQueue && ui.playingPid === tl.pid && ui.playingRow === modelData.i
            width: lv.width; height: 66
            Rectangle {
                anchors.fill: parent; anchors.margins: 3; radius: 12
                color: row.cur ? Qt.rgba(fx.accent.r, fx.accent.g, fx.accent.b, 0.16) : (tl.selectable && tl.selRow === row.modelData.i ? Qt.rgba(fx.accent.r, fx.accent.g, fx.accent.b, 0.30) : (ma.containsMouse ? Qt.rgba(1, 1, 1, 0.06) : "transparent"))
                Behavior on color { ColorAnimation { duration: 140 } }
            }
            Rectangle { visible: row.cur; x: 3; y: 14; width: 3; height: parent.height - 28; radius: 2; color: fx.accent }
            Image {
                id: th; x: 14; y: 7; width: 52; height: 52
                source: "image://thumb/" + row.modelData.id + "?" + ui.thumbRev
                sourceSize.width: 104; sourceSize.height: 104; cache: false; smooth: true
                Component.onCompleted: ui.needThumb(row.modelData.id)
            }
            // barritas animadas sobre la canción que suena
            Rectangle {
                visible: row.cur; anchors.fill: th; radius: 9; color: "#99000000"
                Row {
                    anchors.horizontalCenter: parent.horizontalCenter; anchors.bottom: parent.bottom; anchors.bottomMargin: 14; spacing: 3
                    Repeater {
                        model: [3, 12, 24]
                        Rectangle {
                            required property int modelData
                            readonly property real lv: row.cur && fx.playing && fx.levels.length ? (fx.levels[modelData] || 0) : 0
                            anchors.bottom: parent.bottom; width: 5; radius: 2.5; color: fx.accent
                            height: 5 + 19 * Math.min(1, lv)
                            Behavior on height { NumberAnimation { duration: 90 } }
                        }
                    }
                }
            }
            Column {
                x: 80; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 80 - (tl.editable ? 108 : 90); spacing: 2
                Text { width: parent.width; text: row.modelData.title; elide: Text.ElideRight; font.pixelSize: 15; font.weight: Font.DemiBold
                    color: row.cur ? fx.accent : Style.text }
                Text { width: parent.width; text: row.modelData.artist; elide: Text.ElideRight; font.pixelSize: 12; color: Style.muted }
            }
            Text { id: heart; anchors.right: parent.right; anchors.rightMargin: (tl.editable ? 102 : (tl.isQueue ? 52 : 18)) + 52; anchors.verticalCenter: parent.verticalCenter
                readonly property bool fav: ui.favMap[row.modelData.id] === true
                visible: fav || ma.containsMouse
                text: fav ? "♥" : "♡"; font.pixelSize: 17; color: fav ? fx.accent : Style.dim
                MouseArea { anchors.fill: parent; anchors.margins: -8; cursorShape: Qt.PointingHandCursor; onClicked: ui.toggleFav(row.modelData.id) } }
            Text { anchors.right: parent.right; anchors.rightMargin: tl.editable ? 102 : (tl.isQueue ? 52 : 18); anchors.verticalCenter: parent.verticalCenter
                text: row.modelData.dur; color: Style.dim; font.pixelSize: 12 }
            Btn {
                visible: tl.editable; kind: "text"; label: "↑"; width: 28; height: 30
                anchors.right: parent.right; anchors.rightMargin: 70; anchors.verticalCenter: parent.verticalCenter
                onClicked: ui.moveLibraryRow(row.modelData.i, -1)
            }
            Btn {
                visible: tl.editable; kind: "text"; label: "↓"; width: 28; height: 30
                anchors.right: parent.right; anchors.rightMargin: 40; anchors.verticalCenter: parent.verticalCenter
                onClicked: ui.moveLibraryRow(row.modelData.i, 1)
            }
            Btn {
                visible: tl.isQueue || tl.editable; kind: "text"; label: "✕"; width: 30; height: 30
                anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter
                onClicked: {
                    if (tl.isQueue)
                        ui.removeQueue(row.index)
                    else
                        ui.removeLibraryRow(row.modelData.i)
                }
            }
            Timer { interval: 500; running: ma.containsMouse && !tl.isQueue; onTriggered: ui.hoverResolve(row.modelData.id) }
            MouseArea {
                id: ma; anchors.fill: parent; anchors.rightMargin: tl.editable ? 100 : (tl.isQueue ? 50 : 0)
                hoverEnabled: true; acceptedButtons: Qt.LeftButton | Qt.RightButton; cursorShape: Qt.PointingHandCursor
                onClicked: function (m) {
                    if (m.button === Qt.RightButton) { if (!tl.isQueue) ui.enqueue(tl.pid, row.modelData.i) }
                    else if (tl.selectable) tl.selRow = row.modelData.i
                    else tl.activated(row.modelData.i)
                }
                onDoubleClicked: function (m) { if (tl.selectable && m.button === Qt.LeftButton) tl.activated(row.modelData.i) }
            }
        }
    }
    EmptyState {
        visible: lv.count === 0; anchors.centerIn: parent; width: Math.min(440, parent.width - 24)
        icon: tl.emptyIcon; title: tl.emptyTitle; hint: tl.emptyText; action: tl.emptyAction
        onTriggered: tl.emptyClicked()
    }
}
