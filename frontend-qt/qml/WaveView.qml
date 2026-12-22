pragma ComponentBehavior: Bound
import QtQuick
import PillDJ

Rectangle {
    id: wave
    required property string deckName
    required property var deckState
    required property color accent
    required property var theme
    color: theme.screen
    border.color: theme.line
    WaveItem {
        anchors.fill: parent
        anchors.margins: 3
        samples: Backend.waves[wave.deckName] || []
        color: wave.accent
    }
    Rectangle {
        visible: wave.deckState.position_seconds !== null
                 && wave.deckState.duration_seconds > 0
        x: Math.max(0, Math.min(parent.width - width, parent.width * (wave.deckState.position_seconds
                                                                      || 0) / Math.max(1,
                                                                                       wave.deckState.duration_seconds
                                                                                       || 0)))
        width: 2
        height: parent.height
        color: wave.theme.text
    }
    Text {
        anchors.left: parent.left
        anchors.top: parent.top
        text: wave.deckName
        color: wave.accent
        font.bold: true
    }
    MouseArea {
        anchors.fill: parent
        enabled: Backend.connected && Boolean(wave.deckState.track_id)
        onClicked: mouse => Backend.transport(wave.deckName, "seek", Math.max(0, Math.min(
                                                                                  wave.deckState.duration_seconds,
                                                                                  mouse.x / width
                                                                                  * wave.deckState.duration_seconds)))
    }
}
