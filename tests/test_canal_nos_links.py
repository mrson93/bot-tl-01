import unittest
from unittest.mock import patch

import main
import monitor_precos
import site_publisher


class CanalNosLinksTest(unittest.TestCase):
    def test_atalho_da_loja_leva_o_canal(self):
        with patch.object(site_publisher.config, "SITE_API_URL", "https://canaltabarato.com.br/api/publish"):
            self.assertEqual("https://canaltabarato.com.br/loja/amazon-prime?c=bsky",
                             site_publisher.link_publico_loja("amazon-prime", "Bluesky"))
            self.assertEqual("https://canaltabarato.com.br/loja/cartao-amazon?c=telegram",
                             site_publisher.link_publico_loja("cartao-amazon", "Telegram"))
            self.assertEqual("https://canaltabarato.com.br/loja/amazon",
                             site_publisher.link_publico_loja("amazon"))
            self.assertEqual("https://canaltabarato.com.br/loja/amazon",
                             site_publisher.link_publico_loja("amazon", "Canal Desconhecido"))

    def test_cupom_do_radar_nas_redes_leva_o_canal(self):
        url = "https://canaltabarato.com.br/cupom/radar_shopee_BLACK20"
        self.assertEqual(url + "?c=bsky", main._LinkPronto.gerar_link(url, "bsky"))
        self.assertEqual(url + "?c=x", main._LinkPronto.gerar_link(url, "x"))
        self.assertEqual(url + "?c=facebook", main._LinkPronto.gerar_link(url, "facebook"))
        self.assertEqual(url, main._LinkPronto.gerar_link(url, None))

    def test_bot_de_alertas_usa_tag_e_etiqueta_proprias_sem_perder_o_afiliado(self):
        with patch.object(monitor_precos.amazon.config, "AMAZON_TAGS_CANAIS",
                          {"alerta": "canaltb-alerta-20", "telegram": "canaltb-telegram-20"}), \
             patch.object(monitor_precos.amazon.config, "AMAZON_ASSOCIATE_TAG", "canaltabarato-20"), \
             patch.object(monitor_precos.mercadolivre_api.config, "MERCADOLIVRE_ETIQUETAS_CANAIS",
                          {"alerta": "tbalerta", "telegram": "tbtelegram"}), \
             patch.object(monitor_precos.mercadolivre_api.config, "MERCADOLIVRE_AFILIADO_PARAMETROS",
                          "matt_word=canaltabarato&matt_tool=71195511"):
            az = monitor_precos._link_afiliado({"loja": "amazon"}, {"url": "https://www.amazon.com.br/dp/B000000001"}, "alerta")
            self.assertIn("tag=canaltb-alerta-20", az)
            ml = monitor_precos._link_afiliado({"loja": "mercadolivre"}, {"url": "https://www.mercadolivre.com.br/p/MLB1"}, "alerta")
            self.assertIn("matt_word=tbalerta", ml)
            self.assertIn("matt_tool=71195511", ml)
            # O link guardado (do aviso) vira o do canal no post, com o afiliado.
            self.assertIn("tag=canaltb-telegram-20", monitor_precos._com_canal(az, "amazon", "telegram"))
            self.assertIn("matt_tool=71195511", monitor_precos._com_canal(ml, "mercadolivre", "telegram"))
            self.assertIn("matt_word=tbtelegram", monitor_precos._com_canal(ml, "mercadolivre", "telegram"))


if __name__ == "__main__":
    unittest.main()
