import unittest
from unittest.mock import patch

import mercadolivre


HTML = """
<div class="andes-card lists-card poly-card">
  <img class="poly-component__picture" src="https://http2.mlstatic.com/cafe.webp"
       alt="Café Gourmet 250g">
  <div class="poly-card__content">
    <a class="poly-component__title"
       href="https://www.mercadolivre.com.br/cafe/p/MLB23766416?matt_tool=71195511&amp;x=1#source=lists&amp;tracking_id=abc&amp;wid=MLB3340103325">Café Gourmet 250g</a>
    <span class="poly-component__seller">Por 3 Corações</span>
    <s class="poly-price__previous" aria-label="Antes: 37 reais com 16 centavos"></s>
    <span class="poly-price__amount" aria-label="Agora: 28 reais com 90 centavos"></span>
    <span class="poly-price__disc--pill">22% OFF</span>
    <span class="poly-reviews__rating">4.9</span>
  </div>
</div>
<div class="andes-card lists-card poly-card">
  <img class="poly-component__picture" src="https://http2.mlstatic.com/iphone.webp"
       alt="iPhone 17 256 gb">
  <a class="poly-component__title"
     href="https://www.mercadolivre.com.br/iphone/p/MLB1055308917#source=lists&amp;wid=MLB7590894102">iPhone 17 256&nbsp;gb</a>
  <s class="poly-price__previous" aria-label="Antes: 7999 reais"></s>
  <span class="poly-price__amount" aria-label="Agora: 5039 reais"></span>
  <span class="poly-price__disc--pill">36% OFF</span>
</div>
"""
URL_LISTA = "https://www.mercadolivre.com.br/social/canal/lists/lista"


class MercadoLivreTest(unittest.TestCase):
    def setUp(self):
        mercadolivre._ultima_leitura.update(em=0.0, ofertas=None)

    def test_parseia_lista_e_preserva_link_rastreado(self):
        lista_rastreada = URL_LISTA + "?matt_tool=71195511&forceInApp=true"
        with patch.object(mercadolivre, "_baixar_html", return_value=(HTML, lista_rastreada)), \
             patch.object(mercadolivre.config, "MERCADOLIVRE_LIST_URL", "https://meli.la/x"), \
             patch.object(mercadolivre.config, "MERCADOLIVRE_FETCH_LIMIT", 150):
            ofertas = mercadolivre.buscar_ofertas()

        self.assertEqual(2, len(ofertas))
        cafe = ofertas[0]
        self.assertEqual("mercadolivre_MLB3340103325", cafe["oferta_id"])
        self.assertEqual(28.90, cafe["price"])
        self.assertEqual(37.16, cafe["precoOriginal"])
        self.assertEqual(22, cafe["priceDiscountRate"])
        self.assertEqual(4.9, cafe["ratingStar"])
        self.assertEqual("3 Corações", cafe["shopName"])
        self.assertIn("tracking_id=abc", cafe["productUrl"])
        self.assertIn("matt_tool=71195511", cafe["productUrl"])
        self.assertIn("matt_tool=71195511", ofertas[1]["productUrl"])
        self.assertNotIn("forceInApp", ofertas[1]["productUrl"])
        self.assertTrue(cafe["curadoriaManual"])
        self.assertEqual("iPhone 17 256 gb", ofertas[1]["productName"])

    def test_gerar_link_rejeita_dominio_estranho(self):
        with self.assertRaises(ValueError):
            mercadolivre.gerar_link("https://exemplo.com/produto")

    def test_marcador_existente_do_produto_nao_e_substituido(self):
        url = mercadolivre._adicionar_marcadores_lista(
            "https://www.mercadolivre.com.br/p/MLB1?matt_tool=original#tracking_id=x",
            URL_LISTA + "?matt_tool=lista",
        )
        self.assertIn("matt_tool=original", url)
        self.assertNotIn("matt_tool=lista", url)

    def test_prazo_explicito_da_lista_e_preservado(self):
        html = HTML.replace('class="andes-card lists-card poly-card"',
                            'class="andes-card lists-card poly-card" data-deal-end-date="2026-09-19T10:00:00Z"', 1)
        with patch.object(mercadolivre, "_baixar_html", return_value=(html, URL_LISTA)), \
             patch.object(mercadolivre.config, "MERCADOLIVRE_LIST_URL", "https://meli.la/x"):
            self.assertEqual("2026-09-19T10:00:00Z", mercadolivre.buscar_ofertas()[0]["expira_em"])

    def test_consulta_produtos_retorna_apenas_os_que_continuam_na_lista(self):
        with patch.object(mercadolivre, "_baixar_html", return_value=(HTML, URL_LISTA)), \
             patch.object(mercadolivre.config, "MERCADOLIVRE_LIST_URL", "https://meli.la/x"), \
             patch.object(mercadolivre.config, "MERCADOLIVRE_FETCH_LIMIT", 150):
            encontrados = mercadolivre.consultar_produtos([
                "mercadolivre_MLB3340103325", "mercadolivre_MLB0000000000"
            ])

        self.assertEqual(["mercadolivre_MLB3340103325"], list(encontrados))
        self.assertEqual(28.90, encontrados["mercadolivre_MLB3340103325"]["price"])

    def test_revalidacao_informa_quando_produto_saiu_da_lista(self):
        with patch.object(mercadolivre, "buscar_ofertas", return_value=[]):
            self.assertIsNone(mercadolivre.revalidar_oferta({
                "oferta_id": "mercadolivre_MLB3340103325"
            }))

    def test_preco_com_milhar_e_centavos(self):
        self.assertEqual(5039, mercadolivre._preco_por_rotulo("Agora: 5039 reais"))
        self.assertEqual(1234.56, mercadolivre._preco_por_rotulo(
            "Agora: 1.234 reais com 56 centavos"
        ))

    def test_link_da_lista_recebe_matt_word_configurado(self):
        from unittest.mock import patch
        with patch.object(mercadolivre.config, "MERCADOLIVRE_AFILIADO_PARAMETROS",
                          "matt_word=canaltabarato&matt_tool=71195511"):
            url = mercadolivre._adicionar_marcadores_lista(
                "https://www.mercadolivre.com.br/produto/p/MLB1?x=1",
                "https://www.mercadolivre.com.br/social/fulano/lists/1?matt_tool=71195511&forceInApp=true")
        self.assertEqual("https://www.mercadolivre.com.br/produto/p/MLB1?x=1&matt_tool=71195511"
                         "&matt_word=canaltabarato", url)

    def test_preco_em_espanhol_como_a_pagina_passou_a_mostrar(self):
        self.assertEqual(151.5, mercadolivre._preco_por_rotulo(
            "Ahora: 151 reales con 50 centavos"))
        self.assertEqual(1202, mercadolivre._preco_por_rotulo("Antes: 1.202 reales"))

    def test_id_de_anuncio_sem_pagina_de_catalogo(self):
        self.assertEqual("MLB4049176847", mercadolivre._id_produto(
            "https://produto.mercadolivre.com.br/MLB-4049176847-calca-wide-cargo-jeans-_JM"))

    def test_importa_todas_as_paginas_da_lista(self):
        segunda = HTML.replace("MLB3340103325", "MLB1111111111").replace(
            "MLB7590894102", "MLB2222222222"
        )
        with patch.object(mercadolivre, "_baixar_html", side_effect=[
            (HTML, URL_LISTA), (segunda, URL_LISTA + "?page=2"),
            (segunda, URL_LISTA + "?page=3"),
        ]) as baixar, patch.object(
            mercadolivre.config, "MERCADOLIVRE_LIST_URL", "https://meli.la/x"
        ), patch.object(mercadolivre.config, "MERCADOLIVRE_FETCH_LIMIT", 150):
            ofertas = mercadolivre.buscar_ofertas()
        self.assertEqual(4, len(ofertas))
        self.assertEqual(URL_LISTA + "?page=2", baixar.call_args_list[1].args[0])
        self.assertEqual(URL_LISTA + "?page=3", baixar.call_args_list[2].args[0])

    def test_lista_quebrada_avisa_mesmo_com_a_api_funcionando(self):
        da_api = {"oferta_id": "mercadolivre_MLB9", "productName": "Fone"}
        with patch.object(mercadolivre.config, "MERCADOLIVRE_LIST_URL", URL_LISTA), \
             patch.object(mercadolivre, "_buscar_lista",
                          side_effect=RuntimeError("Nenhuma oferta válida")), \
             patch.object(mercadolivre.mercadolivre_api, "pode_publicar", return_value=True), \
             patch.object(mercadolivre.mercadolivre_api, "buscar_mais_vendidos",
                          return_value=[da_api]), \
             patch.object(mercadolivre.mercadolivre_api, "resumo_diagnostico", return_value=""), \
             patch.object(mercadolivre.monitor, "avisar_falha_lista") as avisar:
            ofertas = mercadolivre.buscar_ofertas()
        self.assertEqual(["mercadolivre_MLB9"], [o["oferta_id"] for o in ofertas])
        avisar.assert_called_once()
        self.assertEqual("Mercado Livre (lista manual)", avisar.call_args.args[0])
        self.assertIn("API", avisar.call_args.kwargs["impacto"])


    def _com_api_vazia(self, copia):
        return [patch.object(mercadolivre.config, "MERCADOLIVRE_LIST_URL", ""),
                patch.object(mercadolivre.mercadolivre_api, "pode_publicar", return_value=True),
                patch.object(mercadolivre.mercadolivre_api, "buscar_mais_vendidos", return_value=[]),
                patch.object(mercadolivre.mercadolivre_api, "resumo_diagnostico", return_value=""),
                patch.object(mercadolivre.mercadolivre_api.config, "MERCADOLIVRE_AFILIADO_PARAMETROS",
                             "matt_word=canaltabarato&matt_tool=71195511"),
                patch.object(mercadolivre.site_publisher, "ler_lista_mercadolivre", return_value=copia),
                patch.object(mercadolivre.monitor, "avisar_copia_mercadolivre")]

    def test_api_sem_ofertas_usa_a_copia_da_extensao_com_link_de_afiliado(self):
        import time
        itens = [{"id": "MLB5410852112", "product_id": "MLB24028629", "title": "Fone P20i", "price": 118.75,
                  "original_price": 149.9, "image": "https://http2.mlstatic.com/D_Q_NP_2X_1-AB.webp",
                  "url": "https://www.mercadolivre.com.br/fone/p/MLB24028629", "position": 1, "pix": True},
                 {"id": "MLB1234567", "title": "Foto ruim", "price": 10, "image": "https://evil.com/a.webp",
                  "url": "https://www.mercadolivre.com.br/x/p/MLB1"}]
        remendos = self._com_api_vazia((time.time() - 1800, itens))
        for r in remendos:
            r.start()
        try:
            ofertas = mercadolivre.buscar_ofertas()
        finally:
            for r in reversed(remendos):
                r.stop()
        self.assertEqual(["mercadolivre_MLB24028629"], [o["oferta_id"] for o in ofertas])
        oferta = ofertas[0]
        self.assertEqual((118.75, 149.9, 21, 1), (oferta["price"], oferta["precoOriginal"],
                                                  oferta["priceDiscountRate"], oferta["_ml_mais_vendido"]))
        self.assertIn("matt_tool=71195511", oferta["productUrl"])
        self.assertTrue(oferta["precoNoPix"])

    def test_copia_velha_ou_ausente_nao_vira_oferta(self):
        import time
        item = {"id": "MLB5410852112", "title": "Fone", "price": 10,
                "image": "https://http2.mlstatic.com/a.webp", "url": "https://www.mercadolivre.com.br/p/MLB1"}
        for copia in (None, (time.time() - 25 * 3600, [item])):
            remendos = self._com_api_vazia(copia)
            for r in remendos:
                r.start()
            try:
                with self.assertRaises(RuntimeError):
                    mercadolivre.buscar_ofertas()
            finally:
                for r in reversed(remendos):
                    r.stop()


    def test_copia_velha_avisa_o_admin_e_copia_em_dia_rearma(self):
        import time
        item = {"id": "MLB5410852112", "title": "Fone", "price": 10,
                "image": "https://http2.mlstatic.com/a.webp", "url": "https://www.mercadolivre.com.br/p/MLB1"}
        with patch.object(mercadolivre.site_publisher, "ler_lista_mercadolivre",
                          return_value=(time.time() - 26 * 3600, [item])), \
             patch.object(mercadolivre.monitor, "avisar_copia_mercadolivre") as avisar:
            self.assertEqual([], mercadolivre._ofertas_da_extensao())
        self.assertAlmostEqual(26, avisar.call_args.args[0], delta=0.1)
        with patch.object(mercadolivre.site_publisher, "ler_lista_mercadolivre",
                          return_value=(time.time() - 600, [item])), \
             patch.object(mercadolivre.monitor, "avisar_copia_mercadolivre") as avisar:
            mercadolivre._ofertas_da_extensao()
        avisar.assert_called_once_with(None)

    def test_link_de_catalogo_abre_no_anuncio_que_a_lista_mostrou(self):
        import time
        item = {"id": "MLB3392895409", "product_id": "MLB40583845", "title": "Lavadora Kärcher",
                "price": 263.12, "original_price": 499.9, "image": "https://http2.mlstatic.com/a.webp",
                "url": "https://www.mercadolivre.com.br/lavadora/p/MLB40583845", "seen_at": time.time() - 300}
        with patch.object(mercadolivre.site_publisher, "ler_lista_mercadolivre",
                          return_value=(time.time() - 300, [item])), \
             patch.object(mercadolivre.monitor, "avisar_copia_mercadolivre"), \
             patch.object(mercadolivre.mercadolivre_api.config, "MERCADOLIVRE_AFILIADO_PARAMETROS",
                          "matt_word=canaltabarato&matt_tool=71195511"):
            oferta, = mercadolivre._ofertas_da_extensao()
        self.assertEqual("mercadolivre_MLB40583845", oferta["oferta_id"])
        self.assertEqual("https://www.mercadolivre.com.br/lavadora/p/MLB40583845"
                         "?pdp_filters=item_id%3AMLB3392895409&matt_word=canaltabarato&matt_tool=71195511",
                         oferta["productUrl"])
        # A etiqueta do canal troca só o matt_word; o vendedor fixado fica.
        link = mercadolivre.gerar_link(oferta["productUrl"], "telegram")
        self.assertIn("pdp_filters=item_id%3AMLB3392895409", link)
        self.assertIn("matt_tool=71195511", link)

    def test_cupom_do_anuncio_so_quando_o_desconto_vale_a_linha(self):
        ler = mercadolivre.cupom_da_pagina
        self.assertEqual({"preco": 183, "percentual": 20, "teto": 15},
                         ler({"price": 183, "percent": 20, "cap": 15}, 194.92))
        self.assertEqual({"tira": 8}, ler({"off": 8}, 50))
        for bruto, preco in ((None, 100), ({"price": 99}, 100), ({"price": 20}, 100), ({"off": 1}, 100),
                             ({"off": 90}, 100), ({"price": "x"}, 100), ("183", 100), ({}, 0)):
            self.assertEqual({}, ler(bruto, preco), (bruto, preco))

    def test_patrocinado_vira_link_direto_do_produto(self):
        import time
        ruim = "https://click1.mercadolivre.com.br/mclics/clicks/external/MLB/count"
        base = {"title": "Whey", "price": 69.99, "original_price": 104.9, "url": ruim,
                "image": "https://http2.mlstatic.com/a.webp", "seen_at": time.time() - 300}
        itens = [dict(base, id="MLB6287367236", product_id="MLB79160251"),
                 dict(base, id="MLB6287367237", product_id=None)]
        with patch.object(mercadolivre.site_publisher, "ler_lista_mercadolivre",
                          return_value=(time.time() - 300, itens)), \
             patch.object(mercadolivre.monitor, "avisar_copia_mercadolivre"), \
             patch.object(mercadolivre.mercadolivre_api.config, "MERCADOLIVRE_AFILIADO_PARAMETROS",
                          "matt_word=canaltabarato&matt_tool=71195511"):
            ofertas = mercadolivre._ofertas_da_extensao()
        # Sem o código do catálogo não há link direto: a oferta fica de fora.
        self.assertEqual(["https://www.mercadolivre.com.br/p/MLB79160251"
                          "?pdp_filters=item_id%3AMLB6287367236&matt_word=canaltabarato&matt_tool=71195511"],
                         [o["productUrl"] for o in ofertas])

    def test_link_de_patrocinado_nunca_e_publicado(self):
        ruim = "https://click1.mercadolivre.com.br/mclics/clicks/external/MLB/count?matt_tool=1"
        with self.assertRaises(ValueError):
            mercadolivre.gerar_link(ruim, "bluesky")
        with self.assertRaises(ValueError):
            mercadolivre.mercadolivre_api.link_afiliado(ruim)
        self.assertFalse(mercadolivre.mercadolivre_api.eh_link_de_anuncio(
            "https://www.mercadolivre.com.br/click-1/p/MLB1"))

    def test_anuncio_fora_do_catalogo_e_id_invalido_mantem_o_link(self):
        anuncio = "https://produto.mercadolivre.com.br/MLB-123-fone-_JM"
        self.assertEqual(anuncio, mercadolivre._url_do_vendedor(anuncio, "MLB123"))
        catalogo = "https://www.mercadolivre.com.br/fone/p/MLB1"
        self.assertEqual(catalogo, mercadolivre._url_do_vendedor(catalogo, "x<script>"))
        self.assertEqual(catalogo, mercadolivre._url_do_vendedor(catalogo, None))
        # Não duplica o filtro se a URL já vier com um.
        self.assertEqual(catalogo + "?pdp_filters=item_id%3AMLB9",
                         mercadolivre._url_do_vendedor(catalogo + "?pdp_filters=item_id:MLB8", "MLB9"))

    def test_produto_lido_ha_mais_de_90_min_fica_de_fora(self):
        import time
        agora = time.time()
        base = {"title": "Fone", "price": 10, "image": "https://http2.mlstatic.com/a.webp",
                "url": "https://www.mercadolivre.com.br/fone/p/MLB1"}
        itens = [dict(base, id="MLB11", product_id="MLB21", seen_at=agora - 100 * 60),
                 dict(base, id="MLB12", product_id="MLB22", seen_at=(agora - 30 * 60) * 1000),
                 dict(base, id="MLB13", product_id="MLB23")]  # sem hora: vale a da cópia
        with patch.object(mercadolivre.site_publisher, "ler_lista_mercadolivre",
                          return_value=(agora - 20 * 60, itens)), \
             patch.object(mercadolivre.monitor, "avisar_copia_mercadolivre"), \
             patch.object(mercadolivre.config, "MERCADOLIVRE_ITEM_MAX_MINUTOS", 90):
            ofertas = mercadolivre._ofertas_da_extensao()
        self.assertEqual(["mercadolivre_MLB22", "mercadolivre_MLB23"], [o["oferta_id"] for o in ofertas])


if __name__ == "__main__":
    unittest.main()


class EtiquetaPorCanalTest(unittest.TestCase):
    def test_cada_canal_sai_com_a_sua_etiqueta_e_sempre_com_o_matt_tool(self):
        from unittest.mock import patch
        import mercadolivre_api
        url = ("https://www.mercadolivre.com.br/produto/p/MLB1?x=1"
               "&matt_word=canaltabarato&matt_tool=71195511")
        etiquetas = {"telegram": "tbtelegram", "bsky": "tbbluesky", "x": "tbx",
                     "facebook": "tbfacebook", "site": "tbsite"}
        with patch.object(mercadolivre.config, "MERCADOLIVRE_ETIQUETAS_CANAIS", etiquetas), \
             patch.object(mercadolivre.config, "MERCADOLIVRE_AFILIADO_PARAMETROS",
                          "matt_word=canaltabarato&matt_tool=71195511"):
            for canal, etiqueta in etiquetas.items():
                link = mercadolivre.gerar_link(url, canal)
                self.assertEqual("https://www.mercadolivre.com.br/produto/p/MLB1?x=1"
                                 f"&matt_word={etiqueta}&matt_tool=71195511", link)
            # Canal sem etiqueta configurada fica com a padrão.
            self.assertEqual(url, mercadolivre.gerar_link(url, "instagram"))
            self.assertEqual(url, mercadolivre.gerar_link(url, None))
            # Sem matt_tool não há comissão: não mexe no link.
            sem_tool = "https://www.mercadolivre.com.br/produto/p/MLB1?matt_word=canaltabarato"
            self.assertEqual(sem_tool, mercadolivre.gerar_link(sem_tool, "bsky"))
            # Páginas da loja e de cupons do site usam a etiqueta do site.
            self.assertEqual("https://www.mercadolivre.com.br/cupons?matt_word=tbsite&matt_tool=71195511",
                             mercadolivre_api.link_afiliado("https://www.mercadolivre.com.br/cupons", "site"))
            self.assertEqual("https://www.mercadolivre.com.br/cupons?matt_word=canaltabarato&matt_tool=71195511",
                             mercadolivre_api.link_afiliado("https://www.mercadolivre.com.br/cupons"))

    def test_etiquetas_invalidas_na_variavel_sao_ignoradas(self):
        import importlib, os
        from unittest.mock import patch
        import config
        with patch.dict(os.environ, {"MERCADOLIVRE_ETIQUETAS_CANAIS": "telegram=tbtelegram, bsky = tb bluesky,x=,=y"}):
            importlib.reload(config)
            self.assertEqual({"telegram": "tbtelegram"}, config.MERCADOLIVRE_ETIQUETAS_CANAIS)
        importlib.reload(config)
