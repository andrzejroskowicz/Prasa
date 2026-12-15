import QtQuick
import QtQuick.Controls as QQC
import org.kde.kirigami as Kirigami

QQC.ToolButton {
    display: QQC.AbstractButton.IconOnly
    QQC.ToolTip.text: text + (action && action.shortcut ? " (" + action.shortcut + ")" : "")
    QQC.ToolTip.visible: hovered
    QQC.ToolTip.delay: Kirigami.Units.toolTipDelay
}
