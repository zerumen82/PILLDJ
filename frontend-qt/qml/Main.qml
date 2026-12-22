pragma ComponentBehavior: Bound
import PillDJ
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: window
    objectName: "consoleWindow"
    readonly property var cfg: Backend.settings
    readonly property var colors: cfg.appearance.palette
    readonly property var metrics: cfg.appearance.metrics
    readonly property var hardware: cfg.appearance.hardware
    readonly property real uiScale: Math.min(width / hardware.reference_width, height
                                             / hardware.reference_height)
    property bool expandedLibrary: false
    onExpandedLibraryChanged: Backend.releaseGestures()
    width: metrics.width
    height: metrics.height
    minimumWidth: metrics.minimum_width
    minimumHeight: metrics.height * metrics.minimum_width / metrics.width
    visible: true
    visibility: Window.Maximized
    title: Backend.branding.name + " · " + Backend.branding.window_subtitle
    color: colors.background
    palette.window: colors.panel
    palette.base: colors.screen
    palette.text: colors.text
    palette.button: colors.raised
    palette.buttonText: colors.text
    palette.highlight: colors.accent_a
    palette.highlightedText: colors.background
    palette.mid: colors.line
    font.family: hardware.font_family
    font.pixelSize: metrics.font_size
    onActiveChanged: if (!active)
                         Backend.releaseGestures()
    onClosing: Backend.releaseGestures()
    ColumnLayout {
        anchors.fill: parent
        spacing: window.metrics.gap * window.uiScale
        RowLayout {
            Layout.fillWidth: true
            Text {
                text: Backend.connected ? "PILLDJ · " + Backend.hello.app_version :
                                          "Conectando…"
                color: window.colors.muted
                Layout.fillWidth: true
            }
            NeonButton {
                theme: window.colors
                accent: window.colors.accent_a
                text: "BIBLIOTECA"
                lit: window.expandedLibrary
                onClicked: window.expandedLibrary = !window.expandedLibrary
            }
            NeonButton {
                theme: window.colors
                accent: window.colors.accent_a
                text: (Backend.state.fx || {}).mode === "hold" ? "FX: Mantener" :
                                                                 "FX: Fijar"
                enabled: Backend.connected
                onClicked: Backend.command({
                                               action: "fx",
                                               operation: "mode",
                                               mode: (Backend.state.fx || {}).mode
                                                     === "hold" ? "toggle" : "hold"
                                           })
            }
            NeonButton {
                theme: window.colors
                accent: window.colors.danger
                text: "FX OFF"
                enabled: Backend.connected
                onClicked: Backend.command({
                                               action: "fx",
                                               operation: "off"
                                           })
            }
        }
        ColumnLayout {
            id: overviewStrip
            objectName: "overviewStrip"
            Layout.fillWidth: true
            spacing: 1
            Repeater {
                model: ["A", "B"]
                WaveView {
                    required property string modelData
                    Layout.fillWidth: true
                    Layout.preferredHeight: window.metrics.waveform_height
                                            * window.uiScale
                    deckName: modelData
                    deckState: (Backend.state.decks || {})[modelData] || {}
                    accent: modelData === "A" ? window.colors.accent_a :
                                                window.colors.accent_b
                    theme: window.colors
                }
            }
        }
        RowLayout {
            id: consoleRow
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: window.metrics.gap * window.uiScale
            DeckPanel {
                objectName: "deckA"
                Layout.fillWidth: true
                Layout.fillHeight: true
                deckName: "A"
                accent: window.colors.accent_a
                theme: window.colors
                hardware: window.hardware
                uiScale: window.uiScale
            }
            MixerPanel {
                objectName: "mixer"
                Layout.preferredWidth: window.metrics.mixer_width * window.uiScale
                Layout.fillHeight: true
                theme: window.colors
                hardware: window.hardware
                uiScale: window.uiScale
            }
            DeckPanel {
                objectName: "deckB"
                Layout.fillWidth: true
                Layout.fillHeight: true
                deckName: "B"
                accent: window.colors.accent_b
                theme: window.colors
                hardware: window.hardware
                uiScale: window.uiScale
            }
        }
        Item {
            id: libraryDock
            Layout.fillWidth: true
            Layout.preferredHeight: Math.max(window.metrics.library_height
                                             * window.uiScale,
                                             libraryPanel.compactHeight)
        }
        RowLayout {
            Layout.fillWidth: true
            Text {
                text: Backend.error || ((Backend.state.audio || {}).running
                                        ? "Salida de audio activa" :
                                          "Salida de audio detenida")
                color: Backend.error ? window.colors.danger : window.colors.muted
                Layout.fillWidth: true
                elide: Text.ElideRight
            }
            NeonButton {
                visible: Backend.error.length > 0
                text: "Cerrar aviso"
                theme: window.colors
                accent: window.colors.danger
                onClicked: Backend.dismissError()
            }
            Text {
                text: "MANUAL / CLUB"
                color: window.colors.muted
            }
        }
    }
    HardwarePanel {
        id: expandedHost
        objectName: "expandedLibrary"
        visible: window.expandedLibrary
        anchors.left: parent.left
        anchors.right: parent.right
        y: overviewStrip.y + overviewStrip.height + window.metrics.gap * window.uiScale
        height: parent.height - y - window.metrics.toolbar_control_height
        z: 10
        theme: window.colors
        hardware: window.hardware
        MouseArea {
            anchors.fill: parent
            acceptedButtons: Qt.AllButtons
            onWheel: wheel => wheel.accepted = true
        }
        RowLayout {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: window.metrics.gap * window.uiScale
            height: window.metrics.toolbar_control_height
            Text {
                text: "BIBLIOTECA / MIX"
                color: window.colors.accent_a
                font.bold: true
            }
            Repeater {
                model: ["A", "B"]
                RowLayout {
                    id: overlayDeck
                    required property string modelData
                    readonly property var info: (Backend.state.decks || {})[modelData]
                    || {}
                    readonly property color accent: modelData === "A"
                                                    ? window.colors.accent_a :
                                                      window.colors.accent_b
                    Layout.fillWidth: true
                    Text {
                        text: overlayDeck.modelData + " · " + (
                                  overlayDeck.info.filename || "Sin pista").split(
                                  /[\\/]/).pop()
                        color: overlayDeck.accent
                        Layout.fillWidth: true
                        elide: Text.ElideMiddle
                    }
                    NeonButton {
                        objectName: "overlayPlay" + overlayDeck.modelData
                        text: overlayDeck.modelData + (
                                  overlayDeck.info.rendered_playing ? " · PAUSA" :
                                                                      " · PLAY")
                        theme: window.colors
                        accent: overlayDeck.accent
                        lit: Boolean(overlayDeck.info.rendered_playing)
                        enabled: Backend.connected && Boolean(overlayDeck.info.track_id)
                        onClicked: Backend.transport(overlayDeck.modelData,
                                                     "play_pause")
                    }
                }
            }
            NeonButton {
                text: "Cerrar"
                theme: window.colors
                accent: window.colors.accent_a
                onClicked: window.expandedLibrary = false
            }
        }
    }
    LibraryPanel {
        id: libraryPanel
        objectName: "libraryPanel"
        parent: window.expandedLibrary ? expandedHost : libraryDock
        anchors.fill: parent
        anchors.topMargin: window.expandedLibrary
                           ? window.metrics.toolbar_control_height + window.metrics.gap
                             * window.uiScale * 2 : 0
        theme: window.colors
        hardware: window.hardware
    }
    Shortcut {
        sequence: window.cfg.library.overlay.shortcut
        onActivated: window.expandedLibrary = !window.expandedLibrary
    }
    Shortcut {
        sequence: "Escape"
        enabled: window.expandedLibrary
        onActivated: window.expandedLibrary = false
    }
}
