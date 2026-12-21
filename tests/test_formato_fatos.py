import unittest
from unittest.mock import patch

import experimentos
import facebook
import telegram_poster as fmt


def ligado(modo="on"):
    return patch.object(fmt.config, "FORMATO_FATOS", modo)


class FormatoFatosTest(unittest.TestCase):
    def test_desligado_nao_muda_nada(self):
        oferta = {"productName": "Pack com 12 Unidades Pepsi", "price": 29.9, "precoOriginal": 80}
        with ligado("off"):
            self.assertEqual("", fmt.chamada_inicial(oferta))
            self.assertEqual("", fmt.linha_preco_unidade(oferta))

    def test_ab_so_na_variante_b(self):
        with ligado("ab"), patch.object(experimentos.config, "AB_TEST_ATIVO", True):
            self.assertTrue(experimentos.usa_formato_fatos({"variante": "B"}))
            self.assertFalse(experimentos.usa_formato_fatos({"variante": "A"}))
        with ligado("ab"), patch.object(experimentos.config, "AB_TEST_ATIVO", False):
            self.assertFalse(experimentos.usa_formato_fatos({"variante": "B"}))
        with patch.object(experimentos.config, "AB_TEST_ATIVO", True), \
             patch.object(experimentos.config, "CHAMADAS_HUMANAS_ATIVAS", False):
            oferta = experimentos.aplicar({"oferta_id": "x", "categoria": "outros"})
        self.assertIn(oferta["variante"], ("A", "B"))   # "outros" entra no A/B do formato

    def test_chamada_so_com_fatos_da_oferta(self):
        with ligado():
            # Histórico do próprio bot vira a chamada (e sai da linha de baixo).
            hist = {"price": 90, "_historico_preco": {"minimo_anterior": 120, "desde_dias": 26, "dias_observados": 26}}
            self.assertEqual("📉 MENOR PREÇO QUE VIMOS NOS ÚLTIMOS 26 DIAS", fmt.chamada_inicial(hist))
            self.assertEqual("", fmt.linha_historico(hist))
            # Desconto só do preço "de" informado pela loja.
            self.assertEqual("🔥 62% DE DESCONTO", fmt.chamada_inicial({"price": 38, "precoOriginal": 100}))
            self.assertEqual("", fmt.chamada_inicial({"price": 38, "priceDiscountRate": 62}))
            # "Menos de" só quando o preço está até 15% abaixo do valor redondo.
            self.assertEqual("💸 POR MENOS DE R$ 200 NO PIX",
                             fmt.chamada_inicial({"price": 196, "precoNoPix": True}))
            self.assertEqual("💸 POR MENOS DE R$ 1.000", fmt.chamada_inicial({"price": 899.9}))
            self.assertEqual("", fmt.chamada_inicial({"price": 120}))
            # Selo Black Friday da loja continua na frente e o histórico fica embaixo.
            bf = dict(hist, blackFriday=True, fonte="Amazon")
            self.assertEqual("🖤 Oferta Black Friday da Amazon", fmt.chamada_inicial(bf))
            self.assertTrue(fmt.linha_historico(bf))

    def test_sem_fato_usa_a_chamada_do_tipo_de_produto(self):
        def chamada(titulo, **extra):
            return fmt.chamada_inicial({"oferta_id": "x1", "productName": titulo, "price": 120, **extra})
        with ligado():
            self.assertIn("PERFUME", chamada("Perfume Natura Essencial Masculino 100ml"))
            self.assertIn(chamada("Creatina Monohidratada 300g"),
                          ("PRA QUEM LEVA O TREINO A SÉRIO", "O POTE TÁ ACABANDO?"))
            # Mesmo produto, mesma frase em toda rede e tentativa.
            self.assertEqual(chamada("Tênis Olympikus Corre 4"), chamada("Tênis Olympikus Corre 4"))
            # Fato da oferta vem antes.
            self.assertEqual("🔥 60% DE DESCONTO",
                             chamada("Perfume Natura Essencial 100ml", precoOriginal=300))
            # Acessório e jogo de tênis de mesa não herdam a chamada do produto.
            self.assertNotIn("PERFUME", chamada("Porta Perfume Acrílico Organizador"))
            self.assertNotIn("TÊNIS", chamada("Tênis de Mesa Kit Raquetes"))
            # Tipo desconhecido fica sem chamada, mesmo com categoria pronta.
            self.assertEqual("", chamada("Zyxw Qwerty 3000", categoria="beleza"))
        with ligado("off"):
            self.assertEqual("", chamada("Perfume Natura Essencial Masculino 100ml"))

    def test_preco_por_unidade_so_quando_o_titulo_diz_quantas(self):
        casos = {
            "Pack com 12 Unidades Pepsi Zero Black 350ml": 12,
            "Kit 10 Potes de Vidro Herméticos 640ml": 10,
            "Caixa com 21 Chiclete Trident Sem Açúcar": 21,
            "Kit 3x Cúrcuma Com Vitamina E - 30 Caps": 3,
            "Kit com 2 camisetas baby look": 2,
            "Kit 5 Pacotes Areia de Gato": 5,
            "kit de 2 a 10 capas de almofada": 0,
            "9 Peças Kit de Limpeza Esfregão": 0,
            "Kit Joelheira E Cotoveleira": 0,
            "Smart Tv 50 Polegadas Qled": 0,
            "Fogão Itatiaia 4 Bocas": 0,
            "Kit 4 Peças Toalhas Banho": 0,
        }
        for titulo, esperado in casos.items():
            self.assertEqual(esperado, fmt.unidades_no_titulo(titulo), titulo)
        with ligado():
            self.assertEqual("👉 R$ 2,49 cada (12 unidades)", fmt.linha_preco_unidade(
                {"productName": "Pack com 12 Unidades Pepsi", "price": 29.88}))

    def test_pra_chegar_no_valor_com_duas_condicoes_ou_mais(self):
        oferta = {"productName": "Monitor Gamer", "price": 359, "precoOriginal": 599, "fonte": "Amazon",
                  "exclusivoPrime": True, "cupom": "25IMPERDIVEL", "lojaOficial": "Philips"}
        with ligado(), patch.object(fmt.config, "AMAZON_PRIME_TESTE_URL", ""):
            self.assertEqual(["Oferta exclusiva para membros Prime", "Use o cupom 25IMPERDIVEL"],
                             fmt.passos_para_o_valor(oferta))
            self.assertEqual([], fmt.passos_para_o_valor({"precoNoPix": True}))
            legenda = fmt.montar_legenda(oferta, "https://www.amazon.com.br/dp/B0?tag=x-20")
            texto = facebook.montar_texto(oferta, "https://www.amazon.com.br/dp/B0?tag=x-20")
        self.assertIn("<b>PRA CHEGAR NO VALOR:</b>\n1. Oferta exclusiva para membros Prime\n"
                      "2. Use o cupom <code>25IMPERDIVEL</code>", legenda)
        self.assertNotIn("🎟 Cupom:", legenda)
        self.assertIn("✅ Loja oficial Philips na Amazon", legenda)
        self.assertTrue(legenda.startswith("💸 POR MENOS DE R$ 400"))
        self.assertIn("PRA CHEGAR NO VALOR:\n1. Oferta exclusiva para membros Prime\n2. Use o cupom 25IMPERDIVEL", texto)
        self.assertNotIn("🎟 Cupom:", texto)


if __name__ == "__main__":
    unittest.main()
