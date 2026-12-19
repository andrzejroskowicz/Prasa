"""Qt Quick loads article photos on demand in its asynchronous image thread."""

from base64 import urlsafe_b64decode
from urllib.request import Request, build_opener

from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QImage, QImageReader
from PySide6.QtQuick import QQuickImageProvider

from feeds import WebRedirects, web_url

MAX_BYTES = 5 * 1024 * 1024


def read_photo(data):
    if len(data) > MAX_BYTES:
        return QImage()
    buffer = QBuffer()
    buffer.setData(data)
    buffer.open(QIODevice.ReadOnly)
    reader = QImageReader(buffer)
    if bytes(reader.format()).lower() not in (b"png", b"webp", b"jpeg", b"gif"):
        return QImage()
    size = reader.size()
    if min(size.width(), size.height()) <= 2 or size.width() * size.height() > 16000000:
        return QImage()
    reader.setAutoTransform(True)
    if max(size.width(), size.height()) > 1440:
        reader.setScaledSize(size.scaled(1440, 1440, Qt.KeepAspectRatio))
    return reader.read()


class Photos(QQuickImageProvider):
    def __init__(self):
        super().__init__(QQuickImageProvider.Image)

    def requestImage(self, key, size, requested_size):
        try:
            url = web_url(urlsafe_b64decode(key).decode())
            if url:
                request = Request(url, headers={"User-Agent": "Prasa/1.0", "Accept": "image/*"})
                with build_opener(WebRedirects).open(request, timeout=6) as response:
                    image = read_photo(response.read(MAX_BYTES + 1))
                size.setWidth(image.width())
                size.setHeight(image.height())
                return image
        except (OSError, ValueError):
            pass
        return QImage()
