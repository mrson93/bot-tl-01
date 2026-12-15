import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import main
import monitor
import store

T0 = 1_765_200_000  # 08/12/2025 10h20 (Brasília); só a diferença importa


class LojaSemOfertasTest(unittest.TestCase):
    """Único aviso de loja (15/12/2026): sem ofertas aptas há 2 h."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = patch.object(store, "_DB", Path(self.tmp.name) / "estado.db")
        self.db.start()

    def tearDown(self):
        self.db.stop()
        self.tmp.cleanup()

    def test_avisa_uma_vez_apos_2h_sem_ofertas_e_rearma_em_silencio(self):
        t0 = 1765807200  # 15/12/2025 11h em Brasília
        with patch.object(monitor, "_enviar_privado", return_value=True) as enviar:
            self.assertFalse(monitor.avisar_loja_sem_ofertas("Amazon", 3, agora=t0))
            self.assertFalse(monitor.avisar_loja_sem_ofertas("Amazon", 0, "x", agora=t0 + 3600))
            self.assertTrue(monitor.avisar_loja_sem_ofertas(
                "Amazon", 0, "a leitura falhou (Amazon não respondeu)", agora=t0 + 7200))
            self.assertFalse(monitor.avisar_loja_sem_ofertas("Amazon", 0, "x", agora=t0 + 9000))
            self.assertFalse(monitor.avisar_loja_sem_ofertas("Amazon", 2, agora=t0 + 9600))
            self.assertFalse(monitor.avisar_loja_sem_ofertas("Shopee", 0, agora=t0 + 9600))
            self.assertEqual(1, enviar.call_count)
            texto = enviar.call_args[0][0]
            self.assertIn("Amazon: sem ofertas para postar desde 11h00 (2 h)", texto)
            self.assertIn("Amazon não respondeu", texto)

    def test_nao_avisa_de_madrugada(self):
        t0 = 1765850400  # 15/12/2025 23h em Brasília
        with patch.object(monitor, "_enviar_privado", return_value=True) as enviar:
            monitor.avisar_loja_sem_ofertas("Shopee", 1, agora=t0)
            self.assertFalse(monitor.avisar_loja_sem_ofertas("Shopee", 0, agora=t0 + 3 * 3600))
            self.assertTrue(monitor.avisar_loja_sem_ofertas("Shopee", 0, agora=t0 + 8 * 3600))
            self.assertEqual(1, enviar.call_count)

    def test_avisos_antigos_de_leitura_ficam_desligados(self):
        with patch.object(monitor, "_enviar_privado", return_value=True) as enviar:
            self.assertFalse(monitor.avisar_estoque_lista("Amazon", 0))
            self.assertFalse(monitor.avisar_busca_amazon(30))
            self.assertFalse(monitor.avisar_copia_mercadolivre(30))
            for _ in range(5):
                self.assertFalse(monitor.avisar_falha_lista("Amazon", "erro"))
            enviar.assert_not_called()


class ApiForaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = patch.object(store, "_DB", Path(self.tmp.name) / "estado.db")
        self.db.start()

    def tearDown(self):
        self.db.stop()
        self.tmp.cleanup()

    @patch("config.AVISOS_LEITURA_LOJAS", True)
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
