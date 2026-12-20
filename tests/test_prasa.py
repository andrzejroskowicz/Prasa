import os
import sqlite3
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPoint, QPointF, QStandardPaths, Qt, QUrl
from PySide6.QtGui import QImage, QPainter, QWheelEvent, QWindow
from PySide6.QtQml import QJSValue
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from desktop import apply_colors, configure_style
from feeds import article_blocks, discover, parse_feed, subscriptions
from favicons import read_icon
from library import Library
from i18n import translate
from session import import_previous_library, library_path, writable_database
from prasa import QDesktopServices, Reader, load_window

BASE = "https://example.org/rss"
RSS = """<rss version="2.0"><channel><title>Gazeta</title>
<item><title>Żółta łódź</title><link>https://example.org/1</link>
<guid isPermaLink="false">numer1</guid>
<description><![CDATA[<p>Akapit <a href="/abc">wpisu</a></p>
<img src="file:///tmp/no"><a href="file:///tmp/no">tekst</a>]]></description></item>
<item><title>Drugi</title><link>https://example.org/2</link></item>
<item><title>Trzeci</title><link>https://example.org/3</link></item>
</channel></rss>""".encode()


class DataTests(unittest.TestCase):
    def test_atom(self):
        atom = b"""<feed xmlns="http://www.w3.org/2005/Atom"><title>Atom</title>
        <entry><title>Test</title><id>urn:abc</id><link href="/test"/>
        <updated>2025-01-01T00:00:00Z</updated><content type="text">a &lt; b</content>
        </entry></feed>"""
        name, entries = parse_feed(atom, BASE)
        self.assertEqual(name, "Atom")
        self.assertEqual(entries[0][2], "https://example.org/test")
        self.assertEqual(entries[0][3], "a &lt; b")
        self.assertEqual(entries[0][-1], 1735689600)

    def test_rss_body(self):
        story = parse_feed(RSS, BASE)[1][0]
        self.assertEqual(story[1], "Żółta łódź")
        self.assertIn("https://example.org/abc", story[3])
        self.assertNotIn("file:", story[3])
        self.assertNotIn("<img", story[3])
        with self.assertRaises(ValueError):
            parse_feed(b"<html>Error</html>", BASE)

    def test_photo_sources(self):
        for media in ('<enclosure type="image/webp" url="/photo.webp"/>',
                      '<media:content medium="image" url="/photo.webp"/>',
                      '<media:thumbnail url="/photo.webp"/>'):
            data = (f'<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/">'
                    f'<channel><item><title>A</title>{media}</item></channel></rss>')
            body = parse_feed(data.encode(), BASE)[1][0][3]
            self.assertIn("https://example.org/photo.webp", body)
            self.assertEqual(len(article_blocks(body)), 1)
        data = RSS.replace(b'file:///tmp/no', b'https://example.org/pixel" width="1', 1)
        self.assertNotIn("<prasa-image", parse_feed(data, BASE)[1][0][3])

    def test_discovery(self):
        page = b"""<html><head><base href="/news/">
          <link rel="alternate" type="application/rss+xml" href="file:///tmp/test">
          <link rel="ALTERNATE" type="application/rss+xml; charset=utf-8" href="feed">
          <link rel="alternate" type="application/rss+xml" href="feed"></head></html>"""
        with patch("feeds.fetch_document", side_effect=[(page, "https://site.org/blog"),
                                                         (RSS, BASE)]) as fetch:
            result = discover("https://original.org")
            self.assertEqual(fetch.call_args.args, ("https://site.org/news/feed",))
            self.assertEqual(result.url, BASE)
            self.assertEqual(len(result.articles), 3)
        with patch("feeds.fetch_document", return_value=(page, BASE)):
            with self.assertRaises(ValueError):
                discover(BASE)

    def test_opml(self):
        data = b"""<opml version="2.0"><body><outline text="Folder">
        <outline xmlUrl="https://example.org/rss" text="Nazwa"/>
        <outline xmlUrl="https://example.org/rss" text="Inna"/>
        <outline xmlUrl="file:///tmp/feed.xml"/></outline></body></opml>"""
        self.assertEqual(subscriptions(data), {BASE: "Nazwa"})
        for broken in (b"<opml/>", b"<rss/>", b"<"):
            with self.assertRaises(ValueError):
                subscriptions(broken)

    def test_svg_favicon(self):
        data = b"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 375 300">
            <defs><linearGradient id="a"><stop stop-color="#f00"/></linearGradient></defs>
            <path fill="url(#a)" d="M0 0h375v300H0z"/></svg>"""
        image = read_icon(data)
        self.assertEqual((image.width(), image.height()), (64, 51))
        self.assertEqual(image.pixelColor(20, 20).name(), "#ff0000")
        for extra in (b'<image href="file:///tmp/test"/>', b'<use href="https://example.org"/>',
                      b'<script/>', b'<animate/>'):
            self.assertIsNone(read_icon(data.replace(b"</svg>", extra + b"</svg>")))

    def test_atom_icon(self):
        icons = []
        parse_feed(b"""<feed xmlns="http://www.w3.org/2005/Atom"><title>Atom</title>
            <icon>/images/site.png</icon><link href="/blog"/></feed>""", BASE, icons)
        self.assertEqual(icons[:2], ["https://example.org/blog", "https://example.org/images/site.png"])
        self.assertIsNone(read_icon(b"<html>404</html>"))
        self.assertIsNone(read_icon(b"x" * (512 * 1024 + 1)))

    @patch("session.FLATPAK", True)
    def test_copy_library_once(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, HOST_XDG_DATA_HOME=root):
            source = Path(root) / "Prasa/Prasa/prasa.sqlite3"
            source.parent.mkdir(parents=True)
            dest = Path(root) / "flatpak.sqlite3"
            db = Library(source)
            self.addCleanup(db.db.close)
            channel = db.subscribe({BASE: "Przykład"})[0][0]
            db.update(channel, *parse_feed(RSS, BASE))
            row = db.headlines(feed=channel)[0]
            row.update(saved=True, seen=True)
            db.set_flags(row)
            import_previous_library(dest)
            copy = Library(dest)
            self.addCleanup(copy.db.close)
            self.assertEqual(copy.headlines("saved"), [row])
            copy.mark_all_read()
            import_previous_library(dest)
            self.assertEqual(copy.headlines("unread"), [])
            self.assertEqual(len(db.headlines("unread")), 2)

    @patch("session.FLATPAK", True)
    def test_flatpak_recovers_readonly_library(self):
        for readonly_folder in (False, True):
            with self.subTest(folder=readonly_folder), tempfile.TemporaryDirectory() as root:
                data = Path(root) / "data"
                directory = data / "Prasa/Prasa"
                directory.mkdir(parents=True)
                source = directory / "prasa.sqlite3"
                db = Library(source)
                feed = db.subscribe({BASE: "Moje wiadomości"})[0][0]
                db.update(feed, *parse_feed(RSS, BASE))
                row = db.headlines(feed=feed)[0]
                row.update(saved=True, seen=True)
                db.set_flags(row)
                db.db.execute("PRAGMA user_version=17")
                db.db.close()
                original = source.read_bytes()
                with patch.dict(os.environ, XDG_DATA_HOME=str(data), HOST_XDG_DATA_HOME=root):
                    self.assertEqual(library_path(directory), source)
                    target = directory if readonly_folder else source
                    mode = target.stat().st_mode
                    try:
                        target.chmod(0o500 if readonly_folder else 0o400)
                        if os.access(target, os.W_OK):
                            self.skipTest("User can write despite the file mode")
                        self.assertFalse(writable_database(source))
                        dest = library_path(directory)
                        self.assertNotEqual(dest, source)
                        self.assertTrue(dest.is_relative_to(data))
                        copy = Library(dest)
                        self.assertEqual(copy.headlines("saved"), [row])
                        self.assertEqual(copy.db.execute("PRAGMA user_version").fetchone()[0], 17)
                        copy.mark_all_read()
                        copy.db.close()
                    finally:
                        target.chmod(mode)
                    self.assertEqual(library_path(directory), dest)
                    self.assertEqual(source.read_bytes(), original)
                    reopened = Library(dest)
                    self.assertFalse(reopened.headlines("unread"))
                    reopened.db.close()

    def test_persistence(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "library.db"
            library = Library(path)
            channel = library.subscribe({BASE: ""})[0][0]
            self.assertFalse(library.subscribe({BASE: ""}))
            library.update(channel, *parse_feed(RSS, BASE))
            item = library.headlines(feed=channel)[0]
            item.update(seen=True, saved=True)
            library.set_flags(item)
            library.db.close()
            library = Library(path)
            library.update(channel, *parse_feed(RSS, BASE))
            self.assertEqual(len(library.headlines("all")), 3)
            self.assertEqual(len(library.headlines("unread")), 2)
            self.assertEqual(library.headlines("saved")[0]["id"], item["id"])
            library.remove(channel)
            library.update(channel, *parse_feed(RSS, BASE))
            self.assertFalse(library.headlines("all"))
            library.db.close()


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        os.environ["XDG_CONFIG_HOME"] = cls.folder.name
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setOrganizationName("PrasaTests")
        cls.app.setApplicationName("Reader")
        cls.app.setQuitOnLastWindowClosed(False)
        configure_style(cls.app)

    def setUp(self):
        self.db = Library(":memory:")
        self.channel = self.db.subscribe({BASE: ""})[0][0]
        self.db.update(self.channel, *parse_feed(RSS, BASE))
        self.reader = Reader(self.db, Path(self.folder.name) / "favicons")
        self.engine = load_window(self.reader)
        self.window = self.engine.rootObjects()[0]
        QTest.qWait(70)

    def tearDown(self):
        self.reader.settings.remove("reader")
        self.reader.pool.waitForDone(2000)
        self.reader.cache.pool.waitForDone(3000)
        self.window.close()
        self.engine.deleteLater()
        self.app.sendPostedEvents(None, QEvent.DeferredDelete)
        self.db.db.close()

    def find(self, name):
        # Search in QML to avoid wrapping every KDE control in Python.
        search = self.engine.evaluate("""
            (function find(item, name) {
                if (!item.visible) return null
                if (item.objectName === name) return item
                for (let child of item.children) {
                    const result = find(child, name)
                    if (result) return result
                }
                return null
            })
        """)
        root = self.window.contentItem()
        result = search.call([self.engine.newQObject(root), QJSValue(name)])
        self.assertFalse(result.isError(), result.toString())
        return None if result.isNull() else result

    def click(self, name, button=Qt.LeftButton):
        item = self.find(name)
        self.assertIsNotNone(item, name)
        center = self.engine.evaluate("(item => item.mapToItem(null, item.width/2, item.height/2))")
        pos = center.call([item])
        point = QPointF(pos.property("x").toNumber(), pos.property("y").toNumber()).toPoint()
        QTest.mouseClick(self.window, button, pos=point)

    def test_settings_and_timer(self):
        reader = self.reader
        self.assertEqual(reader.options, dict(automatic=True, startup=True,
                                             notifications=False, background=False, interval=15))
        reader.setOptions(False, False, False, False)
        with patch.object(reader.pool, "start") as start:
            reader.start()
            self.assertFalse(reader.timer.isActive())
            start.assert_not_called()
            reader.setOptions(False, False, True, False)
            self.assertFalse(reader.timer.isActive())
            self.assertFalse(reader.options["background"])
            self.assertFalse(reader.options["automatic"])
            self.assertTrue(Reader(self.db).options["notifications"])
            for minutes in (5, 15, 30, 60, 120):
                reader.setOptions(True, False, True, False, minutes)
                self.assertTrue(reader.timer.isActive())
                self.assertEqual(reader.timer.interval(), minutes * 60_000)
                self.assertEqual(Reader(self.db).options["interval"], minutes)
            reader.timer.timeout.emit()
            reader.timer.timeout.emit()
            reader.refresh()
            start.assert_called_once()
            reader.received(self.channel, "", [], "offline", None)
            self.assertFalse(reader.busy)

    def test_readonly_refresh_finishes_and_can_retry(self):
        reader = self.reader
        self.db.subscribe({f"https://example.org/{i}": str(i) for i in range(9)})
        reader.reload()
        reader.setOptions(True, False, True, True)
        notices, messages = [], []
        reader.newArticles.connect(lambda n, feeds: notices.append((n, feeds)))
        reader.message.connect(messages.append)
        with patch.object(reader.pool, "start"):
            self.db.db.execute("PRAGMA query_only=ON")
            reader.refresh_periodically()
            self.assertEqual(len(reader.pending), 10)
            for feed in list(reader.pending):
                reader.received(feed, "Nowy", [], "", None)
            self.assertFalse(reader.busy)
            self.assertFalse(reader.periodic)
            self.assertFalse(reader.notifying)
            self.assertEqual(reader.progress, translate("Database error"))
            self.assertEqual(len(messages), 1)
            self.assertEqual(messages[0], translate("The database is read-only. Quit Prasa and reopen it."))
            self.assertFalse(notices)
            self.db.db.execute("PRAGMA query_only=OFF")
            reader.refresh()
            self.assertEqual(len(reader.pending), 10)
            for feed in list(reader.pending):
                reader.received(feed, "", [("a", "Dodany", "", "", "", None)], "", None)
            self.assertFalse(reader.busy)
            self.assertEqual(notices, [(10, 10)])
            self.assertTrue(reader.progress.startswith(translate("Refreshed at {time}").split("{time}")[0]))

    def test_partial_refresh_reports_only_committed_articles(self):
        reader = self.reader
        other = self.add_other()
        reader.setOptions(True, False, True, True)
        notices = []
        reader.newArticles.connect(lambda n, feeds: notices.append((n, feeds)))
        with patch.object(reader.pool, "start"):
            reader.refresh()
            rows = [("a", "Dodany", "", "", "", None)]
            reader.received(self.channel, "", rows, "", None)
            self.db.db.execute("PRAGMA query_only=ON")
            reader.received(other, "", rows, "", None)
        self.assertFalse(reader.busy)
        self.assertEqual(reader.progress, translate("Database error"))
        self.assertEqual(notices, [(1, 1)])
        self.assertEqual(len(self.db.headlines(feed=self.channel)), 4)
        self.assertEqual(len(self.db.headlines(feed=other)), 3)

    def test_readonly_keeps_unread_count_and_bookmarks(self):
        self.db.db.execute("PRAGMA query_only=ON")
        self.reader.select(0)
        self.assertEqual(self.reader.story["title"], "Żółta łódź")
        self.assertFalse(self.reader.topics.items[0]["seen"])
        self.assertEqual(self.reader.unread, 3)
        self.reader.toggleSaved()
        self.assertFalse(self.reader.topics.items[0]["saved"])
        self.reader.markRead("all")
        self.reader.removeFeed(self.channel)
        self.assertEqual(len(self.db.headlines("unread")), 3)

    def test_notification_batch_and_unread_selection(self):
        reader = self.reader
        other = self.add_other()
        reader.setOptions(True, False, True, True)
        notices = []
        reader.newArticles.connect(lambda n, feeds: notices.append((n, feeds)))
        reader.changeFilter("unread")
        reader.select(0)
        selected = reader.story["id"]
        fresh = [("a", "Nowy", "", "", "", None), ("b", "Kolejny", "", "", "", None)]
        with patch.object(reader.pool, "start"):
            reader.timer.timeout.emit()
            reader.received(other, "", fresh, "", None)
            self.assertEqual(notices, [])
            reader.received(self.channel, "", fresh[:1], "", None)
            self.assertEqual(reader.story["id"], selected)
            self.assertEqual(notices, [(3, 2)])
            reader.refresh()
            reader.received(other, "", fresh, "", None)
            reader.received(self.channel, "", [], "offline", None)
            reader.subscribe({"https://example.org/new": ""})
            reader.received(next(iter(reader.pending)), "", fresh, "", None)
            self.assertEqual(notices, [(3, 2)])

    def test_settings_cancel(self):
        self.click("app-menu")
        QTest.qWait(200)
        self.click("settings")
        QTest.qWait(300)
        interval = self.find("interval")
        self.assertEqual(interval.property("currentIndex").toInt(), 2)
        interval.setProperty("currentIndex", QJSValue(0))
        self.click("notifications")
        self.assertFalse(self.find("background").property("checked").toBool())
        self.assertTrue(self.find("background").property("enabled").toBool())
        self.assertEqual(interval.property("currentIndex").toInt(), 0)
        self.assertTrue(interval.property("enabled").toBool())
        QTest.keyClick(self.window, Qt.Key_Escape)
        QTest.qWait(250)
        self.assertFalse(self.reader.options["notifications"])
        self.assertTrue(self.reader.options["automatic"])

    def test_menu_with_hidden_sidebar(self):
        QTest.keyClick(self.window, Qt.Key_F9)
        QTest.qWait(100)
        self.assertIsNone(self.find("channels"))
        self.click("app-menu")
        QTest.qWait(200)
        self.assertIsNotNone(self.find("import"))
        self.assertIsNotNone(self.find("export"))
        self.click("about")
        QTest.qWait(300)
        self.assertIsNotNone(self.find("project-page"))
        QTest.keyClick(self.window, Qt.Key_Escape)
        QTest.qWait(250)
        QTest.keyClick(self.window, Qt.Key_F9)

    def test_responsive_navigation(self):
        size = self.window.size()
        try:
            QTest.keyClick(self.window, Qt.Key_F9)
            QTest.qWait(80)
            self.assertIsNone(self.find("channels"))
            QTest.keyClick(self.window, Qt.Key_F9)
            QTest.qWait(80)
            self.assertIsNotNone(self.find("channels"))
            self.window.resize(740, 670)
            QTest.qWait(100)
            self.assertIsNone(self.find("channels"))
            self.assertIsNotNone(self.find("article-pane"))
            self.window.resize(390, 750)
            QTest.qWait(100)
            self.assertIsNone(self.find("article-pane"))
            self.click("topic-1")
            QTest.qWait(100)
            self.assertEqual(self.reader.story["title"], "Drugi")
            self.assertIsNone(self.find("topics"))
            self.click("leading-" + translate("Preview"))
            QTest.qWait(100)
            self.click("leading-" + translate("All Feeds"))
            QTest.qWait(350)
            self.click("scope-" + str(self.channel))
            QTest.qWait(350)
            self.assertEqual(self.reader.scope, str(self.channel))
            self.click("filter-unread")
            QTest.qWait(350)
            self.assertEqual(self.reader.scope, str(self.channel))
            self.assertEqual(self.reader.view["filter"], "unread")
            self.assertIsNotNone(self.find("topics"))
            self.assertEqual(self.reader.topics.rowCount(), 2)
        finally:
            self.window.resize(size)
            QTest.qWait(100)

    def test_article_photo(self):
        requests = []
        png = (Path(__file__).parents[1] / "Prasa.png").read_bytes()

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                requests.append(self.path)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(png)

            def log_message(self, *args):
                pass

        with HTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}/photo.png?a=1&amp;b=2"
                rss = RSS.replace(b'<img src="file:///tmp/no">',
                                  f'<img src="{url}"><img src="{url}">'.encode())
                self.db.update(self.channel, *parse_feed(rss, BASE))
                self.assertEqual(requests, [])
                self.reader.select(0)
                deadline = time.monotonic() + 3
                while self.find("article-photo") is None and time.monotonic() < deadline:
                    QTest.qWait(20)
                self.assertIsNotNone(self.find("article-photo"))
                self.assertGreater(self.find("article-photo").property("height").toNumber(), 0)
                self.assertEqual(requests, ["/photo.png?a=1&b=2"])
                self.assertEqual(len(self.reader.story["blocks"]), 3)
            finally:
                server.shutdown()
                thread.join()

    def test_long_article_scrolling(self):
        body = "<p>Text with <b>formatting</b></p>" * 400
        rows = [(str(i), "Title", "", body, "", None) for i in range(50)]
        self.db.update(self.channel, "Test", rows)
        self.reader.reload()
        self.reader.select(0)
        QTest.qWait(100)
        center = self.engine.evaluate("(item => item.mapToItem(null, item.width/2, item.height/2))")
        steps = []
        for name in ("topics", "preview"):
            view = self.find(name)
            pos = center.call([view])
            point = QPointF(pos.property("x").toNumber(), pos.property("y").toNumber())

            def offset():
                return view.property("contentY").toNumber()

            def wheel():
                QTest.wheelEvent(self.window, point, QPoint(0, -120))

            def gesture(pixels, phase):
                event = QWheelEvent(point, point, QPoint(0, pixels), QPoint(0, 2 * pixels),
                                    Qt.NoButton, Qt.NoModifier, phase, False,
                                    Qt.MouseEventSynthesizedBySystem)
                event.setTimestamp(int(time.monotonic() * 1000))
                self.app.sendEvent(self.window, event)

            start = offset()
            wheel()
            QTest.qWait(300)
            step = offset() - start
            self.assertGreater(step, 0)
            steps.append(step)
            for _ in range(6):
                wheel()
                QTest.qWait(20)
            QTest.qWait(300)
            self.assertAlmostEqual(offset() - start, 7 * step, delta=2)

            # Wayland touchpads can supply both angle and pixel deltas.
            before = offset()
            gesture(0, Qt.ScrollBegin)
            for _ in range(6):
                gesture(-24, Qt.ScrollUpdate)
                QTest.qWait(16)
            self.assertGreater(offset(), before)
            release = offset()
            gesture(0, Qt.ScrollEnd)
            QTest.qWait(150)
            self.assertGreater(offset(), release)
            QTest.qWait(600)

        self.assertAlmostEqual(steps[0], steps[1], delta=1)
        # Switching while a wheel animation is active must stop the previous article.
        wheel()
        QTest.qWait(25)
        self.reader.select(1)
        QTest.qWait(300)
        self.assertAlmostEqual(offset(), 0, delta=1)

    def test_click_arrows_and_browser(self):
        self.click("topic-0")
        self.assertEqual(self.db.channels()[0]["unread"], 2)
        QTest.qWait(40)
        self.assertEqual(self.find("headline").property("text").toString(), "Żółta łódź")
        with patch.object(QDesktopServices, "openUrl", return_value=True) as opened:
            self.click("headline")
            opened.assert_called_once_with(QUrl("https://example.org/1"))
        self.click("topic-0")
        QTest.keyClick(self.window, Qt.Key_Down)
        self.assertEqual(self.reader.story["title"], "Drugi")
        self.assertEqual(self.db.channels()[0]["unread"], 1)
        QTest.keyClick(self.window, Qt.Key_Up)
        self.assertEqual(self.reader.story["title"], "Żółta łódź")
        self.assertEqual(self.reader.view["unread"], 1)

    def test_live_color_scheme(self):
        palette = self.app.palette()
        path = Path(self.folder.name) / "test.colors"
        try:
            for rgb, expected in [("231,240,245", "#e7f0f5"), ("30,35,40", "#1e2328")]:
                path.write_text("[Colors:View]\nBackgroundNormal=" + rgb + "\n")
                apply_colors(self.app, path, refresh=True)
                QTest.qWait(120)
                image = self.window.grabWindow()
                self.assertEqual(image.pixelColor(image.width()-50, image.height()-50).name(), expected)
        finally:
            self.app.setProperty("KDE_COLOR_SCHEME_PATH", "")
            self.app.setPalette(palette)

    def test_symbolic_tray_icon(self):
        # Plasma resolves IconName on the host (see test_tray.py). Render the
        # installed Breeze assets without relying on the offscreen Qt icon cache.
        for theme, dark in (("breeze", False), ("breeze-dark", True)):
            with self.subTest(theme=theme):
                relative = f"icons/{theme}/actions/22/rss-symbolic.svg"
                path = QStandardPaths.locate(QStandardPaths.GenericDataLocation, relative)
                self.assertTrue(path, f"Missing {relative} from breeze-icons")
                renderer = QSvgRenderer(path)
                self.assertTrue(renderer.isValid(), path)
                image = QImage(22, 22, QImage.Format_ARGB32_Premultiplied)
                image.fill(Qt.transparent)
                with QPainter(image) as painter:
                    renderer.render(painter)
                pixels = [image.pixelColor(x, y) for x in range(image.width())
                          for y in range(image.height()) if image.pixelColor(x, y).alpha() > 200]
                self.assertTrue(pixels, path)
                level = sum(color.lightnessF() for color in pixels) / len(pixels)
                self.assertGreater(level if dark else 1 - level, 0.6, path)

    def test_active_header(self):
        path = Path(self.folder.name) / "headers.colors"
        other = QWindow()
        other.resize(200, 150)
        other.show()
        palette = self.app.palette()
        try:
            path.write_text("[Colors:Header]\nBackgroundNormal=41,44,48\n"
                            "[Colors:Header][Inactive]\nBackgroundNormal=32,35,38\n")
            apply_colors(self.app, path, refresh=True)
            for focus, color in [(self.window, "#292c30"), (other, "#202326")]:
                focus.requestActivate()
                QTest.qWait(170)
                shot = self.window.grabWindow()
                for x in (100, 440, 780):
                    self.assertEqual(shot.pixelColor(x, 4).name(), color)
        finally:
            other.close()
            self.app.setProperty("KDE_COLOR_SCHEME_PATH", "")
            self.app.setPalette(palette)

    def test_export_all_from_filtered_view(self):
        url = "https://example.com/wiadomosci?lang=pl&view=1"
        title = 'Łódź & świat <kanał> "1"'
        self.db.subscribe({url: title})
        self.reader.reload()
        self.reader.changeScope(str(self.channel))
        self.reader.search("Drugi")
        path = Path(self.folder.name) / "Prasa test.opml"
        self.reader.exportOpml(QUrl.fromLocalFile(str(path)))
        self.assertEqual(subscriptions(path.read_bytes()), {BASE: "Gazeta", url: title})
        self.assertEqual(self.reader.unread, 3)
        self.assertIsNone(self.find("export"))

    def test_icon_discovery_and_cache(self):
        requests = []
        png = (Path(__file__).parents[1] / "Prasa.png").read_bytes()

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                requests.append(self.path)
                if self.path == "/favicon.ico":
                    self.send_error(404)
                    return
                self.send_response(200)
                if self.path == "/":
                    self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write({"/rss": RSS, "/": b'<link rel="icon" href="logo.png">',
                                  "/logo.png": png}[self.path])

            def log_message(self, *args):
                pass

        with HTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}/rss"
                self.reader.addFeed(url)
                self.wait_refresh()
                feed = self.reader.scope
                deadline = time.monotonic() + 3
                while self.reader.cache.pending and time.monotonic() < deadline:
                    QTest.qWait(25)
                self.assertIn(feed, self.reader.icons)
                image = QImage(QUrl(self.reader.icons[feed]).toLocalFile())
                self.assertEqual(image.width(), 64)
                self.assertIsNotNone(self.find("favicon-" + feed))
                self.reader.reload()
                self.reader.start_jobs([(int(feed), url)])
                self.wait_refresh()
                self.assertFalse(self.reader.cache.pending)
                self.assertEqual(requests.count("/logo.png"), 1)
            finally:
                server.shutdown()
                thread.join()

    def test_unread_navigation(self):
        self.click("filter-unread")
        self.assertEqual(self.reader.selected, -1)
        QTest.keyClick(self.window, Qt.Key_Down)
        self.assertEqual(self.reader.story["title"], "Żółta łódź")
        QTest.keyClick(self.window, Qt.Key_Down)
        self.assertEqual(self.reader.story["title"], "Drugi")
        self.click("filter-all")
        self.click("filter-unread")
        self.assertEqual(self.reader.topics.rowCount(), 1)
        self.assertEqual(self.reader.selected, -1)

    def menu(self, target, choose=True):
        self.click(target, Qt.RightButton)
        QTest.qWait(120)
        action = self.find("mark-read")
        self.assertIsNotNone(action)
        self.assertEqual(action.property("text").toString(), translate("Mark All as Read"))
        enabled = action.property("enabled").toBool()
        if choose and enabled:
            self.click("mark-read")
        else:
            QTest.keyClick(self.window, Qt.Key_Escape)
        QTest.qWait(150)
        return enabled

    def add_other(self):
        channel = self.db.subscribe({"https://example.org/another": "Inny"})[0][0]
        self.db.update(channel, *parse_feed(RSS, BASE))
        self.reader.reload()
        QTest.qWait(40)
        return channel

    def test_filters_follow_selected_feed(self):
        other = self.add_other()
        for feed in (self.channel, other):
            saved, read, _ = self.db.headlines(feed=feed)
            self.db.set_flags(dict(saved, seen=True, saved=True))
            self.db.set_flags(dict(read, seen=True))
        self.reader.reload()
        QTest.qWait(50)

        def feeds():
            return [item["feed"] for item in self.reader.topics.items]

        self.click(f"scope-{self.channel}")
        self.assertEqual(feeds(), [self.channel] * 3)
        self.assertEqual(self.reader.view["unread"], 1)
        self.assertEqual(self.reader.view["totalUnread"], 2)
        self.click("filter-unread")
        self.assertEqual(feeds(), [self.channel])
        self.assertFalse(self.reader.topics.items[0]["seen"])
        self.assertTrue(self.find(f"scope-{self.channel}").property("highlighted").toBool())
        self.click("filter-saved")
        self.assertEqual(feeds(), [self.channel])
        self.assertTrue(self.reader.topics.items[0]["saved"])
        self.click("scope-all")
        self.assertCountEqual(feeds(), [self.channel, other])
        self.assertTrue(all(item["saved"] for item in self.reader.topics.items))
        self.click("filter-unread")
        self.assertCountEqual(feeds(), [self.channel, other])
        self.click(f"scope-{other}")
        self.assertEqual(feeds(), [other])
        self.click("filter-all")
        self.assertEqual(feeds(), [other] * 3)
        self.click("filter-saved")
        self.click("topic-0")
        self.click("bookmark")
        self.assertEqual(feeds(), [])
        self.click("scope-all")
        self.assertEqual(feeds(), [self.channel])

    def test_filter_menu_marks_selected_feed_only(self):
        other = self.add_other()
        self.click(f"scope-{self.channel}")
        self.click("filter-unread")
        self.assertTrue(self.menu("filter-unread"))
        self.assertEqual(self.reader.topics.rowCount(), 0)
        self.assertEqual(self.reader.view["unread"], 0)
        self.assertEqual(self.reader.view["totalUnread"], 3)
        self.assertFalse(self.menu("filter-all"))
        self.assertEqual([x["feed"] for x in self.db.headlines("unread")], [other] * 3)
        self.click("scope-all", Qt.RightButton)
        QTest.qWait(120)
        self.assertIsNone(self.find("remove-feed"))
        self.click("mark-read")
        self.assertFalse(self.db.headlines("unread"))

    def test_mark_channel_read(self):
        other = self.add_other()
        self.reader.search("Drugi")
        self.assertTrue(self.menu(f"scope-{self.channel}"))
        self.assertTrue(all(x["seen"] for x in self.db.headlines(feed=self.channel)))
        self.assertEqual([x["feed"] for x in self.db.headlines("unread")], [other] * 3)
        self.assertEqual(self.reader.view["unread"], 3)
        self.assertFalse(self.menu(f"scope-{self.channel}"))
        self.assertEqual(self.reader.topics.rowCount(), 2)

    def test_mark_everything_from_all(self):
        self.add_other()
        self.click("topic-1")
        self.click("bookmark")
        current = self.reader.story["id"]
        self.assertTrue(self.menu("filter-all"))
        self.assertFalse(self.db.headlines("unread"))
        self.assertEqual(self.reader.story["id"], current)
        self.assertEqual(self.db.headlines("saved")[0]["id"], current)
        self.assertFalse(self.menu("filter-all"))

    def test_mark_everything_from_unread(self):
        self.click("filter-unread")
        self.menu("filter-unread")
        self.assertFalse(self.db.headlines("unread"))
        self.assertEqual(self.reader.topics.rowCount(), 0)
        self.db.update(self.channel, *parse_feed(RSS, BASE))
        self.assertFalse(self.db.headlines("unread"))

    def test_cancel_and_saved_do_not_mark(self):
        self.click("filter-saved", Qt.RightButton)
        self.assertIsNone(self.find("mark-read"))
        self.menu("filter-all", choose=False)
        self.menu(f"scope-{self.channel}", choose=False)
        self.assertEqual(len(self.db.headlines("unread")), 3)

    def test_search_keeps_focus_until_enter(self):
        QTest.keyClick(self.window, Qt.Key_F, Qt.ControlModifier)
        field = self.find("search")
        for letter in "drugi":
            QTest.keyClick(self.window, letter)
            QTest.qWait(350)
            self.assertTrue(field.property("activeFocus").toBool(), letter)
            self.assertEqual(self.reader.selected, -1)
            self.assertEqual(self.reader.unread, 3)
        self.assertEqual(self.reader.query, "drugi")
        self.assertEqual(self.reader.topics.rowCount(), 1)
        QTest.keyClick(self.window, Qt.Key_X)
        QTest.keyClick(self.window, Qt.Key_Return)
        self.assertEqual(self.reader.topics.rowCount(), 0)
        self.assertTrue(field.property("activeFocus").toBool())
        QTest.keyClick(self.window, Qt.Key_Backspace)
        QTest.keyClick(self.window, Qt.Key_Return)
        self.assertEqual(self.reader.story["title"], "Drugi")
        self.assertEqual(self.reader.unread, 2)
        self.assertTrue(self.find("topics").property("activeFocus").toBool())

    def test_bookmark_and_search(self):
        self.click("topic-2")
        QTest.keyClick(self.window, Qt.Key_D, Qt.ControlModifier)
        self.click("filter-saved")
        self.assertEqual(self.reader.topics.rowCount(), 1)
        self.click("filter-all")
        QTest.keyClick(self.window, Qt.Key_F, Qt.ControlModifier)
        self.find("search").setProperty("text", QJSValue("ŁÓDŹ"))
        self.assertEqual(self.reader.topics.rowCount(), 1)
        QTest.keyClick(self.window, Qt.Key_Escape)
        self.assertEqual(self.reader.topics.rowCount(), 3)

    def test_add_dialog(self):
        QTest.keyClick(self.window, Qt.Key_N, Qt.ControlModifier)
        QTest.qWait(400)
        address = self.find("address")
        self.assertIsNotNone(address)
        address.setProperty("text", QJSValue("file:///tmp/invalid"))
        QTest.keyClick(self.window, Qt.Key_Return)
        self.assertEqual(len(self.db.channels()), 1)
        address.setProperty("text", QJSValue("https://example.com/new"))
        url = "https://example.com/new"
        with patch("feeds.fetch_document", return_value=(b"<html>Error</html>", url)):
            QTest.keyClick(self.window, Qt.Key_Return)
            self.wait_refresh()
        self.assertEqual(len(self.db.channels()), 1)
        self.assertIsNotNone(self.find("add-error"))
        with patch("feeds.fetch_document", return_value=(RSS, url)), patch.object(self.reader.cache, "request"):
            QTest.keyClick(self.window, Qt.Key_Return)
            self.wait_refresh()
        self.assertEqual(len(self.db.channels()), 2)
        self.assertEqual(self.reader.title, "Gazeta")

    def test_choose_feed(self):
        QTest.keyClick(self.window, Qt.Key_N, Qt.ControlModifier)
        QTest.qWait(400)
        url = "https://site.org/"
        page = b"""<link rel="alternate" type="application/rss+xml" href="/rss" title="RSS">
                   <link rel="alternate" type="application/atom+xml" href="/atom" title="Atom">"""
        address = self.find("address")
        address.setProperty("text", QJSValue(url))
        with patch("feeds.fetch_document", return_value=(page, url)):
            QTest.keyClick(self.window, Qt.Key_Return)
            self.wait_refresh()
        choices = self.find("feed-choices")
        self.assertEqual(choices.property("count").toInt(), 2)
        self.assertEqual(len(self.db.channels()), 1)
        choices.setProperty("currentIndex", QJSValue(1))
        with patch("feeds.fetch_document", return_value=(RSS, url + "atom")) as fetch, \
                patch.object(self.reader.cache, "request"):
            self.engine.evaluate("(item => item.accepted())").call([address])
            self.wait_refresh()
            fetch.assert_called_once_with(url + "atom")
        self.assertEqual(len(self.db.channels()), 2)

    def test_verified_duplicate_and_rollback(self):
        with patch("feeds.fetch_document", return_value=(RSS, BASE)):
            result = discover(BASE)
        self.assertIsNone(self.db.add_verified(result))
        result.url = "https://new.example/rss"
        result.articles.append((None, "Broken", "", "", "", None))
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.add_verified(result)
        self.assertEqual(len(self.db.channels()), 1)

    def test_cancel_check(self):
        with patch("feeds.fetch_document", return_value=(RSS, "https://other.org/rss")):
            self.reader.addFeed("https://other.org/rss")
            self.reader.cancelAdd()
            self.reader.pool.waitForDone(2000)
            QTest.qWait(30)
        self.assertEqual(len(self.db.channels()), 1)

    def test_remove_feed(self):
        other = self.add_other()
        self.click(f"scope-{other}")
        self.reader.removeFeed(other)
        self.assertEqual(self.reader.view["scope"], "all")
        self.assertEqual(self.reader.unread, 3)
        self.assertEqual(self.reader.topics.rowCount(), 3)

    def wait_refresh(self):
        deadline = time.monotonic() + 4
        while (self.reader.pending or self.reader.adding) and time.monotonic() < deadline:
            QTest.qWait(20)
        self.assertFalse(self.reader.pending)
        self.assertFalse(self.reader.adding)

    def test_import_and_refresh(self):
        class Handler(BaseHTTPRequestHandler):
            content = RSS

            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(self.content)

            def log_message(self, *args):
                pass

        self.db.remove(self.channel)
        w = self.reader
        w.reload()
        with HTTPServer(("127.0.0.1", 0), Handler) as server, tempfile.TemporaryDirectory() as folder:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}/rss"
                path = Path(folder) / "test.opml"
                path.write_text(f'<opml><body><outline xmlUrl="{url}"/></body></opml>')
                w.importOpml(QUrl.fromLocalFile(str(path)))
                self.wait_refresh()
                self.assertEqual(w.topics.rowCount(), 3)
                self.assertEqual(w.title, "Gazeta")
                QTest.qWait(50)
                self.click("topic-1")
                selected = w.article["id"]
                Handler.content = RSS.replace(b"Drugi", b"Zmieniony")
                self.click("refresh")
                self.wait_refresh()
                self.assertEqual(w.article["id"], selected)
                self.assertIn("Zmieniony", w.story["title"])
                self.assertEqual(self.db.channels()[0]["unread"], 2)
                Handler.content = b"<html>404</html>"
                QTest.keyClick(self.window, Qt.Key_F5)
                self.wait_refresh()
                self.assertTrue(self.db.channels()[0]["error"])
                self.assertEqual(w.topics.rowCount(), 3)
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    unittest.main()
