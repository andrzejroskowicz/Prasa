"""KDE session, system tray and desktop portals."""
import os
import secrets
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from PySide6.QtCore import ClassInfo, QObject, QPoint, Qt, QTimer, SLOT, Slot
from PySide6.QtDBus import (QDBusConnection, QDBusMessage, QDBusPendingCallWatcher,
                            QDBusServiceWatcher)
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QMenu

from app_id import APP_ID
from i18n import translate as _
from tray import ACTIONS, QUIT, REFRESH, SHOW, WATCHER, Tray

PORTAL = "org.freedesktop.portal.Desktop"
FLATPAK = os.environ.get("FLATPAK_ID") == APP_ID


def host_data():
    return Path(os.environ.get("HOST_XDG_DATA_HOME") or Path.home() / ".local/share")


def import_previous_library(destination, source=None):
    """Take a one-time SQLite snapshot without overwriting either database."""
    if not FLATPAK or destination.exists():
        return
    if source is None:
        source = host_data() / "Prasa/Prasa/prasa.sqlite3"
        if not source.is_file():
            return
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        copy = Path(temp) / destination.name
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as old:
            with closing(sqlite3.connect(copy)) as new:
                old.backup(new)
                new.execute("SELECT id FROM feeds LIMIT 1")
        os.link(copy, destination)


def is_readonly(error):
    # Older Python releases do not expose SQLite error names.
    name = getattr(error, "sqlite_errorname", "")
    return name.startswith("SQLITE_READONLY") or "readonly" in str(error).lower()


def writable_database(path):
    # BEGIN IMMEDIATE alone may succeed on a read-only database.
    # Force journal creation and roll back the probe.
    if not os.access(path.parent, os.W_OK) or not os.access(path, os.W_OK):
        return False
    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True)) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                version = db.execute("PRAGMA user_version").fetchone()[0]
                db.execute(f"PRAGMA user_version = {version}")
            finally:
                db.rollback()
    except sqlite3.OperationalError as error:
        if is_readonly(error):
            return False
        raise
    return True


def library_path(directory):
    if not FLATPAK:
        directory.mkdir(parents=True, exist_ok=True)
        return directory / "prasa.sqlite3"

    private = Path.home() / ".var/app" / APP_ID / "data"
    data = Path(os.environ.get("XDG_DATA_HOME") or private)
    if not data.is_absolute() or data.resolve() == host_data().resolve():
        data = private
    current = data / "Prasa/Prasa/prasa.sqlite3"
    recovered = data / APP_ID / "prasa.sqlite3"
    # Keep using the recovered copy even if the original becomes writable.
    if recovered.exists():
        if not writable_database(recovered):
            raise PermissionError(_("Cannot write to {path}").format(path=recovered))
        return recovered

    # Never replace an inaccessible library with an older portable copy.
    try:
        current.stat()
    except FileNotFoundError:
        target = current
        try:
            current.parent.mkdir(parents=True, exist_ok=True)
            if not os.access(current.parent, os.W_OK):
                target = recovered
        except PermissionError:
            target = recovered
        target.parent.mkdir(parents=True, exist_ok=True)
        import_previous_library(target)
        return target

    portable = host_data() / "Prasa/Prasa/prasa.sqlite3"
    if current.resolve() != portable.resolve() and writable_database(current):
        return current
    recovered.parent.mkdir(parents=True, exist_ok=True)
    import_previous_library(recovered, current)
    return recovered


def portal_call(interface, method, *args):
    message = QDBusMessage.createMethodCall(PORTAL, "/org/freedesktop/portal/desktop",
                                            "org.freedesktop.portal." + interface, method)
    message.setArguments(list(args))
    return message


@ClassInfo(**{"D-Bus Interface": APP_ID})
class Activation(QObject):
    @Slot()
    def Show(self):
        self.parent().Show()


class Session(QObject):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.window = None
        self.bus = QDBusConnection.sessionBus()
        self.name = APP_ID if FLATPAK else APP_ID + ".Portable"
        self.owner = False
        self.quitting = False
        self.allowed = False
        self.tray = None
        self.request = None
        self.response_path = None
        self.menu = None
        app.aboutToQuit.connect(self.stop_tray)
        self.background = False

    def already_running(self):
        if not self.bus.isConnected():
            return False
        self.owner = self.bus.registerService(self.name)
        if self.owner:
            self.activation = Activation(self)
            self.bus.registerObject("/Prasa", self.activation, QDBusConnection.ExportAllSlots)
            return False
        message = QDBusMessage.createMethodCall(self.name, "/Prasa", APP_ID, "Show")
        return self.bus.call(message, timeout=1800).type() == QDBusMessage.ReplyMessage

    def attach(self, reader, window):
        self.reader, self.window = reader, window
        reader.session = self
        self.watcher = QDBusServiceWatcher(WATCHER, self.bus,
                                          QDBusServiceWatcher.WatchForRegistration, self)
        self.watcher.serviceRegistered.connect(self.register_tray)
        reader.optionsChanged.connect(self.configure)
        reader.newArticles.connect(self.notify)
        self.configure()

    def configure(self):
        enabled = self.reader.options["background"]
        if self.background == enabled:
            return
        self.background = enabled
        if not enabled:
            self.allowed = False
            self.request = None
            self.disconnect_response()
            self.stop_tray()
            return
        if not self.owner:
            self.denied()
        elif FLATPAK:
            reason = _("Refresh RSS feeds after the Prasa window closes.")
            # The Response signal may arrive before the method reply.
            token = "prasa" + secrets.token_hex(12)
            sender = self.bus.baseService().lstrip(":").replace(".", "_")
            if not self.listen(f"/org/freedesktop/portal/desktop/request/{sender}/{token}"):
                self.denied()
                return
            message = portal_call("Background", "RequestBackground", "",
                                  {"reason": reason, "handle_token": token})
            self.request = QDBusPendingCallWatcher(self.bus.asyncCall(message), self)
            self.request.finished.connect(self.requested)
        else:
            self.enable_tray()

    def requested(self, watcher):
        watcher.deleteLater()
        if watcher != self.request or not self.background:
            return
        if watcher.isError():
            self.denied()
            return
        path = watcher.reply().arguments()[0].path()
        if path != self.response_path and not self.listen(path):
            self.denied()

    def listen(self, path):
        self.disconnect_response()
        self.response_path = path
        return self.bus.connect(PORTAL, path, "org.freedesktop.portal.Request", "Response",
                                self, SLOT("backgroundResult(uint,QVariantMap)"))

    def disconnect_response(self):
        if self.response_path:
            self.bus.disconnect(PORTAL, self.response_path, "org.freedesktop.portal.Request",
                                "Response", self, SLOT("backgroundResult(uint,QVariantMap)"))
            self.response_path = None

    @Slot("uint", "QVariantMap")
    def backgroundResult(self, code, result):
        self.request = None
        self.disconnect_response()
        if self.background:
            if code == 0 and result.get("background"):
                self.enable_tray()
            else:
                self.denied()

    def denied(self):
        opts = self.reader.options
        self.reader.setOptions(opts["automatic"], opts["startup"], opts["notifications"],
                               False, opts["interval"])
        QTimer.singleShot(0, lambda: self.reader.message.emit(
            _("Prasa cannot run in the background. Check its permissions.")))

    def enable_tray(self):
        self.allowed = True
        # Plasma resolves the symbolic icon in the panel’s own color scheme.
        self.tray = Tray(self, APP_ID, "rss-symbolic")
        self.menu = QMenu()
        self.actions = {SHOW: self.Show, REFRESH: self.reader.refresh, QUIT: self.quit}
        for key, entry in ACTIONS.items():
            if entry:
                text, glyph = entry
                self.menu.addAction(QIcon.fromTheme(glyph), text, self.actions[key])
            else:
                self.menu.addSeparator()
        self.tray.triggered.connect(self.tray_action)
        self.tray.popup.connect(self.popup_menu)
        self.tray.failed.connect(self.denied)
        self.tray.start()

    @Slot(int)
    def tray_action(self, key):
        if self.tray and key in self.actions:
            self.actions[key]()

    @Slot(int, int)
    def popup_menu(self, x, y):
        if self.menu:
            self.menu.popup(QPoint(x, y))

    def stop_tray(self):
        if self.tray:
            self.tray.stop()
            self.tray.deleteLater()
            self.tray = None
            self.menu.deleteLater()
            self.menu = None

    def register_tray(self):
        if self.tray:
            self.tray.register()

    def notify(self, count, channels):
        if not self.reader.options["notifications"]:
            return
        summary = _("New articles: {count} • Feeds: {channels}").format(count=count, channels=channels)
        data = {"title": "Prasa", "body": summary}
        self.bus.send(portal_call("Notification", "AddNotification", "new-articles", data))

    def Show(self):
        if self.window:
            if self.window.windowState() == Qt.WindowMinimized:
                self.window.showNormal()
            else:
                self.window.show()
            self.window.raise_()
            self.window.requestActivate()

    def can_hide(self):
        return self.allowed and self.owner and self.bus.isConnected() and not self.quitting

    def quit(self):
        self.quitting = True
        self.app.quit()
