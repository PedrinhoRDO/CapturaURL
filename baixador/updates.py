"""Atualizações estáveis do repositório oficial."""

import hashlib
import re
import tempfile
from pathlib import Path
import requests

VERSION = Path(__file__).with_name("VERSION").read_text("utf8").strip()
REPO = "PedrinhoRDO/CapturaURL"
ASSET = "CapturaURL-Setup.exe"


# Publicações anteriores à redefinição da versão inicial.
LEGACY_TAGS = {"v1.1.1", "v1.1.2"}


def candidate(release):
    tag = release.get("tag_name", "")
    if (
        release.get("draft")
        or release.get("prerelease")
        or tag in LEGACY_TAGS
        or not re.fullmatch(r"v\d+\.\d+\.\d+", tag)
    ):
        return None
    current = VERSION + ".0" if VERSION.count(".") == 1 else VERSION
    if tuple(map(int, tag[1:].split("."))) <= tuple(map(int, current.split("."))):
        return None
    url = f"https://github.com/{REPO}/releases/download/{tag}/{ASSET}"
    for asset in release["assets"]:
        digest = asset.get("digest") or ""
        if asset["browser_download_url"] == url and re.fullmatch(
            "sha256:[a-f0-9]{64}", digest
        ):
            return tag, url, digest[7:]
    raise ValueError("Instalador sem verificação disponível.")


def latest(stop):
    r = requests.get(f"https://api.github.com/repos/{REPO}/releases/latest", timeout=8)
    r.raise_for_status()
    return candidate(r.json())


def download(stop, info):
    tag, url, digest = info
    h = hashlib.sha256()
    with requests.get(url, stream=True, timeout=15) as r:
        r.raise_for_status()
        if not r.url.startswith("https://"):
            raise ValueError
        target = Path(tempfile.mkdtemp(prefix="CapturaURL-")) / ASSET
        try:
            with target.open("xb") as out:
                for part in r.iter_content(256 * 1024):
                    if stop.is_set() or out.tell() > 150_000_000:
                        raise ValueError
                    h.update(part)
                    out.write(part)
            if h.hexdigest() != digest:
                raise ValueError
            return target
        except Exception:
            target.unlink(missing_ok=True)
            raise
