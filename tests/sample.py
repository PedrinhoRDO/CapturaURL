import sys, threading, tempfile, functools, contextlib, time
from pathlib import Path
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "baixador"))
from media import *


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def copyfile(self, *args):
        try:
            super().copyfile(*args)
        except ConnectionError:
            pass

    def do_GET(self):
        if self.path == "/denied":
            return self.send_error(403)
        if self.path in ("/slow.mp4", "/break.mp4"):
            data = (Path(self.directory) / "sample.mp4").read_bytes()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            for i in range(0, len(data), 8192):
                try:
                    self.wfile.write(data[i : i + 8192])
                except OSError:
                    return
                if self.path == "/break.mp4":
                    return
                if "requests" in self.headers.get("User-Agent", ""):
                    time.sleep(0.09)
            return
        super().do_GET()


@contextlib.contextmanager
def sample(folder):
    stop = threading.Event()
    folder.mkdir(exist_ok=True, parents=True)
    run(
        stop,
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "testsrc2=size=960x540:rate=24",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=650",
        "-t",
        "4",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-c:a",
        "aac",
        "-metadata",
        "title=Luz e cor",
        "-metadata",
        "artist=Laboratório",
        "-metadata",
        "comment=https://example.org/?utm_source=test",
        "-metadata:s:v",
        "handler_name=Privado",
        "-movflags",
        "+faststart",
        folder / "sample.mp4",
    )
    im = Image.new("RGB", (128, 96), "teal")
    ex = Image.Exif()
    ex[270] = "Estudo"
    ex[315] = "Teste"
    im.save(folder / "foto.jpg", exif=ex)
    (folder / "perfil.xml").write_text(
        "<rss><channel><title>Laboratório</title><image><url>/foto.jpg</url></image>"
        + "".join(
            f'<item><title>{name}</title><pubDate>Sat, {d} Dec 2026 12:00:00 GMT</pubDate><category>{group}</category><enclosure url="/{file}" type="{kind}"/></item>'
            for name, d, group, file, kind in [
                ("Cor", 19, "", "sample.mp4", "video/mp4"),
                ("Quadro", 18, "", "foto.jpg", "image/jpeg"),
                ("Azul", 17, "Arte", "foto.jpg", "image/jpeg"),
                ("Som", 16, "Som", "sample.mp4", "video/mp4"),
            ]
        )
        + "</channel></rss>",
        encoding="utf8",
    )
    server = ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(Handler, directory=str(folder))
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield "http://127.0.0.1:" + str(server.server_port)
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    with sample(Path("work/http").resolve()) as url:
        stop = threading.Event()
        m = inspect_media(stop, url + "/sample.mp4", {})
        print({k: v for k, v in m.items() if k != "thumb"}, len(m["thumb"]))
        for f in ("mp4", "mp3", "m4a"):
            for mode in ("clean", "strip", "shuffle", "keep"):
                try:
                    j = dict(
                        m,
                        dest=str(Path("work/check").resolve()),
                        name=f + mode,
                        fmt=f,
                        quality="360p" if f == "mp4" else "192",
                        privacy=mode,
                        sites={},
                        collision=1,
                        organize=False,
                    )
                    print(f, mode, transfer(stop, j, lambda *_: None))
                except Exception as e:
                    print(f, mode, repr(e))
