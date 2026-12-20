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
    minimumWidth: 320
    minimumHeight: 340
    readonly property bool single: width < 650
    readonly property bool compact: width < 850
    readonly property bool docked: !compact && !preferences.sidebarHidden
    property bool reading: false
    readonly property bool articlePage: single && reading && reader.selected >= 0
    onCompactChanged: if (!compact) drawer.close()
    onSingleChanged: reading = single && reader.selected >= 0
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
        property bool sidebarHidden: false
    }
    onClosing: close => {
        if (visibility === Window.Windowed) {
            preferences.windowWidth = width
            preferences.windowHeight = height
        }
        if (!single)
            preferences.panes = split.saveState()
        if (reader.hideOnClose()) {
            close.accepted = false
            root.hide()
        }
    }
    Connections {
        target: root.reader
        function onMessage(text) { root.showPassiveNotification(text) }
    }
    Kirigami.Action {
        id: addFeedAction
        text: root.reader.i18n("Add Feed")
        icon.name: "list-add"
        shortcut: "Ctrl+N"
        onTriggered: {
            drawer.close()
            addDialog.open()
        }
    }
    Kirigami.Action {
        id: opmlAction
        text: root.reader.i18n("Import OPML")
        icon.name: "document-import"
        shortcut: "Ctrl+O"
        onTriggered: {
            drawer.close()
            opml.open()
        }
    }
    Kirigami.Action {
        id: exportOpmlAction
        text: root.reader.i18n("Export OPML")
        icon.name: "document-export"
        shortcut: "Ctrl+Shift+S"
        enabled: !root.reader.view.empty
        onTriggered: {
            drawer.close()
            saveOpml.open()
        }
    }
    Kirigami.Action {
        id: reloadAction
        text: root.reader.i18n("Refresh All Feeds")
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
    function showList() {
        reading = false
        drawer.close()
        topics.focusList()
    }
    Kirigami.Action {
        id: sidebarCommand
        text: root.docked ? root.reader.i18n("Hide Feeds") : root.reader.i18n("Show Feeds")
        icon.name: root.docked ? "sidebar-collapse-left" : "sidebar-expand-left"
        shortcut: "F9"
        onTriggered: {
            if (root.compact)
                drawer.opened ? drawer.close() : drawer.open()
            else {
                preferences.sidebarHidden = !preferences.sidebarHidden
                topics.focusList()
            }
        }
    }
    Kirigami.Action {
        id: settingsCommand
        text: root.reader.i18n("Settings")
        icon.name: "configure"
        shortcut: "Ctrl+,"
        onTriggered: {
            drawer.close()
            options.open()
        }
    }
    Kirigami.Action {
        id: backCommand
        text: root.reader.i18n("Back to List")
        icon.name: "go-previous"
        onTriggered: root.showList()
    }
    Shortcut {
        sequences: ["Alt+Left", "Esc", "Back"]
        enabled: root.articlePage && !drawer.visible && !options.visible && !addDialog.visible
        onActivated: root.showList()
    }
    Shortcut { sequence: "Ctrl+Q"; onActivated: root.reader.quit() }
    Shortcut { sequence: "Ctrl+F"; onActivated: { root.showList(); topics.find() } }
    Shortcut { sequence: "Ctrl+D"; onActivated: root.reader.toggleSaved() }

    readonly property QQC.Menu mainMenu: QQC.Menu {
        QQC.MenuItem { objectName: "import"; action: opmlAction }
        QQC.MenuItem { objectName: "export"; action: exportOpmlAction }
        QQC.MenuSeparator {}
        QQC.MenuItem { objectName: "settings"; action: settingsCommand }
        QQC.MenuItem {
            objectName: "about"
            text: root.reader.i18n("About Prasa")
            icon.name: "help-about"
            onTriggered: {
                drawer.close()
                about.open()
            }
        }
    }
    Kirigami.PromptDialog {
        id: about
        title: root.reader.i18n("About Prasa")
        standardButtons: Kirigami.Dialog.Close
        preferredWidth: Kirigami.Units.gridUnit * 22
        Image {
            source: "../Prasa.png"
            Layout.alignment: Qt.AlignHCenter
            Layout.preferredHeight: Kirigami.Units.iconSizes.huge
            Layout.preferredWidth: Layout.preferredHeight
            mipmap: true
        }
        QQC.Label {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            horizontalAlignment: Text.AlignHCenter
            text: root.reader.i18n("A lightweight RSS and Atom reader for KDE Plasma, built with Qt and Kirigami.")
        }
        QQC.Button {
            objectName: "project-page"
            Layout.alignment: Qt.AlignHCenter
            icon.name: "internet-web-browser"
            text: root.reader.i18n("Prasa on GitHub")
            onClicked: root.reader.openLink("https://github.com/andrzejroskowicz/Prasa")
        }
    }
    Preferences {
        id: options
        reader: root.reader
    }

    Component {
        id: channels
        Sidebar {
            objectName: "channels"
            reader: root.reader
            addAction: addFeedAction
            refreshAction: reloadAction
            appMenu: root.mainMenu
            onChosen: root.showList()
        }
    }
    QQC.Drawer {
        id: drawer
        height: root.height
        width: Math.min(root.width - 36, Kirigami.Units.gridUnit * 17)
        interactive: root.compact
        edge: Qt.LeftEdge
        contentItem: Loader {
            active: root.compact
            sourceComponent: channels
        }
    }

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
            Loader {
                QQC.SplitView.preferredWidth: 250
                QQC.SplitView.minimumWidth: 190
                visible: root.docked
                active: root.docked
                sourceComponent: channels
            }
            Topics {
                id: topics
                visible: !root.articlePage
                sidebarAction: sidebarCommand
                refreshAction: reloadAction
                showRefresh: !root.docked
                appMenu: root.mainMenu
                showMenu: !root.docked && !root.compact
                onOpened: root.reading = true
                QQC.SplitView.fillWidth: root.single
                QQC.SplitView.preferredWidth: 365
                QQC.SplitView.minimumWidth: 270
                reader: root.reader
            }
            Preview {
                objectName: "article-pane"
                visible: !root.single || root.articlePage
                backAction: root.single ? backCommand : null
                QQC.SplitView.fillWidth: !root.single || root.articlePage
                QQC.SplitView.minimumWidth: root.single ? 0 : 340
                reader: root.reader
                addAction: addFeedAction
            }
        }
    }

    Dialogs.FileDialog {
        id: opml
        objectName: "opml"
        title: root.reader.i18n("Import OPML")
        nameFilters: [root.reader.i18n("OPML files") + " (*.opml *.xml *.OPML *.XML)", root.reader.i18n("All files") + " (*)"]
        onAccepted: {
            root.reader.importOpml(selectedFile)
            root.showList()
        }
    }
    Dialogs.FileDialog {
        id: saveOpml
        objectName: "save-opml"
        title: root.reader.i18n("Export OPML")
        fileMode: Dialogs.FileDialog.SaveFile
        nameFilters: [root.reader.i18n("OPML file") + " (*.opml)"]
        defaultSuffix: "opml"
        selectedFile: StandardPaths.writableLocation(StandardPaths.DocumentsLocation) + "/Prasa.opml"
        onAccepted: root.reader.exportOpml(selectedFile)
    }
    Kirigami.PromptDialog {
        id: addDialog
        title: root.reader.i18n("Add Feed")
        preferredWidth: Kirigami.Units.gridUnit * 26
        standardButtons: Kirigami.Dialog.NoButton
        onOpened: {
            address.clear()
            choices.model = []
            invalid.text = ""
            address.forceActiveFocus()
        }
        onAboutToHide: root.reader.cancelAdd()
        function submit() {
            if (root.reader.adding) return
            invalid.text = ""
            const url = choices.count ? choices.currentValue : address.text
            if (!root.reader.addFeed(url, !choices.count)) {
                invalid.text = root.reader.i18n("Enter an HTTP or HTTPS URL.")
                address.forceActiveFocus()
            }
        }
        Connections {
            target: root.reader
            function onFeedChoices(feeds) {
                choices.model = feeds
                choices.currentIndex = 0
                choices.forceActiveFocus()
            }
            function onAddFinished(error) {
                if (error) {
                    invalid.text = error
                    address.forceActiveFocus()
                } else {
                    addDialog.close()
                    root.showList()
                    topics.focusList()
                }
            }
        }
        QQC.TextField {
            id: address
            objectName: "address"
            Layout.fillWidth: true
            readOnly: root.reader.adding
            placeholderText: root.reader.i18n("Website or feed URL")
            onTextChanged: {
                choices.model = []
                invalid.text = ""
            }
            onAccepted: addDialog.submit()
        }
        QQC.Label {
            visible: choices.count > 0
            text: root.reader.i18n("Choose a feed")
        }
        QQC.ComboBox {
            id: choices
            objectName: "feed-choices"
            visible: count > 0
            enabled: !root.reader.adding
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            textRole: "name"
            valueRole: "url"
            onActivated: invalid.text = ""
        }
        QQC.Label {
            visible: root.reader.adding
            text: root.reader.i18n("Checking feed…")
        }
        QQC.Label {
            id: invalid
            objectName: "add-error"
            Layout.fillWidth: true
            visible: text.length > 0
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            color: Kirigami.Theme.negativeTextColor
        }
        customFooterActions: [
            Kirigami.Action {
                text: root.reader.i18n("Add")
                icon.name: "list-add"
                enabled: !root.reader.adding
                onTriggered: addDialog.submit()
            },
            Kirigami.Action {
                text: root.reader.i18n("Cancel")
                icon.name: "dialog-cancel"
                onTriggered: addDialog.close()
            }
        ]
    }
}
