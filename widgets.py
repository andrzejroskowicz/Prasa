from datetime import datetime, timedelta
from functools import lru_cache

from PySide6.QtCore import QAbstractListModel, QModelIndex, QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QStyle, QStyledItemDelegate

PATHS = {
    "rss": "M5 11a8 8 0 0 1 8 8 M5 5a14 14 0 0 1 14 14 M6 18h.01",
    "refresh": "M20 5v6h-6 M4 19v-6h6 M20 11a8 8 0 0 0-14-4 M4 13a8 8 0 0 0 14 4",
    "plus": "M12 5v14 M5 12h14",
    "import": "M12 3v12 M7 10l5 5 5-5 M4 15v5h16v-5",
    "all": "M3 5h15v14H5a2 2 0 0 1-2-2z M18 9h3v8a2 2 0 0 1-2 2h-1 M7 9h7 M7 12h7 M7 15h4",
    "unread": "M3 6h18v13H3z M3 7l9 6 9-6",
    "saved": "M6 4h12v17l-6-4-6 4z",
    "open": "M14 4h6v6 M20 4l-10 10 M10 5H4v15h15v-6",
    "article": "M5 3h10l4 4v14H5z M14 3v5h5 M9 12h6 M9 16h4",
    "warning": "M12 3L2 21h20z M12 9v5 M12 17v.2",
    "search": "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0 M15 15l6 6",
}


@lru_cache(maxsize=128)
def icon(key, color="#ffffff", filled=False):
    logo = key == "logo"
    path = PATHS["rss" if logo else key]
    bg = '<rect width="24" height="24" rx="6" fill="#087e83"/>' if logo else ""
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
        {bg}<path d="{path}" fill="{color if filled else 'none'}"
        stroke="{color}" stroke-width="{2.4 if logo else 1.8}"
        stroke-linecap="round" stroke-linejoin="round"/></svg>"""
    result = QIcon()
    renderer = QSvgRenderer(svg.encode())
    for size in (16, 20, 24, 32, 48, 64, 96, 128):
        pix = QPixmap(size, size)
        pix.fill(Qt.transparent)
        painter = QPainter(pix)
        renderer.render(painter)
        painter.end()
        result.addPixmap(pix)
    return result


def font(size, bold=False):
    f = QFont(QApplication.font())
    f.setPixelSize(size)
    if bold:
        f.setWeight(QFont.DemiBold)
    return f


def date_label(timestamp):
    date = datetime.fromtimestamp(timestamp)
    today = datetime.now().date()
    if date.date() == today:
        return date.strftime("%H:%M")
    if date.date() == today - timedelta(days=1):
        return "Wczoraj"
    return date.strftime("%d.%m" if date.year == today.year else "%d.%m.%Y")


class Headlines(QAbstractListModel):
    def __init__(self):
        super().__init__()
        self.items = []

    def replace(self, items):
        self.beginResetModel()
        self.items = items
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.items)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        article = self.items[index.row()]
        if role == Qt.UserRole:
            return article
        if role in (Qt.DisplayRole, Qt.ToolTipRole):
            return article["title"]


class RowPainter(QStyledItemDelegate):
    def __init__(self, colors, sidebar=False):
        super().__init__()
        self.c = colors
        self.sidebar = sidebar
        self.line = QFontMetrics(font(15, True)).height()

    def sizeHint(self, option, index):
        return QSize(100, 42 if self.sidebar else 52 + 2 * self.line)

    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        r = option.rect
        c = self.c
        chosen = option.state & QStyle.State_Selected
        hover = option.state & QStyle.State_MouseOver
        painter.setPen(Qt.NoPen)
        if chosen or hover:
            painter.setBrush(QColor(c["select" if chosen else "hover"]))
            if self.sidebar:
                painter.drawRoundedRect(r.adjusted(8, 2, -8, -2), 7, 7)
            else:
                painter.drawRect(r)
                if chosen:
                    painter.fillRect(r.left(), r.top(), 3, r.height(), QColor(c["accent"]))
        painter.translate(r.topLeft())
        if self.sidebar:
            if index.data(Qt.UserRole):
                self.channel(painter, r.width(), index.data(Qt.UserRole), chosen)
        else:
            self.headline(painter, r.width(), r.height(), index.data(Qt.UserRole))
        painter.restore()

    def channel(self, p, w, data, chosen):
        scope, title, count, error = data
        ink = self.c["accent" if chosen else "ink"]
        right = w - 20
        if isinstance(scope, int):
            colors = ["#4674b8", "#118682", "#ad6143", "#845cb4", "#457a54", "#b14e73"]
            p.setBrush(QColor(colors[(scope - 1) % len(colors)]))
            p.drawRoundedRect(18, 10, 22, 22, 6, 6)
            p.setPen(QColor("white"))
            p.setFont(font(13, True))
            p.drawText(QRect(18, 10, 22, 22), Qt.AlignCenter, title[:1].upper())
        else:
            icon(scope, ink).paint(p, 19, 11, 20, 20)
        if error:
            right -= 19
            icon("warning", self.c["warning"]).paint(p, right, 12, 18, 18)
        if count:
            p.setFont(font(12, True))
            label = str(count)
            width = max(24, p.fontMetrics().horizontalAdvance(label) + 12)
            right -= width
            p.setBrush(QColor(self.c["badge"]))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(right, 11, width, 20, 10, 10)
            p.setPen(QColor(self.c["accent"]))
            p.drawText(QRect(right, 11, width, 20), Qt.AlignCenter, label)
        p.setFont(font(14, bool(chosen)))
        p.setPen(QColor(ink))
        p.drawText(QRect(50, 0, right - 58, 42), Qt.AlignVCenter,
                   p.fontMetrics().elidedText(title, Qt.ElideRight, right - 58))

    def headline(self, p, w, h, story):
        c = self.c
        p.fillRect(22, h - 1, w - 22, 1, QColor(c["line"]))
        unread = not story["seen"]
        if unread:
            p.setBrush(QColor(c["accent"]))
            p.drawEllipse(10, 20, 7, 7)
        p.setFont(font(12))
        p.setPen(QColor(c["muted"]))
        stamp = date_label(story["published"])
        p.drawText(QRect(0, 12, w - 16, 22), Qt.AlignVCenter | Qt.AlignRight, stamp)
        end = w - p.fontMetrics().horizontalAdvance(stamp) - 28
        if story["saved"]:
            end -= 20
            icon("saved", c["accent"], True).paint(p, end, 15, 15, 15)
        p.setFont(font(12, True))
        p.setPen(QColor(c["accent" if unread else "muted"]))
        p.drawText(QRect(24, 12, end - 24, 22), Qt.AlignVCenter,
                   p.fontMetrics().elidedText(story["name"], Qt.ElideRight, end - 24))
        p.setFont(font(15, unread))
        p.setPen(QColor(c["ink" if unread else "read"]))
        fm = p.fontMetrics()
        title = " ".join(story["title"].split())
        width = w - 40
        first = ""
        for word in title.split():
            test = (first + " " + word).strip()
            if fm.horizontalAdvance(test) > width - 6:
                break
            first = test
        rest = title[len(first):].strip()
        for i, line in enumerate((first or rest, rest if first else "")):
            p.drawText(QRect(24, 37 + i * self.line, width, self.line), Qt.AlignVCenter,
                       fm.elidedText(line, Qt.ElideRight, width))
