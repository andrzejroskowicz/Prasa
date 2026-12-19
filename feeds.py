"""Import subscriptions and download RSS and Atom feeds."""

import calendar
import hashlib
import io
import re
from base64 import urlsafe_b64encode
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from html import escape, unescape
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

import feedparser

from i18n import translate as _

MAX_SIZE = 8 * 1024 * 1024


def web_url(value, base=""):
    try:
        parts = urlsplit(urljoin(base, value.strip()) if value else "")
        if parts.scheme in ("http", "https") and parts.hostname and parts.username is None:
            parts.port  # Validate the port number too.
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
        raise ValueError(_("The OPML file exceeds 8 MB."))
    try:
        root = ET.fromstring(data)
    except (ET.ParseError, LookupError, ValueError) as error:
        raise ValueError(_("Could not read the XML file.")) from error
    if root.tag.split("}")[-1].lower() != "opml":
        raise ValueError(_("This is not an OPML file."))
    result = {}
    for node in root.iter():
        if node.tag.split("}")[-1].lower() != "outline":
            continue
        attrs = {k.lower(): v.strip() for k, v in node.attrib.items()}
        url = web_url(attrs.get("xmlurl"))
        if url:
            result.setdefault(url, attrs.get("title") or attrs.get("text") or "")
    if not result:
        raise ValueError(_("No HTTP or HTTPS feeds were found in this file."))
    return result


class ArticleHTML(HTMLParser):
    """Keep formatting and mark images for the preview without embedding remote HTML."""
    tags = {"p", "h2", "h3", "h4", "strong", "em", "i", "b", "ul", "ol",
            "li", "blockquote", "pre", "code", "a", "br", "div"}

    def __init__(self, base):
        super().__init__()
        self.base = base
        self.parts = []
        self.words = []
        self.images = {}

    def image(self, src, attrs):
        url = web_url(src, self.base)
        if not url or url in self.images or len(self.images) >= 8:
            return
        if any(re.fullmatch(r"0*[012](?:px)?", (attrs.get(k) or "").strip())
               for k in ("width", "height")):
            return
        self.images[url] = None
        self.parts.append(f'<prasa-image src="{escape(url)}"/>')

    def handle_starttag(self, tag, attrs):
        if tag == "img":
            attrs = dict(attrs)
            self.image(attrs.get("src"), attrs)
        elif tag == "a":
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


def article_blocks(body):
    blocks = []
    for i, part in enumerate(re.split(r'<prasa-image src="([^"]+)"/>', body or "")):
        if i % 2:
            key = urlsafe_b64encode(unescape(part).encode()).decode()
            blocks.append({"image": "image://photos/" + key})
        elif re.sub(r"<[^>]*>", "", part).strip():
            blocks.append({"html": part})
    return blocks


def cover(entry, base):
    for item in [*entry.get("media_content", []), *entry.get("enclosures", [])]:
        if (item.get("medium") == "image" or item.get("type", "").startswith("image/")
                or re.search(r"\.(?:png|jpe?g|gif|webp)(?:[?#]|$)", item.get("url", ""), re.I)):
            url = web_url(item.get("url") or item.get("href"), base)
            if url:
                return url
    for item in entry.get("media_thumbnail", []):
        url = web_url(item.get("url"), base)
        if url:
            return url
    return ""


def parse_feed(data, base, icons=None):
    # BytesIO keeps feedparser from treating the response as a path or URL.
    feed = feedparser.parse(io.BytesIO(data), response_headers={"content-location": base})
    if not feed.version and not feed.entries:
        raise ValueError(_("Unrecognized RSS or Atom feed."))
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
        parsed = ArticleHTML(link or base)
        if detail.get("type") == "text/plain":
            content = escape(value).replace("\n", "<br>")
        else:
            parsed.feed(value)
            parsed.close()
            content = "".join(parsed.parts) if parsed.images or "".join(parsed.words).strip() else ""
        if not parsed.images:
            image = cover(entry, base)
            summary = entry.get("summary_detail", {})
            if not image and summary is not detail and summary.get("type") == "text/html":
                teaser = ArticleHTML(link or base)
                teaser.feed(summary.get("value", ""))
                image = next(iter(teaser.images), "")
            if image:
                content = f'<prasa-image src="{escape(image)}"/>' + content
        when = entry.get("published_parsed") or entry.get("updated_parsed")
        key = entry.get("id") or link or hashlib.sha256(
            (title or value).encode()).hexdigest()
        articles.append((key, title or _("Untitled"), link, content,
                         entry.get("author", ""), calendar.timegm(when) if when else None))
    return feed.feed.get("title", ""), articles


class WebRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not web_url(newurl):
            raise ValueError(_("Redirect to an unsupported address."))
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_document(url):
    request = Request(url, headers={"User-Agent": "Prasa/1.0 (RSS; Linux)",
                                    "Accept-Encoding": "identity"})
    with build_opener(WebRedirects).open(request, timeout=12) as response:
        payload = response.read(MAX_SIZE + 1)
        if len(payload) > MAX_SIZE:
            raise ValueError(_("The feed exceeds 8 MB."))
        return payload, response.url


def download(url, icons=None):
    return parse_feed(*fetch_document(url), icons)


class FeedLinks(HTMLParser):
    def __init__(self, base):
        super().__init__()
        self.base = base
        self.links = {}

    def handle_starttag(self, tag, attrs):
        if tag not in ("base", "link"):
            return
        attrs = dict(attrs)
        url = web_url(attrs.get("href"), self.base)
        if not url:
            return
        if tag == "base":
            self.base = url
            return
        rel = (attrs.get("rel") or "").lower().split()
        mime = (attrs.get("type") or "").lower().split(";")[0].strip()
        if "alternate" in rel and mime in ("application/rss+xml", "application/atom+xml",
                                            "application/xml", "text/xml", "application/rdf+xml",
                                            "application/rss", "application/atom"):
            self.links.setdefault(url, attrs.get("title") or url)


@dataclass
class VerifiedFeed:
    url: str
    name: str
    articles: list
    icons: list


def feed_root(data):
    # Check only the root. Feedparser tolerates malformed markup inside entries.
    try:
        for _, element in ET.iterparse(io.BytesIO(data.lstrip()), events=("start",)):
            return element.tag.split("}")[-1].lower() in ("rss", "rdf", "feed")
    except (ET.ParseError, LookupError, ValueError):
        pass
    return False


def discover(url, allow_page=True):
    """Return one verified feed or the choices advertised by a website."""
    data, base = fetch_document(url)
    if not feed_root(data):
        if allow_page:
            page = FeedLinks(base)
            page.feed(data.decode("utf-8", "replace"))
            page.close()
            page.links.pop(base, None)
            if len(page.links) > 1:
                return [{"url": link, "name": name} for link, name in page.links.items()]
            if page.links:
                return discover(next(iter(page.links)), allow_page=False)
        raise ValueError(_("Unrecognized RSS or Atom feed."))
    icons = []
    name, articles = parse_feed(data, base, icons)
    if not name.strip() and not articles:
        raise ValueError(_("Unrecognized RSS or Atom feed."))
    return VerifiedFeed(base, name, articles, icons)
