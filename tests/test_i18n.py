import os
import unittest
from unittest.mock import patch

from i18n import load_catalogue, translate


class TranslationTests(unittest.TestCase):
    def language(self, code):
        environ = patch.dict(os.environ, LANGUAGE=code)
        environ.start()
        self.addCleanup(environ.stop)
        load_catalogue.cache_clear()
        self.addCleanup(load_catalogue.cache_clear)

    def test_polish_regional_locale(self):
        self.language("pl_PL.UTF-8")
        self.assertEqual(translate("All Articles"), "Wszystkie artykuły")
        self.assertEqual(translate("Quit"), "Zamknij")
        self.assertEqual(translate("Refreshing… ({count})").format(count=7), "Odświeżanie… (7)")
        self.assertEqual(translate("RSS Reader"), "Czytnik RSS")

    def test_english_fallback(self):
        self.language("zz_ZZ")
        self.assertEqual(translate("All Articles"), "All Articles")
        self.assertEqual(translate("Quit"), "Quit")
