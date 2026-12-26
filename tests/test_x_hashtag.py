import unittest
from unittest.mock import patch

import buffer_x


class HashtagXTest(unittest.TestCase):
    def test_hashtag_no_fim_e_texto_dentro_de_280(self):
        self.assertEqual("oferta\n\n#SDV #ofertas", buffer_x._com_hashtag("oferta\n"))
        self.assertEqual("já tem\n\n#SDV #ofertas", buffer_x._com_hashtag("já tem\n\n#SDV #ofertas"))
        oferta = {"oferta_id": "o1", "productName": "Produto com nome enorme " * 20, "price": 99.9,
                  "priceDiscountRate": 40, "fonte": "Amazon"}
        with patch.object(buffer_x, "esta_configurada", return_value=True), \
             patch.object(buffer_x, "_chave", return_value="k"), patch.object(buffer_x, "_canal", return_value="c"), \
             patch.object(buffer_x.feed_card, "gerar", return_value=None), \
             patch.object(buffer_x.buffer_api, "publicar_confirmado", side_effect=lambda oid, nome, criar, **k: criar()), \
             patch.object(buffer_x.buffer_api, "publicar_no_canal") as no_canal:
            buffer_x.postar(oferta, "https://go.canaltabarato.com.br/abcdefgh")
            buffer_x.postar_post_do_dia("🏆 OFERTA DO DIA\nX", "https://t.me/CanalTaBarato", "o1")
        self.assertEqual(2, no_canal.call_count)
        for chamada in no_canal.call_args_list:
            texto = chamada.args[0]
            self.assertLessEqual(buffer_x._comprimento_x(texto), 280)
        self.assertTrue(no_canal.call_args_list[0].args[0].endswith("\n\n#SDV #ofertas #ad"))
        self.assertTrue(no_canal.call_args_list[1].args[0].endswith("\n\n#SDV #ofertas"))

    def test_vazio_desliga(self):
        with patch.object(buffer_x, "_SUFIXO", ""):
            self.assertEqual("oferta", buffer_x._com_hashtag("oferta"))
        with patch.object(buffer_x, "HASHTAG", ""):
            self.assertEqual("oferta\n\n#ad", buffer_x._da_oferta("oferta"))


if __name__ == "__main__":
    unittest.main()
