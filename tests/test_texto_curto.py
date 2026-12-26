import itertools
import time
import unittest
from unittest.mock import patch

import bluesky
import buffer_x
import carrossel
import config
import facebook
import reels
import telegram_poster as fmt
import texto_curto

LINK = "https://go.canaltabarato.com.br/zfpy4fah"
LINK_ML = ("https://www.mercadolivre.com.br/smart-tv-samsung/p/MLB52027456?pdp_filters=item_id%3AMLB52558"
           "&matt_word=tbbluesky&matt_tool=71195511&extra=" + "x" * 90)
FRASE = "Achei Smart TV por menos de R$ 2 mil"


def oferta(**extra):
    return {"oferta_id": "amazon_B0TESTE123", "fonte": "Amazon", "shopName": "Samsung Brasil",
            "productName": "Smart TV Samsung 50 Polegadas Crystal UHD 4K com Gaming Hub e Alexa",
            "price": 1999.9, "precoOriginal": 3499.9, "priceDiscountRate": 42, "ratingStar": 4.8,
            "sales": 5000, "cupom": "SUPERNATAL2026", "exclusivoPrime": True,
            "cupomCondicao": "Válido em compras acima de R$ 1.500, uma vez por conta, até domingo", **extra}


class TextoCurtoTest(unittest.TestCase):
    def setUp(self):
        for p in (patch.object(config, "TEXTO_NATURAL", True),
                  patch.object(config, "AMAZON_PRIME_TESTE_URL", ""),
                  patch.object(fmt, "chamada_inicial", return_value=FRASE)):
            p.start()
            self.addCleanup(p.stop)

    def test_cupom_fica_e_a_frase_de_abertura_sai(self):
        for texto in (buffer_x.montar_texto(oferta(), LINK), bluesky.montar_texto(oferta(), LINK)[0]):
            self.assertIn("SUPERNATAL2026", texto)
            self.assertNotIn(FRASE, texto)
            self.assertTrue(texto.startswith("Smart TV Samsung 50 Polegadas"), texto)

    def test_essencial_nunca_sai_e_o_limite_vale_em_qualquer_combinacao(self):
        nomes = ("Smart TV 50", "Conjunto de Panelas Antiaderente " * 6)
        for nome, prime, onde, link, prazo in itertools.product(
                nomes, (True, False), ("precoNoPix", "precoNoApp", ""), (LINK, LINK_ML), (True, False)):
            o = oferta(productName=nome, exclusivoPrime=prime, cupomCondicao="Compra mínima de R$ 1.500 " * 6,
                       expira_em=time.time() + 7200 if prazo else None)
            if onde:
                o[onde] = True
            x, (b, inicio) = buffer_x.montar_texto(o, link), bluesky.montar_texto(o, link)
            self.assertLessEqual(buffer_x._comprimento_x(buffer_x._da_oferta(x)), 280)
            self.assertLessEqual(len(b + bluesky.FIM_OFERTA), 300)
            self.assertIn(link, x)
            self.assertTrue(b.encode()[inicio:].decode() in (link, "mercadolivre.com.br"))
            for texto in (x, b):
                for parte in (nome.split()[0], "R$ 1.999,90" + fmt.sufixo_preco(o), "SUPERNATAL2026", "ℹ️"):
                    self.assertIn(parte, texto)
                self.assertEqual(prime, "membros Prime" in texto)

    def test_x_mostra_o_prazo_e_o_cupom_junto_do_preco(self):
        texto = buffer_x.montar_texto(oferta(expira_em=time.time() + 7300, exclusivoPrime=False), LINK)
        self.assertIn("⏰ Termina em 2 h", texto)
        self.assertIn("(-42%)\n\n🎟 Cupom: SUPERNATAL2026", texto)

    def test_nome_so_encurta_depois_de_frase_loja_e_vendas(self):
        texto, _ = bluesky.montar_texto(oferta(exclusivoPrime=False), LINK)
        self.assertIn("Gaming Hub e Alexa", texto)
        for fora in (FRASE, "Samsung Brasil"):
            self.assertNotIn(fora, texto)

    def test_corte_nao_deixa_numero_sem_unidade(self):
        nome = "Fritadeira Elétrica Mondial Inox 4 Litros 1500W"
        self.assertEqual("Fritadeira Elétrica Mondial Inox", texto_curto.cortar_palavras(nome, 36))
        self.assertEqual("Panela", texto_curto.cortar_palavras("Panela com tampa", 12))

    def test_condicao_longa_nao_corta_um_valor_no_meio(self):
        for limite in range(20, 60):
            linha = texto_curto.condicao_cupom({"cupomCondicao": "Válido em compras acima de R$ 1.500 no app"}, limite)
            if "1" in linha:
                self.assertIn("1.500", linha)

    def test_facebook_poe_preco_cupom_e_link_antes_dos_detalhes(self):
        texto = facebook.montar_texto(oferta(), LINK)
        ordem = [texto.index(p) for p in ("Smart TV Samsung", "R$ 1.999,90", "SUPERNATAL2026", LINK, "⭐ 4.8", "#Amazon")]
        self.assertEqual(sorted(ordem), ordem)
        self.assertIn("R$ 1.999,90 no Pix", facebook.montar_texto(oferta(precoNoPix=True), LINK))

    def test_facebook_abre_com_produto_e_preco_sem_frase(self):
        texto = facebook.montar_texto(oferta(precoNoPix=True), LINK)
        self.assertTrue(texto.startswith(
            "Smart TV Samsung 50 Polegadas Crystal UHD 4K com Gaming Hub e Alexa por R$ 1.999,90 no Pix (-42%)\n\n"
            "💰 Preço anterior na loja: R$ 3.499,90\n"), texto)
        self.assertNotIn(FRASE, texto)
        self.assertTrue(texto.endswith("#ad"), texto)
        self.assertIn(LINK, texto)
        sem_de = facebook.montar_texto(oferta(precoOriginal=None, priceDiscountRate=78), LINK)
        self.assertIn("por R$ 1.999,90 (78% OFF)\n", sem_de)
        self.assertNotIn("💰", sem_de)
        menor = oferta(menorPrecoLojaDias=30)
        with patch.object(fmt, "chamada_inicial", return_value=fmt._texto_historico(menor)):
            self.assertEqual(1, facebook.montar_texto(menor, LINK).count("Menor preço em 30 dias"))

    def test_passo_a_passo_mantem_a_condicao_do_cupom(self):
        with patch.object(config, "FORMATO_FATOS", "on"), \
             patch.object(fmt.experimentos, "usa_formato_fatos", return_value=True):
            for texto in (facebook.montar_texto(oferta(), LINK), fmt.montar_legenda(oferta(), LINK)):
                self.assertIn("PRA CHEGAR NO VALOR:", texto)
                self.assertIn("Válido em compras acima de R$ 1.500", texto)

    def test_linha_em_branco_entre_as_informacoes(self):
        o = oferta(expira_em=time.time() + 7300, parcelas={"n": 12, "valor": 166.66})
        for texto in (buffer_x.montar_texto(o, LINK), bluesky.montar_texto(o, LINK)[0],
                      facebook.montar_texto(o, LINK), fmt.montar_legenda(o, LINK), reels.legenda(o, LINK, "ACHADO")):
            linhas = texto.split("\n")
            for antes, depois in zip(linhas, linhas[1:]):
                self.assertTrue(not antes or not depois or depois[:2] in ("1.", "2."), texto)
            self.assertNotIn("\n\n\n", texto)

    def test_instagram_mostra_preco_cedo_e_o_que_ele_exige(self):
        longo = oferta(productName="Smart TV Samsung 50 Polegadas Crystal UHD 4K com Gaming Hub e Alexa " * 3)
        texto = reels.legenda(longo, LINK, "ACHADO DO DIA")
        self.assertLess(texto.index("R$ 1.999,90"), 125)
        self.assertIn("Cupom: SUPERNATAL2026\n\nExclusivo para membros Prime", texto)
        lista = carrossel.legenda("ACHADOS", [oferta(precoNoPix=True)])
        self.assertIn("R$ 1.999,90 no Pix, cupom: SUPERNATAL2026, membros Prime", lista)


if __name__ == "__main__":
    unittest.main()
