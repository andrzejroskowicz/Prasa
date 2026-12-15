"""Import subskrypcji i pobieranie kanałów RSS oraz Atom."""

import calendar
import hashlib
import io
import xml.etree.ElementTree as ET
from html import escape
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

import feedparser

MAX_SIZE = 8 * 1024 * 1024


def web_url(value, base=""):
    try:
        parts = urlsplit(urljoin(base, value.strip()) if value else "")
        if parts.scheme in ("http", "https") and parts.hostname and not parts.username:
            parts.port  # sprawdź też poprawność numeru portu
            return urlunsplit(parts)
    except ValueError:
        pass
    return ""


def opml_document(channels):
    root = ET.Element("opml", version="2.0")
    ET.SubElement(ET.SubElement(root, "head"), "title").text = "Prasa"
    body = ET.SubElement(root, "body")
    for channel in channels:
        name = channel["name"]
        ET.SubElement(body, "outline", type="rss", text=name, title=name, xmlUrl=channel["url"])
    ET.indent(root)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def subscriptions(data):
    if len(data) > MAX_SIZE:
        raise ValueError("Plik OPML przekracza 8 MB.")
    try:
        root = ET.fromstring(data)
    except (ET.ParseError, LookupError, ValueError) as error:
        raise ValueError("Nie można odczytać pliku XML.") from error
    if root.tag.split("}")[-1].lower() != "opml":
        raise ValueError("To nie jest plik OPML.")
    result = {}
    for node in root.iter():
        if node.tag.split("}")[-1].lower() != "outline":
            continue
        attrs = {k.lower(): v.strip() for k, v in node.attrib.items()}
        url = web_url(attrs.get("xmlurl"))
        if url:
            result.setdefault(url, attrs.get("title") or attrs.get("text") or "")
    if not result:
        raise ValueError("W pliku nie znaleziono kanałów HTTP lub HTTPS.")
    return result


class ArticleHTML(HTMLParser):
    """Przepuszczaj tylko proste formatowanie, bez zdalnych zasobów."""
    tags = {"p", "h2", "h3", "h4", "strong", "em", "i", "b", "ul", "ol",
            "li", "blockquote", "pre", "code", "a", "br", "div"}

    def __init__(self, base):
        super().__init__()
        self.base = base
        self.parts = []
        self.words = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            link = web_url(dict(attrs).get("href"), self.base)
            self.parts.append(f'<a href="{escape(link)}">' if link else "<a>")
        elif tag in self.tags:
            self.parts.append(f"<{tag}>")

    def handle_endtag(self, tag):
        if tag in self.tags and tag != "br":
            self.parts.append(f"</{tag}>")

    def handle_data(self, data):
        self.words.append(data)
        self.parts.append(escape(data))


def parse_feed(data, base, icons=None):
    # BytesIO zapobiega potraktowaniu treści odpowiedzi jako ścieżki lub URL.
    feed = feedparser.parse(io.BytesIO(data), response_headers={"content-location": base})
    if not feed.version and not feed.entries:
        raise ValueError("Nie rozpoznano kanału RSS ani Atom.")
    if icons is not None:
        site = web_url(feed.feed.get("link"), base) or urljoin(base, "/")
        image = feed.feed.get("image")
        logo = feed.feed.get("logo") or (image.get("href") if isinstance(image, dict) else "")
        icons.extend((site, web_url(feed.feed.get("icon"), base), web_url(logo, base)))
    articles = []
    for entry in feed.entries:
        link = web_url(entry.get("link"), base)
        title = entry.get("title", "").strip()
        if entry.get("title_detail", {}).get("type") in ("text/html", "application/xhtml+xml"):
            parsed = ArticleHTML(base)
            parsed.feed(title)
            title = "".join(parsed.words).strip()
        detail = next((c for c in entry.get("content", [])
                       if c.type in ("text/html", "application/xhtml+xml", "text/plain")
                       and c.value.strip()), entry.get("summary_detail", {}))
        value = detail.get("value", "").strip()
        if detail.get("type") == "text/plain":
            content = escape(value).replace("\n", "<br>")
        else:
            parsed = ArticleHTML(link or base)
            parsed.feed(value)
            parsed.close()
            content = "".join(parsed.parts) if "".join(parsed.words).strip() else ""
        when = entry.get("published_parsed") or entry.get("updated_parsed")
        key = entry.get("id") or link or hashlib.sha256(
            (title or value).encode()).hexdigest()
        articles.append((key, title or "Bez tytułu", link, content,
                         entry.get("author", ""), calendar.timegm(when) if when else None))
    return feed.feed.get("title", ""), articles


class WebRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not web_url(newurl):
            raise ValueError("Niedozwolony adres przekierowania.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(url, icons=None):
    request = Request(url, headers={"User-Agent": "Prasa/1.0 (RSS; Linux)",
                                    "Accept-Encoding": "identity"})
    with build_opener(WebRedirects).open(request, timeout=12) as response:
        payload = response.read(MAX_SIZE + 1)
        if len(payload) > MAX_SIZE:
            raise ValueError("Kanał przekracza 8 MB.")
        return parse_feed(payload, response.url, icons)
