pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls as QQC
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

Rectangle {
    id: pane
    required property var reader
    required property var sidebarAction
    required property var refreshAction
    required property var appMenu
    property bool showRefresh
    property bool showMenu
    signal opened()
    readonly property var icons: reader.icons
    Kirigami.Theme.colorSet: Kirigami.Theme.View
    Kirigami.Theme.inherit: false
    color: Kirigami.Theme.backgroundColor

    function focusList() { list.forceActiveFocus() }
    function find() {
        search.visible = true
        search.forceActiveFocus()
        search.selectAll()
    }
    function closeSearch() {
        search.clear()
        search.visible = false
        focusList()
    }
    function move(step) {
        if (list.count > 0) {
            reader.select(Math.max(0, Math.min(list.count - 1, reader.selected + step)))
            list.positionViewAtIndex(reader.selected, ListView.Contain)
        }
    }
    Connections {
        target: pane.reader
        function onViewChanged() {
            if (!pane.reader.view.query && search.text.trim())
                search.clear()
        }
        function onSelectionChanged() {
            if (pane.reader.selected >= 0)
                list.positionViewAtIndex(pane.reader.selected, ListView.Contain)
        }
    }
    Shortcut { sequence: "Escape"; enabled: search.visible && pane.visible; onActivated: pane.closeSearch() }
    ColumnLayout {
        anchors.fill: parent
        spacing: 0
        PaneHeader {
            title: pane.reader.view.title
            leadingAction: pane.sidebarAction
            IconButton { visible: pane.showRefresh; action: pane.refreshAction }
            MenuButton { visible: pane.showMenu; menu: pane.appMenu; reader: pane.reader }
            IconButton {
                text: pane.reader.i18n("Search titles (Ctrl+F)")
                icon.name: "edit-find"
                onClicked: search.visible ? pane.closeSearch() : pane.find()
            }
        }
        Kirigami.SearchField {
            id: search
            objectName: "search"
            autoAccept: false
            visible: false
            Layout.fillWidth: true
            Layout.margins: Kirigami.Units.smallSpacing
            placeholderText: pane.reader.i18n("Search titles…")
            onTextChanged: {
                if (text.trim() !== pane.reader.view.query)
                    pane.reader.search(text)
            }
            onAccepted: {
                // The Kirigami clear button also emits accepted.
                if (!text.trim() || list.count === 0)
                    return
                pane.focusList()
                pane.reader.select(0)
                pane.opened()
            }
        }
        ListView {
            id: list
            objectName: "topics"
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            model: pane.reader.topicModel
            currentIndex: pane.reader.selected
            keyNavigationEnabled: false
            Keys.onUpPressed: pane.move(-1)
            Keys.onDownPressed: pane.move(1)
            Keys.onReturnPressed: if (pane.reader.story.link) pane.reader.openLink(pane.reader.story.link)
            QQC.ScrollBar.vertical: QQC.ScrollBar {}
            ArticleWheel { target: list }
            delegate: QQC.ItemDelegate {
                id: topic
                required property var entry
                required property int index
                objectName: "topic-" + index
                width: list.width
                height: 2 * titleMetrics.lineSpacing + meta.implicitHeight + 4 * Kirigami.Units.largeSpacing
                padding: Kirigami.Units.largeSpacing * 1.6
                leftPadding: Kirigami.Units.largeSpacing * 2.8
                rightPadding: Kirigami.Units.largeSpacing * 3.2
                highlighted: pane.reader.selected === index
                readonly property color ink: Kirigami.Theme.textColor
                background: Rectangle {
                    anchors.fill: parent
                    color: Qt.alpha(Kirigami.Theme.highlightColor, topic.highlighted ? 0.21 : topic.hovered ? 0.09 : 0)
                    Rectangle {
                        visible: topic.highlighted
                        height: parent.height
                        width: Kirigami.Units.smallSpacing * 0.75
                        color: Kirigami.Theme.highlightColor
                    }
                }
                text: entry.title
                onClicked: {
                    pane.reader.select(index)
                    pane.focusList()
                    pane.opened()
                }
                QQC.ToolTip.text: entry.title
                QQC.ToolTip.delay: Kirigami.Units.toolTipDelay
                QQC.ToolTip.visible: hovered && title.truncated
                contentItem: ColumnLayout {
                    spacing: Kirigami.Units.smallSpacing
                    RowLayout {
                        id: meta
                        Layout.fillWidth: true
                        Image {
                            source: pane.icons[topic.entry.feed] || ""
                            visible: status === Image.Ready
                            asynchronous: true
                            fillMode: Image.PreserveAspectFit
                            mipmap: true
                            Layout.preferredWidth: Kirigami.Units.iconSizes.small
                            Layout.preferredHeight: Layout.preferredWidth
                        }
                        QQC.Label {
                            text: topic.entry.name
                            textFormat: Text.PlainText
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            font: Kirigami.Theme.smallFont
                            color: topic.entry.seen ? topic.ink : Kirigami.Theme.linkColor
                            opacity: topic.entry.seen ? 0.85 : 1
                        }
                        Kirigami.Icon {
                            visible: !!topic.entry.saved
                            source: "bookmarks-bookmarked"
                            implicitWidth: Kirigami.Units.iconSizes.small
                            implicitHeight: implicitWidth
                        }
                        QQC.Label {
                            text: topic.entry.stamp
                            font: Kirigami.Theme.smallFont
                            color: topic.ink
                            opacity: 0.75
                        }
                    }
                    QQC.Label {
                        id: title
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.minimumWidth: 0
                        text: topic.entry.title
                        textFormat: Text.PlainText
                        wrapMode: Text.Wrap
                        maximumLineCount: 2
                        elide: Text.ElideRight
                        verticalAlignment: Text.AlignTop
                        font.weight: topic.entry.seen ? Font.Normal : Font.DemiBold
                        font.pointSize: Kirigami.Theme.defaultFont.pointSize * 1.12
                        color: topic.ink
                        opacity: topic.entry.seen && !topic.highlighted ? 0.8 : 1
                        FontMetrics { id: titleMetrics; font: title.font }
                    }
                }
                Rectangle {
                    visible: !topic.entry.seen
                    x: (topic.leftPadding - width) / 2
                    y: topic.topPadding + (meta.implicitHeight - height) / 2
                    width: Kirigami.Units.smallSpacing * 1.6
                    height: width
                    radius: width / 2
                    color: Kirigami.Theme.highlightColor
                }
                Kirigami.Separator {
                    anchors.bottom: parent.bottom
                    anchors.right: parent.right
                    width: parent.width - topic.leftPadding
                    visible: !topic.highlighted
                }
            }
            Kirigami.PlaceholderMessage {
                anchors.centerIn: parent
                width: parent.width - 4 * Kirigami.Units.largeSpacing
                visible: list.count === 0
                text: {
                    const v = pane.reader.view
                    if (v.empty) return pane.reader.i18n("No feeds")
                    if (v.query) return pane.reader.i18n("No matching titles")
                    if (pane.reader.busy) return pane.reader.i18n("Fetching articles…")
                    if (v.error) return pane.reader.i18n("Refresh failed")
                    if (v.filter === "unread") return pane.reader.i18n("All caught up")
                    if (v.filter === "saved") return pane.reader.i18n("No saved articles")
                    return pane.reader.i18n("No articles")
                }
                explanation: pane.reader.view.error
                helpfulAction: pane.reader.view.empty && pane.showRefresh ? pane.sidebarAction : null
            }
        }
        Kirigami.Separator { Layout.fillWidth: true }
        RowLayout {
            Layout.fillWidth: true
            spacing: 0
            FilterButton {
                value: "all"
                text: pane.reader.i18n("All")
                icon.name: "view-list-details"
            }
            FilterButton {
                value: "unread"
                text: pane.reader.i18n("Unread")
                icon.name: "mail-unread"
            }
            FilterButton {
                value: "saved"
                text: pane.reader.i18n("Saved")
                icon.name: "bookmarks"
            }
        }
    }

    component FilterButton: QQC.ToolButton {
        id: filter
        required property string value
        readonly property bool active: pane.reader.view.filter === value
        objectName: "filter-" + value
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        Layout.preferredWidth: Math.max(70, implicitWidth)
        display: QQC.AbstractButton.TextUnderIcon
        font: Kirigami.Theme.smallFont
        icon.width: Kirigami.Units.iconSizes.smallMedium
        icon.height: Kirigami.Units.iconSizes.smallMedium
        Rectangle {
            anchors.fill: parent
            visible: filter.active
            color: Qt.alpha(Kirigami.Theme.highlightColor, 0.13)
            Rectangle {
                width: parent.width
                height: 2
                color: Kirigami.Theme.highlightColor
            }
        }
        Accessible.selected: active
        onClicked: {
            pane.reader.changeFilter(value)
            pane.focusList()
        }
        Rectangle {
            visible: filter.value === "unread" && pane.reader.view.unread > 0
            anchors.left: parent.horizontalCenter
            anchors.leftMargin: Kirigami.Units.iconSizes.small / 2
            y: Kirigami.Units.smallSpacing
            width: Math.max(height, badge.implicitWidth + Kirigami.Units.smallSpacing * 2)
            height: badge.implicitHeight + 2
            radius: height / 2
            color: Kirigami.Theme.highlightColor
            QQC.Label {
                id: badge
                anchors.centerIn: parent
                text: pane.reader.view.unread > 99 ? "99+" : pane.reader.view.unread
                font: Kirigami.Theme.smallFont
                color: Kirigami.Theme.highlightedTextColor
            }
        }
        function showContext() {
            if (value !== "saved") markMenu.popup(filter)
        }
        onPressAndHold: showContext()
        TapHandler {
            acceptedButtons: Qt.RightButton
            onTapped: filter.showContext()
        }
    }
    QQC.Menu {
        id: markMenu
        QQC.MenuItem {
            objectName: "mark-read"
            text: pane.reader.i18n("Mark All as Read")
            icon.name: "mail-mark-read"
            enabled: pane.reader.view.unread > 0
            onTriggered: pane.reader.markRead(pane.reader.view.scope)
        }
    }
}
