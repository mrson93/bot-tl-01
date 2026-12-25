import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import mercadolivre
import mercadolivre_api as api
import store


def resposta(status=200, corpo=None):
    r = Mock(status_code=status, content=b"x")
    r.json.return_value = corpo or {}
    r.raise_for_status = Mock()
    return r


class MercadoLivreApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patches = [
            patch.object(store, "_DB", Path(self.tmp.name) / "estado.db"),
            patch.object(api.config, "MERCADOLIVRE_CLIENT_ID", "123"),
            patch.object(api.config, "MERCADOLIVRE_CLIENT_SECRET", "segredo"),
            patch.object(api.config, "MERCADOLIVRE_REFRESH_TOKEN", "TG-inicial"),
            patch.object(api.config, "MERCADOLIVRE_AFILIADO_PARAMETROS",
                         "matt_word=canaltabarato&matt_tool=71195511"),
            patch.object(api.config, "MERCADOLIVRE_CATEGORIAS", ("MLB1574", "MLB5726", "MLB1000")),
        ]
        for item in self.patches:
            item.start()

    def tearDown(self):
        for item in reversed(self.patches):
            item.stop()
        self.tmp.cleanup()

    def test_renova_token_guarda_o_novo_e_reaproveita_ate_expirar(self):
        novo = resposta(corpo={"access_token": "A1", "refresh_token": "TG-novo", "expires_in": 21600})
        with patch.object(api.requests, "post", return_value=novo) as post:
            self.assertEqual("A1", api._access_token(agora=1000))
            self.assertEqual("A1", api._access_token(agora=2000))
        post.assert_called_once()
        self.assertEqual("TG-inicial", post.call_args.kwargs["data"]["refresh_token"])
        self.assertEqual("TG-novo", store._estado("ml_refresh_token"))
        with patch.object(api.requests, "post", return_value=novo) as post:
            api._access_token(agora=1000 + 21600)
        self.assertEqual("TG-novo", post.call_args.kwargs["data"]["refresh_token"])

    def test_guarda_os_escopos_do_token_e_mostra_no_resumo_de_403(self):
        novo = resposta(corpo={"access_token": "A1", "refresh_token": "TG-novo", "expires_in": 21600,
                               "scope": "offline_access read urn:ml:mktp:publish-sync:read"})
        # (os genéricos urn:global:admin:... ficam fora do resumo)
        with patch.object(api.requests, "post", return_value=novo):
            api._access_token(agora=1000)
        self.assertEqual("offline_access read urn:ml:mktp:publish-sync:read", store._estado("ml_escopos"))
        api.diagnostico.clear()
        api.diagnostico["destaques"] = 3
        self.assertNotIn("escopos", api.resumo_diagnostico())
        api.diagnostico["motivo_http_403"] = "code=PA_UNAUTHORIZED_RESULT_FROM_POLICIES"
        self.assertIn("escopos_ml: [3 no total; fora os genéricos: offline_access read urn:ml:mktp:publish-sync:read]",
                      api.resumo_diagnostico())
        store._definir_estado("ml_escopos", "read urn:global:admin:info:/read-only urn:global:admin:users:/read-write")
        self.assertIn("escopos_ml: [3 no total; fora os genéricos: read]", api.resumo_diagnostico())
        api.diagnostico.clear()

    def test_leitura_em_lote_usa_items_bulk_e_conta_os_recusados(self):
        lote = [{"id": "MLB1", "status_code": 200, "body": {"id": "MLB1", "price": 10}},
                {"id": "MLB2", "status_code": 403, "body": {"message": "forbidden"}}]
        api.diagnostico.clear()
        with patch.object(api, "_get", return_value=lote) as get:
            itens = api._lote(["MLB1", "MLB2"])
        get.assert_called_once_with("/items/bulk", {"ids": "MLB1,MLB2"})
        self.assertEqual([{"id": "MLB1", "price": 10}, None], itens)
        self.assertEqual(1, api.diagnostico["lote_http_403"])
        api.diagnostico.clear()

    def test_autorizacao_nova_no_secret_substitui_o_token_guardado(self):
        primeiro = resposta(corpo={"access_token": "A1", "refresh_token": "TG-girado", "expires_in": 21600})
        with patch.object(api.requests, "post", return_value=primeiro):
            api._access_token(agora=1000)
        self.assertEqual("TG-girado", store._estado("ml_refresh_token"))
        novo = resposta(corpo={"access_token": "A2", "refresh_token": "TG-depois", "expires_in": 21600})
        with patch.object(api.config, "MERCADOLIVRE_REFRESH_TOKEN", "TG-reautorizado"), \
             patch.object(api.requests, "post", return_value=novo) as post:
            self.assertEqual("A2", api._access_token(agora=2000))   # nem reaproveita o A1
        self.assertEqual("TG-reautorizado", post.call_args.kwargs["data"]["refresh_token"])
        with patch.object(api.config, "MERCADOLIVRE_REFRESH_TOKEN", "TG-reautorizado"), \
             patch.object(api.requests, "post", return_value=novo) as post:
            self.assertEqual("A2", api._access_token(agora=3000))   # mesmo secret: segue girando
        post.assert_not_called()

    def test_foto_fora_do_padrao_descarta_so_aquele_anuncio(self):
        bom = {"id": "MLB1", "title": "Fone", "price": 90, "status": "active", "condition": "new",
               "permalink": "https://produto.mercadolivre.com.br/MLB-1-fone",
               "pictures": [{"secure_url": "https://exemplo.com/x.jpg"}],
               "thumbnail": "http://http2.mlstatic.com/b.jpg"}
        ruim = {"id": "MLB2", "title": "Mouse", "price": 50, "status": "active", "condition": "new",
                "permalink": "https://produto.mercadolivre.com.br/MLB-2-mouse", "thumbnail": ""}
        lote = [{"id": "MLB1", "status_code": 200, "body": bom}, {"id": "MLB2", "status_code": 200, "body": ruim}]
        api.diagnostico.clear()
        with patch.object(api, "_get", return_value=lote):
            ofertas = api._itens(["MLB1", "MLB2"], {"MLB1": 1, "MLB2": 2})
        self.assertEqual(["mercadolivre_MLB1"], [o["oferta_id"] for o in ofertas])
        self.assertEqual("https://http2.mlstatic.com/b.jpg", ofertas[0]["imageUrl"])   # caiu na miniatura
        self.assertEqual(1, api.diagnostico["item_descartado"])
        self.assertIn("Imagem do Mercado Livre", api.diagnostico["motivo_item_descartado"])
        api.diagnostico.clear()

    def test_foto_so_com_id_vira_endereco_do_mlstatic(self):
        self.assertEqual("https://http2.mlstatic.com/D_NQ_NP_730568-MLA9998_112025-O.webp",
                         api._imagem({"pictures": [{"id": "730568-MLA9998_112025"}]}))
        self.assertEqual("https://http2.mlstatic.com/D_NQ_NP_1234-MLB99-O.webp",
                         api._imagem({"thumbnail_id": "1234-MLB99", "thumbnail": ""}))
        with self.assertRaises(ValueError):
            api._imagem({"thumbnail_id": "../x"})

    def test_autorizacao_revogada_vira_erro_especifico(self):
        negado = resposta(400, {"error": "invalid_grant"})
        with patch.object(api.requests, "post", return_value=negado):
            with self.assertRaises(api.AcessoRevogado):
                api._access_token(agora=1000)

    def test_link_de_afiliado_substitui_marcadores_antigos(self):
        link = api.link_afiliado("https://www.mercadolivre.com.br/produto/p/MLB123?matt_tool=999&x=1")
        self.assertEqual("https://www.mercadolivre.com.br/produto/p/MLB123?x=1&matt_word=canaltabarato"
                         "&matt_tool=71195511", link)
        with self.assertRaises(Exception):
            api.link_afiliado("https://site-falso.com/p/MLB123")

    def test_sem_parametros_de_afiliado_nada_e_publicado(self):
        with patch.object(api.config, "MERCADOLIVRE_AFILIADO_PARAMETROS", ""):
            self.assertFalse(api.pode_publicar())
        self.assertTrue(api.pode_publicar())

    def test_rodizio_de_categorias(self):
        with patch.object(api.config, "MERCADOLIVRE_CATEGORIAS_POR_RODADA", 2):
            self.assertEqual(["MLB1574", "MLB5726"], api.categorias_da_rodada())
            self.assertEqual(["MLB1000", "MLB1574"], api.categorias_da_rodada())

    def test_mais_vendidos_de_produto_e_anuncio(self):
        def get(caminho, params=None):
            if caminho.startswith("/highlights/"):
                return {"content": [{"id": "MLB111", "type": "PRODUCT", "position": 1},
                                    {"id": "MLB222", "type": "ITEM", "position": 2}]}
            if caminho == "/products/MLB111":
                return {"name": "Air Fryer Mondial 4L", "permalink": "https://www.mercadolivre.com.br/air-fryer/p/MLB111",
                        "pictures": [{"url": "http://http2.mlstatic.com/a.jpg"}],
                        "buy_box_winner": {"price": 300, "original_price": 400}}
            if caminho == "/items/bulk":
                return [{"id": "MLB222", "status_code": 200, "body": {"id": "MLB222", "title": "Fone Bluetooth", "price": 90,
                         "original_price": None, "condition": "new", "status": "active",
                         "permalink": "https://produto.mercadolivre.com.br/MLB-222-fone",
                         "thumbnail": "https://http2.mlstatic.com/b.jpg"}}]
            raise AssertionError(caminho)
        with patch.object(api, "_get", side_effect=get), \
             patch.object(api.config, "MERCADOLIVRE_CATEGORIAS", ("MLB1574",)):
            ofertas = api.buscar_mais_vendidos()
        self.assertEqual(["mercadolivre_MLB111", "mercadolivre_MLB222"], [o["oferta_id"] for o in ofertas])
        air = ofertas[0]
        self.assertEqual(25, air["priceDiscountRate"])
        self.assertEqual("https://http2.mlstatic.com/a.jpg", air["imageUrl"])
        self.assertIn("matt_word=canaltabarato", air["productUrl"])
        self.assertEqual(1, air["_ml_mais_vendido"])
        self.assertEqual("", air["shopName"])
        self.assertEqual(0, ofertas[1]["priceDiscountRate"])

    def test_produto_sem_vencedor_usa_menor_preco_dos_anuncios(self):
        def get(caminho, params=None):
            if caminho.startswith("/highlights/"):
                return {"content": [{"id": "MLB111", "type": "PRODUCT", "position": 3}]}
            if caminho == "/products/MLB111":
                return {"name": "Cafeteira", "pictures": [{"url": "https://http2.mlstatic.com/c.jpg"}]}
            if caminho == "/products/MLB111/items":
                return {"results": [{"price": 250, "original_price": 300}, {"price": 220, "original_price": 280}]}
            raise AssertionError(caminho)
        with patch.object(api, "_get", side_effect=get), \
             patch.object(api.config, "MERCADOLIVRE_CATEGORIAS", ("MLB1574",)):
            ofertas = api.buscar_mais_vendidos()
        self.assertEqual(220, ofertas[0]["price"])
        self.assertEqual(21, ofertas[0]["priceDiscountRate"])
        self.assertIn("produto_preco_por_anuncio=1", api.resumo_diagnostico())

    def _buscar_com_recusa(self, produtos, recusados):
        def ler(caminho, *_, **__):
            if caminho.startswith("/highlights"):
                return {"content": [{"id": f"MLB{n}", "type": "PRODUCT", "position": n}
                                    for n in range(produtos)]}
            if int(caminho.rsplit("MLB", 1)[1]) < recusados:
                raise api.requests.HTTPError("403", response=Mock(status_code=403))
            return {}
        with patch.object(api, "categorias_da_rodada", return_value=["MLB1"]), \
             patch.object(api, "_produto_catalogo", side_effect=lambda pid, _: ler(f"/products/{pid}") and None), \
             patch.object(api, "_get", side_effect=ler):
            return api.buscar_mais_vendidos()

    def test_recusa_em_massa_pausa_a_busca_automatica_por_24_horas(self):
        self.assertEqual([], self._buscar_com_recusa(20, 20))
        self.assertTrue(api.busca_pausada())
        with patch.object(mercadolivre.config, "MERCADOLIVRE_LIST_URL", ""), \
             patch.object(mercadolivre, "_ofertas_da_extensao", return_value=[{"oferta_id": "m1"}]) as extensao, \
             patch.object(api, "buscar_mais_vendidos", return_value=[]) as busca:
            mercadolivre.buscar_ofertas()
            busca.assert_not_called()
            extensao.assert_called_once()   # a extensão continua valendo na pausa
            with patch.object(api.time, "time", return_value=api.time.time() + 25 * 3600):
                mercadolivre.buscar_ofertas()
            busca.assert_called_once()

    def test_poucas_recusas_nao_pausam_a_busca(self):
        self._buscar_com_recusa(20, 9)
        self.assertFalse(api.busca_pausada())

    def test_revalidacao_reaproveita_leitura_da_rodada(self):
        mercadolivre._ultima_leitura.update(em=0.0, ofertas=None)
        lista = [{"oferta_id": "mercadolivre_MLB9", "productName": "Item", "price": 10}]
        with patch.object(mercadolivre.config, "MERCADOLIVRE_LIST_URL", "https://meli.la/x"), \
             patch.object(mercadolivre, "_buscar_lista", return_value=lista) as lista_mock, \
             patch.object(api, "buscar_mais_vendidos", return_value=[]) as api_mock, \
             patch.object(api, "consultar", return_value={}) as consultar:
            mercadolivre.buscar_ofertas()
            achados = mercadolivre.consultar_produtos(["mercadolivre_MLB9"])
            mercadolivre.consultar_produtos(["mercadolivre_MLB777"])
        self.assertEqual(["mercadolivre_MLB9"], list(achados))
        lista_mock.assert_called_once()
        api_mock.assert_called_once()
        consultar.assert_called_once_with(["mercadolivre_MLB777"])
        mercadolivre._ultima_leitura.update(em=0.0, ofertas=None)

    def test_revalidacao_de_produto_de_catalogo_usa_os_anuncios(self):
        def get(caminho, params=None):
            if caminho == "/products/MLB111":
                return {"name": "Cafeteira", "pictures": [{"url": "https://http2.mlstatic.com/c.jpg"}]}
            if caminho == "/products/MLB111/items":
                return {"results": [{"price": 199, "original_price": 249}]}
            raise AssertionError(caminho)
        with patch.object(api, "_get", side_effect=get):
            achados = api.consultar(["mercadolivre_MLB111"])
        self.assertEqual(199, achados["mercadolivre_MLB111"]["price"])

    def test_prazo_da_promocao_vem_do_preco_atual_do_anuncio(self):
        def get(caminho, params=None):
            if caminho.startswith("/highlights/"):
                return {"content": [{"id": "MLB222", "type": "ITEM", "position": 1}]}
            if caminho == "/items/bulk":
                return [{"id": "MLB222", "status_code": 200, "body": {"id": "MLB222", "title": "Fone", "price": 90,
                         "original_price": 120, "condition": "new", "status": "active",
                         "permalink": "https://produto.mercadolivre.com.br/MLB-222-fone",
                         "thumbnail": "https://http2.mlstatic.com/b.jpg"}}]
            if caminho == "/items/MLB222/prices":
                return {"prices": [{"amount": 120, "conditions": {"end_time": None}},
                                   {"amount": 90, "conditions": {"end_time": "2099-01-01T03:00:00Z"}}]}
            raise AssertionError(caminho)
        with patch.object(api, "_get", side_effect=get), \
             patch.object(api.config, "MERCADOLIVRE_CATEGORIAS", ("MLB1574",)):
            ofertas = api.buscar_mais_vendidos()
        self.assertEqual(4070919600, ofertas[0]["expira_em"])
        self.assertIn("com_prazo=1", api.resumo_diagnostico())

    def test_prazo_recusado_para_de_consultar_por_7_dias(self):
        recusa = api.requests.HTTPError(response=Mock(status_code=403))
        with patch.object(api, "_get", side_effect=recusa) as get:
            self.assertIsNone(api._fim_promocao("MLB1", 90))
            self.assertIsNone(api._fim_promocao("MLB2", 90))
        get.assert_called_once()

    def test_revalidacao_devolve_copia_e_nao_apaga_a_oferta_publicada(self):
        mercadolivre._ultima_leitura.update(em=0.0, ofertas=None)
        lista = [{"oferta_id": "mercadolivre_MLB9", "productName": "Item", "price": 10}]
        with patch.object(mercadolivre.config, "MERCADOLIVRE_LIST_URL", "https://meli.la/x"), \
             patch.object(mercadolivre, "_buscar_lista", return_value=lista), \
             patch.object(api, "buscar_mais_vendidos", return_value=[]):
            candidata = mercadolivre.buscar_ofertas()[0]
            atual = mercadolivre.revalidar_oferta(candidata)
        self.assertIsNot(candidata, atual)
        # O que main._revalidar_antes_de_publicar faz com a oferta:
        candidata.clear()
        candidata.update(atual)
        self.assertEqual("mercadolivre_MLB9", candidata["oferta_id"])
        mercadolivre._ultima_leitura.update(em=0.0, ofertas=None)

    def test_falha_da_api_nao_derruba_a_lista(self):
        lista = [{"oferta_id": "mercadolivre_MLB9", "productName": "Item da lista", "price": 10}]
        with patch.object(mercadolivre.config, "MERCADOLIVRE_LIST_URL", "https://meli.la/x"), \
             patch.object(mercadolivre, "_buscar_lista", return_value=lista), \
             patch.object(api, "buscar_mais_vendidos", side_effect=RuntimeError("fora")):
            self.assertEqual(lista, mercadolivre.buscar_ofertas())

    def test_lista_e_api_sao_somadas_sem_repetir(self):
        lista = [{"oferta_id": "mercadolivre_MLB1", "productName": "Lista", "price": 10}]
        mais = [{"oferta_id": "mercadolivre_MLB1", "productName": "API", "price": 9},
                {"oferta_id": "mercadolivre_MLB2", "productName": "API 2", "price": 20}]
        with patch.object(mercadolivre.config, "MERCADOLIVRE_LIST_URL", "https://meli.la/x"), \
             patch.object(mercadolivre, "_buscar_lista", return_value=lista), \
             patch.object(api, "buscar_mais_vendidos", return_value=mais):
            ofertas = mercadolivre.buscar_ofertas()
        self.assertEqual(["Lista", "API 2"], [o["productName"] for o in ofertas])


if __name__ == "__main__":
    unittest.main()


class AnuncioProibidoTest(unittest.TestCase):
    def _http(self, status):
        import mercadolivre_api as api
        from unittest.mock import Mock
        return api.requests.HTTPError(response=Mock(status_code=status))

    def test_403_no_item_tenta_a_leitura_em_lote(self):
        import mercadolivre_api as api
        from unittest.mock import patch
        item = {"id": "MLB4079863189", "title": " Lanterna  Tática ", "price": 89.9, "status": "active",
                "available_quantity": 3, "permalink": "https://produto.mercadolivre.com.br/MLB-4079863189",
                "pictures": [{"secure_url": "https://http2.mlstatic.com/a.jpg"}]}
        respostas = {"/items/MLB4079863189": self._http(403), "/items/bulk": [{"id": "MLB4079863189", "status_code": 200, "body": item}]}

        def falso(caminho, params=None):
            r = respostas[caminho]
            if isinstance(r, Exception):
                raise r
            return r
        with patch.object(api, "_get", side_effect=falso):
            lido = api.ler_monitorado("MLB4079863189", "anuncio")
        self.assertEqual((lido["preco"], lido["nome"], lido["disponivel"]), (89.9, "Lanterna Tática", True))

    def test_403_nos_dois_caminhos_continua_erro(self):
        import mercadolivre_api as api
        from unittest.mock import patch
        respostas = {"/items/MLB1": self._http(403), "/items/bulk": [{"id": "MLB1", "status_code": 403, "body": {"message": "forbidden"}}]}

        def falso(caminho, params=None):
            r = respostas[caminho]
            if isinstance(r, Exception):
                raise r
            return r
        with patch.object(api, "_get", side_effect=falso):
            with self.assertRaises(api.requests.HTTPError):
                api.ler_monitorado("MLB1", "anuncio")
