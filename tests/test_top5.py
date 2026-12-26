import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from PIL import Image

import config
import instagram_stories
import main
import store
import top5
from tests.test_carrossel import NOMES, oferta

BRT = ZoneInfo("America/Sao_Paulo")
FOTO = Image.new("RGB", (400, 400), "white")


class CartoesTest(unittest.TestCase):
    def test_sequencia_com_capa_cinco_ofertas_e_fechamento(self):
        ofertas = [oferta(i) for i in range(1, 6)]
        tamanhos, original = [], top5.design.fonte

        def registrar(tamanho, peso="regular"):
            tamanhos.append(tamanho)
            return original(tamanho, peso)

        with patch.object(config, "INSTAGRAM_DIRECT_ATIVO", True), \
             patch.object(top5.design, "fonte", side_effect=registrar):
            telas = top5.gerar("TOP 5 DO DIA", ofertas, [FOTO] * 5)
        self.assertEqual(top5.TOTAL_STORIES, len(telas))
        for tela in telas:
            self.assertEqual((1080, 1920), Image.open(io.BytesIO(tela)).size)
            self.assertLessEqual(len(tela), 850_000)
        self.assertGreaterEqual(min(t for t in tamanhos if t != top5.design.AD_TAMANHO), top5.design.TEXTO_MINIMO)

    def test_ordena_por_cliques_e_depois_por_queda(self):
        lista = [oferta(1, priceDiscountRate=50), oferta(2, priceDiscountRate=20),
                 oferta(3, priceDiscountRate=30)]
        self.assertEqual(["shopee_2_2", "shopee_1_1", "shopee_3_3"], [
            o["oferta_id"] for o in top5.ordenar(lista, {"shopee_2_2": 4})])


class PublicacaoTest(unittest.TestCase):
    def test_para_na_primeira_falha_sem_repetir(self):
        with patch.object(top5.time, "sleep"), patch.object(
                instagram_stories, "_post",
                side_effect=[{"id": "1"}, RuntimeError("caiu")]) as post:
            feitos, erro = top5.publicar("777", ["11", "12", "13"])
        self.assertEqual((1, "caiu"), (feitos, str(erro)))
        self.assertEqual(2, post.call_count)
        self.assertTrue(all(c.kwargs["repetir_rede"] is False for c in post.call_args_list))

    def test_limite_de_24_horas(self):
        def com(uso):
            with patch.object(instagram_stories, "_get", return_value={
                    "data": [{"quota_usage": uso, "config": {"quota_total": 50}}]}):
                return top5.cabe_no_limite("777")
        self.assertTrue(com(43))
        self.assertFalse(com(44))

    def test_ligado_substitui_os_stories_avulsos(self):
        with patch.object(instagram_stories, "esta_configurada", return_value=True), \
             patch.object(store, "posts_canal_hoje", return_value=0), \
             patch.object(store, "posts_canal_entre", return_value=0), \
             patch.object(store, "posts_canal_desde", return_value=0):
            with patch.object(config, "TOP5_ATIVO", False):
                self.assertTrue(instagram_stories.pode_publicar())
            with patch.object(config, "TOP5_ATIVO", True), \
                 patch.object(config, "STORIES_OFERTAS_ATIVO", False):
                self.assertFalse(instagram_stories.pode_publicar())

    def test_com_os_dois_ligados_o_total_cabe_no_limite_do_instagram(self):
        def pode(no_turno, em_24h):
            with patch.multiple(config, TOP5_ATIVO=True, STORIES_OFERTAS_ATIVO=True,
                                TOP5_HORAS={12, 19}, INSTAGRAM_MAX_STORIES_DIA=45), \
                 patch.object(instagram_stories, "esta_configurada", return_value=True), \
                 patch.object(instagram_stories.turnos, "janela", return_value=("manha", 0, 1)), \
                 patch.multiple(store, posts_canal_hoje=lambda *_: 0,
                                posts_canal_entre=lambda *_: no_turno,
                                posts_canal_desde=lambda *_: em_24h):
                return instagram_stories.pode_publicar()
        self.assertTrue(pode(4, 30))
        self.assertFalse(pode(5, 30))
        self.assertFalse(pode(4, 31))
        self.assertLess(31 + 2 * top5.TOTAL_STORIES, 50)


class FluxoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.agora = datetime(2026, 12, 22, 12, 5, tzinfo=BRT)
        self.consulta = {}
        self.passos = []
        self.patches = [
            patch.object(store, "_DB", Path(self.tmp.name) / "estado.db"),
            patch.multiple(config, TOP5_ATIVO=True, TOP5_HORAS={12, 19}),
            patch.object(main.store, "historico_preco", return_value=None),
            patch.object(main.site_publisher, "ler_medias_shopee", return_value={}),
            patch.object(main.site_publisher, "resumo_cliques", return_value={}),
            patch.object(main.shopee, "consultar_produtos", side_effect=lambda ids: {
                i: dict(self.consulta[i]) for i in ids if i in self.consulta}),
            patch.object(main.shopee, "gerar_link", side_effect=lambda url, *a: url),
            patch.object(main.shortlinks, "esta_configurado", return_value=False),
            patch.object(main.story_card, "_baixar_imagem", return_value=FOTO),
            patch.object(main.top5, "esta_configurado", return_value=True),
            patch.object(main.top5, "cabe_no_limite", return_value=True),
            patch.object(main.top5, "gerar", return_value=[b"\xff\xd8\xff"] * 7),
            patch.object(main.instagram_stories, "_conta_instagram", return_value="777"),
            patch.object(main.carrossel, "_hospedar", return_value=["https://s/1.jpg"] * 7),
            patch.object(main.time, "sleep"),
        ]
        for p in self.patches:
            p.start()
        base = self.agora.timestamp() - 3600
        for i in range(1, 8):
            oid = f"shopee_{i}_{i}"
            store.marcar_postada(oid, 20.0 + i, 30 + i, "Shopee", agora=base, titulo=NOMES[i - 1])
            with store._conn() as con:
                con.execute("UPDATE postadas SET categoria=? WHERE id=?", (f"cat{i}", oid))
            self.consulta[oid] = oferta(i, categoria=f"cat{i}")

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def _publicar(self, agora=None, preparar=None, resultado=(7, None), **kw):
        self.passos = []

        def passo(nome, valor):
            def f(*a, **k):
                self.passos.append(nome)
                if isinstance(valor, Exception):
                    raise valor
                return valor
            return f

        with patch.object(main.top5, "preparar", side_effect=passo("preparar", preparar or ["1"] * 7)), \
             patch.object(main.site_publisher, "publicar_achados",
                          side_effect=passo("pagina", None)) as pagina, \
             patch.object(main.top5, "publicar", side_effect=passo("stories", resultado)), \
             redirect_stdout(io.StringIO()):
            return main.publicar_top5_se_preciso(agora or self.agora, **kw), pagina

    def test_publica_uma_vez_com_a_pagina_antes_dos_stories(self):
        saiu, pagina = self._publicar()
        self.assertTrue(saiu)
        self.assertEqual(["preparar", "pagina", "stories"], self.passos)
        lista = pagina.call_args.args[0]
        self.assertEqual("2026122212-top5", lista["id"])
        self.assertEqual([1, 2, 3, 4, 5], [i["n"] for i in lista["itens"]])
        self.assertFalse(self._publicar()[0])
        self.assertEqual([], self.passos)

    def test_nao_repete_as_mesmas_ofertas_na_sequencia_seguinte(self):
        self._publicar()
        usados = json.loads(store._estado("top5_recentes"))
        self.assertEqual(5, len(usados))
        with redirect_stdout(io.StringIO()):
            self.assertIsNone(main.escolher_top5(self.agora.replace(hour=19)))

    def test_falha_na_montagem_nao_muda_a_pagina_e_tenta_de_novo(self):
        self.assertFalse(self._publicar(preparar=RuntimeError("meta fora"))[0])
        self.assertEqual(["preparar"], self.passos)
        self.assertTrue(self._publicar()[0])

    def test_falha_no_meio_nao_repete_a_sequencia(self):
        self.assertFalse(self._publicar(resultado=(3, RuntimeError("caiu")))[0])
        self._publicar()
        self.assertEqual([], self.passos)

    def test_desligado_ou_fora_do_horario_so_sai_forcado(self):
        self.assertFalse(self._publicar(self.agora.replace(hour=15))[0])
        with patch.object(config, "TOP5_ATIVO", False):
            self.assertFalse(self._publicar()[0])
            self.assertTrue(self._publicar(forcar=True)[0])

    def _com_facebook(self, agora=None, postar=None, **kw):
        with patch.multiple(config, FACEBOOK_ATIVO=True, FACEBOOK_SO_TOP5=True, FACEBOOK_PAGE_ID="1",
                            FACEBOOK_PAGE_ACCESS_TOKEN="t"), \
             patch.object(main.top5, "gerar_facebook", return_value=[b"\xff\xd8\xff"] * 5) as arte, \
             patch.object(main.carrossel, "postar_facebook", side_effect=postar or ["1_2"]) as album:
            saiu = self._publicar(agora, **kw)[0]
        self.assertLessEqual(arte.call_count, 1)
        return saiu, album

    def test_facebook_recebe_um_album_com_as_mesmas_cinco_e_os_links(self):
        saiu, album = self._com_facebook()
        self.assertTrue(saiu)
        texto = album.call_args.args[1]
        self.assertTrue(texto.startswith("Top 5 do dia"))
        self.assertEqual(5, texto.count("👉 https://"))
        self.assertIn("#ad", texto)
        self.assertEqual(["preparar", "pagina", "stories"], self.passos)
        self.assertFalse(self._com_facebook()[0])       # uma vez por horário

    def test_facebook_sai_mesmo_com_os_stories_desligados_ou_com_falha(self):
        with patch.object(config, "TOP5_ATIVO", False):
            saiu, album = self._com_facebook()
            self.assertTrue(saiu)
            self.assertEqual([], self.passos)
            self.assertEqual(5, len(json.loads(store._estado("top5_recentes"))))
        with patch.object(main, "escolher_top5", return_value=None):
            self.assertFalse(self._com_facebook(self.agora.replace(hour=19))[0])

    def test_falha_nos_stories_nao_repete_o_facebook(self):
        self._com_facebook(preparar=RuntimeError("meta fora"))
        with patch.object(main, "escolher_top5", wraps=main.escolher_top5):
            _, album = self._com_facebook()
        album.assert_not_called()

    def test_facebook_so_tenta_de_novo_quando_a_meta_recusou(self):
        with patch.object(config, "TOP5_ATIVO", False):
            recusa = RuntimeError("Facebook recusou uma imagem do carrossel (400): url")
            self.assertFalse(self._com_facebook(postar=[recusa])[0])
            duvida = RuntimeError("Facebook recusou o carrossel (500): erro")
            self.assertFalse(self._com_facebook(postar=[duvida])[0])
            saiu, album = self._com_facebook()
        self.assertFalse(saiu)
        album.assert_not_called()

    def test_ofertas_avulsas_e_carrossel_nao_vao_ao_facebook(self):
        with patch.object(config, "FACEBOOK_SO_TOP5", True):
            self.assertFalse(main.facebook.pode_publicar())


if __name__ == "__main__":
    unittest.main()
