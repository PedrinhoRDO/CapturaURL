import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def versions(path):
    result = {}
    for line in path.read_text("utf8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        name, version = line.split()[0].split("==")
        key = re.sub(r"[-_.]+", "-", name.split("[")[0].lower())
        result[key] = version
    return result


class Dependencies(unittest.TestCase):
    def test_windows_versions(self):
        locked = versions(ROOT / "packaging" / "requirements.txt")
        for package, version in versions(ROOT / "requirements.txt").items():
            with self.subTest(package=package):
                self.assertEqual(locked.get(package), version)
