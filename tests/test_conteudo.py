import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import bluesky
import config
import conteudo
import main
import site_publisher
import store
import telegram_poster
import thread_semanal as ts

LEITURA = {"nome": "Creatina Monohidratada 300g", "preco": 49.9, "original": 89.9, "pix": True,
           "imagem": "https://http2.mlstatic.com/D_NQ_NP_1-O.webp"}


def oferta(preco=50.0, **extra):
    return {"oferta_id": "shopee_1_2", "productName": "Creatina Monohidratada 300g", "price": preco,
            "priceDiscountRate": 40, "ratingStar": 4.9, "sales": 900, "shopName": "Loja", "comissao": 5,
            "imageUrl": "https://cf.shopee.com.br/file/x", "productUrl": "https://shopee.com.br/product/1/2", **extra}


class Base(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.respostas, self.privado, self.pedidos, self.vitrine = [], [], [], oferta()
        self.reservar = True
        self.fonte = SimpleNamespace(
            NOME="Shopee", esta_configurada=lambda: True,
            consultar_produtos=lambda ids: {ids[0]: self.vitrine} if self.vitrine else {},
            gerar_link=lambda url, tracking=None, marcas=None: f"https://s.shopee.com.br/{tracking or 'padrao'}")
        for p in (patch.object(store, "_DB", Path(pasta.name) / "estado.db"),
                  patch.dict(conteudo.FONTES, {"shopee": self.fonte}),
                  patch.object(site_publisher, "ler_conteudo", side_effect=lambda: self.pedidos),
                  patch.object(site_publisher, "enviar_conteudo", side_effect=self._enviar),
                  patch.object(site_publisher, "publicar_imagem_story", return_value="https://canaltabarato.com.br/arte.jpg"),
                  patch.object(conteudo.story_card, "gerar_com_figurinha", return_value=b"x"),
                  patch.object(conteudo.feed_card, "gerar", return_value=b"x"),
                  patch.object(conteudo.shortlinks, "esta_configurado", return_value=False),
                  patch.object(conteudo.outras_lojas, "conferir", return_value=None),
                  patch.object(conteudo.monitor, "enviar_mensagem_privada", side_effect=self.privado.append),
                  patch.object(telegram_poster, "TRACKING_ID", "telegram"), patch.object(bluesky, "TRACKING_ID", "bluesky"),
                  patch("builtins.print")):
            p.start()
            self.addCleanup(p.stop)

    def _enviar(self, corpo):
        self.respostas.append(corpo)
        return {"ok": self.reservar}

    def rodar(self, filtro=lambda o: None, publicar=lambda f, o: {"Telegram": "✅ publicado"}, canais=lambda oid: {"Telegram": "Vai sair"}):
        self.respostas.clear()
        conteudo.executar(filtro, lambda o: [], canais, publicar)
        return self.respostas


class PreviaTests(Base):
    def test_previa_traz_textos_com_o_link_de_cada_rede_artes_e_canais(self):
        self.pedidos = [{"id": 7, "oferta_id": "shopee_1_2", "estado": "buscar"}]
        [resposta] = self.rodar(filtro=lambda o: "vendas")
        self.assertEqual(("previa", 7), (resposta["acao"], resposta["id"]))
        previa = resposta["previa"]
        self.assertEqual((50.0, "Shopee", {"Telegram": "Vai sair"}), (previa["preco"], previa["loja"], previa["canais"]))
        textos = {t["rede"]: t["texto"] for t in previa["textos"]}
        self.assertEqual({"Telegram", "WhatsApp", "X", "Bluesky"}, set(textos))
        self.assertEqual(len(textos), len({next(p for p in t.split() if "s.shopee.com.br" in p) for t in textos.values()}))
        for texto in textos.values():
            self.assertNotRegex(texto, r"<[a-z/]")
            self.assertIn("#ad", texto)
        self.assertEqual(["Story", "Post"], [a["nome"].split()[0] for a in previa["artes"]])
        self.assertIn("poucas vendas", previa["avisos"][0])

    def test_leitura_da_extensao_vira_oferta_de_afiliado(self):
        ml = conteudo._da_leitura("mercadolivre_MLB19713876", LEITURA)
        self.assertEqual((49.9, True, "mercadolivre_MLB19713876"), (ml["price"], ml["precoNoPix"], ml["oferta_id"]))
        foto = {**LEITURA, "imagem": "https://m.media-amazon.com/images/I/abc.jpg"}
        with patch.object(config, "AMAZON_TAG", "tag-teste-20", create=True), \
             patch.object(conteudo.amazon, "gerar_link", side_effect=lambda url, *a: url + "?tag=t"):
            amazon = conteudo._da_leitura("amazon_B0ABCDEFGH", foto)
        self.assertEqual("https://www.amazon.com.br/dp/B0ABCDEFGH?tag=t", amazon["productUrl"])
        self.assertEqual((89.9, 44), (amazon["precoOriginal"], amazon["priceDiscountRate"]))
        with self.assertRaises(ValueError):
            conteudo._da_leitura("mercadolivre_MLB19713876", {**LEITURA, "imagem": "https://site-ruim.example/x.jpg"})

    def test_texto_com_link_encurtado_nao_e_oferecido_para_copiar(self):
        longo = "https://www.mercadolivre.com.br/p/MLB19713876?" + "matt_tool=1234567890&" * 9 + "matt_word=canal"
        item = conteudo._da_leitura("mercadolivre_MLB19713876", LEITURA)
        fonte = SimpleNamespace(NOME="Mercado Livre", gerar_link=lambda *a: longo)
        textos = {t["rede"]: t for t in conteudo._textos(fonte, item, lambda o: [])}
        self.assertTrue(textos["Telegram"]["copia"] and textos["WhatsApp"]["copia"])
        self.assertFalse(textos["Bluesky"]["copia"])
        self.assertIn(longo, textos["WhatsApp"]["texto"])

    def test_produto_que_a_loja_nao_devolve_e_leitura_velha_viram_erro_explicado(self):
        self.vitrine = None
        self.pedidos = [{"id": 1, "oferta_id": "shopee_1_2", "estado": "buscar"}]
        self.assertIn("não devolveu", self.rodar()[0]["erro"])
        self.pedidos = [{"id": 2, "oferta_id": "shopee_1_2", "estado": "buscar",
                         "leitura": {**LEITURA, "lido_em": int(time.time()) - 7200}}]
        self.assertIn("velha", self.rodar()[0]["erro"])

    def test_erro_interno_nao_mostra_detalhe(self):
        self.pedidos = [{"id": 1, "oferta_id": "shopee_1_2", "estado": "buscar"}]
        with patch.object(conteudo.outras_lojas, "conferir", side_effect=RuntimeError("segredo=abc")):
            [resposta] = self.rodar()
        self.assertEqual("erro", resposta["acao"])
        self.assertNotIn("segredo", resposta["erro"])

    def test_texto_do_whatsapp_usa_as_marcas_dele(self):
        marcado = '<b>Oferta</b> de <s>R$ 80</s> &amp; mais\n<a href="https://x.y/z">Comprar</a>'
        self.assertEqual("*Oferta* de ~R$ 80~ & mais\nComprar: https://x.y/z", conteudo.para_texto(marcado, True))
        self.assertEqual("Oferta de R$ 80 & mais\nComprar: https://x.y/z", conteudo.para_texto(marcado))


class PublicacaoTests(Base):
    def setUp(self):
        super().setUp()
        self.pedidos = [{"id": 3, "oferta_id": "shopee_1_2", "estado": "publicar", "previa": {"preco": 50.0}}]
        self.publicados = []

    def _publicar(self, fonte, item):
        self.publicados.append(item["price"])
        return {"Telegram": "✅ publicado", "X": "❌ falhou"}

    def test_publica_uma_vez_e_conta_no_privado(self):
        respostas = self.rodar(publicar=self._publicar)
        self.assertEqual(["reservar", "resultado"], [r["acao"] for r in respostas])
        self.assertEqual({"Telegram": "✅ publicado", "X": "❌ falhou"}, respostas[1]["resultado"])
        self.assertEqual([50.0], self.publicados)
        self.assertIn("X: ❌ falhou", self.privado[0])

    def test_outra_rodada_ja_pegou(self):
        self.reservar = False
        self.assertEqual(["reservar"], [r["acao"] for r in self.rodar(publicar=self._publicar)])
        self.assertEqual([], self.publicados)

    def test_preco_que_mudou_nao_sai(self):
        self.vitrine = oferta(55.0)
        respostas = self.rodar(publicar=self._publicar)
        self.assertIn("Nada foi publicado", respostas[-1]["erro"])
        self.assertEqual([], self.publicados)

    def test_falha_no_meio_manda_conferir_os_canais(self):
        def quebrar(*_):
            raise RuntimeError("caiu")
        self.assertIn("Confira os canais", self.rodar(publicar=quebrar)[-1]["erro"])


class MainTests(Base):
    def test_pedido_do_painel_repete_no_dia_e_marca_como_postado(self):
        item = oferta(fonte="Shopee")

        def publicar(_fonte, o):
            o["_resultados"] = {"Telegram": "✅ publicado"}
            return 1
        with patch.object(main, "publicar", side_effect=publicar):
            self.assertEqual({"Telegram": "✅ publicado"}, main.publicar_pedido_do_painel(self.fonte, item))
        self.assertEqual(("manual", True, True), (item["_motivo"], item["_manual"], item["_buffer"]))
        self.assertGreater(store.quando_postada("shopee_1_2"), 0)
        self.assertIs(item, main._revalidar_antes_de_publicar(self.fonte, item))

    def test_pedido_do_painel_nao_espera_a_faixa_do_bluesky(self):
        with patch.object(config, "BLUESKY_HORARIOS_ATIVO", True):
            self.assertFalse(main._espera_no_bluesky(bluesky, oferta(_manual=True)))

    def test_situacao_dos_canais(self):
        canal = lambda nome: SimpleNamespace(NOME=nome, esta_configurada=lambda: True)
        a, b, c = canal("A"), canal("B"), canal("C")
        store.registrar_entrega("shopee_1_2", "B", True, 50, "Shopee")
        with patch.object(main, "CANAIS", [a, b, c]), patch.object(main, "canais_ativos", return_value=[a, b]), \
             patch.object(site_publisher, "esta_configurado", return_value=True):
            situacao = main.situacao_dos_canais("shopee_1_2")
        self.assertEqual({"A": "Vai sair", "B": "Já saiu hoje", "C": "No limite de posts agora: não sai",
                          "Site": "Vai sair"}, situacao)


class ThreadTests(Base):
    def setUp(self):
        super().setUp()
        self.thread = {**ts.THREADS[0], "aprovada": False}
        self.decisoes = {}
        for p in (patch.object(ts, "THREADS", (self.thread,)),
                  patch.object(site_publisher, "esta_configurado", return_value=True),
                  patch.object(site_publisher, "enviar_conteudo", side_effect=lambda c: self.respostas.append(c) or {"decisoes": self.decisoes})):
            p.start()
            self.addCleanup(p.stop)
        self.dia = datetime.fromisoformat(self.thread["data"]).replace(hour=20, tzinfo=main.FUSO_BRASILIA)

    def test_aprovacao_do_painel_vale_so_para_o_texto_lido(self):
        ts.sincronizar()
        self.assertIsNone(ts.da_vez(self.dia))
        self.decisoes = {self.thread["id"]: {"decisao": "aprovada", "versao": ts.versao(self.thread)}}
        ts.sincronizar()
        self.assertIs(self.thread, ts.da_vez(self.dia))
        self.assertIn("aprovada pelo painel", self.privado[0])
        ts.sincronizar()
        self.assertEqual(1, len(self.privado))
        self.thread["facebook"] += " Texto novo."
        self.assertIsNone(ts.da_vez(self.dia))

    def test_cancelar_vence_a_marca_do_codigo(self):
        self.thread["aprovada"] = True
        self.decisoes = {self.thread["id"]: {"decisao": "cancelada", "versao": ts.versao(self.thread)}}
        ts.sincronizar()
        self.assertIsNone(ts.da_vez(self.dia))
        self.assertEqual(0, ts.vagas_no_x(self.dia))

    def test_sem_confirmar_com_o_site_a_thread_espera(self):
        self.thread["aprovada"] = True
        with patch.object(site_publisher, "enviar_conteudo", side_effect=RuntimeError("fora")), \
             patch.object(ts, "da_vez", side_effect=AssertionError("não devia publicar")):
            self.assertFalse(ts.publicar_se_preciso(self.dia, None, None))

    def test_o_painel_recebe_o_texto_inteiro(self):
        ts.sincronizar()
        [enviada] = self.respostas[-1]["threads"]
        self.assertEqual(len(self.thread["posts"]) + 1, len(enviada["posts"]))
        self.assertRegex(enviada["versao"], r"^[a-f0-9]{16}$")
        self.assertIn(telegram_poster.com_ad(), enviada["posts"][-1])


if __name__ == "__main__":
    unittest.main()
