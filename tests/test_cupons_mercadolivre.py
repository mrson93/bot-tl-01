import tempfile
import time
import unittest
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from pathlib import Path
from unittest.mock import Mock, patch

import main
import mercadolivre
import radar_cupons
import store


class CuponsMercadoLivreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patches = [patch.object(store, "_DB", Path(self.tmp.name) / "estado.db"),
                        patch.object(mercadolivre.mercadolivre_api, "pode_publicar", return_value=True),
                        patch.object(mercadolivre.mercadolivre_api.config, "MERCADOLIVRE_AFILIADO_PARAMETROS",
                                     "matt_word=canaltabarato&matt_tool=71195511")]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def test_cupons_da_extensao_viram_vouchers_com_link_de_afiliado_e_melhores_primeiro(self):
        agora = time.time()
        cupons = [
            {"id": "1", "title": "8% OFF Multicategoria", "min_text": "Compra mínima R$ 350",
             "cap_text": "Limite de R$ 60", "min_value": 350, "cap_value": 60, "expires_at": int(agora) + 86400},
            {"id": "2", "title": "20% OFF em LIQUIDA", "min_text": "Sem compra mínima.",
             "cap_text": "Limite de R$ 1.000", "min_value": 0, "cap_value": 1000, "expires_at": int(agora) + 86400},
            {"id": "3", "title": "Vencido", "min_value": 0, "cap_value": 5, "expires_at": int(agora) - 10},
        ]
        with patch.object(mercadolivre.site_publisher, "ler_cupons_mercadolivre", return_value=(agora - 3600, cupons)):
            resultado = mercadolivre.buscar_cupons()
        self.assertEqual(["mercadolivre_cupom_2", "mercadolivre_cupom_1"], [c["id"] for c in resultado])
        primeiro = resultado[0]
        self.assertEqual(("voucher", "", "20% OFF em LIQUIDA"), (primeiro["tipo"], primeiro["codigo"], primeiro["titulo"]))
        self.assertEqual("Sem compra mínima · Limite de R$ 1.000 · ative na página de cupons do Mercado Livre",
                         primeiro["condicao"])
        self.assertTrue(primeiro["destino"].startswith("https://www.mercadolivre.com.br/cupons?"))
        self.assertIn("matt_tool=71195511", primeiro["destino"])

    def test_cupom_traz_a_lista_de_produtos_com_o_nosso_afiliado(self):
        agora = time.time()
        cupons = [{"id": "13305789", "title": "10% OFF Maquininhas", "min_value": 85, "cap_value": 50,
                   "expires_at": int(agora) + 86400,
                   "products_url": "https://lista.mercadolivre.com.br/_Container_13305789?coupon_campaign_id=13305789"}]
        with patch.object(mercadolivre.site_publisher, "ler_cupons_mercadolivre", return_value=(agora, cupons)):
            # Palpite pelo número da campanha (pode abrir vazio): não vira link.
            self.assertIsNone(mercadolivre.buscar_cupons()[0]["produtos"])
            cupons[0]["products_checked"] = True
            cupom = mercadolivre.buscar_cupons()[0]
        self.assertEqual("https://lista.mercadolivre.com.br/_Container_13305789?coupon_campaign_id=13305789"
                         "&matt_word=canaltabarato&matt_tool=71195511", cupom["produtos"])

    def test_cupom_de_digitar_leva_o_codigo(self):
        agora = time.time()
        cupons = [{"id": "14189993", "title": "35% OFF", "min_text": "Sem compra mínima.", "code": "MELIVIP35",
                   "cap_text": "Limite de R$ 500", "min_value": 0, "cap_value": 500, "expires_at": int(agora) + 86400,
                   "products_url": "https://lista.mercadolivre.com.br/_Container_aff-list-75?coupon_campaign_id=14189993"}]
        with patch.object(mercadolivre.site_publisher, "ler_cupons_mercadolivre", return_value=(agora, cupons)):
            cupom = mercadolivre.buscar_cupons()[0]
        self.assertEqual(("MELIVIP35", "code", "Sem compra mínima · Limite de R$ 500"),
                         (cupom["codigo"], cupom["tipo"], cupom["condicao"]))
        self.assertIn("_Container_aff-list-75", cupom["produtos"])

    def test_resumo_so_leva_cupom_que_ainda_esta_na_pagina(self):
        def salvo(numero, titulo, **extra):
            return {"id": f"mercadolivre_cupom_{numero}", "fonte": "Mercado Livre", "codigo": "", "titulo": titulo,
                    "tipo": "voucher", "condicao": "", "destino": "https://www.mercadolivre.com.br/cupons", **extra}
        radar = {"id": "radar_mercadolivre_MELIVIP35", "fonte": "Mercado Livre", "codigo": "MELIVIP35",
                 "titulo": "MELIVIP35", "condicao": "", "destino": "https://canaltabarato.com.br/cupom/x"}
        guardados = [salvo("15058464", "10% OFF IBRAMED"), salvo("14189993", "35% OFF"), radar]
        pagina = [salvo("14189993", "35% OFF", codigo="MELIVIP35", tipo="code", produtos="https://lista.mercadolivre.com.br/_Container_a")]
        with patch.object(main.store, "cupons_ativos", return_value=guardados), \
             patch.object(main.mercadolivre, "buscar_cupons", return_value=pagina):
            valendo = main.cupons_valendo(time.time(), 5)
        self.assertEqual([("mercadolivre_cupom_14189993", "MELIVIP35")], [(c["id"], c["codigo"]) for c in valendo])
        self.assertTrue(valendo[0]["produtos"].endswith("_Container_a"))
        with patch.object(main.store, "cupons_ativos", return_value=guardados), \
             patch.object(main.mercadolivre, "buscar_cupons", side_effect=RuntimeError("fora do ar")):
            self.assertEqual([radar["id"]], [c["id"] for c in main.cupons_valendo(time.time(), 5)])

    def test_copia_de_cupons_velha_e_ignorada(self):
        with patch.object(mercadolivre.site_publisher, "ler_cupons_mercadolivre",
                          return_value=(time.time() - 30 * 3600, [{"id": "1", "title": "X OFF"}])):
            self.assertEqual([], mercadolivre.buscar_cupons())

    def test_alertas_de_cupom_respeitam_o_teto_do_dia(self):
        canal = Mock(NOME="Telegram", TRACKING_ID="")
        cupons = [{"id": f"mercadolivre_cupom_{i}", "fonte": "Mercado Livre", "codigo": "", "titulo": f"{i}% OFF",
                   "tipo": "voucher", "condicao": "", "destino": "https://www.mercadolivre.com.br/cupons",
                   "_fonte_obj": mercadolivre} for i in range(5)]
        with patch.object(main.config, "CUPOM_ALERTA_SEPARADO", True), \
             patch.object(main.config, "CUPOM_ALERTAS_POR_RODADA", 1), \
             patch.object(main.config, "CUPOM_ALERTAS_POR_DIA", 2), \
             patch.object(main.site_publisher, "esta_configurado", return_value=False), \
             patch.object(main, "canais_ativos", return_value=[canal]):
            for _ in range(4):
                main.publicar_cupons(cupons)
        self.assertEqual(2, canal.postar_cupom.call_count)


class CupomEncerradoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = patch.object(store, "_DB", Path(self.tmp.name) / "estado.db")
        self.p.start()

    def tearDown(self):
        self.p.stop()
        self.tmp.cleanup()

    def _publicar(self, cid, expira=None):
        store.salvar_cupom({"id": cid, "fonte": "Mercado Livre", "codigo": "", "titulo": "20% OFF em LIQUIDA",
                            "tipo": "voucher", "condicao": "", "destino": "https://www.mercadolivre.com.br/cupons",
                            "ativo_em": None, "expira_em": expira})
        store.registrar_mensagem_cupom(cid, "Telegram", 555)
        store.registrar_mensagem_cupom(cid, "Site")

    def test_cupom_que_sumiu_da_pagina_vira_encerrado_no_telegram_e_no_site(self):
        self._publicar("mercadolivre_cupom_1")
        self._publicar("mercadolivre_cupom_2")
        ainda = [{"id": "mercadolivre_cupom_2", "fonte": "Mercado Livre"}]
        with patch.object(main.telegram_poster, "encerrar_cupom") as editar, \
             patch.object(main.site_publisher, "esta_configurado", return_value=True), \
             patch.object(main.site_publisher, "encerrar_cupom") as site:
            self.assertEqual(2, main.encerrar_cupons(ainda))
            self.assertEqual(0, main.encerrar_cupons(ainda))      # já avisado: não repete
        self.assertEqual("mercadolivre_cupom_1", editar.call_args.args[0]["id"])
        self.assertEqual("555", str(editar.call_args.args[1]))
        site.assert_called_once_with("mercadolivre_cupom_1")

    def test_sem_copia_do_mercado_livre_so_encerra_os_vencidos(self):
        self._publicar("mercadolivre_cupom_1")
        self._publicar("mercadolivre_cupom_3", expira=int(time.time()) - 60)
        with patch.object(main.telegram_poster, "encerrar_cupom") as editar, \
             patch.object(main.site_publisher, "esta_configurado", return_value=True), \
             patch.object(main.site_publisher, "encerrar_cupom"):
            main.encerrar_cupons([])                               # cópia não veio: não dá para dizer que sumiu
        self.assertEqual(["mercadolivre_cupom_3"], [c.args[0]["id"] for c in editar.call_args_list])

    def test_mensagem_do_telegram_fica_encerrada_e_sem_botao(self):
        resposta = Mock()
        resposta.json.return_value = {"ok": True}
        with patch.object(main.telegram_poster.requests, "post", return_value=resposta) as post, \
             patch.object(main.telegram_poster.config, "TELEGRAM_BOT_TOKEN", "t"), \
             patch.object(main.telegram_poster.config, "TELEGRAM_CHANNEL", "@canal"):
            main.telegram_poster.encerrar_cupom({"fonte": "Mercado Livre", "titulo": "20% OFF em LIQUIDA"}, "555")
        corpo = post.call_args.kwargs["json"]
        self.assertTrue(post.call_args.args[0].endswith("/editMessageCaption"))
        self.assertEqual((555, []), (corpo["message_id"], corpo["reply_markup"]["inline_keyboard"]))
        self.assertIn("CUPOM ENCERRADO · MERCADO LIVRE", corpo["caption"])
        self.assertIn("<s>20% OFF em LIQUIDA</s>", corpo["caption"])


class CanalDeCuponsTest(unittest.TestCase):
    def _postar(self, cupom):
        resposta = Mock()
        resposta.json.return_value = {"ok": True, "result": {"message_id": 77}}
        with patch.object(main.telegram_poster.requests, "post", return_value=resposta) as post, \
             patch.object(main.telegram_poster.config, "TELEGRAM_BOT_TOKEN", "t"), \
             patch.object(main.telegram_poster.config, "TELEGRAM_CHANNEL", "@CanalTaBarato"), \
             patch.object(main.telegram_poster.config, "TELEGRAM_CANAL_CUPONS", "@CanalTaBaratoCupons"):
            mensagem = main.telegram_poster.postar_cupom(cupom, "https://s.shopee.com.br/x")
        self.assertTrue(post.call_args_list[0].args[0].endswith("/sendPhoto"))
        corpo = dict(post.call_args_list[0].kwargs["json"])
        corpo["text"] = corpo.get("caption")
        return mensagem, corpo

    def test_cupom_com_codigo_vai_para_o_canal_de_cupons_com_copiar_e_ativar(self):
        mensagem, corpo = self._postar({"fonte": "Shopee", "codigo": "BLACK20", "titulo": "R$ 20 OFF"})
        self.assertEqual(77, mensagem)
        self.assertEqual("@CanalTaBaratoCupons", corpo["chat_id"])
        self.assertEqual("https://canaltabarato.com.br/img/cupom-shopee.jpg", corpo["photo"])
        self.assertEqual([[{"text": "📋 Copiar código", "copy_text": {"text": "BLACK20"}}],
                          [{"text": "🛒 Ativar na loja", "url": "https://s.shopee.com.br/x"}]],
                         corpo["reply_markup"]["inline_keyboard"])

    def test_voucher_sem_codigo_tem_so_o_botao_de_ativar(self):
        _, corpo = self._postar({"fonte": "Mercado Livre", "codigo": "", "titulo": "20% OFF em LIQUIDA"})
        self.assertEqual([[{"text": "✅ Ativar cupom", "url": "https://s.shopee.com.br/x"}]],
                         corpo["reply_markup"]["inline_keyboard"])
        self.assertIn("🎟 <b>CUPOM DISPONÍVEL · MERCADO LIVRE</b>", corpo["text"])
        self.assertIn("🏷 <b>20% OFF em LIQUIDA</b>", corpo["text"])
        self.assertIn("✅ Não precisa de código:", corpo["text"])
        self.assertIn("2️⃣ Na página de cupons, toque em Aplicar neste cupom", corpo["text"])

    def test_convite_diario_no_canal_de_ofertas(self):
        treze = datetime(2026, 11, 27, 20, 5, tzinfo=main.FUSO_BRASILIA)
        resposta = Mock()
        resposta.json.return_value = {"ok": True}
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(store, "_DB", Path(tmp) / "estado.db"), \
             patch.object(main.telegram_poster, "esta_configurada", return_value=True), \
             patch.object(main.config, "TELEGRAM_CANAL_CUPONS", "@CanalTaBaratoCupons"), \
             patch.object(main.requests, "post", return_value=resposta) as post:
            self.assertFalse(main.enviar_convite_cupons_se_preciso(treze.replace(hour=13)))  # só à noite
            for i in range(3):
                store.salvar_cupom({"id": f"c{i}", "fonte": "Shopee", "codigo": f"A{i}", "titulo": "R$ 10 OFF",
                                    "tipo": "codigo", "condicao": "", "destino": "https://s.shopee.com.br/x"})
            self.assertTrue(main.enviar_convite_cupons_se_preciso(treze))
            self.assertFalse(main.enviar_convite_cupons_se_preciso(treze))          # uma vez por dia
            self.assertFalse(main.enviar_convite_cupons_se_preciso(treze.replace(hour=15)))
        botao = post.call_args.kwargs["json"]["reply_markup"]["inline_keyboard"][0][0]
        self.assertIn("<b>3 cupons ativos</b>", post.call_args.kwargs["json"]["text"])
        self.assertEqual("https://t.me/CanalTaBaratoCupons", botao["url"])


class PaginasDeCuponsTest(unittest.TestCase):
    def test_links_de_afiliado_das_paginas_de_cupons_sem_perfil(self):
        import site_publisher
        with patch("shopee.gerar_link", return_value="https://s.shopee.com.br/cupons") as shopee, \
             patch.object(site_publisher.config, "AMAZON_TAGS_CANAIS", {"telegram": "canaltb-telegram-20", "site": "canaltb-site-20"}), \
             patch.object(site_publisher.config, "SITE_TRACKING_ID", "site"), \
             patch.object(mercadolivre.mercadolivre_api.config, "MERCADOLIVRE_AFILIADO_PARAMETROS",
                          "matt_word=canaltabarato&matt_tool=71195511"), \
             patch.object(site_publisher, "publicar_assinatura") as publicar:
            self.assertEqual(["Shopee", "Mercado Livre", "Amazon"], site_publisher.publicar_paginas_cupons())
        self.assertEqual("https://shopee.com.br/m/cupom-de-desconto", shopee.call_args.args[0])
        links = {c.args[0]: c.args[1] for c in publicar.call_args_list}
        self.assertEqual("https://s.shopee.com.br/cupons", links["Cupons Shopee"])
        self.assertEqual("https://www.mercadolivre.com.br/cupons?matt_word=canaltabarato&matt_tool=71195511",
                         links["Cupons Mercado Livre"])
        # Página da campanha de Natal/12.12, também com o código de afiliado.
        self.assertEqual("https://www.mercadolivre.com.br/natal?matt_word=canaltabarato&matt_tool=71195511",
                         links["Cupons Mercado Livre Natal"])
        self.assertEqual("https://www.amazon.com.br/cupons?tag=canaltb-site-20", links["Cupons Amazon"])
        # Uma página de cupons da Shopee por canal (o link curto não troca o sub_id).
        self.assertEqual({"telegram", "bsky", "x", "facebook", "instagram", "site", "alerta"},
                         {c.args[0].removeprefix("Cupons Shopee ") for c in publicar.call_args_list
                          if c.args[0].startswith("Cupons Shopee ")})
        self.assertIn(("https://shopee.com.br/m/cupom-de-desconto", "bsky", ["cupons"]),
                      [c.args for c in shopee.call_args_list])
        for link in links.values():
            self.assertNotIn("social", link)
            self.assertNotIn("/shop/", link)


class CuponsNasRedesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = patch.object(store, "_DB", Path(self.tmp.name) / "estado.db")
        self.p.start()

    def tearDown(self):
        self.p.stop()
        self.tmp.cleanup()

    def test_linhas_fixas_do_cupom(self):
        ml = {"condicao": "Compra mínima R$ 2.699 · Limite de R$ 200 · ative na página de cupons do Mercado Livre"}
        self.assertEqual(["🛒 Compra mínima R$ 2.699", "🔝 Desconto máximo R$ 200"], main.telegram_poster.linhas_do_cupom(ml))
        radar = {"condicao": "R$ 200 OFF · compra mínima R$ 500 · Só no cartão Mercado Pago"}
        self.assertEqual(["💸 R$ 200 OFF", "🛒 Compra mínima R$ 500", "💳 Só no cartão Mercado Pago"],
                         main.telegram_poster.linhas_do_cupom(radar))
        texto = main.telegram_poster.texto_cupom({"fonte": "Shopee", "codigo": "BLACK20", "titulo": "BLACK20",
                                                  "condicao": "15% OFF · máximo R$ 60"}, html_ok=False)
        self.assertEqual("🎟 CUPOM DISPONÍVEL · SHOPEE\n\n🔑 Código: BLACK20\n💸 15% OFF\n🔝 Desconto máximo R$ 60\n\n"
                         "👉 Copie o código e use no carrinho.", texto)

    def test_cupons_do_radar_vao_so_para_as_redes_bluesky_sem_teto(self):
        agora = int(time.time())
        resposta = Mock(status_code=200)
        resposta.json.return_value = {"coupons": [
            {"id": "radar_shopee_BLACK20", "source": "Shopee", "code": "BLACK20", "condition": "R$ 20 OFF",
             "published_at": agora - 600, "expires_at": agora + 3600},
            {"id": "radar_shopee_VELHO", "source": "Shopee", "code": "VELHO", "published_at": agora - 13 * 3600},
            {"id": "mercadolivre_cupom_1", "source": "Mercado Livre", "published_at": agora}]}
        with patch.object(main.requests, "get", return_value=resposta), \
             patch.object(main.site_publisher, "_api_path", side_effect=lambda c: "https://canaltabarato.com.br" + c):
            radar = main.cupons_do_radar(agora)
        self.assertEqual(["radar_shopee_BLACK20"], [c["id"] for c in radar])
        self.assertEqual("https://canaltabarato.com.br/cupom/radar_shopee_BLACK20", radar[0]["destino"])
        telegram, bluesky = Mock(NOME="Telegram", TRACKING_ID=""), Mock(NOME="Bluesky", TRACKING_ID="")
        x, face = Mock(NOME="X", TRACKING_ID="x"), Mock(NOME="Facebook", TRACKING_ID="")
        outros = [dict(radar[0], id=f"radar_shopee_X{i}", codigo=f"X{i}") for i in range(9)]
        with patch.object(main.config, "CUPOM_ALERTA_SEPARADO", True), \
             patch.object(main.config, "CUPOM_ALERTAS_POR_RODADA", 1), \
             patch.object(main.config, "CUPOM_BLUESKY_POR_RODADA", 3), \
             patch.object(main.config, "CUPOM_REDES_POR_DIA", 2), \
             patch.object(main.config, "CUPOM_REDES_RESUMO", {"X", "Facebook"}), \
             patch.object(main.site_publisher, "esta_configurado", return_value=True), \
             patch.object(main.site_publisher, "publicar_cupom") as site, \
             patch.object(main, "canais_ativos", return_value=[telegram, bluesky, x, face]):
            main.publicar_cupons(radar + outros)
            self.assertEqual(3, bluesky.postar_cupom.call_count)   # até 3 por rodada
            for _ in range(4):
                main.publicar_cupons(radar + outros)
        telegram.postar_cupom.assert_not_called()      # o Worker já postou no canal de cupons
        site.assert_not_called()                       # e no site
        self.assertEqual(10, bluesky.postar_cupom.call_count)  # Bluesky sem teto por dia
        x.postar_cupom.assert_not_called()             # X e Facebook vão no resumo
        face.postar_cupom.assert_not_called()

    def _publicar_no_x(self, cupons, x, rodadas=1, **config):
        ajustes = {"CUPOM_ALERTA_SEPARADO": True, "CUPOM_ALERTAS_POR_RODADA": 1, "CUPOM_REDES_POR_DIA": 6,
                   "CUPOM_REDES_RESUMO": {"Facebook"}, **config}
        with patch.multiple(main.config, **ajustes), \
             patch.object(main.site_publisher, "esta_configurado", return_value=False), \
             patch.object(main, "CANAIS", [x]):
            noite = main.datetime(2027, 1, 1, 21, 0, tzinfo=main.FUSO_BRASILIA)   # todas as vagas do dia abertas
            return [main.publicar_cupons(cupons, noite) for _ in range(rodadas)]

    @staticmethod
    def _cupom(codigo, **extra):
        return {"id": f"radar_shopee_{codigo}", "fonte": "Shopee", "codigo": codigo, "condicao": "R$ 20 OFF",
                "destino": f"https://canaltabarato.com.br/cupom/radar_shopee_{codigo}",
                "_fonte_obj": main._LinkPronto, "_radar": True, **extra}

    def test_x_recebe_cada_cupom_na_hora_um_por_rodada_e_ate_o_teto_do_dia(self):
        x = Mock(NOME="X", TRACKING_ID="x")
        cupons = [self._cupom(f"C{i}") for i in range(9)]
        self.assertEqual([1, 1, 1, 0], self._publicar_no_x(cupons, x, rodadas=4, CUPOM_REDES_POR_DIA=3))
        self.assertEqual(["C0", "C1", "C2"], [c.args[0]["codigo"] for c in x.postar_cupom.call_args_list])
        self.assertEqual("https://canaltabarato.com.br/cupom/radar_shopee_C0?c=x", x.postar_cupom.call_args_list[0].args[1])

    def test_sem_vaga_no_x_o_cupom_espera_sem_contar_como_falha(self):
        x = Mock(NOME="X", TRACKING_ID="x", DUAS_TENTATIVAS=True)
        x.cabe_cupom.return_value = False
        self.assertEqual([0, 0, 0], self._publicar_no_x([self._cupom("C1")], x, rodadas=3))
        x.postar_cupom.assert_not_called()
        x.cabe_cupom.return_value = True
        self.assertEqual([1], self._publicar_no_x([self._cupom("C1")], x))

    def test_cupom_sai_no_x_com_as_cotas_de_ofertas_do_canal_e_do_x_cheias(self):
        """01/01/2027, 11h43: 10 ofertas no canal e 8 no X; o cupom ficou barrado até o meio-dia."""
        import buffer_x
        agora = int(main.time.time())
        with patch.object(main, "CANAIS", [buffer_x]), \
             patch.object(main.turnos, "janela", return_value=("manha", agora - 3600, agora + 3600)), \
             patch.object(store, "posts_entre", return_value=10), \
             patch.object(store, "posts_canal_entre", return_value=8), \
             patch.object(store, "posts_canal_desde", return_value=9), \
             patch.object(buffer_x, "esta_configurada", return_value=True), \
             patch.object(buffer_x, "vagas_reservadas", return_value=0), \
             patch.object(buffer_x.buffer_api, "pode_chamar", return_value=True), \
             patch.object(buffer_x, "postar_cupom") as postar, \
             patch.object(main, "cupons_do_radar", return_value=[self._cupom("C1"), self._cupom("C2")]), \
             patch.object(main.site_publisher, "esta_configurado", return_value=False), \
             patch.object(main.config, "CUPOM_ALERTA_SEPARADO", True), \
             patch.object(main.conferencia, "pedir"), \
             patch.object(main, "publicar_assinaturas_se_preciso", return_value=0):
            self.assertEqual([], main.canais_ativos())       # oferta espera o próximo turno
            self.assertEqual(1, main.rodar_uma_vez())        # cupom não espera
            self.assertEqual("C1", postar.call_args.args[0]["codigo"])

    def test_cupom_recusado_duas_vezes_no_x_nao_gasta_mais_a_cota(self):
        x = Mock(NOME="X", TRACKING_ID="x", DUAS_TENTATIVAS=True)
        x.postar_cupom.side_effect = RuntimeError("recusado")
        self._publicar_no_x([self._cupom("RUIM")], x, rodadas=5)
        self.assertEqual(2, x.postar_cupom.call_count)
        azul = Mock(NOME="Bluesky", TRACKING_ID="")   # as outras redes continuam tentando
        azul.postar_cupom.side_effect = RuntimeError("fora do ar")
        with patch.object(main.config, "BLUESKY_HORARIOS_ATIVO", False):
            self._publicar_no_x([self._cupom("RUIM")], azul, rodadas=5)
        self.assertEqual(5, azul.postar_cupom.call_count)

    def test_cupom_da_meia_noite_chega_as_redes_na_primeira_rodada_do_dia(self):
        oito = int(main.datetime(2027, 1, 1, 8, 0, tzinfo=main.FUSO_BRASILIA).timestamp())
        meia_noite = oito - 8 * 3600
        resposta = Mock(status_code=200)
        resposta.json.return_value = {"coupons": [
            {"id": "radar_shopee_VALE", "source": "Shopee", "code": "VALE", "published_at": meia_noite + 240,
             "expires_at": meia_noite + 15 * 3600},
            {"id": "radar_shopee_ACABOU", "source": "Shopee", "code": "ACABOU", "published_at": meia_noite + 240,
             "expires_at": oito - 60}]}
        with patch.object(main.requests, "get", return_value=resposta), \
             patch.object(main.site_publisher, "_api_path", side_effect=lambda c: "https://canaltabarato.com.br" + c):
            radar = main.cupons_do_radar(oito)
        self.assertEqual(["radar_shopee_VALE"], [c["id"] for c in radar])
        self.assertEqual(meia_noite + 15 * 3600, radar[0]["vale_ate"])
        self.assertNotIn("Válido até", main.telegram_poster.texto_cupom(radar[0]))   # validade estimada não vai no post

    def test_cupom_do_radar_vencido_sai_do_resumo_e_a_validade_estimada_nao_aparece(self):
        agora = int(time.time())
        store.salvar_cupom(self._cupom("VENCIDO", vale_ate=agora - 60), agora)
        store.salvar_cupom(self._cupom("ANTIGO"), agora - 13 * 3600)   # gravado sem validade, antes da correção
        store.salvar_cupom(self._cupom("VALE", vale_ate=agora + 3600), agora)
        store.salvar_cupom({"id": "amazon_1", "fonte": "Amazon", "codigo": "OFICIAL", "expira_em": agora + 90000,
                            "destino": "https://www.amazon.com.br/"}, agora)
        store.salvar_cupom({"id": "amazon_2", "fonte": "Amazon", "codigo": "SEMDATA",
                            "destino": "https://www.amazon.com.br/"}, agora - 40 * 3600)
        with patch.object(main.mercadolivre, "buscar_cupons", return_value=[]):
            valendo = {c["codigo"]: c["expira_em"] for c in main.cupons_valendo(agora)}
        self.assertEqual({"OFICIAL": agora + 90000, "VALE": None, "SEMDATA": None}, valendo)
        self.assertEqual("OFICIAL", next(iter(valendo)))   # a data oficial continua na frente

    def test_resumo_de_cupons_no_x_e_facebook_nas_horas_marcadas(self):
        for i in range(7):
            store.salvar_cupom({"id": f"radar_shopee_C{i}", "fonte": "Shopee", "codigo": f"C{i}",
                                "condicao": "R$ 20 OFF", "destino": "https://canaltabarato.com.br/cupom/x"})
        x = Mock(NOME="X")
        store.registrar_entrega_cupom("radar_shopee_C0", "X", True)   # já saiu antes
        meio_dia = main.datetime(2026, 11, 30, 12, 5, tzinfo=main.FUSO_BRASILIA)
        with patch.object(main.config, "CUPOM_RESUMO_HORAS", [12, 20]), \
             patch.object(main.config, "CUPOM_RESUMO_MAX_ITENS", 5), \
             patch.object(main.config, "CUPOM_REDES_RESUMO", {"X", "Facebook"}), \
             patch.object(main.site_publisher, "_api_path", side_effect=lambda c: "https://canaltabarato.com.br" + c), \
             patch.object(main, "canais_ativos", return_value=[x, Mock(NOME="Bluesky")]):
            self.assertEqual(0, main.enviar_resumo_cupons_redes(meio_dia.replace(hour=13)))
            self.assertEqual(1, main.enviar_resumo_cupons_redes(meio_dia))
            self.assertEqual(0, main.enviar_resumo_cupons_redes(meio_dia))       # uma vez na hora
            self.assertEqual(0, main.enviar_resumo_cupons_redes(meio_dia.replace(hour=20)))  # nada novo
        cupons, link, chave = x.postar_resumo_cupons.call_args.args
        self.assertEqual(5, len(cupons))
        self.assertNotIn("radar_shopee_C0", [c["id"] for c in cupons])
        self.assertEqual(("https://canaltabarato.com.br/cupons", "2026-11-30-12"), (link, chave))
        self.assertFalse(any(store.cupom_pendente(f"radar_shopee_C{i}", "X") for i in range(7)))

    def test_resumo_no_x_cabe_em_280_e_no_facebook_vai_inteiro(self):
        import buffer_x, facebook
        cupons = [{"id": f"c{i}", "fonte": "Mercado Livre", "titulo": f"R$ {i}00 OFF em Smartphones e Celulares",
                   "codigo": "", "condicao": "Compra mínima R$ 1.999 · Limite de R$ 300"} for i in range(1, 6)]
        cupons.append({"id": "s", "fonte": "Shopee", "titulo": "SHOPEE20", "codigo": "SHOPEE20", "condicao": "R$ 20 OFF"})
        with patch.object(buffer_x, "esta_configurada", return_value=True), \
             patch.object(buffer_x, "_chave", return_value="k"), patch.object(buffer_x, "_canal", return_value="c"), \
             patch.object(buffer_x.buffer_api, "publicar_confirmado", side_effect=lambda oid, nome, criar, **k: criar()) as conf, \
             patch.object(buffer_x.buffer_api, "publicar_no_canal") as no_canal:
            buffer_x.postar_resumo_cupons(cupons, "https://canaltabarato.com.br/cupons", "2026-11-30-12")
        texto = no_canal.call_args.args[0]
        self.assertLessEqual(buffer_x._comprimento_x(texto), 280)
        self.assertTrue(texto.startswith("🎟 CUPONS DO MOMENTO\n• Mercado Livre: R$ 100 OFF em Smartphones e Celulares (mín. R$ 1.999)"))
        self.assertTrue(texto.endswith("https://canaltabarato.com.br/cupons" + buffer_x._SUFIXO))
        self.assertEqual("https://canaltabarato.com.br/img/cupom-mercadolivre.jpg", no_canal.call_args.args[2])
        self.assertEqual("resumo_cupons_2026-11-30-12", conf.call_args.args[0])
        with patch.object(facebook.buffer_facebook, "esta_configurado", return_value=True), \
             patch.object(facebook.buffer_facebook, "publicar_confirmado", side_effect=lambda oid, nome, criar: criar()), \
             patch.object(facebook.buffer_facebook, "publicar") as publicar:
            facebook.postar_resumo_cupons(cupons, "https://canaltabarato.com.br/cupons", "2026-11-30-12")
        self.assertIn("• Shopee: R$ 20 OFF · código SHOPEE20", publicar.call_args.args[0])

    def test_x_e_facebook_recebem_o_cupom_em_texto(self):
        import buffer_x, facebook
        cupom = {"id": "radar_shopee_BLACK20", "fonte": "Shopee", "codigo": "BLACK20", "condicao": "R$ 20 OFF"}
        with patch.object(buffer_x, "esta_configurada", return_value=True), \
             patch.object(buffer_x, "_chave", return_value="k"), patch.object(buffer_x, "_canal", return_value="c"), \
             patch.object(buffer_x.buffer_api, "publicar_confirmado", side_effect=lambda oid, nome, criar, **k: criar()), \
             patch.object(buffer_x.buffer_api, "publicar_no_canal") as no_canal:
            buffer_x.postar_cupom(cupom, "https://canaltabarato.com.br/cupom/radar_shopee_BLACK20")
        self.assertEqual("🎟 CUPOM · SHOPEE\n\n🔑 Código: BLACK20\n💸 R$ 20 OFF\n\n⏳ Pode acabar a qualquer momento.\n\n"
                         "👉 Copie o código e compre por aqui:\nhttps://canaltabarato.com.br/cupom/radar_shopee_BLACK20"
                         "\n\n#ofertas #ad", no_canal.call_args.args[0])
        self.assertIsNone(no_canal.call_args.args[1])
        self.assertEqual("https://canaltabarato.com.br/img/cupom-shopee.jpg", no_canal.call_args.args[2])
        with patch.object(facebook.buffer_facebook, "esta_configurado", return_value=True), \
             patch.object(facebook.buffer_facebook, "publicar_confirmado", side_effect=lambda oid, nome, criar: criar()), \
             patch.object(facebook.buffer_facebook, "publicar") as publicar:
            facebook.postar_cupom(cupom, "https://canaltabarato.com.br/cupom/radar_shopee_BLACK20")
        self.assertIn("CUPOM DISPONÍVEL · SHOPEE", publicar.call_args.args[0])


class RadarCuponsTest(unittest.TestCase):
    PAGINA = """
    <div class="tgme_widget_message_text js-message_text">🔥 Shopee: use o cupom <b>BLACK20</b> acima de R$ 99</div>
    <a><time datetime="2026-11-26T15:00:00+00:00"></time></a>
    <div class="tgme_widget_message_text js-message_text">Amazon cupom: PRIME30 · frete grátis hoje</div>
    <a><time datetime="2026-11-26T16:00:00+00:00"></time></a>
    <div class="tgme_widget_message_text js-message_text">Mercado Livre código: VELHO10</div>
    <a><time datetime="2026-11-20T16:00:00+00:00"></time></a>
    """

    def test_extrai_codigos_novos_por_loja_e_ignora_mensagens_antigas(self):
        self.assertEqual(["BLACK20"], radar_cupons.codigos("use o cupom BLACK20 acima de R$ 99"))
        self.assertEqual([], radar_cupons.codigos("cupom de 100 reais OFF hoje"))
        agora = datetime(2026, 11, 26, 18, tzinfo=timezone.utc).timestamp()
        sessao = Mock(get=Mock(return_value=Mock(status_code=200, text=self.PAGINA)))
        achados = radar_cupons.ler_canal("canal_teste", agora, sessao)
        self.assertEqual([("Shopee", "BLACK20"), ("Amazon", "PRIME30")], [(a["loja"], a["codigo"]) for a in achados])
        with self.assertRaises(ValueError):
            radar_cupons.ler_canal("../x", agora, sessao)

    def test_manda_so_os_novos_ao_admin_nas_horas_marcadas(self):
        sessao = Mock(get=Mock(return_value=Mock(status_code=200, text=self.PAGINA)))
        dez_horas = datetime(2026, 11, 26, 13, 5, tzinfo=timezone.utc)       # 10:05 em Brasília
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(store, "_DB", Path(tmp) / "estado.db"), \
             patch.object(radar_cupons.config, "RADAR_CUPONS_CANAIS", ("@canal_teste",)), \
             patch.object(radar_cupons.config, "RADAR_CUPONS_HORAS", [10, 15]), \
             patch.object(radar_cupons.time, "sleep"), \
             patch.object(radar_cupons.monitor, "enviar_mensagem_privada") as enviar:
            self.assertEqual(0, radar_cupons.executar(dez_horas.replace(hour=12), sessao))   # 09:05: fora da hora
            self.assertEqual(2, radar_cupons.executar(dez_horas, sessao))
            self.assertEqual(0, radar_cupons.executar(dez_horas.replace(minute=40), sessao))  # mesma hora
            self.assertEqual(0, radar_cupons.executar(dez_horas.replace(hour=18), sessao))     # 15:05: nada novo
        texto = enviar.call_args.args[0]
        self.assertIn("Shopee · BLACK20 — @canal_teste", texto)
        self.assertIn("/cupom", texto)
        self.assertEqual(1, enviar.call_count)

    def test_modo_a_cada_10_minutos_e_quieto_de_madrugada(self):
        sessao = Mock(get=Mock(return_value=Mock(status_code=200, text=self.PAGINA)))
        base = datetime(2026, 11, 26, 13, 0, tzinfo=timezone.utc)            # 10:00 em Brasília
        from datetime import timedelta
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(store, "_DB", Path(tmp) / "estado.db"), \
             patch.object(radar_cupons.config, "RADAR_CUPONS_CANAIS", ("canal_teste",)), \
             patch.object(radar_cupons.config, "RADAR_CUPONS_INTERVALO_MIN", 10), \
             patch.object(radar_cupons.time, "sleep"), \
             patch.object(radar_cupons.monitor, "enviar_mensagem_privada"):
            self.assertEqual(2, radar_cupons.executar(base, sessao))
            self.assertEqual(1, sessao.get.call_count)
            radar_cupons.executar(base + timedelta(minutes=5), sessao)       # cedo demais
            self.assertEqual(1, sessao.get.call_count)
            radar_cupons.executar(base + timedelta(minutes=10), sessao)
            self.assertEqual(2, sessao.get.call_count)
            radar_cupons.executar(datetime(2026, 11, 27, 5, 0, tzinfo=timezone.utc), sessao)   # 02:00
            self.assertEqual(2, sessao.get.call_count)

    def test_codigos_no_formato_do_ingresso_e_sem_palavras_comuns(self):
        self.assertEqual(["VALEHOJE", "CHEGOUOFF"],
                         radar_cupons.codigos("🎟️ VALEHOJE R$300 OFF acima de R$2299 🎟️ CHEGOUOFF 10% OFF"))
        self.assertEqual([], radar_cupons.codigos("CUPONS!! MERCADO LIVRE Usa logoooooo"))
        self.assertEqual(["L40CTTM249BF"], radar_cupons.codigos("Usa logoooooo: 🎟️ L40CTTM249BF 40% OFF máx R$150"))

    def test_avisa_o_admin_quando_o_canal_diz_que_esgotou(self):
        self.assertEqual(["VALEHOJE"], radar_cupons.esgotados(["VALEHOJE ESGOTOU 😭"], {"VALEHOJE", "OUTRO10"}))
        self.assertEqual([], radar_cupons.esgotados(["Corre que está esgotando: VALEHOJE"], {"VALEHOJE"}))
        pagina2 = self.PAGINA + """
        <div class="tgme_widget_message_text js-message_text">BLACK20 esgotou, galera</div>
        <a><time datetime="2026-11-26T17:00:00+00:00"></time></a>"""
        sessoes = [Mock(get=Mock(return_value=Mock(status_code=200, text=t))) for t in (self.PAGINA, pagina2, pagina2)]
        base = datetime(2026, 11, 26, 13, 0, tzinfo=timezone.utc)
        from datetime import timedelta
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(store, "_DB", Path(tmp) / "estado.db"), \
             patch.object(radar_cupons.config, "RADAR_CUPONS_CANAIS", ("canal_teste",)), \
             patch.object(radar_cupons.config, "RADAR_CUPONS_INTERVALO_MIN", 10), \
             patch.object(radar_cupons.time, "sleep"), \
             patch.object(radar_cupons.monitor, "enviar_mensagem_privada") as enviar:
            radar_cupons.executar(base, sessoes[0])
            radar_cupons.executar(base + timedelta(hours=4, minutes=10), sessoes[1])
            radar_cupons.executar(base + timedelta(hours=4, minutes=20), sessoes[2])   # não repete
        avisos = [c.args[0] for c in enviar.call_args_list if c.args[0].startswith("❌")]
        self.assertEqual(1, len(avisos))
        self.assertIn("BLACK20 (@canal_teste)", avisos[0])

    def test_cupom_de_resgate_do_radar_vai_com_o_desconto_no_titulo(self):
        agora = 1_800_000_000
        resposta = Mock(status_code=200)
        resposta.json.return_value = {"coupons": [
            {"id": "radar_shopee_resgate-30reais-20261224", "source": "Shopee", "code": "", "title": "R$ 30 OFF",
             "kind": "voucher", "condition": "compra mínima R$ 299", "published_at": agora - 60},
            {"id": "lista_mercadolivre_DEZ10", "source": "Mercado Livre", "code": "DEZ10", "title": "DEZ10",
             "condition": "10% OFF", "published_at": agora - 60}]}
        with patch.object(main.requests, "get", return_value=resposta), \
             patch.object(main.site_publisher, "_api_path", side_effect=lambda c: "https://canaltabarato.com.br" + c):
            cupons = main.cupons_do_radar(agora)
        self.assertEqual(1, len(cupons))   # lista grande fica só no canal de cupons e no site
        self.assertEqual(("", "R$ 30 OFF", "voucher", "compra mínima R$ 299"),
                         tuple(cupons[0][c] for c in ("codigo", "titulo", "tipo", "condicao")))

    def test_sem_canais_o_radar_fica_desligado(self):
        with patch.object(radar_cupons.config, "RADAR_CUPONS_CANAIS", ()):
            self.assertEqual(0, radar_cupons.executar())


if __name__ == "__main__":
    unittest.main()


class ResumoComLinkPorCupomTest(unittest.TestCase):
    def test_cada_cupom_tem_o_seu_link_com_afiliado(self):
        import telegram_poster
        cupons = [
            {"id": "mercadolivre_cupom_14034559", "fonte": "Mercado Livre", "codigo": "", "titulo": "20% OFF em Limpeza",
             "condicao": "Compra mínima R$ 50 · Limite de R$ 25 · ative na página de cupons do Mercado Livre",
             "produtos": "https://lista.mercadolivre.com.br/_Container_aff-list-75?coupon_campaign_id=14034559",
             "destino": "https://www.mercadolivre.com.br/cupons"},
            {"id": "radar_shopee_BLACK20", "fonte": "Shopee", "codigo": "BLACK20", "titulo": "BLACK20",
             "condicao": "R$ 20 OFF", "destino": "https://canaltabarato.com.br/cupom/radar_shopee_BLACK20"},
        ]
        with patch.object(main.mercadolivre_api.config, "MERCADOLIVRE_AFILIADO_PARAMETROS",
                          "matt_word=canaltabarato&matt_tool=71195511"), \
             patch.object(main.mercadolivre_api.config, "MERCADOLIVRE_ETIQUETAS_CANAIS", {"telegram": "tbtelegram"}), \
             patch.object(main.telegram_poster, "TRACKING_ID", "telegram"):
            links = {c["id"]: main.link_do_cupom_no_resumo(c) for c in cupons}
            sem_lista = main.link_do_cupom_no_resumo({**cupons[0], "produtos": None})
        self.assertTrue(sem_lista.startswith("https://www.mercadolivre.com.br/cupons?"))
        self.assertIn("matt_word=tbtelegram", sem_lista)
        ml = links["mercadolivre_cupom_14034559"]
        self.assertTrue(ml.startswith("https://lista.mercadolivre.com.br/_Container_aff-list-75?coupon_campaign_id=14034559"))
        self.assertIn("matt_tool=71195511", ml)
        self.assertIn("matt_word=tbtelegram", ml)
        self.assertEqual("https://canaltabarato.com.br/cupom/radar_shopee_BLACK20?c=telegram", links["radar_shopee_BLACK20"])
        resposta = Mock(); resposta.json.return_value = {"ok": True}
        with patch.object(telegram_poster.requests, "post", return_value=resposta) as post, \
             patch.object(telegram_poster.config, "TELEGRAM_CANAL_CUPONS", "@CanalTaBaratoCupons"):
            telegram_poster.postar_resumo_cupons(cupons, links, "https://canaltabarato.com.br/cupons?c=telegram")
        corpo = post.call_args.kwargs["json"]
        self.assertIn('<a href="https://lista.mercadolivre.com.br/_Container_aff-list-75', corpo["text"])
        self.assertTrue(corpo["text"].endswith("🔑 Toque no código para copiar.\n"
                                               "✅ Os outros não têm código: é só ativar na página da loja."))
        self.assertIn("><b>20% OFF</b></a> · Limpeza\nCompra mínima R$ 50 · desconto até R$ 25\n\n", corpo["text"])
        self.assertIn("<b>MERCADO LIVRE</b>\n\n", corpo["text"])   # duas lojas: cada uma com o seu título
        self.assertNotIn("ative na página", corpo["text"])
        self.assertIn("><b>R$ 20 OFF</b></a>\n🔑 Código: <code>BLACK20</code>", corpo["text"])
        self.assertEqual("🎟 Ver todos os cupons", corpo["reply_markup"]["inline_keyboard"][0][0]["text"])

    def _bloco(self, titulo, condicao, **extra):
        import telegram_poster
        return telegram_poster._bloco_resumo_cupom(
            {"id": "x", "fonte": "Mercado Livre", "codigo": "", "titulo": titulo, "condicao": condicao, **extra},
            agora=datetime(2026, 12, 26, 20, tzinfo=ZoneInfo("America/Sao_Paulo"))).split("\n")

    def test_formato_facil_de_ler(self):
        self.assertEqual(["🏷 <b>R$ 350 OFF</b> · Intel Series 3", "Compra mínima R$ 2.899"],
                         self._bloco("R$ 350 OFF Intel Series 3", "Compra mínima R$ 2.899 · Limite de R$ 350"))
        self.assertEqual(["🏷 <b>8% OFF</b> · Supermercado", "Compra mínima R$ 79,90 · desconto até R$ 100"],
                         self._bloco("8% OFF em Supermercado", "Compra mínima R$ 79,9 · Limite de R$ 100"))
        self.assertEqual(["🏷 <b>35% OFF</b>", "Sem compra mínima · desconto até R$ 500"],
                         self._bloco("35% OFF", "Sem compra mínima · Limite de R$ 500"))
        self.assertEqual("🏷 <b>15% OFF</b> · várias categorias", self._bloco("15% OFF Multicategoria", "")[0])
        self.assertEqual("🏷 <b>R$ 40 OFF</b> · Primeira compra", self._bloco("R$ 40 OFF PRIMEIRA COMPRA", "")[0])
        # Uma palavra só em maiúsculas parecia um código para copiar.
        self.assertEqual("🏷 <b>10% OFF</b> · Ibramed", self._bloco("10% OFF IBRAMED", "")[0])
        self.assertEqual("🏷 <b>10% OFF</b> · LG", self._bloco("10% OFF em LG", "")[0])
        self.assertEqual(["🏷 <b>30% OFF</b>", "🔑 Código: <code>GARANTIDO</code>"],
                         self._bloco("30% OFF com GARANTIDO", "", codigo="GARANTIDO"))
        self.assertEqual(["🏷 <b>Frete grátis &amp; mais</b>"], self._bloco("Frete grátis & mais", ""))

    def test_avisa_so_quando_acaba_hoje_ou_amanha(self):
        def fim(dia):
            return int(datetime(2026, 12, dia, 23, 59, tzinfo=ZoneInfo("America/Sao_Paulo")).timestamp())
        self.assertEqual("⏰ Acaba hoje", self._bloco("35% OFF", "", expira_em=fim(26))[-1])
        self.assertEqual("⏰ Acaba amanhã", self._bloco("35% OFF", "", expira_em=fim(27))[-1])
        self.assertEqual(1, len(self._bloco("35% OFF", "", expira_em=fim(31))))

    def test_uma_loja_so_aparece_no_titulo(self):
        import telegram_poster
        cupons = [{"id": str(i), "fonte": "Mercado Livre", "codigo": "", "titulo": f"{i}0% OFF", "condicao": ""} for i in (1, 2)]
        texto = telegram_poster.texto_resumo_cupons(cupons, {"1": "https://lista.mercadolivre.com.br/a?b=1&c=2"})
        self.assertTrue(texto.startswith("🎟 <b>CUPONS ATIVOS · MERCADO LIVRE</b>\n\n🏷 <a href="))
        self.assertIn("?b=1&amp;c=2\"><b>10% OFF</b></a>\n\n🏷 <b>20% OFF</b>\n\n", texto)
        self.assertEqual(1, texto.upper().count("MERCADO LIVRE</B>"))
