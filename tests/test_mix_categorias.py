import unittest

import config
import main


def oferta(nome, preco, desconto):
    return {"fonte": "Mercado Livre", "productName": nome, "price": preco,
            "priceDiscountRate": desconto, "_multiplicador_desempenho": 1.0,
            "_historico_preco": None}


class MixDeCategorias(unittest.TestCase):
    def test_beleza_e_moda_ganham_o_empurrao(self):
        self.assertIn("beleza", config.CATEGORIAS_QUE_VENDEM)
        self.assertIn("moda", config.CATEGORIAS_QUE_VENDEM)
        perfume = oferta("Perfume Natura Essencial Exclusivo 100ml", 137.0, 30)
        cadeado = oferta("Cadeado Pado 25mm", 137.0, 30)
        self.assertGreater(main.pontuacao(perfume), main.pontuacao(cadeado))

    def test_eletronico_caro_com_desconto_morno_perde_para_perfume(self):
        celular = oferta("Smartphone Samsung Galaxy S25 256GB", 3200.0, 25)
        perfume = oferta("Perfume Natura Essencial Exclusivo 100ml", 137.0, 25)
        self.assertGreater(main.pontuacao(perfume), main.pontuacao(celular))

    def test_eletronico_caro_so_perde_pontos_com_desconto_morno(self):
        def diferenca(preco, desconto):
            return (main.pontuacao(oferta("Smartphone Samsung Galaxy S25 256GB", preco, desconto))
                    - main.pontuacao(oferta("Smartphone Samsung Galaxy S25 256GB", 1499.0, desconto)))
        # Acima de R$ 1.500 com desconto morno: perde os pontos do freio.
        self.assertAlmostEqual(diferenca(3200.0, 25), -config.ELETRONICO_CARO_PENALIDADE)
        # Com desconto grande de verdade (40%+), o caro não perde nada.
        self.assertAlmostEqual(diferenca(3200.0, 45), 0)

    def test_categorias_do_mercado_livre(self):
        self.assertEqual(len(config.MERCADOLIVRE_CATEGORIAS), 12)
        for fora in ("MLB1648", "MLB1144"):  # Informática e Games
            self.assertNotIn(fora, config.MERCADOLIVRE_CATEGORIAS)
        for dentro in ("MLB264586", "MLB3937"):  # Saúde e Joias e Relógios
            self.assertIn(dentro, config.MERCADOLIVRE_CATEGORIAS)


if __name__ == "__main__":
    unittest.main()
