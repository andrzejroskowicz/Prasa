pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC
import org.kde.kirigami as Kirigami

Kirigami.PromptDialog {
    id: dialog
    required property var reader
    title: dialog.reader.i18n("Settings")
    preferredWidth: Kirigami.Units.gridUnit * 24
    standardButtons: Kirigami.Dialog.NoButton
    onAboutToShow: {
        const opts = reader.options
        startup.checked = opts.startup
        automatic.requested = opts.automatic
        background.requested = opts.background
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

    Option {
        id: startup
        objectName: "startup"
        text: dialog.reader.i18n("Refresh on startup")
    }
    Option {
        id: automatic
        objectName: "automatic"
        property bool requested
        text: dialog.reader.i18n("Refresh every 15 minutes")
        checked: requested || notifications.checked
        enabled: !notifications.checked
        onToggled: requested = checked
    }
    Kirigami.Separator { Layout.fillWidth: true }
    Option {
        id: notifications
        objectName: "notifications"
        text: dialog.reader.i18n("Notify me about new articles")
    }
    Option {
        id: background
        objectName: "background"
        property bool requested
        text: dialog.reader.i18n("Keep running after closing the window")
        checked: requested || notifications.checked
        enabled: !notifications.checked
        onToggled: requested = checked
    }
    QQC.Label {
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        Layout.preferredWidth: Kirigami.Units.gridUnit * 20
        Layout.margins: Kirigami.Units.largeSpacing
        wrapMode: Text.Wrap
        font: Kirigami.Theme.smallFont
        opacity: 0.85
        text: notifications.checked
              ? dialog.reader.i18n("You’ll get one notification per refresh, only when there are new articles.")
              : dialog.reader.i18n("When Prasa is running in the background, reopen it from the system tray or the application menu.")
    }
    customFooterActions: [
        Kirigami.Action {
            text: dialog.reader.i18n("Done")
            icon.name: "dialog-ok"
            onTriggered: {
                dialog.close()
                dialog.reader.setOptions(automatic.checked, startup.checked,
                                         notifications.checked, background.checked)
            }
        },
        Kirigami.Action {
            text: dialog.reader.i18n("Cancel")
            icon.name: "dialog-cancel"
            onTriggered: dialog.close()
        }
    ]
}
