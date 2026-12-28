import QtQuick

// Avisos breves dentro de la app (arriba a la derecha).
Item {
    id: t
    anchors.fill: parent
    z: 250
    ListModel { id: lm }
    Connections {
        target: ui
        function onToastShow(text) {
            if (lm.count && lm.get(lm.count - 1).msg === text) return
            lm.append({ msg: text })
            if (lm.count > 4) lm.remove(0)
        }
    }
    Column {
        anchors.right: parent.right; anchors.rightMargin: 20; y: 18; spacing: 10
        Repeater {
            model: lm
            Rectangle {
                id: card
                required property string msg
                required property int index
                width: Math.min(380, lbl.implicitWidth + 44); height: lbl.implicitHeight + 26
                radius: 16; color: Qt.rgba(0.10, 0.10, 0.12, 0.96); border.width: 1; border.color: Style.line
                opacity: 0; x: 40
                Component.onCompleted: { opacity = 1; x = 0; life.start() }
                Behavior on opacity { NumberAnimation { duration: 220 } }
                Behavior on x { NumberAnimation { duration: 260; easing.type: Easing.OutCubic } }
                Rectangle { x: 0; y: 10; width: 3; height: parent.height - 20; radius: 2; color: fx.accent }
                Text { id: lbl; x: 22; width: card.width - 40; anchors.verticalCenter: parent.verticalCenter
                    text: card.msg; color: "white"; font.pixelSize: 13; wrapMode: Text.WordWrap; maximumLineCount: 3; elide: Text.ElideRight }
                Timer { id: life; interval: 3200; onTriggered: { card.opacity = 0; rm.start() } }
                Timer { id: rm; interval: 260; onTriggered: { for (var i = 0; i < lm.count; i++) if (lm.get(i).msg === card.msg) { lm.remove(i); break } } }
                MouseArea { anchors.fill: parent; onClicked: { life.stop(); card.opacity = 0; rm.start() } }
            }
        }
    }
}
