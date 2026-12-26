import io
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


# Nomes bem diferentes: o carrossel recusa produtos quase iguais.
NOMES = ("Produto de casa número 1", "Luminária articulada branca", "Tapete antiderrapante banheiro",
         "Garrafa térmica inox", "Cortina blackout quarto", "Escorredor louças dobrável",
         "Cesto organizador bambu", "Espelho redondo adnet", "Vassoura mágica retrátil")


def oferta(i, **extra):
    base = {"oferta_id": f"shopee_{i}_{i}", "productName": NOMES[(i - 1) % len(NOMES)],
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

    def test_facebook_recebe_os_mesmos_slides_em_quadrado(self):
        from io import BytesIO
        ofertas = [oferta(i, _media_30d=60.0) for i in range(1, 6)]
        foto = Image.new("RGB", (600, 600), "red")
        slides = carrossel_card.gerar("PRESENTES ATÉ R$ 100 PARA QUEM TEM POUCO TEMPO E MUITA PRESSA",
                                      ofertas, baixar=lambda url: foto, altura=carrossel_card.QUADRADO)
        self.assertEqual(7, len(slides))
        for slide in slides:
            self.assertEqual((1080, 1080), Image.open(BytesIO(slide)).size)
            self.assertLessEqual(len(slide), carrossel_card.LIMITE_BYTES)

    def test_sem_foto_ainda_monta(self):
        slides = carrossel_card.gerar("TEMA", [oferta(1)], baixar=lambda url: None)
        self.assertEqual(3, len(slides))


class RegrasDoCarrosselTest(unittest.TestCase):
    """Fase de estresse: dados no pior cenário não podem quebrar as regras."""

    PIOR = [
        oferta(1, productName="O segredo55% offTermina amanhãR$ 40,40R$4040De:R$ 89,90 " + "palavra " * 40,
               price=12345.67, priceDiscountRate=0),
        oferta(2, productName="Kit " + "Enorme " * 60, price=99999.99, _media_30d=150000.0,
               ratingStar=4.9, sales=123456, menorPrecoLojaDias=90, shopName="Loja Oficial X"),
        oferta(3, productName="Item", price=1.0, priceDiscountRate=0),
        oferta(4, productName="Presente até R$ 100 com R$ 20 de desconto", price=80.0, priceDiscountRate=20),
        oferta(5, productName="Sem foto", price=10.0),
    ]

    def test_pior_cenario_monta_sem_texto_miudo(self):
        tamanhos = []
        original = carrossel_card.design.fonte

        def registrar(tamanho, peso="regular"):
            tamanhos.append(tamanho)
            return original(tamanho, peso)

        foto = Image.new("RGB", (30, 2000), "red")    # foto estreita e alta
        with patch.object(carrossel_card.design, "fonte", side_effect=registrar):
            slides = carrossel_card.gerar("PRESENTES ATÉ R$ 100 PARA QUEM TEM POUCO TEMPO E MUITA PRESSA",
                                          self.PIOR, baixar=lambda url: None if "5" in url else foto)
        self.assertEqual(7, len(slides))
        self.assertGreaterEqual(min(t for t in tamanhos if t != carrossel_card.design.AD_TAMANHO),
                                carrossel_card.FONTE_MINIMA)
        for slide in slides:
            self.assertLessEqual(len(slide), carrossel_card.LIMITE_BYTES)

    def test_r_cifrao_nunca_fica_sozinho_no_fim_da_linha(self):
        from PIL import ImageDraw
        draw = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        f = carrossel_card.design.fonte(104, "forte")
        texto = "PRESENTES ATÉ R$ 100 E KITS ATÉ R$ 50"
        # A fonte do servidor de testes pode ser outra (mais larga): a largura
        # mínima é a da maior palavra, para nenhuma ser cortada ao meio.
        menor = int(max(draw.textlength(p, font=f) for p in texto.split())) + 1
        for largura in range(max(560, menor), max(1000, menor + 400), 37):
            linhas = carrossel_card.design.quebrar(draw, texto, f, largura)
            self.assertFalse(any(linha.endswith("R$") for linha in linhas), (largura, linhas))
            self.assertEqual("PRESENTES ATÉ R$ 100 E KITS ATÉ R$ 50", " ".join(linhas))
            linhas = carrossel_card.design.quebrar_junto(texto, f, largura, -0.045)
            self.assertFalse(any(linha.endswith("R$") for linha in linhas), (largura, linhas))
            self.assertEqual(texto, " ".join(linhas))

    def test_titulo_sem_resto_do_cartao_e_sem_nome_fica_de_fora(self):
        self.assertEqual("O segredo", carrossel_card.titulo_do_slide(
            {"productName": "O segredo55% offTermina amanhãR$ 40,40"}))
        with self.assertRaises(ValueError):
            carrossel_card.titulo_do_slide({"productName": "55% offOfertas 12.12R$ 27,41"})
        tema = next(t for t in carrossel.TEMAS if t[0] == "casa50")
        self.assertFalse(carrossel.cabe_na_lista([], oferta(9, productName="60% offTermina amanhã"), tema))

    def test_gancho_e_confianca_usam_dados_reais(self):
        ofertas = [oferta(1, price=196.0, _media_30d=289.9), oferta(2, price=43.02, priceDiscountRate=46)]
        self.assertEqual("Até 46% menor · a partir de R$ 43,02", carrossel_card.gancho_da_capa(ofertas))
        self.assertEqual("menor preço em 30 dias · nota 4,8", carrossel_card.linha_de_confianca(
            oferta(4, menorPrecoLojaDias=30, ratingStar=4.8, sales=5000)))
        self.assertEqual("", carrossel_card.linha_de_confianca(oferta(5, ratingStar=4.2, sales=10)))

    def test_legenda_do_instagram_com_no_maximo_dois_emojis(self):
        import re
        texto = carrossel.legenda("5 ACHADOS DE CASA ATÉ R$ 50", [oferta(i) for i in range(1, 6)])
        emojis = re.findall(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", texto)
        self.assertLessEqual(len(emojis), 2, emojis)


class TemasTest(unittest.TestCase):
    def test_rodizio_por_dia_e_presentes_so_no_fim_do_ano(self):
        dezembro = [t[0] for t in carrossel.temas_do_dia(date(2026, 12, 12))]
        self.assertIn("presentes", dezembro)
        self.assertEqual(len(carrossel.TEMAS), len(dezembro))
        self.assertNotIn("presentes", [t[0] for t in carrossel.temas_do_dia(date(2027, 3, 1))])
        self.assertNotEqual(carrossel.temas_do_dia(date(2026, 12, 12))[0],
                            carrossel.temas_do_dia(date(2026, 12, 13))[0])

    def test_tema_recente_vai_para_o_fim_do_mais_antigo_ao_mais_novo(self):
        dia = date(2026, 12, 21)
        normal = [t[0] for t in carrossel.temas_do_dia(dia)]
        ordem = [t[0] for t in carrossel.temas_do_dia(dia, {normal[0]: 200, normal[1]: 100})]
        self.assertEqual(normal[2:] + [normal[1], normal[0]], ordem)

    def test_titulo_do_tema_geral_alterna_e_os_demais_nao(self):
        quedas = next(t for t in carrossel.TEMAS if t[0] == "quedas")
        beleza = next(t for t in carrossel.TEMAS if t[0] == "beleza")
        hoje = carrossel.titulo_do_tema(quedas, date(2026, 12, 21))
        for dia in (22, 28, 29):
            self.assertNotEqual(hoje, carrossel.titulo_do_tema(quedas, date(2026, 12, dia)))
        self.assertEqual(beleza[1], carrossel.titulo_do_tema(beleza, date(2026, 12, 21)))

    def test_todo_tema_tem_pergunta_na_legenda(self):
        for tema in carrossel.TEMAS:
            self.assertTrue(carrossel.PERGUNTAS[tema[0]].endswith("?"), tema[0])
        texto = carrossel.legenda("TEMA", [oferta(1)], "Qual você levaria?")
        self.assertLess(texto.index("Qual você levaria?"), texto.index("Salva"))

    def test_tema_de_uma_categoria_aceita_cinco_da_mesma(self):
        beleza = next(t for t in carrossel.TEMAS if t[0] == "beleza")
        quatro = [oferta(i, categoria="beleza") for i in range(1, 5)]
        self.assertTrue(carrossel.cabe_na_lista(quatro, oferta(5, categoria="beleza"), beleza))

    def test_recusa_produtos_quase_iguais_em_qualquer_tema(self):
        a = oferta(1, categoria="esportes", productName="Creatina refil 1kg monohidratada + "
                   "Coqueteleira Fuse com Rede 700ml Preta - Dark Lab")
        b = oferta(2, categoria="esportes", productName="Kit Creatina 100% Pura Monohidratada "
                   "300g Refil + Coqueteleira Fuse 700ml - Dark Lab")
        for chave in ("quedas", "esportes"):
            tema = next(t for t in carrossel.TEMAS if t[0] == chave)
            self.assertFalse(carrossel.cabe_na_lista([a], b, tema), chave)

    def test_limite_do_mesmo_tipo(self):
        nomes = ("Perfume Azzaro masculino", "Perfume Yara Lattafa", "Perfume Boticário Lily")
        a, b, c = (oferta(i, categoria="beleza", productName=n) for i, n in enumerate(nomes, 1))
        beleza = next(t for t in carrossel.TEMAS if t[0] == "beleza")
        quedas = next(t for t in carrossel.TEMAS if t[0] == "quedas")
        self.assertTrue(carrossel.cabe_na_lista([a], b, beleza))
        self.assertFalse(carrossel.cabe_na_lista([a, b], c, beleza))
        self.assertFalse(carrossel.cabe_na_lista([a], b, quedas))
        self.assertEqual("serum", carrossel.tipo_do_produto({"productName": "Kit 2x Sérum Facial"}))

    def test_item_intimo_fica_fora_e_suplemento_nao_e_presente(self):
        presentes = next(t for t in carrossel.TEMAS if t[0] == "presentes")
        quedas = next(t for t in carrossel.TEMAS if t[0] == "quedas")
        intimo = oferta(1, productName="Sérum CLAREADOR Íntimo Javône 30ml", categoria="beleza")
        colageno = oferta(2, productName="Kit 2x Colágeno Tipo 2 Premium 120 Cápsulas", categoria="beleza")
        self.assertFalse(carrossel.cabe_na_lista([], intimo, quedas))
        self.assertFalse(carrossel.cabe_na_lista([], colageno, presentes))
        self.assertTrue(carrossel.cabe_na_lista([], colageno, quedas))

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
        self.assertTrue(texto.endswith(" #ad"))
        self.assertTrue(texto.startswith("5 achados de casa até R$ 50 👇"))


    def test_legenda_facebook_com_o_link_de_cada_achado(self):
        ofertas = [oferta(1, _media_30d=40.0), oferta(2)]
        itens = [{"link": "https://go.canaltabarato.com.br/aaa111"}, {"link": "https://go.canaltabarato.com.br/bbb222"}]
        texto = carrossel.legenda_facebook("5 ACHADOS DE CASA ATÉ R$ 50", ofertas, itens)
        self.assertIn("1. Produto de casa número 1: R$ 21,00 (-48%)\n👉 https://canaltabarato.com.br/aaa111", texto)
        self.assertIn("👉 https://canaltabarato.com.br/bbb222", texto)
        self.assertNotIn("Links no perfil", texto)
        self.assertTrue(texto.endswith(" #ad"))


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
        # O modo com carrossel no Facebook (FACEBOOK_SO_TOP5=false) segue valendo.
        so_top5 = patch.object(config, "FACEBOOK_SO_TOP5", False)
        so_top5.start()
        self.addCleanup(so_top5.stop)
        self.agora = datetime(2026, 12, 12, 20, 5, tzinfo=BRT)
        base = self.agora.timestamp() - 2 * 86400
        self.consulta = {}
        for i in range(1, 8):
            oid = f"shopee_{i}_{i}"
            store.marcar_postada(oid, 20.0 + i, 30 + i, "Shopee", agora=base, titulo=NOMES[i - 1])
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

    def test_cada_rede_recebe_o_seu_formato_e_a_foto_baixa_uma_vez(self):
        foto = Image.new("RGB", (600, 600), "red")
        with patch.multiple(config, CAROSSEL_ATIVO=True, FACEBOOK_PAGE_ID="123",
                            FACEBOOK_PAGE_ACCESS_TOKEN="tok", CAROSSEL_HORAS={20},
                            CAROSSEL_FACEBOOK_ATIVO=True), \
             patch.object(main.story_card, "_baixar_imagem", return_value=foto) as baixar, \
             patch.object(main.carrossel, "_hospedar", side_effect=lambda slides: slides), \
             patch.object(main.site_publisher, "publicar_achados"), \
             patch.object(main.carrossel, "postar_instagram", return_value="10") as ig, \
             patch.object(main.carrossel, "postar_facebook", return_value="20") as fb:
            self.assertTrue(main.publicar_carrossel_se_preciso(self.agora))
        for post, tamanho in ((ig, (1080, 1350)), (fb, (1080, 1080))):
            slides = post.call_args.args[0]
            self.assertEqual(7, len(slides))
            for slide in slides:
                self.assertEqual(tamanho, Image.open(io.BytesIO(slide)).size)
        enderecos = [c.args[0] for c in baixar.call_args_list]
        self.assertEqual(len(set(enderecos)), len(enderecos))

    def test_nao_repete_o_tema_no_dia_seguinte(self):
        primeiro, _ = main.escolher_carrossel(self.agora)
        store.registrar_carrossel(["outro"], "Instagram Carrossel", primeiro[0], "1",
                                  self.agora.timestamp() - 86400)
        segundo, _ = main.escolher_carrossel(self.agora)
        self.assertNotEqual(primeiro[0], segundo[0])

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
