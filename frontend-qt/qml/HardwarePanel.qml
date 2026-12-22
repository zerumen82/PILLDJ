pragma ComponentBehavior: Bound
import PillDJ
import QtQuick

Rectangle {
    id: panel
    required property var theme
    required property var hardware
    color: theme.panel
    radius: hardware.panel_radius
    border.color: Qt.rgba(theme.accent_a.r, theme.accent_a.g, theme.accent_a.b, 0.35)
    border.width: 1
    Rectangle {
        anchors.fill: parent
        anchors.margins: 1
        radius: panel.radius - 1
        color: "transparent"
        border.color: Qt.rgba(theme.accent_b.r, theme.accent_b.g, theme.accent_b.b, 0.12)
    }
    Image {
        anchors.fill: parent
        anchors.margins: 1
        source: Backend.asset("themes/assets/" + panel.hardware.metal_texture)
        fillMode: Image.Tile
        opacity: Math.min(0.65, 1 - panel.hardware.chassis_shade_alpha / 255 + 0.08)
    }
    Repeater {
        model: 4
        Rectangle {
            required property int index
            width: panel.hardware.screw_radius * 2
            height: width
            radius: width / 2
            color: panel.theme.metal_dark
            border.color: panel.theme.line
            x: (index % 2 === 0) ? panel.hardware.screw_margin : panel.width - width
                                   - panel.hardware.screw_margin
            y: (index < 2) ? panel.hardware.screw_margin : panel.height - height
                             - panel.hardware.screw_margin
            Rectangle {
                anchors.centerIn: parent
                width: parent.width * 0.6
                height: 1
                rotation: -35
                color: panel.theme.metal_mid
            }
        }
    }
}
