import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import facebook
import design
import feed_card
from PIL import Image


class Resposta:
    def __init__(self, corpo, status=200):
        self._corpo = corpo
        self.status_code = status
        self.text = str(corpo)

    def json(self):
        return self._corpo


class FacebookTest(unittest.TestCase):
    def test_facebook_respeita_cota_do_turno_sem_parar_outras_redes(self):
        with patch.object(facebook, "esta_configurada", return_value=True), \
             patch.object(facebook.config, "FACEBOOK_MAX_POSTS_DIA", 30), \
             patch.object(facebook.turnos, "janela", return_value=("noite", 100, 200)), \
             patch.object(facebook.store, "posts_canal_hoje", return_value=12), \
             patch.object(facebook.store, "posts_canal_entre", return_value=15), \
             patch.object(facebook.buffer_facebook, "esta_configurado", return_value=True):
            self.assertFalse(facebook.pode_publicar())
    def configuracao(self):
        return patch.multiple(
            facebook.config,
            FACEBOOK_ATIVO=True,
            FACEBOOK_PAGE_ID="123456",
            FACEBOOK_PAGE_ACCESS_TOKEN="token-super-secreto",
            FACEBOOK_GRAPH_API_VERSION="v26.0",
            FACEBOOK_MAX_POSTS_DIA=4,
            HTTP_MAX_TENTATIVAS=1,
        )

    def test_publica_imagem_anexada_ao_feed_com_aviso_curto_de_publicidade(self):
        oferta = {"fonte": "Shopee", "productName": "Produto util",
                  "price": 49.9, "priceDiscountRate": 50,
                  "imageUrl": "https://imagem.test/produto.jpg"}
        with self.configuracao(), patch.object(
            facebook.requests, "post", side_effect=[
                Resposta({"id": "foto_123"}),
                Resposta({"id": "123456_789"}),
            ]
        ) as publicar:
            facebook.postar(oferta, "https://oferta.test/comprar")
        self.assertEqual(2, publicar.call_count)
        upload, feed = publicar.call_args_list
        self.assertTrue(upload.args[0].endswith("/123456/photos"))
        self.assertEqual("false", upload.kwargs["data"]["published"])
        arquivo = upload.kwargs["files"]["source"]
        self.assertEqual("oferta-feed.jpg", arquivo[0])
        self.assertEqual("image/jpeg", arquivo[2])
        self.assertTrue(arquivo[1].startswith(b"\xff\xd8\xff"))
        self.assertNotIn("caption", upload.kwargs["data"])
        self.assertTrue(feed.args[0].endswith("/123456/feed"))
        dados = feed.kwargs["data"]
        self.assertIn("Produto util", dados["message"])
        self.assertIn("🛒 #ad · COMPRAR NA SHOPEE:", dados["message"])
        self.assertNotIn("Link de afiliado", dados["message"])
        self.assertEqual("true", dados["published"])
        self.assertEqual(
            '{"media_fbid": "foto_123"}', dados["attached_media[0]"]
        )
        self.assertNotIn("attached_media", dados)
        self.assertNotIn("token-super-secreto", feed.args[0])

    def test_card_do_feed_tem_formato_4_por_5_e_titulo_longo_sem_colisao(self):
        titulo = ("Kit completo de panelas antiaderentes com tampas de vidro "
                  "utensílios para cozinha cabo removível conjunto premium "
                  "resistente para uso diário com entrega rápida")
        with patch.object(feed_card.base, "_baixar_imagem", return_value=None):
            conteudo = feed_card.gerar({
                "fonte": "Shopee", "productName": titulo, "price": 1234.56,
                "priceDiscountRate": 45,
            })
        imagem = Image.open(io.BytesIO(conteudo))
        self.assertEqual((1080, 1350), imagem.size)
        self.assertLessEqual(len(conteudo), feed_card.MAX_JPEG)

        nome = design.nome_produto({"productName": titulo})
        layout = feed_card._layout(nome)
        self.assertEqual(nome, " ".join(layout["linhas"]))
        self.assertLessEqual(len(layout["linhas"]), 3)
        self.assertGreaterEqual(layout["foto"][3] - layout["foto"][1], feed_card.FOTO_MINIMA)
        self.assertLess(layout["foto"][3], layout["loja_base"] - 34)

    def test_facebook_nao_corta_titulo_com_reticencias(self):
        titulo = "Conjunto completo para cozinha com vários acessórios úteis"
        with self.configuracao():
            texto = facebook.montar_texto(
                {"fonte": "Shopee", "productName": titulo, "price": 50},
                "https://oferta.test/comprar",
            )
        self.assertIn(titulo, texto)
        self.assertNotIn("…", texto)

        with self.configuracao():
            texto_catalogo = facebook.montar_texto(
                {"fonte": "Shopee", "productName": titulo + "...", "price": 50},
                "https://oferta.test/comprar",
            )
        self.assertNotIn("...", texto_catalogo)

    def test_card_remove_reticencias_que_ja_vieram_do_catalogo(self):
        nome = design.nome_produto({"productName": "Produto completo enviado pelo catálogo..."})
        self.assertEqual("Produto completo enviado pelo catálogo", nome)

    def test_card_mostra_loja_aviso_e_so_fatos_informados(self):
        def textos(oferta, gerar=feed_card.gerar):
            with patch.object(feed_card.base, "_baixar_imagem", return_value=None), \
                 patch.object(design, "escrever_junto", wraps=design.escrever_junto) as escrever:
                gerar(oferta)
            return [c.args[3] for c in escrever.call_args_list]
        simples = textos({"fonte": "Amazon", "productName": "Produto", "price": 50})
        self.assertEqual(["Amazon", "Produto", "R$ 50,00", "#ad · preço pode mudar"], simples)
        completa = textos({"fonte": "Shopee", "productName": "Produto", "price": 50,
                           "sales": 3368, "ratingStar": 4.8})
        self.assertIn("Mais de 3 mil vendidos · nota 4,8", completa)
        amazon = textos({"fonte": "Amazon", "productName": "Produto", "price": 50,
                         "comprasMes": 1000})
        self.assertIn("Mais de mil compras no último mês", amazon)
        # A arte do X mostra os mesmos fatos e o mesmo aviso.
        no_x = textos({"fonte": "Shopee", "productName": "Produto", "price": 50,
                       "sales": 3368, "ratingStar": 4.8}, feed_card.gerar_x)
        self.assertCountEqual(["Shopee", "Produto", "R$ 50,00", "Mais de 3 mil vendidos · nota 4,8",
                               "Foto na loja", "#ad · preço pode mudar"], no_x)

    def test_foto_recusada_cai_para_post_de_link(self):
        oferta = {"fonte": "Shopee", "productName": "Produto", "price": 50,
                  "imageUrl": "https://imagem.test/produto.jpg"}
        with self.configuracao(), patch.object(facebook.requests, "post", side_effect=[
            Resposta({"error": {"message": "imagem invalida"}}, 400),
            Resposta({"id": "foto_original_123"}),
            Resposta({"id": "123_456"}),
        ]) as publicar:
            facebook.postar(oferta, "https://oferta.test/comprar")
        self.assertEqual(3, publicar.call_count)
        self.assertEqual(
            "https://imagem.test/produto.jpg",
            publicar.call_args_list[1].kwargs["data"]["url"],
        )
        feed = publicar.call_args
        self.assertTrue(feed.args[0].endswith("/123456/feed"))
        self.assertEqual("true", feed.kwargs["data"]["published"])
        self.assertEqual(
            '{"media_fbid": "foto_original_123"}',
            feed.kwargs["data"]["attached_media[0]"],
        )

    def test_repostagem_por_queda_mantem_padrao_objetivo(self):
        oferta = {"fonte": "Shopee", "productName": "Produto", "price": 80,
                  "_motivo": "queda_preco", "_preco_publicacao_anterior": 100}
        with self.configuracao():
            texto = facebook.montar_texto(oferta, "https://oferta.test/comprar")
        self.assertNotIn("Reapareceu", texto)

    def test_falha_de_rede_incerta_nao_cria_post_duplicado(self):
        oferta = {"fonte": "Shopee", "productName": "Produto", "price": 50,
                  "imageUrl": "https://imagem.test/produto.jpg"}
        erro = facebook.requests.ConnectionError("falhou com token-super-secreto")
        with self.configuracao(), patch.object(facebook.requests, "post",
                                                side_effect=erro) as publicar:
            with self.assertRaises(RuntimeError) as contexto:
                facebook.postar(oferta, "https://oferta.test/comprar")
        self.assertEqual(1, publicar.call_count)
        self.assertNotIn("token-super-secreto", str(contexto.exception))
        self.assertIn("[SEGREDO]", str(contexto.exception))

    def test_erro_temporario_nao_dispara_fallback_que_pode_duplicar(self):
        oferta = {"fonte": "Shopee", "productName": "Produto", "price": 50,
                  "imageUrl": "https://imagem.test/produto.jpg"}
        with self.configuracao(), patch.object(
            facebook.requests, "post",
            return_value=Resposta({"error": {"message": "indisponivel"}}, 503),
        ) as publicar:
            with self.assertRaises(RuntimeError):
                facebook.postar(oferta, "https://oferta.test/comprar")
        self.assertEqual(1, publicar.call_count)

    OFERTA = {"fonte": "Shopee", "productName": "Produto", "price": 50, "oferta_id": "shopee_1",
              "imageUrl": "https://imagem.test/produto.jpg"}

    def test_com_buffer_configurado_o_feed_vai_direto_pela_graph_api(self):
        with self.configuracao(), \
             patch.object(facebook.buffer_facebook, "esta_configurado", return_value=True), \
             patch.object(facebook.buffer_facebook, "publicar_confirmado") as buffer, \
             patch.object(facebook.requests, "post", side_effect=[
                 Resposta({"id": "foto_1"}), Resposta({"id": "123_1"})]) as graph:
            facebook.postar(self.OFERTA, "https://oferta.test/comprar")
        self.assertEqual(2, graph.call_count)
        buffer.assert_not_called()

    def test_recusa_da_meta_cai_para_o_buffer(self):
        recusa = Resposta({"error": {"message": "(#200) permissao"}}, 403)
        with self.configuracao(), \
             patch.object(facebook.buffer_facebook, "esta_configurado", return_value=True), \
             patch.object(facebook.buffer_facebook, "publicar_confirmado") as buffer, \
             patch.object(facebook.requests, "post", return_value=recusa):
            facebook.postar(self.OFERTA, "https://oferta.test/comprar")
        buffer.assert_called_once()
        self.assertEqual("shopee_1", buffer.call_args.args[0])

    def test_falha_incerta_da_meta_nao_vai_ao_buffer(self):
        with self.configuracao(), \
             patch.object(facebook.buffer_facebook, "esta_configurado", return_value=True), \
             patch.object(facebook.buffer_facebook, "publicar_confirmado") as buffer, \
             patch.object(facebook.requests, "post",
                          return_value=Resposta({"error": {"message": "fora"}}, 503)):
            with self.assertRaises(RuntimeError):
                facebook.postar(self.OFERTA, "https://oferta.test/comprar")
        buffer.assert_not_called()

    def test_facebook_via_buffer_mantem_o_caminho_antigo(self):
        with self.configuracao(), patch.object(facebook.config, "FACEBOOK_VIA_BUFFER", True), \
             patch.object(facebook.buffer_facebook, "esta_configurado", return_value=True), \
             patch.object(facebook.buffer_facebook, "publicar_confirmado") as buffer, \
             patch.object(facebook.requests, "post") as graph:
            facebook.postar_cupom({"id": "c1", "fonte": "Shopee", "codigo": "X"}, "https://oferta.test/c")
        buffer.assert_called_once()
        graph.assert_not_called()

    def test_sem_teto_diario_a_cota_do_turno_so_vale_pelo_buffer(self):
        for teto, direto, esperado in ((0, True, True), (30, True, False), (0, False, False)):
            with self.subTest(teto=teto, direto=direto), \
                 patch.object(facebook, "esta_configurada", return_value=True), \
                 patch.object(facebook, "_direto", return_value=direto), \
                 patch.object(facebook.config, "FACEBOOK_MAX_POSTS_DIA", teto), \
                 patch.object(facebook.turnos, "janela", return_value=("noite", 100, 200)), \
                 patch.object(facebook.buffer_facebook, "esta_configurado", return_value=False), \
                 patch.object(facebook.store, "posts_canal_hoje", return_value=15), \
                 patch.object(facebook.store, "posts_canal_entre", return_value=15):
                self.assertEqual(esperado, facebook.pode_publicar(
                    facebook.datetime(2026, 12, 22, 21, 0, tzinfo=facebook.turnos._FUSO)))

    def test_cota_do_buffer_nao_trava_o_facebook_direto(self):
        with self.configuracao(), \
             patch.object(facebook.buffer_facebook, "esta_configurado", return_value=True), \
             patch.object(facebook.buffer_facebook, "pode_chamar", return_value=False), \
             patch.object(facebook.turnos, "janela", return_value=("noite", 100, 200)), \
             patch.object(facebook.store, "posts_canal_hoje", return_value=0), \
             patch.object(facebook.store, "posts_canal_entre", return_value=0):
            self.assertTrue(facebook.pode_publicar())

    def test_limite_diario_desativa_temporariamente_o_canal(self):
        with tempfile.TemporaryDirectory() as pasta, self.configuracao(), \
             patch.object(facebook.store, "_DB", Path(pasta) / "estado.db"):
            for indice in range(4):
                facebook.store.registrar_entrega(str(indice), "Facebook", True)
            self.assertFalse(facebook.pode_publicar())

    def test_guarda_vagas_do_limite_diario_para_a_noite(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo
        fuso = ZoneInfo("America/Sao_Paulo")
        tarde = datetime(2026, 12, 16, 13, 0, tzinfo=fuso)
        noite = datetime(2026, 12, 16, 19, 0, tzinfo=fuso)
        with self.configuracao(), patch.object(facebook.config, "FACEBOOK_MAX_POSTS_DIA", 10), \
             patch.object(facebook.config, "FACEBOOK_FRACAO_ATE_18H", 0.4), \
             patch.object(facebook.store, "posts_canal_entre", return_value=0):
            with patch.object(facebook.store, "posts_canal_hoje", return_value=3):
                self.assertTrue(facebook.pode_publicar(tarde))
            with patch.object(facebook.store, "posts_canal_hoje", return_value=4):
                self.assertFalse(facebook.pode_publicar(tarde))
                self.assertTrue(facebook.pode_publicar(noite))
            with patch.object(facebook.store, "posts_canal_hoje", return_value=10):
                self.assertFalse(facebook.pode_publicar(noite))

    def test_limite_zero_significa_ilimitado(self):
        with self.configuracao(), patch.object(facebook.config, "FACEBOOK_MAX_POSTS_DIA", 0), \
             patch.object(facebook.store, "posts_canal_hoje", return_value=1000000):
            self.assertTrue(facebook.pode_publicar())

    def test_configuracao_incompleta_mantem_canal_desligado(self):
        with patch.object(facebook.config, "FACEBOOK_ATIVO", True), \
             patch.object(facebook.config, "FACEBOOK_PAGE_ID", ""), \
             patch.object(facebook.config, "FACEBOOK_PAGE_ACCESS_TOKEN", "token"):
            self.assertFalse(facebook.esta_configurada())


if __name__ == "__main__":
    unittest.main()
