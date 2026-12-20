import unittest
from sample import *
from desktop import settings, DEFAULT
from core import _proteger_destino, BaixadorError


class TestControls(unittest.TestCase):
    def test_mp3_genre_is_text(self):
        from unittest.mock import patch

        with patch("media.secrets.token_hex", return_value="12abc01234"):
            self.assertRegex(neutral()["genre"], r"^[a-f]12abc01234$")

    def test_block(self):
        for url in (
            "not a link",
            "file:///test",
            "https://a:b@exemplo.org",
            "https://youtu.be/abc",
            "https://m.youtube.com/a",
        ):
            with self.assertRaises(Problem):
                validate(url, {"youtube.com": False})
        self.assertEqual(domain("https://www.EXEMPLO.org/"), "exemplo.org")
        self.assertEqual(detectar_plataforma("https://evilyoutube.com/"), "Fonte web")
        for name in ["a/B", "exemplo..org", "-a.com", "localhost"]:
            with self.assertRaises(Problem):
                domain(name)

    def test_settings(self):
        for change in [
            dict(parallel=0),
            dict(parallel=6),
            dict(fmt="mp3", quality="best"),
            dict(dest="relative"),
            dict(dest=str(DAILY / "new")),
        ]:
            with self.assertRaises(Problem):
                settings(dict(DEFAULT, **change))
        with self.assertRaises(BaixadorError):
            _proteger_destino(DAILY / "downloads")
        self.assertEqual(safe("CON"), "_CON")

    def test_missing(self):
        exe = TOOLS["ffprobe"]
        try:
            TOOLS["ffprobe"] = Path("ausente")
            with self.assertRaisesRegex(Problem, "ausente"):
                run(threading.Event(), "ffprobe", "-version")
        finally:
            TOOLS["ffprobe"] = exe

    def test_process_cancel(self):
        stop = threading.Event()
        threading.Timer(0.6, stop.set).start()
        with self.assertRaisesRegex(Problem, "Cancelado"):
            run(
                stop,
                "ffmpeg",
                "-re",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=880",
                "-t",
                "30",
                "-f",
                "null",
                "-",
                timeout=10,
            )


class TestTransfer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        Path('work').mkdir(exist_ok=True)
        cls.temp = tempfile.TemporaryDirectory(dir=Path("work").resolve())
        cls.root = Path(cls.temp.name)
        cls.ctx = sample(cls.root / "http")
        cls.url = cls.ctx.__enter__()
        cls.stop = threading.Event()

    @classmethod
    def tearDownClass(cls):
        cls.ctx.__exit__(None, None, None)
        cls.temp.cleanup()

    def job(self, **args):
        base = dict(
            DEFAULT,
            name="Saída",
            title="Teste",
            author="",
            url=self.url + "/foto.jpg",
            dest=str(self.root / "out"),
            photo=True,
            direct=True,
            fmt="foto",
        )
        return transfer(self.stop, dict(base, **args), lambda *a: None)

    def test_images(self):
        for mode in ["clean", "shuffle", "strip", "keep"]:
            result = self.job(privacy=mode, name=mode)
            with Image.open(result["path"]) as im:
                tags = dict(im.getexif())
                if mode == "clean":
                    self.assertFalse(tags)
                elif mode == "shuffle":
                    self.assertNotEqual(tags[315], "Teste")
                elif mode == "strip":
                    self.assertEqual(tags, {270: "Estudo"})
                else:
                    self.assertEqual(tags[315], "Teste")

    def test_collision(self):
        p = Path(self.job()["path"])
        self.assertNotEqual(self.job()["path"], str(p))
        self.assertIsNone(self.job(collision=2))
        original = p.read_bytes()
        with self.assertRaises(Exception):
            self.job(collision=1, url=self.url + "/perfil.xml")
        self.assertEqual(p.read_bytes(), original)
        random_file = Path(self.job(collision=1, privacy="shuffle")["path"])
        self.assertEqual(p.read_bytes(), original)
        self.assertRegex(random_file.stem, r"^[a-f0-9]{24}$")
        self.assertNotEqual(random_file.read_bytes(), original)

    def test_restricted(self):
        with self.assertRaisesRegex(Problem, "restrito"):
            self.job(url=self.url + "/denied")
        with self.assertRaisesRegex(Problem, "404"):
            self.job(url=self.url + "/missing.jpg")

    def test_permission(self):
        denied = self.root / "denied"
        denied.mkdir()
        account = subprocess.check_output(["whoami"]).decode().strip()
        subprocess.run(
            ["icacls", denied, "/deny", account + ":(WD,AD)"],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        try:
            with self.assertRaises(PermissionError):
                self.job(dest=str(denied))
        finally:
            subprocess.run(
                ["icacls", denied, "/remove:d", account],
                check=True,
                stdout=subprocess.DEVNULL,
            )

    def test_broken(self):
        with self.assertRaises((OSError, Problem)):
            self.job(
                url=self.url + "/break.mp4", name="incompleto", photo=False, fmt="mp4"
            )
        self.assertFalse(list(self.root.rglob("incompleto*")))

    def test_gallery(self):
        p = Path(self.job(gallery=self.url + "/foto.jpg", name="galeria")["path"])
        with Image.open(p) as im:
            self.assertEqual(im.size, (128, 96))

    def test_extractor(self):
        info = json.loads(
            run(self.stop, "yt-dlp", "-J", "--", self.url + "/sample.mp4")
        )
        self.assertEqual(info["extractor"], "generic")
        p = Path(
            self.job(
                url=self.url + "/sample.mp4",
                name="yt",
                direct=False,
                photo=False,
                fmt="mp4",
            )["path"]
        )
        self.assertEqual(streams(probe(self.stop, p), "video")[0]["height"], 540)

    def test_feed(self):
        for tab, n in enumerate([1, 2, 2]):
            result = profile(self.stop, self.url + "/perfil.xml", {}, tab)
            self.assertEqual(len(result["items"]), n)
            self.assertTrue(result["thumb"])
        (self.root / "http" / "empty.xml").write_text("<rss><channel/></rss>")
        self.assertFalse(profile(self.stop, self.url + "/empty.xml", {}, 0)["items"])
        with self.assertRaisesRegex(Problem, "indisponíveis"):
            profile(self.stop, self.url + "/empty.xml", {}, 2)
