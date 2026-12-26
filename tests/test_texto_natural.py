import unittest
from unittest.mock import patch

import amazon
import bluesky
import buffer_x
import config
import desempenho
import experimentos
import facebook
import main
import telegram_poster
import texto_natural as tn

LINK = "https://www.amazon.com.br/dp/B000000001?tag=canaltabarato-20"


def oferta(**extra):
    return {"oferta_id": "amazon_B000000001", "fonte": "Amazon", "shopName": "Amazon",
            "productName": "Protetor Solar Facial Neutrogena Sun Fresh, Sem Cor, FPS 70, 40g",
            "price": 38.99, "precoOriginal": 83.99, "priceDiscountRate": 53, "comprasMes": 10000, **extra}


class TextoNaturalTest(unittest.TestCase):
    def setUp(self):
        for p in (patch.object(config, "TEXTO_NATURAL", True),
                  patch.object(config, "AMAZON_ASSOCIATE_TAG", "canaltabarato-20")):
            p.start()
            self.addCleanup(p.stop)

    def test_todas_as_redes_abrem_igual_com_ad_e_link(self):
        o = oferta()
        abertura = tn.abertura(o)
        self.assertTrue(abertura)
        for texto in (telegram_poster.montar_legenda(o, LINK), bluesky.montar_texto(o, LINK)[0] + bluesky.FIM_OFERTA,
                      buffer_x._da_oferta(buffer_x.montar_texto(o, LINK)), facebook.montar_texto(o, LINK)):
            self.assertTrue(texto.endswith("#ad"), texto)
            if texto.startswith("Protetor Solar"):  # Facebook: produto e preço na primeira linha
                self.assertIn("por R$ 38,99 (-53%)", texto.split("\n")[0])
                continue
            self.assertTrue(texto.startswith(abertura), texto)
            self.assertNotIn("#ad ·", texto)
            self.assertIn("Ver na Amazon", texto)
            self.assertIn("tag=canaltabarato-20", texto)
            self.assertIn("38,99", texto)
            self.assertEqual(1, texto.lower().count("mais de 10 mil compras"))

    def test_abertura_so_afirma_o_que_a_oferta_mostra(self):
        vistas = {tn.abertura(oferta(oferta_id=f"amazon_{i}")) for i in range(40)}
        self.assertGreaterEqual(len(vistas), 3)
        for i in range(40):
            simples = tn.abertura(oferta(oferta_id=f"a{i}", price=33, precoOriginal=40,
                                         priceDiscountRate=17, comprasMes=300)).lower()
            for proibido in ("metade", "compras", "menos de", "comprei", "amei"):
                self.assertNotIn(proibido, simples)

    def test_historico_de_preco_vem_primeiro_e_nao_se_repete(self):
        o = oferta(menorPrecoLojaDias=30)
        self.assertEqual("📉 Menor preço em 30 dias, segundo a Amazon", tn.abertura(o))
        self.assertEqual(1, telegram_poster.montar_legenda(o, LINK).count("Menor preço"))

    def test_nome_curto_tira_palavras_chave_e_guarda_tamanho_e_voltagem(self):
        casos = {
            "Vitafor - Creatine Creatina Monohidratada - 300g": "Vitafor Creatine Creatina Monohidratada, 300g",
            "Samsung Galaxy S25 5G, 256GB, 12GB, Câmera Tripla - Azul": "Samsung Galaxy S25 5G, 256GB",
            "Fritadeira Black Perform 4,5L Oster - 220V": "Fritadeira Black Perform 4,5L Oster, 220V",
            "3M Fita Dupla-face VHB 4910 Uso Interno | Suporta até 2 kg com colagem": "3M Fita Dupla-face VHB 4910 Uso Interno",
            "": "Oferta",
        }
        for titulo, esperado in casos.items():
            self.assertEqual(esperado, tn.nome_curto(titulo))
        # Duas voltagens: não escolhe por conta própria.
        self.assertNotIn("V", tn.nome_curto("Ventilador de Mesa Arno Turbo - 110V ou 220V").split("Arno Turbo")[1])

    def test_link_longo_do_mercado_livre_nao_corta_o_titulo_no_bluesky(self):
        link = ("https://www.mercadolivre.com.br/smart-tv-samsung-32-hd-tizen-hdr-wi-fi-hdmi-monitor-bivolt-preta-preto"
                "/p/MLB52027456?pdp_filters=item_id%3AMLB5255879423&matt_word=tbbluesky&matt_tool=71195511")
        o = oferta(fonte="Mercado Livre", shopName="", comprasMes=0, price=881.1, precoOriginal=2100,
                   productName="Smart Tv Samsung 32'' Hd Tizen Hdr Wi-fi Hdmi Monitor Bivolt Preta Preto")
        for natural in (True, False):
            with patch.object(config, "TEXTO_NATURAL", natural):
                texto, inicio = bluesky.montar_texto(o, link)
            self.assertIn("Smart Tv Samsung 32'' Hd Tizen Hdr Wi-fi Hdmi Monitor", texto)
            self.assertNotIn("…", texto)
            self.assertLessEqual(len(texto), 300)
            self.assertEqual("mercadolivre.com.br", texto.encode()[inicio:].decode())
        # O clique leva ao link inteiro, com o código de afiliado.
        with patch.object(bluesky, "_sessao", return_value={"accessJwt": "j", "did": "d"}), \
             patch.object(bluesky, "_upload_imagem", return_value=None), \
             patch.object(bluesky, "_pds", return_value="https://pds"), \
             patch.object(bluesky.requests, "post") as post:
            post.return_value.status_code = 200
            bluesky.postar(o, link)
        facet = post.call_args.kwargs["json"]["record"]["facets"][0]
        self.assertEqual(link, facet["features"][0]["uri"])

    def test_encerra_o_teste_ab(self):
        with patch.object(config, "AB_TEST_ATIVO", True):
            self.assertIsNone(experimentos.aplicar(oferta(categoria="beleza"))["experimento"])


class PopularidadeTest(unittest.TestCase):
    def test_compras_do_mes_da_extensao_chegam_a_oferta(self):
        item = {"asin": "B000000001", "title": "Protetor Neutrogena", "price": 38.99, "original_price": 83.99,
                "image": "https://m.media-amazon.com/images/I/x.jpg", "sales_month": 10000}
        with patch.object(config, "AMAZON_ASSOCIATE_TAG", "canaltabarato-20"):
            self.assertEqual(10000, amazon._oferta_automatica(item)["comprasMes"])
            self.assertNotIn("comprasMes", amazon._oferta_automatica({**item, "sales_month": 0}))

    def test_popular_vem_antes_do_maior_desconto(self):
        faixas = [main.faixa_popular(oferta(comprasMes=n)) for n in (10000, 1000, 300, 60, 0)]
        self.assertEqual([3, 2, 1, 0, 0], faixas)
        self.assertEqual(1, main.faixa_popular({"curadoriaManual": True}))
        self.assertGreater(main.pontuacao(oferta(categoria="beleza")),
                           main.pontuacao(oferta(categoria="beleza", comprasMes=0)))

    def test_popular_da_amazon_passa_com_desconto_menor(self):
        com = lambda n: main.motivo_rejeicao_filtro(oferta(
            price=80, precoOriginal=100, priceDiscountRate=20, comprasMes=n))
        self.assertIsNone(com(2000))
        self.assertEqual("desconto_preferido", com(200))

    def test_shopee_exige_100_vendas_e_nota_4_7(self):
        def motivo(vendas, nota):
            return main.motivo_rejeicao_filtro({"fonte": "Shopee", "productName": "Organizador", "price": 50,
                                                "priceDiscountRate": 50, "sales": vendas, "ratingStar": nota})
        with patch.multiple(config, SHOPEE_MIN_SALES=100, SHOPEE_MIN_RATING=4.7, MIN_GANHO=0):
            self.assertIsNone(motivo(100, 4.7))
            self.assertEqual("vendas", motivo(23, 4.8))
            self.assertEqual("avaliacao", motivo(500, 4.6))

    def test_creatina_nao_e_cozinha(self):
        self.assertEqual("esporte", desempenho.classificar_produto(
            "Creatine Turbo – sem sabor - Pote 300g - Black Skull - Suplementação para Treino")[0])


if __name__ == "__main__":
    unittest.main()
