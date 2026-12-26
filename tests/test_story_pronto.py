import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image

import config
import design
import main
import relatorio
import story_card
import story_pronto
from tests.test_story_layout import FOTO_MINIMA, LONGO, escritos

AGORA = datetime(2026, 12, 26, 14, 5, tzinfo=story_pronto.FUSO)
LINK = "https://go.canaltabarato.com.br/7cbdttjz"
OFERTA = {"oferta_id": "amazon_B0", "fonte": "Amazon", "productName": "Panela & Cia 5L",
          "productUrl": "https://www.amazon.com.br/dp/B0", "price": 100, "precoOriginal": 200,
          "priceDiscountRate": 50}


def ligado(ativo=True):
    return patch.multiple(config, STORY_PRONTO_ATIVO=ativo, TELEGRAM_BOT_TOKEN="t",
                          TELEGRAM_ADMIN_ID="42")


class ArteTest(unittest.TestCase):
    def frases(self, **extras):
        oferta = {**OFERTA, **extras}
        return escritos(lambda: story_card.gerar_com_figurinha(oferta, "26/12 às 14h05"))

    def test_area_da_figurinha_fica_livre_e_a_foto_continua_grande(self):
        for extras in ({}, {"productName": LONGO, "exclusivoPrime": True, "precoNoPix": True,
                            "cupom": "CASA10"}):
            with self.subTest(extras=extras), \
                 patch.object(story_card, "_baixar_imagem", return_value=None), \
                 patch.object(design, "foto_solta") as foto:
                arte = Image.open(io.BytesIO(
                    story_card.gerar_com_figurinha({**OFERTA, **extras}, "26/12 às 14h05")))
                self.assertEqual((1080, 1920), arte.size)
                _, topo, _, fim = foto.call_args.args[1]
                self.assertGreaterEqual(fim - topo, FOTO_MINIMA)
                caixa = fim + 40
                livre = arte.crop((200, caixa + 90, 880, caixa + story_card.ALTURA_FIGURINHA - 10))
                for minimo, maximo in livre.getextrema():
                    self.assertGreaterEqual(minimo, 240)
                    self.assertLessEqual(maximo, 251)
                self.assertLess(caixa + story_card.ALTURA_FIGURINHA, story_card.ZONA_FIM)

    def test_condicao_do_preco_aparece_na_arte(self):
        self.assertEqual("", story_card.condicao_do_preco(OFERTA))
        textos = " ".join(f[0] for f in self.frases(precoNoPix=True, exclusivoPrime=True))
        self.assertIn("Preço no Pix · Só para membros Prime", textos)
        self.assertEqual("Cupom CASA10", story_card.condicao_do_preco({"cupom": " CASA10 "}))
        self.assertEqual("Resgate o cupom do anúncio",
                         story_card.condicao_do_preco({"cupomResgate": True}))

    def test_mantem_ad_e_a_data_do_preco(self):
        self.assertIn("#ad · preço de 26/12 às 14h05, pode mudar", [f[0] for f in self.frases()])


class MensagemTest(unittest.TestCase):
    def test_legenda_com_hora_do_preco_prazo_e_linha_em_branco(self):
        texto = story_pronto.legenda({**OFERTA, "_lidaEm": AGORA.timestamp() - 1500}, LINK, AGORA)
        self.assertIn("Panela &amp; Cia 5L\nR$ 100,00 · preço lido às 13h40", texto)
        self.assertIn("Poste até 16h05.", texto)
        self.assertIn(f"<code>{LINK}</code>", texto)
        self.assertEqual(5, len(texto.split("\n\n")))

    def test_preco_lido_ontem_e_prazo_depois_da_meia_noite(self):
        noite = AGORA.replace(hour=23, minute=10)
        texto = story_pronto.legenda({**OFERTA, "_lidaEm": AGORA.timestamp() - 86400}, LINK, noite)
        self.assertIn("preço lido em 25/12 às 14h05", texto)
        self.assertIn("Poste até 27/12 às 01h10.", texto)

    def _enviar(self, link, corpo=None):
        resposta = Mock()
        resposta.json.return_value = corpo or {"ok": True, "result": {"photo": [
            {"width": 90, "height": 160}, {"width": 1080, "height": 1920}]}}
        saida = io.StringIO()
        with ligado(), patch.object(story_card, "_baixar_imagem", return_value=None), \
             patch.object(story_pronto.requests, "post", return_value=resposta) as post, \
             redirect_stdout(saida):
            story_pronto.enviar(OFERTA, link, AGORA)
        return post.call_args, saida.getvalue()

    def test_envia_so_no_privado_com_botao_de_copiar(self):
        chamada, saida = self._enviar(LINK)
        dados = chamada.kwargs["data"]
        self.assertEqual("42", dados["chat_id"])
        botao = json.loads(dados["reply_markup"])["inline_keyboard"][0][0]
        self.assertEqual({"text": LINK}, botao["copy_text"])
        self.assertEqual("image/jpeg", chamada.kwargs["files"]["photo"][2])
        self.assertIn("1080x1920", saida)
        self.assertNotIn(LINK, saida)

    def test_link_longo_vai_inteiro_no_texto_e_sem_botao(self):
        longo = "https://www.mercadolivre.com.br/p/MLB1?matt_tool=1&matt_word=" + "a" * 250
        dados = self._enviar(longo)[0].kwargs["data"]
        self.assertNotIn("reply_markup", dados)
        self.assertIn(longo.replace("&", "&amp;"), dados["caption"])

    def test_recusa_do_telegram_vira_erro(self):
        with self.assertRaisesRegex(RuntimeError, "recusou o Story pronto: chat not found"):
            self._enviar(LINK, {"ok": False, "description": "chat not found"})


class PublicacaoTest(unittest.TestCase):
    def publicar(self, *canais, loja="Shopee", ativo=True, erro=None, vezes=1):
        fonte = Mock(NOME=loja, VALIDA_ANTES_PUBLICAR=False)
        fonte.gerar_link.return_value = "https://loja.test/afiliado"
        with tempfile.TemporaryDirectory() as tmp, ligado(ativo), \
             patch.object(main.store, "_DB", Path(tmp) / "estado.db"), \
             patch.object(main, "canais_ativos", return_value=list(canais)), \
             patch.object(main.site_publisher, "esta_configurado", return_value=False), \
             patch.object(main.shortlinks, "esta_configurado", return_value=True), \
             patch.object(main.shortlinks, "criar", side_effect=lambda l, o, c, f: f"curto:{c}"), \
             patch.object(main.monitor, "_enviar_privado"), \
             patch.object(main.observabilidade, "evento"), \
             patch.object(story_pronto, "enviar", side_effect=erro) as enviar, \
             redirect_stdout(io.StringIO()):
            feitos = [main.publicar(fonte, dict(OFERTA, fonte=loja)) for _ in range(vezes)]
        return feitos, enviar, fonte

    def canal(self, nome="Telegram", **kw):
        canal = Mock(NOME=nome, TRACKING_ID=nome.lower())
        canal.postar.configure_mock(**kw)
        return canal

    def test_vai_uma_vez_junto_com_o_post_do_telegram(self):
        feitos, enviar, fonte = self.publicar(self.canal(), vezes=2)
        self.assertEqual([1, 0], feitos)
        enviar.assert_called_once()
        self.assertEqual("curto:Instagram Story", enviar.call_args.args[1])
        self.assertEqual("instagram", fonte.gerar_link.call_args_list[-1].args[1])

    def test_mercado_livre_mantem_o_link_oficial(self):
        enviar = self.publicar(self.canal(), loja="Mercado Livre")[1]
        self.assertEqual("https://loja.test/afiliado", enviar.call_args.args[1])

    def test_sem_post_no_telegram_ou_desligado_nao_envia(self):
        self.publicar(self.canal(side_effect=RuntimeError("recusou")),
                      self.canal("Bluesky"))[1].assert_not_called()
        self.publicar(self.canal(), ativo=False)[1].assert_not_called()

    def test_falha_no_privado_nao_muda_o_resultado_dos_posts(self):
        feitos, enviar, _ = self.publicar(self.canal(), self.canal("Bluesky"),
                                          erro=RuntimeError("fora do ar"))
        self.assertEqual([2], feitos)
        enviar.assert_called_once()

    def test_relatorio_separa_os_cliques(self):
        self.assertEqual("Story com link", relatorio._rede(story_pronto.NOME))


if __name__ == "__main__":
    unittest.main()
