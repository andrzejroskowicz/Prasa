#!/usr/bin/env python3
"""Prasa — czytnik kanałów RSS dla KDE Plasma."""

import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import (QAbstractListModel, QModelIndex, QObject, Property, QRunnable,
                            QIODevice, QSaveFile, QStandardPaths, QThreadPool, QTimer, QUrl, Qt, Signal, Slot)
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow
from PySide6.QtWidgets import QApplication

from desktop import configure_style
from feeds import MAX_SIZE, download, opml_document, subscriptions, web_url
from favicons import IconCache
from library import Library

ROOT = Path(__file__).resolve().parent


class Results(QObject):
    ready = Signal(int, str, object, str, object)


class Fetch(QRunnable):
    def __init__(self, feed, url, results):
        super().__init__()
        self.feed, self.url, self.results = feed, url, results

    def run(self):
        try:
            icons = []
            name, articles = download(self.url, icons)
        except Exception as exc:
            self.results.ready.emit(self.feed, "", [], str(exc) or "Błąd pobierania", None)
        else:
            self.results.ready.emit(self.feed, name, articles, "", icons)


def date_label(timestamp):
    date = datetime.fromtimestamp(timestamp)
    today = datetime.now().date()
    if date.date() == today:
        return date.strftime("%H:%M")
    if date.date() == today - timedelta(days=1):
        return "Wczoraj"
    return date.strftime("%d.%m" if date.year == today.year else "%d.%m.%Y")


class Rows(QAbstractListModel):
    """ListView pobiera dane tylko dla widocznych wierszy."""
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
    iconsChanged = Signal()

    def __init__(self, library, cache_dir=None):
        super().__init__()
        self.library = library
        self.cache = IconCache(self, cache_dir)
        self.cache.changed.connect(self.iconsChanged)
        self.channels = Rows(self)
        self.topics = Rows(self)
        self.scope = "all"
        self.query = ""
        self.index = -1
        self.article = {}
        self.status = ""
        self.results = Results(self)
        self.results.ready.connect(self.received)
        self.pending = set()
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(6)
        self.reload()

    @Property("QVariantMap", notify=iconsChanged)
    def icons(self):
        return self.cache.urls

    @Property(QObject, constant=True)
    def channelModel(self):
        return self.channels

    @Property(QObject, constant=True)
    def topicModel(self):
        return self.topics

    @Property("QVariantMap", notify=viewChanged)
    def view(self):
        return {"scope": self.scope, "title": self.title, "unread": self.unread,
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
        return f"Odświeżanie… ({len(self.pending)})" if self.pending else self.status

    def reload(self):
        rows = [dict(row) for row in self.library.channels()]
        self.cache.load(rows)
        self.channels.replace(rows)
        self.channel_rows = {row["id"]: i for i, row in enumerate(rows)}
        self.unread = sum(row["unread"] for row in rows)
        self.load_list()

    def load_list(self):
        self.error = ""
        scope = self.scope
        if scope.isdecimal():
            scope = int(scope)
            channel = self.channels.items[self.channel_rows[scope]]
            self.title, self.error = channel["name"], channel["error"]
        else:
            self.title = {"all": "Wszystkie artykuły", "unread": "Nieprzeczytane",
                          "saved": "Zapisane"}[scope]
        rows = self.library.headlines(scope)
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
        if scope != self.scope:
            self.scope = scope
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
        if not item["seen"]:
            item["seen"] = True
            self.library.set_flags(item)
            self.topics.changed(index)
            channel = self.channel_rows[item["feed"]]
            self.channels.items[channel]["unread"] -= 1
            self.channels.changed(channel)
            self.unread -= 1
            self.viewChanged.emit()
        self.article = dict(self.library.article(item["id"]))
        self.article["name"] = item["name"]
        self.article["date"] = datetime.fromtimestamp(item["published"]).strftime("%d.%m.%Y  ·  %H:%M")
        self.selectionChanged.emit()

    @Slot()
    def toggleSaved(self):
        if self.index == -1:
            return
        item = self.topics.items[self.index]
        item["saved"] = not item["saved"]
        self.library.set_flags(item)
        if self.scope == "saved" and not item["saved"]:
            self.load_list()
        else:
            self.topics.changed(self.index)
            self.article["saved"] = item["saved"]
            self.selectionChanged.emit()

    @Slot(str)
    def openLink(self, value):
        url = web_url(value)
        if url and not QDesktopServices.openUrl(QUrl(url)):
            self.message.emit("Nie udało się otworzyć przeglądarki.")

    @Slot(str)
    def markRead(self, scope):
        if scope in ("all", "unread"):
            self.library.mark_all_read()
        elif scope.isdecimal():
            self.library.mark_all_read(int(scope))
        else:
            return
        self.reload()

    @Slot(int)
    def removeFeed(self, feed):
        self.library.remove(feed)
        if self.scope == str(feed):
            self.scope = "all"
        self.reload()

    @Slot(str, result=bool)
    def addFeed(self, value):
        url = web_url(value)
        if not url:
            return False
        self.subscribe({url: ""})
        return True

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
            self.message.emit("Wybierz lokalny plik OPML.")
            return
        data = opml_document(self.channels.items)
        file = QSaveFile(url.toLocalFile())
        if not file.open(QIODevice.WriteOnly) or file.write(data) != len(data) or not file.commit():
            self.message.emit("Nie udało się zapisać OPML. " + file.errorString())
            return
        self.message.emit(f"Wyeksportowano kanały ({len(self.channels.items)}).")

    def subscribe(self, channels):
        added = self.library.subscribe(channels)
        if not added:
            self.message.emit("Kanały są już na liście.")
            return
        self.scope = str(added[0][0]) if len(added) == 1 else "all"
        self.article = {}
        self.query = ""
        self.start_jobs(added)
        self.reload()

    @Slot()
    def refresh(self):
        self.start_jobs([(c["id"], c["url"]) for c in self.channels.items])

    def start_jobs(self, jobs):
        for feed, url in jobs:
            if feed not in self.pending:
                self.pending.add(feed)
                self.pool.start(Fetch(feed, url, self.results))
        self.progressChanged.emit()

    @Slot(int, str, object, str, object)
    def received(self, feed, name, articles, error, icons):
        self.library.update(feed, name, articles, error)
        if icons and feed in self.channel_rows:
            channel = self.channels.items[self.channel_rows[feed]]
            self.cache.request(feed, channel["url"], icons)
        self.pending.remove(feed)
        if len(self.pending) % 10 == 0:
            self.reload()
        if not self.pending:
            failures = sum(bool(c["error"]) for c in self.channels.items)
            self.status = (f"Błędy kanałów ({failures})" if failures
                           else datetime.now().strftime("Odświeżono o %H:%M"))
        self.progressChanged.emit()


def load_window(reader):
    engine = QQmlApplicationEngine()
    reader.setParent(engine)
    engine.setInitialProperties({"reader": reader})
    engine.load(QUrl.fromLocalFile(str(ROOT / "qml" / "Main.qml")))
    if not engine.rootObjects() or not isinstance(engine.rootObjects()[0], QQuickWindow):
        raise RuntimeError("Nie udało się załadować interfejsu Kirigami.")
    return engine


def main():
    # Samodzielna paczka nie ma systemowej wtyczki KDE dla Qt.
    # Portal wybiera okno plików bieżącego pulpitu, również pod Waylandem.
    if getattr(sys, "frozen", False):
        os.environ["QT_QPA_PLATFORMTHEME"] = "xdgdesktopportal"
    app = QApplication(sys.argv)
    app.setApplicationName("Prasa")
    app.setOrganizationName("Prasa")
    app.setDesktopFileName("Prasa")
    app.setWindowIcon(QIcon(str(ROOT / "Prasa.png")))
    configure_style(app)
    directory = Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation))
    directory.mkdir(parents=True, exist_ok=True)
    reader = Reader(Library(directory / "prasa.sqlite3"))
    engine = load_window(reader)
    app.aboutToQuit.connect(reader.pool.clear)
    app.aboutToQuit.connect(reader.cache.stop)
    QTimer.singleShot(0, reader.refresh)
    result = app.exec()
    reader.pool.waitForDone()
    reader.cache.pool.waitForDone()
    reader.library.db.close()
    del engine
    return result


if __name__ == "__main__":
    sys.exit(main())
