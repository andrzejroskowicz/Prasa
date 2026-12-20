pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC
import org.kde.kirigami as Kirigami

Kirigami.PromptDialog {
    id: dialog
    required property var reader
    title: dialog.reader.i18n("Settings")
    preferredWidth: Kirigami.Units.gridUnit * 25
    x: Math.round((parent.width - width) / 2)
    standardButtons: Kirigami.Dialog.NoButton
    onAboutToShow: {
        const opts = reader.options
        startup.checked = opts.startup
        interval.currentIndex = opts.automatic ? reader.intervals.indexOf(opts.interval) + 1 : 0
        background.checked = opts.background
        notifications.checked = opts.notifications
    }

    component Option: QQC.SwitchDelegate {
        id: option
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        contentItem: QQC.Label {
            text: option.text
            wrapMode: Text.Wrap
            verticalAlignment: Text.AlignVCenter
            rightPadding: option.indicator.width + option.spacing
        }
    }

    component Section: Kirigami.Heading {
        Layout.topMargin: Kirigami.Units.smallSpacing
        level: 4
        font.weight: Font.DemiBold
        Layout.fillWidth: true
        Layout.leftMargin: Kirigami.Units.smallSpacing
    }
    component Hint: QQC.Label {
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        Layout.preferredWidth: Kirigami.Units.gridUnit * 20
        Layout.leftMargin: Kirigami.Units.largeSpacing
        Layout.rightMargin: Kirigami.Units.largeSpacing
        wrapMode: Text.Wrap
        Layout.bottomMargin: Kirigami.Units.smallSpacing
        font: Kirigami.Theme.smallFont
        opacity: 0.85
    }

    Section { text: dialog.reader.i18n("Feed refresh") }
    Option {
        id: startup
        objectName: "startup"
        text: dialog.reader.i18n("Refresh on startup")
    }
    RowLayout {
        Layout.fillWidth: true
        Layout.margins: Kirigami.Units.smallSpacing
        QQC.Label {
            id: intervalLabel
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            wrapMode: Text.Wrap
            text: dialog.reader.i18n("Automatic refresh")
        }
        QQC.ComboBox {
            id: interval
            objectName: "interval"
            Accessible.name: intervalLabel.text
            model: [dialog.reader.i18n("Off")].concat(dialog.reader.intervals.map(
                minutes => dialog.reader.i18n("Every %1 min").arg(minutes)))
            implicitContentWidthPolicy: QQC.ComboBox.WidestText
        }
    }
    Kirigami.Separator { Layout.fillWidth: true }
    Section { text: dialog.reader.i18n("Notifications") }
    Option {
        id: notifications
        objectName: "notifications"
        text: dialog.reader.i18n("Notify me about new articles")
    }
    Hint {
        text: dialog.reader.i18n("One notification per refresh, only when new articles arrive.")
    }
    Kirigami.Separator { Layout.fillWidth: true }
    Section { text: dialog.reader.i18n("Background activity") }
    Option {
        id: background
        objectName: "background"
        text: dialog.reader.i18n("Keep running after closing the window")
    }
    Hint {
        text: background.checked && interval.currentIndex === 0
              ? dialog.reader.i18n("Automatic refresh is off. You can refresh feeds from the system tray.")
              : dialog.reader.i18n("Use the system tray to reopen or quit Prasa while it runs in the background.")
    }
    customFooterActions: [
        Kirigami.Action {
            text: dialog.reader.i18n("Done")
            icon.name: "dialog-ok"
            onTriggered: {
                const automatic = interval.currentIndex > 0
                const minutes = automatic ? dialog.reader.intervals[interval.currentIndex - 1]
                                          : dialog.reader.options.interval
                dialog.reader.setOptions(automatic, startup.checked, notifications.checked,
                                         background.checked, minutes)
                dialog.close()
            }
        },
        Kirigami.Action {
            text: dialog.reader.i18n("Cancel")
            icon.name: "dialog-cancel"
            onTriggered: dialog.close()
        }
    ]
}
