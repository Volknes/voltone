import QtQuick

// Pantalla vacía: ícono, qué pasa y qué hacer.
Column {
    id: es
    property string icon: "library"
    property string title: ""
    property string hint: ""
    property string action: ""
    signal triggered()
    spacing: 12
    Rectangle {
        anchors.horizontalCenter: parent.horizontalCenter
        width: 72; height: 72; radius: 36; color: Qt.rgba(fx.accent.r, fx.accent.g, fx.accent.b, 0.14)
        Icon { anchors.centerIn: parent; name: es.icon; color: fx.accent; scale: 1.6 }
    }
    Text { width: es.width; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; text: es.title; color: Style.text; font.pixelSize: 18; font.weight: Font.Bold }
    Text { width: es.width; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; text: es.hint; color: Style.muted; font.pixelSize: 13; visible: text !== "" }
    Pill { anchors.horizontalCenter: parent.horizontalCenter; visible: es.action !== ""; text: es.action; solid: true; onClicked: es.triggered() }
}
