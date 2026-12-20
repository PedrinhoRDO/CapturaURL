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
except (ModuleNotFoundError, PackageNotFoundError):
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
                    if "drm protected" in msg or "drm-protected" in msg:
                        raise Problem(
                            "A fonte não ofereceu uma faixa utilizável sem proteção DRM."
                        )
                    if "429" in msg:
                        raise Problem(
                            "Limite de consultas atingido. Aguarde antes de tentar de novo."
                        )
                    if (
                        "impersonate" in msg
                        and "no impersonate" not in msg
                        and "none of these" in msg
                    ):
                        raise Problem(
                            "A fonte exige um cliente de rede indisponível nesta instalação."
                        )
                    if "video is unavailable" in msg:
                        raise Problem("Este vídeo está indisponível na fonte.")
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
            "-show_chapters",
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


def gallery_items(
    stop, url, sites, ancestors=(), session=(), timeout=150, deadline=None
):
    if session and urlsplit(url).hostname not in ("www.instagram.com", "instagram.com"):
        raise Problem("Sessão disponível apenas para o Instagram.")
    validate(url, sites)
    if url in ancestors or len(ancestors) > 3:
        raise Problem("Coleção recursiva ou profunda demais.")
    if deadline is None:
        deadline = time.monotonic() + timeout
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise Problem("Tempo de espera esgotado.")
    opts = ("-o", "extractor.instagram.videos=merged")
    rows = json.loads(
        run(stop, "gallery-dl", *session, *opts, "-j", url, timeout=remaining)
    )
    for row in rows:
        check(stop)
        if row[0] == -1:
            reason = str(row[1:]).lower()
            if "429" in reason or "ratelimit" in reason:
                raise Problem(
                    "Limite de consultas atingido. Aguarde antes de tentar de novo."
                )
            if any(
                k in reason for k in ("auth", "login", "private", "permission", "403")
            ):
                raise Problem("Acesso restrito pela fonte.")
            raise Problem("A galeria não pôde ser consultada.")
        if row[0] == 6:
            meta = row[2] if len(row) > 2 else {}
            group = meta.get("title") or meta.get("highlight_id") or meta.get("id")
            for sub in gallery_items(
                stop, row[1], sites, ancestors + (url,), session, deadline=deadline
            ):
                if group:
                    sub[2].setdefault("highlight_title", str(group))
                yield sub
        elif row[0] == 3:
            yield row


def instagram_embed(stop, path, sites):
    # Read only the JSON published by the public embed, never evaluate page scripts.
    page = small(stop, f"https://www.instagram.com/{path}/embed/", sites).decode("utf8")
    match = re.search(r'"contextJSON"\s*:\s*', page)
    if not match:
        raise Problem("A prévia pública do Instagram não está disponível.")
    payload, _ = json.JSONDecoder().raw_decode(page, match.end())
    return json.loads(payload)


class InstagramOverview:
    """One public header shared by the collection jobs of a single verification."""

    def __init__(self):
        self.lock = threading.Lock()
        self.data = None
        self.avatar = None

    def read(self, stop, handle, sites):
        with self.lock:
            check(stop)
            if self.data is None:
                try:
                    ctx = instagram_embed(stop, handle, sites)["context"]
                    self.data = (
                        ctx if ctx.get("username", "").lower() == handle.lower() else {}
                    )
                except (
                    Problem,
                    KeyError,
                    TypeError,
                    ValueError,
                    requests.RequestException,
                ):
                    check(stop)
                    self.data = {}
            return self.data

    def picture(self, stop, link, sites):
        with self.lock:
            check(stop)
            if self.avatar is None and link:
                self.avatar = thumbnail(stop, link, sites)
            return self.avatar or ""


def instagram_public(user, context):
    if context.get("username", "").lower() != user.lower():
        raise Problem("O Instagram não confirmou o perfil.")
    for entry in context.get("graphql_media") or []:
        post = entry.get("shortcode_media") or {}
        code = post.get("shortcode", "")
        if not re.fullmatch("[a-zA-Z0-9_-]+", code):
            continue
        stamp = post.get("taken_at_timestamp")
        meta = dict(
            user=context,
            display_url=post.get("display_url"),
            post_id=code,
            date=date.fromtimestamp(stamp).isoformat() if stamp else "",
        )
        if post.get("is_video"):
            yield [
                3,
                f"https://www.instagram.com/p/{code}/",
                dict(meta, extension="mp4", public_post=True),
            ]
        elif post.get("display_url"):
            yield [3, post["display_url"], dict(meta, extension="jpg")]


def instagram_rows(
    stop, parts, sites, tab, browser, cookies_file, notes, limit, overview
):
    story = parts[0] == "stories"
    if story and len(parts) >= 2 and parts[1] == "highlights":
        if tab != 2 or len(parts) != 3 or not parts[2].isdigit():
            raise Problem("Abra este link em Destaques.")
        paths = ["/".join(parts)]
        user = "Instagram"
    else:
        if story and tab != 3:
            raise Problem("Abra este link em Stories.")
        if story:
            parts = parts[1:]
        user = parts[0] if parts else ""
        if (
            not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.]{0,29}", user)
            or user in ("p", "reel", "explore", "accounts", "stories")
            or len(parts) > 2
            or (
                len(parts) == 2
                and not (
                    parts[1].isdigit()
                    if story
                    else parts[1] in ("posts", "reels", "tagged", "highlights")
                )
            )
        ):
            raise Problem(
                "Cole o perfil do Instagram ou um link de story. Para um Reel individual, use Vídeos e posts."
            )
        paths = [
            [user + "/posts", user + "/reels"],
            [user + "/posts", user + "/reels"],
            [user + "/highlights"],
            ["stories/" + ("/".join(parts) if story else user)],
        ][tab]
    session = ()
    if browser:
        if browser not in ("firefox", "chrome", "edge"):
            raise Problem("Navegador inválido.")
        session = ("--cookies-from-browser", browser + "/instagram.com")
    elif cookies_file:
        session = ("--cookies", str(Path(cookies_file).resolve()))
    found = False
    videos = set()
    post_ids = set()
    total = None
    for path in paths:
        if tab in (0, 1) and path.endswith("/reels") and found:
            total = overview.read(stop, user, sites).get("posts_count")
            if type(total) is int and total > 0 and len(post_ids) >= total:
                break
        if tab == 0 and limit > 0 and len(videos) >= limit:
            notes.append(
                "Limite atingido nos posts. Limpe o limite e verifique novamente para incluir a aba Reels."
            )
            break
        try:
            for row in gallery_items(
                stop,
                f"https://www.instagram.com/{path}/",
                sites,
                session=session,
                timeout=20 if found else (55 if session else 15),
            ):
                found = True
                meta = row[2]
                post_id = meta.get("post_id") or meta.get("post_shortcode")
                if post_id:
                    post_ids.add(str(post_id))
                if "." + str(meta.get("extension", "")).lower() in DIRECT_EXTS:
                    videos.add(meta.get("media_id") or row[1])
                yield row
        except Problem as exc:
            check(stop)
            if "Limite de consultas" in str(exc):
                if not found:
                    raise
                notes.append(
                    "Lista parcial. Limite de consultas do Instagram atingido."
                )
                break
            if found:
                notes.append("Lista parcial. O Instagram não retornou toda a coleção.")
                continue
            if tab in (0, 1) and path != paths[-1] and session:
                notes.append("O Instagram não retornou todos os posts.")
                continue
            if tab in (0, 1) and not session:
                break
            if tab == 3:
                raise Problem(
                    "Stories indisponíveis. Confira se há stories ativos e selecione uma sessão do Instagram com acesso."
                ) from exc
            raise Problem(
                "O Instagram não liberou a coleção. Confira o link e a sessão selecionada."
            ) from exc
    if found and type(total) is int and post_ids and len(post_ids) < total:
        notes.append(
            f"Consulta parcial. {len(post_ids)} de {total} publicações disponíveis."
        )
    if not found and tab in (0, 1) and not session:
        try:
            yield from instagram_public(user, overview.read(stop, user, sites))
        except (Problem, ValueError, KeyError, requests.RequestException) as exc:
            check(stop)
            raise Problem(
                "Sem prévia pública. Confira o perfil ou selecione uma sessão do Instagram."
            ) from exc
        notes.append(
            "Prévia pública parcial. Para consultar mais itens, selecione uma sessão do Instagram."
        )


def playlist_videos(data):
    for item in data.get("entries") or []:
        if not item:
            continue
        if "entries" in item:
            yield from playlist_videos(item)
        elif item.get("live_status") not in ("is_live", "is_upcoming"):
            yield item


def domain_for_gallery(host):
    return any(
        host == d or host.endswith("." + d)
        for d in (
            "reddit.com",
            "pinterest.com",
            "tumblr.com",
            "imgur.com",
            "x.com",
            "twitter.com",
            "facebook.com",
        )
    )


def profile(stop, url, sites, tab, browser="", cookies_file="", limit=0, overview=None):
    u = validate(url, sites)
    parts = u.path.strip("/").split("/")
    user = parts[0]
    if type(limit) is not int or limit < 0:
        raise Problem("Limite inválido.")
    if tab not in range(4):
        raise Problem("Tipo de coleção inválido.")
    notes = []
    author = user or u.hostname
    source = detectar_plataforma(url)
    avatar = ""
    items = []
    followers = total_posts = None
    fullname = ""
    if source != "Instagram Reels" and (tab == 3 or browser or cookies_file):
        raise Problem(
            "Stories e sessão de perfil estão disponíveis apenas para o Instagram."
        )
    if source == "Instagram Reels" and u.hostname not in (
        "instagram.com",
        "www.instagram.com",
        "m.instagram.com",
    ):
        raise Problem("Cole um link de perfil de instagram.com.")
    if u.path.lower().endswith((".rss", ".xml")) and source != "Instagram Reels":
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
    elif (
        source == "Instagram Reels"
        or tab == 2
        or (
            tab == 1
            and source not in ("YouTube", "Vimeo", "TikTok", "Loom", "PeerTube")
            and domain_for_gallery(u.hostname)
        )
    ):
        if source == "Instagram Reels":
            source = "Instagram"
            if user == "stories" and len(parts) > 1:
                author = parts[1]
            overview = overview or InstagramOverview()
            info = instagram_rows(
                stop, parts, sites, tab, browser, cookies_file, notes, limit, overview
            )
        elif source in ("YouTube", "Vimeo", "TikTok", "Loom", "PeerTube"):
            raise Problem(
                ("Destaques" if tab == 2 else "Posts")
                + " indisponíveis para este link."
            )
        else:
            info = gallery_items(stop, url, sites)
        for row in info:
            _, media, m = row[:3]
            extract = m.get("public_post", False)
            if media.startswith("ytdl:"):
                extract = not m.get("video_url")
                media = m.get("video_url") or media[5:]
                if not media.startswith(("http://", "https://")):
                    continue
            person = m.get("user") or m.get("author") or {}
            if isinstance(person, dict):
                followers = person.get("followers_count", followers)
                total_posts = person.get("posts_count", total_posts)
                fullname = person.get("full_name") or fullname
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
            if tab != 2:
                group = ""
            ext = (
                "."
                + str(
                    m.get("extension") or Path(urlsplit(media).path).suffix.lstrip(".")
                ).lower()
            )
            if ext not in DIRECT_EXTS | IMAGE_EXTS:
                continue
            items.append(
                dict(
                    url=media,
                    title=str(m.get("filename") or m.get("post_id") or author),
                    date=str(m.get("date") or "")[:10],
                    photo=ext in IMAGE_EXTS,
                    group=str(group),
                    direct=not extract,
                    cover=m.get("display_url")
                    or m.get("thumbnail_src")
                    or (media if ext in IMAGE_EXTS else ""),
                    media_id=m.get("media_id"),
                )
            )
    else:
        bounds = ("--playlist-end", str(limit)) if limit > 0 else ()
        if bounds:
            notes.append(
                "Consulta limitada. Limpe o limite e verifique de novo para buscar a lista completa."
            )
        try:
            data = run(
                stop, "yt-dlp", "--flat-playlist", *bounds, "-J", "--", url, timeout=120
            )
        except Problem as exc:
            check(stop)
            if (
                bounds
                or source not in ("TikTok", "YouTube", "Vimeo")
                or not str(exc).startswith(("Falha em", "Tempo de"))
            ):
                raise
            data = run(
                stop,
                "yt-dlp",
                "--flat-playlist",
                "--playlist-end",
                "30",
                "-J",
                "--",
                url,
                timeout=60,
            )
            notes.append(
                "Lista parcial. A consulta completa falhou. Exibindo até 30 itens por lista."
            )
        info = json.loads(data)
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
        followers = info.get("channel_follower_count")
        total_posts = info.get("playlist_count")
        for e in playlist_videos(info):
            if not e or not e.get("url"):
                continue
            link = e.get("url")
            if not link.startswith(("http://", "https://")):
                if source == "YouTube" and re.fullmatch(r"[\w-]{11}", link):
                    link = "https://www.youtube.com/watch?v=" + link
                else:
                    continue
            stamp = e.get("upload_date") or (
                date.fromtimestamp(e["timestamp"]).isoformat()
                if e.get("timestamp")
                else ""
            )
            items.append(
                dict(
                    url=link,
                    cover=e.get("thumbnail")
                    or next(
                        (
                            t.get("url")
                            for t in reversed(e.get("thumbnails") or [])
                            if t.get("url")
                        ),
                        "",
                    ),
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
        or (tab != 2 and not i["group"] and (tab in (1, 3) or not i["photo"]))
    ]
    if tab == 2 and not items:
        raise Problem("Destaques indisponíveis para este link.")
    if tab == 3 and not items:
        raise Problem("Nenhum story ativo disponível para a sessão atual.")
    seen = set()
    unique = []
    for i in items:
        identity = i["url"]
        if source == "Instagram":
            identity = i.pop("media_id", None) or urlsplit(identity).path
        if identity in seen:
            continue
        seen.add(identity)
        unique.append(i)
        validate(i["url"], sites)
        i.update(author=redact(author), title=safe(i["title"]), tab=tab, origin=url)
    if (
        source == "Instagram"
        and followers is None
        and not u.path.startswith("/stories/highlights/")
    ):
        try:
            handle = parts[1] if parts[0] == "stories" else user
            ctx = overview.read(stop, handle, sites)
            if ctx.get("username", "").lower() == handle.lower():
                followers = ctx.get("followers_count")
                total_posts = ctx.get("posts_count")
                fullname = ctx.get("full_name") or fullname
                avatar = ctx.get("profile_pic_url") or avatar
        except (Problem, KeyError, TypeError, ValueError, requests.RequestException):
            check(stop)
    return dict(
        followers=followers if type(followers) is int else None,
        posts=total_posts if type(total_posts) is int else None,
        fullname=redact(fullname)[:80],
        author=redact(author),
        source=source,
        thumb=overview.picture(stop, avatar, sites)
        if overview
        else thumbnail(stop, avatar, sites),
        items=unique,
        notice=" ".join(notes),
    )


def profile_covers(stop, entries, sites, page):
    from concurrent.futures import ThreadPoolExecutor

    def load(pair):
        index, item = pair
        check(stop)
        src = item.get("cover") or (item["url"] if item["direct"] else "")
        if not isinstance(src, str) or not src:
            return index, ""
        frame = not item.get("cover") and not item["photo"]
        image = thumbnail(stop, src, sites, frame)
        if not image and item.get("direct") and not item["photo"] and not frame:
            image = thumbnail(stop, item["url"], sites, True)
        return index, image

    with ThreadPoolExecutor(max_workers=4) as pool:
        return dict(page=page, pictures=dict(pool.map(load, entries)))


def neutral():
    return dict(
        title=secrets.token_hex(8),
        artist=secrets.token_hex(6),
        date=str(1980 + secrets.randbelow(40)),
        comment=secrets.token_hex(12),
        album=secrets.token_hex(8),
        album_artist=secrets.token_hex(8),
        composer=secrets.token_hex(8),
        # ID3 readers can interpret a leading number as a standard genre code.
        genre=secrets.choice("abcdef") + secrets.token_hex(5),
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
                    secrets.token_hex(16),
                )
                ex[305] = secrets.token_hex(8)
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
                        for k in (
                            "xmp",
                            "comment",
                            "XML:com.adobe.xmp",
                            "icc_profile",
                            "photoshop",
                            "iptc",
                        )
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
        if mode in ("clean", "shuffle"):
            args += ["-fflags", "+bitexact", "-flags:a", "+bitexact"]
            if fmt == "mp4":
                args += ["-flags:v", "+bitexact", "-metadata:s:v", "encoder= "]
            if fmt == "mp3" and mode == "clean":
                args += ["-id3v2_version", "0", "-write_id3v1", "0"]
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
    if mode in ("clean", "shuffle"):
        # Compare every output field, including tags otherwise classified as technical.
        fields = {k.lower(): v for k, v in after["format"].get("tags", {}).items()}
        for key in ("major_brand", "minor_version", "compatible_brands"):
            fields.pop(key, None)
        if fields != expected or after.get("chapters"):
            raise Problem("O arquivo contém metadados inesperados.")
        allowed = {
            "handler_name": ("VideoHandler", "SoundHandler"),
            "vendor_id": ("[0][0][0][0]",),
            "language": ("und",),
            "encoder": (" ", "Lavf lame"),
        }
        for stream in after["streams"]:
            if any(
                v not in allowed.get(k.lower(), ())
                for k, v in stream.get("tags", {}).items()
            ):
                raise Problem("A faixa contém dados adicionais. Arquivo não salvo.")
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
    if j.get("tab") is not None and j.get("origin"):
        validate(j["origin"], sites)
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
            *(["--check-formats"] if detectar_plataforma(url) == "Vimeo" else []),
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
    if not j.get("exact") and (
        j.get("tab") is not None or (j["organize"] and j["author"])
    ):
        folder /= safe(j["author"])[:60]
    if not j.get("exact") and j.get("tab") is not None:
        folder /= (
            "Stories"
            if j["tab"] == 3
            else ("Imagens - Destaques" if j["photo"] else "Videos - Destaques")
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
        name = secrets.token_hex(12) if j["privacy"] == "shuffle" else safe(j["name"])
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
