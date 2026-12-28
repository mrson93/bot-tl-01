import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

import bluesky
import buffer_x
import facebook
import main
import site_publisher
import store
import telegram_poster as fmt

DIA = 86400
AGORA = int(datetime(2026, 12, 28, 12).timestamp())


class ComBanco(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        remendo = patch.object(store, "_DB", Path(self.tmp.name) / "postadas.db")
        remendo.start()
        self.addCleanup(remendo.stop)


class HistoricoDoSiteTest(ComBanco):
    def test_junta_o_do_bot_com_o_do_site_dia_a_dia(self):
        oferta = {"fonte": "Amazon", "oferta_id": "amazon_B000000001"}
        store.registrar_precos_produtos([dict(oferta, price=90)], agora=AGORA - 2 * DIA)
        store.registrar_precos_produtos([dict(oferta, price=50)], agora=AGORA)
        # Dia repetido fica com o menor; hoje, dia velho demais e lixo ficam de fora.
        store.guardar_historicos_site(["amazon_B000000001"], {"amazon_B000000001": (
            "2026-12-28=40;2026-12-26=95;2026-12-25=80;2026-12-25=85;2026-12-10=100;"
            "2026-01-01=1;lixo;2026-12-24=;2026-13-40=2;2026-12-23=-5")}, agora=AGORA)
        self.assertEqual({"dias_observados": 3, "minimo_anterior": 80.0, "mediana": 90.0, "desde_dias": 18},
                         store.historico_preco("Amazon", "amazon_B000000001", agora=AGORA))

    def test_pergunta_uma_vez_por_dia_e_guarda_a_ultima_resposta(self):
        self.assertEqual(["a", "b"], store.historicos_a_buscar(["a", "b", "a", None, ""], agora=AGORA))
        store.guardar_historicos_site(["a", "b"], {"a": "2026-12-20=10"}, agora=AGORA)
        self.assertEqual(["c"], store.historicos_a_buscar(["a", "b", "c"], agora=AGORA + 3600))
        self.assertEqual(["a"], store.historicos_a_buscar(["a"], agora=AGORA + DIA))
        # Site fora no dia seguinte: vale a resposta de ontem.
        self.assertEqual(1, store.historico_preco("x", "a", agora=AGORA + DIA)["dias_observados"])
        store.guardar_historicos_site(["c"], {}, agora=AGORA + 5 * DIA)
        self.assertIsNone(store.historico_preco("x", "a", agora=AGORA + 5 * DIA))

    def test_rodada_busca_no_site_e_segue_se_ele_falhar(self):
        ofertas = [{"oferta_id": "amazon_B000000001"}, {"oferta_id": "amazon_B000000002"}]
        with patch.object(site_publisher, "esta_configurado", return_value=True), \
             patch.object(site_publisher, "ler_historicos", side_effect=RuntimeError("fora")) as ler, \
             patch("builtins.print"):
            self.assertEqual(0, main.completar_historicos(ofertas))
            ler.side_effect = None
            ler.return_value = {"amazon_B000000001": "2026-12-20=10"}
            self.assertEqual(1, main.completar_historicos(ofertas))
            self.assertEqual(0, main.completar_historicos(ofertas))   # já perguntou hoje
        self.assertEqual(2, ler.call_count)
        with patch.object(site_publisher, "esta_configurado", return_value=False):
            self.assertEqual(0, main.completar_historicos([{"oferta_id": "z"}]))

    def test_pede_em_grupos_e_recusa_resposta_de_erro(self):
        ok = Mock(status_code=200, json=lambda: {"historicos": {"a": "x"}})
        with patch.object(site_publisher, "_api_path", return_value="https://site/api"), \
             patch.object(site_publisher.requests, "post", return_value=ok) as post:
            self.assertEqual({"a": "x"}, site_publisher.ler_historicos([str(i) for i in range(450)]))
            self.assertEqual([200, 200, 50], [len(c.kwargs["json"]["ids"]) for c in post.call_args_list])
            post.return_value = Mock(status_code=500)
            with self.assertRaises(RuntimeError):
                site_publisher.ler_historicos(["a"])


def oferta(**extra):
    base = {"fonte": "Shopee", "oferta_id": "shopee_1_1", "productName": "Jogo de Taças Diamond 6 Unidades",
            "price": 29.99, "precoOriginal": 59.98, "priceDiscountRate": 50, "ratingStar": 4.9, "sales": 1200,
            "_historico_preco": {"dias_observados": 57, "minimo_anterior": 31.9, "mediana": 36.99, "desde_dias": 57}}
    base.update(extra)
    return base


class LinhaMedidoTest(unittest.TestCase):
    LINHA = "🔎 Desconto anunciado: 50% · medido por nós: 19% (normal: R$ 36,99)"

    def test_so_com_historico_e_queda_de_verdade(self):
        historico = oferta()["_historico_preco"]
        self.assertEqual(self.LINHA, fmt.linha_medido(oferta()))
        self.assertEqual(self.LINHA.split(" (")[0], fmt.linha_medido(oferta(), curta=True))
        for sem in (oferta(_historico_preco=None), oferta(_historico_preco=dict(historico, dias_observados=6)),
                    oferta(_historico_preco=dict(historico, desde_dias=6)), oferta(price=36.0, precoOriginal=72.0),
                    oferta(precoOriginal=None, priceDiscountRate=0), oferta(price=0)):
            self.assertEqual("", fmt.linha_medido(sem))
        # Loja que só manda a porcentagem, sem o preço "de".
        self.assertIn("anunciado: 62%", fmt.linha_medido(oferta(precoOriginal=None, priceDiscountRate=62)))

    def test_empate_com_o_menor_preco_tambem_e_noticia(self):
        historico = {"dias_observados": 46, "minimo_anterior": 29.99, "mediana": 36.99, "desde_dias": 89}
        empate = oferta(_historico_preco=historico)
        self.assertEqual("📉 No menor preço que vimos nos últimos 89 dias", fmt._texto_historico(empate))
        self.assertEqual(self.LINHA, fmt.linha_medido(empate))
        # Um centavo acima do menor já não é o menor; preço parado não é notícia.
        self.assertIn("abaixo do preço normal", fmt._texto_historico(dict(empate, price=30.0)))
        self.assertEqual("", fmt._texto_historico(oferta(_historico_preco=dict(historico, mediana=29.99))))
        self.assertEqual("", fmt._texto_historico(oferta(_historico_preco=dict(historico, dias_observados=5))))

    def test_nao_repete_o_preco_normal_que_a_abertura_ja_disse(self):
        o = oferta(_historico_preco={"dias_observados": 40, "minimo_anterior": 28.0, "mediana": 36.99, "desde_dias": 40})
        self.assertIn("abaixo do preço normal (R$ 36,99", fmt._texto_historico(o))
        self.assertNotIn("normal", fmt.linha_medido(o))

    def test_aparece_nas_quatro_redes_e_cabe_no_limite(self):
        link = "https://go.canaltabarato.com.br/abc12345"
        comprida = oferta(productName="Lavadora de Alta Pressão Ousada Plus 2200 1750 PSI 1500W com Mangueira de 5 Metros "
                                      "e Aplicador de Detergente para Carro e Calçada")
        for o in (oferta(), comprida):
            curto, _ = bluesky.montar_texto(o, link)
            no_x = buffer_x.montar_texto(o, link)
            for texto in (fmt.montar_legenda(o, link), curto, no_x, facebook.montar_texto(o, link)):
                self.assertIn("🔎 Desconto anunciado: 50% · medido por nós: 19%", texto)
                self.assertIn(link, texto)
            self.assertLessEqual(len(curto) + len(bluesky.FIM_OFERTA), 300)
            self.assertLessEqual(buffer_x._comprimento_x(buffer_x._da_oferta(no_x)), 280)
        self.assertNotIn("🔎", fmt.montar_legenda(oferta(_historico_preco=None), link))


if __name__ == "__main__":
    unittest.main()
