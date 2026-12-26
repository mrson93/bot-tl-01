import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo

from PIL import Image

import bluesky
import buffer_x
import config
import store
import thread_semanal as ts

BRT = ZoneInfo("America/Sao_Paulo")
LINK = "https://go.canaltabarato.com.br/abcdefg"


def oferta(n, titulo, preco, loja="Loja"):
    return {"oferta_id": f"shopee_{n}_{n}", "productName": titulo, "price": preco, "shopName": f"{loja} {n}",
            "productUrl": f"https://shopee.com.br/p{n}", "imageUrl": f"https://cf.shopee.com.br/{n}.jpg",
            "fonte": "Shopee", "priceDiscountRate": 20}


class DoseTest(unittest.TestCase):
    def dose(self, titulo, preco=30.0):
        valor = ts.dose_creatina({"productName": titulo, "price": preco})
        return None if valor is None else round(valor, 2)

    def test_conta_por_dose_de_3_gramas(self):
        self.assertEqual(0.40, self.dose("Creatina Monohidratada Pura 300g Dark Lab", 39.90))
        self.assertEqual(0.10, self.dose("Creatina Monohidratada 1kg", 33.33))
        self.assertEqual(0.36, self.dose("Creatina Growth Monohidratada em pó Sem sabor x 500g", 59.90))
        self.assertEqual(0.30, self.dose("Creatina 300 g, 3g de Creatina por Dose"))

    def test_titulo_que_engana_a_conta_fica_fora(self):
        for titulo in ("Creatina 300g Sabor Melancia", "Kit Creatina 300g + Coqueteleira", "Creatina 60 Cápsulas 150g",
                       "Whey 900g com Creatina 300g", "Creatina 300g / 150g", "Creatina + Beta Alanina 300g",
                       "Creatina 2x 300g", "Nutrify Creatine 3g por Dose", "Colágeno 300g"):
            self.assertIsNone(self.dose(titulo), titulo)


class TextoTest(unittest.TestCase):
    def test_todos_os_posts_cabem_nas_duas_redes(self):
        for thread in ts.THREADS:
            itens = [(oferta(i, "Creatina Monohidratada Micronizada Pura Importada Laboratório Grande 300g", 1139.9),
                      "R$ 11,40 por dose", LINK + str(i)) for i in (1, 2)]
            for texto in (*thread["posts"], ts.ultimo_post(thread, itens, 280, buffer_x._comprimento_x)):
                self.assertLessEqual(buffer_x._comprimento_x(texto), 280, texto)
                self.assertLessEqual(len(texto), 300, texto)
            ultimo = ts.ultimo_post(thread, itens, 280, buffer_x._comprimento_x)
            self.assertEqual(2, ultimo.count("👉 https://"))
            self.assertTrue(ultimo.endswith("#ad"))
            self.assertNotIn("#ad", "".join(thread["posts"]))

    def test_sem_produto_nao_ha_link_nem_ad(self):
        self.assertEqual(ts.THREADS[0]["fecho"], ts.ultimo_post(ts.THREADS[0], [], 280))

    def test_datas_validas_e_sem_repetir(self):
        ids = [t["id"] for t in ts.THREADS]
        self.assertEqual(len(ids), len(set(ids)))
        for t in ts.THREADS:
            datetime.fromisoformat(t["data"])
            self.assertIn(t["produtos"], ts.PRODUTOS)


class FluxoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.agora = datetime(2026, 12, 30, 20, 5, tzinfo=BRT)
        self.thread = {**ts.THREADS[0], "data": "2026-12-30", "aprovada": True}
        self.fonte = SimpleNamespace(NOME="Shopee", gerar_link=lambda url, tracking, marcas: f"{url}?t={tracking}")
        self.privado, self.album, self.registros = [], [], []
        self.vitrine = [oferta(1, "Creatina Pura 300g", 39.9), oferta(2, "Creatina Pura 300g", 60.0),
                        oferta(3, "Creatina Pura 500g", 50.0), oferta(4, "Creatina 300g sabor uva", 10.0)]
        for p in (patch.object(store, "_DB", Path(self.tmp.name) / "estado.db"),
                  patch.object(ts, "THREADS", (self.thread,)),
                  patch.multiple(config, TELEGRAM_ADMIN_ID="1", TELEGRAM_BOT_TOKEN="t", FACEBOOK_ATIVO=True,
                                 FACEBOOK_PAGE_ID="1", FACEBOOK_PAGE_ACCESS_TOKEN="t",
                                 BLUESKY_HANDLE="x", BLUESKY_APP_PASSWORD="y"),
                  patch.object(store, "candidatas_reel", side_effect=lambda *a, **k: list(self.vitrine)),
                  patch.object(ts.shortlinks, "esta_configurado", return_value=True),
                  patch.object(ts.shortlinks, "criar", side_effect=lambda link, oid, canal, fonte:
                               f"https://go.canaltabarato.com.br/{canal[:2].lower()}{oid[-1]}"),
                  patch.object(ts.carrossel_card.card, "_baixar_imagem", return_value=Image.new("RGB", (300, 300), "white")),
                  patch.object(ts.carrossel, "_hospedar", side_effect=lambda s: [f"https://canaltabarato.com.br/i{i}.jpg" for i in range(len(s))]),
                  patch.object(ts.monitor, "enviar_mensagem_privada", side_effect=lambda t: self.privado.append(t)),
                  patch.object(ts.monitor, "enviar_foto_privada", side_effect=lambda u, l: self.privado.append((u, l))),
                  patch.object(ts.carrossel, "postar_facebook", side_effect=lambda u, t: self.album.append((u, t))),
                  patch.object(bluesky, "_sessao", return_value={"accessJwt": "j", "did": "d"}),
                  patch.object(bluesky, "_pds", return_value="https://bsky.social"),
                  patch.object(bluesky, "_upload_imagem", return_value={"image": "blob"}),
                  patch.object(bluesky.requests, "post", side_effect=self._criar),
                  patch.object(ts.observabilidade, "evento"), patch("builtins.print")):
            p.start()
            self.addCleanup(p.stop)
        self.falhar_no = None

    def _criar(self, _url, json=None, **_):
        if self.falhar_no == len(self.registros):
            self.falhar_no = None
            return SimpleNamespace(status_code=502, text="fora")
        self.registros.append(json["record"])
        n = len(self.registros)
        return SimpleNamespace(status_code=200, text="", json=lambda: {"uri": f"at://{n}", "cid": f"c{n}"})

    def _rodar(self, agora=None):
        return ts.publicar_se_preciso(agora or self.agora, lambda o: (o, self.fonte), lambda o: [])

    def test_sem_aprovacao_nada_sai(self):
        self.thread["aprovada"] = False
        self.assertFalse(self._rodar())
        self.assertEqual(([], [], []), (self.privado, self.album, self.registros))
        self.assertEqual(0, ts.vagas_no_x(self.agora))

    def test_so_no_dia_e_na_hora_marcados(self):
        for quando in (self.agora.replace(hour=19), self.agora.replace(day=29), datetime(2027, 1, 2, 20, tzinfo=BRT)):
            self.assertFalse(self._rodar(quando))
        self.assertEqual([], self.registros)

    def test_publica_uma_vez_e_entrega_a_do_x_no_privado(self):
        self.assertTrue(self._rodar())
        textos = [m for m in self.privado if isinstance(m, str)]
        self.assertEqual(7, len(textos))                       # aviso e 6 posts
        self.assertEqual(list(self.thread["posts"]), textos[1:6])
        self.assertIn("https://go.canaltabarato.com.br/x3", textos[6])
        self.assertEqual(["🖼 Imagem do post 1", "🖼 Imagem do post 6", "🖼 Imagem do post 6"],
                         [m[1] for m in self.privado if not isinstance(m, str)])
        urls, texto = self.album[0]
        self.assertEqual(3, len(urls))
        self.assertIn("https://canaltabarato.com.br/fa3", texto)
        self.assertTrue(texto.endswith("#ad"))
        self.assertFalse(self._rodar())
        self.assertEqual((6, 1), (len(self.registros), len(self.album)))

    def test_bluesky_encadeia_com_links_e_imagens(self):
        self._rodar()
        self.assertNotIn("reply", self.registros[0])
        self.assertEqual(1, len(self.registros[0]["embed"]["images"]))
        self.assertEqual({"root": {"uri": "at://1", "cid": "c1"}, "parent": {"uri": "at://5", "cid": "c5"}},
                         self.registros[5]["reply"])
        self.assertEqual(2, len(self.registros[5]["embed"]["images"]))
        texto = self.registros[5]["text"].encode("utf-8")
        for faceta in self.registros[5]["facets"]:
            trecho = texto[faceta["index"]["byteStart"]:faceta["index"]["byteEnd"]].decode("utf-8")
            self.assertEqual(faceta["features"][0]["uri"], trecho)

    def test_escolhe_o_menor_preco_por_dose_e_nao_repete_loja(self):
        self.vitrine.append({**oferta(5, "Creatina Pura 300g", 31.0), "shopName": "Loja 3"})
        escolhidas = ts.escolher_produtos(self.thread, self.agora, lambda o: (o, self.fonte))
        self.assertEqual(["shopee_3_3", "shopee_1_1"], [o["oferta_id"] for o, _, _ in escolhidas])
        self.assertEqual("R$ 0,30 por dose", escolhidas[0][2])

    def test_preco_da_loja_vale_mais_que_o_postado(self):
        def conferir(o):
            return None if o["oferta_id"] == "shopee_3_3" else ({**o, "price": 90.0} if o["oferta_id"] == "shopee_1_1" else o, self.fonte)
        escolhidas = ts.escolher_produtos(self.thread, self.agora, conferir)
        self.assertEqual(["shopee_2_2", "shopee_1_1"], [o["oferta_id"] for o, _, _ in escolhidas])

    def test_sem_produto_a_thread_sai_so_com_o_conteudo(self):
        self.vitrine.clear()
        self.assertTrue(self._rodar())
        self.assertEqual(6, len(self.registros))
        self.assertNotIn("#ad", self.album[0][1])
        self.assertEqual(1, len(self.album[0][0]))

    def test_falha_no_meio_continua_de_onde_parou(self):
        self.falhar_no = 3
        self.assertTrue(self._rodar())                         # as outras redes saem
        self.assertEqual(3, len(self.registros))
        self.assertTrue(self._rodar(self.agora.replace(minute=20)))
        self.assertEqual(6, len(self.registros))
        self.assertEqual("at://3", self.registros[3]["reply"]["parent"]["uri"])
        self.assertEqual(1, len(self.album))

    def test_facebook_com_duvida_nao_repete_e_desiste_depois_de_tres_recusas(self):
        with patch.object(ts.carrossel, "postar_facebook", side_effect=RuntimeError("Facebook recusou o carrossel (500): x")) as post:
            self._rodar()
            self._rodar()
            self.assertEqual(1, post.call_count)
        store._definir_estado(f"campanha:thread_creatina:{ts.FACEBOOK.lower()}", "")
        store._definir_estado(f"thread_tentativas:creatina:{ts.FACEBOOK}", "0")
        with patch.object(ts.carrossel, "postar_facebook", side_effect=RuntimeError("Facebook recusou o carrossel (400): x")) as post:
            for _ in range(5):
                self._rodar()
            self.assertEqual(3, post.call_count)

    def test_site_fora_adia_tudo_sem_gastar_tentativa(self):
        with patch.object(ts.carrossel, "_hospedar", side_effect=RuntimeError("500")):
            self.assertFalse(self._rodar())
        self.assertEqual([], self.privado)
        self.assertTrue(self._rodar())

    def test_x_guarda_espaco_para_os_posts_a_mao(self):
        self.assertEqual(6, ts.vagas_no_x(self.agora))
        self.assertEqual(6, ts.vagas_no_x(self.agora.replace(day=31)))
        self.assertEqual(0, ts.vagas_no_x(self.agora.replace(day=29)))
        with patch.object(buffer_x, "esta_configurada", return_value=True), \
             patch.object(store, "posts_canal_entre", return_value=0), \
             patch.object(buffer_x.buffer_api, "pode_chamar", return_value=True), \
             patch.object(store, "posts_canal_desde", return_value=40):
            with patch.object(buffer_x, "vagas_reservadas", return_value=6):
                self.assertFalse(buffer_x.pode_publicar())
            with patch.object(buffer_x, "vagas_reservadas", return_value=0):
                self.assertTrue(buffer_x.pode_publicar())


if __name__ == "__main__":
    unittest.main()
