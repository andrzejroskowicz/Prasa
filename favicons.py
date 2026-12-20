"""Fetch feed and website icons. Only small local PNG files reach QML."""

import hashlib
import time
import xml.etree.ElementTree as ET
from threading import Event
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urljoin
from urllib.request import Request, build_opener

from PySide6.QtCore import (QBuffer, QIODevice, QObject, QRunnable, QSaveFile,
                            QStandardPaths, QThreadPool, Qt, QUrl, Signal, Slot)
from PySide6.QtGui import QImage, QImageReader, QPainter
from PySide6.QtSvg import QSvgRenderer, QtSvg

from feeds import WebRedirects, web_url

DAY = 86400
MAX_ICON = 512 * 1024


class IconLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag != "link":
            return
        attrs = dict(attrs)
        rel = set((attrs.get("rel") or "").lower().split())
        if rel & {"icon", "apple-touch-icon"} and attrs.get("href"):
            self.links.append(attrs["href"])


def candidates(site, icon, logo, stopping):
    if icon:
        yield icon
    yield urljoin(site, "/favicon.ico")
    if stopping.is_set():
        return
    try:
        # Some sites only declare the icon in the HTML head.
        request = Request(site, headers={"User-Agent": "Prasa/1.0", "Accept": "text/html"})
        with build_opener(WebRedirects).open(request, timeout=4) as response:
            if response.headers.get_content_type() == "text/html":
                links = IconLinks()
                links.feed(response.read(128 * 1024).decode("utf-8", "replace"))
                for href in links.links[:3]:
                    yield web_url(href, response.url)
    except HTTPError as error:
        error.close()
    except (OSError, ValueError):
        pass
    if logo:
        yield logo


def read_svg_icon(data):
    # Only static, self-contained artwork. Never let an icon load another file.
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data or b"\0" in data:
        return None
    try:
        root = ET.fromstring(data)
    except (ET.ParseError, ValueError, LookupError):
        return None
    if root.tag.split("}")[-1] != "svg":
        return None
    shapes = {"svg", "g", "path", "circle", "ellipse", "rect", "line", "polygon",
              "polyline", "defs", "linearGradient", "radialGradient", "stop",
              "title", "desc", "clipPath"}
    for node in root.iter():
        if node.tag.split("}")[-1] not in shapes:
            return None
        for key, value in node.attrib.items():
            if key.split("}")[-1] == "href" and not value.startswith("#"):
                return None

    renderer = QSvgRenderer()
    renderer.setOptions(QtSvg.Option.Tiny12FeaturesOnly)
    if not renderer.load(data) or renderer.viewBoxF().isEmpty():
        return None
    size = renderer.viewBoxF().size()
    size.scale(64, 64, Qt.KeepAspectRatio)
    if size.toSize().isEmpty():
        return None
    image = QImage(size.toSize(), QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    with QPainter(image) as painter:
        renderer.render(painter)
    return image


def read_icon(data):
    if len(data) > MAX_ICON:
        return None
    if data.lstrip().startswith((b"<", b"\xef\xbb\xbf")):
        return read_svg_icon(data)
    buffer = QBuffer()
    buffer.setData(data)
    buffer.open(QIODevice.ReadOnly)
    reader = QImageReader(buffer)
    if bytes(reader.format()).lower() not in (b"png", b"ico", b"webp", b"jpeg", b"gif"):
        return None
    size = reader.size()
    if size.isEmpty() or max(size.width(), size.height()) > 2048:
        return None
    image = reader.read()
    if image.isNull():
        return None
    return image.scaled(64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation)


def fetch_icon(sources, stopping):
    attempted = set()
    for url in candidates(*sources, stopping):
        if stopping.is_set():
            return None
        if not url or url in attempted:
            continue
        attempted.add(url)
        try:
            request = Request(url, headers={"User-Agent": "Prasa/1.0", "Accept": "image/*"})
            with build_opener(WebRedirects).open(request, timeout=4) as response:
                image = read_icon(response.read(MAX_ICON + 1))
            if image is not None:
                return image
        except HTTPError as error:
            error.close()
        except (OSError, ValueError):
            continue
    return None


class IconFetch(QRunnable):
    def __init__(self, feed, sources, path, finished, stopping):
        super().__init__()
        self.feed, self.sources = feed, sources
        self.path, self.finished = path, finished
        self.stopping = stopping

    def run(self):
        success = False
        try:
            image = fetch_icon(self.sources, self.stopping)
            if image is not None:
                file = QSaveFile(str(self.path))
                success = (file.open(QIODevice.WriteOnly) and image.save(file, "PNG")
                           and file.commit())
        except Exception:
            # An icon failure should not interrupt the article refresh.
            pass
        finally:
            if not success and not self.stopping.is_set():
                try:
                    self.path.with_suffix(".v2.skip").touch()
                except OSError:
                    pass
            self.finished.emit(self.feed, success)


class IconCache(QObject):
    finished = Signal(int, bool)
    changed = Signal()

    def __init__(self, parent, directory=None):
        super().__init__(parent)
        self.directory = directory or Path(QStandardPaths.writableLocation(
            QStandardPaths.CacheLocation)) / "favicons"
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(4)
        self.stopping = Event()
        self.pending = {}
        self.urls = {}
        self.finished.connect(self.complete)

    def path(self, url):
        return self.directory / (hashlib.sha256(url.encode()).hexdigest() + ".png")

    def load(self, channels):
        urls = {}
        for channel in channels:
            path = self.path(channel["url"])
            if path.is_file():
                urls[str(channel["id"])] = QUrl.fromLocalFile(str(path)).toString()
        if self.urls != urls:
            self.urls = urls
            self.changed.emit()

    def request(self, feed, url, sources):
        if feed in self.pending:
            return
        path = self.path(url)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            for cached, lifetime in ((path, 7 * DAY), (path.with_suffix(".v2.skip"), DAY)):
                if cached.exists() and time.time() - cached.stat().st_mtime < lifetime:
                    return
        except OSError:
            return
        self.pending[feed] = path
        self.pool.start(IconFetch(feed, sources, path, self.finished, self.stopping))

    def stop(self):
        self.stopping.set()
        self.pool.clear()

    @Slot(int, bool)
    def complete(self, feed, success):
        path = self.pending.pop(feed)
        if success:
            self.urls[str(feed)] = QUrl.fromLocalFile(str(path)).toString()
            self.changed.emit()
