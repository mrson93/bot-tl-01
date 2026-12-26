import contextlib
import io
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image

import instagram_stories
import story_card


class Resposta:
    def __init__(self, corpo, status=200):
        self._corpo = corpo
        self.status_code = status
        self.text = str(corpo)

    def json(self):
        return self._corpo


class InstagramStoriesTest(unittest.TestCase):
    def configuracao(self):
        return patch.multiple(
            instagram_stories.config,
            INSTAGRAM_STORIES_ATIVO=True,
            INSTAGRAM_USERNAME="ofertascanaltabarato",
            INSTAGRAM_MAX_STORIES_DIA=10,
            INSTAGRAM_DIRECT_ATIVO=True,
            INSTAGRAM_CONTAINER_TENTATIVAS=2,
            FACEBOOK_PAGE_ID="111695315138976",
            FACEBOOK_PAGE_ACCESS_TOKEN="token-meta-secreto",
            FACEBOOK_GRAPH_API_VERSION="v26.0",
            SITE_ATIVO=True,
            SITE_API_URL="https://canaltabarato.pages.dev/api/publish",
            SITE_API_TOKEN="token-site-secreto",
            HTTP_MAX_TENTATIVAS=1,
        )

    def _diagnosticar(self, respostas):
        saida = io.StringIO()
        with self.configuracao(), contextlib.redirect_stdout(saida), \
             patch.object(instagram_stories.requests, "get", side_effect=respostas) as get, \
             patch.object(instagram_stories.requests, "post") as post:
            ok = instagram_stories.diagnosticar_direct(agora=1797900000)
        post.assert_not_called()
        return ok, saida.getvalue(), get

    def test_diagnostico_do_direct_so_conta_e_nao_expoe_dados(self):
        quando = datetime.fromtimestamp(
            1797899000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+0000")
        antiga = "2020-01-01T00:00:00+0000"
        conta = {"id": "17841435020643780", "username": "ofertascanaltabarato"}
        pessoa = {"id": "998877", "username": "fulana_teste"}
        mensagens = [
            {"id": "m1", "created_time": quando, "from": pessoa, "message": "Quero!",
             "story": {"reply_to": {"id": "17900000000000001", "link": "x"}}},
            {"id": "m2", "created_time": quando, "from": conta, "message": "quero"},
            {"id": "m3", "created_time": antiga, "from": pessoa, "message": "quero"},
        ]
        ok, texto, get = self._diagnosticar([
            Resposta({"instagram_business_account": {"id": conta["id"]}}),
            Resposta(conta),
            Resposta({"error": {"message": "nonexisting field (story)"}}, 400),
            Resposta({"data": [{"id": "c1", "messages": {"data": mensagens}}]}),
            Resposta({"data": [{"id": "17900000000000001"}]}),
        ])
        self.assertTrue(ok)
        self.assertIn("1 conversa(s)", texto)
        self.assertIn("1 mensagem(ns) recebida(s), 1 com QUERO, "
                      "1 resposta(s) a Story e 1 ligada(s)", texto)
        for privado in ("fulana_teste", "998877", "Quero!", "m1"):
            self.assertNotIn(privado, texto)
        self.assertEqual(get.call_count, 5)

    def test_diagnostico_do_direct_informa_recusa_sem_token(self):
        ok, texto, _ = self._diagnosticar([
            Resposta({"instagram_business_account": {"id": "17841435020643780"}}),
            Resposta({"id": "17841435020643780", "username": "ofertascanaltabarato"}),
            Resposta({"error": {"message": "sem acesso token-meta-secreto"}}, 403),
        ])
        self.assertFalse(ok)
        self.assertIn("recusou a leitura", texto)
        self.assertNotIn("token-meta-secreto", texto)

    def test_publica_story_na_conta_profissional_vinculada(self):
        gets = [
            Resposta({"instagram_business_account": {"id": "17841435020643780"}}),
            Resposta({"id": "17841435020643780", "username": "ofertascanaltabarato"}),
            Resposta({"id": "18000000000000001", "status_code": "FINISHED"}),
        ]
        posts = [
            Resposta({"success": True}),
            Resposta({"id": "18000000000000001"}),
            Resposta({"id": "17900000000000001"}),
        ]
        with self.configuracao(), \
             patch.object(instagram_stories.requests, "get", side_effect=gets) as get, \
             patch.object(instagram_stories.requests, "post", side_effect=posts) as post, \
             patch.object(instagram_stories.story_card, "gerar", return_value=b"jpeg") as gerar, \
             patch.object(instagram_stories.site_publisher, "reservar_numero_story",
                          return_value=237), \
             patch.object(instagram_stories.site_publisher, "publicar_imagem_story",
                          return_value="https://canaltabarato.pages.dev/story-assets/a.jpg"), \
             patch.object(instagram_stories.site_publisher, "verificar_imagem_publica_story"), \
             patch.object(instagram_stories.site_publisher, "registrar_story_instagram") as registrar, \
             patch.object(instagram_stories.time, "sleep"):
            instagram_stories.postar(
                {"productName": "Panela", "price": 79.9},
                "https://s.shopee.com.br/link-instagram",
            )

        self.assertEqual(3, get.call_count)
        self.assertEqual(3, post.call_count)
        assinar, criar, publicar = post.call_args_list
        self.assertTrue(assinar.args[0].endswith("/111695315138976/subscribed_apps"))
        self.assertEqual(
            "messages,messaging_postbacks",
            assinar.kwargs["data"]["subscribed_fields"],
        )
        self.assertEqual(
            "Bearer token-meta-secreto", assinar.kwargs["headers"]["Authorization"]
        )
        self.assertTrue(criar.args[0].endswith("/17841435020643780/media"))
        self.assertEqual("STORIES", criar.kwargs["data"]["media_type"])
        self.assertTrue(publicar.args[0].endswith("/17841435020643780/media_publish"))
        self.assertEqual("18000000000000001", publicar.kwargs["data"]["creation_id"])
        self.assertEqual(
            "Bearer token-meta-secreto", publicar.kwargs["headers"]["Authorization"]
        )
        # Direct ativo: o cartão chama para responder QUERO.
        self.assertEqual({"direct_ativo": True, "numero": 237}, gerar.call_args.kwargs)
        registrar.assert_called_once()
        self.assertEqual("17900000000000001", registrar.call_args.args[0])

    def test_recusa_conta_vinculada_diferente_da_configurada(self):
        with self.configuracao(), patch.object(
            instagram_stories.requests, "get", side_effect=[
                Resposta({"instagram_business_account": {"id": "17841435020643780"}}),
                Resposta({"id": "17841435020643780", "username": "outra_conta"}),
            ]
        ), patch.object(instagram_stories.requests, "post") as post:
            with self.assertRaisesRegex(RuntimeError, "não é @ofertascanaltabarato"):
                instagram_stories.postar({}, "https://oferta.test/x")
        post.assert_not_called()

    def test_falha_incerta_ao_publicar_nao_tenta_duplicar(self):
        erro = instagram_stories.requests.ConnectionError("token-meta-secreto")
        with self.configuracao(), patch.object(
            instagram_stories.requests, "get", side_effect=[
                Resposta({"instagram_business_account": {"id": "17841435020643780"}}),
                Resposta({"id": "17841435020643780", "username": "ofertascanaltabarato"}),
                Resposta({"status_code": "FINISHED"}),
            ]
        ), patch.object(
            instagram_stories.requests, "post",
            side_effect=[
                Resposta({"success": True}),
                Resposta({"id": "18000000000000001"}),
                erro,
            ],
        ) as post, patch.object(
            instagram_stories.story_card, "gerar", return_value=b"jpeg"
        ), patch.object(
            instagram_stories.site_publisher, "publicar_imagem_story",
            return_value="https://canaltabarato.pages.dev/story-assets/a.jpg",
        ), patch.object(
            instagram_stories.site_publisher, "verificar_imagem_publica_story"
        ), patch.object(instagram_stories.time, "sleep"):
            with self.assertRaises(RuntimeError) as contexto:
                instagram_stories.postar({}, "https://oferta.test/x")
        self.assertEqual(3, post.call_count)
        self.assertNotIn("token-meta-secreto", str(contexto.exception))

    def test_limite_diario_e_configuravel(self):
        with tempfile.TemporaryDirectory() as pasta, self.configuracao(), \
             patch.object(instagram_stories.store, "_DB", Path(pasta) / "estado.db"):
            for indice in range(10):
                instagram_stories.store.registrar_entrega(
                    str(indice), "Instagram Stories", True
                )
            self.assertFalse(instagram_stories.pode_publicar())

    def test_cartao_tem_formato_vertical_sem_qr_code(self):
        link = "https://go.canaltabarato.com.br/a7kp3mq9"
        with patch.object(story_card, "_baixar_imagem", return_value=None):
            conteudo = story_card.gerar(
                {"productName": "Panela elétrica com desconto", "price": 79.9,
                 "priceDiscountRate": 40, "fonte": "Shopee"},
                link,
            )
        imagem = Image.open(io.BytesIO(conteudo))
        self.assertEqual((1080, 1920), imagem.size)
        self.assertLessEqual(len(conteudo), 850_000)
        self.assertEqual(
            "canaltabarato.com.br/a7kp3mq9",
            story_card._link_exibivel(link),
        )

    def test_sem_numero_o_story_sai_com_o_link_inteiro(self):
        with self.configuracao(), patch.object(instagram_stories.time, "sleep"), \
             contextlib.redirect_stdout(io.StringIO()), \
             patch.object(instagram_stories, "_conta_instagram", return_value="1"), \
             patch.object(instagram_stories, "_assinar_webhook_mensagens"), \
             patch.object(instagram_stories, "_aguardar_container"), \
             patch.object(instagram_stories, "_post", return_value={"id": "17900000000000001"}) as post, \
             patch.object(instagram_stories.story_card, "gerar", return_value=b"jpeg") as gerar, \
             patch.multiple(instagram_stories.site_publisher, publicar_imagem_story=Mock(
                 return_value="https://canaltabarato.com.br/a.jpg"),
                 verificar_imagem_publica_story=Mock(), registrar_story_instagram=Mock(),
                 reservar_numero_story=Mock(side_effect=RuntimeError("fora"))):
            instagram_stories.postar({"oferta_id": "x"}, "https://s.shopee.com.br/link")
        self.assertIsNone(gerar.call_args.kwargs["numero"])
        self.assertEqual(2, post.call_count)

    def test_cartao_com_numero_mostra_o_endereco_curto_e_grande(self):
        oferta = {"productName": "Panela", "price": 79.9, "fonte": "Shopee", "precoNoPix": True}
        for direct, titulo in ((True, "Digite no navegador ou responda QUERO"),
                               (False, "Digite no navegador")):
            with patch.object(story_card, "_baixar_imagem", return_value=None), \
                 patch.object(story_card.design, "centro_junto",
                              wraps=story_card.design.centro_junto) as escrever:
                arte = story_card.gerar(oferta, "https://go.canaltabarato.com.br/a7kp3mq9",
                                        direct_ativo=direct, numero=237)
            textos = {c.args[2]: c.args[3].size for c in escrever.call_args_list}
            self.assertGreaterEqual(textos["canaltabarato.com.br/237"], 56)
            endereco = next(c for c in escrever.call_args_list
                            if c.args[2] == "canaltabarato.com.br/237")
            self.assertLessEqual(story_card.design.largura_junta(
                endereco.args[2], endereco.args[3], endereco.args[5]), 740)
            self.assertIn(titulo, textos)
            self.assertIn("Preço no Pix", textos)
            self.assertTrue(any(texto.startswith("#ad · preço de ") for texto in textos))
            self.assertNotIn("a7kp3mq9", " ".join(textos))
            self.assertEqual((1080, 1920), Image.open(io.BytesIO(arte)).size)

    def test_link_longo_aparece_inteiro_e_sem_caracteres_a_mais(self):
        link = ("mercadolivre.com.br/social/canaltabarato?matt_word=canaltabarato"
                "&matt_tool=12345678&forceInApp=true&ref=abcdefghijklmnop")
        linhas, fonte = story_card._quebrar_link(link, story_card.UTIL)
        self.assertEqual(link, "".join(linhas))
        self.assertLessEqual(len(linhas), 2)
        self.assertGreaterEqual(fonte.size, story_card.design.TEXTO_MINIMO)

    def test_cartao_nao_baixa_imagem_fora_da_allowlist(self):
        with patch("seguranca.socket.getaddrinfo") as resolver, \
             patch.object(story_card.requests, "get") as baixar:
            self.assertIsNone(
                story_card._baixar_imagem("https://imagem-atacante.example/x.jpg")
            )
            resolver.assert_not_called()
            baixar.assert_not_called()

    def test_falha_ao_registrar_direct_nao_duplica_story_publicado(self):
        gets = [
            Resposta({"instagram_business_account": {"id": "17841435020643780"}}),
            Resposta({"id": "17841435020643780", "username": "ofertascanaltabarato"}),
            Resposta({"status_code": "FINISHED"}),
        ]
        posts = [Resposta({"success": True}),
                 Resposta({"id": "18000000000000001"}),
                 Resposta({"id": "17900000000000001"})]
        with self.configuracao(), \
             patch.object(instagram_stories.requests, "get", side_effect=gets), \
             patch.object(instagram_stories.requests, "post", side_effect=posts), \
             patch.object(instagram_stories.story_card, "gerar", return_value=b"jpeg") as gerar, \
             patch.object(instagram_stories.site_publisher, "reservar_numero_story",
                          return_value=237), \
             patch.object(instagram_stories.site_publisher, "publicar_imagem_story",
                          return_value="https://canaltabarato.pages.dev/story-assets/a.jpg"), \
             patch.object(instagram_stories.site_publisher, "verificar_imagem_publica_story"), \
             patch.object(instagram_stories.site_publisher, "registrar_story_instagram",
                          side_effect=RuntimeError("fora")), \
             patch.object(instagram_stories.time, "sleep"):
            instagram_stories.postar(
                {"oferta_id": "x", "productName": "Panela", "price": 79.9},
                "https://s.shopee.com.br/link-instagram",
            )
        # Com o Direct automático ativo, o cartão precisa pedir "QUERO".
        self.assertTrue(gerar.call_args.kwargs["direct_ativo"])

    def test_falha_ao_assinar_webhook_nao_impede_story(self):
        gets = [
            Resposta({"instagram_business_account": {"id": "17841435020643780"}}),
            Resposta({"id": "17841435020643780", "username": "ofertascanaltabarato"}),
            Resposta({"status_code": "FINISHED"}),
        ]
        posts = [
            Resposta({"error": {"message": "sem permissão"}}, status=403),
            Resposta({"id": "18000000000000001"}),
            Resposta({"id": "17900000000000001"}),
        ]
        with self.configuracao(), \
             patch.object(instagram_stories.requests, "get", side_effect=gets), \
             patch.object(instagram_stories.requests, "post", side_effect=posts) as post, \
             patch.object(instagram_stories.story_card, "gerar", return_value=b"jpeg"), \
             patch.object(instagram_stories.site_publisher, "reservar_numero_story",
                          return_value=237), \
             patch.object(instagram_stories.site_publisher, "publicar_imagem_story",
                          return_value="https://canaltabarato.pages.dev/story-assets/a.jpg"), \
             patch.object(instagram_stories.site_publisher, "verificar_imagem_publica_story"), \
             patch.object(instagram_stories.site_publisher, "registrar_story_instagram"), \
             patch.object(instagram_stories.time, "sleep"):
            instagram_stories.postar(
                {"oferta_id": "x", "productName": "Panela", "price": 79.9},
                "https://s.shopee.com.br/link-instagram",
            )
        self.assertEqual(3, post.call_count)


if __name__ == "__main__":
    unittest.main()
