import os
import unittest
from datetime import datetime, timezone
from unittest.mock import Mock, patch

import monitor
import store


class MonitorTest(unittest.TestCase):
    def test_alerta_distingue_falha_posterior_de_falha_na_publicacao(self):
        posterior = monitor.mensagem_falha_workflow("123", "success", "failure")
        self.assertIn("publicou a oferta", posterior)
        self.assertIn("Nao execute", posterior)
        self.assertIn("salvar o estado", posterior)
        publicacao = monitor.mensagem_falha_workflow("456", "failure", "skipped")
        self.assertIn("durante a publicacao", publicacao)
        self.assertNotIn("publicou a oferta", publicacao)

    def test_aviso_privado_so_e_enviado_quando_todos_os_destinos_falham(self):
        resposta = Mock()
        resposta.json.return_value = {"ok": True}
        sessao = Mock(post=Mock(return_value=resposta))
        with patch.object(monitor.config, "TELEGRAM_ADMIN_ID", "123"), \
             patch.object(monitor.config, "TELEGRAM_BOT_TOKEN", "token"):
            self.assertFalse(monitor.avisar_falha_total_publicacao(
                "Shopee", "Produto", {"Telegram": "✅ publicado", "Facebook": "❌ falhou"}, sessao))
            self.assertTrue(monitor.avisar_falha_total_publicacao(
                "Shopee", "Produto", {"Telegram": "❌ falhou", "Facebook": "❌ falhou"}, sessao))
        sessao.post.assert_called_once()
        mensagem = sessao.post.call_args.kwargs["json"]["text"]
        self.assertIn("falhou em todos os destinos", mensagem)
        self.assertIn("Telegram: ❌ falhou", mensagem)
        self.assertIn("Facebook: ❌ falhou", mensagem)

    @patch("config.AVISOS_LEITURA_LOJAS", True)
    def test_extensao_mercado_livre_parada_avisa_de_6_em_6_h_e_nao_de_madrugada(self):
        import tempfile
        from pathlib import Path
        resposta = Mock()
        resposta.json.return_value = {"ok": True}
        sessao = Mock(post=Mock(return_value=resposta))
        tarde = datetime(2026, 11, 25, 18, 0, tzinfo=timezone.utc)      # 15:00 em Brasília
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(store, "_DB", Path(tmp) / "estado.db"), \
             patch.object(monitor.config, "TELEGRAM_ADMIN_ID", "123"), \
             patch.object(monitor.config, "TELEGRAM_BOT_TOKEN", "token"):
            self.assertTrue(monitor.avisar_copia_mercadolivre(25.4, tarde, sessao))
            self.assertIn("não envia os mais vendidos há 25 h", sessao.post.call_args.kwargs["json"]["text"])
            from datetime import timedelta
            self.assertFalse(monitor.avisar_copia_mercadolivre(27, tarde + timedelta(hours=2), sessao))
            self.assertTrue(monitor.avisar_copia_mercadolivre(31, tarde + timedelta(hours=6, minutes=1), sessao))
            # Madrugada (02:00 em Brasília): não avisa.
            self.assertFalse(monitor.avisar_copia_mercadolivre(38, datetime(2026, 11, 26, 5, 0, tzinfo=timezone.utc), sessao))
            # Cópia em dia rearma: a próxima parada avisa na hora.
            monitor.avisar_copia_mercadolivre(None)
            # Antes de 24 h sem envio não avisa (o bot segue com a última cópia).
            self.assertFalse(monitor.avisar_copia_mercadolivre(23, tarde + timedelta(hours=7), sessao))
            self.assertTrue(monitor.avisar_copia_mercadolivre(24, tarde + timedelta(hours=7), sessao))
        self.assertEqual(3, sessao.post.call_count)

    @patch("config.AVISOS_LEITURA_LOJAS", True)
    def test_estoque_lista_alerta_uma_vez_e_rearma(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(store, "_DB", Path(tmp) / "estado.db"), \
             patch.object(monitor, "_enviar_privado", return_value=True) as enviar:
            self.assertFalse(monitor.avisar_estoque_lista("Mercado Livre", 5))
            self.assertTrue(monitor.avisar_estoque_lista("Mercado Livre", 0))
            self.assertFalse(monitor.avisar_estoque_lista("Mercado Livre", 0))
            self.assertFalse(monitor.avisar_estoque_lista("Mercado Livre", 8))
            self.assertTrue(monitor.avisar_estoque_lista("Mercado Livre", 0))
            self.assertEqual(2, enviar.call_count)

    @patch("config.AVISOS_LEITURA_LOJAS", True)
    def test_lista_alerta_apenas_apos_tres_falhas_consecutivas(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(store, "_DB", Path(tmp) / "estado.db"), \
             patch.object(monitor.config, "FALHAS_CONSECUTIVAS_ALERTA", 3), \
             patch.object(monitor, "_enviar_privado", return_value=True) as enviar:
            self.assertFalse(monitor.avisar_falha_lista("Amazon", "503"))
            self.assertFalse(monitor.avisar_falha_lista("Amazon", "503"))
            self.assertTrue(monitor.avisar_falha_lista("Amazon", "503"))
            self.assertFalse(monitor.avisar_falha_lista("Amazon", "503"))
        enviar.assert_called_once()

    def test_alerta_uma_vez_apos_tres_falhas_e_rearma_com_sucesso(self):
        with patch.object(monitor.config, "FALHAS_CONSECUTIVAS_ALERTA", 3), \
             patch.object(monitor.store, "falhas_consecutivas", return_value=3), \
             patch.object(monitor.store, "falha_canal_ja_alertada",
                          side_effect=[False, True]), \
             patch.object(monitor.store, "marcar_falha_canal_alertada") as marcar, \
             patch.object(monitor.store, "limpar_alerta_falha_canal") as limpar, \
             patch.object(monitor, "enviar_alerta", return_value=True) as enviar:
            self.assertTrue(monitor.registrar_resultado_canal(
                "Facebook", False, "token expirado"
            ))
            self.assertFalse(monitor.registrar_resultado_canal(
                "Facebook", False, "token expirado"
            ))
            self.assertFalse(monitor.registrar_resultado_canal(
                "Facebook", True
            ))
        enviar.assert_called_once()
        marcar.assert_called_once_with("Facebook")
        limpar.assert_called_once_with("Facebook")

    def test_rejeita_repositorio_invalido(self):
        with patch.dict("os.environ", {
            "GITHUB_REPOSITORY": "dono/repositorio/outro",
            "GH_TOKEN": "token",
        }, clear=True):
            with self.assertRaisesRegex(RuntimeError, "invalido"):
                monitor.verificar_execucoes()

    def test_alerta_quando_execucao_fica_atrasada(self):
        resposta = Mock()
        resposta.json.return_value = {"workflow_runs": [{
            "created_at": "2026-08-22T10:00:00Z",
            "status": "completed", "conclusion": "success",
        }]}
        resposta.raise_for_status.return_value = None
        sessao = Mock(get=Mock(return_value=resposta))
        with patch.dict(os.environ, {"GITHUB_REPOSITORY": "dono/repo",
                                     "GH_TOKEN": "segredo"}):
            alerta = monitor.verificar_execucoes(
                datetime(2026, 8, 22, 10, 30, tzinfo=timezone.utc), sessao, 20
            )
        self.assertIn("30 minutos", alerta)
        self.assertNotIn("segredo", alerta)

    def test_execucao_recente_e_bem_sucedida_nao_alerta(self):
        resposta = Mock()
        resposta.json.return_value = {"workflow_runs": [{
            "created_at": "2026-08-22T10:15:00Z",
            "status": "completed", "conclusion": "success",
        }]}
        resposta.raise_for_status.return_value = None
        sessao = Mock(get=Mock(return_value=resposta))
        with patch.dict(os.environ, {"GITHUB_REPOSITORY": "dono/repo",
                                     "GH_TOKEN": "segredo"}):
            self.assertEqual("", monitor.verificar_execucoes(
                datetime(2026, 8, 22, 10, 20, tzinfo=timezone.utc), sessao, 20
            ))

    def test_ignora_chamada_antiga_do_cron_marcada_como_skipped(self):
        resposta = Mock()
        resposta.json.return_value = {"workflow_runs": [
            {"created_at": "2026-08-22T10:19:00Z", "status": "completed",
             "conclusion": "skipped"},
            {"created_at": "2026-08-22T10:15:00Z", "status": "completed",
             "conclusion": "success"},
        ]}
        resposta.raise_for_status.return_value = None
        sessao = Mock(get=Mock(return_value=resposta))
        with patch.dict(os.environ, {"GITHUB_REPOSITORY": "dono/repo",
                                     "GH_TOKEN": "segredo"}):
            self.assertEqual("", monitor.verificar_execucoes(
                datetime(2026, 8, 22, 10, 20, tzinfo=timezone.utc), sessao, 20
            ))
