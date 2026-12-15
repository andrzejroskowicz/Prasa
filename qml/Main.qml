pragma ComponentBehavior: Bound
import QtCore
import QtQuick
import QtQuick.Controls as QQC
import QtQuick.Layouts
import QtQuick.Dialogs as Dialogs
import org.kde.kirigami as Kirigami

Kirigami.ApplicationWindow {
    id: root
    required property var reader
    title: "Prasa"
    minimumWidth: 850
    minimumHeight: 470
    width: preferences.windowWidth
    height: preferences.windowHeight
    visible: true
    pageStack.globalToolBar.style: Kirigami.ApplicationHeaderStyle.None

    Settings {
        id: preferences
        category: "Kirigami"
        property int windowWidth: 1240
        property int windowHeight: 770
        property var panes
    }
    onClosing: {
        if (visibility === Window.Windowed) {
            preferences.windowWidth = width
            preferences.windowHeight = height
        }
        preferences.panes = split.saveState()
    }
    Connections {
        target: root.reader
        function onMessage(text) { root.showPassiveNotification(text) }
    }
    Kirigami.Action {
        id: addFeedAction
        text: "Dodaj kanał"
        icon.name: "list-add"
        shortcut: "Ctrl+N"
        onTriggered: addDialog.open()
    }
    Kirigami.Action {
        id: opmlAction
        text: "Importuj OPML"
        icon.name: "document-import"
        shortcut: "Ctrl+O"
        onTriggered: opml.open()
    }
    Kirigami.Action {
        id: exportOpmlAction
        text: "Eksportuj OPML"
        icon.name: "document-export"
        shortcut: "Ctrl+Shift+S"
        enabled: !root.reader.view.empty
        onTriggered: saveOpml.open()
    }
    Kirigami.Action {
        id: reloadAction
        text: "Odśwież wszystkie kanały"
        icon.name: "view-refresh"
        enabled: !root.reader.busy && !root.reader.view.empty
        shortcut: "F5"
        onTriggered: root.reader.refresh()
    }
    Shortcut {
        sequence: "Ctrl+R"
        enabled: reloadAction.enabled
        onActivated: reloadAction.trigger()
    }
    Shortcut { sequence: "Ctrl+F"; onActivated: topics.find() }
    Shortcut { sequence: "Ctrl+D"; onActivated: root.reader.toggleSaved() }

    pageStack.initialPage: Kirigami.Page {
        padding: 0
        QQC.SplitView {
            id: split
            objectName: "split"
            anchors.fill: parent
            Component.onCompleted: {
                if (preferences.panes !== undefined)
                    restoreState(preferences.panes)
                topics.focusList()
            }
            handle: Rectangle {
                implicitWidth: 1
                color: QQC.SplitHandle.hovered || QQC.SplitHandle.pressed
                       ? Kirigami.Theme.highlightColor : Kirigami.Theme.disabledTextColor
                opacity: QQC.SplitHandle.hovered || QQC.SplitHandle.pressed ? 1 : 0.4
                containmentMask: Item { x: -3; width: 7; height: split.height }
            }
            Sidebar {
                QQC.SplitView.preferredWidth: 250
                QQC.SplitView.minimumWidth: 190
                reader: root.reader
                addAction: addFeedAction
                refreshAction: reloadAction
                importAction: opmlAction
                exportAction: exportOpmlAction
                onChosen: topics.focusList()
            }
            Topics {
                id: topics
                QQC.SplitView.preferredWidth: 365
                QQC.SplitView.minimumWidth: 270
                reader: root.reader
            }
            Preview {
                QQC.SplitView.fillWidth: true
                QQC.SplitView.minimumWidth: 340
                reader: root.reader
                addAction: addFeedAction
            }
        }
    }

    Dialogs.FileDialog {
        id: opml
        objectName: "opml"
        title: "Importuj OPML"
        nameFilters: ["Pliki OPML (*.opml *.xml *.OPML *.XML)", "Wszystkie pliki (*)"]
        onAccepted: root.reader.importOpml(selectedFile)
    }
    Dialogs.FileDialog {
        id: saveOpml
        objectName: "save-opml"
        title: "Eksportuj OPML"
        fileMode: Dialogs.FileDialog.SaveFile
        nameFilters: ["Plik OPML (*.opml)"]
        defaultSuffix: "opml"
        selectedFile: StandardPaths.writableLocation(StandardPaths.DocumentsLocation) + "/Prasa.opml"
        onAccepted: root.reader.exportOpml(selectedFile)
    }
    Kirigami.PromptDialog {
        id: addDialog
        title: "Dodaj kanał"
        preferredWidth: Kirigami.Units.gridUnit * 26
        standardButtons: Kirigami.Dialog.NoButton
        onOpened: {
            address.clear()
            invalid.visible = false
            address.forceActiveFocus()
        }
        function submit() {
            if (root.reader.addFeed(address.text)) {
                close()
                topics.focusList()
            } else {
                invalid.visible = true
                address.forceActiveFocus()
            }
        }
        QQC.TextField {
            id: address
            objectName: "address"
            Layout.fillWidth: true
            placeholderText: "Adres URL kanału RSS lub Atom"
            onAccepted: addDialog.submit()
        }
        QQC.Label {
            id: invalid
            visible: false
            text: "Podaj adres z http:// lub https://."
            color: Kirigami.Theme.negativeTextColor
        }
        customFooterActions: [
            Kirigami.Action {
                text: "Dodaj"
                icon.name: "list-add"
                onTriggered: addDialog.submit()
            },
            Kirigami.Action {
                text: "Anuluj"
                icon.name: "dialog-cancel"
                onTriggered: addDialog.close()
            }
        ]
    }
}
