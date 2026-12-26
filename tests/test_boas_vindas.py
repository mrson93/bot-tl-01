import unittest
from unittest import mock

import boas_vindas
import buffer_x
import post_fixado


class BoasVindasTest(unittest.TestCase):
    def test_textos_cabem_em_cada_rede(self):
        self.assertLessEqual(len(boas_vindas.TEXTO_TELEGRAM), 1024)
        self.assertLessEqual(len(boas_vindas.TEXTO_BLUESKY), 300)
        self.assertLessEqual(buffer_x._comprimento_x(buffer_x._com_hashtag(boas_vindas.TEXTO_X)), 280)
        self.assertLessEqual(len(boas_vindas.TEXTO_INSTAGRAM), 2200)

    def test_arte_existe_no_tamanho_certo(self):
        from PIL import Image
        with Image.open(boas_vindas.ARTE) as arte:
            self.assertEqual(arte.size, boas_vindas.TAMANHO)
        self.assertLess(boas_vindas.ARTE.stat().st_size, 1_000_000)   # limite do Bluesky

    def test_links_do_bluesky(self):
        uris = [f["features"][0]["uri"] for f in post_fixado.facetas(boas_vindas.TEXTO_BLUESKY)]
        self.assertEqual(uris, [
            "https://t.me/TaBaratoAlertaDePrecoBot?start=bsky", "https://canaltabarato.com.br",
            "https://t.me/CanalTaBarato", "https://bsky.app/profile/canaltabarato.com.br/feed/promocoes-brasil"])

    def _rodar(self, redes, feitas, no_ar=True):
        resposta = mock.Mock(ok=no_ar, headers={"Content-Type": "image/jpeg"})
        with mock.patch.object(boas_vindas, "REDES", redes), \
             mock.patch.object(boas_vindas.requests, "get", return_value=resposta), \
             mock.patch.object(boas_vindas.store, "campanha_enviada", side_effect=lambda d, c, n: n in feitas), \
             mock.patch.object(boas_vindas.store, "marcar_campanha_enviada", side_effect=lambda d, c, n: feitas.add(n)):
            return boas_vindas.executar()

    def test_publica_uma_vez_e_so_repete_a_que_falhou(self):
        feitas = set()
        redes = (("A", lambda: True, mock.Mock(return_value="ok")),
                 ("B", lambda: True, mock.Mock(side_effect=RuntimeError("falhou"))))
        self.assertTrue(self._rodar(redes, feitas))
        self.assertFalse(self._rodar(redes, feitas))
        self.assertEqual((redes[0][2].call_count, redes[1][2].call_count), (1, 2))

    def test_sem_a_arte_no_site_nada_sai(self):
        publicar = mock.Mock()
        self.assertFalse(self._rodar((("A", lambda: True, publicar),), set(), no_ar=False))
        publicar.assert_not_called()

    def test_telegram_fixa_o_novo_e_solta_o_antigo(self):
        chamadas = []

        def canal(metodo, **corpo):
            chamadas.append((metodo, corpo.get("message_id")))
            return {"pinned_message": {"message_id": 7}} if metodo == "getChat" else True
        envio = mock.Mock(json=lambda: {"ok": True, "result": {"message_id": 99}})
        with mock.patch.object(post_fixado, "_canal", side_effect=canal), \
             mock.patch.object(boas_vindas.requests, "post", return_value=envio):
            self.assertIn("fixado", boas_vindas._telegram())
        self.assertEqual(chamadas, [("getChat", None), ("pinChatMessage", 99), ("unpinChatMessage", 7)])

    def test_falha_ao_fixar_nao_vira_erro(self):
        def canal(metodo, **_):
            if metodo == "pinChatMessage":
                raise RuntimeError("sem permissão")
            return {}
        envio = mock.Mock(json=lambda: {"ok": True, "result": {"message_id": 99}})
        with mock.patch.object(post_fixado, "_canal", side_effect=canal), \
             mock.patch.object(boas_vindas.requests, "post", return_value=envio):
            self.assertIn("não consegui fixar", boas_vindas._telegram())


if __name__ == "__main__":
    unittest.main()
