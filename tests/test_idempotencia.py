import json
import os
import unittest
from unittest.mock import Mock, patch

import idempotencia


class IdempotenciaTest(unittest.TestCase):
    def _sessao(self, valor=None):
        sessao = Mock()
        resposta = Mock(status_code=200)
        resposta.json.return_value = {"body": json.dumps(valor or {
            "v": 1, "ofertas": {}, "bom_dia": {},
        })}
        resposta.raise_for_status.return_value = None
        sessao.get.return_value = resposta
        sessao.patch.return_value = Mock(status_code=204)
        sessao.patch.return_value.raise_for_status.return_value = None
        return sessao

    def _ambiente(self):
        return patch.dict(os.environ, {
            "GITHUB_REPOSITORY": "dono/repo", "GH_TOKEN": "segredo",
            "IDEMPOTENCIA_REMOTA_ATIVA": "true",
            "BOT_JOURNAL_ISSUE": "1",
        }, clear=False)

    def test_reserva_antes_da_publicacao_e_recusa_repeticao(self):
        inicial = {"v": 1, "ofertas": {}, "bom_dia": {}}
        sessao = self._sessao(inicial)
        with self._ambiente(), patch.object(idempotencia.time, "time", return_value=123):
            self.assertTrue(idempotencia.reservar_oferta(
                "produto", "Telegram", 49.9, "Shopee", sessao
            ))
        salvo = json.loads(sessao.patch.call_args.kwargs["json"]["body"])
        sessao = self._sessao(salvo)
        with self._ambiente():
            self.assertFalse(idempotencia.reservar_oferta(
                "produto", "Telegram", 49.9, "Shopee", sessao
            ))
        sessao.patch.assert_not_called()

    def test_liberar_desfaz_a_reserva_do_canal_que_recusou(self):
        diario = {"v": 1, "ofertas": {}, "bom_dia": {}}
        sessao = self._sessao(diario)
        with self._ambiente():
            idempotencia.reservar_oferta("produto", "X", 50, "Shopee", sessao)
            salvo = json.loads(sessao.patch.call_args.kwargs["json"]["body"])
            sessao = self._sessao(salvo)
            self.assertTrue(idempotencia.liberar_oferta("produto", "X", "Shopee", sessao))
            salvo = json.loads(sessao.patch.call_args.kwargs["json"]["body"])
            self.assertEqual({}, salvo["ofertas"])
            # Liberada, a próxima rodada consegue reservar e publicar de novo.
            self.assertTrue(idempotencia.reservar_oferta(
                "produto", "X", 50, "Shopee", self._sessao(salvo)))
            sessao = self._sessao(salvo)
            self.assertFalse(idempotencia.liberar_oferta("produto", "X", "Shopee", sessao))
            sessao.patch.assert_not_called()

    def test_repostagem_passa_por_reserva_antiga_mas_nao_pela_de_hoje(self):
        dia = 86400
        antigo = {"v": 1, "ofertas": {}, "bom_dia": {}}
        sessao = self._sessao(antigo)
        with self._ambiente(), patch.object(idempotencia.time, "time", return_value=10 * dia):
            idempotencia.reservar_oferta("produto", "Telegram", 100, "Shopee", sessao)
        salvo = json.loads(sessao.patch.call_args.kwargs["json"]["body"])
        with self._ambiente(), patch.object(idempotencia.time, "time", return_value=12 * dia):
            # Sem ser repostagem, a reserva antiga continua valendo.
            self.assertFalse(idempotencia.reservar_oferta(
                "produto", "Telegram", 80, "Shopee", self._sessao(salvo)))
            sessao = self._sessao(salvo)
            self.assertTrue(idempotencia.reservar_oferta(
                "produto", "Telegram", 80, "Shopee", sessao, repostar=True))
            salvo = json.loads(sessao.patch.call_args.kwargs["json"]["body"])
            item = next(iter(salvo["ofertas"].values()))
            self.assertEqual((["Telegram"], 80.0, 12 * dia), (item["c"], item["p"], item["o"]))
            # A própria repostagem também sai uma vez só.
            self.assertFalse(idempotencia.reservar_oferta(
                "produto", "Telegram", 80, "Shopee", self._sessao(salvo), repostar=True))

    def test_repostagem_vale_para_todas_mesmo_se_a_primeira_rede_tinha_ficado_fora(self):
        # 01/01/2027: saiu no Telegram pela primeira vez e o Bluesky e os Stories foram barrados.
        dia = 86400
        salvo = {"v": 1, "ofertas": {idempotencia._chave("produto", "Shopee"): {
            "i": "produto", "f": "Shopee", "p": 100, "t": 3 * dia, "o": 3 * dia,
            "c": ["Bluesky", "Instagram Stories", "Site"]}}, "bom_dia": {}}
        with self._ambiente(), patch.object(idempotencia.time, "time", return_value=12 * dia):
            for canal in ("Telegram", "Bluesky", "Instagram Stories", "Site"):
                sessao = self._sessao(salvo)
                self.assertTrue(idempotencia.reservar_oferta(
                    "produto", canal, 80, "Shopee", sessao, repostar=True), canal)
                salvo = json.loads(sessao.patch.call_args.kwargs["json"]["body"])
            item = next(iter(salvo["ofertas"].values()))
            self.assertEqual((["Telegram", "Bluesky", "Instagram Stories", "Site"], 12 * dia),
                             (item["c"], item["o"]))
            for canal in item["c"]:
                self.assertFalse(idempotencia.reservar_oferta(
                    "produto", canal, 80, "Shopee", self._sessao(salvo), repostar=True), canal)
            # Completar uma rede que faltou não é repostagem: as outras seguem reservadas.
            self.assertTrue(idempotencia.reservar_oferta("produto", "X", 80, "Shopee", self._sessao(salvo)))

    def test_sincroniza_reservas_no_sqlite_local(self):
        diario = {"v": 1, "ofertas": {"x": {
            "i": "produto", "f": "Amazon", "p": 100, "t": 123,
            "c": ["Telegram", "X"],
        }}, "bom_dia": {"2026-09-21": ["Telegram"]}}
        sessao = self._sessao(diario)
        with self._ambiente(), \
             patch.object(idempotencia.store, "registrar_entrega") as entrega, \
             patch.object(idempotencia.store, "marcar_postada") as postada, \
             patch.object(idempotencia.store, "marcar_bom_dia_enviado") as bom_dia:
            self.assertEqual(2, idempotencia.sincronizar(sessao))
        self.assertEqual(2, entrega.call_count)
        postada.assert_called_once_with(
            "produto", preco=100.0, fonte="Amazon", agora=123,
            titulo=None, categoria=None, loja=None,
        )
        bom_dia.assert_called_once_with("2026-09-21", "Telegram")

    def test_sincronizar_de_novo_nao_duplica_o_log_de_entregas(self):
        import tempfile
        from pathlib import Path
        diario = {"v": 1, "ofertas": {"x": {
            "i": "produto", "f": "Amazon", "p": 100, "t": 123, "o": 100,
            "c": ["Telegram", "X"],
        }}, "bom_dia": {}}
        store = idempotencia.store
        with tempfile.TemporaryDirectory() as pasta, self._ambiente(), \
             patch.object(store, "_DB", Path(pasta) / "estado.db"):
            self.assertEqual(2, idempotencia.sincronizar(self._sessao(diario)))
            # Rodadas seguintes encontram tudo no SQLite e não regravam nada.
            self.assertEqual(0, idempotencia.sincronizar(self._sessao(diario)))
            self.assertEqual(0, idempotencia.sincronizar(self._sessao(diario)))
            linhas = store.resumo_periodo(0, 1000)
            self.assertEqual(100, store.quando_postada("produto"))
        self.assertEqual([1, 1], sorted(qtd for _, _, _, qtd in linhas))

    def test_falha_sem_resposta_vira_sem_confirmacao_e_nao_publicada(self):
        import tempfile
        from pathlib import Path
        # O Bluesky reservou depois da falha do X: "t" é dele, "o" é a 1ª reserva.
        diario = {"v": 1, "ofertas": {"x": {
            "i": "produto", "f": "Amazon", "p": 100, "t": 130, "o": 100,
            "c": ["Telegram", "X", "Bluesky"],
        }}, "bom_dia": {}}
        store = idempotencia.store
        with tempfile.TemporaryDirectory() as pasta, self._ambiente(), \
             patch.object(store, "_DB", Path(pasta) / "estado.db"):
            store.registrar_entrega("produto", "Telegram", True, 100, "Amazon", agora=110)
            store.registrar_entrega("produto", "X", False, 100, "Amazon", "sem resposta", agora=120)
            self.assertEqual(2, idempotencia.sincronizar(self._sessao(diario)))
            self.assertEqual(0, idempotencia.sincronizar(self._sessao(diario)))
            self.assertEqual({"X": 1}, store.sem_confirmacao(0, 1000))
            # O Bluesky não tem falha anotada: publicou e só o registro local se perdeu.
            self.assertEqual([("Bluesky", 1, "Amazon", 1), ("Telegram", 1, "Amazon", 1)],
                             sorted(store.resumo_periodo(0, 1000)))
            # Segue sem repetir o post e gastando a cota do canal.
            self.assertFalse(store.canal_pendente("produto", "X"))
            self.assertEqual(1, store.posts_canal_desde("X", 0))

    def test_falha_antiga_nao_marca_a_repostagem(self):
        import tempfile
        from pathlib import Path
        diario = {"v": 1, "ofertas": {"x": {
            "i": "produto", "f": "Amazon", "p": 80, "t": 900, "o": 900, "c": ["X"],
        }}, "bom_dia": {}}
        store = idempotencia.store
        with tempfile.TemporaryDirectory() as pasta, self._ambiente(), \
             patch.object(store, "_DB", Path(pasta) / "estado.db"):
            store.registrar_entrega("produto", "X", False, 100, "Amazon", "recusou", agora=120)
            idempotencia.sincronizar(self._sessao(diario))
            self.assertEqual({}, store.sem_confirmacao(0, 1000))
            self.assertIn(("X", 1, "Amazon", 1), store.resumo_periodo(0, 1000))

    def test_completar_canal_depois_nao_traz_a_oferta_para_o_turno_atual(self):
        inicial = {"v": 1, "ofertas": {}, "bom_dia": {}}
        sessao = self._sessao(inicial)
        with self._ambiente(), patch.object(idempotencia.time, "time", return_value=100):
            idempotencia.reservar_oferta("produto", "Telegram", 50, "Shopee", sessao)
        salvo = json.loads(sessao.patch.call_args.kwargs["json"]["body"])
        sessao = self._sessao(salvo)
        with self._ambiente(), patch.object(idempotencia.time, "time", return_value=9000):
            idempotencia.reservar_oferta("produto", "X", 50, "Shopee", sessao)
        salvo = json.loads(sessao.patch.call_args.kwargs["json"]["body"])
        item = next(iter(salvo["ofertas"].values()))
        self.assertEqual((9000, 100), (item["t"], item["o"]))
        with self._ambiente(), \
             patch.object(idempotencia.store, "registrar_entrega"), \
             patch.object(idempotencia.store, "marcar_postada") as postada:
            idempotencia.sincronizar(self._sessao(salvo))
        self.assertEqual(100, postada.call_args.kwargs["agora"])

    def test_diario_preserva_metadados_para_variedade_entre_execucoes(self):
        inicial = {"v": 1, "ofertas": {}, "bom_dia": {}}
        sessao = self._sessao(inicial)
        oferta = {"productName": "Creatina monohidratada 1kg",
                  "categoria": "esporte", "shopName": "Loja Fitness"}
        with self._ambiente(), patch.object(idempotencia.time, "time", return_value=123):
            self.assertTrue(idempotencia.reservar_oferta(
                "produto", "Telegram", 49.9, "Shopee", sessao, oferta=oferta
            ))
        salvo = json.loads(sessao.patch.call_args.kwargs["json"]["body"])
        item = next(iter(salvo["ofertas"].values()))
        self.assertEqual("Creatina monohidratada 1kg", item["n"])
        self.assertEqual("esporte", item["g"])
        self.assertEqual("Loja Fitness", item["l"])

    def test_compacta_por_tamanho_e_preserva_reserva_mais_recente(self):
        ofertas = {
            str(indice): {"i": f"produto-{indice}", "f": "Shopee", "p": 10,
                          "t": indice, "c": ["Telegram", "Bluesky", "Site"],
                          "n": "Produto com nome grande " * 8,
                          "g": "eletronicos", "l": "Loja com nome grande"}
            for indice in range(180)
        }
        sessao = self._sessao({"v": 1, "ofertas": ofertas, "bom_dia": {}})
        with self._ambiente(), patch.object(idempotencia.time, "time", return_value=999):
            self.assertTrue(idempotencia.reservar_oferta(
                "produto-novo", "Telegram", 49.9, "Shopee", sessao,
                oferta={"productName": "Novo"}
            ))
        corpo = sessao.patch.call_args.kwargs["json"]["body"]
        salvo = json.loads(corpo)
        self.assertLessEqual(len(corpo.encode("utf-8")), idempotencia.MAX_BYTES)
        self.assertIn(idempotencia._chave("produto-novo", "Shopee"),
                      salvo["ofertas"])
        self.assertLess(len(salvo["ofertas"]), len(ofertas))

    def test_falha_do_diario_tem_tipo_sistemico(self):
        sessao = self._sessao()
        sessao.get.side_effect = RuntimeError("fora")
        with self._ambiente():
            with self.assertRaisesRegex(idempotencia.DiarioRemotoIndisponivel,
                                        "fora"):
                idempotencia.reservar_oferta(
                    "produto", "Telegram", 49.9, "Shopee", sessao
                )

    def test_actions_falha_fechado_sem_credenciais(self):
        with patch.dict(os.environ, {"IDEMPOTENCIA_REMOTA_ATIVA": "true",
                                     "GITHUB_REPOSITORY": "", "GH_TOKEN": ""}):
            with self.assertRaisesRegex(RuntimeError, "sem credenciais"):
                idempotencia.reservar_bom_dia("2026-09-21", "Telegram")


if __name__ == "__main__":
    unittest.main()
