import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo

import main
import relatorio
import saude
import site_publisher
import store

AGORA = datetime(2026, 12, 27, 15, 20, tzinfo=ZoneInfo("America/Sao_Paulo")).timestamp()


class ComBanco(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        troca = patch.object(store, "_DB", Path(pasta.name) / "estado.db")
        troca.start()
        self.addCleanup(troca.stop)

    def evento(self, tipo, ha=600, fonte=None, quantidade=1, motivo=None):
        with store._conn() as con:
            colunas = [c[1] for c in con.execute("PRAGMA table_info(eventos)")]
            valores = {"tipo": tipo, "ocorrido_em": int(AGORA - ha), "fonte": fonte,
                       "quantidade": quantidade, "motivo": motivo, "execucao_id": "teste"}
            usadas = [c for c in colunas if c in valores]
            con.execute(f"INSERT INTO eventos({','.join(usadas)}) VALUES({','.join('?' * len(usadas))})",
                        [valores[c] for c in usadas])

    def entrega(self, canal, sucesso, ha=600, erro=None, oid="a"):
        with store._conn() as con:
            con.execute("INSERT INTO entregas_log(id,canal,sucesso,preco,fonte,erro,entregue_em) "
                        "VALUES(?,?,?,?,?,?,?)", (oid, canal, sucesso, 10, "Shopee", erro, int(AGORA - ha)))


class RetratoTests(ComBanco):
    def test_horas_lojas_e_canais(self):
        self.evento("execucao_iniciada")
        self.evento("execucao_concluida", quantidade=2)
        self.evento("execucao_iniciada", ha=30 * 3600)  # fora das 24 h
        self.evento("ofertas_recebidas", fonte="Shopee", quantidade=40)
        self.evento("fonte_falha", fonte="Amazon", motivo="bloqueio")
        self.entrega("Telegram", 1)
        self.entrega("X", 0, erro="erro 500", oid="b")
        self.entrega("Instagram Top 5", 1, oid="c")
        with patch.object(store, "estoque_listas", return_value={"Amazon": {"ineditas": 3, "total": 90}}):
            dados = saude.montar(["Shopee", "Amazon"], ["Telegram", "X"], AGORA)
        self.assertEqual(24, len(dados["horas"]))
        self.assertEqual(1, sum(h[1] for h in dados["horas"]))
        self.assertEqual([1, 2], dados["horas"][-1][1:])
        lojas = {loja["nome"]: loja for loja in dados["lojas"]}
        self.assertEqual(1, lojas["Shopee"]["leituras"])
        self.assertEqual({"bloqueio": 1}, lojas["Amazon"]["falhas"])
        canais = {canal["nome"]: canal for canal in dados["canais"]}
        self.assertEqual(["Telegram", "X", "Instagram Top 5"], list(canais))  # canal fora da lista também aparece
        self.assertEqual((1, 0), (canais["Telegram"]["enviados"], canais["Telegram"]["falhas"]))
        self.assertEqual((1, "erro 500"), (canais["X"]["seguidas"], canais["X"]["erro"]))
        self.assertEqual([{"loja": "Amazon", "ineditas": 3, "total": 90}], dados["listas"])
        self.assertEqual("tarde", dados["turno"]["nome"])

    def test_agenda_marca_o_que_ja_saiu(self):
        with patch.object(saude.config, "CUPOM_RESUMO_HORAS", [12, 20]), \
             patch.object(store, "resumo_cupons_enviado", side_effect=lambda c: c == "2026-12-27-12"):
            store._definir_estado("painel_ultimo", "2026-12-26")
            agenda = saude._agenda(AGORA)
        feitos = {(i["hora"], i["nome"]): i["feito"] for i in agenda}
        self.assertTrue(feitos[("12:00", "Resumo dos cupons ativos")])
        self.assertFalse(feitos[("20:00", "Resumo dos cupons ativos")])
        self.assertTrue(next(v for (_, nome), v in feitos.items() if "Relatório" in nome))
        self.assertEqual(sorted(i["hora"] for i in agenda), [i["hora"] for i in agenda])

    def test_erro_do_canal_vai_sem_segredo(self):
        self.entrega("X", 0, erro="falhou em https://api.telegram.org/bot123456789:AAHdqTcvCH1vGWJxfSeofSAs0K5PALDsawx/sendMessage")
        canal = saude.montar([], ["X"], AGORA)["canais"][0]
        self.assertNotIn("AAHdqTcvCH1vGWJxfSeofSAs0K5PALDsaw", canal["erro"])

    def test_painel_fora_do_ar_nao_derruba_a_rodada(self):
        with patch.object(site_publisher, "esta_configurado", return_value=True), \
             patch.object(site_publisher, "salvar_saude", side_effect=RuntimeError("503")):
            self.assertFalse(saude.publicar(["Shopee"], ["Telegram"], AGORA))
        with patch.object(main.relatorio, "atualizar_painel_se_devido", side_effect=RuntimeError("x")), \
             patch.object(main.saude, "publicar", side_effect=RuntimeError("y")):
            main.atualizar_painel_seguro()

    def test_fim_da_rodada_manda_o_retrato_de_verdade(self):
        # Só a internet é simulada: um nome de função errado tem que aparecer aqui.
        resposta = Mock(status_code=200)
        with patch.object(main.relatorio, "atualizar_painel_se_devido"), \
             patch.object(site_publisher, "esta_configurado", return_value=True), \
             patch.object(site_publisher, "_api_path", side_effect="https://site.test{}".format), \
             patch.object(site_publisher.requests, "post", return_value=resposta) as post, \
             patch("builtins.print") as escrever:
            main.atualizar_painel_seguro()
        self.assertEqual([], [c.args for c in escrever.call_args_list if "falhou" in str(c)])
        dados = post.call_args.kwargs["json"]["dados"]
        self.assertIn("Site", [canal["nome"] for canal in dados["canais"]])
        self.assertEqual({f.NOME for f in main.fontes_ativas()}, {loja["nome"] for loja in dados["lojas"]})

    def test_envio_usa_o_token_do_site(self):
        resposta = Mock(status_code=200)
        with patch.object(site_publisher.requests, "post", return_value=resposta) as post, \
             patch.object(site_publisher, "_api_path", side_effect="https://site.test{}".format), \
             patch.object(site_publisher.config, "SITE_API_TOKEN", "segredo"):
            site_publisher.salvar_saude({"gerado_em": 1})
        self.assertTrue(post.call_args.args[0].endswith("/api/saude"))
        self.assertEqual("Bearer segredo", post.call_args.kwargs["headers"]["Authorization"])
        self.assertEqual({"dados": {"gerado_em": 1}}, post.call_args.kwargs["json"])
        with patch.object(site_publisher.requests, "post", return_value=Mock(status_code=500)), \
             patch.object(site_publisher, "_api_path", return_value="https://site.test"), \
             self.assertRaises(RuntimeError):
            site_publisher.salvar_saude({"gerado_em": 1})


class RelatorioNoPainelTests(ComBanco):
    def rodar(self, hora, minuto=0, sucesso=True):
        def enviar(agora, so_painel=False):
            self.assertTrue(so_painel)
            if sucesso:
                store._definir_estado("painel_ultimo", "2026-12-26")
            return sucesso
        with patch.object(relatorio.site_publisher, "esta_configurado", return_value=True), \
             patch.object(relatorio.config, "RELATORIO_HORA", 13), \
             patch.object(relatorio.config, "RELATORIO_MINUTO", 30), \
             patch.object(relatorio, "enviar_se_devido", side_effect=enviar) as chamada:
            relatorio.atualizar_painel_se_devido(datetime(2026, 12, 27, hora, minuto))
        return chamada.call_count

    def test_uma_vez_por_dia_e_so_depois_da_hora(self):
        self.assertEqual(0, self.rodar(13, 29))
        self.assertEqual(1, self.rodar(13, 30))
        self.assertEqual(0, self.rodar(14))

    def test_desiste_depois_de_tres_falhas_no_dia(self):
        self.assertEqual([1, 1, 1, 0], [self.rodar(14, i, sucesso=False) for i in range(4)])

    def test_nada_sai_no_telegram(self):
        with patch.object(relatorio.site_publisher, "esta_configurado", return_value=True), \
             patch.object(relatorio.shortlinks, "esta_configurado", return_value=False), \
             patch.object(relatorio.shopee, "esta_configurada", return_value=False), \
             patch.object(relatorio.aliexpress, "esta_configurada", return_value=False), \
             patch.object(relatorio.site_publisher, "resumo_cliques", side_effect=RuntimeError("x")), \
             patch.object(relatorio.site_publisher, "resumo_extensao_ml", side_effect=RuntimeError("x")), \
             patch.object(relatorio.site_publisher, "resumo_landing", side_effect=RuntimeError("x")), \
             patch.object(relatorio.site_publisher, "salvar_relatorio") as salvar, \
             patch.object(relatorio.config, "TELEGRAM_ADMIN_ID", ""), \
             patch.object(relatorio.requests, "post") as post:
            self.assertTrue(relatorio.enviar_se_devido(datetime(2026, 12, 27, 14), so_painel=True))
        post.assert_not_called()
        self.assertEqual("2026-12-26", salvar.call_args_list[0].args[0][0]["data"])
        self.assertFalse(store.relatorio_enviado("2026-12-26"))  # o /relatorio à mão continua livre


if __name__ == "__main__":
    unittest.main()
