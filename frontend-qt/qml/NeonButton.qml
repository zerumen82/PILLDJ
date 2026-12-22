pragma ComponentBehavior: Bound
import PillDJ
import QtQuick
import QtQuick.Controls

AbstractButton {
    id: control
    required property var theme
    required property color accent
    property bool lit: false
    property bool round: false
    property bool pressHighlight: true
    readonly property bool illuminated: lit || (down && pressHighlight)
    implicitWidth: Math.max(50, label.implicitWidth + 18)
    implicitHeight: Backend.settings.appearance.metrics.toolbar_control_height
    opacity: enabled ? 1 : 0.4
    background: Rectangle {
        radius: control.round ? width / 2 :
                                Backend.settings.appearance.hardware.key_radius
        border.width: control.illuminated ? 2 : 1
        border.color: control.illuminated ? control.accent : control.theme.metal_light
        gradient: Gradient {
            GradientStop {
                position: 0
                color: control.illuminated ? control.accent : control.theme.metal_mid
            }
            GradientStop {
                position: 0.24
                color: control.illuminated ? Qt.darker(control.accent, 2.2) :
                                             control.theme.panel
            }
            GradientStop {
                position: 1
                color: control.theme.background
            }
        }
        Rectangle {
            anchors.fill: parent
            anchors.margins: 3
            radius: parent.radius
            color: "transparent"
            border.color: control.lit ? control.accent : control.theme.line
        }
    }
    contentItem: Text {
        id: label
        text: control.text
        color: control.illuminated ? control.accent : control.theme.text
        font.family: Backend.settings.appearance.hardware.font_family
        font.pixelSize: Backend.settings.appearance.metrics.font_size
        font.bold: true
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }
    ToolTip.visible: hovered && ToolTip.text.length > 0
}
