import base64
import unittest
from unittest.mock import patch

import site_publisher


class SitePublisherTest(unittest.TestCase):
    def test_solicita_rascunho_automatico_sem_publicar(self):
        resposta = type("Resposta", (), {
            "status_code": 200,
            "json": lambda self: {"created": True, "post": {
                "status": "draft", "title": "Comparativo"
            }},
        })()
        with patch.object(site_publisher.config, "SITE_ATIVO", True), \
             patch.object(site_publisher.config, "BLOG_RASCUNHO_AUTOMATICO", True), \
             patch.object(site_publisher.config, "SITE_API_URL",
                          "https://canaltabarato.com.br/api/publish"), \
             patch.object(site_publisher.config, "SITE_API_TOKEN", "segredo"), \
             patch.object(site_publisher.requests, "post", return_value=resposta) as post:
            resultado = site_publisher.gerar_rascunho_blog()
        self.assertTrue(resultado["created"])
        self.assertEqual("draft", resultado["post"]["status"])
        self.assertEqual("https://canaltabarato.com.br/api/blog-drafts",
                         post.call_args.args[0])
        self.assertNotIn("json", post.call_args.kwargs)

    def test_hospeda_jpeg_temporario_para_story(self):
        jpeg = b"\xff\xd8\xff" + b"imagem"
        resposta = type("Resposta", (), {
            "status_code": 201,
            "json": lambda self: {
                "url": "https://canaltabarato.pages.dev/story-assets/abc.jpg"
            },
        })()
        with patch.object(site_publisher.config, "SITE_ATIVO", True), \
             patch.object(site_publisher.config, "SITE_API_URL",
                          "https://canaltabarato.pages.dev/api/publish"), \
             patch.object(site_publisher.config, "SITE_API_TOKEN", "segredo"), \
             patch.object(site_publisher.requests, "post", return_value=resposta) as post:
            url = site_publisher.publicar_imagem_story(jpeg)
        self.assertEqual(
            "https://canaltabarato.pages.dev/api/story-assets",
            post.call_args.args[0],
        )
        self.assertEqual(
            jpeg, base64.b64decode(post.call_args.kwargs["json"]["image_base64"])
        )
        self.assertEqual(
            "https://canaltabarato.pages.dev/story-assets/abc.jpg", url
        )

    def test_verifica_jpeg_publico_para_story(self):
        resposta = type("Resposta", (), {
            "status_code": 200,
            "headers": {"Content-Type": "image/jpeg", "Content-Length": "7"},
            "iter_content": lambda self, _tamanho: iter([b"\xff\xd8\xffjpeg"]),
            "close": lambda self: None,
        })()
        url = "https://canaltabarato.pages.dev/story-assets/abc.jpg"
        with patch.object(site_publisher.requests, "get", return_value=resposta) as get, \
             patch.object(site_publisher.time, "sleep"):
            site_publisher.verificar_imagem_publica_story(url, 7)
            get.assert_called_once()
            with self.assertRaisesRegex(RuntimeError, "tamanho inesperado"):
                site_publisher.verificar_imagem_publica_story(url, 8)
            resposta.headers["Content-Type"] = "text/html"
            with self.assertRaisesRegex(RuntimeError, "image/jpeg"):
                site_publisher.verificar_imagem_publica_story(url, 7)

    def test_registra_story_para_resposta_no_direct(self):
        resposta = type("Resposta", (), {"status_code": 201})()
        oferta = {"oferta_id": "shopee_1", "productName": "Panela", "price": 79.9}
        with patch.object(site_publisher.config, "SITE_API_URL",
                          "https://canaltabarato.pages.dev/api/publish"), \
             patch.object(site_publisher.config, "SITE_API_TOKEN", "segredo"), \
             patch.object(site_publisher.requests, "post", return_value=resposta) as post:
            site_publisher.registrar_story_instagram(
                "17900000000000001", "18000000000000001", oferta,
                "https://s.shopee.com.br/instagram"
            )
        self.assertEqual("https://canaltabarato.pages.dev/api/instagram-story-links",
                         post.call_args.args[0])
        self.assertEqual("Panela", post.call_args.kwargs["json"]["title"])
        self.assertEqual("18000000000000001",
                         post.call_args.kwargs["json"]["container_id"])
        self.assertEqual(79.9, post.call_args.kwargs["json"]["price"])
        self.assertEqual("Bearer segredo",
                         post.call_args.kwargs["headers"]["Authorization"])

    def test_envia_link_afiliado_e_dados_publicos(self):
        class Fonte:
            NOME = "Shopee"

            @staticmethod
            def gerar_link(url, tracking, etiquetas):
                return "https://s.shopee.com.br/afiliado"

        resposta = type("Resposta", (), {"status_code": 201})()
        oferta = {
            "oferta_id": "shopee_1_2", "productName": "Panela",
            "productUrl": "https://shopee.com.br/item", "price": 79.9,
            "priceDiscountRate": 40, "ratingStar": 4.8, "sales": 500,
            "imageUrl": "https://cf.shopee.com.br/image.jpg", "categoria": "cozinha",
        }
        with patch.object(site_publisher.config, "SITE_API_URL",
                          "https://canaltabarato.pages.dev/api/publish"), \
             patch.object(site_publisher.config, "SITE_API_TOKEN", "segredo"), \
             patch.object(site_publisher.config, "SITE_TRACKING_ID", "site"), \
             patch.object(site_publisher.requests, "post", return_value=resposta) as post:
            site_publisher.publicar(Fonte, oferta)
        self.assertEqual("Bearer segredo", post.call_args.kwargs["headers"]["Authorization"])
        self.assertEqual("https://s.shopee.com.br/afiliado",
                         post.call_args.kwargs["json"]["destination"])
        self.assertIn("coupon_code", post.call_args.kwargs["json"])
        self.assertIn("payment_label", post.call_args.kwargs["json"])
        self.assertNotIn("segredo", str(post.call_args.kwargs["json"]))

    def test_publica_cupom_em_endpoint_separado(self):
        resposta = type("Resposta", (), {"status_code": 201})()
        cupom = {"id": "cupom_1", "fonte": "AliExpress", "codigo": "APP20",
                 "condicao": "R$ 20 acima de R$ 100", "ativo_em": 10,
                 "expira_em": 20}
        with patch.object(site_publisher.config, "SITE_API_URL",
                          "https://canaltabarato.pages.dev/api/publish"), \
             patch.object(site_publisher.config, "SITE_API_TOKEN", "segredo"), \
             patch.object(site_publisher.requests, "post", return_value=resposta) as post:
            site_publisher.publicar_cupom(cupom, "https://s.click.aliexpress.com/e/x")
        self.assertEqual("https://canaltabarato.pages.dev/api/coupons",
                         post.call_args.args[0])
        self.assertEqual("APP20", post.call_args.kwargs["json"]["code"])
        self.assertIn("title", post.call_args.kwargs["json"])
        self.assertIn("kind", post.call_args.kwargs["json"])
        self.assertEqual("Bearer segredo",
                         post.call_args.kwargs["headers"]["Authorization"])

    def test_publica_voucher_sem_codigo(self):
        resposta = type("Resposta", (), {"status_code": 201})()
        cupom = {"id": "voucher_1", "fonte": "Shopee", "codigo": "",
                 "titulo": "Frete grátis no app", "tipo": "voucher"}
        with patch.object(site_publisher.config, "SITE_API_URL",
                          "https://canaltabarato.pages.dev/api/publish"), \
             patch.object(site_publisher.config, "SITE_API_TOKEN", "segredo"), \
             patch.object(site_publisher.requests, "post", return_value=resposta) as post:
            site_publisher.publicar_cupom(cupom, "https://s.shopee.com.br/x")
        self.assertEqual("", post.call_args.kwargs["json"]["code"])
        self.assertEqual("Frete grátis no app", post.call_args.kwargs["json"]["title"])
        self.assertEqual("voucher", post.call_args.kwargs["json"]["kind"])

    def test_publica_atalho_da_loja_com_link_afiliado(self):
        class Fonte:
            NOME = "Shopee"
            chamada = None

            @classmethod
            def gerar_link(cls, url, tracking, etiquetas):
                cls.chamada = (url, tracking, etiquetas)
                return "https://s.shopee.com.br/pagina-inicial"

        resposta = type("Resposta", (), {"status_code": 201})()
        with patch.object(site_publisher.config, "SITE_API_URL",
                          "https://canaltabarato.pages.dev/api/publish"), \
             patch.object(site_publisher.config, "SITE_API_TOKEN", "segredo"), \
             patch.object(site_publisher.config, "SITE_TRACKING_ID", "site"), \
             patch.object(site_publisher.requests, "post", return_value=resposta) as post:
            site_publisher.publicar_loja(Fonte)
        self.assertEqual("https://canaltabarato.pages.dev/api/stores",
                         post.call_args.args[0])
        self.assertEqual("Shopee", post.call_args.kwargs["json"]["source"])
        self.assertEqual("https://s.shopee.com.br/pagina-inicial",
                         post.call_args.kwargs["json"]["destination"])
        self.assertEqual("https://shopee.com.br/", Fonte.chamada[0])

    def _publicar_loja(self, fonte, **extra):
        resposta = type("Resposta", (), {"status_code": 201})()
        with patch.object(site_publisher.config, "SITE_API_URL",
                          "https://canaltabarato.com.br/api/publish"), \
             patch.object(site_publisher.config, "SITE_API_TOKEN", "segredo"), \
             patch.object(site_publisher.config, "SITE_TRACKING_ID", "site"), \
             patch.object(site_publisher.config, "AMAZON_LIST_URL",
                          "https://www.amazon.com.br/shop/fulano/list/ABC123"), \
             patch.object(site_publisher.config, "MERCADOLIVRE_AFILIADO_PARAMETROS",
                          "matt_word=canaltabarato&matt_tool=71195511"), \
             patch.object(site_publisher.requests, "post", return_value=resposta) as post:
            site_publisher.publicar_loja(fonte)
        return post.call_args.kwargs["json"]["destination"]

    def test_mercado_livre_atalho_vai_para_a_pagina_inicial_com_afiliado(self):
        fonte = type("Fonte", (), {"NOME": "Mercado Livre"})()
        destino = self._publicar_loja(fonte)
        self.assertEqual("https://www.mercadolivre.com.br/?matt_word=canaltabarato&matt_tool=71195511", destino)
        self.assertNotIn("/social/", destino)

    def test_amazon_atalho_vai_para_a_pagina_inicial_com_tag_e_sem_vitrine(self):
        import amazon
        with patch.object(amazon.config, "AMAZON_ASSOCIATE_TAG", "canaltabarato-20"), \
             patch.object(amazon.config, "AMAZON_TAGS_CANAIS", {}):
            destino = self._publicar_loja(amazon)
        self.assertTrue(destino.startswith("https://www.amazon.com.br/"))
        self.assertIn("tag=canaltabarato-20", destino)
        self.assertNotIn("/shop/", destino)

    def test_publica_link_do_shopee_vip_e_cria_atalho_rastreavel(self):
        resposta = type("Resposta", (), {"status_code": 201})()
        with patch.object(site_publisher.config, "SITE_API_URL",
                          "https://canaltabarato.pages.dev/api/publish"), \
             patch.object(site_publisher.config, "SITE_API_TOKEN", "segredo"), \
             patch.object(site_publisher.requests, "post", return_value=resposta) as post:
            site_publisher.publicar_assinatura(
                "Shopee VIP", "https://u.shopee.com.br/shopeevip?code=x", ("shopee.com.br",))
            link = site_publisher.link_publico_loja("shopee-vip")
        self.assertEqual("Shopee VIP", post.call_args.kwargs["json"]["source"])
        self.assertEqual("https://canaltabarato.pages.dev/loja/shopee-vip", link)

    def test_erro_nao_expoe_token(self):
        class Fonte:
            NOME = "Shopee"
            gerar_link = staticmethod(lambda *args: "https://s.shopee.com.br/x")
        resposta = type("Resposta", (), {"status_code": 500})()
        with patch.object(site_publisher.config, "SITE_API_URL",
                          "https://canaltabarato.pages.dev/api/publish"), \
             patch.object(site_publisher.config, "SITE_API_TOKEN", "segredo"), \
             patch.object(site_publisher.requests, "post", return_value=resposta):
            with self.assertRaisesRegex(RuntimeError, "500") as erro:
                site_publisher.publicar(Fonte, {"oferta_id": "x", "price": 10})
        self.assertNotIn("segredo", str(erro.exception))

    def test_le_estatisticas_agregadas_do_site(self):
        resposta = type("Resposta", (), {
            "status_code": 200,
            "json": lambda self: {"total": 3, "views": 12, "ctr": 25,
                                  "by_channel": {"site": 3},
                                  "by_source": {"Shopee": 3},
                                  "by_channel_source": {"Shopee": {"site": 3}},
                                  "by_offer": {"produto": 3},
                                  "by_traffic_source": {"instagram": 7, "direct": 5}},
        })()
        with patch.object(site_publisher.config, "SITE_API_URL",
                          "https://canaltabarato.pages.dev/api/publish"), \
             patch.object(site_publisher.config, "SITE_API_TOKEN", "segredo"), \
             patch.object(site_publisher.requests, "get", return_value=resposta) as get:
            from datetime import datetime
            resumo = site_publisher.resumo_cliques(datetime(2026, 9, 1),
                                                    datetime(2026, 9, 2))
        self.assertEqual(3, resumo["total"])
        self.assertEqual(12, resumo["visitas"])
        self.assertEqual(25, resumo["ctr"])
        self.assertEqual({"Shopee": {"site": 3}},
                         resumo["por_fonte_canal"])
        self.assertEqual({"instagram": 7, "direct": 5}, resumo["por_origem"])
        self.assertEqual("https://canaltabarato.pages.dev/api/stats",
                         get.call_args.args[0])

    def test_atualiza_catalogo_sem_republicar_nas_redes(self):
        class Fonte:
            NOME = "Shopee"

            @staticmethod
            def consultar_produtos(ids):
                return {ids[0]: {
                    "productName": "Panela atualizada", "price": 69.9,
                    "precoOriginal": 99.9, "priceDiscountRate": 30,
                    "ratingStar": 4.9, "sales": 700, "shopName": "Loja",
                    "imageUrl": "https://img.test/panela.jpg", "categoria": "cozinha",
                }}

        fila = type("Resposta", (), {
            "status_code": 200,
            "json": lambda self: {"candidates": [
                {"id": "shopee_1_2", "source": "Shopee"},
                {"id": "shopee_1_3", "source": "Shopee"},
            ]},
        })()
        salva = type("Resposta", (), {"status_code": 200})()
        with patch.object(site_publisher.config, "SITE_ATIVO", True), \
             patch.object(site_publisher.config, "SITE_API_URL",
                          "https://canaltabarato.pages.dev/api/publish"), \
             patch.object(site_publisher.config, "SITE_API_TOKEN", "segredo"), \
             patch.object(site_publisher.requests, "get", return_value=fila), \
             patch.object(site_publisher.requests, "post", return_value=salva) as post:
            resultado = site_publisher.atualizar_catalogo([Fonte], 2)
        self.assertEqual({"consultados": 2, "encontrados": 1}, resultado)
        updates = post.call_args.kwargs["json"]["updates"]
        self.assertTrue(updates[0]["found"])
        self.assertFalse(updates[1]["found"])
        self.assertEqual("https://canaltabarato.pages.dev/api/refresh",
                         post.call_args.args[0])

    def test_falha_da_plataforma_nao_marca_produto_como_ausente(self):
        class Fonte:
            NOME = "Shopee"
            consultar_produtos = staticmethod(
                lambda ids: (_ for _ in ()).throw(RuntimeError("API fora"))
            )

        fila = type("Resposta", (), {
            "status_code": 200,
            "json": lambda self: {"candidates": [
                {"id": "shopee_1_2", "source": "Shopee"}
            ]},
        })()
        with patch.object(site_publisher.config, "SITE_ATIVO", True), \
             patch.object(site_publisher.config, "SITE_API_URL",
                          "https://canaltabarato.pages.dev/api/publish"), \
             patch.object(site_publisher.config, "SITE_API_TOKEN", "segredo"), \
             patch.object(site_publisher.requests, "get", return_value=fila), \
             patch.object(site_publisher.requests, "post") as post:
            resultado = site_publisher.atualizar_catalogo([Fonte], 1)
        self.assertEqual(0, resultado["consultados"])
        post.assert_not_called()


if __name__ == "__main__":
    unittest.main()


class HistoricoDiarioTest(unittest.TestCase):
    def setUp(self):
        # Estado em memória: a pausa "até amanhã" não pode vazar para o banco
        # local e derrubar os outros testes no mesmo dia.
        from unittest import mock
        import site_publisher
        estado = {}
        for nome, efeito in (("_estado", estado.get), ("_definir_estado", estado.__setitem__)):
            remendo = mock.patch.object(site_publisher.store, nome, side_effect=efeito)
            remendo.start()
            self.addCleanup(remendo.stop)

    def _fontes(self, consultar):
        fonte = type("F", (), {"NOME": "Mercado Livre", "consultar_produtos": staticmethod(consultar)})
        return [fonte]

    def test_le_os_lotes_do_dia_e_envia_ao_site(self):
        from unittest import mock
        import site_publisher
        filas = [[{"id": f"mercadolivre_MLB{i}"} for i in range(20)], [{"id": "mercadolivre_MLB99"}]]
        gets, posts = [], []

        def get(url, headers=None, params=None, timeout=None, allow_redirects=None):
            gets.append(params)
            return mock.Mock(status_code=200, json=lambda: {"candidates": filas.pop(0) if filas else []})

        def post(url, headers=None, json=None, timeout=None, allow_redirects=None):
            posts.append(json)
            return mock.Mock(status_code=200)

        produto = {"price": 10, "imageUrl": "https://http2.mlstatic.com/x.jpg", "productName": "X"}
        consultar = lambda ids: {i: produto for i in ids if i != "mercadolivre_MLB0"}
        with mock.patch.object(site_publisher, "esta_configurado", return_value=True), \
             mock.patch.object(site_publisher, "_api_path", side_effect=lambda c: "https://x" + c), \
             mock.patch.object(site_publisher.requests, "get", side_effect=get), \
             mock.patch.object(site_publisher.requests, "post", side_effect=post):
            r = site_publisher.atualizar_catalogo_diario(self._fontes(consultar), lojas=("Mercado Livre",), lotes=3)
        self.assertEqual(r, {"consultados": 21, "encontrados": 20})
        self.assertEqual(gets[0], {"daily": "1", "source": "Mercado Livre", "limit": 20})
        self.assertEqual(len(posts), 2)
        self.assertFalse(posts[0]["updates"][0]["found"])   # MLB0 sumiu de verdade

    def test_lote_vazio_e_falha_da_loja_e_nao_marca_ninguem(self):
        from unittest import mock
        import site_publisher
        get = mock.Mock(return_value=mock.Mock(status_code=200, json=lambda: {"candidates": [{"id": "mercadolivre_MLB1"}]}))
        with mock.patch.object(site_publisher, "esta_configurado", return_value=True), \
             mock.patch.object(site_publisher, "_api_path", side_effect=lambda c: "https://x" + c), \
             mock.patch.object(site_publisher.requests, "get", get), \
             mock.patch.object(site_publisher.requests, "post") as post:
            r = site_publisher.atualizar_catalogo_diario(self._fontes(lambda ids: {}), lojas=("Mercado Livre",), lotes=3)
        post.assert_not_called()
        self.assertEqual(r["consultados"], 0)


class CampanhaBlackFridayTest(unittest.TestCase):
    def test_payload_leva_o_selo_black_friday(self):
        import site_publisher
        oferta = {"price": 10, "imageUrl": "https://m.media-amazon.com/x.jpg", "productName": "Echo", "blackFriday": True}
        self.assertEqual(site_publisher._payload_atualizacao("amazon_B000000001", oferta)["campaign"], "black_friday")
        sem = dict(oferta, blackFriday=False)
        self.assertIsNone(site_publisher._payload_atualizacao("amazon_B000000001", sem)["campaign"])


class PausaDoHistoricoDiarioTest(unittest.TestCase):
    def test_loja_sem_resposta_fica_pausada_ate_amanha(self):
        from unittest import mock
        import site_publisher
        estado = {}
        fonte = type("F", (), {"NOME": "Mercado Livre", "consultar_produtos": staticmethod(lambda ids: {})})
        get = mock.Mock(return_value=mock.Mock(status_code=200, json=lambda: {"candidates": [{"id": "mercadolivre_MLB1"}]}))
        with mock.patch.object(site_publisher, "esta_configurado", return_value=True), \
             mock.patch.object(site_publisher, "_api_path", side_effect=lambda c: "https://x" + c), \
             mock.patch.object(site_publisher.store, "_estado", side_effect=estado.get), \
             mock.patch.object(site_publisher.store, "_definir_estado", side_effect=estado.__setitem__), \
             mock.patch.object(site_publisher.requests, "get", get), \
             mock.patch.object(site_publisher.requests, "post") as post:
            site_publisher.atualizar_catalogo_diario([fonte], lojas=("Mercado Livre",), lotes=3)
            self.assertEqual(get.call_count, 1)
            self.assertIn("historico_diario_pausado:Mercado Livre", estado)
            site_publisher.atualizar_catalogo_diario([fonte], lojas=("Mercado Livre",), lotes=3)
            self.assertEqual(get.call_count, 1)   # pausado: nem pergunta a fila
        post.assert_not_called()
