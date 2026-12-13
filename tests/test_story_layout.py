import unittest
from unittest.mock import patch

from PIL import Image

import design
import story_card


class StoryLayoutTest(unittest.TestCase):
    def test_nome_da_plataforma_fica_na_etiqueta_do_cartao_da_foto(self):
        with patch.object(story_card, "_baixar_imagem", return_value=None), \
             patch.object(story_card.ImageDraw.ImageDraw, "text") as escrever:
            story_card.gerar({"fonte": "Mercado Livre", "productName": "Produto",
                              "price": 50}, "https://go.canaltabarato.com.br/x")
        etiqueta = next(call for call in escrever.call_args_list
                        if call.args[1] == "MERCADO LIVRE")
        self.assertEqual(design.BRANCO, etiqueta.kwargs["fill"])
        self.assertLess(etiqueta.args[0][1], 500)

    def test_titulo_longo_nao_encosta_no_preco_nem_no_painel(self):
        titulo = (
            "Kit completo de panelas antiaderentes com tampas de vidro "
            "utensílios para cozinha cabo removível conjunto premium"
        )
        draw = story_card.ImageDraw.Draw(Image.new("RGB", (1080, 1920), "white"))
        layout = story_card._layout(draw, {"price": 1234.56, "priceDiscountRate": 45}, titulo)
        fim_titulo = layout["titulo_topo"] + design.altura_bloco(
            layout["linhas"], layout["titulo_fonte"])
        self.assertGreaterEqual(layout["preco_topo"] - fim_titulo, 28)
        self.assertGreater(layout["painel_topo"], layout["preco_topo"])
        self.assertLessEqual(layout["painel_fim"], story_card.ZONA_FIM)
        self.assertGreaterEqual(layout["foto"][3] - layout["foto"][1], story_card.FOTO_MINIMA)


if __name__ == "__main__":
    unittest.main()
