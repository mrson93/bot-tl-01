import os
import tempfile
import unittest
from datetime import datetime
from unittest.mock import Mock, patch

import bluesky
import bluesky_fila as fila
import main
import store


def hora(h, minuto=0, dia=22):
    return datetime(2026, 12, dia, h, minuto, tzinfo=main.FUSO_BRASILIA)


def oferta(oid="shopee_1", **extra):
    return {"oferta_id": oid, "fonte": "Shopee", "productName": "Fone", "price": 50.0,
            "productUrl": "https://shopee.com.br/x", "imageUrl": "https://cf.shopee.com.br/a",
            "_fonte_obj": object(), "_motivo": "inedita", **extra}


class FilaBluesky(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        for remendo in (patch.object(store, "_DB", os.path.join(pasta.name, "b.db")),
                        patch.object(main.config, "BLUESKY_HORARIOS_ATIVO", True),
                        patch.object(main.config, "BLUESKY_HORAS_FORTES", [8, 9, 19, 20, 21, 22, 23]),
                        patch.object(main.config, "BLUESKY_MIN_POSTS_DIA", 41)):
            remendo.start()
            self.addCleanup(remendo.stop)
        for n in range(1, 41):
            store.registrar_nota_publicada(n)

    def ritmo(self, posts):
        return patch.object(store, "posts_canal_hoje", return_value=posts)

    def test_hora_fraca_segura_so_a_metade_pior(self):
        with self.ritmo(20):
            self.assertTrue(fila.segurar(oferta(), 10, agora=hora(14)))
            self.assertFalse(fila.segurar(oferta("b"), 35, agora=hora(14)))
            self.assertFalse(fila.segurar(oferta("c"), 10, agora=hora(20)))
            self.assertFalse(fila.segurar(oferta("d"), 10, restante=3600, agora=hora(14)))
        self.assertEqual(["shopee_1"], [o["oferta_id"] for o in fila.esperando(hora(15))])
        self.assertNotIn("_fonte_obj", fila.esperando(hora(15))[0])

    def test_dia_fraco_nao_segura_nada(self):
        with self.ritmo(5):
            self.assertFalse(fila.segurar(oferta(), 10, agora=hora(16)))

    def test_desligado_ou_sem_historico_publica_tudo(self):
        with self.ritmo(30):
            with patch.object(main.config, "BLUESKY_HORARIOS_ATIVO", False):
                self.assertFalse(fila.segurar(oferta(), 1, agora=hora(14)))
            with patch.object(store, "notas_publicadas", return_value=[50.0] * 5):
                self.assertFalse(fila.segurar(oferta(), 1, agora=hora(14)))

    def test_vencida_sai_da_fila_mas_nao_vira_pendente(self):
        with self.ritmo(30):
            fila.segurar(oferta(), 1, agora=hora(10))
        self.assertEqual([], fila.esperando(hora(23)))
        self.assertIn("shopee_1", fila.ids_retidos(hora(23)))

    def test_libera_uma_por_rodada_e_duas_com_fila_cheia(self):
        with self.ritmo(30):
            for i in range(10):
                fila.segurar(oferta(f"s{i}"), i, agora=hora(15))
        self.assertEqual(0, fila.quantas_liberar(hora(16)))
        self.assertEqual(1, fila.quantas_liberar(hora(20)))
        self.assertEqual(2, fila.quantas_liberar(hora(22)))

    def test_libera_a_melhor_com_preco_conferido_so_no_bluesky(self):
        with self.ritmo(30):
            fila.segurar(oferta("ruim"), 1, agora=hora(15))
            fila.segurar(oferta("sumiu"), 9, agora=hora(15))
            fila.segurar(oferta("boa"), 5, agora=hora(15))

        class Loja:
            NOME = "Shopee"

            @staticmethod
            def consultar_produtos(ids):
                return {i: {"price": 49.0, "imageUrl": "https://foto.test",
                            "productUrl": "https://produto.test"}
                        for i in ids if i != "sumiu"}
        # Só a loja é falsa: a conferência real roda e o formato dela é testado.
        with patch.object(main, "canais_ativos", return_value=[bluesky]), \
             patch.object(main, "FONTES", [Loja]), \
             patch.object(main, "motivo_rejeicao_filtro", return_value=None), \
             patch.object(main, "publicar", return_value=1) as publicar:
            self.assertEqual(1, main.liberar_fila_bluesky(hora(20)))
        self.assertEqual("boa", publicar.call_args.args[1]["oferta_id"])
        self.assertEqual(49.0, publicar.call_args.args[1]["price"])
        self.assertEqual("Bluesky", publicar.call_args.kwargs["somente"])
        self.assertEqual(["sumiu", "ruim"], [o["oferta_id"] for o in fila.esperando(hora(20))])

    def _publicar(self, item, somente=None, segura=True):
        class Fonte:
            NOME = "Shopee"

            @staticmethod
            def gerar_link(*args):
                return "https://oferta.test"
        telegram = Mock(NOME="Telegram", TRACKING_ID="t")
        azul = Mock(NOME="Bluesky", TRACKING_ID="b")
        with patch.object(main, "canais_ativos", return_value=[telegram, azul]), \
             patch.object(main, "CANAIS", [telegram, azul]), \
             patch.object(main.bluesky_fila, "segurar", return_value=segura), \
             patch.object(main.shortlinks, "esta_configurado", return_value=False), \
             patch.object(main.site_publisher, "esta_configurado", return_value=True), \
             patch.object(main.site_publisher, "publicar") as site, \
             patch.object(main.monitor, "avisar_falha_total_publicacao"), \
             patch.object(main.idempotencia, "reservar_oferta", return_value=True):
            total = main.publicar(Fonte, item, somente=somente)
        return total, telegram, azul, site

    def test_telegram_e_site_saem_na_hora_e_o_bluesky_espera(self):
        total, telegram, azul, site = self._publicar(oferta())
        self.assertEqual(1, total)
        telegram.postar.assert_called_once()
        azul.postar.assert_not_called()
        site.assert_called_once()

    def test_somente_bluesky_nao_repete_telegram_nem_site(self):
        total, telegram, azul, site = self._publicar(oferta(), somente="Bluesky")
        self.assertEqual(1, total)
        telegram.postar.assert_not_called()
        azul.postar.assert_called_once()
        site.assert_not_called()

    def test_complemento_de_outra_rede_nao_fura_a_espera(self):
        with patch.object(main.bluesky_fila, "ids_retidos", return_value={"shopee_1"}):
            _, _, azul, _ = self._publicar(oferta(_motivo="canal_pendente"), segura=False)
        azul.postar.assert_not_called()

    def test_cupons_do_bluesky_viram_um_resumo_as_19h(self):
        for i in range(7):
            store.salvar_cupom({"id": f"radar_shopee_C{i}", "fonte": "Shopee", "codigo": f"C{i}",
                                "condicao": "R$ 20 OFF", "destino": "https://canaltabarato.com.br/cupom/x"})
        azul = Mock(NOME="Bluesky", TRACKING_ID="")
        with patch.object(main, "canais_ativos", return_value=[azul]), \
             patch.object(main.config, "BLUESKY_RESUMO_CUPONS_HORAS", [19]), \
             patch.object(main.site_publisher, "_api_path", side_effect=lambda c: "https://canaltabarato.com.br" + c):
            self.assertEqual(0, main.enviar_resumo_cupons_redes(hora(12)))
            self.assertEqual(1, main.enviar_resumo_cupons_redes(hora(19)))
            self.assertEqual(0, main.enviar_resumo_cupons_redes(hora(19, 30)))
        azul.postar_resumo_cupons.assert_called_once()

    def test_resumo_cabe_em_300_com_link_e_idioma(self):
        cupons = [{"id": f"c{i}", "fonte": "Mercado Livre", "codigo": "",
                   "titulo": f"R$ {i}00 OFF em Smartphones e Celulares",
                   "condicao": "Compra mínima R$ 1.999 · Limite de R$ 300"} for i in range(1, 7)]
        resposta = Mock(status_code=200)
        with patch.object(bluesky, "_sessao", return_value={"accessJwt": "j", "did": "d"}), \
             patch.object(bluesky, "_upload_imagem", return_value={
                 "image": {"b": 1}, "aspectRatio": {"width": 4, "height": 3}}), \
             patch.object(bluesky.requests, "post", return_value=resposta) as post:
            bluesky.postar_resumo_cupons(cupons, "https://canaltabarato.com.br/cupons", "x")
        registro = post.call_args.kwargs["json"]["record"]
        self.assertLessEqual(len(registro["text"]), 300)
        self.assertEqual(["pt"], registro["langs"])
        faixa = registro["facets"][0]["index"]
        self.assertEqual("https://canaltabarato.com.br/cupons?c=bsky",
                         registro["text"].encode()[faixa["byteStart"]:faixa["byteEnd"]].decode())
        self.assertEqual([{"alt": "Cupons do momento", "image": {"b": 1},
                           "aspectRatio": {"width": 4, "height": 3}}], registro["embed"]["images"])


if __name__ == "__main__":
    unittest.main()
