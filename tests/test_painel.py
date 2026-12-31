import unittest
from datetime import date, datetime
from unittest.mock import Mock, patch

import painel
import relatorio
import site_publisher

DIA = date(2026, 12, 26)
SHOPEE = {"pendentes": 2, "concluidas": 1, "canceladas": 1, "comissao_estimada": 3.5,
          "comissao_liquida": 1.25, "por_tracking": {"telegram": 2, "bsky": 1},
          "comissao_por_tracking": {"telegram": 3.5, "bsky": 1.25},
          "produtos": [{"nome": "Panela", "quantidade": 3, "oferta_id": "shopee_1_2"}]}
ALI = {"pagos": 1, "confirmados": 0, "invalidos": 2, "comissoes": {"USD": 0.4},
       "por_tracking": {"telegram": 1}, "comissoes_por_tracking": {"telegram": {"USD": 0.4}},
       "produtos": []}
CLIQUES = {"total": 7, "visitas": 1234, "por_canal": {"Telegram": 3, "bsky": 1, "site": 2, "novo": 1},
           "por_fonte": {"Shopee": 5, "Amazon": 2}, "por_origem": {"google": 9, "x": 0},
           "por_oferta": {"a": 5, "b": 2, "sem_titulo": 1}}


class Banco:
    """Estado e consultas do bot, em memória."""
    def __init__(self, posts=True):
        self.estado, self.posts = {}, posts

    def aplicar(self, teste):
        for nome, valor in {
            "_estado": self.estado.get, "_definir_estado": self.estado.__setitem__,
            "publicacoes_por_fonte": lambda i, f: {"Shopee": 4, "Amazon": 1} if self.posts else {},
            "publicacoes_por_fonte_canal": lambda i, f: {
                "Shopee": {"Telegram": 4, "Instagram Stories": 2}, "Amazon": {"Telegram": 1}} if self.posts else {},
            "resumo_periodo": lambda i, f: [("X", 0, "Shopee", 2), ("X", 1, "Shopee", 9)],
            "sem_confirmacao": lambda i, f: {"X": 1, "Telegram": 2},
            "metadados_ofertas": lambda ids: {"a": {"titulo": "Produto A", "fonte": "Shopee"},
                                              "b": {"titulo": "Produto B", "fonte": "Amazon"}},
            "metricas_do_dia": lambda data: {"Shopee": {
                "": {"conversoes": 2, "comissao": 4.0, "canceladas": 0},
                "bsky": {"conversoes": 1, "comissao": 1.0, "canceladas": 0},
                "bluesky": {"conversoes": 1, "comissao": 3.0, "canceladas": 0},
                "telegram": {"conversoes": 0, "comissao": 0, "canceladas": 0}}},
        }.items():
            alvo = patch.object(painel.store, nome, side_effect=valor)
            alvo.start()
            teste.addCleanup(alvo.stop)


class MontarTest(unittest.TestCase):
    def setUp(self):
        Banco().aplicar(self)

    def montar(self, **extra):
        return painel.montar(DIA, cliques=CLIQUES, horas={9: {"links": 5, "cliques": 1}},
                             descartados={"robo:x": 4, "repetido": 1},
                             vendas={"Shopee": painel.vendas_loja("Shopee", SHOPEE),
                                     "AliExpress": painel.vendas_loja("AliExpress", ALI)},
                             produtos={"Shopee": SHOPEE, "AliExpress": None}, **extra)

    def test_junta_nomes_da_mesma_rede_e_nao_leva_ids(self):
        dados = self.montar(alertas=["X parou"])
        self.assertEqual({"Telegram": 5, "Instagram": 2}, dados["posts"]["redes"])
        self.assertEqual((5, 2, 3), tuple(dados["posts"][c] for c in ("total", "falhas", "sem_confirmacao")))
        self.assertEqual({"Telegram": 3, "Bluesky": 1, "Site": 2, "Outros": 1}, dados["cliques"]["redes"])
        self.assertEqual(5, dados["cliques"]["descartados"])
        self.assertEqual({"google": 9}, dados["origens"])
        self.assertEqual({"9": [5, 1]}, dados["horas"])
        self.assertEqual([["Produto A", "Shopee", 5], ["Produto B", "Amazon", 2]], dados["mais_clicados"])
        self.assertEqual([["Panela", "Shopee", 3]], dados["mais_vendidos"])
        self.assertNotIn("shopee_1_2", str(dados))

    def test_vendas_por_loja_separam_moedas(self):
        vendas = self.montar()["vendas"]
        self.assertEqual({"validas": 3, "canceladas": 1, "comissao": {"BRL": 4.75}, "redes": {
            "Telegram": {"validas": 2, "comissao": {"BRL": 3.5}},
            "Bluesky": {"validas": 1, "comissao": {"BRL": 1.25}}}}, vendas["Shopee"])
        self.assertEqual({"USD": 0.4}, vendas["AliExpress"]["comissao"])
        self.assertIsNone(painel.vendas_loja("Shopee", None))

    def test_sem_leitura_nao_vira_zero(self):
        dados = painel.montar(DIA, vendas={"Shopee": None})
        self.assertIsNone(dados["cliques"])
        self.assertIsNone(dados["visitas"])
        texto = painel.texto_curto(DIA, dados, "https://site/admin")
        self.assertIn("cliques indisponíveis", texto)
        self.assertIn("vendas indisponíveis", texto)

    def test_texto_curto(self):
        texto = painel.texto_curto(DIA, self.montar(alertas=["X parou", "outro"]), "https://site/admin")
        self.assertEqual(
            "📊 Ontem, 26/12\n👁 1.234 visitas · 🔗 7 cliques · 🛒 4 vendas\n"
            "💰 Comissão: R$ 4,75 · US$ 0,40\n⚠️ X parou (e mais 1 no painel)\n"
            "📈 Gráficos e relatório completo: https://site/admin", texto)


class HistoricoTest(unittest.TestCase):
    def setUp(self):
        self.banco = Banco()
        self.banco.aplicar(self)
        self.links = Mock(return_value=dict(CLIQUES, por_hora_post={}, descartados={}))
        self.salvar = Mock()
        for alvo in (patch.object(painel.shortlinks, "esta_configurado", return_value=True),
                     patch.object(painel.shortlinks, "resumo_cliques", self.links),
                     patch.object(painel.site_publisher, "esta_configurado", return_value=False),
                     patch.object(painel.site_publisher, "salvar_relatorio", self.salvar)):
            alvo.start()
            self.addCleanup(alvo.stop)

    def completar(self, dia):
        return painel.completar_historico(dia, relatorio._somar_cliques)

    def test_manda_60_dias_em_dois_relatorios_e_para(self):
        self.assertEqual(30, self.completar(date(2026, 12, 27)))
        datas = [item["data"] for item in self.salvar.call_args.args[0]]
        self.assertEqual(("2026-12-26", "2026-11-27"), (datas[0], datas[-1]))
        self.assertEqual(29, self.completar(date(2026, 12, 28)))
        self.salvar.reset_mock()
        self.assertEqual(0, self.completar(date(2026, 12, 29)))
        self.salvar.assert_not_called()

    def test_dia_perdido_volta_no_relatorio_seguinte(self):
        self.banco.estado.update(painel_ultimo="2026-12-24", painel_historico="2026-10-01")
        self.completar(date(2026, 12, 27))
        self.assertEqual(["2026-12-26", "2026-12-25"],
                         [item["data"] for item in self.salvar.call_args.args[0]])
        self.assertEqual("2026-12-27", self.banco.estado["painel_ultimo"])

    def test_erro_no_meio_nao_marca_como_feito(self):
        self.links.side_effect = RuntimeError("fora do ar")
        with self.assertRaises(RuntimeError):
            self.completar(date(2026, 12, 27))
        self.assertNotIn("painel_historico", self.banco.estado)

    def test_conta_por_hora_so_nos_dias_recentes(self):
        painel.historico(date(2026, 12, 27), 30, relatorio._somar_cliques, hoje=date(2026, 12, 28))
        com_hora = [c for c in self.links.call_args_list if c.kwargs["por_hora"]]
        self.assertEqual((30, 9), (self.links.call_count, len(com_hora)))

    def test_vendas_antigas_somam_nomes_da_mesma_rede(self):
        vendas = painel._vendas_guardadas(DIA, "USD")["Shopee"]
        self.assertEqual({"Bluesky": {"validas": 2, "comissao": {"BRL": 4.0}}}, vendas["redes"])


class EnvioTest(unittest.TestCase):
    TEXTO = "\n".join(f"linha {n}" for n in range(900))

    def enviar(self, publicou=True, configurado=True):
        with patch.object(relatorio.site_publisher, "esta_configurado", return_value=configurado), \
             patch.object(relatorio.painel, "montar", return_value={
                 "visitas": 10, "cliques": {"total": 1}, "vendas": {}, "alertas": []}), \
             patch.object(relatorio.painel, "publicar", return_value=publicou) as publicar, \
             patch.object(relatorio.painel, "completar_historico"):
            texto = relatorio._enviar_ao_painel(DIA, self.TEXTO, None, None, None, [], {})
        return texto, publicar

    def test_painel_recebe_o_texto_inteiro_e_o_telegram_o_link(self):
        texto, publicar = self.enviar()
        self.assertIn("/admin", texto)
        self.assertLess(len(texto), 300)
        self.assertEqual(self.TEXTO, publicar.call_args.args[2])

    def test_painel_fora_do_ar_volta_ao_relatorio_completo(self):
        for extra in ({"publicou": False}, {"configurado": False}):
            texto, _ = self.enviar(**extra)
            self.assertTrue(texto.startswith("linha 0\nlinha 1"))
            self.assertIn("omitidos para caber", texto)

    def test_publicar_nao_derruba_o_relatorio(self):
        with patch.object(site_publisher, "esta_configurado", return_value=True), \
             patch.object(site_publisher, "salvar_relatorio", side_effect=RuntimeError("404")):
            self.assertFalse(painel.publicar(DIA, {}, ""))

    def test_salvar_usa_token_e_nao_segue_redirecionamento(self):
        with patch.object(site_publisher.config, "SITE_API_URL", "https://canaltabarato.com.br/api/publish"), \
             patch.object(site_publisher.config, "SITE_API_TOKEN", "segredo"), \
             patch.object(site_publisher.requests, "post", return_value=Mock(status_code=200)) as post:
            site_publisher.salvar_relatorio([{"data": "2026-12-26"}])
        self.assertTrue(post.call_args.args[0].endswith("/api/relatorio"))
        self.assertFalse(post.call_args.kwargs["allow_redirects"])


if __name__ == "__main__":
    unittest.main()
