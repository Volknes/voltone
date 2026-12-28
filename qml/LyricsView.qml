import QtQuick

// Letra sincronizada estilo karaoke. La usan «Reproduciendo» y la pantalla completa.
ListView {
    id: view
    property real fontPx: 32
    property real fadeH: 110
    signal picked(int line)

    function mixc(a, b, t) { return Qt.rgba(a.r + (b.r - a.r) * t, a.g + (b.g - a.g) * t, a.b + (b.b - a.b) * t, a.a + (b.a - a.a) * t) }

    clip: true
    interactive: false
    model: fx.lines
    currentIndex: Math.max(0, fx.lineIdx)
    highlightRangeMode: ListView.StrictlyEnforceRange
    preferredHighlightBegin: height * 0.42 - 40
    preferredHighlightEnd: height * 0.42 + 40
    highlightMoveDuration: 650
    highlightMoveVelocity: -1

    delegate: Item {
        id: row
        required property int index
        required property string modelData
        readonly property bool cur: index === view.currentIndex && fx.lineIdx >= 0
        readonly property bool past: index < view.currentIndex
        readonly property bool pause: modelData === "♪"
        readonly property int d: Math.abs(index - view.currentIndex)
        readonly property var words: modelData.split(" ")
        readonly property real yy: y - view.contentY
        readonly property real edge: Math.max(0, Math.min(1, Math.min(yy + height, view.height - yy) / view.fadeH))
        // avance de la línea, suavizado
        property real f: cur ? fx.lineFrac : past ? 1 : 0
        Behavior on f { NumberAnimation { duration: 110 } }

        width: view.width
        height: (pause ? view.fontPx * 1.2 : flow.implicitHeight * 0.9) + view.fontPx * 0.7
        opacity: (cur ? 1.0 : Math.max(0.10, (past ? 0.34 : 0.55) - d * 0.11)) * edge
        Behavior on opacity { NumberAnimation { duration: 380; easing.type: Easing.OutCubic } }

        // marca de la línea actual
        Rectangle {
            x: 0; width: 4; radius: 2; color: fx.accent
            anchors.verticalCenter: parent.verticalCenter
            height: row.cur ? parent.height - view.fontPx * 0.8 : 0
            Behavior on height { NumberAnimation { duration: 320; easing.type: Easing.OutCubic } }
        }

        // pausa instrumental: tres puntos que se van llenando
        Row {
            visible: row.pause
            x: 20; spacing: view.fontPx * 0.35
            anchors.verticalCenter: parent.verticalCenter
            Repeater {
                model: 3
                Rectangle {
                    required property int index
                    readonly property real p: row.cur ? Math.max(0, Math.min(1, row.f * 3 - index)) : 0
                    width: view.fontPx * 0.32; height: width; radius: width / 2
                    color: view.mixc(Qt.rgba(1, 1, 1, 0.3), fx.accent, p)
                    scale: 1.0 + 0.35 * p + (row.cur ? 0.2 * fx.kick : 0)
                }
            }
        }

        Flow {
            id: flow
            visible: !row.pause
            x: 20; y: view.fontPx * 0.35
            width: (row.width - 24) / 0.96
            transformOrigin: Item.Left
            scale: row.cur ? 0.96 + 0.015 * fx.kick : 0.78
            Behavior on scale { NumberAnimation { duration: 420; easing.type: Easing.OutBack; easing.overshoot: 1.1 } }
            Repeater {
                model: row.words
                Item {
                    id: word
                    required property int index
                    required property string modelData
                    // las palabras largas tardan más que las cortas
                    readonly property real start: row.words.slice(0, index).join(" ").length + (index ? 1 : 0)
                    readonly property real wp: Math.max(0, Math.min(1, (row.f * row.modelData.length - start) / Math.max(1, modelData.length)))
                    readonly property bool singing: row.cur && wp > 0 && wp < 1
                    width: base.implicitWidth; height: base.implicitHeight
                    Item {
                        width: parent.width; height: parent.height
                        y: word.singing ? -view.fontPx * 0.07 : 0
                        Behavior on y { NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }
                        Text {
                            id: base
                            text: word.modelData + " "; font.pixelSize: view.fontPx; font.weight: Font.Bold
                            color: Qt.rgba(1, 1, 1, 0.38)
                        }
                        Item {          // la parte ya cantada, rellenando de izquierda a derecha
                            width: base.implicitWidth * word.wp; height: parent.height; clip: true
                            Text {
                                text: base.text; font: base.font
                                color: view.mixc(Qt.rgba(1, 1, 1, 1), fx.accent, word.singing ? 0.6 : 0.15)
                                Behavior on color { ColorAnimation { duration: 250 } }
                            }
                        }
                    }
                }
            }
        }
        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: view.picked(row.index) }
    }
}
