"""CLI oficial do CapturaURL para uso em terminal e por agentes de IA.

Todas as respostas e eventos de progresso são emitidos em JSON-line (UTF-8),
facilitando a leitura estruturada por scripts e IAs.
"""

from __future__ import annotations

import argparse
import os
import json
import sys
from dataclasses import asdict
from pathlib import Path

from core import (
    QUALITY_FORMATS,
    BaixadorError,
    download_profile,
    download_url,
    inspect_profile,
    inspect_url,
)

from updates import VERSION
import threading
from media import (
    engines,
    inspect_media,
    transfer,
    site_defaults,
    Problem,
    profile,
    safe,
    destination,
)
from datetime import date
from urllib.parse import urlsplit

BASE = Path(__file__).resolve().parents[1]
INSTALLED = os.environ.get("CAPTURAURL_INSTALLED")
OUTPUT = Path.home() / "Downloads" / "CapturaURL" if INSTALLED else BASE / "downloads"
DEFAULT_VIDEOS_DIR = str(OUTPUT / "videos_soltos")
DEFAULT_PROFILES_DIR = str(OUTPUT / "perfis")


def _emit(payload: dict) -> None:
    print(json.dumps(payload, ensure_ascii=False), flush=True)


TABS = ("videos", "posts", "destaques", "stories")


def saved_sites():
    data = Path(os.environ["LOCALAPPDATA"]) / "CapturaURL" if INSTALLED else BASE
    state = data / "dados" / "estado.json"
    cfg = json.loads(state.read_text("utf8")).get("cfg", {}) if state.exists() else {}
    return site_defaults(cfg.get("sites", {}))


def collection_command(args, stop):
    sites = saved_sites()
    tab = TABS.index(args.aba)
    if args.cookies and args.cookies_file:
        raise Problem("Escolha apenas uma forma de acesso.")
    limit = getattr(args, "limite", 0)
    if limit < 0:
        raise Problem("O limite não pode ser negativo.")
    if getattr(args, "data_inicio", "") or getattr(args, "data_fim", ""):
        limit = 0
    data = profile(stop, args.url, sites, tab, args.cookies, args.cookies_file, limit)
    items = data["items"]
    author = safe(data["author"])[:60]
    if args.comando == "inspect-profile":
        info = dict(
            plataforma=data["source"],
            nome_perfil=author,
            quantidade_videos=sum(not i["photo"] for i in items),
            quantidade_itens=len(items),
            aviso=data["notice"],
            aba=args.aba,
            url_original=args.url.split("?")[0].split("#")[0],
        )
        _emit(dict(ok=True, tipo="inspect_profile", dados=info))
        return 0
    if args.sem_imagens and args.somente_imagens:
        raise Problem("Revise o limite e os filtros de mídia.")
    start = date.fromisoformat(args.data_inicio).isoformat() if args.data_inicio else ""
    end = date.fromisoformat(args.data_fim).isoformat() if args.data_fim else ""
    if start and end and end < start:
        raise Problem("A data final deve ser igual ou posterior à inicial.")
    selected = [
        i
        for i in items
        if not (args.sem_imagens and i["photo"])
        and not (args.somente_imagens and not i["photo"])
        and (not start or i["date"] >= start)
        and (not end or i["date"] and i["date"] <= end)
    ][: args.limite or None]
    if not selected:
        raise Problem(
            data["notice"] or "Nenhum item disponível para os filtros selecionados."
        )
    exact = bool(args.destino_exato.strip())
    root = destination(args.destino_exato if exact else args.destino)
    author = safe(args.nome_perfil.strip() or author)[:60]
    folder = root if exact else root / author
    results, failures = [], 0
    for n, item in enumerate(selected, 1):
        job = dict(
            item,
            sites=sites,
            author=author,
            name=f"{n:03}_{item['title']}",
            fmt="foto" if item["photo"] else "mp4",
            quality=args.qualidade,
            dest=str(root),
            exact=exact,
            organize=True,
            collision=0,
            privacy="clean",
        )
        try:
            result = transfer(
                stop,
                job,
                lambda pct, msg: _emit(
                    dict(ok=True, tipo="progresso", item=n, percentual=pct, detalhe=msg)
                ),
            )
            results.append(dict(result, foto=item["photo"]))
        except (Problem, OSError) as exc:
            failures += 1
            _emit(
                dict(
                    ok=False,
                    tipo="falha_item",
                    item=n,
                    mensagem=str(exc)
                    if isinstance(exc, Problem)
                    else "Falha de conexão ou gravação.",
                )
            )
    summary = dict(
        estado="parcial" if failures else "concluido",
        pasta_destino=str(folder),
        baixados=len(results),
        falhas=failures,
        resumo=dict(
            total_arquivos=len(results),
            videos=sum(not x["foto"] for x in results),
            limitacoes=[data["notice"]] if data["notice"] else [],
        ),
    )
    if args.inventario_json and results:
        inventory = folder / "inventario.json"
        with inventory.open("x", encoding="utf8") as out:
            json.dump(
                dict(
                    perfil=author,
                    fonte=data["source"],
                    arquivos=results,
                    resumo=summary["resumo"],
                ),
                out,
                ensure_ascii=False,
                indent=2,
            )
        summary["inventario_caminho"] = str(inventory)
    _emit(dict(ok=not failures, tipo="resultado_perfil", dados=summary))
    return 2 if failures else 0


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    try:
        from importlib.metadata import distribution

        tools = str(distribution("ffmpeg-binaries").locate_file("ffmpeg/binaries/bin"))
        os.environ["PATH"] = tools + os.pathsep + os.environ.get("PATH", "")
    except ModuleNotFoundError:
        pass

    class Parser(argparse.ArgumentParser):
        def error(self, message):
            _emit(
                {
                    "ok": False,
                    "erro": {
                        "codigo": "INVALID_ARGUMENTS",
                        "mensagem": "Consulte capturaurl schema.",
                    },
                }
            )
            self.exit(2)

    parser = Parser(
        prog="capturaurl-cli",
        description="Baixador de vídeos e perfis CapturaURL (saída JSON-line para terminal e IA)",
    )
    sub = parser.add_subparsers(dest="comando", required=True)

    # 1. inspect
    p_inspect = sub.add_parser(
        "inspect", help="Consulta metadados de um vídeo sem baixar"
    )
    p_inspect.add_argument("--url", required=True, help="URL pública do vídeo")

    # 2. download
    p_download = sub.add_parser(
        "download", help="Baixa um vídeo individual e valida com ffprobe"
    )
    p_download.add_argument("--url", required=True, help="URL pública do vídeo")
    p_download.add_argument(
        "--destino", default=DEFAULT_VIDEOS_DIR, help="Pasta base de destino"
    )
    p_download.add_argument(
        "--nome", required=True, help="Nome do arquivo final (sem precisar de extensão)"
    )
    p_download.add_argument(
        "--qualidade",
        default="best",
        choices=list(QUALITY_FORMATS.keys()),
        help="Qualidade do vídeo",
    )
    p_download.add_argument(
        "--canal", default="", help="Subpasta do dono do canal (opcional)"
    )
    p_download.add_argument(
        "--ffmpeg-dir", default=None, help="Pasta com ffmpeg/ffprobe (opcional)"
    )

    # 3. inspect-profile
    p_insp_prof = sub.add_parser(
        "inspect-profile", help="Consulta nome e quantidade de itens de um perfil/canal"
    )
    p_insp_prof.add_argument("--url", required=True, help="URL do perfil ou canal")
    p_insp_prof.add_argument(
        "--cookies",
        default="",
        choices=["", "firefox", "chrome", "edge"],
        help="Navegador para ler cookies",
    )
    p_insp_prof.add_argument(
        "--cookies-file", default="", help="Caminho para arquivo cookies.txt"
    )

    # 4. download-profile
    p_dl_prof = sub.add_parser(
        "download-profile", help="Baixa vídeos, imagens e destaques de um perfil"
    )
    p_dl_prof.add_argument("--url", required=True, help="URL do perfil ou canal")
    p_dl_prof.add_argument(
        "--destino", default=DEFAULT_PROFILES_DIR, help="Pasta base de perfis"
    )
    p_dl_prof.add_argument(
        "--destino-exato",
        default="",
        help="Grava diretamente nesta pasta exata sem criar subpastas",
    )
    p_dl_prof.add_argument(
        "--nome-perfil", default="", help="Nome da pasta do perfil (opcional)"
    )
    p_dl_prof.add_argument(
        "--qualidade",
        default="best",
        choices=list(QUALITY_FORMATS.keys()),
        help="Qualidade dos vídeos",
    )
    p_dl_prof.add_argument(
        "--limite", type=int, default=0, help="Limite de itens (0 = todos)"
    )
    p_dl_prof.add_argument("--data-inicio", default="", help="Data inicial AAAA-MM-DD")
    p_dl_prof.add_argument("--data-fim", default="", help="Data final AAAA-MM-DD")
    p_dl_prof.add_argument(
        "--cookies",
        default="",
        choices=["", "firefox", "chrome", "edge"],
        help="Navegador para ler cookies",
    )
    p_dl_prof.add_argument(
        "--cookies-file", default="", help="Caminho para arquivo cookies.txt"
    )
    p_dl_prof.add_argument(
        "--sem-imagens",
        action="store_true",
        help="Não baixar imagens/destaques via gallery-dl",
    )
    p_dl_prof.add_argument(
        "--somente-imagens",
        action="store_true",
        help="Baixar apenas fotos de posts, carrosséis e destaques (pula vídeos)",
    )
    p_dl_prof.add_argument(
        "--inventario-json",
        action="store_true",
        help="Gera inventario.json com largura, altura, fonte e resumo",
    )

    for command in (p_insp_prof, p_dl_prof):
        command.add_argument("--aba", choices=TABS, help="Usar o mesmo motor da janela")

    # 5. schema (descoberta automática por agentes de IA)
    sub.add_parser(
        "schema", help="Exibe em JSON todos os comandos, parâmetros e pastas padrão"
    )

    sub.add_parser("doctor", help="Verificar motores e versão")
    fetch = sub.add_parser("fetch", help="Salvar mídia com formato e privacidade")
    fetch.add_argument("--url", required=True)
    fetch.add_argument("--destino", default=DEFAULT_VIDEOS_DIR)
    fetch.add_argument("--nome")
    fetch.add_argument("--formato", choices=["mp4", "mp3", "m4a"], default="mp4")
    fetch.add_argument("--qualidade")
    fetch.add_argument(
        "--privacidade", choices=["clean", "strip", "shuffle", "keep"], default="clean"
    )
    args = parser.parse_args(argv)

    try:
        stop = threading.Event()
        if args.comando == "doctor":
            values = engines(stop)
            ok = not any(x.startswith("Indisponível") for x in values.values())
            _emit(dict(ok=ok, version=VERSION, motores=values))
            return 0 if ok else 2
        if args.comando == "fetch":
            sites = saved_sites()
            video = args.formato == "mp4"
            quality = args.qualidade or ("best" if video else "192")
            if quality not in (QUALITY_FORMATS if video else ("128", "192", "320")):
                raise Problem("Qualidade incompatível.")
            m = inspect_media(stop, args.url, sites)
            j = dict(
                m,
                sites=sites,
                name=args.nome or m["title"],
                fmt=args.formato,
                quality=quality,
                dest=args.destino,
                privacy=args.privacidade,
                collision=0,
                organize=False,
            )
            result = transfer(
                stop,
                j,
                lambda pct, text: _emit(
                    dict(ok=True, tipo="progresso", percentual=pct, detalhe=text)
                ),
            )
            _emit(dict(ok=True, tipo="resultado", dados=result))
            return 0
        if args.comando == "schema":
            _emit(
                {
                    "ok": True,
                    "app": "CapturaURL",
                    "version": VERSION,
                    "encoding": "UTF-8",
                    "output": "JSON Lines",
                    "exit_codes": {"0": "ok", "2": "erro"},
                    "cli": str(
                        BASE / "bin" / "capturaurl.exe"
                        if INSTALLED
                        else BASE / "capturaurl-cli.cmd"
                    ),
                    "pastas_padrao": {
                        "videos_soltos": DEFAULT_VIDEOS_DIR,
                        "perfis": DEFAULT_PROFILES_DIR,
                    },
                    "qualidades": list(QUALITY_FORMATS.keys()),
                    "comandos": {
                        "doctor": {"args": []},
                        "fetch": {
                            "args": [
                                "--url",
                                "--destino",
                                "--nome",
                                "--formato",
                                "--qualidade",
                                "--privacidade",
                            ],
                            "required": ["--url"],
                            "formatos": ["mp4", "mp3", "m4a"],
                            "audio": ["128", "192", "320"],
                            "privacidade": ["clean", "strip", "shuffle", "keep"],
                        },
                        "inspect": {"args": ["--url"]},
                        "download": {
                            "args": [
                                "--url",
                                "--nome",
                                "--destino",
                                "--qualidade",
                                "--canal",
                            ]
                        },
                        "inspect-profile": {
                            "args": ["--url", "--aba", "--cookies", "--cookies-file"],
                            "abas": TABS,
                        },
                        "download-profile": {
                            "abas": TABS,
                            "args": [
                                "--aba",
                                "--url",
                                "--destino",
                                "--destino-exato",
                                "--nome-perfil",
                                "--qualidade",
                                "--limite",
                                "--data-inicio",
                                "--data-fim",
                                "--cookies",
                                "--cookies-file",
                                "--sem-imagens",
                                "--somente-imagens",
                                "--inventario-json",
                            ],
                        },
                    },
                }
            )
            return 0

        if args.comando == "inspect":
            meta = inspect_url(args.url)
            _emit({"ok": True, "tipo": "inspect", "dados": asdict(meta)})
            return 0

        if args.comando == "download":
            result = download_url(
                args.url,
                Path(args.destino),
                args.nome,
                qualidade=args.qualidade,
                canal=args.canal,
                ffmpeg_dir=Path(args.ffmpeg_dir) if args.ffmpeg_dir else None,
                on_progress=lambda evt: _emit({"ok": True, "tipo": "progresso", **evt}),
            )
            _emit({"ok": True, "tipo": "resultado", "dados": asdict(result)})
            return 0

        if args.comando in ("inspect-profile", "download-profile"):
            parsed = urlsplit(args.url)
            if not args.aba and parsed.hostname in (
                "instagram.com",
                "www.instagram.com",
                "m.instagram.com",
            ):
                args.aba = (
                    "destaques"
                    if parsed.path.startswith("/stories/highlights/")
                    else "stories"
                    if parsed.path.startswith("/stories/")
                    else "videos"
                    if getattr(args, "sem_imagens", False)
                    else "posts"
                )
            if args.aba:
                return collection_command(args, stop)

        if args.comando == "inspect-profile":
            info = inspect_profile(
                args.url,
                cookies_browser=args.cookies,
                cookies_file=args.cookies_file,
            )
            _emit({"ok": True, "tipo": "inspect_profile", "dados": info})
            return 0

        if args.comando == "download-profile":
            destino_final = (
                Path(args.destino_exato)
                if args.destino_exato.strip()
                else Path(args.destino)
            )
            res = download_profile(
                args.url,
                destino_final,
                nome_perfil=args.nome_perfil,
                qualidade=args.qualidade,
                limite=args.limite,
                data_inicio=args.data_inicio,
                data_fim=args.data_fim,
                cookies_browser=args.cookies,
                cookies_file=args.cookies_file,
                baixar_imagens=not args.sem_imagens,
                somente_imagens=args.somente_imagens,
                destino_exato=bool(args.destino_exato.strip()),
                inventario_json=args.inventario_json,
                on_progress=lambda evt: _emit({"ok": True, "tipo": "progresso", **evt}),
            )
            _emit({"ok": True, "tipo": "resultado_perfil", "dados": res})
            return 0
    except BaixadorError as err:
        _emit(
            {
                "ok": False,
                "erro": {
                    "codigo": err.code,
                    "mensagem": err.message,
                    "orientacao": err.hint,
                    "recuperavel": err.recoverable,
                },
            }
        )
        return 2

    except (OSError, ValueError, Problem) as exc:
        _emit(
            {
                "ok": False,
                "erro": {
                    "codigo": type(exc).__name__,
                    "mensagem": str(exc)
                    if isinstance(exc, Problem)
                    else "Confira a fonte, os parâmetros e o destino.",
                },
            }
        )
        return 2
    return 1


if __name__ == "__main__":
    sys.exit(main())
