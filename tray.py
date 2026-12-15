"""StatusNotifierItem and the native Plasma tray menu."""

import asyncio
import logging

from dbus_next import Message, MessageFlag, Variant
from dbus_next.aio import MessageBus
from dbus_next.constants import PropertyAccess
from dbus_next.service import ServiceInterface, dbus_property, method
from PySide6.QtCore import QThread, Signal

from i18n import translate as _

WATCHER = "org.kde.StatusNotifierWatcher"
ITEM_PATH = "/StatusNotifierItem"
MENU_PATH = "/MenuBar"
SHOW, REFRESH, SEPARATOR, QUIT = 1, 2, 3, 4
ACTIONS = {
    SHOW: (_("Show Prasa"), "window-restore"),
    REFRESH: (_("Refresh"), "view-refresh"),
    SEPARATOR: None,
    QUIT: (_("Quit"), "application-exit"),
}


class TrayMenu(ServiceInterface):
    def __init__(self, trigger):
        super().__init__("com.canonical.dbusmenu")
        self.trigger = trigger

    @dbus_property(access=PropertyAccess.READ)
    def Version(self) -> 'u':
        return 3

    @staticmethod
    def properties(key):
        if key == 0:
            return {"children-display": Variant("s", "submenu")}
        if key == SEPARATOR:
            return {"type": Variant("s", "separator")}
        title, icon = ACTIONS[key]
        return {"label": Variant("s", title), "icon-name": Variant("s", icon)}

    @method()
    def GetLayout(self, parent: 'i', depth: 'i', names: 'as') -> 'u(ia{sv}av)':
        children = []
        if parent == 0 and depth != 0:
            children = [Variant("(ia{sv}av)", [key, self.properties(key), []])
                        for key in ACTIONS]
        return [1, [parent, self.properties(parent), children]]

    @method()
    def GetGroupProperties(self, ids: 'ai', names: 'as') -> 'a(ia{sv})':
        return [[key, self.properties(key)] for key in ids or [0, *ACTIONS]
                if key == 0 or key in ACTIONS]

    @method()
    def AboutToShow(self, key: 'i') -> 'b':
        return False

    @method()
    def AboutToShowGroup(self, ids: 'ai') -> 'aiai':
        return [[], []]

    def dispatch(self, key, event):
        if event == "clicked" and ACTIONS.get(key):
            self.trigger(key)

    @method()
    def Event(self, key: 'i', event: 's', data: 'v', timestamp: 'u'):
        self.dispatch(key, event)

    @method()
    def EventGroup(self, events: 'a(isvu)') -> 'ai':
        for key, event, data, timestamp in events:
            self.dispatch(key, event)
        return []


class TrayItem(ServiceInterface):
    def __init__(self, tray):
        super().__init__("org.kde.StatusNotifierItem")
        self.tray = tray

    @dbus_property(access=PropertyAccess.READ)
    def Category(self) -> 's':
        return "Communications"

    @dbus_property(access=PropertyAccess.READ)
    def Id(self) -> 's':
        return self.tray.app_id

    @dbus_property(access=PropertyAccess.READ)
    def Title(self) -> 's':
        return "Prasa"

    @dbus_property(access=PropertyAccess.READ)
    def Status(self) -> 's':
        return "Active"

    @dbus_property(access=PropertyAccess.READ)
    def IconName(self) -> 's':
        return self.tray.icon

    @dbus_property(access=PropertyAccess.READ)
    def ItemIsMenu(self) -> 'b':
        return False

    @dbus_property(access=PropertyAccess.READ)
    def Menu(self) -> 'o':
        return MENU_PATH

    @method()
    def Activate(self, x: 'i', y: 'i'):
        self.tray.triggered.emit(SHOW)

    @method()
    def ContextMenu(self, x: 'i', y: 'i'):
        self.tray.popup.emit(x, y)


class Tray(QThread):
    """Keep the tray on its own D-Bus connection and handle actions on the Qt thread."""
    triggered = Signal(int)
    popup = Signal(int, int)
    failed = Signal()

    def __init__(self, parent, app_id, icon):
        super().__init__(parent)
        self.app_id = app_id
        self.icon = icon
        self.loop = asyncio.new_event_loop()
        self.stopped = asyncio.Event()
        self.bus = None

    def register(self):
        if not self.loop.is_closed():
            self.loop.call_soon_threadsafe(self._register)

    def _register(self):
        if self.bus:
            self.bus.send(Message(destination=WATCHER, path="/StatusNotifierWatcher",
                                  interface=WATCHER, member="RegisterStatusNotifierItem",
                                  signature="s", body=[ITEM_PATH], flags=MessageFlag.NO_REPLY_EXPECTED))

    async def serve(self):
        self.bus = await asyncio.wait_for(MessageBus().connect(), 3)
        try:
            self.bus.export(ITEM_PATH, TrayItem(self))
            self.bus.export(MENU_PATH, TrayMenu(self.triggered.emit))
            self._register()
            await self.stopped.wait()
        finally:
            self.bus.disconnect()
            await self.bus.wait_for_disconnect()

    def run(self):
        try:
            self.loop.run_until_complete(self.serve())
        except Exception:
            logging.exception(_("Could not start the system tray icon"))
            self.failed.emit()
        finally:
            self.loop.close()

    def stop(self):
        if not self.loop.is_closed():
            self.loop.call_soon_threadsafe(self.stopped.set)
        self.wait()
