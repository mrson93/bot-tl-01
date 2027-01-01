import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import config
import main
import relatorio
import store
import telegram_poster

BRT = ZoneInfo("America/Sao_Paulo")


class PlacarRedesTest(unittest.TestCase):
    def test_ordena_por_cliques_a_cada_100_posts_e_marca_rede_sem_retorno(self):
        cliques = {"por_canal": {"Telegram": 6, "Bluesky": 2, "site": 40},
                   "por_origem": {"bsky": 5, "google": 9}}
        posts = {"Amazon": {"Telegram": 30, "Bluesky": 30, "Facebook": 25, "Site": 30},
                 "Shopee": {"Telegram": 10, "X": 5}}
        linhas = relatorio.placar_redes(cliques, posts)
        self.assertEqual("Telegram: 40 posts · 6 cliques · 15,00 a cada 100 posts", linhas[0])
        self.assertEqual("Bluesky: 30 posts · 2 cliques · 6,67 a cada 100 posts · 5 visitas ao site",
                         linhas[1])
        self.assertIn("⚠️ Facebook: 25 posts · 0 cliques · 0,00 a cada 100 posts · "
                      "nenhum retorno: vale pausar?", linhas)
        # Poucos posts ainda não bastam para sugerir pausa.
        self.assertIn("X: 5 posts · 0 cliques · 0,00 a cada 100 posts", linhas)
        self.assertFalse(any(linha.startswith("Site") for linha in linhas))

    def test_sem_dados_nao_gera_bloco(self):
        self.assertEqual([], relatorio.placar_redes(None, {}))
        texto = relatorio._texto([], "08/12/2026", placar=["Telegram: 1 posts · 1 cliques"])
        self.assertIn("🏁 PLACAR DAS REDES · 7 DIAS\n• Telegram: 1 posts · 1 cliques", texto)
        self.assertNotIn("PLACAR", relatorio._texto([], "08/12/2026", placar=[]))


class PostDoDiaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = patch.object(store, "_DB", Path(self.tmp.name) / "estado.db")
        self.db.start()
        self.agora = datetime(2026, 12, 9, 21, 10, tzinfo=BRT)
        base = self.agora.replace(hour=12).timestamp()
        store.marcar_postada("a", 99.9, 70, "Amazon", agora=base, titulo="Fone inflado")
        store.marcar_postada("b", 49.9, 40, "Shopee", agora=base, titulo="Garrafa térmica 1L")
        store.marcar_postada("c", 10.0, 90, "Shopee", agora=base, titulo="Desconto irreal")
        store.marcar_postada("d", 80.0, 60, "Amazon", agora=base - 86400, titulo="Ontem")

    def tearDown(self):
        self.db.stop()
        self.tmp.cleanup()

    def test_escolhe_maior_desconto_real_de_hoje(self):
        def historico(fonte, oferta_id, agora=None):
            # "a" sempre custou isso: o desconto de 70% é inflado.
            return {"mediana": 99.9, "dias_observados": 30, "desde_dias": 60} if oferta_id == "a" else None
        with patch.object(store, "historico_preco", side_effect=historico):
            escolhida = main.escolher_post_do_dia(self.agora)
        self.assertEqual("b", escolhida["oferta_id"])
        self.assertEqual("🏆 OFERTA DO DIA\n\nGarrafa térmica 1L\n\n💰 R$ 49,90 · 40% off na Shopee",
                         main.texto_post_do_dia(escolhida))

    def test_titulo_longo_e_cortado_na_palavra(self):
        texto = main.texto_post_do_dia({"productName": "Palavra " * 40, "price": 10,
                                        "priceDiscountRate": 30, "fonte": "Amazon"}, 30)
        self.assertIn("\nPalavra Palavra Palavra…\n", texto)

    def test_publica_uma_vez_por_rede_no_horario(self):
        enviados = []
        with patch.object(main.bluesky, "esta_configurada", return_value=True), \
             patch.object(main.buffer_x, "esta_configurada", return_value=True), \
             patch.object(config, "X_SO_OFERTAS_E_CUPONS", False), \
             patch.object(main.bluesky, "postar_post_do_dia",
                          side_effect=lambda t, l, i: enviados.append(("Bluesky", l, i))), \
             patch.object(main.buffer_x, "postar_post_do_dia",
                          side_effect=lambda t, l, i: enviados.append(("X", l, i))), \
             patch.object(config, "CONVITE_TELEGRAM_URL", "https://t.me/CanalTaBarato"), \
             patch.object(store, "historico_preco", return_value=None):
            self.assertFalse(main.publicar_post_do_dia_se_preciso(self.agora.replace(hour=15)))
            self.assertTrue(main.publicar_post_do_dia_se_preciso(self.agora))
            self.assertFalse(main.publicar_post_do_dia_se_preciso(self.agora.replace(hour=22)))
        # Sem histórico, "a" (70%) é a de maior desconto; "c" (90%) fica de fora.
        self.assertEqual([("Bluesky", "https://t.me/CanalTaBarato", "a"),
                          ("X", "https://t.me/CanalTaBarato", "a")], enviados)

    def test_textos_cabem_no_bluesky_e_no_x(self):
        import buffer_x
        texto = main.texto_post_do_dia({"productName": "Produto com nome bem comprido " * 10,
                                        "price": 1234.5, "priceDiscountRate": 55, "fonte": "Mercado Livre"})
        completo = f"{texto}\n\n📣 Link e mais ofertas no canal: https://t.me/CanalTaBarato"
        self.assertLessEqual(len(completo), 300)
        self.assertLessEqual(buffer_x._comprimento_x(completo), 280)


class ShopeeVendasTest(unittest.TestCase):
    def test_shopee_aceita_menos_vendas_que_as_outras_lojas(self):
        base = {"price": 80, "priceDiscountRate": 40, "ratingStar": 4.8, "sales": 30,
                "comissao": 0.2}
        with patch.object(config, "MIN_SALES", 50), patch.object(config, "SHOPEE_MIN_SALES", 20), \
             patch.object(config, "MIN_GANHO", 0), \
             patch.object(main.desempenho, "parece_replica", return_value=False), \
             patch.object(main.desempenho, "parece_modelo_antigo", return_value=False):
            self.assertIsNone(main.motivo_rejeicao_filtro(dict(base, fonte="Shopee")))
            self.assertEqual("vendas", main.motivo_rejeicao_filtro(dict(base, fonte="AliExpress")))
            self.assertEqual("vendas", main.motivo_rejeicao_filtro(dict(base, fonte="Shopee", sales=10)))


    def test_shopee_com_desconto_baixo_so_entra_se_vende_muito(self):
        def motivo(desconto, vendas, nota=4.8, fonte="Shopee", preco=300):
            return main.motivo_rejeicao_filtro({
                "fonte": fonte, "productName": "Organizador", "price": preco,
                "priceDiscountRate": desconto, "sales": vendas, "ratingStar": nota, "comissao": 0.2})
        with patch.multiple(config, MIN_DISCOUNT=15, SHOPEE_MIN_DISCOUNT=10, DESCONTO_PREFERIDO=30,
                            VENDAS_EXCECAO_DESCONTO=1000, SHOPEE_MIN_SALES=20, SHOPEE_MIN_RATING=4.7,
                            MIN_RATING=4, MIN_PRICE=20, MIN_GANHO=2):
            self.assertIsNone(motivo(12, 1000))
            self.assertEqual("desconto_preferido", motivo(12, 999))        # comissão alta não basta
            self.assertEqual("desconto_preferido", motivo(12, 5000, 4.7))
            self.assertEqual("desconto", motivo(9, 5000))
            self.assertIsNone(motivo(16, 50))                              # como antes: comissão alta
            self.assertEqual("desconto", motivo(12, 5000, fonte="AliExpress"))

    def test_minimo_de_vendas_da_shopee_sem_variavel(self):
        fluxo = (Path(main.__file__).parent / ".github/workflows/bot.yml").read_text(encoding="utf-8")
        self.assertIn("vars.SHOPEE_MIN_SALES || '20'", fluxo)
        self.assertIn("vars.SHOPEE_MIN_DISCOUNT || '10'", fluxo)


class VotosCupomTest(unittest.TestCase):
    def test_botoes_de_voto_no_cupom(self):
        self.assertEqual([{"text": "👍 Funcionou", "callback_data": "cv:1:mercadolivre_cupom_7"},
                          {"text": "👎 Não funcionou", "callback_data": "cv:0:mercadolivre_cupom_7"}],
                         telegram_poster.linha_votos_cupom("mercadolivre_cupom_7"))
        self.assertIsNone(telegram_poster.linha_votos_cupom(""))
        self.assertIsNone(telegram_poster.linha_votos_cupom("x" * 70))


if __name__ == "__main__":
    unittest.main()
