"""Motor da janela. Cada operação recebe seu próprio sinal de cancelamento."""

import base64
import io
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from datetime import date
from email.utils import parsedate_to_datetime
from importlib.metadata import distribution, PackageNotFoundError
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree

import psutil
import requests
from core import (
    protected_folder,
    _WIN_NO_WINDOW,
    DIRECT_EXTS,
    IMAGE_EXTS,
    QUALITY_FORMATS,
    detectar_plataforma,
    sanitizar_nome_windows,
    sugerir_nome_arquivo,
)
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
DAILY = protected_folder()
SCRIPTS = Path(sys.executable).parent
if os.environ.get("CAPTURAURL_INSTALLED"):
    SCRIPTS /= "tools"
try:
    BIN = Path(distribution("ffmpeg-binaries").locate_file("ffmpeg/binaries/bin"))
except (ModuleNotFoundError,PackageNotFoundError):
    BIN = SCRIPTS
TOOLS = {
    k: (BIN if k.startswith("ff") else SCRIPTS) / (k + ".exe")
    for k in ("yt-dlp", "ffmpeg", "ffprobe", "gallery-dl")
}
OPTIONAL = {
    "facebook.com": "Facebook",
    "x.com": "X / Twitter",
    "reddit.com": "Reddit",
    "pinterest.com": "Pinterest",
    "tumblr.com": "Tumblr",
    "vk.com": "VK",
    "rutube.ru": "RUTUBE",
    "ok.ru": "Odnoklassniki",
    "my.mail.ru": "Mail.ru Vídeo",
    "imgur.com": "Imgur",
    "dailymotion.com": "Dailymotion",
    "twitch.tv": "Twitch",
    "bilibili.com": "Bilibili",
    "rumble.com": "Rumble",
    "streamable.com": "Streamable",
    "odysee.com": "Odysee",
    "bitchute.com": "BitChute",
    "ted.com": "TED",
    "soundcloud.com": "SoundCloud",
    "bandcamp.com": "Bandcamp",
    "mixcloud.com": "Mixcloud",
    "pornhub.com": "Pornhub",
    "xvideos.com": "XVideos",
    "xhamster.com": "xHamster",
    "youporn.com": "YouPorn",
    "redtube.com": "RedTube",
}
ALIASES = {
    "youtu.be": "youtube.com",
    "twitter.com": "x.com",
    "redd.it": "reddit.com",
    "fb.watch": "facebook.com",
    "dai.ly": "dailymotion.com",
    "pin.it": "pinterest.com",
    "b23.tv": "bilibili.com",
}


def site_defaults(saved):
    merged = dict.fromkeys(NATIVE, True) | dict.fromkeys(OPTIONAL, False)
    for key, on in saved.items():
        merged[domain(key)] = on
    return merged


NATIVE = ["youtube.com", "instagram.com", "tiktok.com", "vimeo.com", "loom.com"]
AUDIO = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac", ".opus"}
PUBLICATION = threading.Lock()


class Problem(Exception):
    pass


def destination(value):
    p = Path(value.strip())
    if (
        not value.strip()
        or not p.is_absolute()
        or p.drive.startswith("\\")
        or p.resolve().is_relative_to(DAILY.resolve())
    ):
        raise Problem("Escolha uma pasta local fora da área protegida.")
    return p.resolve()


def safe(value):
    name = sanitizar_nome_windows(redact(value))
    return "_" + name if os.path.isreserved(name) else name


def redact(value):
    return re.sub(
        r"(?i)https?://\S+|(?:utm_\w+|fbclid|gclid|token|signature|auth|key)=\S+",
        "",
        str(value),
    ).strip()


def domain(value):
    v = (
        value.lower()
        .strip()
        .removeprefix("https://")
        .removeprefix("http://")
        .rstrip("/")
        .removeprefix("www.")
    )
    if not re.fullmatch(
        r"(?=.{3,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", v
    ):
        raise Problem("Informe apenas o domínio, sem caminho ou porta.")
    for alias, canonical in ALIASES.items():
        if v == alias or v.endswith("." + alias):
            return canonical
    return v


def validate(url, sites):
    try:
        u = urlsplit(url)
        host = u.hostname
        if (
            u.scheme not in ("http", "https")
            or not host
            or u.username is not None
            or re.search(r"[\s\\\x00-\x1f]", url)
            or u.port == 0
        ):
            raise ValueError
        host = host.rstrip(".").encode("idna").decode()
        if host not in ("localhost", "127.0.0.1", "::1") and not re.fullmatch(
            r"[\d.]+", host
        ):
            host = domain(host)
    except (ValueError, UnicodeError, Problem):
        raise Problem("Informe uma URL HTTP ou HTTPS válida, sem credenciais.")
    for d, on in sites.items():
        if not on and (host == d or host.endswith("." + d)):
            raise Problem(
                f"Ative {OPTIONAL.get(d, d)} em Configurações → Fontes e sites e salve."
            )

    return u


def check(stop):
    if stop.is_set():
        raise Problem("Cancelado")


def run(stop, tool, *args, timeout=7200, progress=None, cwd=None):
    check(stop)
    exe = TOOLS[tool]
    if not exe.is_file():
        raise Problem(f"{tool} ausente. Reinstale o CapturaURL.")
    flags = {
        "yt-dlp": [
            "--ignore-config",
            "--no-cache-dir",
            "--no-plugin-dirs",
            *(["--js-runtimes", "node"] if shutil.which("node") else []),
            "--socket-timeout",
            "15",
            "--retries",
            "2",
            "--encoding",
            "utf-8",
            "--ffmpeg-location",
            str(BIN),
        ],
        "gallery-dl": ["--config-ignore", "--no-input", "--no-colors"],
        "ffmpeg": ["-nostdin", "-v", "error"],
        "ffprobe": ["-v", "error"],
    }[tool]
    cmd = [
        str(exe),
        *([] if args[0] in ("--version", "-version") else flags),
        *map(str, args),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / "out"
        with (
            log.open("wb") as out,
            (Path(tmp) / "err").open("w+b") as err,
            log.open("rb") as reader,
        ):
            with subprocess.Popen(
                cmd,
                cwd=cwd or tmp,
                stdout=out,
                stderr=err,
                stdin=subprocess.DEVNULL,
                env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                **_WIN_NO_WINDOW,
            ) as proc:
                deadline = time.monotonic() + timeout
                while proc.poll() is None:
                    if stop.wait(0.1) or time.monotonic() > deadline:
                        try:
                            children = psutil.Process(proc.pid).children(recursive=True)
                            proc.kill()
                            for child in children:
                                try:
                                    child.kill()
                                except psutil.NoSuchProcess:
                                    pass
                            psutil.wait_procs(children, timeout=2)
                        except psutil.NoSuchProcess:
                            pass
                        check(stop)
                        raise Problem("Tempo de espera esgotado.")
                    if progress:
                        for line in reader.readlines():
                            progress(line.decode("utf8", "replace"))
                check(stop)
                if proc.returncode:
                    err.seek(0)
                    msg = err.read().decode("utf8", "replace").lower()
                    if re.search(
                        "login|sign in|private|restricted|cookies|403|401|authentication",
                        msg,
                    ):
                        raise Problem("Acesso restrito pela fonte.")
                    if "unsupported url" in msg or "no suitable" in msg:
                        raise Problem("Fonte indisponível ou sem extrator compatível.")
                    raise Problem(
                        f"Falha em {tool} ({proc.returncode}). Confira a fonte, o formato e o espaço livre."
                    )
        return log.read_bytes()


def engines(stop):
    result = {}
    for tool in TOOLS:
        try:
            result[tool] = (
                run(
                    stop,
                    tool,
                    "-version" if tool.startswith("ff") else "--version",
                    timeout=20,
                )
                .decode()
                .splitlines()[0]
                .split(" Copyright")[0]
            )
        except Exception:
            result[tool] = "Indisponível · reinstale o CapturaURL"
    return result


def probe(stop, src):
    return json.loads(
        run(
            stop,
            "ffprobe",
            "-protocol_whitelist",
            "file,pipe" if isinstance(src, Path) else "https,http,tcp,tls,crypto",
            "-show_streams",
            "-show_format",
            "-of",
            "json",
            src,
            timeout=40,
        )
    )


def response(stop, url, sites):
    for _ in range(6):
        check(stop)
        validate(url, sites)
        with requests.Session() as session:
            session.trust_env = False
            r = session.get(url, stream=True, allow_redirects=False, timeout=(8, 8))
        if r.is_redirect:
            url = urljoin(url, r.headers["Location"])
            r.close()
            continue
        if r.status_code != 200:
            r.close()
            raise Problem(
                "Acesso restrito pela fonte."
                if r.status_code in (401, 403)
                else f"Fonte indisponível (HTTP {r.status_code})."
            )
        return r
    raise Problem("Excesso de redirecionamentos.")


def small(stop, url, sites):
    with response(stop, url, sites) as r:
        data = bytearray()
        for part in r.iter_content(32768):
            check(stop)
            data.extend(part)
            if len(data) > 6_000_000:
                raise Problem("Resposta muito grande.")
        return bytes(data)


def thumbnail(stop, url, sites, frame=False):
    if not url:
        return ""
    try:
        if frame:
            data = run(
                stop,
                "ffmpeg",
                "-protocol_whitelist",
                "https,http,tcp,tls,crypto",
                "-i",
                url,
                "-frames:v",
                "1",
                "-vf",
                "scale=360:-2",
                "-f",
                "image2pipe",
                "-vcodec",
                "mjpeg",
                "-",
                timeout=15,
            )
        else:
            data = small(stop, url, sites)
        with Image.open(io.BytesIO(data)) as im:
            im.thumbnail((360, 240))
            buf = io.BytesIO()
            im.convert("RGB").save(buf, "JPEG")
            return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    except Exception:
        check(stop)
        return ""


def streams(data, kind):
    return [
        s
        for s in data["streams"]
        if s["codec_type"] == kind and not s.get("disposition", {}).get("attached_pic")
    ]


def inspect_media(stop, url, sites):
    u = validate(url, sites)
    ext = Path(u.path).suffix.lower()
    direct = ext in DIRECT_EXTS | AUDIO
    if direct:
        data = probe(stop, url)
        f = data["format"]
        tags = f.get("tags", {})
        v = streams(data, "video")
        a = streams(data, "audio")
        info = dict(
            title=tags.get("title"),
            uploader=tags.get("artist"),
            description=tags.get("description") or tags.get("comment"),
            duration=f.get("duration"),
            filesize=f.get("size"),
            ext=ext[1:],
            **{k: v[0][k] for k in ("width", "height") if v},
        )
        thumb = thumbnail(stop, url, sites, True) if v else ""
    else:
        info = json.loads(
            run(stop, "yt-dlp", "--no-playlist", "-J", "--", url, timeout=75)
        )
        if info.get("entries") or info.get("is_live"):
            raise Problem("Use um link individual de mídia gravada.")
        formats = info.get("formats") or [info]
        v = any(x.get("vcodec") != "none" for x in formats)
        a = any(x.get("acodec") != "none" for x in formats)
        thumb = thumbnail(stop, info.get("thumbnail"), sites)
    if not (a or v):
        raise Problem("Nenhuma faixa utilizável.")
    title = sugerir_nome_arquivo(
        redact(info.get("title") or ""), redact(info.get("description") or ""), url
    )[0]
    return dict(
        url=url,
        title=safe(title),
        author=redact(info.get("uploader") or info.get("channel") or ""),
        source=next(
            (
                label
                for d, label in OPTIONAL.items()
                if (
                    u.hostname == d
                    or u.hostname.endswith("." + d)
                    or ALIASES.get(u.hostname) == d
                )
            ),
            detectar_plataforma(url),
        ),
        thumb=thumb,
        description=(info.get("description") or "")[:8000],
        duration=float(info.get("duration") or 0),
        size=int(info.get("filesize") or info.get("filesize_approx") or 0),
        width=info.get("width"),
        height=info.get("height"),
        ext=info.get("ext"),
        video=bool(v),
        audio=bool(a),
        direct=direct,
    )


def gallery_items(stop, url, sites, ancestors=()):
    validate(url, sites)
    if url in ancestors or len(ancestors) > 3:
        raise Problem("Coleção recursiva ou profunda demais.")
    rows = json.loads(run(stop, "gallery-dl", "-j", url, timeout=150))
    for row in rows:
        check(stop)
        if row[0] == -1:
            reason = str(row[1]).lower()
            if any(
                k in reason for k in ("auth", "login", "private", "permission", "403")
            ):
                raise Problem("Acesso restrito pela fonte.")
            raise Problem("A galeria não pôde ser consultada.")
        if row[0] == 6:
            meta = row[2] if len(row) > 2 else {}
            group = meta.get("title") or meta.get("highlight_id") or meta.get("id")
            for sub in gallery_items(stop, row[1], sites, ancestors + (url,)):
                if group:
                    sub[2].setdefault("highlight_title", str(group))
                yield sub
        elif row[0] == 3:
            yield row


def profile(stop, url, sites, tab):
    u = validate(url, sites)
    user = u.path.strip("/").split("/")[0]
    author = user or u.hostname
    source = detectar_plataforma(url)
    avatar = ""
    items = []
    if u.path.lower().endswith((".rss", ".xml")):
        channel = ElementTree.fromstring(small(stop, url, sites)).find("channel")
        if channel is None:
            raise Problem("Feed RSS sem canal.")
        author = channel.findtext("title") or author
        source = "RSS"
        avatar = (
            urljoin(url, channel.findtext("image/url"))
            if channel.findtext("image/url")
            else ""
        )
        for e in channel.findall("item"):
            enc = e.find("enclosure")
            if enc is None:
                continue
            media = urljoin(url, enc.get("url"))
            group = e.findtext("category") or ""
            stamp = e.findtext("pubDate")
            items.append(
                dict(
                    url=media,
                    title=e.findtext("title") or author,
                    group=group,
                    date=parsedate_to_datetime(stamp).date().isoformat()
                    if stamp
                    else "",
                    photo=enc.get("type", "").startswith("image/"),
                    direct=True,
                )
            )
    elif source == "Instagram Reels" or tab != 0:
        if source == "Instagram Reels":
            source = "Instagram"
            url = f"https://www.instagram.com/{user}/" + (
                "highlights/" if tab == 2 else "posts/"
            )
        elif source in ("YouTube", "Vimeo", "TikTok", "Loom", "PeerTube"):
            raise Problem(
                ("Destaques" if tab == 2 else "Posts")
                + " indisponíveis para este link."
            )
        info = gallery_items(stop, url, sites)
        for row in info:
            _, media, m = row[:3]
            person = m.get("user") or m.get("author") or {}
            if isinstance(person, dict):
                author = person.get("username") or person.get("name") or author
                avatar = person.get("profile_pic_url") or avatar
            elif isinstance(person, str):
                author = person
            group = (
                m.get("highlight_title")
                or m.get("highlight")
                or m.get("highlight_id")
                or m.get("album")
                or ""
            )
            if isinstance(group, dict):
                group = group.get("title") or group.get("id") or ""
            if tab == 2 and source == "Instagram" and not group:
                group = m.get("title") or ""
            ext = "." + str(m.get("extension", "")).lower()
            if ext not in DIRECT_EXTS | IMAGE_EXTS:
                raise Problem("Formato de coleção incompatível.")
            items.append(
                dict(
                    url=media,
                    title=str(m.get("filename") or m.get("post_id") or author),
                    date=str(m.get("date") or "")[:10],
                    photo=ext in IMAGE_EXTS,
                    group=str(group),
                    gallery=url,
                    direct=True,
                )
            )
    else:
        info = json.loads(
            run(stop, "yt-dlp", "--flat-playlist", "-J", "--", url, timeout=120)
        )
        if "entries" not in info:
            raise Problem("Este link não identifica um perfil ou canal.")
        author = (
            info.get("channel") or info.get("uploader") or info.get("title") or author
        )
        avatar = next(
            (
                t["url"]
                for t in info.get("thumbnails", [])
                if t.get("width") == t.get("height") and t.get("width")
            ),
            "",
        )
        for e in info["entries"]:
            if not e or not e.get("url"):
                continue
            stamp = e.get("upload_date") or (
                date.fromtimestamp(e["timestamp"]).isoformat()
                if e.get("timestamp")
                else ""
            )
            items.append(
                dict(
                    url=e["url"],
                    title=e.get("title") or e.get("id") or author,
                    group="",
                    photo=False,
                    date=date.fromisoformat(stamp).isoformat() if stamp else "",
                    direct=False,
                )
            )
    items = [
        i
        for i in items
        if (tab == 2 and i["group"])
        or (tab != 2 and not i["group"] and (tab == 1 or not i["photo"]))
    ]
    if tab == 2 and not items:
        raise Problem("Destaques indisponíveis para este link.")
    for i in items:
        validate(i["url"], sites)
        i.update(author=redact(author), title=safe(i["title"]), tab=tab)
    return dict(
        author=redact(author),
        source=source,
        thumb=thumbnail(stop, avatar, sites),
        items=items,
    )


def neutral():
    return dict(
        title=secrets.token_hex(8),
        artist=secrets.token_hex(6),
        date=str(1980 + secrets.randbelow(40)),
        comment=secrets.token_hex(12),
    )


def photo_convert(src, out, mode, title):
    with Image.open(src) as original:
        original.load()
        if original.format not in ("JPEG", "PNG", "WEBP"):
            raise Problem("Imagem incompatível.")
        before = dict(original.getexif())
        if mode == "keep":
            out.write_bytes(src.read_bytes())
        else:
            if getattr(original, "is_animated", False):
                raise Problem(
                    "Não foi possível limpar uma imagem animada sem perder quadros."
                )
            im = ImageOps.exif_transpose(original)
            im.info.clear()
            ex = Image.Exif()
            if mode == "strip":
                ex[270] = redact(before.get(270) or title)
            elif mode == "shuffle":
                tags = neutral()
                ex[270], ex[315], ex[306], ex[42016] = (
                    tags["title"],
                    tags["artist"],
                    tags["date"] + ":01:01 00:00:00",
                    tags["comment"],
                )
            im.save(out, quality=96, **({"exif": ex.tobytes()} if ex else {}))
        with Image.open(out) as result:
            result.load()
            after = dict(result.getexif())
            if (
                mode == "keep"
                and before != after
                or mode != "keep"
                and (
                    after != dict(ex)
                    or any(
                        k in result.info
                        for k in ("xmp", "comment", "XML:com.adobe.xmp")
                    )
                )
            ):
                raise Problem("Tags de imagem divergentes.")
    return ""


TECH = {
    "major_brand",
    "minor_version",
    "compatible_brands",
    "encoder",
    "language",
    "handler_name",
    "vendor_id",
    "duration",
    "rotate",
}


def tags_of(data):
    return [
        {k.lower(): v for k, v in obj.get("tags", {}).items() if k.lower() not in TECH}
        for obj in [data["format"], *data["streams"]]
    ]


def convert(stop, src, out, j, report):
    before = probe(stop, src)
    video = streams(before, "video")
    audio = streams(before, "audio")
    duration = float(before["format"].get("duration", 0))
    mode, fmt, q = j["privacy"], j["fmt"], j["quality"]
    args = ["-protocol_whitelist", "file,pipe", "-i", src]
    if fmt == "mp4":
        if not video:
            raise Problem("Sem vídeo. Selecione MP3 ou M4A.")
        h = video[0]["height"] if q == "best" else min(video[0]["height"], int(q[:-1]))
        args += [
            "-map",
            "0:V:0",
            "-map",
            "0:a:0?",
            "-vf",
            f"scale=-2:{h - h % 2}",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
        ]
    else:
        if not audio:
            raise Problem("Sem faixa de áudio.")
        args += [
            "-map",
            "0:a:0",
            "-c:a",
            "libmp3lame" if fmt == "mp3" else "aac",
            "-b:a",
            q + "k",
            "-ac",
            "2",
            "-ar",
            "48000",
        ]
    expected = {}
    if mode != "keep":
        args += ["-map_metadata", "-1", "-map_metadata:s", "-1", "-map_chapters", "-1"]
        if mode == "strip":
            expected = {
                "title": redact(tags_of(before)[0].get("title") or j["title"])
                or "Mídia"
            }
        if mode == "shuffle":
            expected = neutral()
        for k, v in expected.items():
            args += ["-metadata", k + "=" + v]
    else:
        args += ["-map_metadata", "0"]

    def progress(line):
        if duration and line.startswith("out_time_us=") and line[12:].strip().isdigit():
            report(
                min(97, 65 + int(32 * int(line[12:]) / 1e6 / duration)), "Convertendo"
            )

    run(stop, "ffmpeg", "-xerror", *args, "-progress", "pipe:1", out, progress=progress)
    after = probe(stop, out)
    length = float(after["format"].get("duration", 0))
    if (
        length <= 0
        or duration
        and abs(length - duration) > max(0.6, 0.01 * duration)
        or bool(audio) != bool(streams(after, "audio"))
        or bool(streams(after, "video")) != (fmt == "mp4")
    ):
        raise Problem("Arquivo incompleto ou faixas divergentes.")
    actual = tags_of(after)
    custom_handlers = [
        st.get("tags", {}).get("handler_name", "") for st in after["streams"]
    ]
    if mode != "keep" and (
        actual[0] != expected
        or any(actual[1:])
        or any(x not in ("", "VideoHandler", "SoundHandler") for x in custom_handlers)
    ):
        raise Problem("Não foi possível confirmar a privacidade pedida.")
    if mode == "keep" and (
        tags_of(before) != actual
        or custom_handlers
        != [st.get("tags", {}).get("handler_name", "") for st in before["streams"]]
    ):
        return "O formato final não preservou todas as tags."
    return ""


def fetch(stop, j, tmp, report):
    sites, url = j["sites"], j["url"]
    validate(url, sites)
    if j.get("gallery"):
        validate(j["gallery"], sites)
        run(stop, "gallery-dl", "-D", tmp, "-f", "source.{extension}", url, cwd=tmp)
    elif j["direct"]:
        src = tmp / "source.bin"
        with response(stop, url, sites) as r, src.open("wb") as file:
            size = int(r.headers.get("Content-Length", 0))
            for block in r.iter_content(65536):
                check(stop)
                file.write(block)
                report(
                    min(64, int(file.tell() * 64 / size)) if size else 0, "Recebendo"
                )
            if size and file.tell() != size:
                raise Problem("Transferência incompleta.")
    else:
        fmt = QUALITY_FORMATS[j["quality"]] + "/bv" if j["fmt"] == "mp4" else "ba/b"

        def progress(line):
            m = re.search(r"(\d+\.?\d*)%", line)
            if m:
                report(int(float(m[1]) * 0.64), "Baixando")

        run(
            stop,
            "yt-dlp",
            "--no-playlist",
            "--abort-on-unavailable-fragments",
            "--newline",
            "-f",
            fmt,
            "-o",
            "source.%(ext)s",
            "--",
            url,
            cwd=tmp,
            progress=progress,
        )
    files = list(tmp.glob("source.*"))
    if len(files) != 1 or files[0].suffix == ".part" or not files[0].stat().st_size:
        raise Problem("O motor não produziu um arquivo completo.")
    return files[0]


def transfer(stop, j, report):
    folder = destination(j["dest"])
    if j.get("tab") is not None or (j["organize"] and j["author"]):
        folder /= safe(j["author"])[:60]
    if j.get("tab") is not None:
        folder /= (
            "Imagens - Destaques"
            if j["tab"] == 2
            else "Imagens - Posts"
            if j["photo"]
            else "Videos"
        )
        if j["group"]:
            folder /= safe(j["group"])
    folder = destination(str(folder))
    folder.mkdir(parents=True, exist_ok=True)
    # No Windows, mkdtemp pode repetir indefinidamente quando a ACL nega a criação.
    stage = folder / (".captura-" + secrets.token_hex(12))
    stage.mkdir()
    try:
        tmp = stage
        report(0, "Conectando")
        src = fetch(stop, j, tmp, report)
        report(65, "Verificando")
        ext = j["fmt"]
        if j.get("photo"):
            with Image.open(src) as im:
                ext = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}.get(im.format)
            if not ext:
                raise Problem("Imagem incompatível.")
        out = tmp / ("final." + ext)
        warning = (
            photo_convert(src, out, j["privacy"], j["title"])
            if j.get("photo")
            else convert(stop, src, out, j, report)
        )
        name = safe(j["name"])
        target = folder / (name + "." + ext)
        with PUBLICATION:
            check(stop)
            i = 1
            while target.exists():
                if j["collision"] == 2:
                    return None
                if j["collision"] == 1:
                    if target.is_symlink() or not target.is_file():
                        raise Problem("Destino não substituível.")
                    break
                target = folder / f"{name} ({i}).{ext}"
                i += 1
            (out.replace if j["collision"] == 1 else out.rename)(target)
        return dict(path=str(target), warning=warning, size=target.stat().st_size)
    finally:
        shutil.rmtree(stage, ignore_errors=True)

