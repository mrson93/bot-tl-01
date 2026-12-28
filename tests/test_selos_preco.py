import unittest
from datetime import datetime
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

    def test_faixa_de_preco_separa_queda_real_de_preco_de_sempre(self):
        hist = {"dias_observados": 20, "minimo_anterior": 185.0, "mediana": 190.0, "desde_dias": 40}
        self.assertEqual(2, fmt.faixa_preco(oferta(price=150.0)))
        self.assertEqual(0, fmt.faixa_preco(oferta(price=190.0, priceDiscountRate=60, _historico_preco=hist)))
        self.assertEqual(0, fmt.faixa_preco(oferta(price=230.0, _historico_preco=hist)))
        self.assertEqual(1, fmt.faixa_preco(oferta(price=183.0, _historico_preco=hist)))
        self.assertEqual(1, fmt.faixa_preco(oferta(price=150.0, _historico_preco=None)))
        self.assertEqual(1, fmt.faixa_preco(oferta(price=150.0, _historico_preco=dict(hist, dias_observados=3))))
        # Cupom muda o que a pessoa paga; selo da Amazon e queda medida valem como prova.
        self.assertEqual(1, fmt.faixa_preco(oferta(price=190.0, cupom="VALE10", _historico_preco=hist)))
        self.assertEqual(2, fmt.faixa_preco(oferta(_historico_preco=None, menorPrecoLojaDias=30)))
        self.assertEqual(2, fmt.faixa_preco(oferta(_historico_preco=None, _desconto_medido=12.0)))

    def test_queda_real_soma_pontos_na_nota(self):
        caiu = oferta(price=150.0, priceDiscountRate=20, _multiplicador_desempenho=1.0)
        self.assertGreater(main.pontuacao(caiu), main.pontuacao(dict(caiu, _historico_preco=None)))

    def test_fila_da_loja_poe_queda_real_na_frente_e_preco_de_sempre_no_fim(self):
        hist = {"dias_observados": 20, "minimo_anterior": 185.0, "mediana": 190.0, "desde_dias": 40}
        titulos = {"sempre": "Panela antiaderente", "novo": "Mochila escolar", "caiu": "Relógio de parede"}
        for loja in ("Amazon", "Mercado Livre", "Shopee"):
            fila = [oferta(fonte=loja, oferta_id=oid, productName=titulos[oid], price=preco,
                           priceDiscountRate=desconto, _motivo="inedita", _historico_preco=h)
                    for oid, preco, desconto, h in (("sempre", 190.0, 80, hist), ("novo", 190.0, 50, None),
                                                    ("caiu", 150.0, 20, hist))]
            with patch.object(main.store, "ofertas_recentes", return_value=[]), \
                 patch.object(main.store, "ofertas_desde", return_value=[]), \
                 patch.object(main.store, "posts_por_loja_hoje", return_value={}), \
                 patch.object(main.store, "multiplicadores_desempenho", return_value={}):
                ordem = [o["oferta_id"] for o in main._ordenar_candidatos(fila)]
            self.assertEqual(["caiu", "novo", "sempre"], ordem, loja)

    def test_pico_nao_reserva_vaga_para_campeao_no_preco_de_sempre(self):
        hist = {"dias_observados": 20, "minimo_anterior": 185.0, "mediana": 190.0, "desde_dias": 40}
        primeiro = oferta(oferta_id="a")
        campeao = oferta(oferta_id="b", price=190.0, sales=9000, _shopee_campeao=True, _historico_preco=hist)
        pico = datetime(2026, 12, 27, 20)
        with patch.object(main.config, "PICO_PRIORIZA_MAIS_VENDIDOS", True), \
             patch.object(main.config, "HORAS_PICO", {20}):
            self.assertEqual("a", main._priorizar_campeao_no_pico([primeiro, campeao], pico)[0]["oferta_id"])
            campeao["price"] = 150.0
            self.assertEqual("b", main._priorizar_campeao_no_pico([primeiro, campeao], pico)[0]["oferta_id"])

    def test_linha_dos_selos_no_relatorio(self):
        self.assertIsNone(relatorio.linha_selos({}))
        self.assertEqual("🏷 Selos (ofertas candidatas): 4 abaixo do preço normal · 2 com desconto "
                         "inflado (de/por escondido)",
                         relatorio.linha_selos({"selos": {"abaixo_normal": 4, "desconto_inflado": 2}}))


if __name__ == "__main__":
    unittest.main()
