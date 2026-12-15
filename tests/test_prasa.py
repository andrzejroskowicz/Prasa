import os
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu

from feeds import parse_feed, subscriptions
from library import Library
from prasa import QDesktopServices, Reader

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
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.db = Library(":memory:")
        self.channel = self.db.subscribe({BASE: ""})[0][0]
        self.db.update(self.channel, *parse_feed(RSS, BASE))
        self.w = Reader(self.db)
        self.w.show()
        self.app.processEvents()

    def tearDown(self):
        self.w.close()
        self.w.pool.waitForDone(2000)
        self.w.deleteLater()
        self.app.processEvents()
        self.db.db.close()

    def click_row(self, view, row):
        point = view.visualRect(view.model().index(row, 0)).center()
        QTest.mouseClick(view.viewport(), Qt.LeftButton, pos=point)

    def test_click_arrows_and_browser(self):
        w = self.w
        self.click_row(w.topics, 0)
        self.assertEqual(self.db.channels()[0]["unread"], 2)
        self.assertIn("Żółta łódź", w.browser.toPlainText())
        self.app.processEvents()
        with patch.object(QDesktopServices, "openUrl", return_value=True) as opened:
            cursor = w.browser.document().find("Żółta")
            point = w.browser.cursorRect(cursor).center()
            QTest.mouseClick(w.browser.viewport(), Qt.LeftButton, pos=point)
            opened.assert_called_once_with(QUrl("https://example.org/1"))
        self.click_row(w.topics, 0)
        QTest.keyClick(w.topics, Qt.Key_Down)
        self.assertIn("Drugi", w.browser.toPlainText())
        self.assertEqual(self.db.channels()[0]["unread"], 1)
        QTest.keyClick(w.topics, Qt.Key_Up)
        self.assertIn("Żółta łódź", w.browser.toPlainText())
        self.assertEqual(w.counters["unread"].data(Qt.UserRole)[2], 1)

    def test_unread_navigation(self):
        w = self.w
        self.click_row(w.sidebar, 1)
        self.app.processEvents()
        self.assertIsNone(w.current_id)
        self.assertTrue(w.topics.hasFocus())
        QTest.keyClick(w.topics, Qt.Key_Down)
        self.assertIn("Żółta łódź", w.browser.toPlainText())
        QTest.keyClick(w.topics, Qt.Key_Down)
        self.assertIn("Drugi", w.browser.toPlainText())
        self.click_row(w.sidebar, 0)
        self.click_row(w.sidebar, 1)
        self.assertEqual(w.model.rowCount(), 1)
        self.assertIsNone(w.current_id)

    def sidebar_menu(self, scope, choose=True):
        item = self.w.counters[scope]
        pos = self.w.sidebar.visualItemRect(item).center()
        actions = {}

        def select():
            menu = QApplication.activePopupWidget()
            if not isinstance(menu, QMenu):
                return
            for action in menu.actions():
                if not action.isSeparator():
                    actions[action.text()] = action.isEnabled()
            first = menu.actions()[0]
            if choose and first.isEnabled():
                QTest.mouseClick(menu, Qt.LeftButton, pos=menu.actionGeometry(first).center())
            menu.close()

        timer = QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(select)
        timer.start(0)
        self.w.sidebar.customContextMenuRequested.emit(pos)
        timer.stop()
        return actions

    def test_mark_channel_read(self):
        other = self.db.subscribe({"https://example.com/another": "Inny"})[0][0]
        self.db.update(other, *parse_feed(RSS, BASE))
        self.w.reload()
        self.w.search.setText("Drugi")
        mark = "Oznacz wszystkie jako przeczytane"
        self.assertEqual(self.sidebar_menu(self.channel), {mark: True, "Usuń kanał…": True})
        self.assertTrue(all(x["seen"] for x in self.db.headlines(self.channel)))
        self.assertEqual([x["feed"] for x in self.db.headlines("unread")], [other] * 3)
        self.assertEqual(self.w.counters["unread"].data(Qt.UserRole)[2], 3)
        self.assertFalse(self.sidebar_menu(self.channel)[mark])
        self.assertEqual(self.w.model.rowCount(), 2)
        self.assertEqual(sum(a["seen"] for a in self.w.model.items), 1)

    def test_mark_everything_from_all(self):
        other = self.db.subscribe({"https://example.com/another": "Inny"})[0][0]
        self.db.update(other, *parse_feed(RSS, BASE))
        self.w.reload()
        self.click_row(self.w.topics, 1)
        self.w.save_btn.click()
        current = self.w.current_id
        self.assertEqual(self.sidebar_menu("all"), {"Oznacz wszystkie jako przeczytane": True})
        self.assertFalse(self.db.headlines("unread"))
        self.assertEqual(self.w.current_id, current)
        self.assertEqual(self.db.headlines("saved")[0]["id"], current)
        self.assertTrue(all(a["seen"] for a in self.w.model.items))
        self.assertEqual(self.sidebar_menu("all"), {"Oznacz wszystkie jako przeczytane": False})

    def test_mark_everything_from_unread(self):
        self.click_row(self.w.sidebar, 1)
        self.sidebar_menu("unread")
        self.assertFalse(self.db.headlines("unread"))
        self.assertEqual(self.w.model.rowCount(), 0)
        self.assertEqual(self.w.no_results.text(), "Wszystko przeczytane")
        self.db.update(self.channel, *parse_feed(RSS, BASE))
        self.assertFalse(self.db.headlines("unread"))

    def test_cancel_and_saved_do_not_mark(self):
        self.assertEqual(self.sidebar_menu("saved"), {})
        self.sidebar_menu("all", choose=False)
        self.sidebar_menu(self.channel, choose=False)
        self.assertEqual(len(self.db.headlines("unread")), 3)

    def test_bookmark_and_search(self):
        w = self.w
        self.click_row(w.topics, 2)
        w.save_btn.click()
        self.click_row(w.sidebar, 2)
        self.assertEqual(w.model.rowCount(), 1)
        self.click_row(w.sidebar, 0)
        w.find()
        w.search.setText("ŁÓDŹ")
        self.assertEqual(w.model.rowCount(), 1)
        w.hide_search()
        self.assertEqual(w.model.rowCount(), 3)

    def wait_refresh(self):
        deadline = time.monotonic() + 4
        while self.w.pending and time.monotonic() < deadline:
            QTest.qWait(20)
        self.assertFalse(self.w.pending)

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
        w = self.w
        w.reload()
        with HTTPServer(("127.0.0.1", 0), Handler) as server, tempfile.TemporaryDirectory() as folder:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}/rss"
                path = Path(folder) / "test.opml"
                path.write_text(f'<opml><body><outline xmlUrl="{url}"/></body></opml>')
                with patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")):
                    w.import_opml()
                self.wait_refresh()
                self.assertEqual(w.model.rowCount(), 3)
                self.assertEqual(w.heading.text(), "Gazeta")
                self.click_row(w.topics, 1)
                selected = w.current_id
                Handler.content = RSS.replace(b"Drugi", b"Zmieniony")
                QTest.mouseClick(w.refresh_btn, Qt.LeftButton)
                self.wait_refresh()
                self.assertEqual(w.current_id, selected)
                self.assertIn("Zmieniony", w.browser.toPlainText())
                self.assertEqual(self.db.channels()[0]["unread"], 2)
                Handler.content = b"<html>404</html>"
                w.refresh_btn.click()
                self.wait_refresh()
                self.assertTrue(self.db.channels()[0]["error"])
                self.assertEqual(w.model.rowCount(), 3)
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    unittest.main()
