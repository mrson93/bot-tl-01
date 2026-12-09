import unittest
from unittest.mock import patch

import bluesky
import buffer_x
import facebook
import main
import relatorio
import telegram_poster as fmt


def oferta(**extra):
    base = {"fonte": "Shopee", "productName": "Panela antiaderente", "price": 150.0,
            "priceDiscountRate": 0,
            "_historico_preco": {"dias_observados": 20, "minimo_anterior": 140.0,
                                 "mediana": 190.0, "desde_dias": 40}}
    base.update(extra)
    return base


class SelosPrecoTest(unittest.TestCase):
    def test_abaixo_do_preco_normal_quando_nao_e_o_menor(self):
        self.assertEqual("📊 R$ 40,00 abaixo do preço normal (R$ 190,00 nos últimos 40 dias)",
                         fmt.linha_historico(oferta()))
        # Menor preço continua tendo prioridade.
        self.assertIn("Menor preço que vimos nos últimos 40 dias",
                      fmt.linha_historico(oferta(price=120.0)))
        # Pouco abaixo da mediana ou pouco histórico: nada.
        self.assertEqual("", fmt.linha_historico(oferta(price=185.0)))
        self.assertEqual("", fmt.linha_historico(oferta(_historico_preco={
            "dias_observados": 5, "minimo_anterior": 140.0, "mediana": 190.0, "desde_dias": 5})))

    def test_desconto_inflado_esconde_de_por_em_todas_as_redes(self):
        inflada = oferta(price=190.0, precoOriginal=380.0, priceDiscountRate=50,
                         _historico_preco={"dias_observados": 20, "minimo_anterior": 185.0,
                                           "mediana": 189.0, "desde_dias": 40})
        self.assertTrue(fmt.desconto_inflado(inflada))
        self.assertIsNone(fmt.preco_de_exibido(inflada))
        self.assertEqual(0, fmt.desconto_exibido(inflada))
        self.assertEqual(0, fmt.desconto_real(inflada))
        textos = [fmt.montar_legenda(inflada, "https://shope.ee/x"),
                  bluesky.montar_texto(inflada, "https://shope.ee/x")[0],
                  buffer_x.montar_texto(inflada, "https://shope.ee/x"),
                  facebook.montar_texto(inflada, "https://shope.ee/x")]
        for texto in textos:
            self.assertNotIn("380", texto)
            self.assertNotIn("50%", texto)
            self.assertIn("190,00", texto)

    def test_desconto_de_verdade_continua_aparecendo(self):
        boa = oferta(price=100.0, precoOriginal=200.0, priceDiscountRate=50)
        self.assertFalse(fmt.desconto_inflado(boa))
        self.assertIn("<s>R$ 200,00</s>", fmt.montar_legenda(boa, "https://shope.ee/x"))
        # Sem histórico suficiente não dá para julgar: mostra o da loja.
        nova = oferta(price=190.0, precoOriginal=380.0, priceDiscountRate=50, _historico_preco=None)
        self.assertFalse(fmt.desconto_inflado(nova))

    def test_nota_cai_pela_metade_com_desconto_inflado(self):
        inflada = oferta(price=190.0, precoOriginal=380.0, priceDiscountRate=50,
                         _multiplicador_desempenho=1.0,
                         _historico_preco={"dias_observados": 20, "minimo_anterior": 185.0,
                                           "mediana": 189.0, "desde_dias": 40})
        normal = dict(inflada, _historico_preco=None)
        self.assertLess(main.pontuacao(inflada), main.pontuacao(normal))

    def test_linha_dos_selos_no_relatorio(self):
        self.assertIsNone(relatorio.linha_selos({}))
        self.assertEqual("🏷 Selos (ofertas candidatas): 4 abaixo do preço normal · 2 com desconto "
                         "inflado (de/por escondido)",
                         relatorio.linha_selos({"selos": {"abaixo_normal": 4, "desconto_inflado": 2}}))


if __name__ == "__main__":
    unittest.main()
