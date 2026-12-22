pragma ComponentBehavior: Bound
import PillDJ
import QtQuick

Rectangle {
    id: panel
    required property var theme
    required property var hardware
    color: theme.panel
    radius: hardware.panel_radius
    border.color: theme.line
    Image {
        anchors.fill: parent
        anchors.margins: 1
        source: Backend.asset("themes/assets/" + panel.hardware.metal_texture)
        fillMode: Image.Tile
        opacity: 1 - panel.hardware.chassis_shade_alpha / 255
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
