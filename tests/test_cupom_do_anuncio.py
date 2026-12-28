import unittest

import bluesky
import buffer_x
import facebook
import telegram_poster as fmt

LINK = "https://www.mercadolivre.com.br/p/MLB22569962?matt_word=x&matt_tool=71195511"
LINHA = "🎟 R$ 183 no Pix com o cupom de 20% (até R$ 15): ative na página do produto"


def camera(**extra):
    return {"oferta_id": "mercadolivre_MLB22569962", "fonte": "Mercado Livre",
            "productName": "Câmera Intelbras iM4 C Wi-Fi Full HD 360°", "price": 194.92,
            "precoOriginal": 339.90, "priceDiscountRate": 42, "precoNoPix": True,
            "productUrl": LINK, "cupomPagina": {"preco": 183.0, "percentual": 20.0, "teto": 15.0}, **extra}


class CupomDoAnuncioTest(unittest.TestCase):
    def test_linha_diz_quanto_fica_qual_cupom_e_onde_ativar(self):
        self.assertEqual(LINHA, fmt.linha_cupom_pagina(camera()))
        # O limite só aparece quando é ele que manda no desconto.
        self.assertEqual("🎟 R$ 375 com o cupom de 10%: ative na página do produto", fmt.linha_cupom_pagina(camera(
            price=417.69, precoNoPix=False, cupomPagina={"preco": 375.0, "percentual": 10.0, "teto": 139.9})))
        self.assertEqual("🎟 Mais R$ 8 OFF com cupom: ative na página do produto",
                         fmt.linha_cupom_pagina(camera(cupomPagina={"tira": 8.0})))
        self.assertEqual("🎟 R$ 1.183,50 no Pix com cupom: ative na página do produto",
                         fmt.linha_cupom_pagina(camera(cupomPagina={"preco": 1183.5})))

    def test_sem_cupom_ou_com_codigo_a_linha_nao_sai(self):
        self.assertEqual("", fmt.linha_cupom_pagina(camera(cupomPagina=None)))
        self.assertEqual("", fmt.linha_cupom_pagina(camera(cupom="LOJA10")))

    def test_preco_que_ja_conta_com_cupom_avisa_do_lado(self):
        kit = camera(productName="Kit 2 Travesseiros 70x50", price=23.39, precoOriginal=63.2, priceDiscountRate=62,
                     precoNoPix=False, precoComCupom=True, cupomPagina=None)
        self.assertEqual(" com cupom", fmt.sufixo_preco(kit))
        self.assertEqual("Preço com cupom", fmt.rotulo_pagamento(kit))
        self.assertEqual(" no Pix com cupom", fmt.sufixo_preco({**kit, "precoNoPix": True}))
        self.assertIn("R$ 23,39</b> com cupom", fmt.montar_legenda(kit, LINK))
        self.assertIn("R$ 23,39 com cupom", buffer_x.montar_texto(kit, LINK))
        self.assertEqual(LINHA, fmt.linha_cupom_pagina(camera(precoComCupom=True)))

    def test_sai_em_todas_as_redes_e_o_preco_continua_o_sem_cupom(self):
        textos = {"telegram": fmt.montar_legenda(camera(), LINK), "facebook": facebook.montar_texto(camera(), LINK),
                  "x": buffer_x.montar_texto(camera(), LINK), "bluesky": bluesky.montar_texto(camera(), LINK)[0]}
        for rede, texto in textos.items():
            with self.subTest(rede):
                self.assertIn(LINHA, texto)
                self.assertIn("194,92", texto)
                self.assertLess(texto.index("194,92"), texto.index(LINHA))


if __name__ == "__main__":
    unittest.main()
