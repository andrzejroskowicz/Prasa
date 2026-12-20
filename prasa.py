#!/usr/bin/env python3
"""Prasa, an RSS reader for KDE Plasma."""

import os
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import (QAbstractListModel, QModelIndex, QObject, Property, QRunnable,
                            QIODevice, QSaveFile, QSettings, QStandardPaths, QThreadPool, QTimer, QUrl, Qt, Signal, Slot)
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow
from PySide6.QtWidgets import QApplication, QMessageBox

from i18n import translate as _
from desktop import configure_style
from session import APP_ID, FLATPAK, Session, is_readonly, library_path
from photos import Photos
from feeds import MAX_SIZE, article_blocks, discover, download, opml_document, subscriptions, web_url
from favicons import IconCache
from library import Library

ROOT = Path(__file__).resolve().parent
REFRESH_MINUTES = (5, 15, 30, 60, 120)


class Results(QObject):
    ready = Signal(int, str, object, str, object)
    checked = Signal(int, object, str)


class CheckFeed(QRunnable):
    def __init__(self, token, url, allow_page, results):
        super().__init__()
        self.token, self.url = token, url
        self.allow_page, self.results = allow_page, results

    def run(self):
        try:
            result = discover(self.url, self.allow_page)
        except ValueError as exc:
            self.results.checked.emit(self.token, None, str(exc) or _("Download failed"))
        except Exception:
            self.results.checked.emit(self.token, None, _("Download failed"))
        else:
            self.results.checked.emit(self.token, result, "")


class Fetch(QRunnable):
    def __init__(self, feed, url, results):
        super().__init__()
        self.feed, self.url, self.results = feed, url, results

    def run(self):
        try:
            icons = []
            name, articles = download(self.url, icons)
        except Exception as exc:
            self.results.ready.emit(self.feed, "", [], str(exc) or _("Download failed"), None)
        else:
            self.results.ready.emit(self.feed, name, articles, "", icons)


def date_label(timestamp):
    date = datetime.fromtimestamp(timestamp)
    today = datetime.now().date()
    if date.date() == today:
        return date.strftime("%H:%M")
    if date.date() == today - timedelta(days=1):
        return _("Yesterday")
    return date.strftime("%d.%m" if date.year == today.year else "%d.%m.%Y")


class Rows(QAbstractListModel):
    """ListView only requests data for visible rows."""
    def __init__(self, parent):
        super().__init__(parent)
        self.items = []

    def roleNames(self):
        return {Qt.UserRole: b"entry"}

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.items)

    def data(self, index, role=Qt.DisplayRole):
        if index.isValid() and role == Qt.UserRole:
            row = self.items[index.row()]
            if "published" in row:
                return dict(row, stamp=date_label(row["published"]))
            return row
        return None

    def replace(self, rows):
        self.beginResetModel()
        self.items = rows
        self.endResetModel()

    def changed(self, row):
        index = self.index(row)
        self.dataChanged.emit(index, index, [Qt.UserRole])


class Reader(QObject):
    viewChanged = Signal()
    selectionChanged = Signal()
    progressChanged = Signal()
    message = Signal(str)
    addChanged = Signal()
    addFinished = Signal(str)
    feedChoices = Signal("QVariantList")
    iconsChanged = Signal()
    optionsChanged = Signal()
    newArticles = Signal(int, int)

    def __init__(self, library, cache_dir=None):
        super().__init__()
        self.library = library
        self.cache = IconCache(self, cache_dir)
        self.cache.changed.connect(self.iconsChanged)
        self.channels = Rows(self)
        self.topics = Rows(self)
        self.scope = "all"
        self.article_filter = "all"
        self.query = ""
        self.index = -1
        self.article = {}
        self.status = ""
        self.results = Results(self)
        self.results.ready.connect(self.received)
        self.results.checked.connect(self.checked)
        self.check_id = 0
        self.checking = False
        self.pending = set()
        self.notifying = set()
        self.additions = {}
        self.refresh_problem = ""
        self.settings = QSettings()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh_periodically)
        self.periodic = False
        self.session = None
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(6)
        self.reload()

    @Property("QVariantMap", notify=optionsChanged)
    def options(self):
        defaults = {"automatic": True, "startup": True, "notifications": False, "background": False}
        values = {key: self.settings.value("reader/" + key, default, type=bool)
                  for key, default in defaults.items()}
        minutes = self.settings.value("reader/interval", 15, type=int)
        values["interval"] = minutes if minutes in REFRESH_MINUTES else 15
        return values

    @Property("QVariantList", constant=True)
    def intervals(self):
        return list(REFRESH_MINUTES)

    @Slot(bool, bool, bool, bool, int)
    def setOptions(self, automatic, startup, notifications, background, interval=15):
        options = dict(automatic=automatic, startup=startup,
                       notifications=notifications, background=background,
                       interval=interval if interval in REFRESH_MINUTES else 15)
        for key, value in options.items():
            self.settings.setValue("reader/" + key, value)
        self.settings.sync()
        self.optionsChanged.emit()
        self.schedule()

    def schedule(self):
        options = self.options
        if options["automatic"]:
            self.timer.start(options["interval"] * 60_000)
        else:
            self.timer.stop()

    def start(self):
        self.schedule()
        if self.options["startup"]:
            self.refresh()

    @Slot(result=bool)
    def hideOnClose(self):
        return bool(self.session and self.session.can_hide())

    @Slot()
    def quit(self):
        if self.session:
            self.session.quit()

    @Property("QVariantMap", notify=iconsChanged)
    def icons(self):
        return self.cache.urls

    @Slot(str, result=str)
    def i18n(self, text):
        return _(text)

    @Property(QObject, constant=True)
    def channelModel(self):
        return self.channels

    @Property(QObject, constant=True)
    def topicModel(self):
        return self.topics

    @Property("QVariantMap", notify=viewChanged)
    def view(self):
        unread = self.current_channel["unread"] if self.current_channel else self.unread
        return {"scope": self.scope, "filter": self.article_filter, "title": self.title,
                "unread": unread, "totalUnread": self.unread,
                "empty": not self.channels.items, "error": self.error, "query": self.query}

    @Property("QVariantMap", notify=selectionChanged)
    def story(self):
        return self.article

    @Property(int, notify=selectionChanged)
    def selected(self):
        return self.index

    @Property(bool, notify=progressChanged)
    def busy(self):
        return bool(self.pending)

    @Property(str, notify=progressChanged)
    def progress(self):
        return _("Refreshing… ({count})").format(count=len(self.pending)) if self.pending else self.status

    def reload(self, keep=None):
        rows = [dict(row) for row in self.library.channels()]
        self.cache.load(rows)
        self.channels.replace(rows)
        self.channel_rows = {row["id"]: i for i, row in enumerate(rows)}
        self.unread = sum(row["unread"] for row in rows)
        self.load_list(keep)

    def load_list(self, keep=None):
        feed = None if self.scope == "all" else int(self.scope)
        self.current_channel = None if feed is None else self.channels.items[self.channel_rows[feed]]
        if self.current_channel:
            self.title = self.current_channel["name"]
            self.error = self.current_channel["error"]
        else:
            self.title, self.error = _("All Feeds"), ""
        rows = self.library.headlines(self.article_filter, feed=feed, keep=keep)
        if self.query:
            needle = self.query.casefold()
            rows = [row for row in rows if needle in row["title"].casefold()]
        previous = self.article.get("id")
        self.topics.replace(rows)
        self.viewChanged.emit()
        self.index = next((i for i, row in enumerate(rows) if row["id"] == previous), -1)
        if self.index == -1:
            self.article = {}
            self.selectionChanged.emit()
        else:
            self.select(self.index)

    @Slot(str)
    def changeScope(self, scope):
        if scope != "all" and (not scope.isdecimal() or int(scope) not in self.channel_rows):
            return
        if scope != self.scope:
            self.scope = scope
            self.article = {}
            self.load_list()

    @Slot(str)
    def changeFilter(self, value):
        if value in ("all", "unread", "saved") and value != self.article_filter:
            self.article_filter = value
            self.article = {}
            self.load_list()

    @Slot(str)
    def search(self, text):
        self.query = text.strip()
        self.load_list()

    @Slot(int)
    def select(self, index):
        if not 0 <= index < len(self.topics.items):
            return
        self.index = index
        item = self.topics.items[index]
        if not item["seen"] and self.write(self.library.set_flags, dict(item, seen=True)):
            item["seen"] = True
            self.topics.changed(index)
            channel = self.channel_rows[item["feed"]]
            self.channels.items[channel]["unread"] -= 1
            self.channels.changed(channel)
            self.unread -= 1
            self.viewChanged.emit()
        self.article = dict(self.library.article(item["id"]))
        self.article["blocks"] = article_blocks(self.article.pop("body"))
        self.article["name"] = item["name"]
        self.article["date"] = datetime.fromtimestamp(item["published"]).strftime("%d.%m.%Y  ·  %H:%M")
        self.selectionChanged.emit()

    @Slot()
    def toggleSaved(self):
        if self.index == -1:
            return
        item = self.topics.items[self.index]
        changed = dict(item, saved=not item["saved"])
        if not self.write(self.library.set_flags, changed):
            return
        item["saved"] = changed["saved"]
        if self.article_filter == "saved" and not item["saved"]:
            self.load_list()
        else:
            self.topics.changed(self.index)
            self.article["saved"] = item["saved"]
            self.selectionChanged.emit()

    @Slot(str)
    def openLink(self, value):
        url = web_url(value)
        if url and not QDesktopServices.openUrl(QUrl(url)):
            self.message.emit(_("Could not open the browser."))

    @Slot(str)
    def markRead(self, scope):
        if scope == "all" or scope.isdecimal():
            feed = int(scope) if scope.isdecimal() else None
            if self.write(self.library.mark_all_read, feed):
                self.reload()

    @Slot(int)
    def removeFeed(self, feed):
        if not self.write(self.library.remove, feed):
            return
        if self.scope == str(feed):
            self.scope = "all"
        self.reload()

    @Property(bool, notify=addChanged)
    def adding(self):
        return self.checking

    @Slot()
    def cancelAdd(self):
        self.check_id += 1
        self.checking = False
        self.addChanged.emit()

    @Slot(str, bool, result=bool)
    def addFeed(self, value, allow_page=True):
        url = web_url(value)
        if not url or self.checking:
            return False
        self.check_id += 1
        self.checking = True
        self.addChanged.emit()
        self.pool.start(CheckFeed(self.check_id, url, allow_page, self.results))
        return True

    @Slot(int, object, str)
    def checked(self, token, result, error):
        if token != self.check_id:
            return
        self.checking = False
        self.addChanged.emit()
        if error:
            self.addFinished.emit(error)
            return
        if isinstance(result, list):
            self.feedChoices.emit(result)
            return
        try:
            feed = self.library.add_verified(result)
        except sqlite3.Error as exc:
            self.addFinished.emit(self.database_error(exc))
            return
        if feed is None:
            self.addFinished.emit(_("This feed is already on the list."))
            return
        self.scope = str(feed)
        self.article = {}
        self.article_filter = "all"
        self.query = ""
        self.reload()
        self.cache.request(feed, result.url, result.icons)
        self.addFinished.emit("")

    @Slot(QUrl)
    def importOpml(self, url):
        try:
            with open(url.toLocalFile(), "rb") as file:
                channels = subscriptions(file.read(MAX_SIZE + 1))
        except (OSError, ValueError) as error:
            self.message.emit(str(error))
            return
        self.subscribe(channels)

    @Slot(QUrl)
    def exportOpml(self, url):
        if not url.isLocalFile():
            self.message.emit(_("Choose a local OPML file."))
            return
        data = opml_document(self.channels.items)
        file = QSaveFile(url.toLocalFile())
        if not file.open(QIODevice.WriteOnly) or file.write(data) != len(data) or not file.commit():
            self.message.emit(_("Could not save the OPML file. {error}").format(error=file.errorString()))
            return
        self.message.emit(_("Feeds exported: {count}").format(count=len(self.channels.items)))

    def subscribe(self, channels):
        try:
            added = self.library.subscribe(channels)
        except sqlite3.Error as error:
            self.message.emit(self.database_error(error))
            return
        if not added:
            self.message.emit(_("These feeds are already on the list."))
            return
        self.scope = str(added[0][0]) if len(added) == 1 else "all"
        self.article = {}
        self.article_filter = "all"
        self.query = ""
        self.start_jobs(added)
        self.reload()

    def refresh_periodically(self):
        if not self.pending and self.channel_rows:
            self.periodic = True
            self.refresh()

    @Slot()
    def refresh(self):
        if self.pending:
            return
        if self.options["notifications"]:
            self.notifying = set(self.channel_rows)
        self.start_jobs([(c["id"], c["url"]) for c in self.channels.items])

    def start_jobs(self, jobs):
        for feed, url in jobs:
            if feed not in self.pending:
                self.pending.add(feed)
                self.pool.start(Fetch(feed, url, self.results))
        self.progressChanged.emit()

    def write(self, operation, *args):
        try:
            operation(*args)
        except sqlite3.Error as error:
            self.message.emit(self.database_error(error))
            return False
        return True

    def database_error(self, error):
        code = getattr(error, "sqlite_errorname", "SQLite")
        print(f"Prasa: {self.library.path} ({code}): {error}", file=sys.stderr)
        if is_readonly(error):
            return _("The database is read-only. Quit Prasa and reopen it.")
        return _("Database error: {error}").format(error=error)

    @Slot(int, str, object, str, object)
    def received(self, feed, name, articles, error, icons):
        try:
            inserted = self.library.update(feed, name, articles, error)
            if inserted and feed in self.notifying:
                self.additions[feed] = inserted
            if icons and feed in self.channel_rows:
                channel = self.channels.items[self.channel_rows[feed]]
                self.cache.request(feed, channel["url"], icons)
        except sqlite3.Error as exc:
            if not self.refresh_problem:
                self.refresh_problem = self.database_error(exc)
        finally:
            self.notifying.discard(feed)
            self.pending.discard(feed)
            self.update_progress()

    def update_progress(self):
        if len(self.pending) % 10 == 0:
            try:
                self.reload(self.article.get("id") if self.periodic else None)
            except sqlite3.Error as exc:
                if not self.refresh_problem:
                    self.refresh_problem = self.database_error(exc)
        if not self.pending:
            self.periodic = False
            counts = [n for key, n in self.additions.items() if key in self.channel_rows]
            self.additions.clear()
            if counts and self.options["notifications"]:
                self.newArticles.emit(sum(counts), len(counts))
            failures = sum(bool(c["error"]) for c in self.channels.items)
            if self.refresh_problem:
                self.status = _("Database error")
                self.message.emit(self.refresh_problem)
                self.refresh_problem = ""
            else:
                self.status = (_("Feed errors ({count})").format(count=failures) if failures
                               else _("Refreshed at {time}").format(time=datetime.now().strftime("%H:%M")))
        self.progressChanged.emit()


def load_window(reader):
    engine = QQmlApplicationEngine()
    engine.addImageProvider("photos", Photos())
    reader.setParent(engine)
    engine.setInitialProperties({"reader": reader})
    engine.load(QUrl.fromLocalFile(str(ROOT / "qml" / "Main.qml")))
    if not engine.rootObjects() or not isinstance(engine.rootObjects()[0], QQuickWindow):
        raise RuntimeError(_("Could not load the Kirigami interface."))
    return engine


def main():
    # Use the desktop portal for native file dialogs in packaged builds.
    if getattr(sys, "frozen", False):
        os.environ["QT_QPA_PLATFORMTHEME"] = "xdgdesktopportal"
    app = QApplication(sys.argv)
    app.setApplicationName("Prasa")
    app.setOrganizationName("Prasa")
    app.setDesktopFileName(APP_ID if FLATPAK else "Prasa")
    app.setWindowIcon(QIcon(str(ROOT / "Prasa.png")))
    configure_style(app)
    session = Session(app)
    if session.already_running():
        return 0
    directory = Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation))
    try:
        path = library_path(directory)
        reader = Reader(Library(path))
    except (OSError, sqlite3.Error) as error:
        QMessageBox.warning(None, "Prasa", _("Could not open the library. {error}").format(error=error))
        return 1
    engine = load_window(reader)
    session.attach(reader, engine.rootObjects()[0])
    app.aboutToQuit.connect(reader.pool.clear)
    app.aboutToQuit.connect(reader.cache.stop)
    QTimer.singleShot(0, reader.start)
    result = app.exec()
    reader.pool.waitForDone()
    reader.cache.pool.waitForDone()
    reader.library.db.close()
    del engine
    return result


if __name__ == "__main__":
    sys.exit(main())
