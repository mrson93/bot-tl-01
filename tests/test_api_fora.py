import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import main
import monitor
import store

T0 = 1_765_200_000  # 08/12/2025 10h20 (Brasília); só a diferença importa


class ApiForaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = patch.object(store, "_DB", Path(self.tmp.name) / "estado.db")
        self.db.start()

    def tearDown(self):
        self.db.stop()
        self.tmp.cleanup()

    def test_avisa_depois_de_2h_uma_vez_e_quando_volta(self):
        with patch.object(monitor, "_enviar_privado", return_value=True) as enviar:
            self.assertFalse(monitor.registrar_api_fora("Shopee", "System Error", T0))
            self.assertFalse(monitor.registrar_api_fora("Shopee", "System Error", T0 + 3600))
            self.assertTrue(monitor.registrar_api_fora("Shopee", "System Error", T0 + 2 * 3600))
            self.assertFalse(monitor.registrar_api_fora("Shopee", "System Error", T0 + 3 * 3600))
            self.assertTrue(monitor.registrar_api_ok("Shopee", T0 + 4 * 3600))
            self.assertFalse(monitor.registrar_api_ok("Shopee", T0 + 5 * 3600))
        self.assertEqual(2, enviar.call_count)
        self.assertIn("fora do ar desde", enviar.call_args_list[0].args[0])
        self.assertIn("System Error", enviar.call_args_list[0].args[0])
        self.assertIn("voltou", enviar.call_args_list[1].args[0])

    def test_volta_rapida_nao_avisa(self):
        with patch.object(monitor, "_enviar_privado", return_value=True) as enviar:
            monitor.registrar_api_fora("Shopee", "erro", T0)
            self.assertFalse(monitor.registrar_api_ok("Shopee", T0 + 600))
        enviar.assert_not_called()

    def test_espaca_tentativas_depois_de_30_min_fora(self):
        with patch.object(monitor, "_enviar_privado", return_value=True):
            self.assertFalse(monitor.api_em_espera("Shopee", T0))
            monitor.registrar_api_fora("Shopee", "erro", T0)
            # Nos primeiros 30 min tenta toda rodada.
            self.assertFalse(monitor.api_em_espera("Shopee", T0 + 600))
            monitor.registrar_api_fora("Shopee", "erro", T0 + 1900)
            self.assertTrue(monitor.api_em_espera("Shopee", T0 + 2000))
            self.assertFalse(monitor.api_em_espera("Shopee", T0 + 1900 + 1800))
            self.assertFalse(monitor.api_em_espera("AliExpress", T0 + 2000))

    def test_buscar_candidatos_pula_a_loja_em_espera(self):
        class Fonte:
            NOME = "Shopee"
            def buscar_ofertas(self):
                raise AssertionError("não deveria chamar a API")
        with patch.object(main.monitor, "api_em_espera", return_value=True):
            self.assertEqual([], main.buscar_candidatos(Fonte()))

    def test_buscar_candidatos_registra_falha_da_api(self):
        class Fonte:
            NOME = "Shopee"
            def buscar_ofertas(self):
                raise RuntimeError("Shopee retornou erro: System Error")
        with patch.object(main.monitor, "api_em_espera", return_value=False), \
             patch.object(main.monitor, "registrar_api_fora") as fora, \
             patch.object(main.observabilidade, "evento"):
            self.assertEqual([], main.buscar_candidatos(Fonte()))
        fora.assert_called_once()


if __name__ == "__main__":
    unittest.main()
