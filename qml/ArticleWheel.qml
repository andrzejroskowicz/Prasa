pragma ComponentBehavior: Bound
import QtQuick
import org.kde.kirigami as Kirigami

WheelHandler {
    id: wheel
    required property Flickable viewport
    target: null
    acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad

    property real destination: 0
    property real speed: 0
    property real lastSample: 0
    property real gestureSpeed: 0
    readonly property bool animate: Kirigami.Units.longDuration > 0

    function clamp(y) {
        return Math.max(0, Math.min(viewport.contentHeight - viewport.height, y))
    }

    function resetMotion() {
        glide.stop()
        speed = 0
        lastSample = 0
        gestureSpeed = 0
        idle.stop()
    }

    // Wheel ticks move the target. Integrate a critically damped spring at
    // the display refresh rate, preserving velocity between successive ticks.
    property FrameAnimation glide: FrameAnimation {
        onTriggered: {
            const dt = Math.min(frameTime, 0.05)
            const omega = 34
            const decay = Math.exp(-omega * dt)
            const goal = wheel.clamp(wheel.destination)
            const gap = wheel.viewport.contentY - goal
            const v = wheel.speed + omega * gap
            const next = goal + (gap + v * dt) * decay
            wheel.speed = (wheel.speed - omega * v * dt) * decay
            if (Math.abs(next - goal) < 0.25) {
                wheel.viewport.contentY = goal
                wheel.resetMotion()
            } else {
                wheel.viewport.contentY = wheel.clamp(next)
            }
        }
    }

    // Some input drivers send pixel deltas without begin/end phases.
    property Timer idle: Timer {
        interval: 65
        onTriggered: wheel.releaseGesture()
    }

    function releaseGesture() {
        const velocity = gestureSpeed
        const elapsed = Date.now() - lastSample
        resetMotion()
        if (animate && elapsed < 110 && Math.abs(velocity) > 180)
            viewport.flick(0, -Math.max(-4000, Math.min(4000, velocity)))
    }

    onWheel: event => {
        if (event.phase === Qt.ScrollBegin) {
            viewport.cancelFlick()
            resetMotion()
        }
        const pixels = event.pixelDelta.y
        const angle = event.angleDelta.y
        if (!pixels && !angle) {
            if (event.phase === Qt.ScrollEnd && lastSample) {
                releaseGesture()
                event.accepted = true
            } else {
                event.accepted = false
            }
            return
        }
        if (viewport.flicking) viewport.cancelFlick()
        if (pixels) {
            if (glide.running) resetMotion()
            // Track fingers directly. Never add inertia to OS momentum events.
            const now = Date.now()
            const elapsed = now - lastSample
            const next = clamp(viewport.contentY - pixels)
            const delta = next - viewport.contentY
            viewport.contentY = next
            if (event.phase === Qt.ScrollMomentum) {
                resetMotion()
            } else {
                const sample = delta * 1000 / Math.max(4, elapsed)
                gestureSpeed = elapsed > 90 || !delta ? 0
                    : gestureSpeed * sample <= 0 ? sample : 0.55 * gestureSpeed + 0.45 * sample
                lastSample = now
                if (event.phase === Qt.ScrollEnd) releaseGesture()
                else if (event.phase === Qt.NoScrollPhase) idle.restart()
            }
        } else {
            if (lastSample) resetMotion()
            const step = Math.min(viewport.height * 0.85,
                                  2 * Kirigami.Units.gridUnit * Qt.styleHints.wheelScrollLines)
            const delta = -angle * step / 120
            if (!glide.running || (destination - viewport.contentY) * delta <= 0) {
                destination = viewport.contentY
                speed = 0
            }
            destination = clamp(destination + delta)
            if (!animate) viewport.contentY = destination
            else if (!glide.running) glide.start()
        }
        event.accepted = true
    }
}
