import tempfile
import unittest
from pathlib import Path

from app_id import APP_ID
from library import Library
from migrate_flatpak import LIBRARY, OLD_ID, SETTINGS, migrate


class MigrationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.apps = Path(folder.name)
        self.old = self.apps / OLD_ID
        self.new = self.apps / APP_ID

    def seed(self, path, title):
        path.parent.mkdir(parents=True, exist_ok=True)
        lib = Library(path)
        try:
            feed = lib.subscribe({"https://example.org/feed": title})[0][0]
            lib.update(feed, title, [("1", title, "", "", "", 1)])
            row = lib.headlines(feed)[0]
            lib.set_flags(dict(row, seen=True, saved=True))
        finally:
            lib.db.close()

    def test_copy_and_refuse_overwrite(self):
        self.seed(self.old / LIBRARY, "News")
        (self.old / SETTINGS).parent.mkdir(parents=True)
        (self.old / SETTINGS).write_text("[reader]\nbackground=true\n")
        original = (self.old / LIBRARY).read_bytes()
        dest = migrate(self.apps)
        self.assertEqual(dest, self.new / LIBRARY)
        self.assertEqual((self.new / SETTINGS).read_bytes(), (self.old / SETTINGS).read_bytes())
        lib = Library(dest)
        self.addCleanup(lib.db.close)
        self.assertTrue(lib.headlines("saved")[0]["seen"])
        lib.remove(1)
        with self.assertRaises(FileExistsError):
            migrate(self.apps)
        self.assertEqual(lib.headlines("all"), [])
        self.assertEqual((self.old / LIBRARY).read_bytes(), original)

    def test_prefer_recovered_database(self):
        self.seed(self.old / LIBRARY, "Original")
        self.seed(self.old / "data" / OLD_ID / LIBRARY.name, "Recovered")
        lib = Library(migrate(self.apps))
        self.addCleanup(lib.db.close)
        self.assertEqual(lib.headlines("saved")[0]["title"], "Recovered")
