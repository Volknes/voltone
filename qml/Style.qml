pragma Singleton
import QtQuick

// Sistema visual único: cambia aquí y cambia en toda la app.
QtObject {
    readonly property color bg: "#000000"
    readonly property color surface: "#0a0a0c"
    readonly property color hover: "#1e1e22"
    readonly property color line: "#3a3a3e"
    readonly property color shadow: "#2e2e32"
    readonly property color text: "#f2f2f4"
    readonly property color text2: "#e6e6ea"
    readonly property color muted: "#8a8a92"
    readonly property color dim: "#6e6e76"
    readonly property real radius: 18
    readonly property real radiusS: 12
    readonly property int fast: 140
    readonly property int mid: 260
    readonly property int slow: 420
    readonly property real glassAlpha: 0.74
    function tint(c, a) { return Qt.rgba(c.r, c.g, c.b, a) }
    function mix(a, b, t) { return Qt.rgba(a.r + (b.r - a.r) * t, a.g + (b.g - a.g) * t, a.b + (b.b - a.b) * t, a.a + (b.a - a.a) * t) }
    // borde gris teñido de acento
    function edge(acc) { return mix(line, acc, 0.28) }
}
