import time
import unittest
from unittest.mock import patch

import conferencia
import main


def oferta(oid="amazon_B000000001", **extra):
    return {"oferta_id": oid, "fonte": "Amazon", "productName": "Air Fryer Mondial 4L", "price": 100.0,
            "precoOriginal": 200.0, "priceDiscountRate": 50, "_lidaEm": time.time() - 3 * 3600, **extra}


class ConferenciaTest(unittest.TestCase):
    def setUp(self):
        self.lidas = {}
        self.pedidos = []
        for p in (patch.object(conferencia.config, "CONFERENCIA_ATIVA", True),
                  patch.object(conferencia.site_publisher, "esta_configurado", return_value=True),
                  patch.object(conferencia.site_publisher, "ler_conferencia", side_effect=lambda: self.lidas),
                  patch.object(conferencia.site_publisher, "pedir_conferencia", side_effect=self.pedidos.extend),
                  patch.dict(conferencia._memo, {"em": None, "leituras": {}})):
            p.start()
            self.addCleanup(p.stop)

    def ler(self, preco=None, disponivel=True, minutos=2, oid="amazon_B000000001"):
        self.lidas[oid] = {"preco": preco, "disponivel": disponivel, "lido_em": time.time() - minutos * 60}
        conferencia._memo["em"] = None

    def test_sem_leitura_ou_site_fora_segue_como_antes(self):
        o = oferta()
        self.assertEqual((o, ""), conferencia.aplicar(o))
        self.assertFalse(conferencia.deve_esperar(o, 0))
        with patch.object(conferencia.site_publisher, "ler_conferencia", side_effect=RuntimeError("500")):
            conferencia._memo["em"] = None
            self.assertEqual((o, ""), conferencia.aplicar(o))
        self.ler(10, minutos=45)   # leitura velha não vale
        self.assertEqual((o, ""), conferencia.aplicar(o))

    def test_amazon_usa_o_preco_da_pagina(self):
        self.ler(120)
        nova, motivo = conferencia.aplicar(oferta(menorPrecoLojaDias=30))
        self.assertEqual(("", 120, 40), (motivo, nova["price"], nova["priceDiscountRate"]))
        self.assertNotIn("menorPrecoLojaDias", nova)
        self.assertEqual(100, conferencia.aplicar(oferta(exclusivoPrime=True))[0]["price"])

    def test_esgotada_mais_cara_ou_duvidosa_nao_sai(self):
        self.ler(disponivel=False)
        self.assertEqual((None, "esgotada_ao_vivo"), conferencia.aplicar(oferta()))
        self.ler(105)
        self.assertEqual("preco_subiu_ao_vivo", conferencia.aplicar(oferta(precoOriginal=104.0))[1])
        self.ler(20)
        self.assertEqual("preco_duvidoso_ao_vivo", conferencia.aplicar(oferta())[1])

    def test_mercado_livre_mais_barato_mantem_e_mais_caro_nao_sai(self):
        oid = "mercadolivre_MLB1234567"
        o = oferta(oid, fonte="Mercado Livre")
        self.ler(90, oid=oid)
        self.assertEqual((o, ""), conferencia.aplicar(o))
        self.ler(110, oid=oid)
        self.assertEqual((None, "preco_subiu_ao_vivo"), conferencia.aplicar(o))

    def test_cupom_da_pagina_vale_mais_que_o_do_cartao(self):
        oid = "mercadolivre_MLB1234567"
        o = oferta(oid, fonte="Mercado Livre", cupomPagina={"preco": 95.0})
        self.ler(100, oid=oid)                       # extensão antiga: nada muda
        self.assertEqual({"preco": 95.0}, conferencia.aplicar(o)[0]["cupomPagina"])
        self.lidas[oid]["cupom"] = {"price": 90, "percent": 20, "cap": 10}
        self.assertEqual({"preco": 90, "percentual": 20, "teto": 10}, self.de_novo(o)["cupomPagina"])
        self.lidas[oid]["cupom"] = None              # o cupom acabou
        self.assertNotIn("cupomPagina", self.de_novo(o))
        self.lidas[oid].update(preco=80, cupom={"price": 70})   # outro vendedor na página
        self.assertEqual({"preco": 95.0}, self.de_novo(o)["cupomPagina"])

    def test_pagina_diz_se_o_preco_depende_do_pix_ou_de_cupom(self):
        oid = "mercadolivre_MLB1234567"
        o = oferta(oid, fonte="Mercado Livre", precoAVista=True)
        self.ler(100, oid=oid)
        self.lidas[oid].update(pix=True, com_cupom=True)
        nova = self.de_novo(o)
        self.assertEqual((True, True, None), (nova["precoNoPix"], nova["precoComCupom"], nova.get("precoAVista")))
        self.lidas[oid]["preco"] = 90                # outro vendedor: fica o do cartão
        self.assertNotIn("precoNoPix", self.de_novo(o))

    def de_novo(self, o):
        conferencia._memo.update(em=None, leituras={})
        return conferencia.aplicar(o)[0]

    def test_preco_velho_espera_so_com_extensao_ativa_e_no_maximo_cinco(self):
        self.ler(50, oid="amazon_B000000009")
        self.assertTrue(conferencia.deve_esperar(oferta(), 0))
        self.assertFalse(conferencia.deve_esperar(oferta(), conferencia.MAX_ESPERAS))
        self.assertFalse(conferencia.deve_esperar(oferta(_lidaEm=time.time() - 600), 0))
        self.assertFalse(conferencia.deve_esperar(oferta(_motivo="canal_pendente"), 0))
        self.assertFalse(conferencia.deve_esperar(oferta("amazon_B000000009"), 0))

    def test_pede_as_proximas_de_cada_loja_sem_as_que_sairam(self):
        fila = [oferta("amazon_B000000000", _saiu=True)] + [oferta(f"amazon_B00000001{i}") for i in range(8)]
        fila += [oferta("mercadolivre_MLB1234567", fonte="Mercado Livre", productUrl="https://www.mercadolivre.com.br/x/p/MLB1234567"),
                 oferta("mercadolivre_MLB7654321", fonte="Mercado Livre", productUrl="https://produto.mercadolivre.com.br/MLB-7654321")]
        self.assertEqual(6, conferencia.pedir(fila, lambda o, e: True))
        self.assertEqual([f"amazon_B00000001{i}" for i in range(5)] + ["mercadolivre_MLB1234567"], self.pedidos)

    def test_produtos_da_thread_vem_antes_e_sem_repetir(self):
        fila = [oferta(f"amazon_B00000001{i}") for i in range(3)]
        conferencia.pedir(fila, lambda o, e: True, ["mercadolivre_MLB9999999"], ["amazon_B000000011", "mercadolivre_MLB1234567"])
        self.assertEqual(["amazon_B000000011", "mercadolivre_MLB1234567", "amazon_B000000010", "amazon_B000000012",
                          "mercadolivre_MLB9999999"], self.pedidos)

    def test_post_nao_sai_se_a_pagina_diz_esgotado(self):
        class Fonte:
            NOME, VALIDA_ANTES_PUBLICAR = "Amazon", True
            revalidar_oferta = staticmethod(lambda o: oferta())
        self.ler(disponivel=False)
        self.assertIsNone(main._revalidar_antes_de_publicar(Fonte, oferta()))
        self.ler(110)
        with patch.object(main, "motivo_rejeicao_filtro", return_value=""):
            self.assertEqual(110, main._revalidar_antes_de_publicar(Fonte, oferta())["price"])


if __name__ == "__main__":
    unittest.main()
