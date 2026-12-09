import unittest
from unittest.mock import patch

import config
import main
import relatorio
import shortlinks


class HorarioTest(unittest.TestCase):
    def test_faixas_de_horario_com_melhor_e_pior(self):
        por_hora = {9: {"links": 10, "cliques": 0}, 10: {"links": 10, "cliques": 1},
                    19: {"links": 20, "cliques": 4}, 2: {"links": 3, "cliques": 3}}
        linhas = relatorio.linhas_horario(por_hora)
        self.assertEqual("09–12h: 20 posts · 1 cliques · 5,00 a cada 100", linhas[0])
        self.assertIn("18–21h: 20 posts · 4 cliques · 20,00 a cada 100", linhas)
        # A madrugada tem poucos posts: aparece, mas não vira "melhor horário".
        self.assertIn("00–06h: 3 posts · 3 cliques · 100,00 a cada 100", linhas)
        self.assertEqual("Melhor horário: 18–21h · pior: 09–12h", linhas[-1])
        self.assertEqual([], relatorio.linhas_horario({}))
        sem_clique = relatorio.linhas_horario({9: {"links": 30, "cliques": 0}})
        self.assertFalse(any(l.startswith("Melhor") for l in sem_clique))

    def test_bloco_no_relatorio_e_leitura_do_redirecionador(self):
        texto = relatorio._texto([], "14/12/2026", horarios=["18–21h: 1 posts · 1 cliques"])
        self.assertIn("Por horário do post (links curtos):\n• 18–21h: 1 posts · 1 cliques", texto)
        resposta = unittest.mock.Mock(status_code=200)
        resposta.json.return_value = {"total": 1, "by_post_hour": {"19": {"links": 4, "clicks": 1},
                                                                   "99": {"links": 1, "clicks": 1}}}
        with patch.object(shortlinks.config, "SHORTLINK_API_URL", "https://go.canaltabarato.com.br"), \
             patch.object(shortlinks.requests, "get", return_value=resposta):
            resumo = shortlinks.resumo_cliques(unittest.mock.Mock(timestamp=lambda: 0),
                                               unittest.mock.Mock(timestamp=lambda: 1))
        self.assertEqual({19: {"links": 4, "cliques": 1}}, resumo["por_hora_post"])


class DescontoMedidoTest(unittest.TestCase):
    def test_marca_queda_sobre_a_media_sem_mudar_o_desconto_da_loja(self):
        ofertas = [{"oferta_id": "shopee_1_1", "price": 60, "priceDiscountRate": 5},
                   {"oferta_id": "shopee_1_2", "price": 120, "priceDiscountRate": 5},
                   {"oferta_id": "shopee_1_3", "price": 60, "priceDiscountRate": 5}]
        medias = {"shopee_1_1": (100, 12), "shopee_1_2": (100, 12), "shopee_1_3": (100, 3)}
        self.assertEqual(1, main.aplicar_desconto_medido(ofertas, medias))
        self.assertEqual(40.0, ofertas[0]["_desconto_medido"])
        self.assertEqual(5, ofertas[0]["priceDiscountRate"])
        self.assertEqual(12, ofertas[0]["_media_site"]["dias_observados"])
        self.assertNotIn("_desconto_medido", ofertas[1])   # acima da média
        self.assertNotIn("_desconto_medido", ofertas[2])   # pouco histórico

    def test_desconto_medido_passa_no_filtro_e_pesa_na_nota(self):
        base = {"price": 60, "priceDiscountRate": 5, "ratingStar": 4.8, "sales": 500,
                "fonte": "Shopee", "comissao": 0.1}
        with patch.object(config, "MIN_GANHO", 0), patch.object(config, "MIN_DISCOUNT", 15), \
             patch.object(config, "DESCONTO_PREFERIDO", 30), \
             patch.object(main.desempenho, "parece_replica", return_value=False), \
             patch.object(main.desempenho, "parece_modelo_antigo", return_value=False):
            self.assertEqual("desconto", main.motivo_rejeicao_filtro(dict(base)))
            self.assertIsNone(main.motivo_rejeicao_filtro(dict(base, _desconto_medido=40)))
        with patch.object(main.store, "historico_preco", return_value=None):
            self.assertGreater(main.pontuacao(dict(base, _desconto_medido=40)),
                               main.pontuacao(dict(base)))


if __name__ == "__main__":
    unittest.main()
