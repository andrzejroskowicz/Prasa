import org.kde.kirigami as Kirigami

// Use the same input handling as the KDE desktop ScrollView style.
Kirigami.WheelHandler {
    function stopScrolling() {
        // cancelFlick() alone does not stop Kirigami's wheel animations.
        const view = target
        view.cancelFlick()
        target = null
        target = view
    }
}
