import tempfile
import unittest
from pathlib import Path

from PIL import Image

import criativos_anuncio as ca

AGORA = 1797681872  # 19/12/2026


def _oferta(i, cat="eletronicos", titulo=None, preco=1000.0):
    return {"id": f"o{i}", "title": titulo or f"Produto Número {i} Modelo X{i}", "price": preco + i,
            "original_price": (preco + i) * 1.5, "image_url": f"https://http2.mlstatic.com/{i}.webp",
            "category": cat, "published_at": AGORA - i * 3600}


class CriativosAnuncioTest(unittest.TestCase):
    def test_gera_feed_story_e_textos_por_tema_com_preco_e_data(self):
        ofertas = [_oferta(i) for i in range(6)] + [_oferta(10 + i, "casa") for i in range(5)]
        foto = Image.new("RGB", (400, 400), "white")
        with tempfile.TemporaryDirectory() as pasta:
            pastas = ca.gerar(ofertas, pasta, baixar=lambda url: foto, agora=AGORA)
            self.assertEqual(["geral", "eletronicos", "casa", "carrossel"], [p.name for p in pastas])
            geral = Path(pasta) / "2026-12-19" / "geral"
            with Image.open(geral / "feed-1080x1080.jpg") as feed, \
                    Image.open(geral / "story-1080x1920.jpg") as story:
                self.assertEqual((1080, 1080), feed.size)
                self.assertEqual((1080, 1920), story.size)
            texto = (geral / "textos.txt").read_text(encoding="utf-8")
        self.assertIn("/entrar?v=b&utm_source=meta", texto)
        self.assertIn("/entrar?v=c&utm_source=meta", texto)
        self.assertIn("Olha os preços que saíram no canal esta semana", texto)
        self.assertIn("R$ 1.014,00", texto)  # a mais cara vem primeiro
        self.assertNotIn("R$ 1.000,00", texto)  # as mais baratas ficam de fora
        self.assertIn("Contém links de afiliado", texto)
        self.assertIn("Preço e estoque mudam rápido", texto)
        self.assertIn("18/12", texto)

    def test_sem_foto_ou_com_poucas_ofertas_o_tema_fica_de_fora(self):
        ofertas = [_oferta(i) for i in range(5)]
        with tempfile.TemporaryDirectory() as pasta:
            self.assertEqual([], ca.gerar(ofertas, pasta, baixar=lambda url: None, agora=AGORA))
            self.assertEqual([], ca.gerar(ofertas[:2], pasta, baixar=lambda url: Image.new("RGB", (9, 9)),
                                          agora=AGORA))

    def test_nao_repete_produto_e_nome_curto_nao_corta_palavra(self):
        repetidas = [_oferta(1, titulo="Smartphone Samsung Galaxy A17 8gb 256gb Preto"), _oferta(2, titulo="Smartphone Samsung Galaxy A17 8gb 256gb Azul"),
                     _oferta(3, titulo="Smart TV 50 4K")]
        self.assertEqual(["o3", "o2"], [o["id"] for o in ca.escolher(repetidas, 5)])
        curto = ca.nome_curto("SMARTPHONE SAMSUNG GALAXY A17 8GB 256GB 50MP 6.7 PRETO", 4, 32)
        self.assertEqual("Smartphone samsung galaxy A17", curto)
        self.assertEqual("Patinete Elétrico", ca.nome_curto("Patinete Elétrico, 8,5 Polegadas"))
        self.assertEqual("Apple iPhone 16 256 GB", ca.nome_curto("Apple iPhone 16 (256 GB) – Preto"))
        self.assertEqual("Celular Samsung Galaxy S26 Ultra 5G",
                         ca.nome_curto("Celular Samsung Galaxy S26 Ultra 5G, 512GB, 12GB RAM", 6, 40))
        self.assertEqual("18/12", ca.dia(1797616988))
        self.assertEqual("18/12", ca.dia(1797616988000))

    def test_carrossel_um_cartao_por_produto_caro_mais_o_das_redes(self):
        ofertas = [_oferta(i) for i in range(7)]
        foto = Image.new("RGB", (400, 400), "white")
        with tempfile.TemporaryDirectory() as pasta:
            pastas = ca.gerar(ofertas, pasta, baixar=lambda url: foto, agora=AGORA)
            carrossel = Path(pasta) / "2026-12-19" / "carrossel"
            self.assertIn(carrossel, pastas)
            nomes = sorted(p.name for p in carrossel.iterdir())
            self.assertEqual(["cartao-1.jpg", "cartao-2.jpg", "cartao-3.jpg", "cartao-4.jpg",
                              "cartao-5.jpg", "cartao-redes.jpg", "textos.txt"], nomes)
            with Image.open(carrossel / "cartao-1.jpg") as cartao:
                self.assertEqual((1080, 1080), cartao.size)
            texto = (carrossel / "textos.txt").read_text(encoding="utf-8")
        # O mais caro primeiro, link direto pelo /go do site, e o cartão final nas redes.
        self.assertIn("Link: https://canaltabarato.com.br/go/o6", texto.split("== Cartão 2")[0])
        self.assertIn("Link: https://canaltabarato.com.br/comecar", texto)
        self.assertIn("Contém links de afiliado", texto)
        self.assertIn("confira o preço atual na loja", texto)
        self.assertNotIn("mais caros", texto.lower())
        self.assertEqual("https://canaltabarato.com.br/go/amazon_B0%2F1", ca.link_loja({"id": "amazon_B0/1"}))

    def test_categorias_no_texto_do_carrossel(self):
        ofertas = [{"title": "Celular Samsung Galaxy S26 Ultra 5G"}, {"title": "Samsung Vision AI TV 55\" OLED"},
                   {"title": "Apple iPhone 16 (256 GB)"}, {"title": "Ar Condicionado Inverter Midea 24000 BTU"}]
        self.assertEqual("celular, TV e ar-condicionado", ca.categorias_texto(ofertas))
        self.assertEqual("celular", ca.categorias_texto(ofertas[:1]))
        self.assertEqual("", ca.categorias_texto([{"title": "Kit de panelas"}]))
        texto = ca.textos_carrossel([dict(_oferta(1), title="Apple iPhone 16 (256 GB)")])
        self.assertIn("Ofertas em celular que saíram no canal esta semana", texto)

    def test_carrossel_sem_fotos_suficientes_fica_de_fora(self):
        with tempfile.TemporaryDirectory() as pasta:
            self.assertIsNone(ca.gerar_carrossel([_oferta(i) for i in range(5)], pasta,
                                                 lambda url: None, "2026-12-19"))


if __name__ == "__main__":
    unittest.main()
