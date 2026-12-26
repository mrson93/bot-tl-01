import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo

from PIL import Image

import config
import main
import reels
import relatorio
import store
import video_reel

BRT = ZoneInfo("America/Sao_Paulo")
LINK = "https://go.canaltabarato.com.br/a1b2c3"


def oferta(**extra):
    base = {"oferta_id": "shopee_1_2", "productName": "Conjunto Potes Vidro Hermético 640ml",
            "price": 29.89, "priceDiscountRate": 60, "fonte": "Shopee", "categoria": "cozinha",
            "imageUrl": "https://cf.shopee.com.br/file/abc",
            "productUrl": "https://shopee.com.br/product/1/2"}
    base.update(extra)
    return base


def resposta(status=200, corpo=None):
    r = MagicMock()
    r.status_code = status
    r.json.return_value = corpo or {}
    r.text = str(corpo)
    return r


class VideoReelTest(unittest.TestCase):
    def test_precos_prefere_media_de_30_dias_e_cai_para_o_desconto_da_loja(self):
        self.assertEqual(("MÉDIA DE 30 DIAS", 41.5, 29.89, 28),
                         video_reel.precos(oferta(_media_30d=41.5)))
        rotulo, antes, hoje, queda = video_reel.precos(oferta())
        self.assertEqual(("ANTES", 60), (rotulo, queda))
        self.assertAlmostEqual(74.725, antes)
        # Média quase igual ao preço não vira "queda".
        self.assertEqual("ANTES", video_reel.precos(oferta(_media_30d=30.5))[0])
        self.assertIsNone(video_reel.precos(oferta(priceDiscountRate=0)))
        self.assertIsNone(video_reel.precos(oferta(price=0)))

    def test_gancho_de_casa_e_estavel_por_produto(self):
        self.assertIn(video_reel.gancho(oferta()), video_reel.GANCHOS_CASA)
        self.assertIn(video_reel.gancho(oferta(categoria="eletronicos")), video_reel.GANCHOS)
        self.assertEqual(video_reel.gancho(oferta()), video_reel.gancho(oferta()))

    def test_quatro_cenas_verticais(self):
        foto = Image.new("RGB", (800, 800), "red")
        cenas = video_reel.cenas(oferta(_media_30d=41.5), LINK, foto)
        self.assertEqual(4, len(cenas))
        self.assertTrue(all(c.size == (1080, 1920) for c in cenas))

    def test_comando_ffmpeg_tem_zoom_na_foto_audio_mudo_e_h264(self):
        cmd = video_reel.comando_ffmpeg("ffmpeg", ["a.png", "b.png", "c.png", "d.png"], "s.mp4")
        texto = " ".join(cmd)
        self.assertIn("zoompan", texto)
        self.assertIn("anullsrc", texto)
        self.assertIn("concat=n=4", texto)
        self.assertIn("libx264", texto)
        self.assertEqual("s.mp4", cmd[-1])

    def test_sem_foto_nao_gera(self):
        with patch.object(video_reel.card, "_baixar_imagem", return_value=None):
            with self.assertRaises(RuntimeError):
                video_reel.gerar(oferta(), LINK)

    def test_gera_mp4_de_verdade_quando_ha_ffmpeg(self):
        try:
            video_reel.ffmpeg_exe()
        except RuntimeError:
            self.skipTest("ffmpeg indisponível")
        foto = Image.new("RGB", (600, 600), "blue")
        with patch.object(video_reel.card, "_baixar_imagem", return_value=foto):
            video = video_reel.gerar(oferta(_media_30d=41.5), LINK)
        self.assertEqual(b"ftyp", video[4:8])
        self.assertGreater(len(video), 20_000)


class PublicacaoReelsTest(unittest.TestCase):
    def setUp(self):
        self.cfg = patch.multiple(config, FACEBOOK_PAGE_ID="123", FACEBOOK_PAGE_ACCESS_TOKEN="tok",
                                  FACEBOOK_GRAPH_API_VERSION="v26.0",
                                  REELS_ESPERA_TENTATIVAS=3, REELS_ESPERA_SEGUNDOS=1)
        self.cfg.start()
        self.sono = patch.object(reels.time, "sleep")
        self.sono.start()

    def tearDown(self):
        self.cfg.stop()
        self.sono.stop()

    def test_instagram_cria_envia_espera_e_publica(self):
        chamadas = []

        def graph(metodo, url, **kw):
            chamadas.append((metodo, url.split("/v26.0/")[1], kw.get("data") or kw.get("params")))
            if url.endswith("/media"):
                return resposta(200, {"id": "555"})
            if url.endswith("/555"):
                return resposta(200, {"status_code": "IN_PROGRESS" if len(chamadas) < 3 else "FINISHED"})
            return resposta(200, {"id": "999"})

        with patch.object(reels.instagram_stories, "_conta_instagram", return_value="777"), \
             patch.object(reels.requests, "request", side_effect=graph), \
             patch.object(reels.requests, "post", return_value=resposta(200, {"success": True})) as upload:
            media = reels.postar_instagram(b"video", "legenda")
        self.assertEqual("999", media)
        self.assertEqual({"media_type": "REELS", "upload_type": "resumable",
                          "caption": "legenda", "share_to_feed": "true"}, chamadas[0][2])
        self.assertEqual("https://rupload.facebook.com/ig-api-upload/v26.0/555", upload.call_args.args[0])
        self.assertEqual("OAuth tok", upload.call_args.kwargs["headers"]["Authorization"])
        self.assertEqual("5", upload.call_args.kwargs["headers"]["file_size"])
        self.assertEqual(("POST", "777/media_publish", {"creation_id": "555"}), chamadas[-1])

    def test_instagram_com_erro_de_processamento_nao_publica(self):
        def graph(metodo, url, **kw):
            if url.endswith("/media"):
                return resposta(200, {"id": "555"})
            return resposta(200, {"status_code": "ERROR", "status": "formato"})

        with patch.object(reels.instagram_stories, "_conta_instagram", return_value="777"), \
             patch.object(reels.requests, "request", side_effect=graph) as req, \
             patch.object(reels.requests, "post", return_value=resposta(200, {"success": True})):
            with self.assertRaisesRegex(RuntimeError, "não processou"):
                reels.postar_instagram(b"video", "legenda")
        self.assertFalse(any("media_publish" in c.args[1] for c in req.call_args_list))

    def test_facebook_inicio_upload_e_fim(self):
        fases = []

        def graph(metodo, url, **kw):
            fases.append(kw["data"]["upload_phase"])
            if kw["data"]["upload_phase"] == "start":
                return resposta(200, {"video_id": "42", "upload_url": "x"})
            return resposta(200, {"success": True})

        with patch.object(reels.requests, "request", side_effect=graph), \
             patch.object(reels.requests, "post", return_value=resposta(200, {"success": True})) as upload:
            self.assertEqual("42", reels.postar_facebook(b"video", "legenda"))
        self.assertEqual(["start", "finish"], fases)
        self.assertEqual("https://rupload.facebook.com/video-upload/v26.0/42", upload.call_args.args[0])

    def test_permissao_negada_vira_erro_claro(self):
        with patch.object(reels.requests, "request",
                          return_value=resposta(403, {"error": {"message": "(#200) Permissions error"}})):
            with self.assertRaisesRegex(RuntimeError, "Permissions error"):
                reels.postar_facebook(b"video", "legenda")

    def test_legenda(self):
        texto = reels.legenda(oferta(), LINK, "ACHADO DE CASA",
                              ("MÉDIA DE 30 DIAS", 41.5, 29.89, 28))
        self.assertTrue(texto.startswith("ACHADO DE CASA\n\nConjunto Potes"))
        self.assertIn("💰 R$ 29,89 (média de 30 dias: R$ 41,50 · -28%)", texto)
        self.assertIn("digite: canaltabarato.com.br/a1b2c3", texto)
        self.assertNotIn("#ad", texto)
        self.assertTrue(texto.endswith(config.REELS_HASHTAGS))
        self.assertLessEqual(len(config.REELS_HASHTAGS.split()), 5)


    def test_legenda_facebook_com_link_clicavel_na_primeira_linha(self):
        texto = reels.legenda_facebook(oferta(), LINK, "ACHADO DE CASA",
                                       ("MÉDIA DE 30 DIAS", 41.5, 29.89, 28))
        self.assertTrue(texto.startswith("🛒 Compre aqui: https://canaltabarato.com.br/a1b2c3\n\n"))
        self.assertIn("ACHADO DE CASA\n\nConjunto Potes", texto)
        self.assertIn("💰 R$ 29,89 (média de 30 dias: R$ 41,50 · -28%)", texto)
        self.assertNotIn("digite", texto)
        self.assertNotIn("#ad", texto)
        with self.assertRaises(Exception):
            reels.legenda_facebook(oferta(), "http://inseguro.com/x", "G")


class EscolhaReelTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = patch.object(store, "_DB", Path(self.tmp.name) / "estado.db")
        self.db.start()
        self.agora = datetime(2026, 12, 12, 12, 5, tzinfo=BRT)
        base = self.agora.timestamp() - 3600
        store.marcar_postada("shopee_1_1", 50.0, 50, "Shopee", agora=base, titulo="Fone bluetooth")
        store.marcar_postada("shopee_2_2", 30.0, 30, "Shopee", agora=base, titulo="Potes de vidro")
        store.marcar_postada("mlb_1", 20.0, 70, "Mercado Livre", agora=base, titulo="Item ML")
        with store._conn() as con:
            con.execute("UPDATE postadas SET categoria='eletronicos' WHERE id='shopee_1_1'")
            con.execute("UPDATE postadas SET categoria='cozinha' WHERE id='shopee_2_2'")
        self.consulta = {"shopee_1_1": oferta(oferta_id="shopee_1_1", price=50.0, productName="Fone"),
                         "shopee_2_2": oferta(oferta_id="shopee_2_2", price=30.0, productName="Potes")}
        self.patches = [
            patch.object(main.store, "historico_preco", return_value=None),
            patch.object(main.site_publisher, "ler_medias_shopee",
                         return_value={"shopee_2_2": (40.0, 12)}),
            patch.object(main.shopee, "consultar_produtos",
                         side_effect=lambda ids: {i: dict(self.consulta[i]) for i in ids if i in self.consulta}),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.db.stop()
        self.tmp.cleanup()

    def test_prefere_casa_confere_na_loja_e_usa_a_media(self):
        atual, fonte = main.escolher_reel(self.agora)
        self.assertEqual("shopee_2_2", atual["oferta_id"])
        self.assertEqual(40.0, atual["_media_30d"])
        self.assertEqual("cozinha", atual["categoria"])
        self.assertIs(main.shopee, fonte)

    def test_nao_repete_em_14_dias_e_preco_que_subiu_fica_de_fora(self):
        store.registrar_reel("shopee_2_2", reels.NOME_INSTAGRAM, "1", self.agora.timestamp() - 5 * 86400)
        self.consulta["shopee_1_1"]["price"] = 60.0  # subiu mais de 3%
        self.assertIsNone(main.escolher_reel(self.agora))

    def _publicar(self, **kw):
        with patch.multiple(config, REELS_ATIVO=True, FACEBOOK_PAGE_ID="123",
                            FACEBOOK_PAGE_ACCESS_TOKEN="tok", REELS_HORAS={12, 19},
                            REELS_FACEBOOK_ATIVO=True), \
             patch.object(main, "_link_do_reel", return_value=LINK), \
             patch.object(main.video_reel, "gerar", return_value=b"mp4") as gerar, \
             patch.object(main.reels, "postar_instagram", **kw.get("ig", {"return_value": "10"})) as ig, \
             patch.object(main.reels, "postar_facebook", **kw.get("fb", {"return_value": "20"})) as fb:
            saiu = main.publicar_reels_se_preciso(kw.get("agora", self.agora))
        return saiu, gerar, ig, fb

    def test_publica_nas_duas_redes_uma_vez_por_horario(self):
        saiu, _, ig, fb = self._publicar()
        self.assertTrue(saiu)
        ig.assert_called_once()
        fb.assert_called_once()
        # Cada rede com a sua legenda: só o Facebook tem link clicável.
        self.assertIn("digite: canaltabarato.com.br/a1b2c3", ig.call_args.args[1])
        self.assertTrue(fb.call_args.args[1].startswith("🛒 Compre aqui: https://canaltabarato.com.br/a1b2c3"))
        self.assertEqual(2, store.reels_publicados(self.agora.timestamp() - 60, self.agora.timestamp() + 60))
        saiu, gerar, _, _ = self._publicar()
        self.assertFalse(saiu)
        gerar.assert_not_called()

    def test_fora_do_horario_nao_faz_nada(self):
        saiu, gerar, _, _ = self._publicar(agora=self.agora.replace(hour=15))
        self.assertFalse(saiu)
        gerar.assert_not_called()

    def test_falha_no_facebook_nao_repete_no_mesmo_horario(self):
        saiu, _, _, fb = self._publicar(fb={"side_effect": RuntimeError("sem permissão")})
        self.assertTrue(saiu)
        saiu, gerar, _, _ = self._publicar()
        self.assertFalse(saiu)
        gerar.assert_not_called()

    def test_falha_nas_duas_tenta_de_novo_na_proxima_rodada(self):
        erro = {"side_effect": RuntimeError("fora do ar")}
        saiu, _, _, _ = self._publicar(ig=erro, fb=erro)
        self.assertFalse(saiu)
        saiu, _, ig, _ = self._publicar()
        self.assertTrue(saiu)
        ig.assert_called_once()


class RelatorioReelsTest(unittest.TestCase):
    def test_linha_e_rede_no_placar(self):
        self.assertIsNone(relatorio.linha_reels(0))
        self.assertIn("2", relatorio.linha_reels(2))
        self.assertEqual("Reels", relatorio._rede("Reels"))


if __name__ == "__main__":
    unittest.main()
