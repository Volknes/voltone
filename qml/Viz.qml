import QtQuick

// Visualizador de barras centradas (puntos cuando hay silencio), igual que el del modo clásico.
Item {
    id: v
    property int bars: Math.max(12, Math.floor(width / 9))
    Row {
        anchors.centerIn: parent; spacing: 3
        Repeater {
            model: v.bars
            Rectangle {
                required property int index
                readonly property real lv: fx.levels.length ? (fx.levels[Math.floor(index * fx.levels.length / v.bars)] || 0) : 0
                anchors.verticalCenter: parent.verticalCenter
                width: Math.max(2, (v.width - (v.bars - 1) * 3) / v.bars); height: 3 + lv * (v.height - 3); radius: width / 2
                color: Style.mix(fx.accent, fx.accent2, index / v.bars)
                opacity: 0.35 + 0.65 * Math.min(1, lv * 1.6)
            }
        }
    }
}
