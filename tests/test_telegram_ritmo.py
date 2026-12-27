import os
import random
import tempfile
import unittest
from datetime import datetime, timedelta
from unittest.mock import Mock, patch

import instagram_stories
import main
import store
import telegram_ritmo as ritmo


def hora(h, minuto=0, dia=28):
    return datetime(2026, 12, dia, h, minuto, tzinfo=main.FUSO_BRASILIA)


def oferta(oid="shopee_1", **extra):
    return {"oferta_id": oid, "fonte": "Shopee", "productName": "Fone", "price": 50.0,
            "productUrl": "https://shopee.com.br/x", "_motivo": "inedita", **extra}


class RitmoDoTelegram(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        for remendo in (patch.object(store, "_DB", os.path.join(pasta.name, "b.db")),
                        patch.object(main.config, "TELEGRAM_MELHORES_DIA", 28),
                        patch.object(main.config, "TELEGRAM_MELHORES_ATE", "2027-01-10")):
            remendo.start()
            self.addCleanup(remendo.stop)
        for n in range(1, 81):
            store.registrar_nota_publicada(n)

    def feitos(self, quantos):
        return patch.object(store, "posts_canal_entre", return_value=quantos)

    def test_o_corte_acompanha_o_ritmo_do_turno(self):
        # 15h: metade da tarde, cota 9, esperado 4,5.
        with self.feitos(5):
            self.assertTrue(ritmo.deixar_fora(oferta(), 30, hora(15)))
            self.assertFalse(ritmo.deixar_fora(oferta("b"), 35, hora(15)))
        with self.feitos(6):       # adiantado: só as melhores
            self.assertTrue(ritmo.deixar_fora(oferta("c"), 55, hora(15)))
            self.assertFalse(ritmo.deixar_fora(oferta("d"), 70, hora(15)))
        with self.feitos(1):       # atrasado: barra só as mais fracas
            self.assertFalse(ritmo.deixar_fora(oferta("e"), 25, hora(15)))
            self.assertTrue(ritmo.deixar_fora(oferta("f"), 10, hora(15)))
        with self.feitos(9):       # cota do turno completa
            self.assertTrue(ritmo.deixar_fora(oferta("g"), 80, hora(15)))
        self.assertEqual({"shopee_1", "c", "f", "g"}, ritmo.ids_fora(hora(16)))

    def test_cotas_somam_a_meta_e_o_teste_tem_fim(self):
        self.assertEqual([6, 9, 13], [ritmo.cota_do_turno(t) for t in ("manha", "tarde", "noite")])
        ultimo = datetime(2027, 1, 10, 23, tzinfo=main.FUSO_BRASILIA)
        self.assertTrue(ritmo.ativo(ultimo))
        self.assertFalse(ritmo.ativo(ultimo + timedelta(hours=2)))
        with patch.object(main.config, "TELEGRAM_MELHORES_DIA", 0), self.feitos(50):
            self.assertFalse(ritmo.deixar_fora(oferta(), 1, hora(15)))

    def test_um_dia_normal_termina_perto_da_meta(self):
        for semente in range(5):
            sorte, saiu = random.Random(semente), []
            for inicio, horas, quantas in ((6, 6, 10), (12, 6, 20), (18, 6, 26)):
                do_turno = 0
                for i in range(quantas):
                    agora = hora(inicio) + timedelta(hours=horas * i / quantas)
                    with self.feitos(do_turno):
                        nota = sorte.randint(1, 80)
                        if not ritmo.deixar_fora(oferta(f"{semente}_{inicio}_{i}"), nota, agora):
                            do_turno += 1
                            saiu.append(nota)
            self.assertTrue(22 <= len(saiu) <= 30, len(saiu))
            self.assertGreater(sum(saiu) / len(saiu), 45)     # a média de todas é 40

    def publicar(self, item, fora, bluesky_espera=False):
        fonte = Mock(NOME="Shopee")
        fonte.gerar_link.return_value = "https://s.shopee.com.br/x"
        telegram = Mock(NOME="Telegram", TRACKING_ID="")
        stories = Mock(NOME=instagram_stories.NOME, TRACKING_ID="")
        bsky = Mock(NOME="Bluesky", TRACKING_ID="")
        canais = [telegram, bsky, stories]
        with patch.object(main, "_revalidar_antes_de_publicar", side_effect=lambda f, o: o), \
             patch.object(main, "canais_ativos", return_value=canais), \
             patch.object(main, "CANAIS", canais), \
             patch.object(main.config, "STORIES_OFERTAS_ATIVO", True), \
             patch.object(main, "_espera_no_bluesky",
                          side_effect=lambda canal, o: bluesky_espera and canal.NOME == "Bluesky"), \
             patch.object(main, "_mandar_story_pronto"), \
             patch.object(main.shortlinks, "esta_configurado", return_value=False), \
             patch.object(main.idempotencia, "reservar_oferta", return_value=True), \
             patch.object(main.site_publisher, "esta_configurado", return_value=True), \
             patch.object(main.site_publisher, "publicar"), \
             patch.object(main.monitor, "avisar_falha_total_publicacao"), \
             patch.object(main, "pontuacao", return_value=0 if fora else 1000), \
             self.feitos(3):
            total = main.publicar(fonte, item)
        return total, telegram, stories

    def test_fora_do_telegram_as_outras_redes_seguem(self):
        item = oferta()
        total, telegram, stories = self.publicar(item, fora=True)
        telegram.postar.assert_not_called()
        stories.postar.assert_called_once()
        self.assertEqual(2, total)
        self.assertEqual(main.FORA_DO_TELEGRAM, item["_resultados"]["Telegram"])
        self.assertEqual("✅ publicado", item["_resultados"]["Site"])
        # Ao voltar para completar outra rede, não sai no Telegram nem repete o Story.
        volta = oferta(_motivo="canal_pendente")
        _, telegram, stories = self.publicar(volta, fora=False)
        telegram.postar.assert_not_called()
        stories.postar.assert_not_called()

    def test_so_no_site_ja_conta_como_publicada(self):
        with patch.object(instagram_stories, "NOME", "outro"):
            item = oferta()
            fonte = Mock(NOME="Shopee")
            telegram, bsky = Mock(NOME="Telegram"), Mock(NOME="Bluesky")
            with patch.object(main, "_revalidar_antes_de_publicar", side_effect=lambda f, o: o), \
                 patch.object(main, "canais_ativos", return_value=[telegram, bsky]), \
                 patch.object(main, "CANAIS", [telegram, bsky]), \
                 patch.object(main, "_espera_no_bluesky", side_effect=lambda c, o: c is bsky), \
                 patch.object(main.idempotencia, "reservar_oferta", return_value=True), \
                 patch.object(main.site_publisher, "esta_configurado", return_value=True), \
                 patch.object(main.site_publisher, "publicar") as site, \
                 patch.object(main.monitor, "avisar_falha_total_publicacao"), \
                 patch.object(main, "pontuacao", return_value=0), self.feitos(3):
                self.assertEqual(1, main.publicar(fonte, item))
            site.assert_called_once()

    def test_pedido_do_dono_e_boa_oferta_saem(self):
        with self.feitos(9):
            self.assertTrue(ritmo.deixar_fora(oferta(), 1, main.datetime.now(main.FUSO_BRASILIA)))
        _, telegram, _ = self.publicar(oferta(_manual=True, _motivo="manual"), fora=True)
        telegram.postar.assert_called_once()
        self.assertEqual(set(), ritmo.ids_fora())
        _, telegram, _ = self.publicar(oferta("shopee_2"), fora=False)
        telegram.postar.assert_called_once()

    def test_fora_nao_vira_entrega_pendente_nem_post_do_dia(self):
        agora = main.datetime.now(main.FUSO_BRASILIA)
        with self.feitos(99):
            ritmo.deixar_fora(oferta(), 1, agora)
        store.registrar_entrega("shopee_1", "Bluesky", True, 50.0, "Shopee")
        principais = [Mock(NOME="Telegram"), Mock(NOME="Bluesky")]
        with patch.object(main, "CANAIS_PRINCIPAIS", principais), \
             patch.object(main, "canais_ativos", return_value=principais):
            self.assertTrue(main._so_completa_canais_secundarios(oferta(_motivo="canal_pendente")))
        boas = [{"oferta_id": i, "productName": "Fone", "price": 50.0, "priceDiscountRate": 40,
                 "fonte": "Shopee"} for i in ("shopee_1", "shopee_2")]
        with patch.object(store, "ofertas_do_dia", return_value=boas):
            self.assertEqual("shopee_2", main.escolher_post_do_dia(agora)["oferta_id"])


if __name__ == "__main__":
    unittest.main()
