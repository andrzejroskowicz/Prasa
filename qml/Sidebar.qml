pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC
import org.kde.kirigami as Kirigami

Rectangle {
    id: side
    required property var reader
    required property var addAction
    required property var refreshAction
    required property var importAction
    required property var exportAction
    required property var settingsAction
    readonly property var icons: reader.icons
    signal chosen()
    Kirigami.Theme.colorSet: Kirigami.Theme.Window
    Kirigami.Theme.inherit: false
    color: Kirigami.Theme.backgroundColor

    component Channel: QQC.ItemDelegate {
        id: channel
        required property string scope
        required property string title
        required property string glyph
        property int count: 0
        property string favicon: ""
        property string error: ""
        property string url: ""
        objectName: "scope-" + scope
        width: parent.width
        implicitHeight: Math.max(Kirigami.Units.gridUnit * 2.25, contentItem.implicitHeight + 12)
        leftPadding: Kirigami.Units.largeSpacing * 1.5
        rightPadding: Kirigami.Units.largeSpacing
        text: title
        highlighted: side.reader.view.scope === scope
        onClicked: {
            side.reader.changeScope(scope)
            side.chosen()
        }
        QQC.ToolTip.visible: hovered && (error !== "" || url !== "") && !context.visible
        QQC.ToolTip.text: error || url
        QQC.ToolTip.delay: Kirigami.Units.toolTipDelay
        contentItem: RowLayout {
            spacing: Kirigami.Units.largeSpacing
            Item {
                implicitWidth: Kirigami.Units.iconSizes.smallMedium
                implicitHeight: implicitWidth
                Image {
                    id: favicon
                    objectName: "favicon-" + channel.scope
                    anchors.fill: parent
                    source: channel.favicon
                    asynchronous: true
                    fillMode: Image.PreserveAspectFit
                    mipmap: true
                    visible: !channel.error && status === Image.Ready
                }
                Kirigami.Icon {
                    anchors.fill: parent
                    visible: !favicon.visible && (!!channel.error || !channel.url)
                    source: channel.error ? "dialog-warning" : channel.glyph
                    selected: channel.highlighted
                }
                Rectangle {
                    anchors.fill: parent
                    visible: !favicon.visible && !channel.error && !!channel.url
                    radius: Kirigami.Units.smallSpacing
                    color: Qt.hsla((Number(channel.scope) * 0.618) % 1, 0.49, 0.36, 1)
                    QQC.Label {
                        anchors.centerIn: parent
                        color: "white"
                        font.bold: true
                        font.pixelSize: parent.height * 0.65
                        text: channel.title.trim().slice(0, 1).toUpperCase()
                    }
                }
            }
            QQC.Label {
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                text: channel.title
                textFormat: Text.PlainText
                elide: Text.ElideRight
                font.weight: channel.highlighted ? Font.DemiBold : Font.Normal
                color: channel.highlighted ? Kirigami.Theme.highlightedTextColor : Kirigami.Theme.textColor
            }
            Rectangle {
                visible: channel.count > 0
                implicitHeight: badge.implicitHeight + Kirigami.Units.smallSpacing
                implicitWidth: Math.max(implicitHeight, badge.implicitWidth + Kirigami.Units.largeSpacing)
                radius: height / 2
                color: Qt.alpha(badge.color, 0.14)
                QQC.Label {
                    id: badge
                    anchors.centerIn: parent
                    text: channel.count
                    font: Kirigami.Theme.smallFont
                    color: channel.highlighted ? Kirigami.Theme.highlightedTextColor : Kirigami.Theme.textColor
                }
            }
        }
        function showContext(position) {
            if (scope === "saved") return
            context.scope = scope
            context.feedTitle = title
            context.hasUnread = scope === "all" ? side.reader.view.unread > 0 : count > 0
            context.popup(channel, position)
        }
        onPressAndHold: showContext(Qt.point(width / 2, height / 2))
        TapHandler {
            acceptedButtons: Qt.RightButton
            onTapped: point => channel.showContext(point.position)
        }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0
        PaneHeader {
            title: "Prasa"
            logo: true
            IconButton { objectName: "refresh"; action: side.refreshAction }
            IconButton { objectName: "settings"; action: side.settingsAction }
        }
        Column {
            Layout.topMargin: Kirigami.Units.smallSpacing
            Layout.fillWidth: true
            Channel { scope: "all"; title: side.reader.i18n("All Articles"); glyph: "view-list-details" }
            Channel { scope: "unread"; title: side.reader.i18n("Unread"); glyph: "mail-unread"; count: side.reader.view.unread }
            Channel { scope: "saved"; title: side.reader.i18n("Saved"); glyph: "bookmarks" }
        }
        RowLayout {
            Layout.fillWidth: true
            Layout.topMargin: Kirigami.Units.largeSpacing
            Layout.leftMargin: Kirigami.Units.largeSpacing * 1.5
            Layout.rightMargin: Kirigami.Units.largeSpacing
            Kirigami.Heading {
                text: side.reader.i18n("Feeds")
                level: 4
                font.weight: Font.DemiBold
                Layout.fillWidth: true
            }
            IconButton { objectName: "add"; action: side.addAction }
        }
        ListView {
            id: feeds
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            currentIndex: -1
            boundsBehavior: Flickable.StopAtBounds
            model: side.reader.channelModel
            QQC.ScrollBar.vertical: QQC.ScrollBar {}
            delegate: Channel {
                required property var entry
                width: feeds.width
                scope: String(entry.id)
                title: entry.name
                count: entry.unread
                error: entry.error
                url: entry.url
                glyph: "view-pim-news"
                favicon: side.icons[scope] || ""
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Layout.margins: Kirigami.Units.smallSpacing
            Layout.alignment: Qt.AlignHCenter
            visible: side.height > 420 && side.reader.progress.length > 0
            QQC.BusyIndicator {
                running: side.reader.busy
                visible: running
                Layout.preferredWidth: Kirigami.Units.iconSizes.small
                Layout.preferredHeight: Layout.preferredWidth
            }
            QQC.Label {
                text: side.reader.progress
                font: Kirigami.Theme.smallFont
                opacity: 0.8
                Layout.alignment: Qt.AlignHCenter
            }
        }
        Kirigami.Separator { Layout.fillWidth: true }
        Kirigami.Heading {
            visible: files.compact && side.height > 420
            text: "OPML"
            level: 4
            font.weight: Font.DemiBold
            Layout.leftMargin: Kirigami.Units.largeSpacing * 1.5
            Layout.topMargin: Kirigami.Units.largeSpacing
        }
        RowLayout {
            id: files
            readonly property real buttonWidth: (side.width - 2 * Kirigami.Units.largeSpacing - spacing) / 2
            readonly property bool compact: buttonWidth < labelSize.advanceWidth + 12
            Layout.fillWidth: true
            Layout.margins: Kirigami.Units.largeSpacing
            spacing: Kirigami.Units.smallSpacing
            TextMetrics {
                id: labelSize
                text: side.exportAction.text
                font: Kirigami.Theme.smallFont
            }
            component FileButton: QQC.Button {
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                Layout.preferredWidth: 1
                required property string shortText
                text: files.compact ? shortText : action.text
                Accessible.name: action.text
                display: files.buttonWidth >= labelSize.advanceWidth + (files.compact ? -6 : 40)
                         ? QQC.AbstractButton.TextBesideIcon : QQC.AbstractButton.TextOnly
                font: Kirigami.Theme.smallFont
                QQC.ToolTip.visible: hovered
                QQC.ToolTip.text: action.text + " (" + action.shortcut + ")"
                QQC.ToolTip.delay: Kirigami.Units.toolTipDelay
            }
            FileButton { objectName: "import"; action: side.importAction; shortText: side.reader.i18n("Import") }
            FileButton { objectName: "export"; action: side.exportAction; shortText: side.reader.i18n("Export") }
        }
    }
    QQC.Menu {
        id: context
        objectName: "feed-menu"
        property string scope
        property string feedTitle
        property bool hasUnread
        readonly property bool singleFeed: Number(scope) > 0
        QQC.MenuItem {
            objectName: "mark-read"
            text: side.reader.i18n("Mark All as Read")
            icon.name: "mail-mark-read"
            enabled: context.hasUnread
            onTriggered: side.reader.markRead(context.scope)
        }
        QQC.MenuSeparator { visible: context.singleFeed; height: visible ? implicitHeight : 0 }
        QQC.MenuItem {
            text: side.reader.i18n("Remove Feed…")
            icon.name: "edit-delete"
            visible: context.singleFeed
            height: visible ? implicitHeight : 0
            onTriggered: removeDialog.open()
        }
    }
    Kirigami.PromptDialog {
        id: removeDialog
        title: side.reader.i18n("Remove Feed")
        subtitle: side.reader.i18n("Remove “%1” and all its articles?").arg(context.feedTitle)
        standardButtons: Kirigami.Dialog.NoButton
        customFooterActions: [
            Kirigami.Action {
                text: side.reader.i18n("Remove")
                icon.name: "edit-delete"
                onTriggered: {
                    side.reader.removeFeed(Number(context.scope))
                    removeDialog.close()
                }
            },
            Kirigami.Action {
                text: side.reader.i18n("Cancel")
                icon.name: "dialog-cancel"
                onTriggered: removeDialog.close()
            }
        ]
    }
}
