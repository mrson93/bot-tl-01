import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import requests

import amazon
import config
import site_publisher
import store


def resposta(status, dados=None):
    r = MagicMock(status_code=status)
    r.json.return_value = dados or {}
    return r


class CopiaDeSegurancaTest(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        for p in (patch.object(store, "_DB", Path(pasta.name) / "t.db"),
                  patch.object(config, "SITE_ATIVO", True),
                  patch.object(config, "SITE_API_URL", "https://site.example/api/offers"),
                  patch.object(config, "SITE_API_TOKEN", "t"),
                  patch.object(config, "AMAZON_ASSOCIATE_TAG", "canaltabarato-20")):
            p.start()
            self.addCleanup(p.stop)
        self.agora = int(time.time())
        self.item = {"asin": "B000000001", "title": "Protetor Neutrogena", "price": 38.99, "original_price": 83.99,
                     "image": "https://m.media-amazon.com/images/I/x.jpg", "sales_month": 10000}

    def _site(self, *respostas):
        return patch.object(site_publisher.requests, "get", side_effect=list(respostas))

    def test_site_fora_do_ar_usa_a_ultima_leitura_boa_com_a_hora_original(self):
        boa = resposta(200, {"captured_at": self.agora - 600, "deals": [self.item]})
        with self._site(boa, resposta(500), requests.Timeout("lento")):
            for _ in range(3):
                self.assertEqual((self.agora - 600, [self.item]), tuple(site_publisher.ler_ofertas_amazon()))

    def test_sem_copia_a_falha_continua_aparecendo(self):
        with self._site(resposta(500)), self.assertRaises(RuntimeError):
            site_publisher.ler_lista_mercadolivre()

    def test_404_nao_ressuscita_copia_antiga(self):
        boa = resposta(200, {"captured_at": self.agora, "items": [{"id": "MLB1"}]})
        with self._site(boa, resposta(404)):
            site_publisher.ler_lista_mercadolivre()
            self.assertIsNone(site_publisher.ler_lista_mercadolivre())

    def test_cada_lista_tem_a_sua_copia(self):
        boa = resposta(200, {"captured_at": self.agora, "pages": ["<html>"]})
        with self._site(boa, resposta(500)), self.assertRaises(RuntimeError):
            site_publisher.ler_lista_amazon("AAAAAA1")
            site_publisher.ler_lista_amazon("BBBBBB2")

    def test_copia_vencida_nao_vira_oferta(self):
        velha = resposta(200, {"captured_at": self.agora - 25 * 3600, "deals": [self.item]})
        recente = resposta(200, {"captured_at": self.agora - 3600, "deals": [self.item]})
        with patch.object(amazon.monitor, "avisar_busca_amazon"):
            with self._site(velha, resposta(500)):
                site_publisher.ler_ofertas_amazon()
                self.assertEqual([], amazon._ofertas_automaticas())
            with self._site(recente, resposta(500)):
                site_publisher.ler_ofertas_amazon()
                self.assertEqual(1, len(amazon._ofertas_automaticas()))


if __name__ == "__main__":
    unittest.main()
