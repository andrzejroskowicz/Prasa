pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC
import org.kde.kirigami as Kirigami

Kirigami.PromptDialog {
    id: dialog
    required property var reader
    title: "Ustawienia"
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
        text: "Odświeżaj przy uruchomieniu"
    }
    Option {
        id: automatic
        objectName: "automatic"
        property bool requested
        text: "Odświeżaj co 15 minut"
        checked: requested || notifications.checked
        enabled: !notifications.checked
        onToggled: requested = checked
    }
    Kirigami.Separator { Layout.fillWidth: true }
    Option {
        id: notifications
        objectName: "notifications"
        text: "Powiadamiaj o nowych artykułach"
    }
    Option {
        id: background
        objectName: "background"
        property bool requested
        text: "Po zamknięciu działaj w tle"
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
              ? "Jedno powiadomienie po odświeżeniu, tylko gdy są nowe artykuły."
              : "Gdy Prasa działa w tle, okno przywrócisz z zasobnika lub z menu aplikacji."
    }
    customFooterActions: [
        Kirigami.Action {
            text: "Gotowe"
            icon.name: "dialog-ok"
            onTriggered: {
                dialog.close()
                dialog.reader.setOptions(automatic.checked, startup.checked,
                                         notifications.checked, background.checked)
            }
        },
        Kirigami.Action {
            text: "Anuluj"
            icon.name: "dialog-cancel"
            onTriggered: dialog.close()
        }
    ]
}
