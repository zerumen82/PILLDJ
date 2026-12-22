pragma ComponentBehavior: Bound
import PillDJ
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs

HardwarePanel {
    id: deck
    required property string deckName
    required property color accent
    required property real uiScale
    readonly property var info: (Backend.state.decks || {})[deckName] || {}
    readonly property var perf: info.performance || {}
    readonly property var rendered: info.rendered_performance || {}
    readonly property var metrics: Backend.settings.appearance.metrics
    property bool shifting: false
    function formatTime(seconds) {
        if (seconds === undefined || seconds === null)
            return "—";
        const n = Math.floor(seconds);
        return Math.floor(n / 60) + ":" + (n % 60).toString().padStart(2, "0");
    }
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: deck.metrics.deck_padding * deck.uiScale
        spacing: deck.metrics.deck_spacing * deck.uiScale
        RowLayout {
            Layout.fillWidth: true
            Text {
                text: deck.deckName
                color: deck.accent
                font.bold: true
            }
            Text {
                Layout.fillWidth: true
                text: deck.info.filename || "Sin pista"
                color: deck.theme.text
                elide: Text.ElideMiddle
            }
            NeonButton {
                theme: deck.theme
                accent: deck.accent
                text: "Cargar"
                enabled: Backend.connected
                onClicked: trackDialog.open()
            }
        }
        WaveView {
            Layout.fillWidth: true
            Layout.preferredHeight: deck.metrics.overview_height * deck.uiScale
            deckName: deck.deckName
            deckState: deck.info
            accent: deck.accent
            theme: deck.theme
        }
        RowLayout {
            id: transportArea
            Layout.fillWidth: true
            Layout.fillHeight: true
            layoutDirection: deck.deckName === "B" ? Qt.RightToLeft : Qt.LeftToRight
            Jog {
                Layout.preferredWidth: Math.min(transportArea.height, deck.width * 0.44,
                                                deck.metrics.jog_radius * 2
                                                * deck.uiScale)
                Layout.preferredHeight: width
                deckName: deck.deckName
                deckState: deck.info
                accent: deck.accent
                theme: deck.theme
            }
            ColumnLayout {
                Layout.fillWidth: true
                Layout.alignment: Qt.AlignVCenter
                Text {
                    text: "BPM: " + (deck.info.bpm > 0 ? deck.info.bpm.toFixed(1) : "—")
                    color: deck.accent
                    font.bold: true
                    font.family: deck.hardware.display_font_family
                    font.pixelSize: deck.metrics.knob_radius * deck.uiScale
                }
                Text {
                    text: deck.formatTime(deck.info.position_seconds) + " / "
                          + deck.formatTime(deck.info.duration_seconds)
                    color: deck.theme.text
                    font.family: deck.hardware.display_font_family
                }
                Text {
                    text: (deck.info.load || {}).phase || "Sin pista"
                    color: deck.theme.muted
                    font.pixelSize: deck.metrics.font_size
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                }
                RowLayout {
                    Layout.fillWidth: true
                    NeonButton {
                        Layout.fillWidth: true
                        theme: deck.theme
                        accent: deck.accent
                        text: deck.perf.vinyl ? "VINYL" : "CD"
                        lit: Boolean(deck.perf.vinyl)
                        enabled: Backend.connected
                        onClicked: Backend.command({
                                                       action: "performance",
                                                       operation: "modes",
                                                       deck: deck.deckName,
                                                       vinyl: !deck.perf.vinyl
                                                   })
                    }
                    NeonButton {
                        Layout.fillWidth: true
                        theme: deck.theme
                        accent: deck.accent
                        text: "SLIP"
                        lit: Boolean(deck.perf.slip)
                        enabled: Backend.connected
                        onClicked: Backend.command({
                                                       action: "performance",
                                                       operation: "modes",
                                                       deck: deck.deckName,
                                                       slip: !deck.perf.slip
                                                   })
                    }
                }
                RowLayout {
                    Repeater {
                        model: ["IN", "OUT", "EXIT"]
                        NeonButton {
                            required property string modelData
                            Layout.fillWidth: true
                            theme: deck.theme
                            accent: deck.accent
                            text: modelData
                            enabled: Backend.connected && Boolean(deck.info.track_id)
                            onClicked: Backend.command({
                                                           action: "performance",
                                                           operation: "loop",
                                                           deck: deck.deckName,
                                                           track_id: deck.info.track_id,
                                                           generation:
                                                           deck.info.generation,
                                                           command: modelData.toLowerCase(
                                                                        )
                                                       })
                        }
                    }
                }
                LoopEncoder {
                    Layout.alignment: Qt.AlignHCenter
                    theme: deck.theme
                    accent: deck.accent
                    deckName: deck.deckName
                    trackId: deck.info.track_id || ""
                    generation: deck.info.generation || 0
                    beats: Number(deck.rendered.loop_length_beats || 4)
                    loopActive: Boolean(deck.rendered.loop_region_seconds)
                    available: Backend.connected && Boolean(deck.info.track_id)
                    uiScale: deck.uiScale
                    onToggled: Backend.command({
                                                   action: "performance",
                                                   operation: "loop",
                                                   deck: deck.deckName,
                                                   track_id: deck.info.track_id,
                                                   generation: deck.info.generation,
                                                   command: "toggle"
                                               })
                    onStepped: function(delta) {
                        Backend.command({
                                            action: "performance",
                                            operation: "loop",
                                            deck: deck.deckName,
                                            track_id: deck.info.track_id,
                                            generation: deck.info.generation,
                                            command: "step",
                                            delta: delta
                                        })
                    }
                }
            }
            ColumnLayout {
                Layout.preferredWidth: deck.metrics.knob_radius * deck.uiScale
                Text {
                    text: "PITCH"
                    color: deck.theme.text
                    font.pixelSize: deck.metrics.font_size
                }
                Slider {
                    Layout.alignment: Qt.AlignHCenter
                    Layout.preferredHeight: deck.metrics.pitch_height * deck.uiScale
                    orientation: Qt.Vertical
                    from: Backend.settings.deck.pitch_min
                    to: Backend.settings.deck.pitch_max
                    value: (deck.info.requested_controls || {}).pitch || 0
                    enabled: Backend.connected
                    onMoved: Backend.setControl(deck.deckName, "pitch", value)
                }
                Text {
                    text: ((deck.info.requested_controls || {}).pitch || 0).toFixed(2)
                    color: deck.accent
                    font.pixelSize: deck.metrics.font_size
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Repeater {
                model: Backend.settings.native_ui.bank_order
                NeonButton {
                    required property string modelData
                    readonly property var bank:
                        Backend.settings.performance.banks[modelData]
                    Layout.fillWidth: true
                    theme: deck.theme
                    accent: deck.theme[bank.color]
                    text: bank.label
                    lit: deck.perf.bank === modelData
                    enabled: Backend.connected
                    onClicked: Backend.command({
                                                   action: "performance",
                                                   operation: "bank",
                                                   deck: deck.deckName,
                                                   bank: modelData
                                               })
                }
            }
        }
        Text {
            text: "SHIFT + pad: borrar Hot Cue · " + (deck.perf.bank || "").toUpperCase(
                      )
            color: deck.theme.muted
            font.pixelSize: deck.metrics.font_size
        }
        GridLayout {
            Layout.fillWidth: true
            columns: Backend.settings.performance.pad_columns
            rowSpacing: deck.metrics.hotcue_gap * deck.uiScale
            columnSpacing: rowSpacing
            Repeater {
                model: Backend.settings.performance.hotcue_slots
                NeonButton {
                    required property int index
                    readonly property var cues: deck.rendered.hotcue_seconds || []
                    readonly property bool cueReady: deck.perf.bank === "hotcue"
                                                     && cues[index] !== null
                                                     && cues[index] !== undefined
                    readonly property bool sampleReady: deck.perf.bank === "sampler"
                                                        && Boolean((
                                                                       deck.perf.sample_files
                                                                       || [])[index])
                    readonly property bool bankAlwaysLit: deck.perf.bank === "loop" || deck.perf.bank === "slicer"
                                                     || deck.perf.bank === "hotcue" || deck.perf.bank === "sampler"
                    Layout.fillWidth: true
                    Layout.preferredHeight: deck.metrics.hotcue_pad_height
                                            * deck.uiScale
                    theme: deck.theme
                    accent: deck.perf.bank === "hotcue"
                            ? deck.theme[Backend.settings.performance.hotcue_colors[index]]
                            : (pressed && Backend.settings.performance.banks[deck.perf.bank || "hotcue"].active_color
                               ? deck.theme[Backend.settings.performance.banks[deck.perf.bank || "hotcue"].active_color]
                               : deck.theme[Backend.settings.performance.banks[deck.perf.bank || "hotcue"].color])
                    lit: cueReady || sampleReady || bankAlwaysLit || (deck.perf.pressed_slots
                                                     || []).indexOf(index) >= 0
                    pressHighlight: false
                    text: (index + 1).toString()
                    enabled: Backend.connected && (Boolean(deck.info.track_id)
                                                   || deck.perf.bank === "sampler")
                    onPressed: Backend.pad(deck.deckName, index, true, deck.shifting)
                    onReleased: Backend.pad(deck.deckName, index, false, false)
                    onCanceled: Backend.pad(deck.deckName, index, false, false)
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            NeonButton {
                theme: deck.theme
                accent: deck.theme.warning
                text: "CUE"
                round: true
                Layout.preferredWidth: deck.metrics.transport_button_size * deck.uiScale
                Layout.preferredHeight: width
                enabled: Backend.connected && Boolean(deck.info.track_id)
                onClicked: Backend.transport(deck.deckName, "cue")
            }
            NeonButton {
                objectName: "play" + deck.deckName
                theme: deck.theme
                accent: deck.theme.success
                text: deck.info.rendered_playing ? "Ⅱ" : "▶"
                lit: Boolean(deck.info.rendered_playing)
                round: true
                Layout.preferredWidth: deck.metrics.transport_button_size * deck.uiScale
                Layout.preferredHeight: width
                enabled: Backend.connected && Boolean(deck.info.track_id)
                onClicked: Backend.transport(deck.deckName, "play_pause")
            }
            NeonButton {
                objectName: "sync" + deck.deckName
                theme: deck.theme
                accent: deck.accent
                text: "SYNC"
                lit: deck.info.sync_status === "phase" || deck.info.sync_status === "tempo"
                round: true
                Layout.preferredWidth: deck.metrics.transport_button_size * deck.uiScale
                Layout.preferredHeight: width
                enabled: Backend.connected && Boolean(deck.info.track_id)
                onClicked: Backend.syncDeck(deck.deckName)
                ToolTip.visible: hovered && Boolean(deck.info.sync_status)
                ToolTip.text: "SYNC: " + (deck.info.sync_status || "")
            }
            NeonButton {
                theme: deck.theme
                accent: deck.accent
                text: "SHIFT"
                lit: deck.shifting
                onPressed: deck.shifting = true
                onReleased: deck.shifting = false
                onCanceled: deck.shifting = false
            }
            Item {
                Layout.fillWidth: true
            }
        }
    }
    FileDialog {
        id: trackDialog
        title: "Cargar deck " + deck.deckName
        onAccepted: Backend.loadFile(deck.deckName, selectedFile)
    }
}
