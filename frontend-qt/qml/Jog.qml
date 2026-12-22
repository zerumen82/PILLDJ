pragma ComponentBehavior: Bound
import PillDJ
import QtQuick
import QtQuick.Shapes

Item {
    id: jog
    required property string deckName
    required property var deckState
    required property color accent
    required property var theme
    readonly property var hardware: Backend.settings.appearance.hardware
    readonly property real platterAngle: (deckState.position_seconds || 0)
                                         * Backend.settings.transport.vinyl_rpm * 6
    property real lastAngle: 0
    property bool touching: false
    Rectangle {
        anchors.fill: parent
        anchors.margins: 3
        radius: width / 2
        color: jog.theme.metal_dark
        border.width: 3
        border.color: jog.accent
        Rectangle {
            anchors.fill: parent
            anchors.margins: 6
            radius: width / 2
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop {
                    position: 0
                    color: jog.theme.metal_light
                }
                GradientStop {
                    position: 0.45
                    color: jog.theme.metal_dark
                }
                GradientStop {
                    position: 1
                    color: jog.theme.metal_light
                }
            }
        }
        Repeater {
            model: jog.hardware.platter_dimples
            Rectangle {
                required property int index
                readonly property real theta: 2 * Math.PI * index
                                              / jog.hardware.platter_dimples
                width: parent.width / jog.hardware.platter_dimples
                height: width * 1.4
                radius: width / 2
                color: jog.theme.background
                x: parent.width / 2 + Math.sin(theta) * parent.width * 0.45 - width / 2
                y: parent.height / 2 + Math.cos(theta) * parent.height * 0.45 - height
                   / 2
                rotation: -index * 360 / jog.hardware.platter_dimples
            }
        }
        Rectangle {
            anchors.fill: parent
            anchors.margins: parent.width * 0.11
            radius: width / 2
            color: jog.theme.metal_dark
            border.color: jog.theme.line
            Shape {
                id: metalFace
                anchors.fill: parent
                ShapePath {
                    strokeWidth: 1
                    strokeColor: jog.theme.line
                    fillGradient: ConicalGradient {
                        centerX: metalFace.width / 2
                        centerY: metalFace.height / 2
                        GradientStop {
                            position: 0
                            color: jog.theme.platter_dark
                        }
                        GradientStop {
                            position: 0.13
                            color: jog.theme.platter_highlight
                        }
                        GradientStop {
                            position: 0.26
                            color: jog.theme.platter_dark
                        }
                        GradientStop {
                            position: 0.5
                            color: jog.theme.metal_mid
                        }
                        GradientStop {
                            position: 0.64
                            color: jog.theme.platter_dark
                        }
                        GradientStop {
                            position: 0.8
                            color: jog.theme.platter_highlight
                        }
                        GradientStop {
                            position: 1
                            color: jog.theme.platter_dark
                        }
                    }
                    PathAngleArc {
                        centerX: metalFace.width / 2
                        centerY: metalFace.height / 2
                        radiusX: metalFace.width / 2
                        radiusY: metalFace.height / 2
                        startAngle: 0
                        sweepAngle: 360
                    }
                }
            }
        }
        Item {
            anchors.fill: parent
            rotation: jog.platterAngle
            Rectangle {
                x: parent.width * 0.08
                y: parent.height / 2
                width: parent.width * 0.06
                height: 3
                color: jog.accent
            }
        }
        Rectangle {
            anchors.centerIn: parent
            width: parent.width / 3
            height: width
            radius: width / 2
            color: jog.theme.screen
            border.color: jog.theme.line
            Column {
                anchors.centerIn: parent
                Text {
                    text: jog.deckState.bpm > 0 ? jog.deckState.bpm.toFixed(1) : "—"
                    color: jog.theme.text
                    font.bold: true
                    font.pixelSize: parent.parent.width / 5
                    anchors.horizontalCenter: parent.horizontalCenter
                }
                Text {
                    text: "DECK " + jog.deckName
                    color: jog.accent
                    anchors.horizontalCenter: parent.horizontalCenter
                    font.pixelSize: Backend.settings.appearance.metrics.font_size
                }
            }
        }
    }
    MouseArea {
        anchors.fill: parent
        enabled: Backend.connected && Boolean(jog.deckState.track_id)
        function angle(x, y) {
            return Math.atan2(y - height / 2, x - width / 2);
        }
        onPressed: mouse => {
            const dx = mouse.x - width / 2, dy = mouse.y - height / 2;
            const radial = Math.sqrt(dx * dx + dy * dy) / (Math.min(width, height) / 2);
            if (radial < Backend.settings.transport.center_deadzone_ratio || radial
                    > 1) {
                mouse.accepted = false;
                return;
            }
            jog.lastAngle = angle(mouse.x, mouse.y);
            jog.touching = true;
            Backend.jog(jog.deckName, "begin", 0, radial
                        <= Backend.settings.transport.touch_radius_ratio);
        }
        onPositionChanged: mouse => {
            if (!jog.touching)
                return;
            const next = angle(mouse.x, mouse.y);
            let delta = next - jog.lastAngle;
            if (delta > Math.PI)
                delta -= 2 * Math.PI;
            if (delta < -Math.PI)
                delta += 2 * Math.PI;
            jog.lastAngle = next;
            Backend.jog(jog.deckName, "move", delta / (2 * Math.PI), true);
        }
        onReleased: {
            jog.touching = false;
            Backend.jog(jog.deckName, "release", 0, true);
        }
        onCanceled: {
            jog.touching = false;
            Backend.jog(jog.deckName, "release", 0, true);
        }
    }
}
