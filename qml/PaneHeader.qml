import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

Rectangle {
    id: bar
    property string title
    property bool logo: false
    property var leadingAction: null
    default property alias buttons: row.data
    Layout.fillWidth: true
    implicitHeight: Math.max(Kirigami.Units.gridUnit * 3, row.implicitHeight + 2 * Kirigami.Units.smallSpacing)
    Kirigami.Theme.colorSet: Kirigami.Theme.Header
    Kirigami.Theme.colorGroup: Window.active ? Kirigami.Theme.Active : Kirigami.Theme.Inactive
    Kirigami.Theme.inherit: false
    color: Kirigami.Theme.backgroundColor

    RowLayout {
        id: row
        anchors.fill: parent
        anchors.leftMargin: Kirigami.Units.largeSpacing * 1.5
        anchors.rightMargin: Kirigami.Units.largeSpacing
        spacing: Kirigami.Units.smallSpacing
        IconButton {
            objectName: "leading-" + bar.title
            visible: !!bar.leadingAction
            action: bar.leadingAction
        }
        Image {
            visible: bar.logo
            source: "../Prasa.png"
            Layout.preferredHeight: Kirigami.Units.iconSizes.smallMedium
            Layout.preferredWidth: Layout.preferredHeight
            Layout.rightMargin: Kirigami.Units.smallSpacing
            mipmap: true
        }
        Kirigami.Heading {
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            level: bar.logo ? 2 : 3
            text: bar.title
            textFormat: Text.PlainText
            elide: Text.ElideRight
            maximumLineCount: 1
            font.weight: Font.DemiBold
        }
    }
    Kirigami.Separator { anchors.bottom: parent.bottom; width: parent.width }
}
