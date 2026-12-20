import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "baixador"))
from core import detectar_plataforma, sanitizar_nome_windows, sugerir_nome_arquivo


class TestBaixadorCore(unittest.TestCase):
    def test_detectar_plataformas(self):
        self.assertEqual(detectar_plataforma("https://www.youtube.com/watch?v=abc"), "YouTube")
        self.assertEqual(detectar_plataforma("https://cdn.exemplo.org/video.mp4"), "Link direto de vídeo")
        self.assertEqual(detectar_plataforma("https://www.instagram.com/reel/XYZ/"), "Instagram Reels")
        self.assertEqual(detectar_plataforma("https://www.tiktok.com/@canal/video/123"), "TikTok")
        self.assertEqual(detectar_plataforma("https://vimeo.com/76979871"), "Vimeo")

    def test_sugerir_nome_fallback(self):
        nome, origem = sugerir_nome_arquivo("", "Primeira linha útil da descrição\n#tags", "https://tiktok.com/@a/video/1")
        self.assertEqual(origem, "descricao")
        self.assertEqual(nome, "Primeira linha útil da descrição")

        nome2, origem2 = sugerir_nome_arquivo("", "", "https://cdn.exemplo.org/cena_threejs_luz.mp4")
        self.assertEqual(origem2, "link_direto")
        self.assertEqual(nome2, "cena threejs luz")

    def test_sanitizar_windows(self):
        self.assertEqual(sanitizar_nome_windows('Video: 3D / Luz? <v1>'), "Video 3D Luz v1")


if __name__ == "__main__":
    unittest.main()
