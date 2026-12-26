import os
import unittest
from unittest.mock import patch

import buffer_facebook
import facebook


class Resposta:
    def __init__(self, corpo, status=200):
        self._corpo = corpo
        self.status_code = status

    def json(self):
        return self._corpo


class BufferFacebookTest(unittest.TestCase):
    def setUp(self):
        # Banco temporário: sem isso as chamadas simuladas eram contadas no
        # postadas.db real e, após 90 em 24 h, o teste da cota falhava.
        import tempfile
        from pathlib import Path
        import store
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        banco = patch.object(store, "_DB", Path(pasta.name) / "estado.db")
        banco.start()
        self.addCleanup(banco.stop)

    def configuracao(self):
        return patch.dict(os.environ, {
            "BUFFER_API_KEY": "buffer-chave-secreta-comprida",
            "BUFFER_FACEBOOK_CHANNEL_ID": "6aa9c3e5ea19ca0bde4ff5f3",
        }, clear=False)

    def test_publica_card_imediatamente_com_variaveis_graphql(self):
        jpeg = b"\xff\xd8\xffcard"
        with self.configuracao(), \
             patch.object(buffer_facebook.site_publisher,
                          "publicar_imagem_story",
                          return_value="https://canaltabarato.com.br/story-assets/card.jpg"), \
             patch.object(buffer_facebook.site_publisher,
                          "verificar_imagem_publica_story") as verificar, \
             patch.object(buffer_facebook.requests, "post", return_value=Resposta({
                 "data": {"createPost": {"post": {"id": "post_123"}}}
             })) as post:
            post_id = buffer_facebook.publicar("Oferta", jpeg)

        self.assertEqual("post_123", post_id)
        verificar.assert_called_once_with(
            "https://canaltabarato.com.br/story-assets/card.jpg", len(jpeg)
        )
        chamada = post.call_args
        self.assertEqual("https://api.buffer.com", chamada.args[0])
        self.assertEqual("Bearer buffer-chave-secreta-comprida",
                         chamada.kwargs["headers"]["Authorization"])
        entrada = chamada.kwargs["json"]["variables"]["input"]
        self.assertEqual("shareNow", entrada["mode"])
        self.assertEqual("automatic", entrada["schedulingType"])
        self.assertEqual("post", entrada["metadata"]["facebook"]["type"])
        self.assertEqual("6aa9c3e5ea19ca0bde4ff5f3", entrada["channelId"])
        self.assertEqual(
            "https://canaltabarato.com.br/story-assets/card.jpg",
            entrada["assets"][0]["image"]["url"],
        )

    def test_imagem_ilegivel_tenta_foto_do_produto_e_depois_sem_imagem(self):
        ilegivel = Resposta({"data": {"createPost": {
            "message": "Invalid post: Image could not be read from its URL."}}})
        ok = Resposta({"data": {"createPost": {"post": {"id": "post_9"}}}})
        with self.configuracao(), \
             patch.object(buffer_facebook.site_publisher, "publicar_imagem_story",
                          return_value="https://canaltabarato.com.br/story-assets/c.jpg"), \
             patch.object(buffer_facebook.site_publisher, "verificar_imagem_publica_story"), \
             patch.object(buffer_facebook.requests, "post",
                          side_effect=[ilegivel, ilegivel, ok]) as post:
            post_id = buffer_facebook.publicar(
                "Oferta", b"\xff\xd8\xffcard", "https://http2.mlstatic.com/foto.jpg")
        self.assertEqual("post_9", post_id)
        assets = [c.kwargs["json"]["variables"]["input"]["assets"]
                  for c in post.call_args_list]
        self.assertEqual([
            [{"image": {"url": "https://canaltabarato.com.br/story-assets/c.jpg"}}],
            [{"image": {"url": "https://http2.mlstatic.com/foto.jpg"}}],
            [],
        ], assets)

    def test_outra_recusa_do_buffer_nao_e_repetida(self):
        recusa = Resposta({"data": {"createPost": {"message": "Invalid post: text too long"}}})
        with self.configuracao(), \
             patch.object(buffer_facebook.requests, "post", return_value=recusa) as post:
            with self.assertRaisesRegex(RuntimeError, "text too long"):
                buffer_facebook.publicar("Oferta", None, "https://http2.mlstatic.com/f.jpg")
        self.assertEqual(1, post.call_count)

    def test_falha_incerta_nao_e_repetida(self):
        with self.configuracao(), \
             patch.object(buffer_facebook.requests, "post",
                          side_effect=buffer_facebook.requests.ConnectionError()) as post:
            with self.assertRaisesRegex(RuntimeError, "sem confirmação"):
                buffer_facebook.publicar("Oferta", None)
        self.assertEqual(1, post.call_count)

    def test_erro_graphql_nao_expoe_resposta(self):
        with self.configuracao(), patch.object(
            buffer_facebook.requests, "post",
            return_value=Resposta({"errors": [{"message": "segredo"}]})
        ):
            with self.assertRaisesRegex(RuntimeError, "recusou") as contexto:
                buffer_facebook.publicar("Oferta", None)
        self.assertNotIn("segredo", str(contexto.exception))

    def test_erro_tipado_e_sanitizado_para_diagnostico(self):
        with self.configuracao(), patch.object(
            buffer_facebook.requests, "post",
            return_value=Resposta({
                "data": {"createPost": {
                    "message": "campo inválido buffer-chave-secreta-comprida"
                }}
            })
        ):
            with self.assertRaisesRegex(RuntimeError, "campo inválido") as contexto:
                buffer_facebook.publicar("Oferta", None)
        self.assertNotIn("buffer-chave-secreta-comprida", str(contexto.exception))

    def test_configuracao_exige_id_de_canal_valido(self):
        with patch.dict(os.environ, {
            "BUFFER_API_KEY": "buffer-chave-secreta-comprida",
            "BUFFER_FACEBOOK_CHANNEL_ID": "invalido",
        }, clear=False):
            self.assertFalse(buffer_facebook.esta_configurado())

    def test_facebook_prefere_buffer_sem_chamar_api_direta_da_meta(self):
        oferta = {"fonte": "Shopee", "productName": "Produto", "price": 50}
        with patch.object(facebook.config, "FACEBOOK_ATIVO", True), \
             patch.object(facebook.buffer_facebook, "esta_configurado",
                          return_value=True), \
             patch.object(facebook.buffer_facebook, "publicar_confirmado") as publicar, \
             patch.object(facebook, "_publicar") as publicar_meta:
            facebook.postar(oferta, "https://oferta.test/comprar")
        publicar.assert_called_once()
        publicar_meta.assert_not_called()

    def test_post_em_fila_nao_e_contado_como_entregue_nem_duplicado(self):
        import tempfile
        from pathlib import Path
        import store
        with tempfile.TemporaryDirectory() as pasta, \
             patch.object(store, "_DB", Path(pasta) / "estado.db"), \
             patch.object(buffer_facebook, "consultar_status", return_value="scheduled"), \
             patch.object(buffer_facebook.time, "sleep"):
            criar = unittest.mock.Mock(return_value="post_123")
            for _ in range(2):
                with self.assertRaisesRegex(RuntimeError, "scheduled"):
                    buffer_facebook.publicar_confirmado("oferta-1", "Facebook", criar)
            criar.assert_called_once()

    def test_post_enviando_conta_como_entregue_com_uma_consulta(self):
        import tempfile
        from pathlib import Path
        import store
        with tempfile.TemporaryDirectory() as pasta, \
             patch.object(store, "_DB", Path(pasta) / "estado.db"), \
             patch.object(buffer_facebook, "consultar_status",
                          side_effect=["sending"]) as consultar, \
             patch.object(buffer_facebook.time, "sleep") as esperar:
            criar = unittest.mock.Mock(return_value="post_123")
            self.assertEqual("post_123", buffer_facebook.publicar_confirmado(
                "oferta-1", "Facebook", criar))
        # Uma espera e uma consulta: insistir gastava a cota diária do Buffer.
        self.assertEqual([6], [c.args[0] for c in esperar.call_args_list])
        consultar.assert_called_once()

    def test_post_em_erro_e_retentado_no_mesmo_id_apos_24_horas(self):
        import tempfile
        from pathlib import Path
        import store
        with tempfile.TemporaryDirectory() as pasta, \
             patch.object(store, "_DB", Path(pasta) / "estado.db"), \
             patch.object(buffer_facebook.time, "time", return_value=200000):
            store.registrar_buffer_post("oferta-1", "Facebook", "post_123")
            with store._conn() as con:
                con.execute("UPDATE buffer_posts SET criado_em=100000")
            criar = unittest.mock.Mock()
            with patch.object(buffer_facebook, "consultar_status",
                              side_effect=["error"]), \
                 patch.object(buffer_facebook, "retentar_post_com_erro") as retentar:
                # O reenvio é confirmado na rodada seguinte, sem gastar outra consulta agora.
                with self.assertRaises(RuntimeError):
                    buffer_facebook.publicar_confirmado("oferta-1", "Facebook", criar)
            criar.assert_not_called()
            retentar.assert_called_once_with("post_123", None)
            self.assertEqual(200000, store.buffer_post_info("oferta-1", "Facebook")[2])

    def test_429_pausa_o_buffer_e_cota_diaria_bloqueia_novas_chamadas(self):
        import tempfile
        from pathlib import Path
        import store
        resposta = unittest.mock.Mock(status_code=429, headers={})
        resposta.json.return_value = {"errors": [{"message": "Rate limit exceeded", "extensions": {
            "code": "RATE_LIMIT_EXCEEDED", "window": "24h"}}]}
        with tempfile.TemporaryDirectory() as pasta, \
             patch.object(store, "_DB", Path(pasta) / "estado.db"), \
             patch.object(buffer_facebook.config, "BUFFER_MAX_CHAMADAS_DIA", 5), \
             patch.object(buffer_facebook.time, "time", return_value=1_043_200), \
             patch.object(buffer_facebook.requests, "post", return_value=resposta) as post:
            self.assertTrue(buffer_facebook.pode_chamar())
            with self.assertRaises(buffer_facebook.BufferSemCota):
                buffer_facebook.consultar_status("post_1", "x" * 30)
            # Janela de 24 h: pausa um dia e não chama mais o Buffer até lá.
            self.assertEqual(1_043_200 + 86400, buffer_facebook.pausado_ate())
            self.assertFalse(buffer_facebook.pode_chamar())
            with self.assertRaises(buffer_facebook.BufferSemCota):
                buffer_facebook.consultar_status("post_1", "x" * 30)
            self.assertEqual(1, post.call_count)
            store._definir_estado("buffer_pausado_ate", 0)
            # Cota: 1 chamada feita + 3 previstas cabe em 5; com mais uma, não.
            self.assertTrue(buffer_facebook.pode_chamar(4))
            self.assertFalse(buffer_facebook.pode_chamar(5))

    def test_manha_e_tarde_deixam_parte_da_cota_para_a_noite(self):
        import tempfile
        from datetime import datetime
        from pathlib import Path
        from zoneinfo import ZoneInfo
        import store
        fuso = ZoneInfo("America/Sao_Paulo")
        tarde = datetime(2026, 12, 8, 15, 0, tzinfo=fuso).timestamp()
        noite = datetime(2026, 12, 8, 19, 0, tzinfo=fuso).timestamp()
        with tempfile.TemporaryDirectory() as pasta, \
             patch.object(store, "_DB", Path(pasta) / "estado.db"), \
             patch.object(buffer_facebook.config, "BUFFER_MAX_CHAMADAS_DIA", 40):
            # 16 chamadas hoje de manhã: 16 + 3 passa de 45% de 40 (18).
            store._definir_estado("buffer_chamadas_24h", ",".join(
                str(int(tarde - 3600 * 5 + i * 60)) for i in range(16)))
            self.assertFalse(buffer_facebook.pode_chamar(3, tarde))
            self.assertTrue(buffer_facebook.pode_chamar(2, tarde))
            # À noite vale o teto inteiro de 24 h.
            self.assertTrue(buffer_facebook.pode_chamar(24, noite))
            self.assertFalse(buffer_facebook.pode_chamar(25, noite))
            self.assertEqual(f"{noite:.0f}", store._estado("buffer_sem_cota:2026-12-08"))
            # Chamadas de ontem à noite não contam para a reserva de hoje.
            store._definir_estado("buffer_chamadas_24h", ",".join(
                str(int(tarde - 3600 * 17 + i * 60)) for i in range(20)))
            self.assertTrue(buffer_facebook.pode_chamar(3, tarde))

    def test_saldo_mensal_do_buffer_reparte_o_teto_de_24h(self):
        import tempfile
        from pathlib import Path
        import store
        agora = 2_000_000_000
        with tempfile.TemporaryDirectory() as pasta, \
             patch.object(store, "_DB", Path(pasta) / "estado.db"), \
             patch.object(buffer_facebook.config, "BUFFER_MAX_CHAMADAS_DIA", 90):
            # Sem leitura do Buffer vale o teto fixo.
            self.assertEqual(90, buffer_facebook.limite_diario(agora))
            # Cabeçalho da janela de 15 min (limite 100) não mexe no teto.
            buffer_facebook._registrar_limite(
                {"RateLimit-Limit": "100", "RateLimit-Remaining": "3"}, agora)
            self.assertEqual(90, buffer_facebook.limite_diario(agora))
            # 300 restantes e 10 dias até renovar: 30 por dia.
            buffer_facebook._registrar_limite({
                "RateLimit-Limit": "3000", "RateLimit-Remaining": "300",
                "RateLimit-Reset": str(10 * 86400)}, agora)
            self.assertEqual(30, buffer_facebook.limite_diario(agora))
            self.assertTrue(buffer_facebook.pode_chamar(30, agora))
            self.assertFalse(buffer_facebook.pode_chamar(31, agora))
            # Saldo folgado não passa do teto fixo.
            buffer_facebook._registrar_limite({
                "RateLimit-Limit": "3000", "RateLimit-Remaining": "2900",
                "RateLimit-Reset": str(agora + 20 * 86400)}, agora)
            self.assertEqual(90, buffer_facebook.limite_diario(agora))
            # Depois da renovação volta ao teto fixo.
            self.assertEqual(90, buffer_facebook.limite_diario(agora + 21 * 86400))


class ConferenciaEmGrupoTest(unittest.TestCase):
    """X: um pedido confere vários posts, em vez de um pedido por post."""
    AGORA = 1_900_000_000

    def setUp(self):
        import tempfile
        from pathlib import Path
        import store
        self.store = store
        self.tmp = tempfile.TemporaryDirectory()
        self.pedidos, self.estados = [], {}
        self.relogio = self.AGORA
        self.patches = [
            patch.object(store, "_DB", Path(self.tmp.name) / "estado.db"),
            patch.object(buffer_facebook.config, "BUFFER_MAX_CHAMADAS_DIA", 90),
            patch.object(buffer_facebook, "FRACAO_ATE_18H", 1),
            patch.object(buffer_facebook.time, "time", side_effect=lambda: self.relogio),
            patch.object(buffer_facebook.time, "sleep"),
            patch.object(buffer_facebook.requests, "post", side_effect=self._buffer),
            patch("builtins.print"),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def _buffer(self, _url, json=None, **_):
        self.pedidos.append(json)
        if "BufferPosts" in json["query"]:
            return Resposta({"data": {
                f"p{chave[1:]}": ({"id": v["id"], "status": self.estados[v["id"]]}
                                  if v["id"] in self.estados else None)
                for chave, v in json["variables"].items()}})
        return Resposta({"data": {"editPost": {"post": {"id": json["variables"]["input"]["id"]}}}})

    def _postar(self, *ids):
        for i in ids:
            buffer_facebook.publicar_confirmado(f"oferta-{i}", "X", lambda i=i: f"post_{i}", "x" * 30)

    def _conferir(self, depois=0):
        self.relogio = self.AGORA + depois
        return buffer_facebook.conferir_entregas("x" * 30)

    def test_quatro_posts_gastam_uma_conferencia(self):
        self._postar(1, 2, 3)
        self.assertEqual([], self._conferir(600))
        self.assertEqual([], self.pedidos)             # poucos e recentes: espera
        self._postar(4)
        self.estados = {f"post_{i}": "sent" for i in (1, 2, 3, 4)}
        self.assertEqual([], self._conferir(900))
        self.assertEqual(1, len(self.pedidos))
        self.assertEqual(4, len(self.pedidos[0]["variables"]))
        self.assertEqual(1, len(buffer_facebook._chamadas_recentes(self.relogio)))
        self.assertEqual([], self._conferir(9 * 3600))  # nada mais a conferir
        self.assertEqual(1, len(self.pedidos))

    def test_post_sozinho_e_conferido_depois_de_duas_horas(self):
        self._postar(1)
        self.estados = {"post_1": "sent"}
        self._conferir(3600)
        self.assertEqual([], self.pedidos)
        self._conferir(2 * 3600)
        self.assertEqual(1, len(self.pedidos))

    def test_erro_e_reenviado_uma_vez_no_mesmo_post_e_depois_avisa(self):
        self._postar(1, 2, 3, 4)
        self.estados = {"post_1": "error", "post_2": "sent", "post_3": "sending"}   # o 4 foi apagado
        self.assertEqual([], self._conferir(600))
        self.assertEqual(2, len(self.pedidos))          # conferência e um reenvio
        self.assertEqual("post_1", self.pedidos[1]["variables"]["input"]["id"])
        self.assertEqual([], self._conferir(700))
        self.assertEqual(2, len(self.pedidos))          # espera antes de perguntar de novo
        self.estados["post_3"] = "sent"
        self.assertEqual([("oferta-1", "X")], self._conferir(2 * 3600))
        self.assertEqual(3, len(self.pedidos))
        self.assertEqual([], buffer_facebook._a_conferir()["posts"])

    def test_oferta_velha_nao_e_reenviada(self):
        self._postar(1)
        self.estados = {"post_1": "error"}
        self.assertEqual([("oferta-1", "X")], self._conferir(6 * 3600))
        self.assertEqual(1, len(self.pedidos))

    def test_falha_na_conferencia_guarda_os_posts_e_espera(self):
        self._postar(1, 2, 3, 4)
        with self.assertRaisesRegex(RuntimeError, "conferência"):
            self._conferir(600)                         # nenhum estado conhecido
        self.assertEqual(4, len(buffer_facebook._a_conferir()["posts"]))
        self._conferir(1200)
        self.assertEqual(1, len(self.pedidos))
        self.estados = {f"post_{i}": "sent" for i in (1, 2, 3, 4)}
        self._conferir(600 + 1800)
        self.assertEqual([], buffer_facebook._a_conferir()["posts"])


if __name__ == "__main__":
    unittest.main()
