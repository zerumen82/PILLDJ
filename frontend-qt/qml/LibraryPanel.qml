pragma ComponentBehavior: Bound
import PillDJ
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs

HardwarePanel {
    id: library
    property string scope: "collection"
    property string selectedId: ""
    property int selectedRow: -1
    property string folderPath: ""
    property var folderEntries: []
    property bool showFolders: false
    property int dragSourceRow: -1
    property string dragSourceScope: ""
    function setFolderRoot(path) {
        folderPath = path
        const children = Backend.listFolders(path) || []
        const items = []
        for (let i = 0; i < children.length; i++) {
            const p = String(children[i])
            const parts = p.split("\\").filter(x => x.length > 0)
            items.push({path: p, name: parts.length > 0 ? parts[parts.length - 1] : p, depth: 0, expanded: false})
        }
        folderEntries = items
    }
    function toggleFolder(index) {
        const items = folderEntries.slice()
        const item = items[index]
        if (!item) return
        if (item.expanded) {
            item.expanded = false
            let removeCount = 0
            for (let i = index + 1; i < items.length; i++) {
                if ((items[i].depth || 0) > (item.depth || 0)) removeCount++; else break
            }
            items.splice(index + 1, removeCount)
            items[index] = item
            folderEntries = items
            return
        }
        const children = Backend.listFolders(item.path) || []
        const newItems = []
        for (let i = 0; i < children.length; i++) {
            const p = String(children[i])
            const parts = p.split("\\").filter(x => x.length > 0)
            newItems.push({path: p, name: parts.length > 0 ? parts[parts.length - 1] : p, depth: (item.depth || 0) + 1, expanded: false})
        }
        item.expanded = true
        items[index] = item
        items.splice.apply(items, [index + 1, 0].concat(newItems))
        folderEntries = items
    }
    readonly property var metrics: Backend.settings.appearance.metrics
    readonly property real compactHeight: libraryToolbar.implicitHeight
                                          + pageSummary.implicitHeight
                                          + metrics.toolbar_control_height
                                          * Backend.settings.library.minimum_visible_rows
                                          + 2 * metrics.gap + 2 * libraryLayout.spacing
    function query(offset) {
        Backend.queryLibrary(scope, search.text, offset);
    }
    function refreshFolders() {
        folderEntries = folderPath ? Backend.listFolders(folderPath) : []
    }
    function handleExternalDrop(drop, targetScope) {
        if (!drop.hasUrls) return false
        const paths = []
        for (let i = 0; i < drop.urls.length; i++) {
            let u = drop.urls[i].toString()
            if (u.indexOf("file:///") === 0) u = u.substring(8)
            else if (u.indexOf("file://") === 0) u = u.substring(5)
            u = decodeURIComponent(u).replace(/\//g, "\\")
            if (u.length > 0) paths.push(u)
        }
        const filePaths = []
        for (let i = 0; i < paths.length; i++) {
            if (Backend.isDir(paths[i]))
                Backend.command({action: "library", operation: "import_folder", path: paths[i]})
            else
                filePaths.push(paths[i])
        }
        if (filePaths.length > 0) {
            const op = targetScope === "mix" ? "mix_add" : "add_files"
            const batch = Backend.settings.library.scan_batch_size || 64
            for (let i = 0; i < filePaths.length; i += batch) {
                const payload = {action: "library", operation: op, paths: filePaths.slice(i, i + batch)}
                if (op === "mix_add") payload.mix_revision = (Backend.state.library || {}).mix_revision || 0
                Backend.command(payload)
            }
        }
        drop.acceptProposedAction()
        return true
    }

    ColumnLayout {
        id: libraryLayout
        anchors.fill: parent
        anchors.margins: library.metrics.gap
        RowLayout {
            id: libraryToolbar
            Layout.fillWidth: true
            Repeater {
                model: ["collection", "mix"]
                NeonButton {
                    id: scopeBtn
                    required property string modelData
                    theme: library.theme
                    accent: library.theme.accent_a
                    text: modelData === "collection" ? "Colecci�n" : "MIX"
                    lit: library.scope === modelData
                    onClicked: {
                        library.scope = modelData;
                        library.selectedId = "";
                        library.selectedRow = -1;
                        library.query(0);
                    }
                    DropArea {
                        anchors.fill: parent
                        keys: ["text/uri-list", "text/plain"]
                        onEntered: function(drag) { drag.acceptProposedAction() }
                        onDropped: function(drop) {
                            if (scopeBtn.modelData === "mix") {
                                if (library.handleExternalDrop(drop, "mix")) {
                                    library.scope = "mix"
                                    library.query(0)
                                    return
                                }
                                // internal drag from collection -> MIX
                                const sourceRow = library.dragSourceRow
                                if (sourceRow >= 0) {
                                    Backend.mixRow(sourceRow, "mix_add")
                                    library.dragSourceRow = -1
                                    library.dragSourceScope = ""
                                    library.scope = "mix"
                                    library.query(0)
                                    drop.acceptProposedAction()
                                    return
                                }
                            } else {
                                library.handleExternalDrop(drop, "collection")
                            }
                        }
                    }
                }
            }
            TextField {
                id: search
                Layout.fillWidth: true
                placeholderText: "Buscar nombre / artista / archivo"
                color: library.theme.text
                background: Rectangle {
                    color: library.theme.screen
                    border.color: library.theme.accent_a
                }
                onTextEdited: searchTimer.restart()
            }
            NeonButton {
                theme: library.theme
                accent: library.theme.accent_b
                text: "Importar"
                onClicked: importFiles.open()
            }
            NeonButton {
                theme: library.theme
                accent: library.theme.accent_b
                text: "Cargar A"
                enabled: Backend.connected && library.selectedRow >= 0
                onClicked: Backend.loadRow(library.selectedRow, "A")
            }
            NeonButton {
                theme: library.theme
                accent: library.theme.accent_b
                text: "Cargar B"
                enabled: Backend.connected && library.selectedRow >= 0
                onClicked: Backend.loadRow(library.selectedRow, "B")
            }
            NeonButton {
                theme: library.theme
                accent: library.theme.success
                text: library.scope === "mix" ? "Quitar" : "A�adir MIX"
                enabled: Backend.connected && library.selectedRow >= 0
                onClicked: Backend.mixRow(library.selectedRow, library.scope === "mix"
                                         ? "mix_remove" : "mix_add")
            }
            NeonButton {
                theme: library.theme
                accent: library.theme.accent_a
                text: "Analizar"
                enabled: Backend.connected
                onClicked: Backend.command({ action: "library", operation: "analyze", scope: library.scope })
            }
            NeonButton {
                theme: library.theme
                accent: library.theme.accent_b
                text: "Discos"
                lit: library.showFolders
                onClicked: {
                    library.showFolders = !library.showFolders
                    if (library.showFolders && library.folderEntries.length === 0 && driveBox.currentText)
                        library.setFolderRoot(driveBox.currentText)
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.preferredHeight: 110
            visible: library.showFolders
            spacing: library.metrics.gap
            ComboBox {
                id: driveBox
                Layout.preferredWidth: 110
                model: Backend.drives()
            }
            ColumnLayout {
                NeonButton { theme: library.theme; accent: library.theme.accent_a; text: "Ir"; onClicked: { library.setFolderRoot(driveBox.currentText) } }
                NeonButton { theme: library.theme; accent: library.theme.accent_b; text: "Ver"; enabled: library.folderPath.length > 0; onClicked: { Backend.command({action: "library", operation: "browse_folder", path: library.folderPath, recursive: false}); library.scope = "collection"; Backend.queryLibrary("collection", "", 0) } }
            }
            ListView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                model: library.folderEntries
                delegate: Rectangle {
                    required property var modelData
                    required property int index
                    width: ListView.view ? ListView.view.width : 200
                    height: 24
                    color: library.theme.screen
                    border.color: library.theme.panel
                    Text {
                        anchors.fill: parent
                        anchors.leftMargin: 6 + ((modelData.depth || 0) * 14)
                        anchors.rightMargin: 4
                        text: ((modelData.expanded ? "▾ " : "▸ ") + (modelData.name || ""))
                        color: library.theme.text
                        font.pixelSize: library.metrics.font_size
                        elide: Text.ElideRight; verticalAlignment: Text.AlignVCenter
                    }
                    TapHandler {
                        onTapped: {
                            library.folderPath = String(modelData.path || "")
                            library.toggleFolder(index)
                        }
                    }
                    TapHandler {
                        acceptedButtons: Qt.RightButton
                        onTapped: {
                            library.folderPath = String(modelData.path || "")
                            Backend.command({action: "library", operation: "import_folder", path: String(modelData.path || "")})
                        }
                    }
                }
            }
            Text {
                Layout.preferredWidth: 180
                Layout.fillHeight: true
                wrapMode: Text.Wrap
                color: library.theme.muted
                font.pixelSize: library.metrics.font_size
                text: "Clic: expandir carpeta. Clic derecho: importar carpeta. Ver: mostrar carpeta seleccionada. Arrastra archivos/carpetas desde Windows a la tabla/MIX."
            }
        }

        TableView {
            id: table
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            model: Backend.library
            columnWidthProvider: column => column === 1 ? Math.max(100, width * 0.60) : width * 0.08
            rowHeightProvider: () => library.metrics.toolbar_control_height
            ScrollBar.vertical: ScrollBar {}

            delegate: Rectangle {
                id: rowDelegate
                required property bool selected
                required property string display
                required property string entryId
                required property int row
                implicitWidth: 80
                implicitHeight: library.metrics.toolbar_control_height
                color: entryId === library.selectedId ? Qt.rgba(library.theme.accent_a.r, library.theme.accent_a.g, library.theme.accent_a.b, 0.22) : library.theme.screen
                border.color: entryId === library.selectedId ? library.theme.accent_a : library.theme.panel
                border.width: entryId === library.selectedId ? 2 : 1
                Text {
                    anchors.fill: parent
                    anchors.margins: 4
                    text: rowDelegate.display
                    color: rowDelegate.entryId === library.selectedId ? "#FFFFFF" : library.theme.text
                    font.bold: rowDelegate.entryId === library.selectedId
                    font.family: library.hardware.display_font_family
                    font.pixelSize: library.metrics.font_size
                    elide: Text.ElideRight
                    verticalAlignment: Text.AlignVCenter
                }
                TapHandler {
                    onTapped: {
                        library.selectedId = rowDelegate.entryId;
                        library.selectedRow = rowDelegate.row;
                    }
                }
                DragHandler {
                    target: null
                    onActiveChanged: {
                        if (active) {
                            library.selectedId = rowDelegate.entryId
                            library.selectedRow = rowDelegate.row
                            library.dragSourceRow = rowDelegate.row
                            library.dragSourceScope = library.scope
                            rowDelegate.Drag.active = true
                        } else {
                            rowDelegate.Drag.active = false
                        }
                    }
                }
                Drag.dragType: Drag.Automatic
                Drag.supportedActions: Qt.CopyAction | Qt.MoveAction
                Drag.mimeData: ({ "text/plain": String(rowDelegate.entryId) })
            }

            DropArea {
                id: tableDrop
                anchors.fill: parent
                keys: ["text/uri-list", "text/plain"]
                onEntered: function(drag) { dropHint.visible = true; drag.acceptProposedAction() }
                onExited: dropHint.visible = false
                onDropped: function(drop) {
                    dropHint.visible = false
                    if (library.handleExternalDrop(drop, library.scope))
                        return
                    // internal drag: move/add to MIX
                    const sourceRow = library.dragSourceRow
                    const sourceScope = library.dragSourceScope
                    if (sourceRow < 0) return
                    if (library.scope === "mix" && sourceScope === "mix") {
                        const destRow = Math.max(0, Math.min((Backend.page.total || 1) - 1, Math.floor(drop.y / library.metrics.toolbar_control_height)))
                        if (destRow !== sourceRow)
                            Backend.mixRow(sourceRow, "mix_move", destRow)
                    } else if (library.scope === "mix") {
                        Backend.mixRow(sourceRow, "mix_add")
                    }
                    library.dragSourceRow = -1
                    library.dragSourceScope = ""
                    drop.acceptProposedAction()
                }
            }
            Rectangle {
                id: dropHint
                anchors.fill: parent
                visible: false
                color: "transparent"
                border.color: library.theme.accent_a
                border.width: 2
                z: 10
                Text {
                    anchors.centerIn: parent
                    text: library.scope === "mix" ? "Soltar para añadir a MIX" : "Soltar para importar"
                    color: library.theme.accent_a
                    font.pixelSize: library.metrics.font_size + 2
                    font.bold: true
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            Text {
                id: pageSummary
                text: (Backend.page.offset || 0) + " / " + (Backend.page.total || 0)
                color: library.theme.muted
            }
            NeonButton {
                theme: library.theme
                accent: library.theme.accent_a
                text: "<"
                enabled: (Backend.page.offset || 0) > 0
                onClicked: library.query(Math.max(0, (Backend.page.offset || 0) - Backend.settings.library.query_page_size))
            }
            NeonButton {
                theme: library.theme
                accent: library.theme.accent_a
                text: ">"
                enabled: (Backend.page.next_offset || 0) < (Backend.page.total || 0)
                onClicked: library.query(Backend.page.next_offset || 0)
            }
            Item { Layout.fillWidth: true }
            NeonButton {
                theme: library.theme
                accent: library.theme.accent_b
                text: "Subir"
                enabled: Backend.connected && library.scope === "mix" && library.selectedRow > 0
                onClicked: Backend.mixRow(library.selectedRow, "mix_move", Math.max(0, (library.selectedRow - 1)))
            }
            NeonButton {
                theme: library.theme
                accent: library.theme.accent_b
                text: "Bajar"
                enabled: Backend.connected && library.scope === "mix" && library.selectedRow >= 0 && library.selectedRow < (Backend.page.total || 0) - 1
                onClicked: Backend.mixRow(library.selectedRow, "mix_move", Math.min((Backend.page.total || 1) - 1, (library.selectedRow + 1)))
            }
        }
    }

    Connections {
        target: Backend.library
        function onModelReset() {
            library.selectedRow = -1;
            for (let row = 0; row < Backend.rowCount(); ++row) {
                if (Backend.rowId(row) === library.selectedId) {
                    library.selectedRow = row;
                    break;
                }
            }
        }
    }
    Connections {
        target: Backend
        function onStateChanged() {
            const nav = (Backend.state.navigation || {})
            const scope = nav.active === "mix" ? "mix" : "collection"
            const key = scope === "mix" ? nav.mix_selected : nav.collection_selected
            if (!key || key === library.selectedId)
                return
            for (let row = 0; row < Backend.rowCount(); row++) {
                if (Backend.rowId(row) === key) {
                    library.selectedId = key
                    library.selectedRow = row
                    return
                }
            }
        }
    }
    Timer {
        id: searchTimer
        interval: Backend.settings.ui.refresh_ms
        onTriggered: library.query(0)
    }
    FileDialog {
        id: importFiles
        fileMode: FileDialog.OpenFiles
        onAccepted: {
            const paths = selectedFiles.map(url => decodeURIComponent(url.toString().replace(/^file:\/\//, "").replace(/^\//, "")));
            for (let i = 0; i < paths.length; i += Backend.settings.library.scan_batch_size)
                Backend.command({ action: "library", operation: "add_files", paths: paths.slice(i, i + Backend.settings.library.scan_batch_size) });
        }
    }
    FolderDialog {
        id: importFolder
        onAccepted: Backend.command({ action: "library", operation: "import_folder", path: decodeURIComponent(selectedFolder.toString().replace(/^file:\/\//, "").replace(/^\//, "")) })
    }
}
