"""Teste manual com link real e saída descartável, sem gravar a URL em logs."""

import argparse
import json
from pathlib import Path
import subprocess
import tempfile
import threading

from sample import probe, run, streams


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True)
    parser.add_argument(
        "--aba", choices=("videos", "stories", "posts", "destaques"), default="videos"
    )
    parser.add_argument("--navegador", choices=("firefox", "chrome", "edge"))
    parser.add_argument("--cli", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as dest:
        cmd = [
            str(args.cli.resolve(strict=True)),
            "download-profile",
            "--aba",
            args.aba,
            "--url",
            args.url,
            "--sem-imagens",
            "--limite",
            "1",
            "--qualidade",
            "360p",
            "--destino",
            dest,
        ]
        if args.navegador:
            cmd.extend(["--cookies", args.navegador])
        proc = subprocess.run(cmd, capture_output=True)
        lines = [json.loads(line) for line in proc.stdout.splitlines()]
        if proc.returncode or not lines or not lines[-1]["ok"]:
            raise SystemExit(
                "Falha na transferência. Confira o acesso à fonte e a disponibilidade de vídeo."
            )
        files = list(Path(dest).rglob("*.mp4"))
        if len(files) != 1:
            raise SystemExit("Era esperado exatamente um MP4.")
        stop = threading.Event()
        info = probe(stop, files[0])
        duration = float(info["format"]["duration"])
        if not streams(info, "video") or duration <= 0:
            raise SystemExit("Arquivo sem vídeo ou duração.")
        run(stop, "ffmpeg", "-xerror", "-i", files[0], "-f", "null", "-")
        print(
            json.dumps(
                dict(
                    aba=args.aba,
                    segundos=duration,
                    bytes=files[0].stat().st_size,
                    audio=bool(streams(info, "audio")),
                    decodificado=True,
                )
            )
        )


if __name__ == "__main__":
    main()
