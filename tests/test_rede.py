import json
import unittest
from unittest.mock import Mock, patch

import requests
from urllib3.exceptions import MaxRetryError, NewConnectionError

import facebook
import idempotencia
import main
import monitor_precos
import rede
import shopee
import telegram_poster

OFERTA = {"fonte": "Shopee", "productName": "Produto", "price": 50, "oferta_id": "shopee_1",
          "imageUrl": "https://imagem.test/x.jpg"}
LINK = "https://oferta.test/comprar"


def resposta(corpo=None, status=200):
    r = Mock(status_code=status, text=str(corpo))
    r.json.return_value = corpo or {}
    r.raise_for_status.side_effect = None if status < 400 else requests.HTTPError(f"HTTP {status}")
    return r


def sem_conexao():
    motivo = NewConnectionError(None, "dns")
    return requests.ConnectionError(MaxRetryError(None, "/", motivo))


class SemEspera(unittest.TestCase):
    def setUp(self):
        for alvo in (patch.object(rede.time, "sleep"),
                     patch.object(telegram_poster.config, "HTTP_MAX_TENTATIVAS", 3)):
            alvo.start()
            self.addCleanup(alvo.stop)


class RedeTest(SemEspera):
    def test_so_falha_de_conexao_conta_como_nao_enviada(self):
        self.assertTrue(rede.antes_do_envio(requests.ConnectTimeout()))
        self.assertTrue(rede.antes_do_envio(sem_conexao()))
        for erro in (requests.ReadTimeout(), requests.ConnectionError("Connection aborted"),
                     requests.JSONDecodeError("x", "", 0)):
            self.assertFalse(rede.antes_do_envio(erro))

    def test_diario_e_monitor_repetem_a_leitura_em_erro_do_servidor(self):
        diario = resposta({"body": json.dumps({"ofertas": {}})})
        sessao = Mock()
        sessao.get.side_effect = [resposta(status=503), requests.Timeout(), diario]
        with patch.object(idempotencia, "_configuracao", return_value=("dono/repo", "t", "1")):
            self.assertEqual({}, idempotencia._ler(sessao)[0]["ofertas"])
        with patch.object(monitor_precos, "_url_api", return_value="https://site.test/api/monitor"), \
             patch.object(monitor_precos.requests, "get",
                          side_effect=[resposta(status=500), resposta({"produtos": []})]):
            self.assertEqual({"produtos": []}, monitor_precos.carregar(1_790_000_000))

    def test_leitura_desiste_na_terceira_e_nao_repete_recusa(self):
        buscar = Mock(return_value=resposta(status=500))
        self.assertEqual(500, rede.ler(buscar).status_code)
        self.assertEqual(3, buscar.call_count)
        recusa = Mock(return_value=resposta(status=403))
        rede.ler(recusa)
        self.assertEqual(1, recusa.call_count)


class TelegramTest(SemEspera):
    def enviar(self, efeitos, acao):
        with patch.object(telegram_poster.config, "TELEGRAM_BOT_TOKEN", "123456:ABC-def"), \
             patch.object(telegram_poster.config, "TELEGRAM_CHANNEL", "@canal"), \
             patch.object(telegram_poster.requests, "post", side_effect=efeitos) as post:
            try:
                acao()
                erro = None
            except RuntimeError as falha:
                erro = falha
        return post.call_count, erro

    def test_resposta_perdida_nao_gera_mensagem_repetida(self):
        acoes = (lambda: telegram_poster.postar(OFERTA, LINK),
                 lambda: telegram_poster.postar_bom_dia("Bom dia"),
                 lambda: telegram_poster.postar_shopee_vip(LINK))
        for acao in acoes:
            chamadas, erro = self.enviar(requests.ReadTimeout("lento"), acao)
            self.assertEqual(1, chamadas)
            self.assertFalse(main._publicacao_recusada(erro))

    def test_falha_antes_do_envio_continua_tentando(self):
        chamadas, erro = self.enviar([sem_conexao(), resposta({"ok": True})],
                                     lambda: telegram_poster.postar(OFERTA, LINK))
        self.assertEqual((2, None), (chamadas, erro))


class FacebookFeedTest(SemEspera):
    def publicar(self, recurso, efeitos):
        with patch.object(facebook, "_endpoint", return_value="https://graph.test/feed"), \
             patch.object(facebook.requests, "post", side_effect=efeitos) as post:
            try:
                return post, facebook._publicar(recurso, {}), None
            except RuntimeError as falha:
                return post, None, falha

    def test_feed_incerto_sai_uma_vez_e_nao_libera_a_reserva(self):
        for efeitos in (requests.ReadTimeout("lento"), [resposta({}, 500)] * 3):
            post, _, erro = self.publicar("feed", efeitos)
            self.assertEqual(1, post.call_count)
            self.assertFalse(main._publicacao_recusada(erro))
            self.assertNotIsInstance(erro, facebook.RespostaFacebookError)

    def test_foto_ainda_nao_publicada_e_limite_seguem_repetindo(self):
        for recurso, status in (("photos", 500), ("feed", 429)):
            post, corpo, _ = self.publicar(recurso, [resposta({}, status), resposta({"id": "1"})])
            self.assertEqual((2, {"id": "1"}), (post.call_count, corpo))


class OrigemShopeeTest(unittest.TestCase):
    def test_cada_canal_aparece_com_o_proprio_nome(self):
        casos = {"x-queda-eletronicos--": "x", "instagram----": "instagram", "reels----": "reels",
                 "carrossel----": "carrossel", "site----": "site", "alerta": "alerta",
                 "Telegram-queda": "telegram", "tb-bsky": "bsky", "extra-x": "outros", "----": "sem_tracking"}
        for utm, canal in casos.items():
            with self.subTest(utm=utm):
                self.assertEqual(canal, shopee._origem_tracking(utm))


if __name__ == "__main__":
    unittest.main()
