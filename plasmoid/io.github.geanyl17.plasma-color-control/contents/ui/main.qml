import QtQuick
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.components as PC3
import org.kde.plasma.plasma5support as P5Support
import org.kde.kirigami as Kirigami

PlasmoidItem {
    id: root

    property var outputs: []
    property var presetNames: []
    property int selectedIndex: 0
    readonly property string cmd: "\"$HOME/.local/bin/plasma-color-control\""

    readonly property var currentOutput: outputs.length > selectedIndex ? outputs[selectedIndex] : null

    Plasmoid.icon: "io.github.geanyl17.plasma-color-control"
    toolTipMainText: "Plasma Color Control"
    toolTipSubText: outputs.map(o => o.name + "  Vib " + (o.settings.vibrance >= 0 ? "+" : "") + o.settings.vibrance + "%").join("  ·  ")
    switchWidth: Kirigami.Units.gridUnit * 15
    switchHeight: Kirigami.Units.gridUnit * 10

    P5Support.DataSource {
        id: exec
        engine: "executable"
        connectedSources: []
        onNewData: (source, data) => {
            if (source.indexOf("--list") !== -1) {
                try {
                    root.outputs = JSON.parse(data.stdout)
                    if (root.selectedIndex >= root.outputs.length) root.selectedIndex = 0
                } catch (e) {
                    root.outputs = []
                }
            } else if (source.indexOf("--presets") !== -1) {
                try {
                    var obj = JSON.parse(data.stdout)
                    root.presetNames = Object.keys(obj)
                } catch (e) {
                    root.presetNames = []
                }
            }
            disconnectSource(source)
        }
    }

    function refresh() {
        exec.connectSource(cmd + " --list")
        exec.connectSource(cmd + " --presets")
    }

    function applyFlag(name, flag, value) {
        exec.connectSource(cmd + " --set " + name + " " + flag + " " + value)
    }

    function applyPreset(name, presetName) {
        var escaped = presetName.replace(/'/g, "'\\''")
        exec.connectSource(cmd + " --set " + name + " --preset '" + escaped + "'")
        refreshTimer.restart()
    }

    function resetOutput(name) {
        exec.connectSource(cmd + " --reset " + name)
        refreshTimer.restart()
    }

    function openApp() {
        exec.connectSource(cmd + " >/dev/null 2>&1 &")
    }

    Timer {
        id: refreshTimer
        interval: 250
        onTriggered: root.refresh()
    }

    onExpandedChanged: if (expanded) refresh()
    Component.onCompleted: refresh()

    fullRepresentation: ColumnLayout {
        Layout.minimumWidth: Kirigami.Units.gridUnit * 22
        Layout.preferredWidth: Kirigami.Units.gridUnit * 24
        spacing: Kirigami.Units.smallSpacing

        RowLayout {
            Layout.fillWidth: true
            Kirigami.Heading {
                text: "Display Color Control"
                level: 3
                Layout.fillWidth: true
            }
            PC3.ToolButton {
                icon.name: "configure"
                text: "Full App"
                display: PC3.AbstractButton.TextBesideIcon
                onClicked: root.openApp()
            }
        }

        // Display selector
        PC3.ComboBox {
            visible: root.outputs.length > 0
            Layout.fillWidth: true
            model: root.outputs.map(o => o.label)
            currentIndex: root.selectedIndex
            onActivated: idx => root.selectedIndex = idx
        }

        // Preset selector
        RowLayout {
            visible: root.currentOutput !== null && root.presetNames.length > 0
            Layout.fillWidth: true
            PC3.Label { text: "Preset:" }
            PC3.ComboBox {
                id: presetBox
                Layout.fillWidth: true
                model: root.presetNames
            }
            PC3.Button {
                text: "Apply"
                onClicked: if (root.currentOutput) root.applyPreset(root.currentOutput.name, presetBox.currentText)
            }
        }

        // Quick sliders for active display
        GridLayout {
            visible: root.currentOutput !== null
            columns: 3
            Layout.fillWidth: true
            columnSpacing: Kirigami.Units.smallSpacing
            rowSpacing: Kirigami.Units.smallSpacing

            // Vibrance
            PC3.Label { text: "Vibrance" }
            PC3.Slider {
                id: vibSlider
                Layout.fillWidth: true
                from: -100; to: 100; stepSize: 1
                value: root.currentOutput ? root.currentOutput.settings.vibrance : 0
                onPressedChanged: if (!pressed && root.currentOutput) root.applyFlag(root.currentOutput.name, "--vibrance", Math.round(value))
            }
            PC3.Label {
                text: (Math.round(vibSlider.value) >= 0 ? "+" : "") + Math.round(vibSlider.value) + "%"
                horizontalAlignment: Text.AlignRight
                Layout.preferredWidth: Kirigami.Units.gridUnit * 3
            }

            // Brightness
            PC3.Label { text: "Brightness" }
            PC3.Slider {
                id: briSlider
                Layout.fillWidth: true
                from: -50; to: 50; stepSize: 1
                value: root.currentOutput ? root.currentOutput.settings.brightness : 0
                onPressedChanged: if (!pressed && root.currentOutput) root.applyFlag(root.currentOutput.name, "--brightness", Math.round(value))
            }
            PC3.Label {
                text: (Math.round(briSlider.value) >= 0 ? "+" : "") + Math.round(briSlider.value) + "%"
                horizontalAlignment: Text.AlignRight
                Layout.preferredWidth: Kirigami.Units.gridUnit * 3
            }

            // Contrast
            PC3.Label { text: "Contrast" }
            PC3.Slider {
                id: conSlider
                Layout.fillWidth: true
                from: -50; to: 50; stepSize: 1
                value: root.currentOutput ? root.currentOutput.settings.contrast : 0
                onPressedChanged: if (!pressed && root.currentOutput) root.applyFlag(root.currentOutput.name, "--contrast", Math.round(value))
            }
            PC3.Label {
                text: (Math.round(conSlider.value) >= 0 ? "+" : "") + Math.round(conSlider.value) + "%"
                horizontalAlignment: Text.AlignRight
                Layout.preferredWidth: Kirigami.Units.gridUnit * 3
            }

            // Gamma
            PC3.Label { text: "Gamma" }
            PC3.Slider {
                id: gamSlider
                Layout.fillWidth: true
                from: 0.5; to: 2.5; stepSize: 0.05
                value: root.currentOutput ? root.currentOutput.settings.gamma : 1.0
                onPressedChanged: if (!pressed && root.currentOutput) root.applyFlag(root.currentOutput.name, "--gamma", value.toFixed(2))
            }
            PC3.Label {
                text: gamSlider.value.toFixed(2)
                horizontalAlignment: Text.AlignRight
                Layout.preferredWidth: Kirigami.Units.gridUnit * 3
            }

            // Temperature
            PC3.Label { text: "Temp" }
            PC3.Slider {
                id: tempSlider
                Layout.fillWidth: true
                from: -100; to: 100; stepSize: 1
                value: root.currentOutput ? root.currentOutput.settings.temperature : 0
                onPressedChanged: if (!pressed && root.currentOutput) root.applyFlag(root.currentOutput.name, "--temperature", Math.round(value))
            }
            PC3.Label {
                text: (Math.round(tempSlider.value) >= 0 ? "+" : "") + Math.round(tempSlider.value)
                horizontalAlignment: Text.AlignRight
                Layout.preferredWidth: Kirigami.Units.gridUnit * 3
            }
        }

        PC3.Label {
            visible: root.outputs.length === 0
            text: "No displays detected"
            opacity: 0.7
        }

        RowLayout {
            Layout.topMargin: Kirigami.Units.smallSpacing
            Item { Layout.fillWidth: true }
            PC3.Button {
                visible: root.currentOutput !== null
                text: "Reset Display"
                icon.name: "edit-undo"
                onClicked: if (root.currentOutput) root.resetOutput(root.currentOutput.name)
            }
        }
    }
}
