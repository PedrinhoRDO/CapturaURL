"""Núcleo local do CapturaURL (baixador de vídeos por URL).

Usado diretamente pela interface desktop (gui.py) e pela CLI (cli.py).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import unquote, urlparse


WINDOWS_FORBIDDEN = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
DIRECT_EXTS = {".mp4", ".webm", ".mkv", ".mov", ".m4v"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
_WIN_NO_WINDOW = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if sys.platform == "win32" else {}


def obter_dimensoes_imagem(caminho: Path) -> tuple[Optional[int], Optional[int]]:
    """Lê largura e altura de PNG, JPEG ou WEBP pelos cabeçalhos binários (sem abrir janela)."""
    try:
        with caminho.open("rb") as f:
            data = f.read(65536)
        # PNG
        if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
            w = int.from_bytes(data[16:20], "big")
            h = int.from_bytes(data[20:24], "big")
            return w, h
        # WEBP
        if data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) >= 30:
            chunk = data[12:16]
            if chunk == b"VP8X":
                w = 1 + int.from_bytes(data[24:27], "little")
                h = 1 + int.from_bytes(data[27:30], "little")
                return w, h
            if chunk == b"VP8 " and len(data) >= 30:
                w = int.from_bytes(data[26:28], "little") & 0x3FFF
                h = int.from_bytes(data[28:30], "little") & 0x3FFF
                return w, h
            if chunk == b"VP8L" and len(data) >= 25:
                b0, b1, b2, b3 = data[21], data[22], data[23], data[24]
                w = 1 + (b0 | ((b1 & 0x3F) << 8))
                h = 1 + (((b1 & 0xC0) >> 6) | (b2 << 2) | ((b3 & 0x0F) << 10))
                return w, h
        # JPEG
        if data[:2] == b"\xff\xd8":
            i = 2
            while i + 9 < len(data):
                if data[i] != 0xFF:
                    i += 1
                    continue
                marker = data[i + 1]
                if marker in {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}:
                    h = int.from_bytes(data[i + 5 : i + 7], "big")
                    w = int.from_bytes(data[i + 7 : i + 9], "big")
                    return w, h
                if marker in {0xD8, 0xD9} or (0xD0 <= marker <= 0xD7):
                    i += 2
                    continue
                seg_len = int.from_bytes(data[i + 2 : i + 4], "big")
                if seg_len < 2:
                    break
                i += 2 + seg_len
    except OSError:
        pass
    return None, None


class BaixadorError(Exception):
    def __init__(self, code: str, message: str, hint: str = "", recoverable: bool = True):
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint
        self.recoverable = recoverable


@dataclass
class InspectMetadata:
    plataforma: str
    id_publicacao: str
    titulo: str
    autor: str
    descricao: str
    duracao_segundos: Optional[float]
    url_original: str
    extensao: str
    nome_sugerido: str
    origem_nome: str
    requer_juncao_ffmpeg: bool


@dataclass
class DownloadResult:
    estado: str
    caminho_final: str
    tamanho_bytes: int
    sha256: str
    probe: dict
    juncao_ffmpeg_executada: bool


def detectar_plataforma(url: str) -> str:
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower().removeprefix("www.")
    path = parsed.path.lower()
    if host in {"youtu.be"} or host == "youtube.com" or host.endswith(".youtube.com"):
        return "YouTube"
    if host == "instagram.com" or host.endswith(".instagram.com"):
        return "Instagram Reels"
    if host == "tiktok.com" or host.endswith(".tiktok.com"):
        return "TikTok"
    if host == "vimeo.com" or host.endswith(".vimeo.com"):
        return "Vimeo"
    if host == "loom.com" or host.endswith(".loom.com"):
        return "Loom"
    if any(path.endswith(ext) for ext in DIRECT_EXTS):
        return "Link direto de vídeo"
    if "/w/" in path or "/videos/watch/" in path:
        return "PeerTube"
    return "Fonte web"


def sanitizar_nome_windows(nome: str, limite: int = 96) -> str:
    limpo = WINDOWS_FORBIDDEN.sub(" ", nome).strip()
    limpo = re.sub(r"\s+", " ", limpo).rstrip(". ")
    if not limpo:
        return "video_baixado"
    return limpo[:limite].rstrip(". ")


def sugerir_nome_arquivo(titulo: str, descricao: str, url: str) -> tuple[str, str]:
    if titulo and titulo.strip():
        return sanitizar_nome_windows(titulo), "titulo"
    for linha in (descricao or "").splitlines():
        texto = linha.strip().lstrip("#").strip()
        if len(texto) >= 6 and not texto.lower().startswith(("http://", "https://")):
            return sanitizar_nome_windows(texto[:72]), "descricao"
    parsed = urlparse(url)
    segmento = unquote(Path(parsed.path).stem).replace("_", " ").replace("-", " ").strip()
    if segmento:
        return sanitizar_nome_windows(segmento), "link_direto"
    return "video_baixado", "fallback"


def _validar_url(url: str) -> None:
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username is not None:
        raise BaixadorError(
            "INVALID_URL",
            "Informe uma URL completa começando com http:// ou https://.",
            "Copie o link direto da barra de endereços do navegador.",
        )


def _traduzir_erro_ytdlp(stderr_text: str) -> BaixadorError:
    low = stderr_text.lower()
    if "sign in" in low or "login" in low or "cookies" in low or "private" in low:
        return BaixadorError(
            "AUTH_REQUIRED",
            "Esta publicação exige autenticação ou está restrita a usuários logados.",
            "No escopo inicial sem login, apenas publicações públicas podem ser baixadas.",
        )
    if "unavailable" in low or "404" in low or "removed" in low:
        return BaixadorError(
            "UNAVAILABLE",
            "O vídeo não está disponível ou foi removido pela plataforma.",
            "Abra o link no navegador para confirmar se continua público.",
        )
    if "drm" in low or "restricted" in low or "forbidden" in low:
        return BaixadorError(
            "RESTRICTED_DOWNLOAD",
            "A fonte restringe o download direto ou utiliza proteção DRM.",
            "Verifique se há autorização ou link de download direto para o conteúdo.",
        )
    if "timed out" in low or "connection" in low or "getaddrinfo" in low:
        return BaixadorError(
            "NETWORK_ERROR",
            "Falha de conexão ao consultar a plataforma.",
            "Verifique sua conexão com a internet e tente novamente.",
        )
    return BaixadorError("EXTRACTOR_ERROR", stderr_text.strip() or "Falha ao consultar a URL.")


def calcular_sha256(caminho: Path) -> str:
    h = hashlib.sha256()
    with caminho.open("rb") as f:
        for bloco in iter(lambda: f.read(1024 * 1024), b""):
            h.update(bloco)
    return h.hexdigest()


def inspecionar_midia_ffprobe(caminho: Path, ffprobe_bin: str = "ffprobe") -> dict:
    cmd = [
        ffprobe_bin,
        "-v", "error",
        "-show_format",
        "-show_streams",
        "-of", "json",
        str(caminho),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False, shell=False, **_WIN_NO_WINDOW)
    if proc.returncode != 0:
        raise BaixadorError(
            "INVALID_MEDIA",
            "O arquivo baixado não abriu como mídia válida no ffprobe.",
            "O arquivo temporário foi mantido para diagnóstico; tente baixar novamente.",
        )
    data = json.loads(proc.stdout)
    streams = data.get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not v_stream:
        raise BaixadorError(
            "NO_VIDEO_STREAM",
            "Nenhuma faixa de vídeo reproduzível encontrada no arquivo final.",
        )
    return {
        "codec_video": v_stream.get("codec_name", "desconhecido"),
        "codec_audio": a_stream.get("codec_name", "sem_audio") if a_stream else "sem_audio",
        "largura": int(v_stream.get("width", 0)),
        "altura": int(v_stream.get("height", 0)),
        "duracao_segundos": float(data.get("format", {}).get("duration", 0.0)),
        "reproduzivel": True,
    }


def inspect_url(url: str, ytdlp_bin: Optional[str] = None) -> InspectMetadata:
    _validar_url(url)
    yt_exe = ytdlp_bin or _resolver_binario("yt-dlp", "yt-dlp.exe")
    cmd = [
        yt_exe, "--ignore-config", "--no-cache-dir",
        "--no-playlist",
        "--dump-single-json",
        "--skip-download",
        "--no-warnings",
        "--",
        url.strip(),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False, shell=False, **_WIN_NO_WINDOW)
    if proc.returncode != 0:
        raise _traduzir_erro_ytdlp(proc.stderr)

    info = json.loads(proc.stdout)
    if info.get("_type") == "playlist" and len(info.get("entries") or []) > 1:
        raise BaixadorError(
            "PLAYLIST_NOT_SUPPORTED",
            "Esta URL aponta para vários vídeos (playlist ou coleção).",
            "Cole o endereço de uma única publicação individual.",
        )

    titulo = (info.get("title") or "").strip()
    descricao = (info.get("description") or "").strip()
    nome_sugerido, origem_nome = sugerir_nome_arquivo(titulo, descricao, url)
    ext = (info.get("ext") or "mp4").lower()
    requer_juncao = "+" in str(info.get("format_id") or "") or bool(info.get("requested_formats"))

    return InspectMetadata(
        plataforma=detectar_plataforma(url),
        id_publicacao=str(info.get("id") or ""),
        titulo=titulo,
        autor=str(info.get("uploader") or info.get("channel") or ""),
        descricao=descricao,
        duracao_segundos=info.get("duration"),
        url_original=url.strip(),
        extensao="mp4" if requer_juncao else ext,
        nome_sugerido=nome_sugerido,
        origem_nome=origem_nome,
        requer_juncao_ffmpeg=requer_juncao,
    )


QUALITY_FORMATS = {
    "best": "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/bv*+ba/b",
    "1080p": "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/bv*[height<=1080]+ba/b[height<=1080]/b",
    "720p": "bv*[height<=720][ext=mp4]+ba[ext=m4a]/bv*[height<=720]+ba/b[height<=720]/b",
    "480p": "bv*[height<=480][ext=mp4]+ba[ext=m4a]/bv*[height<=480]+ba/b[height<=480]/b",
    "360p": "bv*[height<=360][ext=mp4]+ba[ext=m4a]/bv*[height<=360]+ba/b[height<=360]/b",
}


def protected_folder():
    root = Path(__file__).resolve().parents[1]
    config = root / ".protected-dir"
    return Path(config.read_text("utf8").strip()) if config.is_file() else root / "baixador"


def _proteger_destino(destino: Path):
    diario = protected_folder()
    if destino.resolve().is_relative_to(diario.resolve()):
        raise BaixadorError("INVALID_PATH", "A pasta do aplicativo é protegida.")


def download_url(
    url: str,
    destino: Path,
    nome: str,
    *,
    qualidade: str = "best",
    canal: str = "",
    ytdlp_bin: Optional[str] = None,
    ffmpeg_dir: Optional[Path] = None,
    on_progress: Optional[Callable[[dict], None]] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
    espaco_minimo_mb: int = 250,
) -> DownloadResult:
    _validar_url(url)
    if canal and canal.strip():
        destino = destino / sanitizar_nome_windows(canal, limite=60)
    _proteger_destino(destino)
    destino.mkdir(parents=True, exist_ok=True)

    uso = shutil.disk_usage(destino)
    if uso.free < espaco_minimo_mb * 1024 * 1024:
        raise BaixadorError(
            "INSUFFICIENT_DISK_SPACE",
            f"Espaço livre insuficiente em {destino} ({uso.free // (1024*1024)} MB disponíveis).",
            "Libere espaço em disco ou escolha outra pasta de destino.",
        )

    nome_seguro = sanitizar_nome_windows(nome)
    staging_dir = destino / ".capturaurl_staging"
    staging_dir.mkdir(parents=True, exist_ok=True)
    template = str(staging_dir / (nome_seguro.replace("%","%%")+".%(ext)s"))

    yt_exe = ytdlp_bin or _resolver_binario("yt-dlp", "yt-dlp.exe")
    fmt = QUALITY_FORMATS.get(qualidade, QUALITY_FORMATS["best"])
    cmd = [
        yt_exe, "--ignore-config", "--no-cache-dir",
        "--no-playlist",
        "--newline",
        "--continue",
        "--merge-output-format", "mp4",
        "-f", fmt,
        "-o", template,
    ]
    if ffmpeg_dir:
        cmd.extend(["--ffmpeg-location", str(ffmpeg_dir)])
    cmd.extend(["--", url.strip()])

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        shell=False,
        **_WIN_NO_WINDOW,
    )

    juncao_detectada = False
    logs: list[str] = []
    assert proc.stdout is not None
    for linha in proc.stdout:
        logs.append(linha)
        if cancel_check and cancel_check():
            proc.terminate()
            raise BaixadorError(
                "CANCELLED",
                "Download cancelado pelo usuário. Arquivos parciais foram preservados para retomada.",
                recoverable=True,
            )
        if "[Merger]" in linha or "Merging formats" in linha:
            juncao_detectada = True
            if on_progress:
                on_progress({"etapa": "muxing_ffmpeg", "percentual": 96, "detalhe": "Combinando áudio e vídeo via FFmpeg..."})
        elif "[download]" in linha and "%" in linha:
            match = re.search(r"(\d+(?:\.\d+)?)%", linha)
            if match and on_progress:
                on_progress({"etapa": "downloading", "percentual": float(match.group(1)), "detalhe": linha.strip()})

    ret = proc.wait()
    if ret != 0:
        raise _traduzir_erro_ytdlp("\n".join(logs[-15:]))

    candidatos = sorted(staging_dir.glob(f"{nome_seguro}.*"), key=lambda p: p.stat().st_mtime, reverse=True)
    arquivo_staging = next((p for p in candidatos if p.suffix.lower() in DIRECT_EXTS), None)
    if not arquivo_staging or not arquivo_staging.exists():
        raise BaixadorError(
            "MUX_FAILED",
            "Não foi possível localizar o vídeo combinado após o download.",
            "Verifique se o FFmpeg está instalado e acessível no PATH ou na pasta do aplicativo.",
        )

    if on_progress:
        on_progress({"etapa": "verifying_ffprobe", "percentual": 99, "detalhe": "Validando integridade com ffprobe e SHA-256..."})

    ffprobe_bin = str(ffmpeg_dir / "ffprobe.exe") if ffmpeg_dir else "ffprobe"
    probe = inspecionar_midia_ffprobe(arquivo_staging, ffprobe_bin=ffprobe_bin)
    sha256 = calcular_sha256(arquivo_staging)

    final_path = destino / f"{nome_seguro}{arquivo_staging.suffix}"
    contador = 2
    while final_path.exists():
        final_path = destino / f"{nome_seguro} ({contador}){arquivo_staging.suffix}"
        contador += 1

    os.replace(arquivo_staging, final_path)
    return DownloadResult(
        estado="concluido",
        caminho_final=str(final_path),
        tamanho_bytes=final_path.stat().st_size,
        sha256=sha256,
        probe=probe,
        juncao_ffmpeg_executada=juncao_detectada,
    )


def _resolver_binario(nome_padrao: str, exe_windows: str) -> str:
    candidato = Path(sys.executable).parent / ("tools" if os.environ.get("CAPTURAURL_INSTALLED") else "") / exe_windows
    if candidato.exists():
        return str(candidato)
    return str(candidato) if os.environ.get("CAPTURAURL_INSTALLED") else nome_padrao


def _normalizar_url_perfil(url: str) -> str:
    limpa = url.strip()
    parsed = urlparse(limpa)
    if "instagram.com" in parsed.netloc.lower():
        caminho = parsed.path.rstrip("/") + "/"
        return f"https://www.instagram.com{caminho}"
    return limpa


def inspect_profile(
    url: str,
    *,
    cookies_browser: str = "",
    cookies_file: str = "",
    ytdlp_bin: Optional[str] = None,
    gallery_dl_bin: Optional[str] = None,
) -> dict:
    _validar_url(url)
    url_limpa = _normalizar_url_perfil(url)

    # Instagram de perfil: yt-dlp [instagram:user] não extrai perfis; usar gallery-dl
    if "instagram.com" in urlparse(url_limpa).netloc.lower():
        gdl_exe = gallery_dl_bin or _resolver_binario("gallery-dl", "gallery-dl.exe")
        username = urlparse(url_limpa).path.strip("/").split("/")[0] or "Perfil_Instagram"
        url_posts = f"https://www.instagram.com/{username}/posts/"
        cmd = [gdl_exe, "--config-ignore", "-j", "--range", "1-30"]
        if cookies_file.strip():
            cmd.extend(["--cookies", cookies_file.strip()])
        elif cookies_browser:
            cmd.extend(["--cookies-from-browser", cookies_browser])
        cmd.append(url_posts)

        proc = subprocess.run(cmd, capture_output=True, text=True, check=False, shell=False, **_WIN_NO_WINDOW)
        stderr_low = (proc.stderr or "").lower()
        if "permission denied" in stderr_low and "cookies" in stderr_low:
            raise BaixadorError(
                "COOKIES_LOCKED",
                "O navegador está aberto e bloqueando o arquivo de cookies.",
                "Feche o Chrome completamente antes de consultar, ou use um arquivo cookies.txt.",
            )
        if "failed to decrypt cookie" in stderr_low or "dpapi" in stderr_low:
            raise BaixadorError(
                "COOKIES_ENCRYPTED",
                "O Windows bloqueou a leitura automática dos cookies deste navegador (criptografia DPAPI).",
                "Use o Firefox logado no Instagram ou exporte um arquivo cookies.txt.",
            )

        try:
            data = json.loads(proc.stdout or "[]")
        except json.JSONDecodeError:
            data = []

        for item in data:
            if isinstance(item, list) and len(item) >= 2 and item[0] == -1:
                err_info = item[1] if isinstance(item[1], dict) else {}
                if err_info.get("error") == "NotFoundError":
                    raise BaixadorError(
                        "AUTH_REQUIRED",
                        f"O Instagram bloqueou a leitura do perfil @{username} sem sessão autenticada.",
                        "Selecione 'Mozilla Firefox' (logado no Instagram), feche o Chrome e tente 'Google Chrome', ou informe um arquivo cookies.txt.",
                    )

        metas = []
        videos_count = 0
        for item in data:
            if not isinstance(item, list) or len(item) < 2:
                continue
            if item[0] == 2 and isinstance(item[1], dict):
                metas.append(item[1])
            elif item[0] == 3 and len(item) >= 3 and isinstance(item[2], dict):
                metas.append(item[2])
                ext = str(item[2].get("extension") or "").lower()
                if ext in {"mp4", "mov", "webm", "m4v"}:
                    videos_count += 1

        if metas:
            meta = metas[0]
            nome = (
                meta.get("fullname")
                or meta.get("username")
                or (meta.get("user") or {}).get("full_name")
                or username
            )
            total_itens = len([i for i in data if isinstance(i, list) and i[0] == 2])
            if total_itens >= 30:
                qtd_label = f"30+ posts ({videos_count} vídeo(s) nos primeiros 30 — o download trará todos)"
            elif total_itens:
                qtd_label = f"{videos_count} vídeo(s) em {total_itens} post(s)"
            else:
                qtd_label = str(videos_count)
            return {
                "plataforma": "Instagram",
                "nome_perfil": sanitizar_nome_windows(str(nome), limite=60),
                "quantidade_videos": qtd_label,
                "url_original": url_limpa,
            }

        raise BaixadorError(
            "AUTH_REQUIRED",
            f"Não foi possível listar as publicações de @{username} sem autenticação válida.",
            "Para perfis do Instagram, use cookies de uma conta logada (Firefox ou arquivo cookies.txt).",
        )

    yt_exe = ytdlp_bin or _resolver_binario("yt-dlp", "yt-dlp.exe")
    cmd = [
        yt_exe, "--ignore-config", "--no-cache-dir",
        "--flat-playlist",
        "--dump-single-json",
        "--no-warnings",
    ]
    if cookies_file.strip():
        cmd.extend(["--cookies", cookies_file.strip()])
    elif cookies_browser:
        cmd.extend(["--cookies-from-browser", cookies_browser])
    cmd.extend(["--", url_limpa])

    proc = subprocess.run(cmd, capture_output=True, text=True, check=False, shell=False, **_WIN_NO_WINDOW)
    if proc.returncode != 0:
        raise _traduzir_erro_ytdlp(proc.stderr)

    info = json.loads(proc.stdout)
    entries = info.get("entries") or []
    nome = (
        info.get("channel")
        or info.get("uploader")
        or info.get("title")
        or "Perfil_Desconhecido"
    )
    return {
        "plataforma": detectar_plataforma(url_limpa),
        "nome_perfil": sanitizar_nome_windows(str(nome), limite=60),
        "quantidade_videos": len(entries),
        "url_original": url_limpa,
    }


def download_profile(
    url: str,
    destino: Path,
    *,
    nome_perfil: str = "",
    qualidade: str = "best",
    limite: int = 0,
    data_inicio: str = "",
    data_fim: str = "",
    cookies_browser: str = "",
    cookies_file: str = "",
    baixar_imagens: bool = True,
    somente_imagens: bool = False,
    destino_exato: bool = False,
    inventario_json: bool = False,
    ytdlp_bin: Optional[str] = None,
    gallery_dl_bin: Optional[str] = None,
    ffmpeg_dir: Optional[Path] = None,
    on_progress: Optional[Callable[[dict], None]] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
) -> dict:
    _validar_url(url)
    url_limpa = _normalizar_url_perfil(url)
    yt_exe = ytdlp_bin or _resolver_binario("yt-dlp", "yt-dlp.exe")
    fonte_plat = detectar_plataforma(url_limpa)

    _proteger_destino(destino)
    if destino_exato:
        pasta_perfil = destino
        pasta_videos = destino
        pasta_posts = destino
        pasta_destaques = destino
        destino.mkdir(parents=True, exist_ok=True)
    else:
        pasta_nome = sanitizar_nome_windows(nome_perfil, limite=60) if nome_perfil.strip() else "%(uploader|perfil)s"
        pasta_perfil = destino / pasta_nome
        pasta_videos = pasta_perfil / "Videos"
        pasta_posts = pasta_perfil / "Imagens - Posts"
        pasta_destaques = pasta_perfil / "Imagens - Destaques"

        if nome_perfil.strip():
            pasta_videos.mkdir(parents=True, exist_ok=True)
            pasta_posts.mkdir(parents=True, exist_ok=True)
            pasta_destaques.mkdir(parents=True, exist_ok=True)
        else:
            destino.mkdir(parents=True, exist_ok=True)

    # Fluxo dedicado para perfis do Instagram (gallery-dl baixa vídeos, imagens e destaques e organiza nas pastas)
    if "instagram.com" in urlparse(url_limpa).netloc.lower():
        username = urlparse(url_limpa).path.strip("/").split("/")[0] or "Perfil_Instagram"
        if not destino_exato and not nome_perfil.strip():
            pasta_perfil = destino / sanitizar_nome_windows(username, limite=60)
            pasta_videos = pasta_perfil / "Videos"
            pasta_posts = pasta_perfil / "Imagens - Posts"
            pasta_destaques = pasta_perfil / "Imagens - Destaques"
            pasta_videos.mkdir(parents=True, exist_ok=True)
            pasta_posts.mkdir(parents=True, exist_ok=True)
            pasta_destaques.mkdir(parents=True, exist_ok=True)

        gdl_exe = gallery_dl_bin or _resolver_binario("gallery-dl", "gallery-dl.exe")
        staging_ig = pasta_perfil / ".staging_ig"
        staging_ig.mkdir(parents=True, exist_ok=True)
        if on_progress:
            on_progress({"percentual": 10, "detalhe": f"Baixando publicações de @{username} (gallery-dl)..."})

        gdl_cmd = [
            gdl_exe, "--config-ignore",
            "-D", str(staging_ig),
            "-f", "{post_id}_{num:>02}_{filename}.{extension}",
        ]
        if limite and limite > 0:
            gdl_cmd.extend(["--range", f"1-{limite}"])

        from datetime import date
        for stamp in (data_inicio,data_fim):
            if stamp.strip():
                date.fromisoformat(stamp.strip())
        filtros_gdl = []
        if somente_imagens:
            filtros_gdl.append("extension not in ('mp4', 'mov', 'webm', 'm4v')")
        if data_inicio.strip():
            filtros_gdl.append(f"date >= datetime.fromisoformat('{data_inicio.strip()}')")
        if data_fim.strip():
            filtros_gdl.append(f"date <= datetime.fromisoformat('{data_fim.strip()}T23:59:59')")
        if filtros_gdl:
            gdl_cmd.extend(["--filter", " and ".join(filtros_gdl)])

        if cookies_file.strip():
            gdl_cmd.extend(["--cookies", cookies_file.strip()])
        elif cookies_browser:
            gdl_cmd.extend(["--cookies-from-browser", cookies_browser])
        gdl_cmd.append(f"https://www.instagram.com/{username}/posts/")

        proc_gdl = subprocess.Popen(
            gdl_cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            shell=False,
            **_WIN_NO_WINDOW,
        )

        baixados = 0
        ordem_video = 0
        ordem_imagem = 0
        itens_inventario: list[dict] = []
        limitacoes: list[str] = []

        def _registrar_arquivo(destino_arq: Path, tipo_pub: str) -> None:
            if not inventario_json:
                return
            w, h = obter_dimensoes_imagem(destino_arq) if destino_arq.suffix.lower() in IMAGE_EXTS else (None, None)
            itens_inventario.append({
                "arquivo": destino_arq.name,
                "caminho": str(destino_arq),
                "fonte": fonte_plat,
                "tipo_publicacao": tipo_pub,
                "largura": w,
                "altura": h,
                "tamanho_bytes": destino_arq.stat().st_size if destino_arq.exists() else 0,
            })

        assert proc_gdl.stdout is not None
        for linha in proc_gdl.stdout:
            if cancel_check and cancel_check():
                proc_gdl.terminate()
                raise BaixadorError(
                    "CANCELLED",
                    "Download do perfil cancelado pelo usuário. Arquivos já baixados foram preservados.",
                    recoverable=True,
                )
            texto = linha.strip()
            if not texto:
                continue
            cand = Path(texto.lstrip("# "))
            if cand.resolve().is_relative_to(staging_ig.resolve()) and cand.is_file() and not cand.is_symlink() and cand.suffix.lower() in IMAGE_EXTS | DIRECT_EXTS:
                if cand.suffix.lower() in DIRECT_EXTS:
                    if somente_imagens:
                        cand.unlink(missing_ok=True)
                        continue
                    baixados += 1
                    ordem_video += 1
                    destino_arq = pasta_videos / f"{ordem_video:03d}_{cand.name}"
                    os.replace(cand, destino_arq)
                    _registrar_arquivo(destino_arq, "video_post")
                else:
                    baixados += 1
                    ordem_imagem += 1
                    prefixo = f"post_{ordem_imagem:03d}" if destino_exato else f"{ordem_imagem:03d}"
                    destino_arq = pasta_posts / f"{prefixo}_{cand.name}"
                    os.replace(cand, destino_arq)
                    _registrar_arquivo(destino_arq, "post")
                if on_progress:
                    on_progress({
                        "percentual": min(85, 10 + (baixados % 70)),
                        "detalhe": f"Salvo ({baixados}): {destino_arq.name}",
                    })

        if proc_gdl.wait():
            raise BaixadorError("GALLERY_FAILED", "Falha ao baixar os posts.")

        # Garantir que qualquer arquivo restante no staging seja separado
        for arq in sorted(staging_ig.rglob("*")):
            if arq.is_file():
                if arq.suffix.lower() in DIRECT_EXTS:
                    if somente_imagens:
                        arq.unlink(missing_ok=True)
                        continue
                    baixados += 1
                    ordem_video += 1
                    dest_v = pasta_videos / f"{ordem_video:03d}_{arq.name}"
                    os.replace(arq, dest_v)
                    _registrar_arquivo(dest_v, "video_post")
                else:
                    baixados += 1
                    ordem_imagem += 1
                    prefixo = f"post_{ordem_imagem:03d}" if destino_exato else f"{ordem_imagem:03d}"
                    dest_i = pasta_posts / f"{prefixo}_{arq.name}"
                    os.replace(arq, dest_i)
                    _registrar_arquivo(dest_i, "post")

        ordem_destaque = 0
        if (baixar_imagens or somente_imagens) and not (cancel_check and cancel_check()):
            if on_progress:
                on_progress({"percentual": 90, "detalhe": f"Baixando destaques de @{username}..."})
            staging_hl = pasta_perfil / ".staging_hl"
            staging_hl.mkdir(parents=True, exist_ok=True)
            hl_cmd = [
                gdl_exe, "--config-ignore",
                "-D", str(staging_hl),
                "-f", "{post_id}_{num:>02}_{filename}.{extension}",
            ]
            if somente_imagens:
                hl_cmd.extend(["--filter", "extension not in ('mp4', 'mov', 'webm', 'm4v')"])
            if cookies_file.strip():
                hl_cmd.extend(["--cookies", cookies_file.strip()])
            elif cookies_browser:
                hl_cmd.extend(["--cookies-from-browser", cookies_browser])
            hl_cmd.append(f"https://www.instagram.com/{username}/highlights/")
            hl_proc = subprocess.run(hl_cmd, capture_output=True, text=True, check=False, shell=False, **_WIN_NO_WINDOW)
            if hl_proc.returncode != 0:
                limitacoes.append("Destaques indisponíveis ou sem permissão nesta sessão.")

            for arq in sorted(staging_hl.rglob("*")):
                if arq.is_file():
                    if somente_imagens and arq.suffix.lower() in DIRECT_EXTS:
                        arq.unlink(missing_ok=True)
                        continue
                    baixados += 1
                    ordem_destaque += 1
                    prefixo = f"destaque_{ordem_destaque:03d}" if destino_exato else f"{ordem_destaque:03d}"
                    dest_hl = pasta_destaques / f"{prefixo}_{arq.name}"
                    os.replace(arq, dest_hl)
                    _registrar_arquivo(dest_hl, "destaque")
            shutil.rmtree(staging_hl, ignore_errors=True)

        shutil.rmtree(staging_ig, ignore_errors=True)

        if baixados == 0 and not cookies_browser and not cookies_file.strip():
            limitacoes.append("Nenhum item baixado sem cookies; o Instagram pode exigir sessão autenticada.")

        if not baixados:
            raise BaixadorError("NO_MEDIA", "Nenhum arquivo de mídia foi produzido.")
        resumo = {
            "total_arquivos": baixados,
            "posts_imagem": ordem_imagem,
            "destaques": ordem_destaque,
            "videos": ordem_video,
            "somente_imagens": somente_imagens,
            "limitacoes": limitacoes,
        }
        resultado = {
            "estado": "concluido",
            "pasta_destino": str(pasta_perfil),
            "baixados": baixados,
            "resumo": resumo,
        }
        if inventario_json:
            inv_path = pasta_perfil / "inventario.json"
            inv_path.write_text(
                json.dumps({"perfil": username, "fonte": fonte_plat, "resumo": resumo, "arquivos": itens_inventario}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            resultado["inventario_caminho"] = str(inv_path)
        return resultado

    fmt = QUALITY_FORMATS.get(qualidade, QUALITY_FORMATS["best"])
    template = str(pasta_videos / "%(playlist_index)03d - %(title).90s [%(id)s].%(ext)s")

    cmd = [
        yt_exe, "--ignore-config", "--no-cache-dir",
        "--yes-playlist",
        "--ignore-errors",
        "--newline",
        "--continue",
        "--merge-output-format", "mp4",
        "-f", fmt,
        "-o", template,
    ]
    if limite and limite > 0:
        cmd.extend(["--playlist-end", str(limite)])
    if data_inicio.strip():
        cmd.extend(["--dateafter", data_inicio.replace("-", "").strip()])
    if data_fim.strip():
        cmd.extend(["--datebefore", data_fim.replace("-", "").strip()])
    if cookies_file.strip():
        cmd.extend(["--cookies", cookies_file.strip()])
    elif cookies_browser:
        cmd.extend(["--cookies-from-browser", cookies_browser])
    if ffmpeg_dir:
        cmd.extend(["--ffmpeg-location", str(ffmpeg_dir)])
    cmd.extend(["--", url_limpa])

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        shell=False,
        **_WIN_NO_WINDOW,
    )

    baixados = 0
    assert proc.stdout is not None
    for linha in proc.stdout:
        if cancel_check and cancel_check():
            proc.terminate()
            raise BaixadorError(
                "CANCELLED",
                "Download do perfil cancelado pelo usuário. Vídeos já concluídos foram preservados.",
                recoverable=True,
            )
        texto = linha.strip()
        if "[download] Destination:" in texto or "[Merger]" in texto:
            if "[download] Destination:" in texto:
                baixados += 1
            if on_progress:
                on_progress({"percentual": 50, "detalhe": texto})
        elif "[download]" in texto and "%" in texto:
            match = re.search(r"(\d+(?:\.\d+)?)%", texto)
            if match and on_progress:
                on_progress({"percentual": float(match.group(1)), "detalhe": texto})

    if proc.wait():
        raise BaixadorError("DOWNLOAD_FAILED", "Não foi possível baixar o perfil.")

    # Imagens de posts e destaques via gallery-dl (se habilitado)
    if baixar_imagens and not (cancel_check and cancel_check()):
        gdl_exe = gallery_dl_bin or _resolver_binario("gallery-dl", "gallery-dl.exe")
        if Path(gdl_exe).exists() or shutil.which("gallery-dl"):
            if on_progress:
                on_progress({"percentual": 90, "detalhe": "Baixando imagens de posts (gallery-dl)..."})
            gdl_cmd = [gdl_exe, "--config-ignore", "--dest", str(pasta_posts)]
            if cookies_file.strip():
                gdl_cmd.extend(["--cookies", cookies_file.strip()])
            elif cookies_browser:
                gdl_cmd.extend(["--cookies-from-browser", cookies_browser])
            gdl_cmd.append(url_limpa)
            subprocess.run(gdl_cmd, capture_output=True, text=True, check=False, shell=False, **_WIN_NO_WINDOW)

            if "instagram.com" in url_limpa.lower():
                if on_progress:
                    on_progress({"percentual": 95, "detalhe": "Baixando destaques do Instagram (gallery-dl)..."})
                hl_url = url_limpa.rstrip("/") + "/highlights/"
                hl_cmd = [gdl_exe, "--config-ignore", "--dest", str(pasta_destaques)]
                if cookies_file.strip():
                    hl_cmd.extend(["--cookies", cookies_file.strip()])
                elif cookies_browser:
                    hl_cmd.extend(["--cookies-from-browser", cookies_browser])
                hl_cmd.append(hl_url)
                subprocess.run(hl_cmd, capture_output=True, text=True, check=False, shell=False, **_WIN_NO_WINDOW)

    return {
        "estado": "concluido",
        "pasta_destino": str(pasta_perfil if nome_perfil.strip() else destino),
        "baixados": baixados,
    }

