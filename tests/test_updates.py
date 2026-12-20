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

    def test_reset_to_1_0(self):
        from unittest.mock import patch
        with patch("updates.VERSION", "1.0"):
            for tag in ("v1.0.0", "v1.1.1", "v1.1.2"):
                self.assertIsNone(candidate({"tag_name": tag}))
            tag = "v1.0.1"
            asset = {
                "browser_download_url": f"https://github.com/{REPO}/releases/download/{tag}/{ASSET}",
                "digest": "sha256:" + "1" * 64,
            }
            self.assertEqual(candidate({"tag_name": tag, "assets": [asset]})[0], tag)
