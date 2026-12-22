pragma ComponentBehavior: Bound
import PillDJ
import QtQuick
import QtQuick.Controls

Item {
    id: encoder
    required property var theme
    required property color accent
    required property string deckName
    required property string trackId
    required property int generation
    property real beats: 4
    property bool loopActive: false
    property bool available: true
    property real uiScale: 1.0

    readonly property real size: (Backend.settings.appearance.metrics.knob_radius * 2.0
                                  * uiScale) + 8
    implicitWidth: size
    implicitHeight: size + label.implicitHeight + readout.implicitHeight + 8

    signal toggled()
    signal stepped(int delta)

    Text {
        id: label
        anchors.top: parent.top
        anchors.horizontalCenter: parent.horizontalCenter
        text: "AUTOLOOP"
        color: encoder.loopActive ? encoder.accent : encoder.theme.text
        font.family: Backend.settings.appearance.hardware.font_family
        font.pixelSize: Backend.settings.appearance.metrics.font_size
        font.bold: true
    }

    Rectangle {
        id: body
        anchors.top: label.bottom
        anchors.topMargin: 4
        anchors.horizontalCenter: parent.horizontalCenter
        width: encoder.size
        height: encoder.size
        radius: width / 2
        opacity: encoder.available ? 1 : 0.45
        color: encoder.theme.metal_mid
        border.width: encoder.loopActive ? 2 : 1
        border.color: encoder.loopActive ? encoder.accent : encoder.theme.metal_light

        Rectangle {
            anchors.fill: parent
            anchors.margins: -6
            radius: width / 2
            color: "transparent"
            border.width: encoder.loopActive ? 2 : 0
            border.color: Qt.rgba(encoder.accent.r, encoder.accent.g, encoder.accent.b, 0.35)
            visible: encoder.loopActive
        }
        Rectangle {
            anchors.fill: parent
            anchors.margins: -12
            radius: width / 2
            color: "transparent"
            border.width: encoder.loopActive ? 1 : 0
            border.color: Qt.rgba(encoder.accent.r, encoder.accent.g, encoder.accent.b, 0.18)
            visible: encoder.loopActive
        }

        gradient: Gradient {
            GradientStop { position: 0.0; color: encoder.theme.metal_light }
            GradientStop { position: 0.45; color: encoder.theme.panel }
            GradientStop { position: 1.0; color: encoder.theme.background }
        }

        Rectangle {
            anchors.centerIn: parent
            width: parent.width * 0.72
            height: width
            radius: width / 2
            color: encoder.theme.background
            border.width: 1
            border.color: encoder.loopActive ? Qt.lighter(encoder.accent, 1.2) : encoder.theme.line
            Rectangle {
                anchors.fill: parent
                anchors.margins: 2
                radius: width / 2
                color: "transparent"
                border.width: encoder.loopActive ? 1 : 0
                border.color: Qt.rgba(encoder.accent.r, encoder.accent.g, encoder.accent.b, 0.35)
            }
        }

        Repeater {
            model: 12
            Rectangle {
                required property int index
                width: 2
                height: 6
                radius: 1
                color: encoder.loopActive ? encoder.accent : encoder.theme.metal_light
                x: body.width / 2 - width / 2
                y: 4
                transform: Rotation {
                    origin.x: 1
                    origin.y: body.height / 2 - 4
                    angle: index * 30
                }
            }
        }

        Rectangle {
            id: pointer
            width: 3
            height: body.height * 0.24
            radius: 1
            color: encoder.loopActive ? encoder.accent : encoder.theme.text
            x: body.width / 2 - width / 2
            y: body.height / 2 - height - 4
            transform: Rotation {
                origin.x: pointer.width / 2
                origin.y: pointer.height + 4
                angle: (encoder.dragAngle + encoder.stepAngle)
            }
        }

        Rectangle {
            anchors.centerIn: parent
            width: parent.width * 0.18
            height: width
            radius: width / 2
            color: encoder.loopActive ? encoder.accent : encoder.theme.metal_light
            border.color: encoder.theme.background
            border.width: 1
        }

        MouseArea {
            id: mouse
            anchors.fill: parent
            enabled: encoder.available && Backend.connected
            hoverEnabled: true
            property real lastY: 0
            property real accum: 0
            property bool dragged: false
            onPressed: function(mouseEvent) {
                lastY = mouseEvent.y
                accum = 0
                dragged = false
            }
            onPositionChanged: function(mouseEvent) {
                if (!pressed) return
                var dy = lastY - mouseEvent.y
                lastY = mouseEvent.y
                accum += dy
                var threshold = 10
                while (accum >= threshold) {
                    accum -= threshold
                    dragged = true
                    encoder.stepped(1)
                }
                while (accum <= -threshold) {
                    accum += threshold
                    dragged = true
                    encoder.stepped(-1)
                }
            }
            onReleased: function() {
                if (!dragged) encoder.toggled()
            }
            onCanceled: {
                accum = 0
                dragged = false
            }
            onWheel: function(wheel) {
                var delta = wheel.angleDelta.y > 0 ? 1 : (wheel.angleDelta.y < 0 ? -1 : 0)
                if (delta !== 0) encoder.stepped(delta)
            }
        }
    }

    property real dragAngle: 0
    property real stepAngle: {
        var sizes = [0.03125, 0.0625, 0.125, 0.25, 0.5, 1, 2, 4, 8, 16, 32]
        var idx = sizes.indexOf(encoder.beats)
        if (idx < 0) {
            var best = 0
            var bestDist = Math.abs(sizes[0] - encoder.beats)
            for (var i = 1; i < sizes.length; i++) {
                var d = Math.abs(sizes[i] - encoder.beats)
                if (d < bestDist) { bestDist = d; best = i }
            }
            idx = best
        }
        return -135 + (idx * 270 / (sizes.length - 1))
    }

    Text {
        id: readout
        anchors.top: body.bottom
        anchors.topMargin: 4
        anchors.horizontalCenter: parent.horizontalCenter
        text: encoder.beats + " BEATS"
        color: encoder.loopActive ? encoder.accent : encoder.theme.text
        font.family: Backend.settings.appearance.hardware.font_family
        font.pixelSize: Math.max(10, Backend.settings.appearance.metrics.font_size - 1)
        font.bold: true
    }

    ToolTip.visible: mouse.containsMouse
    ToolTip.text: "AUTOLOOP · " + encoder.beats + " beats · girar/rueda: mitad/doble · clic: activar/salir"
}
