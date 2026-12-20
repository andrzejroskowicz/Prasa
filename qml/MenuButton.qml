import QtQuick

IconButton {
    id: button
    required property var menu
    required property var reader
    objectName: "app-menu"
    text: reader.i18n("Main menu")
    icon.name: "application-menu"
    onClicked: menu.popup(button, 0, height)
}
