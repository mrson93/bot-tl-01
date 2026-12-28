import io
import json
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import buffer_x
import espere
import main
import store

HOJE = date(2026, 12, 29)


def precos(valor, dias=40, recentes=()):
    """`dias` dias de preço até ontem; `recentes` troca os últimos."""
    valores = [valor] * (dias - len(recentes)) + list(recentes)
    return ";".join(f"{(HOJE - timedelta(days=dias - i)).isoformat()}={v}" for i, v in enumerate(valores))


def candidata(n, preco=140, categoria="casa", titulo="Kit de Potes Herméticos de Vidro com Tampa", **extra):
    return {"id": f"shopee_1_{n}", "title": titulo, "price": preco, "category": categoria,
            "sales": 5000, "rating": 4.9, "image_url": "https://cf.shopee.com.br/file/x", "precos": precos(100), **extra}


PRODUTO = {**candidata(9), "preco": 1249.9, "normal": 999.9, "menor": 899.9, "dias": 47, "pct": 25,
           "lido_em": "29/12, 09h05", "imagem": None,
           "title": "Fritadeira Elétrica Air Fryer Grande Família Digital Inox Premium 8 Litros 220V"}


class MedidaTest(unittest.TestCase):
    def test_so_o_que_esta_mesmo_acima_do_normal(self):
        self.assertEqual({"normal": 100, "menor": 100, "dias": 40, "pct": 40}, espere.avaliar(precos(100), 140, HOJE))
        self.assertIsNone(espere.avaliar(precos(100), 109, HOJE))            # perto do normal
        self.assertIsNone(espere.avaliar(precos(100), 170, HOJE))            # diferença grande demais
        self.assertIsNone(espere.avaliar(precos(100, dias=19), 140, HOJE))   # pouco histórico
        self.assertIsNone(espere.avaliar("", 140, HOJE))
        self.assertIsNone(espere.avaliar(precos(40), 49.9, HOJE))            # 25%, mas só R$ 9,90
        self.assertIsNotNone(espere.avaliar(precos(40), 50, HOJE))
        self.assertIsNone(espere.avaliar(precos(100), None, HOJE))

    def test_preco_novo_que_ja_dura_semanas_nao_conta(self):
        self.assertIsNone(espere.avaliar(precos(100, recentes=[140] * 15), 140, HOJE))
        self.assertIsNotNone(espere.avaliar(precos(100, recentes=[140] * 14), 140, HOJE))

    def test_o_preco_de_hoje_nao_entra_no_normal(self):
        com_hoje = f"{precos(100, dias=20)};{HOJE.isoformat()}=1"
        self.assertEqual((100, 20), tuple(espere.avaliar(com_hoje, 140, HOJE)[k] for k in ("menor", "dias")))


class PostTest(unittest.TestCase):
    def test_textos_cabem_e_nao_citam_loja_nem_link_de_compra(self):
        bluesky = espere.texto_curto(PRODUTO, espere.CHAMADA)
        self.assertLessEqual(len(bluesky), 300)
        self.assertEqual(1, bluesky.count(espere.CHAMADA))
        link = espere.link_alerta(PRODUTO)
        self.assertEqual("https://t.me/TaBaratoAlertaDePrecoBot?start=e_sp_1_9", link)
        no_x = buffer_x._com_hashtag(espere.texto_curto(PRODUTO, f"Quer aviso quando baixar? {link}"))
        self.assertLessEqual(buffer_x._comprimento_x(no_x), 280)
        completo = espere.texto_completo(PRODUTO)
        self.assertLessEqual(len(completo), 1024)
        self.assertIn("Está 25% acima do normal. Anotamos o preço dele em 47 dias, e o menor foi R$ 899,90.", completo)
        for palavra in ("Shopee", "shopee", "#ad", "http"):
            self.assertNotIn(palavra, completo + bluesky)

    def test_arte_vertical_e_branca(self):
        imagem = Image.open(io.BytesIO(espere.cartao(PRODUTO)))
        self.assertEqual((1080, 1350), imagem.size)
        self.assertTrue(all(c > 250 for c in imagem.getpixel((5, 5))))


class PublicacaoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.saiu, self.falhas = [], {}
        self.lojas = {}                       # leituras ao vivo: {"1_2": {...}}
        self.lista = [candidata(1), candidata(2, categoria="moda")]

        def rede(nome):
            def publicar(produto, url, chave):
                if self.falhas.get(nome):
                    self.falhas[nome] -= 1
                    raise RuntimeError("fora do ar")
                self.saiu.append((nome, produto["id"], produto["preco"], chave))
            return nome, publicar

        def ao_vivo(ids):
            padrao = {"disponivel": True, "preco": 140, "preco_max": None, "imagem": None}
            return {i: self.lojas.get(i, padrao) for i in ids}
        for alvo, nome, valor in ((store, "_DB", Path(self.tmp.name) / "postadas.db"),
                                  (espere, "_redes", lambda: [rede("Telegram"), rede("Bluesky")]),
                                  (espere.carrossel, "_hospedar", lambda imagens: ["https://canaltabarato.com.br/x.jpg"]),
                                  (espere.site_publisher, "ler_espere", lambda: self.lista),
                                  (espere.shopee, "consultar_monitor", ao_vivo)):
            remendo = patch.object(alvo, nome, valor)
            remendo.start()
            self.addCleanup(remendo.stop)

    def rodar(self, dia=29, hora=9, **config):
        with patch.multiple(espere.config, **{"ESPERE_ATIVO": True, **config}), patch("builtins.print"):
            return espere.publicar_se_preciso(datetime(2026, 12, dia, hora, 5))

    def test_uma_vez_por_dia_em_cada_rede_so_de_manha(self):
        self.assertFalse(self.rodar(hora=8))
        self.assertFalse(self.rodar(hora=12))
        self.assertFalse(self.rodar(ESPERE_ATIVO=False))
        self.assertTrue(self.rodar())
        self.assertFalse(self.rodar(hora=10))
        self.assertEqual([("Telegram", "shopee_1_1", 140, "espere_um_pouco_2026-12-29"),
                          ("Bluesky", "shopee_1_1", 140, "espere_um_pouco_2026-12-29")], self.saiu)

    def test_varia_o_produto_e_a_categoria_e_nao_repete_em_30_dias(self):
        self.lista = [candidata(1), candidata(3), candidata(2, categoria="moda")]
        self.rodar(dia=29)
        self.rodar(dia=30)
        self.rodar(dia=31)
        self.assertEqual(["shopee_1_1", "shopee_1_2", "shopee_1_3"], [s[1] for s in self.saiu[::2]])
        self.lista = [candidata(1)]
        store._definir_estado("espere_do_dia", "{}")
        with patch.object(espere, "_redes", lambda: [("X", lambda *a: self.fail("repetiu o produto"))]):
            self.assertFalse(self.rodar(dia=31, hora=10))

    def test_o_preco_ao_vivo_manda(self):
        self.lojas = {"1_1": {"disponivel": True, "preco": 101, "preco_max": None},     # já baixou
                      "1_2": {"disponivel": True, "preco": 140, "preco_max": 190}}      # varia por tamanho
        self.assertFalse(self.rodar())
        self.lojas["1_1"] = {"disponivel": False, "preco": None}
        self.lojas["1_2"] = {"disponivel": True, "preco": 135, "preco_max": None}
        self.assertTrue(self.rodar(hora=10))
        self.assertEqual({("shopee_1_2", 135)}, {s[1:3] for s in self.saiu})

    def test_rede_que_falhou_tenta_de_novo_com_o_mesmo_produto(self):
        self.falhas["Bluesky"] = 1
        self.assertTrue(self.rodar())
        self.lista = [candidata(7)]
        self.assertTrue(self.rodar(hora=10))
        self.assertEqual([("Telegram", "shopee_1_1"), ("Bluesky", "shopee_1_1")], [s[:2] for s in self.saiu])

    def test_depois_da_primeira_rede_o_preco_que_baixou_encerra_o_dia(self):
        self.falhas["Bluesky"] = 1
        self.assertTrue(self.rodar())
        self.lojas["1_1"] = {"disponivel": True, "preco": 99, "preco_max": None}
        self.assertFalse(self.rodar(hora=10))
        self.assertEqual(1, len(self.saiu))

    def test_loja_fora_do_ar_deixa_para_a_proxima_rodada(self):
        self.lista = [candidata(n) for n in range(1, 9)]
        self.falhas["Bluesky"] = 1
        with patch.object(espere.shopee, "consultar_monitor", side_effect=RuntimeError("System Error")) as loja:
            self.assertFalse(self.rodar())
            self.assertEqual(3, loja.call_count)
        self.assertTrue(self.rodar(hora=10))       # saiu só no Telegram
        with patch.object(espere.shopee, "consultar_monitor", side_effect=RuntimeError("System Error")):
            self.assertFalse(self.rodar(hora=10))
        self.assertTrue(self.rodar(hora=11))
        self.assertEqual([("Telegram", "shopee_1_1"), ("Bluesky", "shopee_1_1")], [s[:2] for s in self.saiu])

    def test_oferta_recente_produto_intimo_remedio_e_natal_ficam_fora(self):
        self.lista = [candidata(1), candidata(4, titulo="Vibrador Recarregável"),
                      candidata(5, titulo="Rejuvex Ultra 60 Cápsulas"),
                      candidata(8, titulo="Jogo Americano Natalino"), candidata(6, id="amazon_B000000001")]
        with patch.object(espere.store, "dias_desde_postagem", return_value=3):
            self.assertFalse(self.rodar())
        self.assertTrue(self.rodar(hora=10))
        self.assertEqual({"shopee_1_1"}, {s[1] for s in self.saiu})

    def test_o_que_esta_em_espera_nao_sai_como_oferta(self):
        store._definir_estado("espere_feitos", json.dumps(
            {"shopee_1_1": {"data": date.today().isoformat(), "normal": 100, "categoria": "casa"},
             "shopee_1_2": {"data": (date.today() - timedelta(days=15)).isoformat(), "normal": 100, "categoria": "casa"}}))
        oferta = {"fonte": "Shopee", "oferta_id": "shopee_1_1", "price": 140, "priceDiscountRate": 60,
                  "ratingStar": 4.9, "sales": 5000, "comissao": 0.2, "productName": "Kit de Potes"}
        self.assertEqual("espere", main.motivo_rejeicao_filtro(dict(oferta)))
        self.assertIsNone(main.motivo_rejeicao_filtro({**oferta, "price": 99}))                 # voltou ao normal
        self.assertIsNone(main.motivo_rejeicao_filtro({**oferta, "oferta_id": "shopee_1_2"}))   # já passou o prazo
        self.assertIsNone(main.motivo_rejeicao_filtro({**oferta, "oferta_id": "shopee_1_8"}))


if __name__ == "__main__":
    unittest.main()
