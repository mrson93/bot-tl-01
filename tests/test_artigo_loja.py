import unittest

import desempenho
import main
import telegram_poster


class ArtigoDaLojaTest(unittest.TestCase):
    def test_artigo_certo_para_cada_loja(self):
        for loja, esperado in (("Mercado Livre", "no Mercado Livre"), ("AliExpress", "no AliExpress"),
                               ("Shopee", "na Shopee"), ("Amazon", "na Amazon")):
            self.assertEqual(esperado, desempenho.com_artigo("n", loja))
            texto = main.texto_post_do_dia({"fonte": loja, "productName": "Lixeira", "price": 59.99,
                                            "priceDiscountRate": 77})
            self.assertTrue(texto.endswith(f"77% off {esperado}"), texto)

    def test_selo_black_friday(self):
        self.assertEqual("🖤 Oferta Black Friday do Mercado Livre", telegram_poster.linha_black_friday(
            {"fonte": "Mercado Livre", "blackFriday": True}))


if __name__ == "__main__":
    unittest.main()
