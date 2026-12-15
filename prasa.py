#!/usr/bin/env python3
"""Prasa — czytnik kanałów RSS dla KDE."""

import sys
from datetime import datetime
from html import escape
from pathlib import Path

from PySide6.QtCore import (QObject, QRunnable, QSettings, QSize, QStandardPaths,
                            Qt, QThreadPool, QTimer, QUrl, Signal)
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QFileDialog, QFrame,
    QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListView, QListWidget,
    QListWidgetItem, QMainWindow, QMenu, QMessageBox, QPushButton, QSplitter,
    QStackedWidget, QTextBrowser, QToolButton, QVBoxLayout, QWidget)

from feeds import MAX_SIZE, download, subscriptions, web_url
from library import Library
from widgets import Headlines, RowPainter, font, icon


def colors():
    dark = QApplication.palette().window().color().lightness() < 128
    if dark:
        return dict(bg="#22272c", side="#1c2126", ink="#f2f5f6", muted="#adb9c4",
                    read="#c1cbd2", line="#353f48", hover="#303a41", select="#21464a",
                    accent="#6ddbd1", badge="#2c5054", warning="#ffb57d")
    return dict(bg="#ffffff", side="#f4f7f8", ink="#1d2935", muted="#5c6e7c",
                read="#536370", line="#e0e6ea", hover="#edf2f4", select="#e0f2f1",
                accent="#06757a", badge="#d2eae9", warning="#b75516")


class Results(QObject):
    ready = Signal(int, str, object, str)


class Fetch(QRunnable):
    def __init__(self, feed, url, results):
        super().__init__()
        self.feed, self.url, self.results = feed, url, results

    def run(self):
        try:
            name, articles = download(self.url)
        except Exception as exc:
            self.results.ready.emit(self.feed, "", [], str(exc) or "Błąd pobierania")
        else:
            self.results.ready.emit(self.feed, name, articles, "")


def panel(horizontal=False, margin=0, spacing=0):
    widget = QWidget()
    layout = QHBoxLayout(widget) if horizontal else QVBoxLayout(widget)
    layout.setContentsMargins(margin, 0, margin, 0)
    layout.setSpacing(spacing)
    return widget, layout


def label(text, size=14, bold=False):
    widget = QLabel(text)
    widget.setTextFormat(Qt.PlainText)
    widget.setFont(font(size, bold))
    return widget


class TopicList(QListView):
    def keyPressEvent(self, event):
        if (event.key() in (Qt.Key_Down, Qt.Key_Up)
                and not self.selectionModel().hasSelection() and self.model().rowCount()):
            self.setCurrentIndex(self.model().index(0))
            return
        super().keyPressEvent(event)


class Reader(QMainWindow):
    def __init__(self, library, settings=None):
        super().__init__()
        self.library = library
        self.settings = settings
        self.c = colors()
        self.scope = "all"
        self.model = Headlines()
        self.current_id = None
        self.current_link = ""
        self.results = Results()
        self.results.ready.connect(self.received)
        self.pool = QThreadPool(QApplication.instance())
        self.pool.setMaxThreadCount(6)
        self.pending = set()
        self.setWindowTitle("Prasa")
        self.setWindowIcon(icon("logo"))
        self.resize(1240, 770)
        self.setMinimumSize(855, 470)
        self.setStyleSheet("""
            QMainWindow, QWidget#pane, QTextBrowser, QListView {
                background: %(bg)s; color: %(ink)s; border: 0;
            }
            QWidget#sidebar, QListWidget { background: %(side)s; }
            QWidget#header { border-bottom: 1px solid %(line)s; }
            QSplitter::handle { background: %(line)s; }
            QLabel { color: %(ink)s; }
            QLabel#muted { color: %(muted)s; }
            QToolButton, QPushButton {
                color: %(ink)s; background: transparent; padding: 6px;
                border-radius: 6px; border: 1px solid transparent;
            }
            QPushButton { border-color: %(line)s; padding: 8px 12px; font-size: 14px; }
            QToolButton:hover, QPushButton:hover { background: %(hover)s; }
            QToolButton:pressed, QPushButton:pressed { background: %(select)s; }
            QPushButton#primary { background: #087e83; color: white; border: 0; }
            QPushButton#primary:hover { background: #08676c; }
            QToolButton:focus, QPushButton:focus, QLineEdit:focus { border-color: %(accent)s; }
            QLineEdit { padding: 7px; border: 1px solid %(line)s; border-radius: 5px;
                margin: 8px; color: %(ink)s; background: %(bg)s; }
        """ % self.c)
        self.split = QSplitter()
        self.split.setChildrenCollapsible(False)
        self.split.setHandleWidth(1)
        self.setCentralWidget(self.split)
        self.build_sidebar()
        self.build_list()
        self.build_preview()
        self.split.setSizes([245, 365, 630])
        self.split.setStretchFactor(2, 1)
        if settings:
            if settings.contains("geometry"):
                self.restoreGeometry(settings.value("geometry"))
            if settings.contains("panes"):
                self.split.restoreState(settings.value("panes"))
        for key, action in [("Ctrl+O", self.import_opml), ("Ctrl+N", self.add_feed),
                            ("F5", self.refresh), ("Ctrl+R", self.refresh),
                            ("Ctrl+F", self.find), ("Escape", self.hide_search),
                            ("Ctrl+D", self.save_article)]:
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(action)
        self.reload()

    def tool(self, glyph, hint, action):
        button = QToolButton()
        button.setIcon(icon(glyph, self.c["ink"]))
        button.setIconSize(QSize(20, 20))
        button.setToolTip(hint)
        button.setAccessibleName(hint)
        button.setCursor(Qt.PointingHandCursor)
        button.clicked.connect(action)
        return button

    def column(self, minimum, title, side=False):
        widget, layout = panel()
        widget.setObjectName("sidebar" if side else "pane")
        widget.setMinimumWidth(minimum)
        self.split.addWidget(widget)
        header, row = panel(True, 14, 5)
        header.setObjectName("header")
        header.setFixedHeight(58)
        if side:
            logo = QLabel()
            logo.setPixmap(icon("logo").pixmap(28, 28))
            row.addWidget(logo)
            row.addSpacing(3)
        heading = label(title, 19 if side else 16, True)
        heading.setMinimumWidth(0)
        row.addWidget(heading, 1)
        layout.addWidget(header)
        return layout, row, heading

    def build_sidebar(self):
        layout, row, _ = self.column(192, "Prasa", True)
        self.refresh_btn = self.tool("refresh", "Odśwież wszystkie kanały (F5)", self.refresh)
        row.addWidget(self.refresh_btn)
        self.sidebar = QListWidget()
        self.sidebar.setAccessibleName("Kanały")
        self.sidebar.setMouseTracking(True)
        self.sidebar.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.side_painter = RowPainter(self.c, True)
        self.sidebar.setItemDelegate(self.side_painter)
        self.sidebar.currentItemChanged.connect(self.change_scope)
        self.sidebar.setContextMenuPolicy(Qt.CustomContextMenu)
        self.sidebar.customContextMenuRequested.connect(self.feed_menu)
        layout.addSpacing(9)
        layout.addWidget(self.sidebar)
        self.status = label("", 12)
        self.status.setObjectName("muted")
        self.status.setAlignment(Qt.AlignCenter)
        self.status.setWordWrap(True)
        self.status.setMargin(8)
        layout.addWidget(self.status)
        footer, buttons = panel(False, 14)
        opml = QPushButton(icon("import", self.c["ink"]), "  Importuj OPML")
        opml.setToolTip("Importuj subskrypcje z pliku (Ctrl+O)")
        opml.clicked.connect(self.import_opml)
        buttons.addWidget(opml)
        buttons.addSpacing(14)
        layout.addWidget(footer)

    def build_list(self):
        layout, row, self.heading = self.column(265, "Wszystkie artykuły")
        row.addWidget(self.tool("search", "Szukaj w tytułach (Ctrl+F)", self.find))
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText("Szukaj w tytułach…")
        self.search.hide()
        self.search.textChanged.connect(self.load_list)
        self.search.returnPressed.connect(self.first_result)
        layout.addWidget(self.search)
        self.stack = QStackedWidget()
        self.topics = TopicList()
        self.topics.setAccessibleName("Lista artykułów")
        self.topics.setModel(self.model)
        self.painter = RowPainter(self.c)
        self.topics.setItemDelegate(self.painter)
        self.topics.setMouseTracking(True)
        self.topics.setUniformItemSizes(True)
        self.topics.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.topics.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.topics.selectionModel().selectionChanged.connect(self.selection_changed)
        self.sidebar.itemClicked.connect(self.focus_topics)
        self.stack.addWidget(self.topics)
        self.no_results = label("", 14)
        self.no_results.setWordWrap(True)
        self.no_results.setAlignment(Qt.AlignCenter)
        self.no_results.setObjectName("muted")
        self.no_results.setMargin(22)
        self.stack.addWidget(self.no_results)
        layout.addWidget(self.stack, 1)

    def build_preview(self):
        layout, row, _ = self.column(340, "Podgląd")
        self.save_btn = self.tool("saved", "Zapisz artykuł (Ctrl+D)", self.save_article)
        self.open_btn = self.tool("open", "Otwórz w przeglądarce", self.open_article)
        row.addWidget(self.save_btn)
        row.addWidget(self.open_btn)
        self.preview = QStackedWidget()
        layout.addWidget(self.preview, 1)
        self.browser = QTextBrowser()
        self.browser.setOpenLinks(False)
        self.browser.setOpenExternalLinks(False)
        self.browser.anchorClicked.connect(self.open_link)
        self.browser.document().setDocumentMargin(32)
        self.browser.setFrameShape(QFrame.NoFrame)
        self.preview.addWidget(self.browser)
        empty, box = panel(False, 24, 12)
        box.addStretch()
        self.placeholder = QLabel()
        box.addWidget(self.placeholder, 0, Qt.AlignCenter)
        self.prompt = label("", 20, True)
        self.prompt.setAlignment(Qt.AlignCenter)
        self.prompt.setWordWrap(True)
        box.addWidget(self.prompt)
        self.hint = label("", 14)
        self.hint.setWordWrap(True)
        self.hint.setAlignment(Qt.AlignCenter)
        self.hint.setObjectName("muted")
        box.addWidget(self.hint)
        box.addSpacing(5)
        self.start = QPushButton(icon("plus"), " Dodaj kanał")
        self.start.setObjectName("primary")
        self.start.clicked.connect(self.add_feed)
        box.addWidget(self.start, 0, Qt.AlignCenter)
        box.addStretch()
        self.preview.addWidget(empty)

    def reload(self):
        self.channels = self.library.channels()
        self.update_sidebar()
        self.refresh_btn.setEnabled(bool(self.channels) and not self.pending)
        self.load_list()

    def update_sidebar(self):
        scroll = self.sidebar.verticalScrollBar().value()
        self.sidebar.blockSignals(True)
        self.sidebar.clear()
        self.counters = {}
        unread = sum(c["unread"] for c in self.channels)
        rows = [("all", "Wszystkie artykuły", 0, ""),
                ("unread", "Nieprzeczytane", unread, ""),
                ("saved", "Zapisane", 0, "")]
        rows += [(c["id"], c["name"], c["unread"], c["error"]) for c in self.channels]
        for i, data in enumerate(rows):
            item = QListWidgetItem(self.sidebar)
            self.counters[data[0]] = item
            item.setData(Qt.UserRole, data)
            item.setData(Qt.AccessibleTextRole, data[1])
            if i >= 3:
                item.setToolTip(escape(data[3] or self.channels[i-3]["url"]))
            if data[0] == self.scope:
                self.sidebar.setCurrentItem(item)
                self.heading.setText(data[1])
                self.heading.setToolTip(data[1])
            if i == 2:
                header = QListWidgetItem(self.sidebar)
                header.setFlags(Qt.ItemIsEnabled)
                widget, row = panel(True, 15)
                caption = label("KANAŁY", 12, True)
                caption.setObjectName("muted")
                row.addWidget(caption, 1)
                row.addWidget(self.tool("plus", "Dodaj kanał (Ctrl+N)", self.add_feed))
                self.sidebar.setItemWidget(header, widget)
        self.sidebar.verticalScrollBar().setValue(scroll)
        self.sidebar.blockSignals(False)

    def change_scope(self, item):
        data = item.data(Qt.UserRole) if item else None
        if data and self.scope != data[0]:
            self.scope = data[0]
            self.current_id = None
            self.heading.setText(data[1])
            self.heading.setToolTip(data[1])
            self.load_list()

    def load_list(self):
        items = self.library.headlines(self.scope)
        query = self.search.text().strip().casefold()
        if query:
            items = [a for a in items if query in a["title"].casefold()]
        previous = self.current_id
        self.model.replace(items)
        self.stack.setCurrentIndex(0 if items else 1)
        for row, item in enumerate(items):
            if item["id"] == previous:
                self.topics.setCurrentIndex(self.model.index(row))
                return
        self.topics.scrollToTop()
        self.current_id = None
        self.current_link = ""
        self.bookmark_icon(False)
        self.save_btn.setEnabled(False)
        self.open_btn.setEnabled(False)
        self.preview.setCurrentIndex(1)
        welcome = not self.channels
        self.start.setVisible(welcome)
        self.placeholder.setPixmap(icon("logo" if welcome else "article",
                                        "#ffffff" if welcome else self.c["muted"]).pixmap(52, 52))
        self.prompt.setText("Witaj w Prasie" if welcome else "Wybierz artykuł")
        self.hint.setText("Dodaj adres kanału RSS lub Atom albo zaimportuj plik OPML."
                          if welcome else "Kliknij tytuł na liście lub użyj strzałek ↑ i ↓.")
        message = {"saved": "Brak zapisanych artykułów",
                   "unread": "Wszystko przeczytane"}.get(self.scope, "Brak artykułów")
        if welcome:
            message = "Tutaj pojawią się artykuły z Twoich kanałów."
        elif query:
            message = "Brak pasujących tytułów"
        elif self.pending:
            message = "Pobieranie artykułów…"
        else:
            for channel in self.channels:
                if channel["id"] == self.scope and channel["error"]:
                    message = "Nie udało się odświeżyć kanału.\n\n" + channel["error"]
        self.no_results.setText(message)

    def first_result(self):
        if self.model.items:
            self.topics.setFocus()
            self.topics.setCurrentIndex(self.model.index(0))

    def find(self):
        self.search.show()
        self.search.setFocus()
        self.search.selectAll()

    def hide_search(self):
        self.search.clear()
        self.search.hide()
        self.topics.setFocus()

    def focus_topics(self, item):
        if item.data(Qt.UserRole):
            self.topics.setFocus()

    def selection_changed(self, selection):
        if not selection.indexes():
            return
        index = selection.indexes()[0]
        item = self.model.items[index.row()]
        preserve_scroll = self.current_id == item["id"]
        scroll = self.browser.verticalScrollBar().value()
        self.current_id = item["id"]
        if not item["seen"]:
            item["seen"] = True
            self.library.set_flags(item)
            self.model.dataChanged.emit(index, index)
            for key in ("unread", item["feed"]):
                counter = self.counters[key]
                scope, title, count, error = counter.data(Qt.UserRole)
                counter.setData(Qt.UserRole, (scope, title, max(0, count - 1), error))
        story = self.library.article(self.current_id)
        self.current_link = story["link"]
        self.open_btn.setEnabled(bool(self.current_link))
        self.save_btn.setEnabled(True)
        self.bookmark_icon(item["saved"])
        title = escape(item["title"])
        if self.current_link:
            title = (f'<a style="color:{self.c["ink"]};text-decoration:none" '
                     f'href="{escape(self.current_link)}">{title}</a>')
        date = datetime.fromtimestamp(item["published"]).strftime("%d.%m.%Y  ·  %H:%M")
        meta = (escape(story["author"]) + "  ·  " if story["author"] else "") + date
        body = story["body"] or "Ten kanał nie udostępnia treści artykułu."
        self.browser.setHtml(f"""
            <html><head><style>body {{color:{self.c['ink']};font-size:16px;}}
            a {{color:{self.c['accent']};}} p {{line-height:145%;}}
            h1 {{font-size:26px; margin-top:12px; margin-bottom:12px;}}</style></head><body>
            <p style="color:{self.c['accent']};font-size:14px"><b>{escape(item['name'])}</b></p>
            <h1>{title}</h1>
            <p style="font-size:13px;color:{self.c['muted']};margin-bottom:20px">{meta}</p>
            <p style="font-size:4px">&nbsp;</p>{body}</body></html>""")
        self.preview.setCurrentIndex(0)
        self.browser.verticalScrollBar().setValue(scroll if preserve_scroll else 0)

    def bookmark_icon(self, saved):
        self.save_btn.setIcon(icon("saved", self.c["accent" if saved else "ink"], bool(saved)))
        text = "Usuń z zapisanych" if saved else "Zapisz artykuł"
        self.save_btn.setToolTip(text + " (Ctrl+D)")
        self.save_btn.setAccessibleName(text)

    def save_article(self):
        index = self.topics.currentIndex()
        if not index.isValid() or self.current_id is None:
            return
        item = self.model.items[index.row()]
        item["saved"] = not item["saved"]
        self.library.set_flags(item)
        self.bookmark_icon(item["saved"])
        self.model.dataChanged.emit(index, index)
        if self.scope == "saved" and not item["saved"]:
            self.load_list()

    def open_article(self):
        self.open_link(QUrl(self.current_link))

    def open_link(self, url):
        if web_url(url.toString()) and not QDesktopServices.openUrl(url):
            self.status.setText("Nie udało się otworzyć przeglądarki.")

    def add_feed(self):
        value, ok = QInputDialog.getText(self, "Dodaj kanał", "Adres URL kanału RSS lub Atom")
        if not ok:
            return
        url = web_url(value)
        if not url:
            QMessageBox.warning(self, "Nieprawidłowy adres", "Podaj adres z http:// lub https://.")
            return
        self.subscribe({url: ""})

    def import_opml(self):
        path, _ = QFileDialog.getOpenFileName(self, "Importuj OPML", "",
                                               "Pliki OPML (*.opml *.xml *.OPML);;Wszystkie pliki (*)")
        if not path:
            return
        try:
            with open(path, "rb") as file:
                channels = subscriptions(file.read(MAX_SIZE + 1))
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Nie można zaimportować kanałów", str(error))
            return
        self.subscribe(channels)

    def subscribe(self, channels):
        added = self.library.subscribe(channels)
        if not added:
            self.status.setText("Kanały są już na liście.")
            return
        self.scope = added[0][0] if len(added) == 1 else "all"
        self.current_id = None
        self.search.clear()
        self.start_jobs(added)
        self.reload()

    def feed_menu(self, pos):
        item = self.sidebar.itemAt(pos)
        data = item.data(Qt.UserRole) if item else None
        if not data:
            return
        scope = data[0]
        if isinstance(scope, int):
            feed = scope
            unread = data[2]
        elif scope in ("all", "unread"):
            feed = None
            unread = self.counters["unread"].data(Qt.UserRole)[2]
        else:
            return

        menu = QMenu(self)
        mark = menu.addAction("Oznacz wszystkie jako przeczytane")
        mark.setEnabled(unread > 0)
        if feed is not None:
            menu.addSeparator()
            remove = menu.addAction("Usuń kanał…")
        chosen = menu.exec(self.sidebar.viewport().mapToGlobal(pos))
        menu.deleteLater()
        if chosen == mark:
            self.library.mark_all_read(feed)
            self.reload()
        elif feed is not None and chosen == remove:
            answer = QMessageBox.question(self, "Usuń kanał",
                f"Usunąć kanał „{data[1]}” wraz z jego artykułami?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer == QMessageBox.Yes:
                self.library.remove(feed)
                if self.scope == feed:
                    self.scope = "all"
                self.reload()

    def refresh(self):
        self.start_jobs([(c["id"], c["url"]) for c in self.channels])

    def start_jobs(self, jobs):
        for feed, url in jobs:
            if feed not in self.pending:
                self.pending.add(feed)
                self.pool.start(Fetch(feed, url, self.results))
        if self.pending:
            self.refresh_btn.setEnabled(False)
            self.status.setText(f"Odświeżanie… ({len(self.pending)})")

    def received(self, feed, name, articles, error):
        self.library.update(feed, name, articles, error)
        self.pending.remove(feed)
        if self.pending:
            self.status.setText(f"Odświeżanie… ({len(self.pending)})")
            if len(self.pending) % 10 == 0:
                self.reload()
            return
        self.refresh_btn.setEnabled(True)
        self.reload()
        failures = sum(bool(c["error"]) for c in self.channels)
        self.status.setText(f"Błędy kanałów ({failures})" if failures
                            else datetime.now().strftime("Odświeżono o %H:%M"))

    def closeEvent(self, event):
        self.pool.clear()
        if self.settings:
            self.settings.setValue("geometry", self.saveGeometry())
            self.settings.setValue("panes", self.split.saveState())
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Prasa")
    app.setOrganizationName("Prasa")
    directory = Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation))
    directory.mkdir(parents=True, exist_ok=True)
    win = Reader(Library(directory / "prasa.sqlite3"), QSettings())
    win.show()
    QTimer.singleShot(0, win.refresh)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
