import json
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import acompanha_post as ap
import conferencia
import estado_remoto
import main
import store
import telegram_poster

H = 3600
AGORA = 1798550400            # 29/12/2026, 10h20 em Brasília
LINK = "https://go.canaltabarato.com.br/abcdefgh"
ML_URL = "https://www.mercadolivre.com.br/camera/p/MLB44169981?pdp_filters=item_id%3AMLB{}"


def oferta(oid="shopee_1_2", fonte="Shopee", preco=100.0, **extra):
    return {"oferta_id": oid, "fonte": fonte, "productName": "Air Fryer Mondial 4L", "price": preco,
            "productUrl": "https://shopee.com.br/x", **extra}


class Resposta:
    def __init__(self, corpo):
        self.corpo = corpo

    def json(self):
        return self.corpo


class Base(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.loja, self.listas, self.paginas, self.edicoes = {}, [], {}, []
        self.falha = self.maximo = None
        for p in (patch.object(store, "_DB", Path(self.pasta.name) / "bot.db"),
                  patch.object(ap.config, "AVISO_POST_DIAS", 3),
                  patch.object(ap.shopee, "esta_configurada", return_value=True),
                  patch.object(ap.shopee, "consultar_produtos", side_effect=self.consultar),
                  patch.object(ap.aliexpress, "esta_configurada", return_value=False),
                  patch.object(ap.amazon, "vistas_na_rodada", side_effect=lambda: self.listas),
                  patch.object(ap.mercadolivre, "vistas_na_rodada", return_value=[]),
                  patch.object(ap.conferencia, "leituras", side_effect=lambda validade=0: self.paginas),
                  patch.object(ap.observabilidade, "evento"),
                  patch.object(telegram_poster, "editar_oferta", side_effect=self.editar)):
            p.start()
            self.addCleanup(p.stop)
        self.consultas = []

    def consultar(self, ids):
        self.consultas += ids
        if self.falha:
            raise self.falha
        return {i: oferta(i, preco=self.loja[i], priceMax=self.maximo or self.loja[i]) for i in ids if self.loja.get(i)}

    def editar(self, mensagem, texto, botoes):
        self.edicoes.append((mensagem, texto, botoes))

    def postar(self, o, mensagem=10, em=AGORA):
        self.assertTrue(ap.guardar(o, {"mensagem": mensagem, "legenda": "LEGENDA <b>original</b>",
                                       "botoes": {"inline_keyboard": [[{"text": "Ver", "url": LINK}]]}}, em))

    def topo(self):
        return self.edicoes[-1][1].split("\n\n")[0]


class ShopeeTest(Base):
    def test_subiu_edita_uma_vez_e_volta_ao_texto_original(self):
        self.postar(oferta())
        self.loja["shopee_1_2"] = 104.9          # menos de 5%: nada
        self.assertEqual(0, ap.conferir(AGORA + 5 * H))
        self.loja["shopee_1_2"] = 111.5
        self.assertEqual(0, ap.conferir(AGORA + 6 * H))   # relida há 1 h: ainda não
        self.assertEqual(1, ap.conferir(AGORA + 10 * H))
        mensagem, texto, botoes = self.edicoes[0]
        self.assertEqual("⚠️ <b>O preço subiu depois deste post:</b> R$ 111,50 (conferido em 29/12, às 20h20)"
                         "\n\nLEGENDA <b>original</b>", texto)
        self.assertEqual((10, LINK), (mensagem, botoes["inline_keyboard"][0][0]["url"]))
        self.assertEqual(0, ap.conferir(AGORA + 15 * H))  # mesmo preço: não edita de novo
        self.loja["shopee_1_2"] = 120
        self.assertEqual(1, ap.conferir(AGORA + 20 * H))
        self.assertIn("deste post:</b> R$ 120,00", self.topo())
        self.loja["shopee_1_2"], self.maximo = 130, 160      # tamanhos com preços diferentes
        self.assertEqual(1, ap.conferir(AGORA + 24 * H))
        self.assertIn("deste post:</b> a partir de R$ 130,00 (conferido", self.topo())
        self.loja["shopee_1_2"] = 99
        self.assertEqual(1, ap.conferir(AGORA + 28 * H))
        self.assertEqual("LEGENDA <b>original</b>", self.edicoes[-1][1])

    def test_mais_que_o_dobro_ou_sumiu_so_com_duas_leituras(self):
        self.postar(oferta())
        self.postar(oferta("shopee_1_3"), 11)
        self.loja.update({"shopee_1_2": 205, "shopee_1_3": 100})
        self.assertEqual(0, ap.conferir(AGORA + 5 * H))
        self.assertEqual(0, ap.conferir(AGORA + 5 * H + 600))
        self.assertEqual(1, ap.conferir(AGORA + 6 * H))
        self.assertIn("R$ 205,00", self.topo())
        self.loja["shopee_1_3"] = None
        self.assertEqual(0, ap.conferir(AGORA + 11 * H))
        self.assertEqual(1, ap.conferir(AGORA + 12 * H))
        self.assertEqual(11, self.edicoes[-1][0])
        self.assertRegex(self.topo(), "^⛔ <b>Parece ter acabado:</b> não achamos mais este produto na Shopee "
                                      r"\(conferido em 29/12, às 22h20\)$")

    def test_api_fora_do_ar_nao_vira_produto_esgotado(self):
        for i in range(4):
            self.postar(oferta(f"shopee_1_{i}"), 10 + i)
        for horas in (5, 6, 10, 15):             # API responde vazio para todos
            self.assertEqual(0, ap.conferir(AGORA + horas * H))
        self.falha, self.consultas = RuntimeError("System Error"), []
        self.assertEqual(0, ap.conferir(AGORA + 20 * H))
        self.assertEqual(3, len(self.consultas))  # três falhas seguidas encerram
        self.assertEqual([], self.edicoes)
        self.assertEqual({""}, {p["suspeita"] for p in store.posts_telegram_desde(0)})

    def test_um_so_que_sumiu_consulta_outro_post_para_tirar_a_duvida(self):
        self.postar(oferta("shopee_1_1"), 10)
        self.postar(oferta("shopee_1_2"), 11, AGORA + 3 * H)   # ainda não venceu
        self.loja["shopee_1_2"] = 100
        ap.conferir(AGORA + 5 * H)
        self.assertEqual(["shopee_1_1", "shopee_1_2"], self.consultas)
        ap.conferir(AGORA + 6 * H)
        self.assertIn("Parece ter acabado", self.topo())

    def test_limite_por_rodada_e_so_por_tres_dias(self):
        for i in range(12):
            self.postar(oferta(f"shopee_1_{i}"), 100 + i, AGORA + i)
            self.loja[f"shopee_1_{i}"] = 200
        ap.conferir(AGORA + 5 * H)
        self.assertEqual(8, len(self.consultas))
        ap.conferir(AGORA + 5 * H + 60)
        self.assertEqual(12, len(set(self.consultas)))
        self.consultas.clear()
        self.assertEqual(0, ap.conferir(AGORA + 73 * H))
        self.assertEqual([], self.consultas)
        with patch.object(ap.config, "AVISO_POST_DIAS", 0):
            self.assertFalse(ap.guardar(oferta(), {"mensagem": 1, "legenda": "x", "botoes": {}}))
            self.assertEqual(0, ap.conferir(AGORA + 5 * H))


class ListasTest(Base):
    def lista(self, preco, em, oid="amazon_B000000001", **extra):
        self.listas = [oferta(oid, "Amazon", preco, _lidaEm=em, **extra)]

    def pagina(self, em, preco=None, disponivel=True, oid="amazon_B000000001"):
        self.paginas = {oid: {"preco": preco, "disponivel": disponivel, "lido_em": em}}

    def test_amazon_usa_a_lista_so_se_for_mais_nova_que_o_post(self):
        self.postar(oferta("amazon_B000000001", "Amazon"))
        self.lista(150, AGORA - 60)
        self.assertEqual(0, ap.conferir(AGORA + H))
        self.lista(150, AGORA + H)
        self.assertEqual(1, ap.conferir(AGORA + 3 * H))
        self.assertIn("conferido em 29/12, às 11h20", self.topo())   # a hora da leitura

    def test_preco_so_para_membros_prime_nao_se_mistura(self):
        self.postar(oferta("amazon_B000000001", "Amazon", exclusivoPrime=True))
        self.lista(150, AGORA + H)
        self.assertEqual(0, ap.conferir(AGORA + 2 * H))
        self.lista(150, AGORA + 3 * H, exclusivoPrime=True)
        self.assertEqual(1, ap.conferir(AGORA + 4 * H))

    def test_pagina_sem_estoque_precisa_de_duas_leituras(self):
        self.postar(oferta("amazon_B000000001", "Amazon"))
        self.pagina(AGORA + H, disponivel=False)
        self.assertEqual(0, ap.conferir(AGORA + H + 60))
        self.assertEqual(0, ap.conferir(AGORA + H + 120))            # a mesma leitura não confirma
        self.pagina(AGORA + 2 * H, disponivel=False)
        self.assertEqual(1, ap.conferir(AGORA + 2 * H + 60))
        self.assertEqual("⛔ <b>Acabou na Amazon</b> (conferido em 29/12, às 12h20)", self.topo())

    def test_mercado_livre_so_compara_o_mesmo_anuncio(self):
        oid = "mercadolivre_MLB44169981"
        self.postar(oferta(oid, "Mercado Livre", 115.99, precoNoPix=True, productUrl=ML_URL.format(111)))
        self.pagina(AGORA + H, 180.0, oid=oid)                       # a página pode ser de outro vendedor
        outro = oferta(oid, "Mercado Livre", 180.0, precoNoPix=True, productUrl=ML_URL.format(222),
                       _vistoEm=AGORA + H)
        for lida in (outro, {**outro, "productUrl": ML_URL.format(111), "precoNoPix": False}):
            self.listas = [lida]
            self.assertEqual(0, ap.conferir(AGORA + 2 * H))
        self.listas = [{**outro, "productUrl": ML_URL.format(111)}]
        self.assertEqual(1, ap.conferir(AGORA + 2 * H))
        self.assertIn("R$ 180,00 no Pix (conferido", self.topo())

    def test_paginas_para_abrir_poucas_por_vez_e_suspeitas_primeiro(self):
        for i in range(5):
            self.postar(oferta(f"amazon_B00000000{i}", "Amazon"), 20 + i, AGORA + i)
        self.postar(oferta("amazon_B000000009", "Amazon", exclusivoPrime=True), 40)
        self.postar(oferta("mercadolivre_MLB1234567", "Mercado Livre", productUrl="https://produto.mercadolivre.com.br/MLB-1"), 41)
        self.postar(oferta(), 42)
        self.assertEqual([], ap.paginas_para_abrir(AGORA + H))
        self.assertEqual([f"amazon_B00000000{i}" for i in range(3)], ap.paginas_para_abrir(AGORA + 5 * H))
        store.atualizar_post_telegram(21, suspeita="acabou", suspeita_em=AGORA + 5 * H)
        self.assertEqual(["amazon_B000000001", "amazon_B000000003", "amazon_B000000004"],
                         ap.paginas_para_abrir(AGORA + 6 * H))


class EdicaoTest(Base):
    def test_post_apagado_sai_da_conferencia_e_recusa_tenta_ate_tres(self):
        self.postar(oferta())
        self.loja["shopee_1_2"] = 150
        with patch.object(telegram_poster, "editar_oferta", side_effect=telegram_poster.PostNaoExiste("x")) as editar:
            for horas in (5, 10):
                self.assertEqual(0, ap.conferir(AGORA + horas * H))
            self.assertEqual(1, editar.call_count)
        self.postar(oferta(), 11)
        with patch.object(telegram_poster, "editar_oferta", side_effect=RuntimeError("recusou")) as editar:
            for minutos in range(5):
                ap.conferir(AGORA + 5 * H + minutos * 60)
            self.assertEqual(3, editar.call_count)


class TelegramTest(unittest.TestCase):
    def enviar(self, respostas, acao):
        with patch.object(telegram_poster.config, "TELEGRAM_BOT_TOKEN", "123456:ABC-def"), \
             patch.object(telegram_poster.config, "TELEGRAM_CHANNEL", "@canal"), \
             patch.object(telegram_poster.requests, "post", side_effect=[Resposta(r) for r in respostas]) as post:
            return acao(), post

    def test_postar_devolve_o_que_foi_ao_ar(self):
        for respostas in ([{"ok": True, "result": {"message_id": 77}}],
                          [{"ok": False}, {"ok": True, "result": {"message_id": 77}}]):
            enviado, post = self.enviar(respostas, lambda: telegram_poster.postar(oferta(imageUrl="https://i.test/x.jpg"), LINK))
            dados = post.call_args.kwargs["json"]
            self.assertEqual({"mensagem": 77, "legenda": dados.get("caption") or dados["text"],
                              "botoes": dados["reply_markup"]}, enviado)

    def test_editar_foto_texto_apagado_e_recusado(self):
        editar = lambda: telegram_poster.editar_oferta(77, "novo", {"inline_keyboard": []})
        _, post = self.enviar([{"ok": True}], editar)
        self.assertIn("editMessageCaption", post.call_args.args[0])
        _, post = self.enviar([{"ok": False, "description": "Bad Request: there is no caption in the message to edit"},
                               {"ok": True}], editar)
        self.assertIn("editMessageText", post.call_args.args[0])
        self.assertEqual("novo", post.call_args.kwargs["json"]["text"])
        self.enviar([{"ok": False, "description": "Bad Request: message is not modified"}], editar)
        with self.assertRaises(telegram_poster.PostNaoExiste):
            self.enviar([{"ok": False, "description": "Bad Request: message to edit not found"}], editar)
        with self.assertRaisesRegex(RuntimeError, "recusou editar"):
            self.enviar([{"ok": False, "description": "Bad Request: can't parse entities"}], editar)


class RodadaTest(unittest.TestCase):
    def test_falha_no_acompanhamento_nao_derruba_nada(self):
        with patch.object(ap, "guardar", side_effect=sqlite3.OperationalError("disco")), \
             patch.object(ap, "conferir", side_effect=RuntimeError("x")), \
             patch.object(ap, "paginas_para_abrir", side_effect=RuntimeError("x")):
            main._acompanhar_post(oferta(), {"mensagem": 1})
            self.assertEqual(0, main.conferir_posts_do_telegram())
            self.assertEqual([], main._paginas_dos_posts())

    def test_do_post_ao_aviso(self):
        fonte = Mock(NOME="Shopee", VALIDA_ANTES_PUBLICAR=False)
        fonte.gerar_link.return_value = "https://s.shopee.com.br/abc"
        respostas = [Resposta({"ok": True, "result": {"message_id": 77}}), Resposta({"ok": True})]
        with tempfile.TemporaryDirectory() as pasta, \
             patch.object(store, "_DB", Path(pasta) / "bot.db"), \
             patch.object(main, "canais_ativos", return_value=[telegram_poster]), \
             patch.object(main, "_fora_do_telegram", return_value=""), \
             patch.object(main, "_mandar_story_pronto"), \
             patch.object(main.monitor, "avisar_falha_total_publicacao"), \
             patch.object(main.shortlinks, "esta_configurado", return_value=False), \
             patch.object(main.site_publisher, "esta_configurado", return_value=False), \
             patch.object(main.idempotencia, "reservar_oferta", return_value=True), \
             patch.object(ap.config, "AVISO_POST_DIAS", 3), \
             patch.object(ap.shopee, "esta_configurada", return_value=True), \
             patch.object(ap.shopee, "consultar_produtos", side_effect=lambda ids: {i: oferta(i, preco=130) for i in ids}), \
             patch.object(ap.conferencia, "leituras", return_value={}), \
             patch.object(telegram_poster.requests, "post", side_effect=respostas) as post:
            self.assertEqual(1, main.publicar(fonte, oferta(imageUrl="https://i.test/x.jpg")))
            self.assertEqual(0, main.conferir_posts_do_telegram())       # acabou de sair
            with patch.object(ap.time, "time", return_value=time.time() + 5 * H):
                self.assertEqual(1, main.conferir_posts_do_telegram())
        postado, editado = (c.kwargs["json"] for c in post.call_args_list)
        self.assertEqual(77, editado["message_id"])
        self.assertTrue(editado["caption"].startswith("⚠️ <b>O preço subiu depois deste post:</b> R$ 130,00 (conf"))
        self.assertTrue(editado["caption"].endswith("\n\n" + postado["caption"]))
        self.assertEqual(postado["reply_markup"], editado["reply_markup"])

    def test_resposta_estranha_do_canal_nao_guarda(self):
        for enviado in (None, Mock(), {}, {"mensagem": None, "legenda": "x", "botoes": {}}):
            self.assertFalse(ap.guardar(oferta(), enviado))

    def test_pedido_a_extensao_leva_os_posts_depois_das_ofertas(self):
        pedidos = []
        with patch.object(conferencia.config, "CONFERENCIA_ATIVA", True), \
             patch.object(conferencia.site_publisher, "esta_configurado", return_value=True), \
             patch.object(conferencia.site_publisher, "pedir_conferencia", side_effect=pedidos.append):
            fila = [oferta("amazon_B000000001", "Amazon")]
            conferencia.pedir(fila, lambda *_: True, ["amazon_B000000002", "amazon_B000000001"])
            conferencia.pedir([], lambda *_: True, ["amazon_B000000002"])
        self.assertEqual([["amazon_B000000001", "amazon_B000000002"], ["amazon_B000000002"]], pedidos)

    def test_estado_apaga_posts_antigos(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "bot.db"
            with patch.object(store, "_DB", caminho):
                for mensagem, dias in ((1, 11), (2, 2)):
                    store.guardar_post_telegram({"mensagem_id": mensagem, "oferta_id": "a", "fonte": "Shopee", "preco": 1,
                                                 "condicao": "", "anuncio": "", "pagina": 0, "legenda": "x",
                                                 "botoes": json.dumps({}), "publicado_em": int(time.time()) - dias * 86400})
                estado_remoto._compactar_estado(caminho)
                self.assertEqual([2], [p["mensagem_id"] for p in store.posts_telegram_desde(0)])
                with self.assertRaises(ValueError):
                    store.atualizar_post_telegram(2, legenda="x")


if __name__ == "__main__":
    unittest.main()
