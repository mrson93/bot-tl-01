import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

import config
import instagram_stories
import main
import site_publisher

STORY = instagram_stories.NOME


def canal(nome, erro=None):
    c = Mock(NOME=nome, TRACKING_ID=nome.lower())
    c.postar.side_effect = erro
    return c


class NaHoraDoPostTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for p in (patch.object(main.store, "_DB", Path(self.tmp.name) / "estado.db"),
                  patch.object(main.site_publisher, "esta_configurado", return_value=False),
                  patch.object(main.shortlinks, "esta_configurado", return_value=False),
                  patch.object(main.monitor, "_enviar_privado"),
                  patch.object(main.monitor, "avisar_estoque_lista"),
                  patch.object(main.observabilidade, "evento"),
                  patch.object(config, "STORY_PRONTO_ATIVO", False)):
            p.start()
            self.addCleanup(p.stop)
        self.oferta = {"oferta_id": "shopee_1", "productName": "Panela", "price": 50,
                       "productUrl": "https://loja.test/item", "fonte": "Shopee"}

    def publicar(self, *canais, ligado=True):
        fonte = Mock(NOME="Shopee", VALIDA_ANTES_PUBLICAR=False)
        fonte.gerar_link.return_value = "https://loja.test/afiliado"
        with patch.object(config, "STORIES_OFERTAS_ATIVO", ligado), \
             patch.object(main, "canais_ativos", return_value=list(canais)), \
             redirect_stdout(io.StringIO()):
            return main.publicar(fonte, dict(self.oferta))

    def test_story_sai_junto_com_o_telegram_e_uma_vez_so(self):
        telegram, story = canal("Telegram"), canal(STORY)
        self.assertEqual(2, self.publicar(telegram, story))
        self.assertEqual(0, self.publicar(telegram, story))
        story.postar.assert_called_once()

    def test_oferta_ja_postada_antes_nao_vira_story_atrasado(self):
        telegram, story = canal("Telegram"), canal(STORY)
        self.publicar(telegram)
        self.assertEqual(0, self.publicar(telegram, story))
        story.postar.assert_not_called()

    def test_sem_post_no_telegram_nao_ha_story(self):
        story = canal(STORY)
        self.publicar(canal("Telegram", RuntimeError("recusou")), canal("Bluesky"), story)
        story.postar.assert_not_called()

    def test_falha_no_story_nao_atrapalha_as_outras_redes(self):
        story = canal(STORY, RuntimeError("Meta recusou"))
        self.assertEqual(2, self.publicar(canal("Telegram"), story, canal("Bluesky")))

    def test_ligar_os_stories_nao_traz_ofertas_antigas_de_volta(self):
        fonte = Mock(spec=["NOME", "buscar_ofertas"], NOME="Mercado Livre")
        fonte.buscar_ofertas.side_effect = lambda: [{
            "oferta_id": "mercadolivre_MLB1", "fonte": "Mercado Livre", "price": 100,
            "productName": "Produto útil", "priceDiscountRate": 40, "curadoriaManual": True}]
        main.store.marcar_postada("mercadolivre_MLB1", 100, 40, "Mercado Livre")
        main.store.registrar_entrega("mercadolivre_MLB1", "Telegram", True, 100, "Mercado Livre")
        canais = [canal("Telegram"), canal(STORY)]
        for ligado, esperado in ((True, 0), (False, 1)):
            with self.subTest(ligado=ligado), redirect_stdout(io.StringIO()), \
                 patch.object(config, "STORIES_OFERTAS_ATIVO", ligado), \
                 patch.object(main, "canais_ativos", return_value=canais):
                self.assertEqual(esperado, len(main.buscar_candidatos(fonte)))


class NumeroTest(unittest.TestCase):
    def reservar(self, status, corpo):
        resposta = Mock(status_code=status)
        resposta.json.return_value = corpo
        with patch.multiple(site_publisher.config, SITE_API_TOKEN="segredo",
                            SITE_API_URL="https://canaltabarato.com.br/api/publish"), \
             patch.object(site_publisher.requests, "post", return_value=resposta) as post:
            numero = site_publisher.reservar_numero_story(
                {"oferta_id": "shopee_1"}, "https://go.canaltabarato.com.br/a7kp3mq9")
        return numero, post.call_args

    def test_reserva_o_numero_no_site(self):
        numero, chamada = self.reservar(201, {"numero": 237})
        self.assertEqual(237, numero)
        self.assertEqual("https://canaltabarato.com.br/api/story-numeros", chamada.args[0])
        self.assertEqual({"offer_id": "shopee_1", "link": "https://go.canaltabarato.com.br/a7kp3mq9"},
                         chamada.kwargs["json"])

    def test_resposta_estranha_vira_erro(self):
        for status, corpo in ((500, {}), (201, {}), (201, {"numero": 7}), (201, {"numero": "237"})):
            with self.subTest(corpo=corpo), self.assertRaises(RuntimeError):
                self.reservar(status, corpo)


if __name__ == "__main__":
    unittest.main()
