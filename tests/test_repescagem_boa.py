import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import main
import store


class RepescagemBoaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = patch.object(store, "_DB", Path(self.tmp.name) / "estado.db")
        self.p.start()
        self.cfg = [patch.object(main.config, "REPESCAGEM_BOA_DIAS", 21),
                    patch.object(main.config, "REPESCAGEM_BOA_DESCONTO", 30),
                    patch.object(main.config, "REPESCAGEM_BOA_POR_DIA", 2)]
        for c in self.cfg:
            c.start()

    def tearDown(self):
        for c in self.cfg:
            c.stop()
        self.p.stop()
        self.tmp.cleanup()

    def test_volta_so_depois_de_21_dias_com_desconto_alto_e_preco_que_nao_subiu(self):
        agora = time.time()
        store.marcar_postada("amazon_A", 100, 40, "Amazon", agora=agora - 22 * 86400)
        store.marcar_postada("amazon_B", 100, 40, "Amazon", agora=agora - 10 * 86400)
        boa = {"oferta_id": "amazon_A", "priceDiscountRate": 35}
        self.assertTrue(main.repescagem_boa(boa, 95, agora))
        self.assertFalse(main.repescagem_boa(boa, 120, agora))                       # preço subiu
        self.assertFalse(main.repescagem_boa({"oferta_id": "amazon_A", "priceDiscountRate": 20}, 95, agora))
        self.assertFalse(main.repescagem_boa({"oferta_id": "amazon_B", "priceDiscountRate": 50}, 90, agora))
        self.assertFalse(main.repescagem_boa({"oferta_id": "amazon_C", "priceDiscountRate": 50}, 90, agora))

    def test_limite_por_dia(self):
        agora = time.time()
        store.marcar_postada("amazon_A", 100, 40, "Amazon", agora=agora - 30 * 86400)
        hoje = main.datetime.now(main.FUSO_BRASILIA).date().isoformat()
        store._definir_estado(f"repescagem_boa:{hoje}", 2)
        self.assertFalse(main.repescagem_boa({"oferta_id": "amazon_A", "priceDiscountRate": 50}, 90, agora))


if __name__ == "__main__":
    unittest.main()


class OrdenacaoComRepescagemBoaTest(unittest.TestCase):
    def test_repescagem_boa_e_repescagem_juntas_nao_quebram_a_ordenacao(self):
        with patch.object(main.store, "quando_postada", return_value=0):
            ofertas = [
                {"oferta_id": "a", "fonte": "Amazon", "_motivo": "repescagem", "_cliques_periodo": 2, "price": 10},
                {"oferta_id": "b", "fonte": "Amazon", "_motivo": "repescagem_boa", "price": 10, "priceDiscountRate": 40},
                {"oferta_id": "c", "fonte": "Amazon", "_motivo": "inedita", "price": 10, "priceDiscountRate": 30},
            ]
            ordenadas = main._ordenar_candidatos(ofertas)
        self.assertEqual("b", ordenadas[-1]["oferta_id"] if ordenadas[0]["oferta_id"] != "b" else "b")
