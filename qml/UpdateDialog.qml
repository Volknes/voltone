import QtQuick

// «Hay una versión nueva»: pregunta antes de hacer nada.
Item {
    id: d
    readonly property bool shown: ui.update.version !== undefined
    readonly property string st: ui.update.state || ""
    visible: opacity > 0.01
    opacity: shown ? 1 : 0
    Behavior on opacity { NumberAnimation { duration: 200 } }

    Rectangle { anchors.fill: parent; color: "#b0000000" }
    MouseArea { anchors.fill: parent; hoverEnabled: true; onWheel: function (w) { w.accepted = true } }

    Rectangle {
        anchors.centerIn: parent
        width: Math.min(440, parent.width - 40); height: body.height + 48
        radius: 20; color: "#111114"; border.width: 1; border.color: Qt.rgba(1, 1, 1, 0.12)
        scale: d.shown ? 1 : 0.95
        Behavior on scale { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
        Column {
            id: body
            x: 24; y: 24; width: parent.width - 48; spacing: 14
            Text { width: parent.width; wrapMode: Text.WordWrap; color: "white"; font.pixelSize: 20; font.weight: Font.Bold
                text: d.st === "downloading" ? "Actualizando…" : d.st === "error" ? "No se pudo actualizar" : "Hay una versión nueva" }
            Text { width: parent.width; wrapMode: Text.WordWrap; color: Style.muted; font.pixelSize: 14
                text: d.st === "downloading" ? "Al terminar, la app se cierra y se vuelve a abrir sola."
                    : d.st === "error" ? (ui.update.error || "")
                    : "VOLTONE " + ui.update.version + " ya está disponible (tenés la " + ui.update.current + ")."
                      + (ui.update.canInstall ? " ¿Querés actualizar ahora?" : " ¿Querés abrir la página de descarga?") }
            Rectangle {
                visible: d.st === "downloading"
                width: parent.width; height: 6; radius: 3; color: Qt.rgba(1, 1, 1, 0.12)
                Rectangle { height: 6; radius: 3; color: fx.accent; width: parent.width * (ui.update.progress || 0) / 100 }
            }
            Row {
                visible: d.st !== "downloading"
                anchors.right: parent.right; spacing: 10
                Pill { text: d.st === "error" ? "Cerrar" : "Ahora no"; onClicked: ui.updateDismiss() }
                Pill { visible: d.st === "ask"; solid: true; text: ui.update.canInstall ? "Actualizar" : "Abrir descarga"; onClicked: ui.updateAccept() }
            }
        }
    }
}
