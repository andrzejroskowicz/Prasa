import os
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPointF, Qt, QUrl
from PySide6.QtGui import QImage, QWindow
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from desktop import apply_colors, configure_style
from feeds import parse_feed, subscriptions
from favicons import read_icon
from library import Library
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

    def test_opml(self):
        data = b"""<opml version="2.0"><body><outline text="Folder">
        <outline xmlUrl="https://example.org/rss" text="Nazwa"/>
        <outline xmlUrl="https://example.org/rss" text="Inna"/>
        <outline xmlUrl="file:///tmp/feed.xml"/></outline></body></opml>"""
        self.assertEqual(subscriptions(data), {BASE: "Nazwa"})
        for broken in (b"<opml/>", b"<rss/>", b"<"):
            with self.assertRaises(ValueError):
                subscriptions(broken)

    def test_atom_icon(self):
        icons = []
        parse_feed(b"""<feed xmlns="http://www.w3.org/2005/Atom"><title>Atom</title>
            <icon>/images/site.png</icon><link href="/blog"/></feed>""", BASE, icons)
        self.assertEqual(icons[:2], ["https://example.org/blog", "https://example.org/images/site.png"])
        self.assertIsNone(read_icon(b"<html>404</html>"))
        self.assertIsNone(read_icon(b"x" * (512 * 1024 + 1)))

    def test_persistence(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "library.db"
            library = Library(path)
            channel = library.subscribe({BASE: ""})[0][0]
            self.assertFalse(library.subscribe({BASE: ""}))
            library.update(channel, *parse_feed(RSS, BASE))
            item = library.headlines(channel)[0]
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
        self.reader.pool.waitForDone(2000)
        self.reader.cache.pool.waitForDone(3000)
        self.window.close()
        self.engine.deleteLater()
        self.app.sendPostedEvents(None, QEvent.DeferredDelete)
        self.db.db.close()

    def find(self, name, item=None):
        if item is None:
            item = self.window.contentItem()
        if item.objectName() == name and item.isVisible():
            return item
        for child in item.childItems():
            match = self.find(name, child)
            if match:
                return match
        return None

    def click(self, name, button=Qt.LeftButton):
        item = self.find(name)
        self.assertIsNotNone(item, name)
        point = item.mapToScene(QPointF(item.width()/2, item.height()/2)).toPoint()
        QTest.mouseClick(self.window, button, pos=point)

    def test_click_arrows_and_browser(self):
        self.click("topic-0")
        self.assertEqual(self.db.channels()[0]["unread"], 2)
        QTest.qWait(40)
        self.assertEqual(self.find("headline").property("text"), "Żółta łódź")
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
        self.assertIsNotNone(self.find("export"))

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
        self.click("scope-unread")
        self.assertEqual(self.reader.selected, -1)
        QTest.keyClick(self.window, Qt.Key_Down)
        self.assertEqual(self.reader.story["title"], "Żółta łódź")
        QTest.keyClick(self.window, Qt.Key_Down)
        self.assertEqual(self.reader.story["title"], "Drugi")
        self.click("scope-all")
        self.click("scope-unread")
        self.assertEqual(self.reader.topics.rowCount(), 1)
        self.assertEqual(self.reader.selected, -1)

    def menu(self, scope, choose=True):
        self.click(f"scope-{scope}", Qt.RightButton)
        QTest.qWait(120)
        action = self.find("mark-read")
        self.assertIsNotNone(action)
        self.assertEqual(action.property("text"), "Oznacz wszystkie jako przeczytane")
        if choose and action.isEnabled():
            self.click("mark-read")
        else:
            QTest.keyClick(self.window, Qt.Key_Escape)
        enabled = action.isEnabled()
        QTest.qWait(150)
        return enabled

    def add_other(self):
        channel = self.db.subscribe({"https://example.org/another": "Inny"})[0][0]
        self.db.update(channel, *parse_feed(RSS, BASE))
        self.reader.reload()
        QTest.qWait(40)
        return channel

    def test_mark_channel_read(self):
        other = self.add_other()
        self.reader.search("Drugi")
        self.assertTrue(self.menu(self.channel))
        self.assertTrue(all(x["seen"] for x in self.db.headlines(self.channel)))
        self.assertEqual([x["feed"] for x in self.db.headlines("unread")], [other] * 3)
        self.assertEqual(self.reader.view["unread"], 3)
        self.assertFalse(self.menu(self.channel))
        self.assertEqual(self.reader.topics.rowCount(), 2)

    def test_mark_everything_from_all(self):
        self.add_other()
        self.click("topic-1")
        self.click("bookmark")
        current = self.reader.story["id"]
        self.assertTrue(self.menu("all"))
        self.assertFalse(self.db.headlines("unread"))
        self.assertEqual(self.reader.story["id"], current)
        self.assertEqual(self.db.headlines("saved")[0]["id"], current)
        self.assertFalse(self.menu("all"))

    def test_mark_everything_from_unread(self):
        self.click("scope-unread")
        self.menu("unread")
        self.assertFalse(self.db.headlines("unread"))
        self.assertEqual(self.reader.topics.rowCount(), 0)
        self.db.update(self.channel, *parse_feed(RSS, BASE))
        self.assertFalse(self.db.headlines("unread"))

    def test_cancel_and_saved_do_not_mark(self):
        self.click("scope-saved", Qt.RightButton)
        self.assertIsNone(self.find("mark-read"))
        self.menu("all", choose=False)
        self.menu(self.channel, choose=False)
        self.assertEqual(len(self.db.headlines("unread")), 3)

    def test_bookmark_and_search(self):
        self.click("topic-2")
        QTest.keyClick(self.window, Qt.Key_D, Qt.ControlModifier)
        self.click("scope-saved")
        self.assertEqual(self.reader.topics.rowCount(), 1)
        self.click("scope-all")
        QTest.keyClick(self.window, Qt.Key_F, Qt.ControlModifier)
        self.find("search").setProperty("text", "ŁÓDŹ")
        self.assertEqual(self.reader.topics.rowCount(), 1)
        QTest.keyClick(self.window, Qt.Key_Escape)
        self.assertEqual(self.reader.topics.rowCount(), 3)

    def test_add_dialog(self):
        QTest.keyClick(self.window, Qt.Key_N, Qt.ControlModifier)
        QTest.qWait(400)
        address = self.find("address")
        self.assertIsNotNone(address)
        address.setProperty("text", "file:///tmp/invalid")
        QTest.keyClick(self.window, Qt.Key_Return)
        self.assertEqual(len(self.db.channels()), 1)
        address.setProperty("text", "https://example.com/new")
        with patch.object(self.reader, "start_jobs"):
            QTest.keyClick(self.window, Qt.Key_Return)
        self.assertEqual(len(self.db.channels()), 2)
        self.assertEqual(self.reader.title, "example.com")

    def test_remove_feed(self):
        other = self.add_other()
        self.click(f"scope-{other}")
        self.reader.removeFeed(other)
        self.assertEqual(self.reader.view["scope"], "all")
        self.assertEqual(self.reader.unread, 3)
        self.assertEqual(self.reader.topics.rowCount(), 3)

    def wait_refresh(self):
        deadline = time.monotonic() + 4
        while self.reader.pending and time.monotonic() < deadline:
            QTest.qWait(20)
        self.assertFalse(self.reader.pending)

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
