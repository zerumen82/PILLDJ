pragma ComponentBehavior: Bound
import PillDJ
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

HardwarePanel {
    id: mixer
    required property real uiScale
    readonly property var metrics: Backend.settings.appearance.metrics
    readonly property var fx: Backend.state.fx || {}
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: mixer.metrics.gap * mixer.uiScale
        spacing: mixer.metrics.mixer_spacing * mixer.uiScale
        RowLayout {
            Layout.alignment: Qt.AlignHCenter
            Image {
                source: Backend.asset(Backend.branding.icon_svg)
                Layout.preferredWidth: mixer.metrics.brand_icon_size * mixer.uiScale
                Layout.preferredHeight: width
            }
            Text {
                text: Backend.branding.name
                color: mixer.theme.accent_a
                font.bold: true
                font.pixelSize: mixer.hardware.brand_font_px * mixer.uiScale
                font.letterSpacing: mixer.hardware.brand_tracking_px
            }
        }
        Text {
            text: "v" + (Backend.hello.app_version
                         || Backend.branding.binary_version.join("."))
            color: mixer.theme.muted
            font.pixelSize: mixer.metrics.font_size
            Layout.alignment: Qt.AlignHCenter
        }
        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Repeater {
                model: ["A", "B"]
                ColumnLayout {
                    id: channel
                    required property string modelData
                    readonly property var deck: (Backend.state.decks || {})[modelData]
                    || {}
                    readonly property var controls: deck.requested_controls || {}
                    readonly property color accent: modelData === "A"
                                                    ? mixer.theme.accent_a :
                                                      mixer.theme.accent_b
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    ComboBox {
                        id: eqModePicker
                        Layout.fillWidth: true
                        model: Object.keys(Backend.settings.effects.eq_modes)
                        currentIndex: Math.max(0, model.indexOf(channel.controls.eq_mode || "traditional"))
                        font.pixelSize: mixer.metrics.font_size
                        displayText: (Backend.settings.effects.eq_modes[currentText] || currentText)
                        enabled: Backend.connected
                        onActivated: Backend.command({action: "mixer", control: "eq_mode", deck: channel.modelData, value: currentText})
                        contentItem: Text {
                            leftPadding: 8
                            rightPadding: 20
                            text: eqModePicker.displayText
                            font: eqModePicker.font
                            color: mixer.theme.text
                            verticalAlignment: Text.AlignVCenter
                            elide: Text.ElideRight
                        }
                        background: Rectangle {
                            color: mixer.theme.screen
                            border.color: mixer.theme.accent_a
                            radius: 4
                        }
                        delegate: ItemDelegate {
                            width: eqModePicker.width
                            contentItem: Text {
                                text: (Backend.settings.effects.eq_modes[modelData] || modelData)
                                color: highlighted ? mixer.theme.accent_a : mixer.theme.text
                                font.pixelSize: mixer.metrics.font_size
                                elide: Text.ElideRight
                                verticalAlignment: Text.AlignVCenter
                            }
                            background: Rectangle {
                                color: highlighted ? mixer.theme.background : mixer.theme.screen
                                border.color: highlighted ? mixer.theme.accent_a : mixer.theme.panel
                            }
                            highlighted: eqModePicker.highlightedIndex === index
                        }
                        popup: Popup {
                            y: eqModePicker.height
                            width: eqModePicker.width
                            implicitHeight: contentItem.implicitHeight
                            padding: 1
                            contentItem: ListView {
                                clip: true
                                implicitHeight: contentHeight
                                model: eqModePicker.popup.visible ? eqModePicker.delegateModel : null
                                currentIndex: eqModePicker.highlightedIndex
                                ScrollIndicator.vertical: ScrollIndicator { }
                            }
                            background: Rectangle {
                                color: mixer.theme.screen
                                border.color: mixer.theme.accent_a
                                radius: 4
                            }
                        }
                    }
                    Repeater {
                        model: ["gain", "high", "mid", "low"]
                        HardwareDial {
                            required property string modelData
                            objectName: channel.modelData + modelData
                            Layout.fillHeight: true
                            Layout.fillWidth: true
                            Layout.minimumHeight: mixer.metrics.knob_radius * 2
                                                  * mixer.uiScale
                                                  + mixer.metrics.font_size
                            theme: mixer.theme
                            accent: channel.accent
                            label: modelData.toUpperCase()
                            value: (channel.controls.knobs || {})[modelData]
                            === undefined ? 0.5 : channel.controls.knobs[modelData]
                            onEdited: position => Backend.setControl(channel.modelData,
                                                                     modelData,
                                                                     position)
                        }
                    }
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Repeater {
                model: mixer.fx.assignments
                       || Backend.settings.effects.launcher.assignments
                ColumnLayout {
                    id: slot
                    required property int index
                    required property string modelData
                    Layout.fillWidth: true
                    ComboBox {
                        id: effectPicker
                        Layout.fillWidth: true
                        implicitHeight: Math.max(mixer.metrics.fx_assignment_height
                                                 * mixer.uiScale,
                                                 mixer.metrics.font_size + 2
                                                 * mixer.metrics.deck_spacing)
                        leftPadding: mixer.metrics.deck_spacing
                        rightPadding: mixer.metrics.fx_selector_font_px
                                      + mixer.metrics.deck_spacing
                        model: Object.keys(Backend.settings.effects.launcher.catalog)
                        currentIndex: model.indexOf(slot.modelData)
                        font.pixelSize: mixer.metrics.fx_selector_font_px
                        displayText:
                            Backend.settings.effects.launcher.catalog[currentText]
                            ? Backend.settings.effects.launcher.catalog[currentText].label :
                              currentText
                        contentItem: Text {
                            objectName: "effectLabel" + slot.index
                            text: effectPicker.displayText
                            font: effectPicker.font
                            color: mixer.theme.text
                            verticalAlignment: Text.AlignVCenter
                            elide: Text.ElideRight
                        }
                        indicator: Text {
                            anchors.right: parent.right
                            anchors.rightMargin: mixer.metrics.deck_spacing
                            anchors.verticalCenter: parent.verticalCenter
                            text: "⌄"
                            color: mixer.theme.text
                            font.pixelSize: mixer.metrics.fx_selector_font_px
                        }
                        background: Rectangle {
                            color: mixer.theme.screen
                            border.color: mixer.theme.accent_a
                            radius: 4
                        }
                        enabled: Backend.connected
                        onActivated: Backend.command({
                                                         action: "fx",
                                                         operation: "assign",
                                                         slot: slot.index,
                                                         effect: currentText
                                                     })
                        delegate: ItemDelegate {
                            width: effectPicker.width
                            contentItem: Text {
                                text: (Backend.settings.effects.launcher.catalog[modelData] ? Backend.settings.effects.launcher.catalog[modelData].label : modelData)
                                color: highlighted ? mixer.theme.accent_a : mixer.theme.text
                                font.pixelSize: mixer.metrics.font_size
                                elide: Text.ElideRight
                                verticalAlignment: Text.AlignVCenter
                            }
                            background: Rectangle {
                                color: highlighted ? mixer.theme.background : mixer.theme.screen
                                border.color: highlighted ? mixer.theme.accent_a : mixer.theme.panel
                            }
                            highlighted: effectPicker.highlightedIndex === index
                        }
                        popup: Popup {
                            y: effectPicker.height
                            width: effectPicker.width
                            implicitHeight: contentItem.implicitHeight
                            padding: 1
                            contentItem: ListView {
                                clip: true
                                implicitHeight: contentHeight
                                model: effectPicker.popup.visible ? effectPicker.delegateModel : null
                                currentIndex: effectPicker.highlightedIndex
                                ScrollIndicator.vertical: ScrollIndicator { }
                            }
                            background: Rectangle {
                                color: mixer.theme.screen
                                border.color: mixer.theme.accent_a
                                radius: 4
                            }
                        }
                    }
                    NeonButton {
                        objectName: "fx" + slot.index
                        Layout.fillWidth: true
                        Layout.preferredHeight: mixer.metrics.fx_selector_height
                                                * mixer.uiScale
                        theme: mixer.theme
                        accent: mixer.theme[Backend.settings.effects.launcher.catalog[slot.modelData].color]
                        text: "FX " + (slot.index + 1)
                        lit: (mixer.fx.selected || []).indexOf(slot.modelData) >= 0
                        enabled: Backend.connected
                        onPressed: Backend.fxButton(slot.index, true)
                        onReleased: Backend.fxButton(slot.index, false)
                        onCanceled: Backend.fxButton(slot.index, false)
                    }
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Layout.alignment: Qt.AlignHCenter
            spacing: mixer.metrics.gap * mixer.uiScale

            RowLayout {
                id: sideA
                readonly property var deck: (Backend.state.decks || {})["A"] || {}
                readonly property color accent: mixer.theme.accent_a
                Layout.fillWidth: true
                HardwareDial {
                    Layout.fillWidth: true
                    Layout.preferredHeight: mixer.metrics.knob_radius * 2 * mixer.uiScale + mixer.metrics.font_size
                    theme: mixer.theme
                    accent: sideA.accent
                    label: "A FX"
                    value: (mixer.fx.amounts || {})["A"] === undefined ? 0.5 : mixer.fx.amounts["A"]
                    onEdited: position => Backend.command({action: "fx", operation: "amount", deck: "A", value: position})
                }
                Column {
                    Layout.preferredWidth: mixer.hardware.meter_strip_width * mixer.uiScale
                    Layout.preferredHeight: mixer.metrics.channel_fader_height * mixer.uiScale
                    spacing: 1
                    Repeater {
                        model: mixer.metrics.meter_segments
                        Rectangle {
                            required property int index
                            readonly property real rms: sideA.deck.rms || 0
                            readonly property real db: rms > 0 ? 20 * Math.log(rms) / Math.LN10 : mixer.metrics.meter_floor_db
                            readonly property real threshold: mixer.metrics.meter_ceiling_db - index / mixer.metrics.meter_segments * (mixer.metrics.meter_ceiling_db - mixer.metrics.meter_floor_db)
                            width: parent.width
                            height: (parent.height - mixer.metrics.meter_segments) / mixer.metrics.meter_segments
                            color: db >= threshold ? (threshold >= 0 ? mixer.theme.danger : threshold >= -6 ? mixer.theme.warning : sideA.accent) : mixer.theme.raised
                        }
                    }
                }
            }

            RowLayout {
                Layout.alignment: Qt.AlignHCenter
                spacing: mixer.metrics.gap * 3 * mixer.uiScale
                ColumnLayout {
                    Layout.alignment: Qt.AlignHCenter
                    spacing: 4
                    Text { text: "VOL A"; color: mixer.theme.accent_a; font.pixelSize: mixer.metrics.font_size; font.bold: true; Layout.alignment: Qt.AlignHCenter }
                    Rectangle {
                        Layout.alignment: Qt.AlignHCenter
                        width: 44 * mixer.uiScale
                        height: mixer.metrics.channel_fader_height * mixer.uiScale
                        radius: 6
                        color: mixer.theme.screen
                        border.color: mixer.theme.accent_a
                        border.width: 1
                        Rectangle { anchors.centerIn: parent; width: 6; height: parent.height - 18; radius: 3; color: mixer.theme.line }
                        Slider {
                            id: volumeA
                            objectName: "volumeA"
                            anchors.fill: parent
                            anchors.margins: 6
                            orientation: Qt.Vertical
                            from: 0
                            to: Backend.settings.deck.volume_max
                            value: (((Backend.state.decks || {})["A"] || {}).requested_controls || {}).volume || 0
                            enabled: Backend.connected
                            onMoved: Backend.setControl("A", "volume", value)
                            handle: Rectangle {
                                x: volumeA.leftPadding + (volumeA.availableWidth - width) / 2
                                y: volumeA.topPadding + volumeA.visualPosition * (volumeA.availableHeight - height)
                                width: 28 * mixer.uiScale
                                height: 14 * mixer.uiScale
                                radius: 3
                                color: mixer.theme.metal_mid
                                border.color: mixer.theme.accent_a
                                border.width: 2
                                Rectangle { anchors.centerIn: parent; width: parent.width - 8; height: 2; color: mixer.theme.accent_a }
                            }
                            background: Item {}
                        }
                    }
                }
                ColumnLayout {
                    Layout.alignment: Qt.AlignHCenter
                    spacing: 4
                    Text { text: "VOL B"; color: mixer.theme.accent_b; font.pixelSize: mixer.metrics.font_size; font.bold: true; Layout.alignment: Qt.AlignHCenter }
                    Rectangle {
                        Layout.alignment: Qt.AlignHCenter
                        width: 44 * mixer.uiScale
                        height: mixer.metrics.channel_fader_height * mixer.uiScale
                        radius: 6
                        color: mixer.theme.screen
                        border.color: mixer.theme.accent_b
                        border.width: 1
                        Rectangle { anchors.centerIn: parent; width: 6; height: parent.height - 18; radius: 3; color: mixer.theme.line }
                        Slider {
                            id: volumeB
                            objectName: "volumeB"
                            anchors.fill: parent
                            anchors.margins: 6
                            orientation: Qt.Vertical
                            from: 0
                            to: Backend.settings.deck.volume_max
                            value: (((Backend.state.decks || {})["B"] || {}).requested_controls || {}).volume || 0
                            enabled: Backend.connected
                            onMoved: Backend.setControl("B", "volume", value)
                            handle: Rectangle {
                                x: volumeB.leftPadding + (volumeB.availableWidth - width) / 2
                                y: volumeB.topPadding + volumeB.visualPosition * (volumeB.availableHeight - height)
                                width: 28 * mixer.uiScale
                                height: 14 * mixer.uiScale
                                radius: 3
                                color: mixer.theme.metal_mid
                                border.color: mixer.theme.accent_b
                                border.width: 2
                                Rectangle { anchors.centerIn: parent; width: parent.width - 8; height: 2; color: mixer.theme.accent_b }
                            }
                            background: Item {}
                        }
                    }
                }
            }

            RowLayout {
                id: sideB
                readonly property var deck: (Backend.state.decks || {})["B"] || {}
                readonly property color accent: mixer.theme.accent_b
                Layout.fillWidth: true
                Column {
                    Layout.preferredWidth: mixer.hardware.meter_strip_width * mixer.uiScale
                    Layout.preferredHeight: mixer.metrics.channel_fader_height * mixer.uiScale
                    spacing: 1
                    Repeater {
                        model: mixer.metrics.meter_segments
                        Rectangle {
                            required property int index
                            readonly property real rms: sideB.deck.rms || 0
                            readonly property real db: rms > 0 ? 20 * Math.log(rms) / Math.LN10 : mixer.metrics.meter_floor_db
                            readonly property real threshold: mixer.metrics.meter_ceiling_db - index / mixer.metrics.meter_segments * (mixer.metrics.meter_ceiling_db - mixer.metrics.meter_floor_db)
                            width: parent.width
                            height: (parent.height - mixer.metrics.meter_segments) / mixer.metrics.meter_segments
                            color: db >= threshold ? (threshold >= 0 ? mixer.theme.danger : threshold >= -6 ? mixer.theme.warning : sideB.accent) : mixer.theme.raised
                        }
                    }
                }
                HardwareDial {
                    Layout.fillWidth: true
                    Layout.preferredHeight: mixer.metrics.knob_radius * 2 * mixer.uiScale + mixer.metrics.font_size
                    theme: mixer.theme
                    accent: sideB.accent
                    label: "B FX"
                    value: (mixer.fx.amounts || {})["B"] === undefined ? 0.5 : mixer.fx.amounts["B"]
                    onEdited: position => Backend.command({action: "fx", operation: "amount", deck: "B", value: position})
                }
            }
        }
        RowLayout { Layout.alignment: Qt.AlignHCenter; spacing: 8
            Text { text: "A"; color: mixer.theme.accent_a; font.pixelSize: mixer.metrics.font_size; font.bold: true }
            Text { text: "CROSSFADER"; color: mixer.theme.muted; font.pixelSize: mixer.metrics.font_size; font.bold: true }
            Text { text: "B"; color: mixer.theme.accent_b; font.pixelSize: mixer.metrics.font_size; font.bold: true }
        }
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: mixer.metrics.toolbar_control_height * mixer.uiScale + 8
            radius: 6
            color: mixer.theme.screen
            border.color: mixer.theme.accent_a
            border.width: 1
            Rectangle { anchors.centerIn: parent; width: parent.width - 24; height: 4; radius: 2; color: mixer.theme.line }
            Slider {
                id: crossfader
                objectName: "crossfader"
                anchors.fill: parent
                anchors.margins: 6
                from: 0
                to: 1
                value: (Backend.state.mixer || {}).crossfade === undefined ? 0.5 : Backend.state.mixer.crossfade
                enabled: Backend.connected
                onMoved: Backend.setCrossfade(value)
                ToolTip.visible: hovered
                ToolTip.text: "Crossfader A/B"
                handle: Rectangle {
                    x: crossfader.leftPadding + crossfader.visualPosition * (crossfader.availableWidth - width)
                    y: crossfader.topPadding + (crossfader.availableHeight - height) / 2
                    width: 18 * mixer.uiScale
                    height: 28 * mixer.uiScale
                    radius: 3
                    color: mixer.theme.metal_mid
                    border.color: mixer.theme.accent_b
                    border.width: 2
                    Rectangle { anchors.centerIn: parent; width: 2; height: parent.height - 8; color: mixer.theme.accent_a }
                }
                background: Item {}
            }
        }
    }
}
