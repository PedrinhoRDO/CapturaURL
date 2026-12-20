import sys
from pathlib import Path
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"baixador"))
from updates import candidate, REPO, VERSION, ASSET

class Updates(unittest.TestCase):
    def test_version(self):
        for tag in ["v"+VERSION, "v0.0.1","v2.0.0-beta","other"]:
            self.assertIsNone(candidate({"tag_name":tag}))
        self.assertIsNone(candidate({"tag_name":"v999.0.0","draft":True}))

    def test_origin(self):
        url=f"https://github.com/{REPO}/releases/download/v999.0.0/{ASSET}"
        asset={"browser_download_url":url,"digest":"sha256:"+"1"*64}
        release={"tag_name":"v999.0.0","assets":[asset]}
        self.assertEqual(candidate(release)[1],url)
        asset["browser_download_url"]="https://example.org/file.exe"
        with self.assertRaises(ValueError):
            candidate(release)
        asset.update(browser_download_url=url,digest=None)
        with self.assertRaises(ValueError):
            candidate(release)
