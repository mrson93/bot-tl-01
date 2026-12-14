import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo

from PIL import Image

import carrossel
import carrossel_card
import config
import main
import relatorio
import store

BRT = ZoneInfo("America/Sao_Paulo")


def oferta(i, **extra):
    base = {"oferta_id": f"shopee_{i}_{i}", "productName": f"Produto de casa número {i}",
            "price": 20.0 + i, "priceDiscountRate": 30 + i, "fonte": "Shopee", "categoria": "casa",
            "imageUrl": f"https://cf.shopee.com.br/file/{i}",
            "productUrl": f"https://shopee.com.br/product/{i}/{i}"}
    base.update(extra)
    return base


def resposta(status=200, corpo=None):
    r = MagicMock()
    r.status_code = status
    r.json.return_value = corpo or {}
    r.text = str(corpo)
    return r


class SlidesTest(unittest.TestCase):
    def test_capa_cinco_produtos_e_fechamento_em_jpeg_4_por_5(self):
        foto = Image.new("RGB", (600, 600), "red")
        slides = carrossel_card.gerar("5 ACHADOS DE CASA ATÉ R$ 50",
                                      [oferta(i, _media_30d=60.0) for i in range(1, 6)],
                                      baixar=lambda url: foto)
        self.assertEqual(7, len(slides))
        for slide in slides:
            self.assertTrue(slide.startswith(b"\xff\xd8\xff"))
            self.assertLessEqual(len(slide), carrossel_card.LIMITE_BYTES)
        from io import BytesIO
        self.assertEqual((1080, 1350), Image.open(BytesIO(slides[1])).size)

    def test_sem_foto_ainda_monta(self):
        slides = carrossel_card.gerar("TEMA", [oferta(1)], baixar=lambda url: None)
        self.assertEqual(3, len(slides))


class TemasTest(unittest.TestCase):
    def test_rodizio_por_dia_e_presentes_so_no_fim_do_ano(self):
        dezembro = [t[0] for t in carrossel.temas_do_dia(date(2026, 12, 12))]
        self.assertIn("presentes", dezembro)
        self.assertEqual(len(carrossel.TEMAS), len(dezembro))
        self.assertNotIn("presentes", [t[0] for t in carrossel.temas_do_dia(date(2027, 3, 1))])
        self.assertNotEqual(carrossel.temas_do_dia(date(2026, 12, 12))[0],
                            carrossel.temas_do_dia(date(2026, 12, 13))[0])

    def test_filtros_e_limite_por_categoria(self):
        casa50 = next(t for t in carrossel.TEMAS if t[0] == "casa50")
        ofertas = [oferta(1, price=45), oferta(2, price=80), oferta(3, categoria="beleza", price=10)]
        self.assertEqual(["shopee_1_1"], [o["oferta_id"] for o in carrossel.ordenar(casa50, ofertas, {})])
        quedas = next(t for t in carrossel.TEMAS if t[0] == "quedas")
        duas = [oferta(1), oferta(2)]
        self.assertFalse(carrossel.cabe_na_lista(duas, oferta(3), quedas))
        self.assertTrue(carrossel.cabe_na_lista(duas, oferta(3, categoria="beleza"), quedas))
        self.assertTrue(carrossel.cabe_na_lista(duas, oferta(3), casa50))
        self.assertFalse(carrossel.cabe_na_lista(duas, oferta(1), casa50))
        cliques = next(t for t in carrossel.TEMAS if t[0] == "cliques")
        self.assertEqual(["shopee_2_2", "shopee_1_1"], [o["oferta_id"] for o in carrossel.ordenar(
            cliques, duas + [oferta(3)], {"shopee_1_1": 3, "shopee_2_2": 9})])

    def test_legenda_numerada_com_links_no_perfil(self):
        texto = carrossel.legenda("5 ACHADOS DE CASA ATÉ R$ 50", [oferta(1, _media_30d=40.0)])
        self.assertIn("1. Produto de casa número 1: R$ 21,00 (-48%)", texto)
        self.assertIn("canaltabarato.com.br/achados", texto)
        self.assertIn("#ad", texto)
        self.assertTrue(texto.startswith("5 achados de casa até R$ 50 👇"))


    def test_legenda_facebook_com_o_link_de_cada_achado(self):
        ofertas = [oferta(1, _media_30d=40.0), oferta(2)]
        itens = [{"link": "https://go.canaltabarato.com.br/aaa111"}, {"link": "https://go.canaltabarato.com.br/bbb222"}]
        texto = carrossel.legenda_facebook("5 ACHADOS DE CASA ATÉ R$ 50", ofertas, itens)
        self.assertIn("1. Produto de casa número 1: R$ 21,00 (-48%)\n👉 https://canaltabarato.com.br/aaa111", texto)
        self.assertIn("👉 https://canaltabarato.com.br/bbb222", texto)
        self.assertNotIn("Links no perfil", texto)
        self.assertIn("#ad", texto)


class PublicacaoTest(unittest.TestCase):
    def setUp(self):
        self.cfg = patch.multiple(config, FACEBOOK_PAGE_ID="123", FACEBOOK_PAGE_ACCESS_TOKEN="tok",
                                  FACEBOOK_GRAPH_API_VERSION="v26.0",
                                  REELS_ESPERA_TENTATIVAS=3, REELS_ESPERA_SEGUNDOS=1)
        self.cfg.start()
        self.sono = patch.object(carrossel.time, "sleep")
        self.sono.start()

    def tearDown(self):
        self.cfg.stop()
        self.sono.stop()

    def test_instagram_cria_filhos_carrossel_e_publica(self):
        chamadas = []

        def graph(metodo, url, **kw):
            dados = kw.get("data") or kw.get("params") or {}
            chamadas.append((metodo, url.split("/v26.0/")[1], dados))
            if dados.get("is_carousel_item"):
                return resposta(200, {"id": str(100 + len(chamadas))})
            if dados.get("media_type") == "CAROUSEL":
                return resposta(200, {"id": "555"})
            if url.endswith("/555"):
                return resposta(200, {"status_code": "FINISHED"})
            return resposta(200, {"id": "999"})

        with patch.object(carrossel.instagram_stories, "_conta_instagram", return_value="777"), \
             patch.object(carrossel.reels.requests, "request", side_effect=graph):
            media = carrossel.postar_instagram(["https://a/1.jpg", "https://a/2.jpg"], "legenda")
        self.assertEqual("999", media)
        self.assertEqual({"media_type": "CAROUSEL", "children": "101,102", "caption": "legenda"},
                         chamadas[2][2])
        self.assertEqual(("POST", "777/media_publish", {"creation_id": "555"}), chamadas[-1])

    def test_facebook_album_com_fotos_anexadas(self):
        chamadas = []

        def graph(metodo, url, **kw):
            chamadas.append((url.split("/v26.0/")[1], kw.get("data")))
            if url.endswith("/photos"):
                return resposta(200, {"id": str(len(chamadas))})
            return resposta(200, {"id": "123_456"})

        with patch.object(carrossel.reels.requests, "request", side_effect=graph):
            self.assertEqual("123_456", carrossel.postar_facebook(["https://a/1.jpg", "https://a/2.jpg"], "oi"))
        self.assertEqual({"url": "https://a/1.jpg", "published": "false"}, chamadas[0][1])
        self.assertEqual('{"media_fbid":"2"}', chamadas[2][1]["attached_media[1]"])

    def test_item_da_pagina(self):
        item = carrossel.item_da_pagina(1, oferta(1, _media_30d=40.0), "https://go.canaltabarato.com.br/x")
        self.assertEqual((1, 21.0, 40.0, 48, True), (item["n"], item["preco"], item["antes"],
                                                     item["queda"], item["media_30d"]))


class FluxoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = patch.object(store, "_DB", Path(self.tmp.name) / "estado.db")
        self.db.start()
        self.agora = datetime(2026, 12, 12, 20, 5, tzinfo=BRT)
        base = self.agora.timestamp() - 2 * 86400
        self.consulta = {}
        for i in range(1, 8):
            oid = f"shopee_{i}_{i}"
            store.marcar_postada(oid, 20.0 + i, 30 + i, "Shopee", agora=base, titulo=f"Produto {i}")
            with store._conn() as con:
                con.execute("UPDATE postadas SET categoria=? WHERE id=?",
                            ("casa" if i % 2 else "cozinha", oid))
            self.consulta[oid] = oferta(i)
        self.patches = [
            patch.object(main.store, "historico_preco", return_value=None),
            patch.object(main.site_publisher, "ler_medias_shopee", return_value={}),
            patch.object(main.site_publisher, "esta_configurado", return_value=True),
            patch.object(main.shopee, "consultar_produtos",
                         side_effect=lambda ids: {i: dict(self.consulta[i]) for i in ids if i in self.consulta}),
            patch.object(main.shopee, "gerar_link", side_effect=lambda url, *a: url),
            patch.object(main.shortlinks, "esta_configurado", return_value=False),
            patch.object(main.time, "sleep"),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.db.stop()
        self.tmp.cleanup()

    def test_escolhe_cinco_conferidos_na_loja(self):
        tema, pares = main.escolher_carrossel(self.agora)
        self.assertEqual(5, len(pares))
        self.assertTrue(all(tema[2](o, {}) for o, _ in pares))
        self.consulta["shopee_1_1"]["price"] = 99.0  # subiu: fica de fora
        _, pares = main.escolher_carrossel(self.agora)
        self.assertNotIn("shopee_1_1", [o["oferta_id"] for o, _ in pares])

    def _publicar(self, **kw):
        with patch.multiple(config, CAROSSEL_ATIVO=True, FACEBOOK_PAGE_ID="123",
                            FACEBOOK_PAGE_ACCESS_TOKEN="tok", CAROSSEL_HORAS={20},
                            CAROSSEL_FACEBOOK_ATIVO=True), \
             patch.object(main.carrossel_card, "gerar", return_value=[b"\xff\xd8\xff"] * 7) as gerar, \
             patch.object(main.carrossel, "_hospedar", return_value=["https://s/1.jpg"] * 7), \
             patch.object(main.site_publisher, "publicar_achados") as pagina, \
             patch.object(main.carrossel, "postar_instagram", **kw.get("ig", {"return_value": "10"})) as ig, \
             patch.object(main.carrossel, "postar_facebook", **kw.get("fb", {"return_value": "20"})) as fb:
            saiu = main.publicar_carrossel_se_preciso(kw.get("agora", self.agora))
        return saiu, gerar, pagina, ig, fb

    def test_publica_pagina_antes_e_uma_vez_por_dia(self):
        saiu, _, pagina, ig, fb = self._publicar()
        self.assertTrue(saiu)
        lista = pagina.call_args.args[0]
        self.assertEqual(5, len(lista["itens"]))
        self.assertRegex(lista["id"], r"^\d{10}-[a-z0-9]+$")
        ig.assert_called_once()
        fb.assert_called_once()
        self.assertIn("canaltabarato.com.br/achados", ig.call_args.args[1])
        self.assertEqual(5, fb.call_args.args[1].count("👉 https://"))
        self.assertEqual(2, store.carrosseis_publicados(self.agora.timestamp() - 60, self.agora.timestamp() + 60))
        saiu, gerar, *_ = self._publicar()
        self.assertFalse(saiu)
        gerar.assert_not_called()
        # Os mesmos produtos não voltam em 14 dias.
        self.assertTrue(store.carrossel_recente(lista["itens"][0]["oferta_id"], self.agora.timestamp() - 86400))

    def test_fora_do_horario_nao_faz_nada(self):
        saiu, gerar, *_ = self._publicar(agora=self.agora.replace(hour=15))
        self.assertFalse(saiu)
        gerar.assert_not_called()

    def test_falha_no_instagram_nao_repete_quando_o_facebook_saiu(self):
        saiu, *_ = self._publicar(ig={"side_effect": RuntimeError("x")})
        self.assertTrue(saiu)
        saiu, gerar, *_ = self._publicar()
        self.assertFalse(saiu)
        gerar.assert_not_called()

    def test_linha_no_relatorio(self):
        self.assertIn("Carrosséis publicados: 2", relatorio.linha_carrossel(2))
        self.assertIsNone(relatorio.linha_carrossel(0))
