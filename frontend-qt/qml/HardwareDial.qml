pragma ComponentBehavior: Bound
import PillDJ
import QtQuick
import QtQuick.Controls

Item {
    id: knob
    required property var theme
    required property color accent
    required property string label
    property real value: 0.5
    property real from: 0
    property real to: 1
    property bool available: true
    signal edited(real position)
    implicitWidth: Backend.settings.appearance.metrics.knob_radius * 3
    implicitHeight: implicitWidth + Backend.settings.appearance.metrics.font_size
    Text {
        anchors.top: parent.top
        anchors.horizontalCenter: parent.horizontalCenter
        text: knob.label
        color: knob.accent
        font.bold: true
        font.pixelSize: Backend.settings.appearance.metrics.font_size
    }
    Dial {
        id: dial
        objectName: knob.objectName + "Dial"
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        width: Math.min(parent.width, parent.height
                        - Backend.settings.appearance.metrics.font_size)
        height: width
        enabled: knob.available && Backend.connected
        from: knob.from
        to: knob.to
        value: knob.value
        onMoved: knob.edited(value)
        background: Rectangle {
            anchors.fill: parent
            anchors.margins: 4
            radius: width / 2
            color: knob.theme.metal_mid
            border.color: knob.accent
            border.width: 2
            Rectangle {
                anchors.fill: parent
                anchors.margins: 4
                radius: width / 2
                color: knob.theme.panel
                border.color: knob.theme.metal_light
            }
        }
        handle: Rectangle {
            x: dial.width / 2 - width / 2
            y: dial.height / 2 - height / 2
            width: 2
            height: dial.height * 0.25
            color: knob.theme.text
            transform: [
                Translate {
                    y: -dial.height * 0.25
                },
                Rotation {
                    angle: dial.angle
                    origin.x: 1
                    origin.y: dial.height * 0.375
                }
            ]
        }
    }
}
