"""SQLite library. Writes run on the UI thread."""

import sqlite3
import time
from urllib.parse import urlsplit


class Library:
    def __init__(self, path):
        self.path = path
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            PRAGMA foreign_keys = ON;
            CREATE TABLE IF NOT EXISTS feeds (
                id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL, custom INTEGER NOT NULL, error TEXT DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS articles (
                id INTEGER PRIMARY KEY, feed INTEGER REFERENCES feeds ON DELETE CASCADE,
                uid TEXT NOT NULL, title TEXT, link TEXT, body TEXT, author TEXT,
                published INTEGER, seen INTEGER DEFAULT 0, saved INTEGER DEFAULT 0,
                UNIQUE(feed, uid)
            );
            CREATE INDEX IF NOT EXISTS by_date ON articles(published DESC, id DESC);
            CREATE INDEX IF NOT EXISTS by_feed ON articles(feed, seen);
        """)

    def subscribe(self, channels):
        added = []
        with self.db:
            for url, title in channels.items():
                cur = self.db.execute(
                    "INSERT OR IGNORE INTO feeds(url,name,custom) VALUES(?,?,?)",
                    (url, title or urlsplit(url).hostname, bool(title)))
                if cur.rowcount:
                    added.append((cur.lastrowid, url))
        return added

    def remove(self, feed):
        with self.db:
            self.db.execute("DELETE FROM feeds WHERE id=?", (feed,))

    def update(self, feed, name, articles, error=""):
        with self.db:
            return self._update(feed, name, articles, error)

    def add_verified(self, result):
        with self.db:
            cur = self.db.execute(
                "INSERT OR IGNORE INTO feeds(url,name,custom) VALUES(?,?,0)",
                (result.url, result.name or urlsplit(result.url).hostname))
            if not cur.rowcount:
                return None
            self._update(cur.lastrowid, result.name, result.articles, "")
            return cur.lastrowid

    def _update(self, feed, name, articles, error):
        cur = self.db.execute("""
            UPDATE feeds SET error=?, name=CASE WHEN custom OR ?='' THEN name ELSE ? END
            WHERE id=?""", (error, name, name, feed))
        if not cur.rowcount:
            return 0
        count = "SELECT count(*) FROM articles WHERE feed=?"
        before = self.db.execute(count, (feed,)).fetchone()[0]
        now = int(time.time())
        self.db.executemany("""
            INSERT INTO articles(feed,uid,title,link,body,author,published)
            VALUES(?,?,?,?,?,?,coalesce(?,?))
            ON CONFLICT(feed,uid) DO UPDATE SET title=excluded.title,
               link=excluded.link, body=excluded.body, author=excluded.author
            """, [(feed, *a, now) for a in reversed(articles)])
        return self.db.execute(count, (feed,)).fetchone()[0] - before

    def channels(self):
        return self.db.execute("""
            SELECT feeds.*, count(articles.id) AS unread FROM feeds
            LEFT JOIN articles ON feed=feeds.id AND seen=0
            GROUP BY feeds.id ORDER BY name COLLATE NOCASE""").fetchall()

    def headlines(self, article_filter="all", *, feed=None, keep=None):
        conditions, args = [], []
        if feed is not None:
            conditions.append("feed=?")
            args.append(feed)
        if article_filter == "unread":
            # A periodic refresh can keep the open article, but only in its feed.
            conditions.append("(seen=0 OR articles.id=?)")
            args.append(keep)
        elif article_filter == "saved":
            conditions.append("saved=1")
        where = "WHERE " + " AND ".join(conditions) if conditions else ""
        return [dict(row) for row in self.db.execute(f"""
            SELECT articles.id,feed,name,title,published,seen,saved FROM articles
            JOIN feeds ON feeds.id=feed {where}
            ORDER BY published DESC, articles.id DESC""", args)]

    def article(self, key):
        return self.db.execute("SELECT * FROM articles WHERE id=?", (key,)).fetchone()

    def mark_all_read(self, feed=None):
        with self.db:
            if feed is None:
                self.db.execute("UPDATE articles SET seen=1 WHERE seen=0")
            else:
                self.db.execute("UPDATE articles SET seen=1 WHERE seen=0 AND feed=?", (feed,))

    def set_flags(self, item):
        with self.db:
            self.db.execute("UPDATE articles SET seen=?,saved=? WHERE id=?",
                            (item["seen"], item["saved"], item["id"]))
