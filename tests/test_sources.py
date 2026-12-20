import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "baixador"))
from media import NATIVE, OPTIONAL, site_defaults, validate, Problem


class TestSources(unittest.TestCase):
    def test_sources(self):
        prefs = site_defaults({})
        self.assertEqual([d for d in prefs if prefs[d]], NATIVE)
        for d in OPTIONAL:
            url = "https://pt." + d + "/"
            with self.assertRaises(Problem):
                validate(url, prefs)
            validate(url, prefs | {d: True})

    def test_upgrade(self):
        prefs = site_defaults(
            {"loom.com": False, "midia.example.org": True, "twitter.com": True}
        )
        self.assertFalse(prefs["loom.com"])
        self.assertTrue(prefs["midia.example.org"])
        self.assertTrue(prefs["x.com"])
        self.assertFalse(prefs["pornhub.com"])
        with self.assertRaises(Problem):
            validate("https://m.twitter.com/user", site_defaults({}))
