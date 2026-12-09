import unittest
from datetime import datetime
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo

import relatorio
import shortlinks
import site_publisher


class FuncionamentoTest(unittest.TestCase):
    def test_linha_de_descartes_agrupa_motivos_e_mostra_robos(self):
        linha = relatorio.linha_descartes({"total": 3, "descartados": {
            "robo:telegrambot": 40, "robo:facebookexternalhit": 5, "pais:US": 7, "repetido": 2}})
        self.assertEqual(
            "🔗 Links: 3 cliques contados · 54 descartados (robô 45, fora do BR 7, repetido 2)"
            " · robôs: telegrambot 40, facebookexternalhit 5", linha)
        self.assertEqual("🔗 Links: 0 cliques contados", relatorio.linha_descartes({"total": 0}))
        self.assertIsNone(relatorio.linha_descartes(None))

    def test_linha_da_extensao_e_da_cota(self):
        self.assertEqual(
            "🧩 Extensão ML: leu em 20 de 24 h · 4 h sem leitura · verificação pedida 2x",
            relatorio.linha_extensao({"horas": 24, "horas_com_leitura": 20, "horas_sem_leitura": 4,
                                      "erros": 3, "verificacao": 2, "ultimo_ok": 1}))
        self.assertIsNone(relatorio.linha_extensao({"horas": 24, "horas_com_leitura": 0,
                                                    "horas_sem_leitura": 24, "ultimo_ok": 0}))
        momento = datetime(2026, 12, 8, 16, 40, tzinfo=ZoneInfo("America/Sao_Paulo")).timestamp()
        self.assertIn("a partir das 16h40", relatorio.linha_sem_cota(str(int(momento))))
        self.assertIsNone(relatorio.linha_sem_cota(None))

    def test_bloco_aparece_no_relatorio_so_com_linhas(self):
        texto = relatorio._texto([], "08/12/2026", funcionamento=["🔗 Links: 2 cliques contados", None])
        self.assertIn("⚙️ FUNCIONAMENTO · ONTEM\n🔗 Links: 2 cliques contados", texto)
        self.assertNotIn("FUNCIONAMENTO", relatorio._texto([], "08/12/2026", funcionamento=[None]))

    def test_leitura_dos_descartes_e_do_status_da_extensao(self):
        resposta = Mock(status_code=200)
        resposta.json.return_value = {"total": 1, "dropped": {"pais:US": 2}}
        with patch.object(shortlinks.config, "SHORTLINK_API_URL", "https://go.canaltabarato.com.br"), \
             patch.object(shortlinks.config, "SHORTLINK_API_TOKEN", "x" * 32), \
             patch.object(shortlinks.requests, "get", return_value=resposta):
            resumo = shortlinks.resumo_cliques(datetime(2026, 12, 8), datetime(2026, 12, 9))
        self.assertEqual({"pais:US": 2}, resumo["descartados"])
        resposta.json.return_value = {"horas": 24, "horas_com_leitura": 22, "horas_sem_leitura": 2,
                                      "erros": 1, "verificacao": 0, "ultimo_ok": None}
        with patch.object(site_publisher.config, "SITE_API_URL", "https://canaltabarato.com.br/api/publish"), \
             patch.object(site_publisher.config, "SITE_API_TOKEN", "y" * 32), \
             patch.object(site_publisher.requests, "get", return_value=resposta) as get:
            resumo = site_publisher.resumo_extensao_ml(100, 200)
        self.assertEqual(22, resumo["horas_com_leitura"])
        self.assertEqual(0, resumo["ultimo_ok"])
        self.assertTrue(get.call_args.args[0].endswith("/api/ml-status"))


if __name__ == "__main__":
    unittest.main()


class LandingTest(unittest.TestCase):
    def test_linhas_da_landing_e_do_canal(self):
        resumo = {"versoes": {"a": {"visitas": 100, "cliques": 25, "entradas": 15},
                              "b": {"visitas": 0, "cliques": 0, "entradas": 0}},
                  "entradas_canal": 20, "saidas_canal": 7}
        self.assertEqual(["📣 Landing: A 100→25→15 (visitas→cliques→entradas)",
                          "👥 Canal: +20 entradas · −7 saídas"], relatorio.linhas_landing(resumo))
        self.assertEqual([], relatorio.linhas_landing(None))
        self.assertEqual([], relatorio.linhas_landing({"versoes": {}, "entradas_canal": 0, "saidas_canal": 0}))

    def test_leitura_do_funil_no_site(self):
        resposta = Mock(status_code=200)
        resposta.json.return_value = {"versoes": {"a": {"visitas": 3, "cliques": 1, "entradas": 1}},
                                      "entradas_canal": 4, "saidas_canal": 1}
        with patch.object(site_publisher.config, "SITE_API_URL", "https://canaltabarato.com.br/api/publish"), \
             patch.object(site_publisher.config, "SITE_API_TOKEN", "y" * 32), \
             patch.object(site_publisher.requests, "get", return_value=resposta) as get:
            resumo = site_publisher.resumo_landing("2026-12-08")
        self.assertEqual({"visitas": 3, "cliques": 1, "entradas": 1}, resumo["versoes"]["a"])
        self.assertEqual({"dia": "2026-12-08"}, get.call_args.kwargs["params"])
        self.assertTrue(get.call_args.args[0].endswith("/api/lp-metric"))
