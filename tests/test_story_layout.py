import unittest
from unittest.mock import patch

from PIL import ImageChops

import amazon
import design
import mercadolivre
import shopee
import story_card
import top5

LINK = "https://go.canaltabarato.com.br/x"
FOTO_MINIMA = 420
LONGO = ("Kit completo de panelas antiaderentes com tampas de vidro "
         "utensílios para cozinha cabo removível conjunto premium")


def escritos(gerar):
    """[(texto, linha de base, cor)] de cada frase da arte."""
    with patch.object(story_card, "_baixar_imagem", return_value=None), \
         patch.object(design, "escrever_junto", wraps=design.escrever_junto) as escrever:
        gerar()
    return [(c.args[3], c.args[2], c.args[5]) for c in escrever.call_args_list]


class StoryLayoutTest(unittest.TestCase):
    def test_lojas_com_logo_mostram_o_logo_no_lugar_do_nome(self):
        for nome in (mercadolivre.NOME, shopee.NOME):
            with self.subTest(loja=nome):
                logo = design.logo_loja(nome)
                self.assertIsNotNone(logo)
                self.assertLessEqual(logo.width, 212)
                self.assertLessEqual(logo.height, 72)
                self.assertEqual((255, 255, 255), logo.getpixel((0, 0)))
                canvas, draw = story_card.tela()
                with patch.object(design, "escrever_junto") as escrever:
                    story_card._loja(canvas, draw, 310, nome, None)
                escrever.assert_not_called()
                x = (1080 - logo.width) // 2
                area = canvas.crop((x, 295 - logo.height // 2, x + logo.width,
                                    295 - logo.height // 2 + logo.height))
                self.assertIsNone(ImageChops.difference(area, logo).getbbox())
        # Regra dos Associados: o logo padrão da Amazon não pode ser usado.
        self.assertIsNone(design.logo_loja(amazon.NOME))
        self.assertIsNone(design.logo_loja("AliExpress"))
        self.assertIsNone(design.logo_loja(""))

    def test_loja_sem_logo_fica_em_cinza_acima_do_nome(self):
        oferta = {"fonte": "AliExpress", "productName": "Produto", "price": 50}
        frases = escritos(lambda: story_card.gerar(oferta, LINK))
        alturas = {texto: y for texto, y, _ in frases}
        self.assertLess(alturas["AliExpress"], alturas["Produto"])
        self.assertLess(alturas["Produto"], alturas["R$ 50,00"])
        self.assertIn(("AliExpress", alturas["AliExpress"], design.CINZA_TEXTO), frases)

    def test_titulo_longo_nao_encosta_no_preco_e_sobra_espaco_para_a_foto(self):
        for extra in ({}, {"_media_30d": 1999.0}):
            oferta = {"productName": LONGO, "price": 1234.56, "priceDiscountRate": 45, **extra}
            pos = story_card.layout(oferta)
            self.assertLessEqual(len(pos["linhas"]), 2)
            self.assertEqual(design.nome_produto(oferta), " ".join(pos["linhas"]))
            ultima = pos["titulo"] + pos["passo"] * (len(pos["linhas"]) - 1)
            # 112 px de letra sobem perto de 82 acima da linha de base.
            self.assertGreaterEqual(pos["preco"] - 82 - ultima, 28)
            self.assertGreaterEqual(story_card.ZONA_FIM - 200 - pos["foto"], FOTO_MINIMA)

    def test_comparacao_diz_de_onde_vem_o_preco_anterior(self):
        base = {"productName": "Produto", "price": 60, "fonte": "Shopee"}
        loja = escritos(lambda: top5.cartao(1, {**base, "priceDiscountRate": 40}, None))
        media = escritos(lambda: top5.cartao(1, {**base, "_media_30d": 100}, None))
        self.assertIn("R$ 100,00", [t for t, _, _ in loja])
        self.assertNotIn("média de 30 dias: ", [t for t, _, _ in loja])
        self.assertIn("média de 30 dias: ", [t for t, _, _ in media])

    def test_aviso_de_publicidade_em_todas_as_telas(self):
        oferta = {"productName": "Produto", "price": 60, "fonte": "Shopee"}
        foto = design.Image.new("RGB", (100, 100), "white")
        for gerar in (lambda: story_card.gerar(oferta, LINK), lambda: top5.cartao(2, oferta, None),
                      lambda: top5.capa("TOP 5 DO DIA", [oferta] * 5, [foto] * 5),
                      top5.fechamento):
            self.assertIn("#ad", " ".join(t for t, _, _ in escritos(gerar)))


if __name__ == "__main__":
    unittest.main()
