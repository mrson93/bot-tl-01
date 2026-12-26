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
            "https://t.me/CanalTaBarato"])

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


    def test_aviso_de_afiliado_fica_na_descricao_e_nao_no_post(self):
        for texto in (boas_vindas.TEXTO_TELEGRAM, boas_vindas.TEXTO_FACEBOOK, boas_vindas.TEXTO_INSTAGRAM,
                      post_fixado.POST_CANAL, post_fixado.POST_CUPONS):
            self.assertNotIn("comissão", texto)
            self.assertEqual(texto, texto.strip())
        for descricao in (post_fixado.DESCRICAO_CANAL, post_fixado.DESCRICAO_CUPONS):
            self.assertIn("Posts com links de afiliado", descricao)
            self.assertLessEqual(len(descricao), 255)

    def test_cada_canal_explica_os_tres_servicos(self):
        for texto, aqui in ((boas_vindas.TEXTO_TELEGRAM, "Ofertas"), (post_fixado.POST_CUPONS, "Cupons"),
                            (post_fixado.POST_CANAL, "Ofertas")):
            self.assertIn(f"<b>{aqui}</b> (você está aqui)", texto)
            self.assertEqual(texto.count("(você está aqui)"), 1)
            for _, _, nome, endereco, explicacao in post_fixado.SERVICOS:
                self.assertIn(explicacao, texto)
                self.assertEqual(f"<b>{nome}</b>: {endereco}" in texto, nome != aqui)

    def _ajustar_canal(self, fixado, ajuste="_ajustar_ofertas", alvo="_canal"):
        chamadas = []

        def canal(metodo, **corpo):
            chamadas.append((metodo, corpo))
            if metodo == "setChatDescription":
                raise RuntimeError("Bad Request: chat description is not modified")
            return {"pinned_message": fixado} if metodo == "getChat" else True
        with mock.patch.object(post_fixado, alvo, side_effect=canal):
            return getattr(boas_vindas, ajuste)(), chamadas

    def test_ajuste_edita_o_fixado_sem_perder_os_botoes(self):
        _, chamadas = self._ajustar_canal({"message_id": 99, "caption": "👋 Bem-vindo ao Tá Barato, agora"})
        self.assertEqual([m for m, _ in chamadas], ["getChat", "setChatDescription", "editMessageCaption"])
        self.assertEqual((chamadas[-1][1]["message_id"], chamadas[-1][1]["reply_markup"]), (99, boas_vindas.BOTOES))
        _, chamadas = self._ajustar_canal({"message_id": 5, "text": "🎟 Bem-vindo ao Tá Barato Cupons"},
                                          "_ajustar_cupons", "_cupons")
        self.assertEqual((chamadas[-1][0], chamadas[-1][1]["text"]), ("editMessageText", post_fixado.POST_CUPONS))

    def test_ajuste_nao_mexe_em_outro_post_fixado(self):
        with self.assertRaises(RuntimeError):
            self._ajustar_canal({"message_id": 99, "text": "Oferta do dia"})

    def _trocar_bluesky(self, texto, resultado="publicado e fixado"):
        respostas = {"app.bsky.actor.profile": {"pinnedPost": {"uri": "at://did:x/app.bsky.feed.post/velho"}},
                     "app.bsky.feed.post": {"text": texto}}

        def ler(url, params=None, **_):
            return mock.Mock(json=lambda: {"value": respostas[params["collection"]]})
        with mock.patch.object(boas_vindas.bluesky, "_sessao", return_value={"accessJwt": "x", "did": "did:x"}), \
             mock.patch.object(boas_vindas.bluesky, "_pds", return_value="https://pds"), \
             mock.patch.object(boas_vindas, "_bluesky", return_value=resultado) as publicar, \
             mock.patch.object(boas_vindas.requests, "get", side_effect=ler), \
             mock.patch.object(boas_vindas.requests, "post", return_value=mock.Mock(ok=True)) as apagar:
            try:
                boas_vindas._trocar_bluesky()
            except RuntimeError:
                pass
            return publicar.call_count, [c.kwargs["json"]["rkey"] for c in apagar.call_args_list]

    def test_bluesky_so_apaga_o_antigo_depois_do_novo_fixado(self):
        self.assertEqual(self._trocar_bluesky("👋 Bem-vindo ao Tá Barato, agora"), (1, ["velho"]))
        self.assertEqual(self._trocar_bluesky("👋 Bem-vindo ao Tá Barato", "publicado (não consegui fixar)"), (1, []))
        self.assertEqual(self._trocar_bluesky("Outro post"), (0, []))


    def test_feed_sai_antes_do_post_novo_e_so_ele_e_apagado(self):
        nomes = [nome for nome, _, _ in boas_vindas.AJUSTES]
        self.assertLess(nomes.index("Feed do Bluesky"), nomes.index("Bluesky"))
        with mock.patch.object(boas_vindas.bluesky, "_sessao", return_value={"accessJwt": "x", "did": "did:x"}), \
             mock.patch.object(boas_vindas.bluesky, "_pds", return_value="https://pds"), \
             mock.patch.object(boas_vindas.requests, "post") as apagar:
            boas_vindas._excluir_feed()
        self.assertEqual(apagar.call_args.kwargs["json"], {
            "repo": "did:x", "collection": "app.bsky.feed.generator", "rkey": "promocoes-brasil"})


if __name__ == "__main__":
    unittest.main()
