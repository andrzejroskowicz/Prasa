pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC
import org.kde.kirigami as Kirigami

Rectangle {
    id: preview
    required property var reader
    required property var addAction
    property var backAction
    readonly property var story: reader.story
    readonly property int articleId: story.id || 0
    onArticleIdChanged: {
        scroll.stopScrolling()
        scroll.contentY = 0
    }
    Kirigami.Theme.colorSet: Kirigami.Theme.View
    Kirigami.Theme.inherit: false
    color: Kirigami.Theme.backgroundColor

    ColumnLayout {
        anchors.fill: parent
        spacing: 0
        PaneHeader {
            title: preview.reader.i18n("Preview")
            leadingAction: preview.backAction
            IconButton {
                objectName: "bookmark"
                text: preview.story.saved ? preview.reader.i18n("Remove from Saved (Ctrl+D)") : preview.reader.i18n("Save Article (Ctrl+D)")
                enabled: preview.articleId !== 0
                icon.name: preview.story.saved ? "bookmarks-bookmarked" : "bookmark-new"
                onClicked: preview.reader.toggleSaved()
            }
            IconButton {
                text: preview.reader.i18n("Open in Browser")
                enabled: !!preview.story.link
                icon.name: "internet-web-browser"
                onClicked: preview.reader.openLink(preview.story.link)
            }
        }
        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Kirigami.PlaceholderMessage {
                anchors.centerIn: parent
                width: parent.width - Kirigami.Units.gridUnit * 4
                visible: !preview.articleId
                icon.name: preview.reader.view.empty ? "view-pim-news" : "document-preview"
                text: preview.reader.view.empty ? preview.reader.i18n("Welcome to Prasa") : preview.reader.i18n("Select an article")
                explanation: preview.reader.view.empty
                             ? preview.reader.i18n("Enter an RSS or Atom feed URL or import an OPML file.")
                             : preview.reader.i18n("Click a title in the list or use the ↑ and ↓ keys.")
                helpfulAction: preview.reader.view.empty ? preview.addAction : null
            }
            Flickable {
                id: scroll
                objectName: "preview"
                anchors.fill: parent
                clip: true
                visible: !!preview.articleId
                boundsBehavior: Flickable.StopAtBounds
                contentWidth: width
                contentHeight: article.implicitHeight + 2 * article.y
                function stopScrolling() {
                    glide.stop()
                    cancelFlick()
                }

                onMovementStarted: glide.stop()
                onHeightChanged: glide.stop()
                onContentHeightChanged: glide.stop()
                onVisibleChanged: if (!visible) stopScrolling()
                QQC.ScrollBar.vertical: QQC.ScrollBar {
                    onPressedChanged: if (pressed) scroll.stopScrolling()
                }

                NumberAnimation {
                    id: glide
                    target: scroll
                    property: "contentY"
                    duration: Kirigami.Units.shortDuration
                    easing.type: Easing.OutCubic
                }

                WheelHandler {
                    target: null
                    acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
                    onWheel: event => {
                        const pixels = event.pixelDelta.y
                        const angle = event.angleDelta.y
                        if (!pixels && !angle) {
                            event.accepted = false
                            return
                        }
                        // Accumulate wheel ticks against the destination, not the current frame.
                        const step = Math.min(scroll.height * 0.85,
                                              2 * Kirigami.Units.gridUnit * Qt.styleHints.wheelScrollLines)
                        const delta = pixels || angle * step / 120
                        const continuing = glide.running && (glide.to - scroll.contentY) * delta < 0
                        const start = continuing && !pixels ? glide.to : scroll.contentY
                        const end = Math.max(0, Math.min(scroll.contentHeight - scroll.height, start - delta))
                        scroll.stopScrolling()
                        if (pixels || Kirigami.Units.shortDuration === 0) {
                            scroll.contentY = end
                        } else {
                            glide.to = end
                            glide.start()
                        }
                        event.accepted = true
                    }
                }
                ColumnLayout {
                    id: article
                    y: Kirigami.Units.gridUnit * (scroll.width < 460 ? 0.9 : 1.5)
                    width: Math.min(scroll.width - 2 * y, Kirigami.Units.gridUnit * 42)
                    anchors.horizontalCenter: parent.horizontalCenter
                    spacing: Kirigami.Units.largeSpacing
                    QQC.Label {
                        Layout.fillWidth: true
                        text: preview.story.name || ""
                        textFormat: Text.PlainText
                        font.weight: Font.DemiBold
                        color: Kirigami.Theme.linkColor
                        wrapMode: Text.Wrap
                    }
                    Kirigami.Heading {
                        id: headline
                        objectName: "headline"
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        text: preview.story.title || ""
                        textFormat: Text.PlainText
                        wrapMode: Text.Wrap
                        level: 1
                        font.weight: Font.Bold
                        font.pointSize: Kirigami.Theme.defaultFont.pointSize * 1.8
                        font.underline: clickTitle.containsMouse
                        Accessible.role: Accessible.Link
                        Accessible.onPressAction: if (preview.story.link) preview.reader.openLink(preview.story.link)
                        MouseArea {
                            id: clickTitle
                            anchors.fill: parent
                            enabled: !!preview.story.link
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            acceptedButtons: Qt.LeftButton
                            onClicked: preview.reader.openLink(preview.story.link)
                        }
                    }
                    QQC.Label {
                        Layout.fillWidth: true
                        text: (preview.story.author ? preview.story.author + "  ·  " : "") + (preview.story.date || "")
                        textFormat: Text.PlainText
                        wrapMode: Text.Wrap
                        opacity: 0.72
                        font: Kirigami.Theme.smallFont
                    }
                    Kirigami.Separator {
                        Layout.fillWidth: true
                        Layout.topMargin: Kirigami.Units.largeSpacing
                        Layout.bottomMargin: Kirigami.Units.largeSpacing
                    }
                    TextEdit {
                        id: body
                        objectName: "body"
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        readOnly: true
                        selectByMouse: true
                        wrapMode: TextEdit.Wrap
                        textFormat: TextEdit.RichText
                        color: Kirigami.Theme.textColor
                        selectionColor: Kirigami.Theme.highlightColor
                        selectedTextColor: Kirigami.Theme.highlightedTextColor
                        font.pointSize: Kirigami.Theme.defaultFont.pointSize * 1.2
                        text: "<style>a {color:" + Kirigami.Theme.linkColor + "} p {line-height:145%}</style>"
                              + (preview.story.body || preview.reader.i18n("This feed does not include the article text."))
                        onLinkActivated: link => preview.reader.openLink(link)
                        HoverHandler { cursorShape: body.hoveredLink ? Qt.PointingHandCursor : Qt.IBeamCursor }
                    }
                }
            }
        }
    }
}
