import datetime
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageChops

import bluesky
import buffer_x
import design
import feed_card
import grafico_preco
import store
import story_card
import telegram_poster

AGORA = 1798550400            # 29/12/2026
HOJE = datetime.date(2026, 12, 29)
LINK = "https://go.canaltabarato.com.br/abcdefgh"
OID = "shopee_1_2"


class Resposta:
    status_code = 200
    text = ""

    def __init__(self, corpo):
        self.corpo = corpo

    def json(self):
        return self.corpo

    def raise_for_status(self):
        pass


class Base(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.textos, escrever = [], design.escrever_junto

        def anotar(draw, x, base, texto, fonte_, *resto):
            fim = escrever(draw, x, base, texto, fonte_, *resto)
            self.textos.append((texto, x, base, fim, fonte_.size))
            return fim
        for p in (patch.object(store, "_DB", Path(pasta.name) / "bot.db"),
                  patch.object(store.time, "time", return_value=AGORA),
                  patch.object(grafico_preco.config, "GRAFICO_PRECO_ATIVO", True),
                  patch.object(story_card, "_baixar_imagem", return_value=Image.new("RGB", (800, 800), "#336699")),
                  patch.object(design, "escrever_junto", side_effect=anotar),
                  patch.object(feed_card.observabilidade, "evento")):
            p.start()
            self.addCleanup(p.stop)

    def oferta(self, precos, preco=29.99, **extra):
        """`precos`: um por dia, terminando ontem."""
        for i, valor in enumerate(reversed(precos), 1):
            store.registrar_precos_produtos([{"fonte": "Shopee", "oferta_id": OID, "price": valor}],
                                            AGORA - i * 86400)
        return {"oferta_id": OID, "fonte": "Shopee", "productName": "Jogo De Taças De Vidro 330 ml",
                "price": preco, "imageUrl": "https://cf.shopee.com.br/x.jpg", "sales": 5000, "ratingStar": 4.9,
                "_historico_preco": store.historico_preco("Shopee", OID), **extra}

    def escritos(self):
        return [t[0] for t in self.textos]


class RegraTest(Base):
    def test_queda_comprovada_tem_grafico(self):
        dados = grafico_preco.dados(self.oferta([34.99] + [36.99] * 20 + [29.99] * 2))
        self.assertEqual((23, 36.99, 29.99, HOJE), (len(dados["dias"]), dados["normal"], dados["preco"], dados["hoje"]))
        self.assertEqual((HOJE - datetime.timedelta(23), 34.99), dados["dias"][0])

    def test_produto_que_ja_custou_isso_por_semanas_fica_sem(self):
        # A bermuda de 28/12: "27% menor", mas R$ 39 em outubro e novembro.
        self.assertIsNone(grafico_preco.dados(self.oferta([39] * 16 + [52] * 4 + [56.9] * 19, 38)))

    def test_queda_pequena_poucos_dias_ou_sem_historico(self):
        self.assertIsNone(grafico_preco.dados(self.oferta([31] * 20)))
        self.assertIsNone(grafico_preco.dados({**self.oferta([]), "_historico_preco": None}))

    def test_seis_dias_nao_bastam_e_sete_sim(self):
        self.assertIsNone(grafico_preco.dados(self.oferta([36.99] * 6)))
        self.assertTrue(grafico_preco.dados(self.oferta([36.99] * 7)))

    def test_preco_com_condicao_diferente_nao_se_compara(self):
        o = self.oferta([36.99] * 20)
        for extra in ({"exclusivoPrime": True}, {"precoComCupom": True}, {"cupom": "CASA10"}, {"oferta_id": ""}):
            with self.subTest(extra=extra):
                self.assertIsNone(grafico_preco.dados({**o, **extra}))
        self.assertTrue(grafico_preco.dados({**o, "precoNoPix": True, "cupom": " "}))
        with patch.object(grafico_preco.config, "GRAFICO_PRECO_ATIVO", False):
            self.assertIsNone(grafico_preco.dados(o))

    def test_serie_junta_bot_e_site_sem_o_dia_de_hoje(self):
        store.guardar_historicos_site([OID], {OID: "2026-12-20=40;2026-12-28=31;2026-12-29=10"}, AGORA)
        self.oferta([36.99, 36.99])
        self.assertEqual([(datetime.date(2026, 12, 20), 40.0), (datetime.date(2026, 12, 27), 36.99),
                          (datetime.date(2026, 12, 28), 31.0)], store.serie_precos("Shopee", OID, AGORA))
        self.assertEqual({"dias_observados": 3, "minimo_anterior": 31.0, "mediana": 36.99, "desde_dias": 9},
                         store.historico_preco("Shopee", OID, AGORA))


class DesenhoTest(Base):
    def test_arte_usa_o_mesmo_preco_normal_no_texto_e_na_linha(self):
        # A média de 30 dias daria outro número ao lado da linha "normal".
        arte = feed_card.gerar(self.oferta([36.99] * 23, _media_30d=45.0))
        self.assertEqual((1080, 1350), Image.open(io.BytesIO(arte)).size)
        textos = self.escritos()
        for texto in ("preço normal: ", "R$ 36,99", "   19% menor", "normal", "hoje", "Desde 6 de dez"):
            self.assertIn(texto, textos)
        self.assertFalse([t for t in textos if "vendidos" in t.lower() or "média" in t or "45,00" in t])

    def test_sem_grafico_a_arte_continua_igual(self):
        o = self.oferta([30] * 23)
        antes = feed_card.tela(o, story_card._baixar_imagem(""), feed_card._fatos(o, feed_card.UTIL))
        com = Image.open(io.BytesIO(feed_card.gerar(o))).convert("RGB")
        self.assertIsNone(ImageChops.difference(antes, com).point(lambda v: 255 if v > 90 else 0).getbbox())
        self.assertIn("Mais de 5 mil vendidos · nota 4,9", self.escritos())
        self.assertNotIn("hoje", self.escritos())

    def test_piores_casos_cabem_sem_encostar(self):
        casos = {"pico": [36.99] * 20 + [400.0] + [36.99] * 5, "queda pequena": [31.6] * 20,
                 "sete dias": [36.99] * 7, "sobe e desce": [36.99, 45.0] * 40}
        for nome, precos in casos.items():
            with self.subTest(caso=nome):
                self.setUp()
                o = self.oferta(precos, productName="Kit Jogo " + "Enorme Demais " * 12)
                feed_card.gerar(o)
                topo = feed_card.ALTURA - 130 - grafico_preco.ALTURA
                nomes = {t[0]: t for t in self.textos}
                normal, hoje = nomes["normal"], nomes["hoje"]
                self.assertGreaterEqual(hoje[2] - normal[2], 40)
                for texto, x, base, fim, tamanho in self.textos:
                    self.assertGreaterEqual(x, 0)
                    self.assertLessEqual(fim, feed_card.LARGURA - 40, texto)
                    self.assertGreaterEqual(tamanho, 20)
                self.assertGreaterEqual(normal[2] - 25, topo - 10)
                self.assertLessEqual(hoje[2], feed_card.ALTURA - 130)

    def test_quadrada_do_carrossel_e_sem_grafico_nao_mudam(self):
        o = self.oferta([36.99] * 23)
        feed_card.tela(o, None, altura=feed_card.QUADRADO)
        self.assertNotIn("hoje", self.escritos())


class RedesTest(Base):
    def setUp(self):
        super().setUp()
        for p in (patch.object(telegram_poster.config, "TELEGRAM_BOT_TOKEN", "123456:ABC-def"),
                  patch.object(telegram_poster.config, "TELEGRAM_CHANNEL", "@canal"),
                  patch.object(bluesky, "_sessao", return_value={"accessJwt": "jwt", "did": "did:x"})):
            p.start()
            self.addCleanup(p.stop)

    def telegram(self, oferta, *respostas):
        with patch.object(telegram_poster.requests, "post", side_effect=[Resposta(r) for r in respostas]) as post:
            return telegram_poster.postar(oferta, LINK), post.call_args_list

    def test_telegram_manda_a_arte_como_arquivo(self):
        ok = {"ok": True, "result": {"message_id": 77}}
        enviado, (chamada,) = self.telegram(self.oferta([36.99] * 23), ok)
        campos = chamada.kwargs["data"]
        self.assertTrue(chamada.args[0].endswith("/sendPhoto"))
        self.assertEqual((1080, 1350), Image.open(io.BytesIO(chamada.kwargs["files"]["photo"][1])).size)
        self.assertNotIn("photo", campos)
        self.assertEqual("HTML", campos["parse_mode"])
        self.assertEqual({"mensagem": 77, "legenda": campos["caption"],
                          "botoes": json.loads(campos["reply_markup"])}, enviado)

    def test_telegram_recusou_a_arte_vai_a_foto_da_loja(self):
        ok = {"ok": True, "result": {"message_id": 78}}
        enviado, chamadas = self.telegram(self.oferta([36.99] * 23), {"ok": False}, ok)
        self.assertEqual("https://cf.shopee.com.br/x.jpg", chamadas[1].kwargs["json"]["photo"])
        self.assertEqual((2, 78), (len(chamadas), enviado["mensagem"]))
        # Recusou as duas: texto, como antes.
        _, chamadas = self.telegram(self.oferta([36.99] * 23), {"ok": False}, {"ok": False}, ok)
        self.assertTrue(chamadas[2].args[0].endswith("/sendMessage"))

    def test_telegram_sem_grafico_continua_com_a_foto_da_loja(self):
        ok = {"ok": True, "result": {"message_id": 79}}
        com = self.oferta([36.99] * 23)
        for caso in ("sem queda", "sem foto", "banco"):
            with self.subTest(caso=caso):
                falha = {"sem queda": patch.object(grafico_preco, "MAIORIA", 1.1),
                         "sem foto": patch.object(story_card, "_baixar_imagem", return_value=None),
                         "banco": patch.object(store, "serie_precos", side_effect=RuntimeError("disco"))}[caso]
                with falha:
                    _, (chamada,) = self.telegram(com, ok)
                self.assertEqual("https://cf.shopee.com.br/x.jpg", chamada.kwargs["json"]["photo"])

    def bluesky(self, oferta, blob=True):
        def post(url, **k):
            if url.endswith("uploadBlob"):
                return Resposta({"blob": {"ref": "x"}} if blob else {})
            return Resposta({})
        with patch.object(bluesky.requests, "post", side_effect=post) as chamadas, \
             patch.object(bluesky, "_upload_imagem", return_value={"image": "loja"}) as loja:
            bluesky.postar(oferta, LINK)
        return chamadas.call_args_list, loja, chamadas.call_args.kwargs["json"]["record"]["embed"]["images"][0]

    def test_bluesky_manda_a_arte_com_descricao(self):
        chamadas, loja, imagem = self.bluesky(self.oferta([36.99] * 23))
        self.assertEqual((1080, 1350), Image.open(io.BytesIO(chamadas[0].kwargs["data"])).size)
        self.assertEqual("image/jpeg", chamadas[0].kwargs["headers"]["Content-Type"])
        self.assertEqual({"width": 1080, "height": 1350}, imagem["aspectRatio"])
        self.assertEqual("Jogo De Taças De Vidro 330 ml. Gráfico do preço dia a dia: hoje, R$ 29,99, "
                         "abaixo do normal.", imagem["alt"])
        loja.assert_not_called()

    def test_bluesky_volta_para_a_foto_da_loja(self):
        for oferta, blob in ((self.oferta([36.99] * 23), False), (self.oferta([30] * 23), True)):
            _, loja, imagem = self.bluesky(oferta, blob)
            loja.assert_called_once()
            self.assertEqual({"alt": "Jogo De Taças De Vidro 330 ml", "image": "loja"}, imagem)

    def test_x_ganha_o_grafico_na_arte_que_ja_usa(self):
        o = self.oferta([36.99] * 23)
        with patch.object(buffer_x, "esta_configurada", return_value=True), \
             patch.object(buffer_x.buffer_api, "publicar_no_canal") as publicar, \
             patch.object(buffer_x.buffer_api, "publicar_confirmado", side_effect=lambda i, n, criar, api_key: criar()):
            buffer_x.postar(o, LINK)
        self.assertEqual((1080, 1350), Image.open(io.BytesIO(publicar.call_args.args[1])).size)
        self.assertIn("hoje", self.escritos())


if __name__ == "__main__":
    unittest.main()
