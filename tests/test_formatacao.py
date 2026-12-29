import unittest
from unittest.mock import patch

import bluesky
import desempenho
import facebook
import telegram_poster as telegram


class FormatacaoTest(unittest.TestCase):
    def _oferta_historico(self, **extra):
        oferta = {"fonte": "Shopee", "productName": "Panela antiaderente",
                  "price": 79.9, "priceDiscountRate": 50,
                  "_historico_preco": {"dias_observados": 10,
                                       "minimo_anterior": 99.9, "desde_dias": 18}}
        oferta.update(extra)
        return oferta

    def test_aviso_de_prazo_so_com_menos_de_24h(self):
        agora = 1_000_000
        self.assertEqual("⏰ Termina em 3 h", telegram.linha_prazo({"expira_em": agora + 3 * 3600 + 50}, agora))
        self.assertEqual("⏰ Termina em 25 min", telegram.linha_prazo({"expira_em": agora + 25 * 60}, agora))
        self.assertEqual("", telegram.linha_prazo({"expira_em": agora + 30 * 3600}, agora))
        self.assertEqual("", telegram.linha_prazo({"expira_em": agora - 10}, agora))
        self.assertEqual("", telegram.linha_prazo({}, agora))

    def test_menor_preco_aparece_so_com_historico_suficiente(self):
        self.assertEqual("📉 Menor preço que vimos nos últimos 18 dias",
                         telegram.linha_historico(self._oferta_historico()))
        pouco = self._oferta_historico(_historico_preco={
            "dias_observados": 3, "minimo_anterior": 99.9, "desde_dias": 3})
        self.assertEqual("", telegram.linha_historico(pouco))
        mais_caro = self._oferta_historico(price=105)
        self.assertEqual("", telegram.linha_historico(mais_caro))
        self.assertEqual("", telegram.linha_historico({"price": 50}))

    def test_queda_desde_ultimo_post_tem_prioridade(self):
        oferta = self._oferta_historico(_motivo="queda_preco",
                                        _preco_publicacao_anterior=120)
        self.assertEqual("📉 Baixou de R$ 120,00 desde o nosso último post",
                         telegram.linha_historico(oferta))

    def test_historico_entra_na_legenda_do_telegram_e_do_bluesky(self):
        oferta = self._oferta_historico()
        legenda = telegram.montar_legenda(oferta, "https://shope.ee/x")
        self.assertIn("<b>📉 Menor preço que vimos nos últimos 18 dias</b>", legenda)
        texto, _ = bluesky.montar_texto(oferta, "https://shope.ee/x")
        self.assertIn("📉 Menor preço", texto)

    def test_bluesky_encurta_o_titulo_antes_de_tirar_o_historico(self):
        titulo = " ".join(f"palavra{i}" for i in range(40))
        oferta = self._oferta_historico(productName=titulo, shopName="Loja",
                                        cupom="CUPOMLONGO2026",
                                        cupomCondicao="Válido para compras acima de R$ 99 no app " * 2)
        texto, _ = bluesky.montar_texto(oferta, "https://shope.ee/x")
        self.assertLessEqual(len(texto), 300)
        self.assertIn("📉", texto)          # a marca do canal (28/12/2026)
        self.assertGreaterEqual(len(texto.split("\n")[0]), 45)

    def test_chamada_humana_fica_desligada_por_padrao(self):
        oferta = {
            "fonte": "Shopee", "productName": "Panela antiaderente",
            "price": 79.9, "priceDiscountRate": 50, "variante": "A",
        }
        legenda = telegram.montar_legenda(oferta, "https://shope.ee/x")
        chamada = desempenho.chamada_humana(oferta)
        self.assertNotIn(chamada, legenda)
        self.assertTrue(legenda.startswith("<b>Panela antiaderente</b>"))
        self.assertNotIn("OFERTA", legenda)

        texto, _ = bluesky.montar_texto(oferta, "https://shope.ee/x")
        self.assertNotIn(chamada, texto)
        self.assertTrue(texto.startswith("Panela antiaderente"))
        self.assertNotIn("OFERTA", texto)

    def test_variante_b_comeca_objetiva_sem_chamada_de_categoria(self):
        oferta = {
            "fonte": "Shopee", "productName": "Panela antiaderente",
            "price": 79.9, "priceDiscountRate": 50, "variante": "B",
        }
        with patch.object(telegram.experimentos.config,
                          "AB_TEST_ATIVO", True):
            legenda = telegram.montar_legenda(oferta, "https://shope.ee/x")
        self.assertNotIn("facilitar a rotina", legenda)
        self.assertNotIn("OFERTA", legenda)
        self.assertIn("<b>Panela antiaderente</b>\n\n💰", legenda)
        self.assertIn("Panela antiaderente", legenda)

        texto, _ = bluesky.montar_texto(oferta, "https://shope.ee/x")
        self.assertTrue(texto.startswith("Panela antiaderente\n\n💰"))
        self.assertNotIn("OFERTA", texto)

    def test_chamadas_respeitam_limites(self):
        for desconto in (39, 40, 70, 71, 90):
            self.assertEqual("", telegram.abertura(desconto))

    def test_nao_inventa_preco_original_nem_parcelamento(self):
        oferta = {"fonte": "Shopee", "productName": "Produto", "price": 50,
                  "priceDiscountRate": 50}
        legenda = telegram.montar_legenda(oferta, "https://exemplo.test")
        self.assertNotIn("De <s>", legenda)
        self.assertNotIn("Parcelamento", legenda)
        self.assertIn("R$ 50,00", legenda)

    def test_usa_preco_original_quando_real_e_maior(self):
        oferta = {"fonte": "Shopee", "productName": "Produto", "price": 50,
                  "precoOriginal": 100, "priceDiscountRate": 50}
        self.assertIn("De <s>R$ 100,00</s>", telegram.montar_legenda(oferta, "https://x.test"))

    def test_queda_que_antecipa_repeticao_preserva_padrao_da_legenda(self):
        oferta = {"fonte": "Shopee", "productName": "Panela antiaderente",
                  "price": 80, "_motivo": "queda_preco",
                  "_preco_publicacao_anterior": 100, "variante": "B"}
        legenda = telegram.montar_legenda(oferta, "https://shope.ee/x")
        texto, _ = bluesky.montar_texto(oferta, "https://shope.ee/x")
        self.assertNotIn("Reapareceu", legenda)
        self.assertNotIn("Reapareceu", texto)

    def test_post_normal_nao_recebe_aviso_de_repeticao(self):
        oferta = {"fonte": "Shopee", "productName": "Panela antiaderente",
                  "price": 80, "_motivo": "inedita",
                  "_preco_publicacao_anterior": 100}
        self.assertNotIn("Reapareceu", telegram.montar_legenda(oferta, "https://shope.ee/x"))

    def test_titulo_nao_e_cortado_no_separador(self):
        titulo = "Conjunto completo de acessórios: Teclado, mouse e headset gamer"
        self.assertEqual(titulo, telegram.limpar_titulo(titulo))

    def test_titulo_remove_etiqueta_promocional_e_respeita_limite(self):
        titulo = "【Novo 2025】Ventilador portátil " + "muito potente " * 20
        with patch.object(telegram.config, "TITULO_MAX_CARACTERES", 90):
            limpo = telegram.limpar_titulo(titulo)
        self.assertNotIn("Novo 2025", limpo)
        self.assertLessEqual(len(limpo), 90)
        self.assertTrue(limpo.endswith("…"))

    def test_amazon_usa_mesmo_formato_e_moeda_brasileira(self):
        oferta = {"fonte": "Amazon", "productName": "Pipoqueira elétrica",
                  "price": 109.23, "precoOriginal": 190,
                  "priceDiscountRate": 42, "variante": "B"}
        legenda = telegram.montar_legenda(oferta, "https://amazon.test/x")
        self.assertIn("R$ 109,23", legenda)
        self.assertIn("COMPRAR NA AMAZON", legenda)
        self.assertIn("🛒 ", legenda)
        self.assertNotIn("Publicidade", legenda)
        self.assertNotIn("OFERTA", legenda)

    def test_bluesky_tambem_nao_inventa_preco_original(self):
        texto, _ = bluesky.montar_texto({"fonte": "Shopee", "productName": "Produto",
            "price": 50, "priceDiscountRate": 50}, "https://x.test")
        self.assertNotIn("De R$", texto)

    def test_ad_em_todas_as_ofertas_sem_palavra_publicidade(self):
        for fonte in ("Shopee", "Mercado Livre", "AliExpress", "Amazon"):
            oferta = {"fonte": fonte, "productName": "Produto", "price": 50}
            legenda = telegram.montar_legenda(oferta, "https://oferta.test")
            texto, _ = bluesky.montar_texto(oferta, "https://oferta.test")
            self.assertIn("🛒 ", legenda)
            self.assertIn("🛒 ", texto)
            self.assertNotIn("Publicidade", legenda)
            self.assertNotIn("Publicidade", texto)

    def test_link_do_telegram_e_escapado_no_html(self):
        oferta = {"fonte": "Shopee", "productName": "Produto", "price": 50}
        link = 'https://oferta.test/?busca="><b>ataque</b>'
        legenda = telegram.montar_legenda(oferta, link)
        self.assertNotIn('"><b>ataque</b>', legenda)
        self.assertIn('&quot;&gt;&lt;b&gt;ataque&lt;/b&gt;', legenda)

    def test_telegram_rejeita_link_que_nao_e_https(self):
        oferta = {"fonte": "Shopee", "productName": "Produto", "price": 50}
        with self.assertRaises(ValueError):
            telegram.montar_legenda(oferta, "javascript:alert(1)")

    def test_link_de_compartilhar_inseguro_e_omitido(self):
        oferta = {"fonte": "Shopee", "productName": "Produto", "price": 50}
        with patch.object(telegram.config, "LINK_COMPARTILHAR", "javascript:alert(1)"):
            legenda = telegram.montar_legenda(oferta, "https://oferta.test")
        self.assertNotIn("Compartilhe o canal", legenda)

    def test_oferta_tem_um_unico_caminho_de_compra_sem_compartilhamento(self):
        oferta = {"fonte": "Shopee", "productName": "Panela antiaderente",
                  "price": 50, "priceDiscountRate": 50}
        with patch.object(telegram.config, "LINK_COMPARTILHAR",
                          "https://t.me/CanalTaBarato"):
            legenda = telegram.montar_legenda(oferta, "https://oferta.test")
        self.assertNotIn(desempenho.chamada_humana(oferta), legenda)
        self.assertEqual(1, legenda.count("COMPRAR"))
        self.assertNotIn("Compartilhe", legenda)

    def test_preco_no_pix_do_mercado_livre_aparece_no_post_e_no_site(self):
        oferta = {"fonte": "Mercado Livre", "productName": "Controle PS5",
                  "price": 371.07, "precoOriginal": 562.02, "precoNoPix": True}
        self.assertIn("R$ 371,07</b> no Pix", telegram.montar_legenda(oferta, "https://oferta.test"))
        texto, _ = bluesky.montar_texto(oferta, "https://oferta.test")
        self.assertIn("R$ 371,07 no Pix", texto)
        self.assertEqual("Preço no Pix", telegram.rotulo_pagamento(oferta))
        self.assertIsNone(telegram.rotulo_pagamento({"price": 10}))
        self.assertEqual("Preço no app", telegram.rotulo_pagamento({"precoNoApp": True}))

    def test_cupom_e_preco_no_app_so_aparecem_quando_informados(self):
        oferta = {"fonte": "AliExpress", "productName": "Fone Bluetooth",
                  "price": 79.9, "precoOriginal": 99.9, "precoNoApp": True,
                  "cupom": "OFERTA20", "cupomCondicao": "R$ 20 acima de R$ 100"}
        legenda = telegram.montar_legenda(oferta, "https://oferta.test")
        self.assertIn("R$ 79,90</b> no app", legenda)
        self.assertIn("<code>OFERTA20</code>", legenda)
        self.assertIn("ℹ️ R$ 20 acima de R$ 100", legenda)

        texto, _ = bluesky.montar_texto(oferta, "https://oferta.test")
        self.assertIn("R$ 79,90 no app", texto)
        self.assertIn("Cupom: OFERTA20", texto)
        self.assertIn("R$ 20 acima de R$ 100", texto)
        self.assertNotIn("Ative no app antes de finalizar", texto)

    def test_bluesky_coloca_reputacao_antes_da_compra_e_inclui_loja(self):
        oferta = {"fonte": "Shopee", "productName": "Tênis esportivo",
                  "price": 29, "ratingStar": 4.3, "sales": 5327,
                  "shopName": "Dulojashoes", "variante": "B"}
        texto, _ = bluesky.montar_texto(oferta, "https://oferta.test")
        self.assertIn("🏬 Dulojashoes", texto)
        self.assertLess(texto.index("⭐ 4.3"), texto.index("🛒 "))

    def test_bluesky_separa_link_de_compra_com_linha_em_branco(self):
        oferta = {"fonte": "Amazon", "productName": "Mouse gamer",
                  "price": 149.9}
        texto, inicio = bluesky.montar_texto(oferta, "https://oferta.test/x")
        self.assertIn(":\n\nhttps://oferta.test/x", texto)
        self.assertEqual(
            b"https://oferta.test/x",
            texto.encode("utf-8")[inicio:inicio + len("https://oferta.test/x")],
        )

    def test_bluesky_preserva_preco_compra_e_link_em_texto_extremo(self):
        oferta = {"fonte": "AliExpress", "productName": "Produto longo " * 30,
                  "price": 29, "precoNoApp": True, "ratingStar": 4.9,
                  "sales": 99999, "shopName": "Loja longa " * 10,
                  "cupom": "CUPOM123", "cupomCondicao": "Condição " * 20,
                  "variante": "A"}
        link = "https://oferta.test/" + "x" * 180
        texto, _ = bluesky.montar_texto(oferta, link)
        self.assertLessEqual(len(texto), 300)
        self.assertIn("R$ 29,00 no app", texto)
        self.assertNotIn("#ad", texto)
        self.assertNotIn("Publicidade", texto)
        self.assertNotIn(link, texto)
        self.assertIn("oferta.test", texto)
        self.assertLess(texto.index("R$ 29,00"), texto.index("oferta.test"))

    def test_bluesky_exibe_link_completo_do_mercado_livre_quando_cabe(self):
        oferta = {"fonte": "Mercado Livre", "productName": "Produto", "price": 79}
        link = (
            "https://www.mercadolivre.com.br/produto/p/MLB123"
            "?matt_tool=71195511#source=lists&tracking_id=canal&wid=MLB123"
        )
        texto, inicio = bluesky.montar_texto(oferta, link)
        self.assertIn(link, texto)
        trecho = texto.encode("utf-8")[inicio:inicio + len(link.encode("utf-8"))]
        self.assertEqual(link.encode("utf-8"), trecho)

    def test_bluesky_reduz_link_do_mercado_livre_quando_nao_cabe(self):
        oferta = {"fonte": "Mercado Livre", "productName": "Produto", "price": 79}
        link = "https://www.mercadolivre.com.br/produto?matt_tool=" + "x" * 280
        texto, inicio = bluesky.montar_texto(oferta, link)
        exibido = "mercadolivre.com.br"
        self.assertNotIn(link, texto)
        self.assertLessEqual(len(texto), 300)
        self.assertEqual(
            exibido.encode("utf-8"),
            texto.encode("utf-8")[inicio:inicio + len(exibido.encode("utf-8"))],
        )

    def test_bluesky_inclui_reputacao_e_respeita_300_caracteres(self):
        oferta = {"fonte": "Shopee", "productName": "Fone Bluetooth " * 30,
                  "price": 50, "priceDiscountRate": 50,
                  "ratingStar": 4.8, "sales": 2000}
        texto, _ = bluesky.montar_texto(oferta, "https://oferta.test")
        self.assertIn("⭐ 4.8", texto)
        self.assertIn("2.000 vendidos", texto)
        self.assertLessEqual(len(texto), 300)

    def test_preco_e_reputacao_ficam_separados_por_linha_vazia(self):
        oferta = {"fonte": "Shopee", "productName": "Tênis esportivo",
                  "price": 29, "priceDiscountRate": 42, "variante": "B",
                  "ratingStar": 4.3, "sales": 5327, "shopName": "Loja"}
        legenda = telegram.montar_legenda(oferta, "https://oferta.test")
        self.assertIn("42% OFF\n\n⭐ 4.3", legenda)

        texto, _ = bluesky.montar_texto(oferta, "https://oferta.test")
        self.assertIn("42% OFF\n\n⭐ 4.3", texto)
        self.assertIn("🏬 Loja\n\n🛒 COMPRAR NA SHOPEE", texto)

    def test_plataforma_aparece_imediatamente_antes_do_link(self):
        oferta = {"fonte": "Mercado Livre", "productName": "Produto",
                  "price": 79, "variante": "B"}
        legenda = telegram.montar_legenda(oferta, "https://go.canaltabarato.com.br/x")
        texto, _ = bluesky.montar_texto(oferta, "https://go.canaltabarato.com.br/x")
        self.assertIn("🛒 <a", legenda)
        self.assertIn("COMPRAR NO MERCADO LIVRE</a>", legenda)
        self.assertIn("🛒 COMPRAR NO MERCADO LIVRE:", texto)

    def test_nova_ordem_padrao_com_vendedor_e_cupom(self):
        oferta = {"fonte": "Amazon", "productName": "Mouse gamer",
                  "price": 149.9, "precoOriginal": 199.9,
                  "ratingStar": 4.8, "sales": 1234, "shopName": "Loja Oficial",
                  "cupom": "BARATO10", "cupomCondicao": "Acima de R$ 100"}
        legenda = telegram.montar_legenda(oferta, "https://oferta.test")
        partes = ("<b>Mouse gamer</b>", "De <s>R$ 199,90</s> por <b>R$ 149,90</b> (-25%)",
                  "⭐ 4.8 · 🛍️ 1.234 vendidos · 🏷 Marca: Loja Oficial",
                  "🎟 Cupom: <code>BARATO10</code>", "ℹ️ Acima de R$ 100",
                  "🛒 <a")
        self.assertEqual(sorted(legenda.index(p) for p in partes),
                         [legenda.index(p) for p in partes])
        self.assertNotIn("🏬 Loja: Amazon", legenda)

        texto, _ = bluesky.montar_texto(oferta, "https://oferta.test")
        self.assertLess(texto.index("⭐"), texto.index("🎟"))
        self.assertLess(texto.index("🎟"), texto.index("🛒"))


class ClarezaDoPostTest(unittest.TestCase):
    def test_titulo_curto_desconto_marca_loja_e_hashtag(self):
        from unittest.mock import patch
        oferta = {"fonte": "Amazon", "price": 120, "precoOriginal": 249, "shopName": "Soundcore",
                  "productName": ("Soundcore P20i da Anker, Fone de Ouvido Bluetooth 5.3 Sem Fio, 2 Mics IA | "
                                  "Bass UP, Graves Potentes, Drivers de 10mm, 30H, Resistência à Água TWS")}
        with patch.object(telegram.config, "FORMATO_FATOS", "off"):
            legenda = telegram.montar_legenda(oferta, "https://oferta.test")
            texto_fb = facebook.montar_texto(oferta, "https://oferta.test")
        self.assertIn("<b>Soundcore P20i da Anker, Fone de Ouvido Bluetooth 5.3 Sem Fio, 2 Mics IA</b>", legenda)
        self.assertNotIn("Graves Potentes", legenda)
        self.assertIn("por <b>R$ 120,00</b> (-51%)", legenda)
        self.assertIn("🏷 Marca: Soundcore", legenda)
        self.assertTrue(legenda.rstrip().endswith("#Eletronicos #ad"))
        self.assertIn("(-51%)", texto_fb)
        self.assertTrue(texto_fb.rstrip().endswith("#Eletronicos #ad"))
        # A plataforma repetida não vira linha de loja; vendedor do Mercado Livre sim.
        self.assertEqual("", telegram.rotulo_loja({"fonte": "Amazon", "shopName": "Amazon"}))
        self.assertEqual("🏬 Loja: Casa Laura", telegram.rotulo_loja({"fonte": "Mercado Livre", "shopName": "Casa Laura"}))
        # Sem preço "de" maior, sem percentual; categoria incerta, sem hashtag.
        self.assertEqual("", telegram.sufixo_desconto({"price": 10, "precoOriginal": 10}))
        self.assertEqual("", telegram.hashtag_categoria({"productName": "Xyzw abc"}))


class LojaParcelasTest(unittest.TestCase):
    def test_hashtag_de_categoria_em_produtos_reais(self):
        # O caminho do bot: guarda a categoria do título e monta o post depois.
        for titulo, esperada in (
            ("Garrafa Térmica Cabo Madeira Para Café 1l", "#Cozinha"),
            ("Pistola Fixação Finca Pino Grampeador E Pregador Para Concreto Aço Drywal Gesso Parede "
             "Com Maleta Com Acessorios E Oculos Epi", "#Ferramentas"),
            ("Relógio De Parede Grande Led Digital P/ Academia Hospital", "#Casa"),
            ("Bolsa de Ferramentas Profissional 14/20 Polegadas Multiuso", "#Ferramentas"),
            ("Kit Shampoo V-Floc Cera Tok Final Sintra Fast Intense Vonixx", ""),
            ("Piscina inflável Intex Jungle Slide Game Center", ""),
            ("Short Masculino Tactel Estampado Bermuda Moda Praia Piscina Verão", "#Moda"),
            ("Relógio Casio Masculino Digital Preto De Resina", "#Moda"),
            # Empate no título: fica se ele começa pelo produto, some se não.
            ("Frigideira Cerâmica Antiaderente Cabo Seguro", "#Cozinha"),
            ("La Roche-Posay Effaclar Gel Alta Tolerância. Limpeza Facial. Limpa a Pele Suavemente", ""),
        ):
            with self.subTest(titulo=titulo):
                oferta = {"productName": titulo, "categoria": desempenho.categoria_produto(titulo)}
                self.assertEqual(esperada, telegram.hashtag_categoria(oferta))

    def test_hashtag_da_loja_e_parcelas_sem_juros(self):
        oferta = {"fonte": "Mercado Livre", "price": 109.9, "precoOriginal": 199.9,
                  "productName": "Air Fryer Mondial 4L", "precoAVista": True,
                  "parcelas": {"n": 12, "valor": 9.16}}
        legenda = telegram.montar_legenda(oferta, "https://www.mercadolivre.com.br/p/MLB1?matt_tool=1")
        self.assertIn("por <b>R$ 109,90</b> à vista", legenda)
        self.assertIn("💳 ou 12x de R$ 9,16 sem juros", legenda)
        self.assertTrue(legenda.rstrip().endswith("#MercadoLivre #Cozinha #ad"))
        self.assertEqual("", telegram.linha_parcelas({"parcelas": {"n": 1, "valor": 10}}))
        self.assertEqual("Preço à vista", telegram.rotulo_pagamento({"precoAVista": True}))


if __name__ == "__main__":
    unittest.main()
