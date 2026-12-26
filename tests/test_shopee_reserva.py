import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import main
import relatorio
import shopee
import site_publisher
import store


def produto(oid, preco):
    return {"oferta_id": oid, "price": preco, "productName": "Item " + oid, "fonte": "Shopee",
            "priceDiscountRate": 30, "ratingStar": 4.8, "sales": 500, "comissao": 0.2}


class ReservaShopeeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = patch.object(store, "_DB", Path(self.tmp.name) / "estado.db")
        self.db.start()

    def tearDown(self):
        self.db.stop()
        self.tmp.cleanup()

    def test_confere_preco_na_api_e_descarta_o_que_subiu_ou_sumiu(self):
        itens = [{"oferta_id": "shopee_1_1", "preco": 50, "queda": 40, "media_30d": 83},
                 {"oferta_id": "shopee_1_2", "preco": 50, "queda": 30, "media_30d": 71},
                 {"oferta_id": "shopee_1_3", "preco": 50, "queda": 20, "media_30d": 62}]
        api = {"shopee_1_1": produto("shopee_1_1", 49.9), "shopee_1_2": produto("shopee_1_2", 60)}
        with patch.object(site_publisher, "esta_configurado", return_value=True), \
             patch.object(site_publisher, "ler_reserva_shopee", return_value=itens), \
             patch.object(shopee, "consultar_produtos",
                          side_effect=lambda ids: {i: api[i] for i in ids if i in api}):
            resultado = shopee.buscar_reserva()
        self.assertEqual(["shopee_1_1"], [p["oferta_id"] for p in resultado])
        self.assertEqual("reserva", resultado[0]["origem"])
        self.assertEqual(40, resultado[0]["_reserva_queda"])

    def test_cada_rodada_confere_os_proximos_da_reserva(self):
        itens = [{"oferta_id": f"shopee_1_{n}", "preco": 50} for n in range(5)]
        pedidos = []
        with patch.object(site_publisher, "esta_configurado", return_value=True), \
             patch.object(site_publisher, "ler_reserva_shopee", return_value=itens) as ler, \
             patch.object(shopee, "consultar_produtos",
                          side_effect=lambda ids: pedidos.append(ids[0][-1]) or {}):
            for _ in range(3):
                shopee.buscar_reserva(limite_consultas=2)
            self.assertEqual("012340", "".join(pedidos))
            ler.assert_called_with(50)
            ler.return_value = []
            self.assertEqual([], shopee.buscar_reserva())
            # A lista encolheu ou o estado veio estranho: começa de novo, sem erro.
            store._definir_estado(shopee.RESERVA_POSICAO, "abc")
            ler.return_value = itens[:1]
            shopee.buscar_reserva()
        self.assertEqual("0123400", "".join(pedidos))

    def test_rodada_usa_a_reserva_quando_a_busca_falha_ou_esta_em_espera(self):
        class Fonte:
            NOME = "Shopee"
            def buscar_ofertas(self):
                raise RuntimeError("System Error")
            def buscar_reserva(self):
                return [produto("shopee_9_9", 40)]
        with patch.object(main.monitor, "api_em_espera", return_value=False), \
             patch.object(main.monitor, "registrar_api_fora") as fora, \
             patch.object(main.monitor, "registrar_api_ok") as ok, \
             patch.object(main, "_ordenar_candidatos", side_effect=lambda x: x):
            candidatos = main.buscar_candidatos(Fonte())
        fora.assert_called_once()
        ok.assert_not_called()
        self.assertEqual(["shopee_9_9"], [c["oferta_id"] for c in candidatos])

        with patch.object(main.monitor, "api_em_espera", return_value=True), \
             patch.object(main.monitor, "registrar_api_ok") as ok:
            candidatos = main.buscar_candidatos(Fonte())
        ok.assert_not_called()
        self.assertEqual(["shopee_9_9"], [c["oferta_id"] for c in candidatos])

    def test_reserva_entra_quando_a_busca_nao_traz_aptas(self):
        class Fonte:
            NOME = "Shopee"
            def buscar_ofertas(self):
                return [dict(produto("shopee_8_8", 40), priceDiscountRate=2)]  # desconto baixo
            def buscar_reserva(self):
                return [produto("shopee_9_9", 40)]
        with patch.object(main.monitor, "api_em_espera", return_value=False), \
             patch.object(main.monitor, "registrar_api_ok") as ok, \
             patch.object(main, "_ordenar_candidatos", side_effect=lambda x: x):
            candidatos = main.buscar_candidatos(Fonte())
        ok.assert_called_once()
        self.assertEqual(["shopee_9_9"], [c["oferta_id"] for c in candidatos])

    def test_sem_reserva_segue_como_antes(self):
        class Fonte:
            NOME = "AliExpress"
            def buscar_ofertas(self):
                raise RuntimeError("fora")
        with patch.object(main.monitor, "api_em_espera", return_value=False), \
             patch.object(main.monitor, "registrar_api_fora"):
            self.assertEqual([], main.buscar_candidatos(Fonte()))

    def test_linha_do_relatorio(self):
        store.marcar_postada("shopee_1_1", 40, 30, "Shopee", agora=1000, origem="reserva")
        store.marcar_postada("shopee_1_2", 40, 30, "Shopee", agora=1000)
        self.assertEqual(1, store.posts_da_reserva(0, 2000))
        self.assertIn("🛟 Shopee pela reserva: 1 oferta(s)", relatorio.linha_reserva(1))
        self.assertIsNone(relatorio.linha_reserva(0))


if __name__ == "__main__":
    unittest.main()
