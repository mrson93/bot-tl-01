import os
import subprocess
import sys
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

import main


class MainTest(unittest.TestCase):
    def test_lista_curada_nao_repete_mas_retoma_canal_pendente(self):
        import tempfile
        from pathlib import Path
        class Fonte:
            NOME = "Mercado Livre"
            @staticmethod
            def buscar_ofertas():
                return [{"oferta_id": "mercadolivre_MLB1", "fonte": "Mercado Livre",
                         "productName": "Produto útil", "price": 100,
                         "priceDiscountRate": 40, "curadoriaManual": True}]
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(main.store, "_DB", Path(tmp) / "estado.db"), \
             patch.object(main, "canais_ativos", return_value=[
                 unittest.mock.Mock(NOME="Telegram")]), \
             patch.object(main.site_publisher, "esta_configurado", return_value=False), \
             patch.object(main.monitor, "avisar_estoque_lista"):
            main.store.marcar_postada("mercadolivre_MLB1", 100, 40, "Mercado Livre")
            main.store.registrar_entrega("mercadolivre_MLB1", "Telegram", True, 100, "Mercado Livre")
            self.assertEqual([], main.buscar_candidatos(Fonte))
            with patch.object(main, "canais_ativos", return_value=[
                    unittest.mock.Mock(NOME="Telegram"), unittest.mock.Mock(NOME="Facebook")]):
                self.assertEqual(1, len(main.buscar_candidatos(Fonte)))

    def test_item_curado_em_promocao_volta_apos_7_dias_e_sem_desconto_nao(self):
        import tempfile
        import time as _time
        from pathlib import Path
        base = {"fonte": "Amazon", "productName": "Fone Bluetooth", "price": 100,
                "curadoriaManual": True}
        ofertas = [dict(base, oferta_id="amazon_PROMO", priceDiscountRate=30),
                   dict(base, oferta_id="amazon_CHEIO", priceDiscountRate=0)]
        class Fonte:
            NOME = "Amazon"
            @staticmethod
            def buscar_ofertas():
                return [dict(o) for o in ofertas]
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(main.store, "_DB", Path(tmp) / "estado.db"), \
             patch.object(main.config, "DIAS_ANTES_DE_REPETIR", 7), \
             patch.object(main, "canais_ativos", return_value=[
                 unittest.mock.Mock(NOME="Telegram")]), \
             patch.object(main.site_publisher, "esta_configurado", return_value=False), \
             patch.object(main, "cliques_para_repescagem", return_value={"amazon_PROMO": 5, "amazon_CHEIO": 5}), \
             patch.object(main.monitor, "avisar_estoque_lista"):
            for oid in ("amazon_PROMO", "amazon_CHEIO"):
                main.store.marcar_postada(oid, 100, 30, "Amazon", agora=int(_time.time()) - 3 * 86400)
                main.store.registrar_entrega(oid, "Telegram", True, 100, "Amazon")
            self.assertEqual([], main.buscar_candidatos(Fonte))
            for oid in ("amazon_PROMO", "amazon_CHEIO"):
                main.store.marcar_postada(oid, 100, 30, "Amazon", agora=int(_time.time()) - 8 * 86400)
            candidatos = main.buscar_candidatos(Fonte)
        self.assertEqual(["amazon_PROMO"], [c["oferta_id"] for c in candidatos])
        self.assertEqual("repescagem", candidatos[0]["_motivo"])

    def _repescagem(self, cliques, ids=("shopee_1_1", "shopee_1_2", "shopee_1_3")):
        import tempfile
        import time as _time
        from pathlib import Path
        base = {"fonte": "Shopee", "productName": "Produto", "price": 100, "priceDiscountRate": 30,
                "ratingStar": 4.9, "sales": 5000}
        nomes = {"shopee_1_1": "Fone bluetooth", "shopee_1_2": "Panela de pressão", "shopee_1_3": "Tênis corrida"}
        class Fonte:
            NOME = "Shopee"
            @staticmethod
            def buscar_ofertas():
                return [dict(base, oferta_id=oid, productName=nomes[oid]) for oid in ids]
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(main.store, "_DB", Path(tmp) / "estado.db"), \
             patch.object(main.config, "DIAS_ANTES_DE_REPETIR", 7), \
             patch.object(main, "canais_ativos", return_value=[unittest.mock.Mock(NOME="Telegram")]), \
             patch.object(main.site_publisher, "esta_configurado", return_value=False), \
             patch.object(main, "ofertas_mais_clicadas", return_value={}), \
             patch.object(main, "cliques_para_repescagem", return_value=cliques):
            for i, oid in enumerate(ids):
                main.store.marcar_postada(oid, 100, 30, "Shopee", agora=int(_time.time()) - (8 + i) * 86400)
                main.store.registrar_entrega(oid, "Telegram", True, 100, "Shopee")
            candidatos = main.buscar_candidatos(Fonte)
            return main._ordenar_candidatos(candidatos) if candidatos else []

    def test_sem_ineditas_volta_so_quem_teve_cliques_e_as_mais_clicadas_primeiro(self):
        candidatos = self._repescagem({"shopee_1_1": 4, "shopee_1_2": 0, "shopee_1_3": 12})
        self.assertEqual(["shopee_1_3", "shopee_1_1"], [c["oferta_id"] for c in candidatos])
        # Basta 1 clique real.
        um = self._repescagem({"shopee_1_2": 1})
        self.assertEqual(["shopee_1_2"], [c["oferta_id"] for c in um])
        self.assertEqual({"repescagem"}, {c["_motivo"] for c in candidatos})
        self.assertEqual(12, candidatos[0]["_cliques_periodo"])

    def test_sem_saber_os_cliques_nao_reposta(self):
        self.assertEqual([], self._repescagem(None))
        self.assertEqual([], self._repescagem({}))

    def test_cliques_da_repescagem_sao_lidos_uma_vez_por_hora(self):
        import tempfile
        from pathlib import Path
        agora = main.datetime(2026, 11, 25, 12, tzinfo=main.FUSO_BRASILIA)
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(main.store, "_DB", Path(tmp) / "estado.db"), \
             patch.object(main.shortlinks, "esta_configurado", return_value=True), \
             patch.object(main.shortlinks, "resumo_cliques",
                          return_value={"por_oferta": {"shopee_1_1": 7}}) as resumo:
            self.assertEqual({"shopee_1_1": 7}, main.cliques_para_repescagem(agora))
            self.assertEqual({"shopee_1_1": 7}, main.cliques_para_repescagem(agora + main.timedelta(minutes=30)))
            self.assertEqual(1, resumo.call_count)
            inicio, fim = resumo.call_args.args
            # Antes do filtro de robôs (15/11 01:00 UTC) não conta.
            self.assertEqual(main.config.REPESCAGEM_CLIQUES_DESDE, int(inicio.timestamp()))
            resumo.side_effect = RuntimeError("fora do ar")
            self.assertIsNone(main.cliques_para_repescagem(agora + main.timedelta(hours=2)))
        with patch.object(main.shortlinks, "esta_configurado", return_value=False):
            self.assertIsNone(main.cliques_para_repescagem(agora))
        # Depois de 15/12 a janela volta a ser de 30 dias.
        dezembro = main.datetime(2026, 12, 20, 12, tzinfo=main.FUSO_BRASILIA)
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(main.store, "_DB", Path(tmp) / "estado.db"), \
             patch.object(main.shortlinks, "esta_configurado", return_value=True), \
             patch.object(main.shortlinks, "resumo_cliques", return_value={"por_oferta": {}}) as resumo:
            main.cliques_para_repescagem(dezembro)
            inicio, fim = resumo.call_args.args
            self.assertEqual(30, (fim - inicio).days)

    def test_oferta_bem_clicada_volta_uma_vez_no_dia_seguinte(self):
        import tempfile
        import time as _time
        from pathlib import Path
        oferta = {"oferta_id": "shopee_1_2", "fonte": "Shopee", "productName": "Fone",
                  "price": 100, "priceDiscountRate": 50, "sales": 900, "ratingStar": 4.9}
        class Fonte:
            NOME = "Shopee"
            @staticmethod
            def buscar_ofertas():
                return [dict(oferta)]
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(main.store, "_DB", Path(tmp) / "estado.db"), \
             patch.object(main, "canais_ativos", return_value=[
                 unittest.mock.Mock(NOME="Telegram")]), \
             patch.object(main.site_publisher, "esta_configurado", return_value=False), \
             patch.object(main, "ofertas_mais_clicadas", return_value={"shopee_1_2": 7}):
            ontem = int(_time.time()) - 86400
            main.store.marcar_postada("shopee_1_2", 100, 50, "Shopee", agora=ontem)
            main.store.registrar_entrega("shopee_1_2", "Telegram", True, 100, "Shopee", agora=ontem)
            candidatos = main.buscar_candidatos(Fonte)
            self.assertEqual("mais_clicada", candidatos[0]["_motivo"])
            # Preço subiu: não volta.
            oferta["price"] = 120
            self.assertEqual([], main.buscar_candidatos(Fonte))
            oferta["price"] = 100
            # Já repostada por esse motivo: não volta de novo.
            main.store._definir_estado("repost_clicada:shopee_1_2", "2026-11-13")
            self.assertEqual([], main.buscar_candidatos(Fonte))

    def test_item_curado_com_selo_black_friday_volta_pela_regra_normal(self):
        import tempfile
        import time as _time
        from pathlib import Path
        oferta = {"oferta_id": "amazon_B0F9Z2DV83", "fonte": "Amazon",
                  "productName": "Robô aspirador", "price": 500,
                  "priceDiscountRate": 50, "curadoriaManual": True, "blackFriday": True}
        class Fonte:
            NOME = "Amazon"
            @staticmethod
            def buscar_ofertas():
                return [dict(oferta)]
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(main.store, "_DB", Path(tmp) / "estado.db"), \
             patch.object(main, "canais_ativos", return_value=[
                 unittest.mock.Mock(NOME="Telegram")]), \
             patch.object(main.site_publisher, "esta_configurado", return_value=False), \
             patch.object(main, "cliques_para_repescagem", return_value={"amazon_B0F9Z2DV83": 5}), \
             patch.object(main.monitor, "avisar_estoque_lista"):
            antigo = _time.time() - 10 * 86400
            main.store.marcar_postada(oferta["oferta_id"], 500, 50, "Amazon", agora=antigo)
            main.store.registrar_entrega(oferta["oferta_id"], "Telegram", True, 500, "Amazon")
            # Publicado há 10 dias: com o selo, pode sair de novo.
            self.assertEqual(1, len(main.buscar_candidatos(Fonte)))
            main.store.marcar_postada(oferta["oferta_id"], 500, 50, "Amazon")
            # Publicado agora: respeita o intervalo antes de repetir.
            self.assertEqual([], main.buscar_candidatos(Fonte))

    def test_cota_da_tarde_pausa_rodada_sem_bloquear_outros_turnos(self):
        with patch.object(main.turnos, "janela", return_value=("tarde", 100, 200)), \
             patch.object(main.store, "posts_entre", return_value=20), \
             patch.object(main, "fontes_ativas") as fontes, \
             patch.object(main, "sincronizar_shopee_vip_site"), \
             patch.object(main.observabilidade, "evento"):
            self.assertEqual(0, main.rodar_uma_vez())
            fontes.assert_not_called()

    def test_mais_vendido_da_api_ml_vence_item_da_lista(self):
        fonte = type("Fonte", (), {"NOME": "Mercado Livre"})()
        base = {"_fonte_obj": fonte, "_motivo": "inedita", "fonte": "Mercado Livre",
                "price": 80}
        candidatos = [
            dict(base, oferta_id="lista", productName="Café premium", priceDiscountRate=70,
                 categoria="alimentos", curadoriaManual=True),
            dict(base, oferta_id="api_5", productName="Fone bluetooth", priceDiscountRate=20,
                 categoria="eletronicos", _ml_mais_vendido=5),
            dict(base, oferta_id="api_1", productName="Panela elétrica", priceDiscountRate=18,
                 categoria="cozinha", _ml_mais_vendido=1),
            dict(base, oferta_id="pendente", productName="Mochila", priceDiscountRate=10,
                 categoria="moda", _motivo="canal_pendente"),
        ]
        with patch.object(main.store, "ofertas_recentes", return_value=[]), \
             patch.object(main.store, "ofertas_desde", return_value=[]), \
             patch.object(main.store, "posts_por_loja_hoje", return_value={}), \
             patch.object(main.store, "multiplicadores_desempenho", return_value={}):
            ordem = [o["oferta_id"] for o in main._ordenar_candidatos(candidatos)]
        self.assertEqual(["pendente", "api_1", "api_5", "lista"], ordem)

    def test_oferta_prestes_a_acabar_vem_primeiro_em_qualquer_loja(self):
        agora = datetime.now(timezone.utc).timestamp()
        fonte = type("Fonte", (), {"NOME": "Shopee"})()
        base = {"_fonte_obj": fonte, "_motivo": "inedita", "fonte": "Shopee", "price": 80}
        candidatos = [
            dict(base, oferta_id="sem_prazo", productName="Panela", priceDiscountRate=70, categoria="cozinha"),
            dict(base, oferta_id="dois_dias", productName="Fone", priceDiscountRate=30,
                 categoria="eletronicos", expira_em=agora + 40 * 3600),
            dict(base, oferta_id="tres_horas", productName="Mochila", priceDiscountRate=20,
                 categoria="moda", expira_em=agora + 3 * 3600),
            dict(base, oferta_id="vencida", productName="Garrafa", priceDiscountRate=60,
                 categoria="casa", expira_em=agora - 60),
        ]
        with patch.object(main.store, "ofertas_recentes", return_value=[]), \
             patch.object(main.store, "ofertas_desde", return_value=[]), \
             patch.object(main.store, "posts_por_loja_hoje", return_value={}), \
             patch.object(main.store, "multiplicadores_desempenho", return_value={}):
            ordem = [o["oferta_id"] for o in main._ordenar_candidatos(candidatos)]
        self.assertEqual(["tres_horas", "dois_dias"], ordem[:2])
        self.assertEqual(3, main.faixa_urgencia(3 * 3600))
        self.assertEqual(2, main.faixa_urgencia(20 * 3600))
        self.assertEqual(0, main.faixa_urgencia(None))

    def test_oferta_que_acaba_em_6h_fura_divisao_entre_lojas(self):
        agora = datetime.now(timezone.utc).timestamp()
        shopee = type("Fonte", (), {"NOME": "Shopee"})()
        amazon = type("Fonte", (), {"NOME": "Amazon"})()
        fila = [
            {"_fonte_obj": shopee, "fonte": "Shopee", "oferta_id": "s1", "productName": "Panela", "categoria": "cozinha"},
            {"_fonte_obj": amazon, "fonte": "Amazon", "oferta_id": "a1", "productName": "Fone",
             "categoria": "eletronicos", "expira_em": agora + 2 * 3600},
        ]
        with patch.object(main.store, "posts_por_fonte_desde", return_value={"Amazon": 50}), \
             patch.object(main.store, "posts_por_loja_hoje", return_value={}), \
             patch.object(main.store, "marcar_postada"), \
             patch.object(main, "publicar", return_value=1) as publicar, \
             patch.object(main.config, "percentual_loja", side_effect=lambda f: 90 if f == "Shopee" else 10):
            self.assertEqual(1, main._publicar_fila(fila, 1))
        self.assertEqual("a1", publicar.call_args.args[1]["oferta_id"])

    def test_black_friday_fura_divisao_ate_o_teto_da_loja(self):
        shopee = type("Fonte", (), {"NOME": "Shopee"})()
        amazon = type("Fonte", (), {"NOME": "Amazon"})()
        fila = [
            {"_fonte_obj": shopee, "fonte": "Shopee", "oferta_id": "s1", "productName": "Panela", "categoria": "cozinha"},
            {"_fonte_obj": amazon, "fonte": "Amazon", "oferta_id": "a1", "productName": "Fone",
             "categoria": "eletronicos", "blackFriday": True},
        ]
        def rodar(posts_amazon):
            with patch.object(main.store, "posts_por_fonte_desde",
                              return_value={"Amazon": posts_amazon, "Shopee": 60}), \
                 patch.object(main.store, "posts_por_loja_hoje", return_value={}), \
                 patch.object(main.store, "marcar_postada"), \
                 patch.object(main.config, "BLACK_FRIDAY_MAX_PERCENTUAL", 50), \
                 patch.object(main, "publicar", return_value=1) as publicar, \
                 patch.object(main.config, "percentual_loja",
                              side_effect=lambda f: 90 if f == "Shopee" else 10):
                main._publicar_fila([dict(o) for o in fila], 1)
            return publicar.call_args.args[1]["oferta_id"]
        # Amazon com 30 de 90 posts (33%): o selo passa à frente da meta de 10%.
        self.assertEqual("a1", rodar(30))
        # Amazon já com 60 de 120 posts (50%): volta a valer a divisão.
        self.assertEqual("s1", rodar(60))

    def test_lista_curada_prioriza_desconto_e_prazo_oficial(self):
        fonte = type("Fonte", (), {"NOME": "Mercado Livre"})()
        candidatos = [
            {"_fonte_obj": fonte, "_motivo": "inedita", "fonte": "Mercado Livre",
             "oferta_id": "normal", "productName": "Café premium", "price": 80,
             "priceDiscountRate": 80, "categoria": "alimentos"},
            {"_fonte_obj": fonte, "_motivo": "inedita", "fonte": "Mercado Livre",
             "oferta_id": "urgente", "productName": "Fone bluetooth", "price": 90,
             "priceDiscountRate": 40, "categoria": "eletronicos",
             "expira_em": datetime.now(timezone.utc).timestamp() + 3600},
        ]
        with patch.object(main.store, "ofertas_recentes", return_value=[]), \
             patch.object(main.store, "ofertas_desde", return_value=[]), \
             patch.object(main.store, "posts_por_loja_hoje", return_value={}), \
             patch.object(main.store, "multiplicadores_desempenho", return_value={}):
            self.assertEqual("urgente", main._ordenar_candidatos(candidatos)[0]["oferta_id"])
            del candidatos[1]["expira_em"]
            self.assertEqual("normal", main._ordenar_candidatos(candidatos)[0]["oferta_id"])

    def test_sucesso_parcial_nao_envia_notificacao_privada_e_site_nao_duplica(self):
        import tempfile
        from pathlib import Path
        fonte = unittest.mock.Mock(NOME="Shopee")
        fonte.gerar_link.return_value = "https://oferta.test/link"
        telegram = unittest.mock.Mock(NOME="Telegram", TRACKING_ID="telegram")
        facebook = unittest.mock.Mock(NOME="Facebook", TRACKING_ID="facebook")
        facebook.postar.side_effect = RuntimeError("limite")
        oferta = {"oferta_id": "produto-1", "productName": "Produto 1",
                  "productUrl": "https://oferta.test/item", "price": 50}
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(main.store, "_DB", Path(tmp) / "estado.db"), \
             patch.object(main, "canais_ativos", return_value=[telegram, facebook]), \
             patch.object(main.site_publisher, "esta_configurado", return_value=True), \
             patch.object(main.site_publisher, "publicar") as site, \
             patch.object(main.shortlinks, "esta_configurado", return_value=False), \
             patch.object(main.monitor, "_enviar_privado") as enviar_privado, \
             patch.object(main.observabilidade, "evento"):
            self.assertEqual(1, main.publicar(fonte, oferta))
            enviar_privado.assert_not_called()
            self.assertEqual(0, main.publicar(fonte, oferta))
            enviar_privado.assert_not_called()
            site.assert_called_once()
            telegram.postar.assert_called_once()
            self.assertEqual(2, facebook.postar.call_count)

    def test_falha_em_todos_os_destinos_envia_um_unico_alerta_privado(self):
        import tempfile
        from pathlib import Path
        fonte = unittest.mock.Mock(NOME="Shopee")
        fonte.gerar_link.return_value = "https://oferta.test/link"
        telegram = unittest.mock.Mock(NOME="Telegram", TRACKING_ID="telegram")
        facebook = unittest.mock.Mock(NOME="Facebook", TRACKING_ID="facebook")
        telegram.postar.side_effect = RuntimeError("indisponível")
        facebook.postar.side_effect = RuntimeError("indisponível")
        oferta = {"oferta_id": "produto-falhou", "productName": "Produto falhou",
                  "productUrl": "https://oferta.test/item", "price": 50}
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(main.store, "_DB", Path(tmp) / "estado.db"), \
             patch.object(main, "canais_ativos", return_value=[telegram, facebook]), \
             patch.object(main.site_publisher, "esta_configurado", return_value=False), \
             patch.object(main.shortlinks, "esta_configurado", return_value=False), \
             patch.object(main.monitor, "_enviar_privado", return_value=True) as enviar, \
             patch.object(main.observabilidade, "evento"):
            self.assertEqual(0, main.publicar(fonte, oferta))
        enviar.assert_called_once()
        self.assertIn("falhou em todos os destinos", enviar.call_args.args[0])

    def test_revalida_preco_imediatamente_antes_de_publicar(self):
        class Fonte:
            NOME = "Mercado Livre"
            VALIDA_ANTES_PUBLICAR = True

            @staticmethod
            def revalidar_oferta(oferta):
                return {**oferta, "price": 79.90, "productName": "Preço atualizado"}

            @staticmethod
            def gerar_link(*args):
                return "https://www.mercadolivre.com.br/produto"

        canal = unittest.mock.Mock(NOME="Telegram", TRACKING_ID="telegram")
        oferta = {"oferta_id": "mercadolivre_MLB1", "price": 99.90,
                  "productName": "Preço anterior", "productUrl": "https://produto.test",
                  "curadoriaManual": True}
        with patch.object(main, "canais_ativos", return_value=[canal]), \
             patch.object(main.store, "canal_pendente", return_value=True), \
             patch.object(main.store, "registrar_entrega") as registrar, \
             patch.object(main.shortlinks, "esta_configurado", return_value=False), \
             patch.object(main.site_publisher, "esta_configurado", return_value=False), \
             patch.object(main.observabilidade, "evento"):
            self.assertEqual(1, main.publicar(Fonte, oferta))

        self.assertEqual(79.90, canal.postar.call_args.args[0]["price"])
        self.assertEqual(79.90, registrar.call_args.args[3])

    def test_nao_publica_oferta_que_nao_esta_mais_vigente(self):
        class Fonte:
            NOME = "Mercado Livre"
            VALIDA_ANTES_PUBLICAR = True

            @staticmethod
            def revalidar_oferta(oferta):
                return None

        oferta = {"oferta_id": "mercadolivre_MLB1", "price": 99.90}
        with patch.object(main, "canais_ativos") as canais, \
             patch.object(main.observabilidade, "evento"):
            self.assertEqual(0, main.publicar(Fonte, oferta))
        canais.assert_not_called()

    def test_teste_real_do_facebook_nao_publica_em_outros_canais(self):
        from unittest.mock import Mock
        fonte = Mock(NOME="Shopee")
        fonte.gerar_link.return_value = "https://shopee.com.br/afiliado"
        oferta = {
            "oferta_id": "teste_buffer", "fonte": "Shopee", "price": 50,
            "productUrl": "https://shopee.com.br/item",
        }
        with patch.object(main.facebook, "esta_configurada", return_value=True), \
             patch.object(main, "FONTES", [fonte]), \
             patch.object(main, "fontes_ativas", return_value=[fonte]), \
             patch.object(main, "buscar_candidatos", return_value=[oferta]), \
             patch.object(main, "_ordenar_candidatos", return_value=[oferta]), \
             patch.object(main.store, "canal_pendente", return_value=True), \
             patch.object(main.store, "registrar_entrega") as registrar, \
             patch.object(main.shortlinks, "esta_configurado", return_value=False), \
             patch.object(main.facebook, "postar") as postar, \
             patch.object(main.observabilidade, "evento"):
            self.assertEqual(1, main.publicar_teste_facebook_real())
        postar.assert_called_once_with(oferta, "https://shopee.com.br/afiliado")
        registrar.assert_called_once_with(
            "teste_buffer", "Facebook", True, 50.0, "Shopee"
        )

    def test_repescagem_publica_novamente_em_canais_com_entrega_antiga(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import Mock
        fonte = Mock(NOME="Shopee")
        fonte.gerar_link.return_value = "https://shopee.com.br/item"
        canal = Mock(NOME="Telegram", TRACKING_ID="telegram")
        oferta = {"oferta_id": "regressao", "price": 50,
                  "productUrl": "https://shopee.com.br/item", "_motivo": "repescagem"}
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(main.store, "_DB", Path(tmp) / "estado.db"), \
             patch.object(main, "canais_ativos", return_value=[canal]), \
             patch.object(main.config, "DIAS_ANTES_DE_REPETIR", 7), \
             patch.object(main.shortlinks, "esta_configurado", return_value=False), \
             patch.object(main.site_publisher, "esta_configurado", return_value=False):
            main.store.registrar_entrega("regressao", "Telegram", True, 50,
                                        agora=int(main.time.time()) - 8 * 86400)
            self.assertEqual(1, main.publicar(fonte, oferta))
            self.assertEqual(0, main.publicar(fonte, oferta))
        canal.postar.assert_called_once()

    def test_atualizacao_catalogo_registra_sucesso_sem_erro_de_telemetria(self):
        with patch.object(main.site_publisher, "esta_configurado", return_value=True), \
             patch.object(main.site_publisher, "atualizar_catalogo",
                          return_value={"consultados": 6, "encontrados": 5}), \
             patch.object(main.observabilidade.store, "registrar_evento") as registrar:
            self.assertEqual(6, main.atualizar_catalogo_site([]))
        self.assertEqual("catalogo_atualizado", registrar.call_args.args[0])

    def test_agendamento_externo_nao_cria_espera_interna_apos_rodada_vazia(self):
        with patch.object(main, "minutos_para_proximo", return_value=0), \
             patch.object(main.store, "definir_proximo_post") as definir:
            agora = datetime(2026, 9, 8, 20, 0, tzinfo=main.FUSO_BRASILIA)
            main.agendar_proxima(tentativa_curta=True, agora=agora)
        definir.assert_called_once_with(int(agora.timestamp()))

    def test_historico_de_vendas_guarda_somente_ofertas_comerciais(self):
        class Fonte:
            NOME = "Shopee"

            @staticmethod
            def buscar_ofertas():
                base = {"fonte": "Shopee", "priceDiscountRate": 40,
                        "ratingStar": 4.8, "sales": 500, "comissao": 0.2,
                        "productName": "Produto útil", "categoria": "outros"}
                return [
                    {**base, "oferta_id": "apta", "price": 100},
                    {**base, "oferta_id": "barata", "price": 1},
                ]

        with patch.object(main, "canais_ativos", return_value=[]), \
             patch.object(main.site_publisher, "esta_configurado", return_value=False), \
             patch.object(main.store, "registrar_vendas_produtos",
                          return_value={}) as registrar, \
             patch.object(main.store, "avaliar_elegibilidade",
                          return_value="inedita"):
            candidatas = main.buscar_candidatos(Fonte)
        self.assertEqual(["apta"], [o["oferta_id"] for o in candidatas])
        registradas = registrar.call_args.args[0]
        self.assertEqual(["apta"], [o["oferta_id"] for o in registradas])

    def test_sincroniza_atalho_de_loja_uma_vez_por_dia(self):
        sincronizados = []
        fonte = type("Fonte", (), {"NOME": "Shopee"})()
        momento = datetime(2026, 9, 6, 10, 0, tzinfo=main.FUSO_BRASILIA)
        with patch.object(main.site_publisher, "esta_configurado", return_value=True), \
             patch.object(main.store, "link_loja_site_sincronizado",
                          side_effect=lambda data, nome: nome == "Shopee" and bool(sincronizados)), \
             patch.object(main.site_publisher, "publicar_paginas_cupons", return_value=[]), \
             patch.object(main.site_publisher, "publicar_loja") as publicar, \
             patch.object(main.store, "marcar_link_loja_site_sincronizado",
                          side_effect=lambda *a: sincronizados.append(a)) as marcar:
            self.assertEqual(1, main.sincronizar_links_lojas_site([fonte], momento))
            self.assertEqual(0, main.sincronizar_links_lojas_site([fonte], momento))
        publicar.assert_called_once_with(fonte)
        marcar.assert_called_once_with("2026-09-06", "Shopee")

    def test_publica_atalho_do_mercado_livre_no_site(self):
        fonte = type("Fonte", (), {"NOME": "Mercado Livre"})()
        momento = datetime(2026, 9, 6, 10, 0, tzinfo=main.FUSO_BRASILIA)
        with patch.object(main.site_publisher, "esta_configurado", return_value=True), \
             patch.object(main.store, "link_loja_site_sincronizado", return_value=False), \
             patch.object(main.site_publisher, "publicar_paginas_cupons", return_value=[]), \
             patch.object(main.site_publisher, "publicar_loja") as publicar, \
             patch.object(main.store, "marcar_link_loja_site_sincronizado"):
            self.assertEqual(1, main.sincronizar_links_lojas_site([fonte], momento))
        publicar.assert_called_once_with(fonte)

    def test_shopee_vip_publica_uma_vez_por_janela_sem_criar_nova_execucao(self):
        manha = datetime(2026, 9, 7, 10, 15, tzinfo=main.FUSO_BRASILIA)
        noite = datetime(2026, 9, 7, 19, 15, tzinfo=main.FUSO_BRASILIA)
        with patch.object(main.config, "SHOPEE_VIP_ATIVO", True), \
             patch.object(main.config, "SHOPEE_VIP_URL", "https://u.shopee.com.br/vip"), \
             patch.object(main.config, "SHOPEE_VIP_DIAS", [0, 2, 5]), \
             patch.object(main.config, "SHOPEE_VIP_HORAS", [10, 11, 19, 20]), \
             patch.object(main.telegram_poster, "esta_configurada", return_value=True), \
             patch.object(main.bluesky, "esta_configurada", return_value=True), \
             patch.object(main.site_publisher, "esta_configurado", return_value=False), \
             patch.object(main.store, "campanha_enviada", return_value=False) as enviada, \
             patch.object(main.store, "marcar_campanha_enviada") as marcar, \
             patch.object(main.telegram_poster, "postar_shopee_vip") as postar, \
             patch.object(main.bluesky, "postar_shopee_vip") as postar_bluesky:
            self.assertTrue(main.publicar_shopee_vip_se_preciso(manha))
            self.assertTrue(main.publicar_shopee_vip_se_preciso(noite))
        self.assertEqual(2, postar.call_count)
        self.assertEqual(2, postar_bluesky.call_count)
        self.assertEqual("shopee_vip_manha", enviada.call_args_list[0].args[1])
        self.assertEqual("Telegram", enviada.call_args_list[0].args[2])
        self.assertEqual("Bluesky", enviada.call_args_list[1].args[2])
        self.assertEqual("shopee_vip_noite", enviada.call_args_list[2].args[1])
        self.assertEqual("shopee_vip_manha", marcar.call_args_list[0].args[1])
        self.assertEqual("Telegram", marcar.call_args_list[0].args[2])
        self.assertEqual("Bluesky", marcar.call_args_list[1].args[2])
        self.assertEqual("shopee_vip_noite", marcar.call_args_list[2].args[1])

    def test_prime_usa_seus_dias_link_e_campanha(self):
        terca = datetime(2026, 11, 3, 12, 15, tzinfo=main.FUSO_BRASILIA)
        quinta = datetime(2026, 11, 5, 20, 15, tzinfo=main.FUSO_BRASILIA)
        with patch.object(main.config, "AMAZON_PRIME_ATIVO", True), \
             patch.object(main.config, "AMAZON_PRIME_TESTE_URL", "https://amzn.to/3UNB0OD"), \
             patch.object(main.config, "AMAZON_PRIME_DIAS", [1]), \
             patch.object(main.config, "AMAZON_PRIME_HORAS", [12]), \
             patch.object(main.telegram_poster, "esta_configurada", return_value=True), \
             patch.object(main.bluesky, "esta_configurada", return_value=False), \
             patch.object(main.site_publisher, "esta_configurado", return_value=False), \
             patch.object(main.store, "campanha_enviada", return_value=False), \
             patch.object(main.store, "marcar_campanha_enviada") as marcar, \
             patch.object(main.telegram_poster, "postar_amazon_prime") as prime:
            self.assertTrue(main.publicar_assinatura_se_preciso("amazon_prime", terca))
            self.assertFalse(main.publicar_assinatura_se_preciso("amazon_prime", quinta))
        prime.assert_called_once()
        self.assertEqual("https://amzn.to/3UNB0OD", prime.call_args.args[0])
        marcar.assert_called_once_with("2026-11-03", "amazon_prime_manha", "Telegram")

    def test_cartao_amazon_sai_nos_seus_dias_com_o_link_do_associado(self):
        quinta = datetime(2026, 11, 19, 20, 15, tzinfo=main.FUSO_BRASILIA)
        terca = datetime(2026, 11, 17, 20, 15, tzinfo=main.FUSO_BRASILIA)
        link = "https://www.amazon.com.br/associadoscartaoamazon?tag=canaltabarato-20"
        with patch.object(main.config, "CARTAO_AMAZON_URL", link), \
             patch.object(main.config, "CARTAO_AMAZON_DIAS", [3]), \
             patch.object(main.config, "CARTAO_AMAZON_HORAS", [20]), \
             patch.object(main.telegram_poster, "esta_configurada", return_value=True), \
             patch.object(main.bluesky, "esta_configurada", return_value=True), \
             patch.object(main.site_publisher, "esta_configurado", return_value=False), \
             patch.object(main.store, "campanha_enviada", return_value=False), \
             patch.object(main.store, "marcar_campanha_enviada") as marcar, \
             patch.object(main.telegram_poster, "postar_cartao_amazon") as telegram, \
             patch.object(main.bluesky, "postar_cartao_amazon") as bluesky:
            self.assertFalse(main.publicar_assinatura_se_preciso("cartao_amazon", terca))
            self.assertTrue(main.publicar_assinatura_se_preciso("cartao_amazon", quinta))
        self.assertEqual(link, telegram.call_args.args[0])
        self.assertEqual(link, bluesky.call_args.args[0])
        marcar.assert_any_call("2026-11-19", "cartao_amazon_noite", "Bluesky")

    def test_config_abre_sem_o_link_do_cartao_e_monta_com_a_tag(self):
        # Com a variável vazia, o config usava a tag antes de criá-la e o bot nem abria.
        ambiente = {**os.environ, "CARTAO_AMAZON_URL": "", "AMAZON_ASSOCIATE_TAG": "teste-20"}
        saida = subprocess.run([sys.executable, "-c", "import config; print(config.CARTAO_AMAZON_URL)"],
                               env=ambiente, capture_output=True, text=True, timeout=30)
        self.assertEqual("https://www.amazon.com.br/associadoscartaoamazon?tag=teste-20",
                         saida.stdout.strip(), saida.stderr)

    def test_textos_do_cartao_amazon_cabem_e_trazem_o_cupom(self):
        link = "https://canaltabarato.com.br/loja/cartao-amazon"
        with patch.object(main.bluesky, "_sessao", return_value={"accessJwt": "x", "did": "d"}), \
             patch.object(main.bluesky.requests, "post") as post:
            post.return_value.status_code = 200
            post.return_value.json.return_value = {"uri": "at://x"}
            main.bluesky.postar_cartao_amazon(link)
        texto = post.call_args.kwargs["json"]["record"]["text"]
        self.assertIn("AFILIADO35", texto)
        self.assertLessEqual(len(texto), 300)
        with patch.object(main.telegram_poster.requests, "post") as post:
            post.return_value.json.return_value = {"ok": True}
            main.telegram_poster.postar_cartao_amazon(link, 1)
        dados = post.call_args.kwargs["json"]
        self.assertIn("<code>AFILIADO35</code>", dados["text"])
        self.assertIn("análise de crédito", dados["text"])
        self.assertEqual(link, dados["reply_markup"]["inline_keyboard"][0][0]["url"])

    def test_claude_pro_so_sai_por_disparo_manual(self):
        link = "https://claude.ai/referral/TESTE"
        with patch.object(main.config, "CLAUDE_PRO_URL", link), \
             patch.object(main.telegram_poster, "esta_configurada", return_value=True), \
             patch.object(main.bluesky, "esta_configurada", return_value=False), \
             patch.object(main.store, "campanha_enviada", return_value=False), \
             patch.object(main.store, "marcar_campanha_enviada"), \
             patch.object(main.telegram_poster.requests, "post") as post:
            post.return_value.json.return_value = {"ok": True}
            self.assertFalse(main.publicar_assinatura_se_preciso("claude_pro"))
            self.assertFalse(post.called)
            self.assertTrue(main.executar_campanha("claude_pro"))
        dados = post.call_args.kwargs["json"]
        self.assertEqual(link, dados["reply_markup"]["inline_keyboard"][0][0]["url"])
        self.assertIn("3 passes", dados["text"])
        with patch.object(main.bluesky, "_sessao", return_value={"accessJwt": "x", "did": "d"}), \
             patch.object(main.bluesky.requests, "post") as post:
            post.return_value.status_code = 200
            main.bluesky.postar_claude_pro(link)
        self.assertLessEqual(len(post.call_args.kwargs["json"]["record"]["text"]), 300)

    def test_convite_dos_alertas_sai_todo_dia_a_noite_so_no_bluesky(self):
        with patch.object(main.telegram_poster, "esta_configurada", return_value=True), \
             patch.object(main.bluesky, "esta_configurada", return_value=True), \
             patch.object(main.store, "campanha_enviada", return_value=False), \
             patch.object(main.store, "marcar_campanha_enviada") as marcar, \
             patch.object(main.bluesky, "postar_convite_alertas") as convite:
            for dia in range(28, 32):
                noite = datetime(2026, 12, dia, 20, 5, tzinfo=main.FUSO_BRASILIA)
                self.assertFalse(main.publicar_assinatura_se_preciso("alerta_bot_bluesky", noite.replace(hour=15)))
                self.assertTrue(main.publicar_assinatura_se_preciso("alerta_bot_bluesky", noite))
        link = "https://t.me/TaBaratoAlertaDePrecoBot?start=bluesky"
        self.assertEqual({link}, {c.args[0] for c in convite.call_args_list})
        self.assertEqual(4, len({c.args[1] % 7 for c in convite.call_args_list}))
        marcar.assert_called_with("2026-12-31", "alerta_bot_bluesky_noite", "Bluesky")
        with patch.object(main.bluesky, "_sessao", return_value={"accessJwt": "x", "did": "d"}), \
             patch.object(main.bluesky.requests, "post") as post:
            post.return_value.status_code = 200
            for variante in range(7):
                main.bluesky.postar_convite_alertas(link, variante)
        textos = [c.kwargs["json"]["record"]["text"] for c in post.call_args_list]
        self.assertEqual(7, len(set(textos)))
        for texto in textos:
            self.assertLessEqual(len(texto), 300)
            self.assertIn("Telegram", texto)
            self.assertIn("rátis", texto)

    def test_bot_de_alertas_sai_terca_e_sexta_a_tarde_so_no_telegram(self):
        terca = datetime(2026, 11, 24, 15, 5, tzinfo=main.FUSO_BRASILIA)
        with patch.object(main.telegram_poster, "esta_configurada", return_value=True), \
             patch.object(main.bluesky, "esta_configurada", return_value=True), \
             patch.object(main.store, "campanha_enviada", return_value=False), \
             patch.object(main.store, "marcar_campanha_enviada"), \
             patch.object(main.telegram_poster, "postar_alerta_bot") as telegram, \
             patch.object(main.bluesky, "postar_alerta_bot") as bsky:
            self.assertFalse(main.publicar_assinatura_se_preciso("alerta_bot", terca.replace(hour=10)))
            self.assertTrue(main.publicar_assinatura_se_preciso("alerta_bot", terca))
        self.assertEqual(telegram.call_args.args[0], "https://t.me/TaBaratoAlertaDePrecoBot?start=canal")
        bsky.assert_not_called()
        with patch.object(main.telegram_poster.requests, "post") as post:
            post.return_value.json.return_value = {"ok": True}
            main.telegram_poster.postar_alerta_bot("https://t.me/TaBaratoAlertaDePrecoBot?start=canal", 1)
        self.assertIn("Mercado Livre", post.call_args.kwargs["json"]["text"])

    def test_convite_do_telegram_sai_so_no_bluesky_sem_atalho_no_site(self):
        domingo = datetime(2026, 11, 8, 19, 10, tzinfo=main.FUSO_BRASILIA)
        with patch.object(main.telegram_poster, "esta_configurada", return_value=True), \
             patch.object(main.bluesky, "esta_configurada", return_value=True), \
             patch.object(main.site_publisher, "esta_configurado", return_value=True), \
             patch.object(main.site_publisher, "publicar_assinatura") as site, \
             patch.object(main.store, "campanha_enviada", return_value=False), \
             patch.object(main.store, "marcar_campanha_enviada") as marcar, \
             patch.object(main.bluesky, "postar_convite_telegram") as bluesky:
            self.assertTrue(main.publicar_assinatura_se_preciso("convite_telegram", domingo))
        site.assert_not_called()
        self.assertEqual("https://t.me/CanalTaBarato", bluesky.call_args.args[0])
        marcar.assert_called_once_with("2026-11-08", "convite_telegram_noite", "Bluesky")

    def test_shopee_vip_espera_quando_ha_alerta_urgente_de_cupom(self):
        momento = datetime(2026, 9, 7, 19, 15, tzinfo=main.FUSO_BRASILIA)
        with patch.object(main.config, "SHOPEE_VIP_ATIVO", True), \
             patch.object(main.config, "SHOPEE_VIP_URL", "https://u.shopee.com.br/vip"), \
             patch.object(main.config, "SHOPEE_VIP_DIAS", [0]), \
             patch.object(main.config, "SHOPEE_VIP_HORAS", [19]), \
             patch.object(main.telegram_poster, "esta_configurada", return_value=True), \
             patch.object(main.bluesky, "esta_configurada", return_value=False), \
             patch.object(main.telegram_poster, "postar_shopee_vip") as postar:
            self.assertFalse(main.publicar_shopee_vip_se_preciso(
                momento, alertas_cupom=1
            ))
        postar.assert_not_called()

    def test_execucao_manual_do_vip_ignora_horario_repeticao_e_alerta(self):
        momento = datetime(2026, 9, 8, 3, 15, tzinfo=main.FUSO_BRASILIA)
        with patch.object(main.config, "SHOPEE_VIP_ATIVO", True), \
             patch.object(main.config, "SHOPEE_VIP_URL", "https://u.shopee.com.br/vip"), \
             patch.object(main.config, "SHOPEE_VIP_DIAS", [0]), \
             patch.object(main.config, "SHOPEE_VIP_HORAS", [19]), \
             patch.object(main.telegram_poster, "esta_configurada", return_value=True), \
             patch.object(main.bluesky, "esta_configurada", return_value=False), \
             patch.object(main.site_publisher, "esta_configurado", return_value=False), \
             patch.object(main.store, "campanha_enviada", return_value=True) as enviada, \
             patch.object(main.store, "marcar_campanha_enviada") as marcar, \
             patch.object(main.telegram_poster, "postar_shopee_vip") as postar:
            self.assertTrue(main.publicar_shopee_vip_se_preciso(
                momento, alertas_cupom=1, forcar=True
            ))
        enviada.assert_not_called()
        postar.assert_called_once()
        marcar.assert_called_once_with("2026-09-08", "shopee_vip_manha", "Telegram")

    def test_falha_do_vip_no_telegram_nao_impede_bluesky(self):
        momento = datetime(2026, 9, 8, 19, 15, tzinfo=main.FUSO_BRASILIA)
        with patch.object(main.config, "SHOPEE_VIP_ATIVO", True), \
             patch.object(main.config, "SHOPEE_VIP_URL", "https://u.shopee.com.br/vip"), \
             patch.object(main.telegram_poster, "esta_configurada", return_value=True), \
             patch.object(main.bluesky, "esta_configurada", return_value=True), \
             patch.object(main.site_publisher, "esta_configurado", return_value=False), \
             patch.object(main.store, "marcar_campanha_enviada") as marcar, \
             patch.object(main.telegram_poster, "postar_shopee_vip",
                          side_effect=RuntimeError("fora")), \
             patch.object(main.bluesky, "postar_shopee_vip") as postar_bluesky:
            self.assertTrue(main.publicar_shopee_vip_se_preciso(
                momento, forcar=True
            ))

        postar_bluesky.assert_called_once()
        marcar.assert_called_once_with("2026-09-08", "shopee_vip_noite", "Bluesky")

    def test_falha_ao_atualizar_catalogo_nao_interrompe_rodada(self):
        with patch.object(main.site_publisher, "esta_configurado", return_value=True), \
             patch.object(main.site_publisher, "atualizar_catalogo",
                          side_effect=RuntimeError("serviço fora")):
            self.assertEqual(0, main.atualizar_catalogo_site([]))

    def test_extrai_apenas_cupom_com_resgate_oficial(self):
        fonte = object()
        ofertas = [
            {"fonte": "AliExpress", "cupom": "APP20", "cupomResgate": True,
             "cupomCondicao": "20 off", "productUrl": "https://oferta.test/cupom",
             "cupomExpiraEm": "2000000000000", "_fonte_obj": fonte},
            {"fonte": "Shopee", "cupom": "NAO_CONFIRMADO", "cupomResgate": False,
             "productUrl": "https://oferta.test", "_fonte_obj": fonte},
        ]
        cupons = main.cupons_oficiais(ofertas)
        self.assertEqual(1, len(cupons))
        self.assertEqual("APP20", cupons[0]["codigo"])
        self.assertEqual(2_000_000_000, cupons[0]["expira_em"])
        self.assertEqual("codigo", cupons[0]["tipo"])

    def test_reune_campanhas_oficiais_sem_interromper_outras_fontes(self):
        class FonteOk:
            NOME = "Shopee"

            @staticmethod
            def buscar_cupons():
                return [{"id": "voucher_1", "codigo": ""}]

        class FonteFalha:
            NOME = "Outra"

            @staticmethod
            def buscar_cupons():
                raise RuntimeError("indisponível")

        self.assertEqual(
            [{"id": "voucher_1", "codigo": ""}],
            main.cupons_das_plataformas([FonteOk, FonteFalha]),
        )

    def test_desconto_maior_vence_variedade_quando_ambas_sao_inéditas(self):
        alta = {"oferta_id": "alta", "fonte": "Shopee", "price": 50,
                "priceDiscountRate": 70, "categoria": "cozinha", "_motivo": "inedita"}
        baixa = {"oferta_id": "baixa", "fonte": "Shopee", "price": 50,
                 "priceDiscountRate": 30, "categoria": "eletronicos", "_motivo": "inedita"}
        with patch.object(main.store, "ofertas_recentes", return_value=[]), \
             patch.object(main.store, "multiplicadores_desempenho", return_value={}):
            ordenadas = main._ordenar_candidatos([baixa, alta])
        self.assertEqual("alta", ordenadas[0]["oferta_id"])

    def test_pico_reserva_primeira_vaga_para_campeao_shopee(self):
        comum = {"oferta_id": "comum", "fonte": "Shopee", "sales": 50000,
                 "priceDiscountRate": 80, "comissao": 0}
        campeao = {"oferta_id": "campeao", "fonte": "Shopee", "sales": 1000,
                   "priceDiscountRate": 35, "comissao": 0,
                   "_shopee_campeao": True, "_vendas_24h": 40,
                   "_vendas_janela": 180}
        with patch.object(main.config, "PICO_PRIORIZA_MAIS_VENDIDOS", True), \
             patch.object(main.config, "HORAS_PICO", [12]):
            fila = main._priorizar_campeao_no_pico(
                [comum, campeao], datetime(2026, 9, 3, 12)
            )
        self.assertEqual(["campeao", "comum"], [o["oferta_id"] for o in fila])

    def test_fora_do_pico_preserva_ordenacao_normal(self):
        fila_original = [
            {"oferta_id": "comum", "fonte": "AliExpress"},
            {"oferta_id": "campeao", "fonte": "Shopee", "_shopee_campeao": True},
        ]
        with patch.object(main.config, "PICO_PRIORIZA_MAIS_VENDIDOS", True), \
             patch.object(main.config, "HORAS_PICO", [12]):
            fila = main._priorizar_campeao_no_pico(
                fila_original, datetime(2026, 9, 3, 10)
            )
        self.assertEqual(fila_original, fila)

    def test_falha_de_publicacao_nao_grava_token_no_historico(self):
        class Fonte:
            NOME = "Shopee"

            @staticmethod
            def gerar_link(*args):
                return "https://oferta.test"

        class Canal:
            NOME = "Telegram"
            TRACKING_ID = ""

            @staticmethod
            def postar(*args):
                raise RuntimeError(
                    "falhou em https://api.telegram.org/bot123456:ABC-def/sendPhoto"
                )

        oferta = {"oferta_id": "x", "productUrl": "https://produto.test", "price": 50}
        with patch.object(main, "canais_ativos", return_value=[Canal]), \
             patch.object(main.store, "canal_pendente", return_value=True), \
             patch.object(main.shortlinks, "esta_configurado", return_value=False), \
             patch.object(main.store, "registrar_entrega") as registrar:
            self.assertEqual(0, main.publicar(Fonte, oferta))
        erro = registrar.call_args.args[5]
        self.assertNotIn("123456:ABC-def", erro)
        self.assertIn("[SEGREDO]", erro)

    def test_falha_sistemica_do_diario_interrompe_sem_tentar_outros_canais(self):
        class Fonte:
            NOME = "Shopee"

            @staticmethod
            def gerar_link(*args):
                return "https://oferta.test"

        primeiro = unittest.mock.Mock(NOME="Telegram", TRACKING_ID="telegram")
        segundo = unittest.mock.Mock(NOME="Bluesky", TRACKING_ID="bsky")
        oferta = {"oferta_id": "x", "productUrl": "https://produto.test",
                  "price": 50}
        with patch.object(main, "canais_ativos", return_value=[primeiro, segundo]), \
             patch.object(main.store, "canal_pendente", return_value=True), \
             patch.object(main.shortlinks, "esta_configurado", return_value=False), \
             patch.object(main.idempotencia, "reservar_oferta",
                          side_effect=main.idempotencia.DiarioRemotoIndisponivel("fora")):
            with self.assertRaisesRegex(main.idempotencia.DiarioRemotoIndisponivel,
                                        "fora"):
                main.publicar(Fonte, oferta)
        primeiro.postar.assert_not_called()
        segundo.postar.assert_not_called()

    def test_canal_que_recusa_libera_a_reserva_e_falha_incerta_nao(self):
        class Fonte:
            NOME = "Shopee"

            @staticmethod
            def gerar_link(*args):
                return "https://oferta.test"

        recusa = unittest.mock.Mock(NOME="X", TRACKING_ID="x")
        recusa.postar.side_effect = RuntimeError("Buffer recusou a publicação (429)")
        incerta = unittest.mock.Mock(NOME="Facebook", TRACKING_ID="facebook")
        incerta.postar.side_effect = RuntimeError(
            "Buffer ficou sem confirmação da publicação")
        oferta = {"oferta_id": "x", "productUrl": "https://produto.test", "price": 50}
        with patch.object(main, "canais_ativos", return_value=[recusa, incerta]), \
             patch.object(main.store, "canal_pendente", return_value=True), \
             patch.object(main.store, "registrar_entrega"), \
             patch.object(main.shortlinks, "esta_configurado", return_value=False), \
             patch.object(main.site_publisher, "esta_configurado", return_value=False), \
             patch.object(main.monitor, "avisar_falha_total_publicacao"), \
             patch.object(main.idempotencia, "reservar_oferta", return_value=True), \
             patch.object(main.idempotencia, "liberar_oferta") as liberar:
            self.assertEqual(0, main.publicar(Fonte, oferta))
        liberar.assert_called_once_with("x", "X", "Shopee")

    def test_buffer_recebe_so_as_melhores_ofertas(self):
        historico = [float(n) for n in range(10, 110, 4)]  # 25 notas: 10..106
        with patch.object(main.store, "notas_publicadas", return_value=historico), \
             patch.object(main.config, "BUFFER_NOTA_PERCENTIL", 60), \
             patch.object(main, "pontuacao", side_effect=lambda o: o["nota"]):
            self.assertTrue(main.merece_buffer({"nota": 80}))
            self.assertFalse(main.merece_buffer({"nota": 40}))
        # Com pouco histórico, ninguém é barrado.
        with patch.object(main.store, "notas_publicadas", return_value=historico[:5]):
            self.assertTrue(main.merece_buffer({"nota": 1}))

    def test_oferta_fraca_nao_vai_para_facebook_e_x(self):
        class Fonte:
            NOME = "Shopee"

            @staticmethod
            def gerar_link(*args):
                return "https://oferta.test"

        telegram = unittest.mock.Mock(NOME="Telegram", TRACKING_ID="telegram")
        x = unittest.mock.Mock(NOME="X", TRACKING_ID="x")
        facebook = unittest.mock.Mock(NOME="Facebook", TRACKING_ID="fb")
        oferta = {"oferta_id": "o1", "productUrl": "https://produto.test",
                  "price": 50, "_buffer": False}
        with patch.object(main, "canais_ativos", return_value=[telegram, facebook, x]), \
             patch.object(main, "_na_lista_do_dia", return_value=False) as lista, \
             patch.object(main.store, "canal_pendente", return_value=True), \
             patch.object(main.store, "registrar_entrega"), \
             patch.object(main.shortlinks, "esta_configurado", return_value=False), \
             patch.object(main.site_publisher, "esta_configurado", return_value=False), \
             patch.object(main.monitor, "avisar_falha_total_publicacao"), \
             patch.object(main.idempotencia, "reservar_oferta", return_value=True):
            self.assertEqual(1, main.publicar(Fonte, oferta))
            x.postar.assert_not_called()
            facebook.postar.assert_not_called()
            # Na lista do dia, vai para o X; o Facebook segue a regra dele.
            lista.return_value = True
            self.assertEqual(2, main.publicar(Fonte, oferta))
        self.assertEqual(2, telegram.postar.call_count)
        x.postar.assert_called_once()
        facebook.postar.assert_not_called()

    def test_falha_do_link_proprio_usa_afiliado_oficial(self):
        class Fonte:
            NOME = "Shopee"

            @staticmethod
            def gerar_link(*args):
                return "https://shope.ee/oficial"

        class Canal:
            NOME = "Telegram"
            TRACKING_ID = "telegram"

            @staticmethod
            def postar(*args):
                return None

        oferta = {"oferta_id": "x", "productUrl": "https://produto.test",
                  "price": 50}
        with patch.object(main, "canais_ativos", return_value=[Canal]), \
             patch.object(main.store, "canal_pendente", return_value=True), \
             patch.object(main.store, "registrar_entrega"), \
             patch.object(main.shortlinks, "esta_configurado", return_value=True), \
             patch.object(main.shortlinks, "criar", side_effect=RuntimeError("fora")), \
             patch.object(Canal, "postar") as postar:
            self.assertEqual(1, main.publicar(Fonte, oferta))
        self.assertEqual("https://shope.ee/oficial", postar.call_args.args[1])

    def test_mercado_livre_nao_usa_encurtador_externo(self):
        class Fonte:
            NOME = "Mercado Livre"

            @staticmethod
            def gerar_link(*args):
                return "https://www.mercadolivre.com.br/produto?matt_tool=71195511"

        class Canal:
            NOME = "Instagram Stories"
            TRACKING_ID = "instagram"

            @staticmethod
            def postar(*args):
                return None

        oferta = {"oferta_id": "mercadolivre_MLB1", "productUrl": "https://produto.test",
                  "price": 50}
        with patch.object(main, "canais_ativos", return_value=[Canal]), \
             patch.object(main.store, "canal_pendente", return_value=True), \
             patch.object(main.store, "registrar_entrega"), \
             patch.object(main.shortlinks, "esta_configurado", return_value=True), \
             patch.object(main.shortlinks, "criar") as criar, \
             patch.object(main.site_publisher, "esta_configurado", return_value=False), \
             patch.object(Canal, "postar") as postar:
            self.assertEqual(1, main.publicar(Fonte, oferta))
        criar.assert_not_called()
        postar.assert_called_once_with(
            oferta, "https://www.mercadolivre.com.br/produto?matt_tool=71195511"
        )

    def test_outras_lojas_continuam_usando_dominio_curto(self):
        class Fonte:
            NOME = "Shopee"

            @staticmethod
            def gerar_link(*args):
                return "https://shopee.com.br/produto"

        canal = unittest.mock.Mock(NOME="Instagram Stories", TRACKING_ID="instagram")
        oferta = {"oferta_id": "shopee_1", "productUrl": "https://produto.test",
                  "price": 50}
        curto = "https://go.canaltabarato.com.br/abcdefgh"
        with patch.object(main, "canais_ativos", return_value=[canal]), \
             patch.object(main.store, "canal_pendente", return_value=True), \
             patch.object(main.store, "registrar_entrega"), \
             patch.object(main.shortlinks, "esta_configurado", return_value=True), \
             patch.object(main.shortlinks, "criar", return_value=curto), \
             patch.object(main.site_publisher, "esta_configurado", return_value=False):
            self.assertEqual(1, main.publicar(Fonte, oferta))
        canal.postar.assert_called_once_with(oferta, curto)

    def test_bom_dia_e_enviado_so_uma_vez(self):
        agora = datetime(2026, 8, 19, 5, 0)
        enviados = set()
        with patch.object(main.telegram_poster, "esta_configurada", return_value=True), \
             patch.object(main.bluesky, "esta_configurada", return_value=True), \
             patch.object(main.store, "bom_dia_enviado", side_effect=lambda data, canal: canal in enviados), \
             patch.object(main.store, "marcar_bom_dia_enviado", side_effect=lambda data, canal: enviados.add(canal)), \
             patch.object(main.telegram_poster, "postar_bom_dia") as postar_telegram, \
             patch.object(main.bluesky, "postar_bom_dia") as postar_bluesky:
            self.assertTrue(main.enviar_bom_dia_se_preciso(agora))
            self.assertFalse(main.enviar_bom_dia_se_preciso(agora))
            postar_telegram.assert_called_once()
            postar_bluesky.assert_called_once()

    def test_bom_dia_conta_como_publicado_se_registro_local_falhar(self):
        with patch.object(main.telegram_poster, "esta_configurada", return_value=True), \
             patch.object(main.bluesky, "esta_configurada", return_value=False), \
             patch.object(main.store, "bom_dia_enviado", return_value=False), \
             patch.object(main.telegram_poster, "postar_bom_dia"), \
             patch.object(main.store, "marcar_bom_dia_enviado",
                          side_effect=RuntimeError("falhou")):
            self.assertTrue(
                main.enviar_bom_dia_se_preciso(datetime(2026, 8, 19, 6, 10))
            )

    def test_falha_em_um_canal_nao_impede_o_outro(self):
        agora = datetime(2026, 8, 19, 6, 10)
        marcados = []
        with patch.object(main.telegram_poster, "esta_configurada", return_value=True), \
             patch.object(main.bluesky, "esta_configurada", return_value=True), \
             patch.object(main.store, "bom_dia_enviado", return_value=False), \
             patch.object(main.store, "marcar_bom_dia_enviado", side_effect=lambda data, canal: marcados.append(canal)), \
             patch.object(main.telegram_poster, "postar_bom_dia", side_effect=RuntimeError("falhou")), \
             patch.object(main.bluesky, "postar_bom_dia") as postar_bluesky:
            self.assertTrue(main.enviar_bom_dia_se_preciso(agora))
            postar_bluesky.assert_called_once()
            self.assertEqual(["Bluesky"], marcados)

    def test_bom_dia_nao_e_enviado_depois_do_meio_dia(self):
        with patch.object(main.telegram_poster, "postar_bom_dia") as postar, \
             patch.object(main.bluesky, "postar_bom_dia") as postar_bluesky:
            self.assertFalse(main.enviar_bom_dia_se_preciso(datetime(2026, 8, 19, 14)))
            postar.assert_not_called()
            postar_bluesky.assert_not_called()

    def test_bom_dia_usa_brasilia_e_nao_e_enviado_antes_das_5(self):
        quatro_e_cinquenta_e_nove_em_brasilia = datetime(
            2026, 8, 19, 7, 59, tzinfo=timezone.utc
        )
        with patch.object(main.telegram_poster, "postar_bom_dia") as postar, \
             patch.object(main.bluesky, "postar_bom_dia") as postar_bluesky:
            self.assertFalse(
                main.enviar_bom_dia_se_preciso(quatro_e_cinquenta_e_nove_em_brasilia)
            )
            postar.assert_not_called()
            postar_bluesky.assert_not_called()

    def test_primeira_oferta_espera_cinco_minutos_apos_bom_dia(self):
        eventos = []
        with patch.object(main.sys, "argv", ["main.py", "--once"]), \
             patch.object(main, "checar", return_value=True), \
             patch.object(main, "dentro_do_horario", return_value=True), \
             patch.object(main.store, "proximo_post", return_value=None), \
             patch.object(main.time, "time", return_value=1_000), \
             patch.object(main, "enviar_bom_dia_se_preciso",
                          side_effect=lambda: eventos.append("bom_dia") or True), \
             patch.object(main.time, "sleep",
                          side_effect=lambda segundos: eventos.append(("espera", segundos))), \
             patch.object(main.relatorio, "enviar_se_devido",
                          side_effect=lambda: eventos.append("relatorio")), \
             patch.object(main, "rodar_uma_vez",
                          side_effect=lambda: eventos.append("oferta") or 1), \
             patch.object(main, "agendar_proxima",
                          side_effect=lambda **kwargs: eventos.append("agendamento")):
            main.main()

        self.assertEqual([
            "bom_dia", ("espera", 300), "oferta", "agendamento", "relatorio"
        ], eventos)

    def test_relatorio_roda_mesmo_quando_proxima_oferta_ainda_nao_venceu(self):
        with patch.object(main.sys, "argv", ["main.py", "--once"]), \
             patch.object(main, "checar", return_value=True), \
             patch.object(main, "dentro_do_horario", return_value=True), \
             patch.object(main.store, "proximo_post", return_value=2_000), \
             patch.object(main.time, "time", return_value=1_000), \
             patch.object(main, "enviar_relatorio_seguro") as enviar, \
             patch.object(main, "rodar_uma_vez") as rodar:
            main.main()

        enviar.assert_called_once_with()
        rodar.assert_not_called()

    def test_comando_relatorio_forca_envio_sem_buscar_ofertas(self):
        with patch.object(main.sys, "argv", ["main.py", "--relatorio"]), \
             patch.object(main, "enviar_relatorio_seguro", return_value=True) as enviar, \
             patch.object(main, "checar") as checar, \
             patch.object(main, "rodar_uma_vez") as rodar:
            main.main()

        enviar.assert_called_once_with(forcar=True)
        checar.assert_not_called()
        rodar.assert_not_called()

    def test_comando_campanha_executa_somente_a_campanha_escolhida(self):
        with patch.object(main.sys, "argv", ["main.py", "--campanha", "shopee_vip"]), \
             patch.object(main, "executar_campanha", return_value=True) as executar, \
             patch.object(main, "checar") as checar, \
             patch.object(main, "rodar_uma_vez") as rodar:
            main.main()

        executar.assert_called_once_with("shopee_vip")
        checar.assert_not_called()
        rodar.assert_not_called()

    def test_intervalo_do_pico_fica_em_15_minutos(self):
        with patch.object(main.config, "MIN_MINUTOS_ENTRE_POSTS", 15), \
             patch.object(main.config, "MAX_MINUTOS_ENTRE_POSTS", 15), \
             patch.object(main.config, "HORAS_PICO", [12]), \
             patch.object(main.random, "randint", return_value=15) as sorteio:
            self.assertEqual(15, main.minutos_para_proximo(datetime(2026, 8, 17, 12)))
            sorteio.assert_called_once_with(15, 15)

    def test_intervalo_fora_do_pico_fica_em_30_minutos(self):
        with patch.object(main.config, "MIN_MINUTOS_FORA_PICO", 30), \
             patch.object(main.config, "MAX_MINUTOS_FORA_PICO", 30), \
             patch.object(main.config, "HORAS_PICO", [12]), \
             patch.object(main.random, "randint", return_value=30) as sorteio:
            self.assertEqual(30, main.minutos_para_proximo(datetime(2026, 8, 17, 15)))
            sorteio.assert_called_once_with(30, 30)

    def test_pontuacao_usa_historico_com_bonus_limitado(self):
        oferta = {"fonte": "Shopee", "oferta_id": "x", "categoria": "ferramentas",
                  "priceDiscountRate": 50, "comissao": 0.1}
        with patch.object(main.store, "multiplicador_desempenho", return_value=1.2), \
             patch.object(main.config, "peso_loja", return_value=1):
            self.assertEqual(66, main.pontuacao(oferta))

    def test_tipo_e_faixa_de_preco_que_ja_venderam_ganham_pontos(self):
        base = {"fonte": "Shopee", "oferta_id": "x", "priceDiscountRate": 50, "comissao": 0}
        with patch.object(main.store, "multiplicador_desempenho", return_value=1), \
             patch.object(main.config, "peso_loja", return_value=1):
            ferramenta_cara = main.pontuacao(dict(base, categoria="ferramentas", price=1500))
            ferramenta_media = main.pontuacao(dict(base, categoria="ferramentas", price=80))
            whey_medio = main.pontuacao(dict(base, categoria="esporte", price=80))
        self.assertEqual(6, ferramenta_media - ferramenta_cara)
        self.assertEqual(10, whey_medio - ferramenta_media)

    def test_nota_alta_e_faixa_que_mais_clica_ganham_pontos(self):
        base = {"fonte": "Amazon", "oferta_id": "x", "priceDiscountRate": 40, "comissao": 0,
                "categoria": "ferramentas", "price": 1500}
        with patch.object(main.store, "multiplicador_desempenho", return_value=1), \
             patch.object(main.config, "peso_loja", return_value=1):
            sem_nota = main.pontuacao(base)
            faixa_clique = main.pontuacao(dict(base, price=300))
            n47 = main.pontuacao(dict(base, ratingStar=4.7))
            n48 = main.pontuacao(dict(base, ratingStar=4.8))
            n44 = main.pontuacao(dict(base, ratingStar=4.4))
        self.assertEqual(6, faixa_clique - sem_nota)
        self.assertAlmostEqual(0.8 + 6, n48 - n47)
        self.assertAlmostEqual(3.2 - 8, n44 - sem_nota)

    def test_pontuacao_respeita_preferencia_moderada_da_loja(self):
        oferta = {"fonte": "Shopee", "oferta_id": "x", "categoria": "ferramentas",
                  "priceDiscountRate": 50, "comissao": 0}
        with patch.object(main.store, "multiplicador_desempenho", return_value=1), \
             patch.object(main.config, "peso_loja", return_value=1.2):
            self.assertEqual(60, main.pontuacao(oferta))

    def test_black_friday_da_amazon_passa_a_frente(self):
        comum = {"fonte": "Amazon", "oferta_id": "a", "priceDiscountRate": 60, "comissao": 0}
        black = {"fonte": "Amazon", "oferta_id": "b", "priceDiscountRate": 20, "comissao": 0,
                 "blackFriday": True}
        with patch.object(main.store, "multiplicador_desempenho", return_value=1), \
             patch.object(main.config, "peso_loja", return_value=1):
            self.assertGreater(main.pontuacao(black), main.pontuacao(comum))

    def test_fonte_desativada_nao_entra_na_consulta(self):
        with patch.object(main.shopee, "esta_configurada", return_value=True), \
             patch.object(main.aliexpress, "esta_configurada", return_value=True), \
             patch.object(main.amazon, "esta_configurada", return_value=False), \
             patch.object(main.config, "loja_ativa",
                          side_effect=lambda nome: nome != "Shopee"):
            self.assertEqual(["AliExpress"], [fonte.NOME for fonte in main.fontes_ativas()])

    def test_relatorio_automatico_pode_ficar_somente_no_controlador(self):
        with patch.object(main.config, "RELATORIO_AUTOMATICO_NA_EXECUCAO", False), \
             patch.object(main.relatorio, "enviar_se_devido") as enviar:
            self.assertFalse(main.enviar_relatorio_seguro())
            enviar.assert_not_called()

    def test_rodada_compara_todas_as_lojas_e_publica_a_melhor(self):
        class Fonte:
            def __init__(self, nome):
                self.NOME = nome

        shopee = Fonte("Shopee")
        ali = Fonte("AliExpress")

        def candidatos(fonte):
            desconto = 40 if fonte.NOME == "Shopee" else 70
            return [{"_fonte_obj": fonte, "_motivo": "inedita",
                     "fonte": fonte.NOME, "oferta_id": fonte.NOME,
                     "productName": fonte.NOME, "price": 50,
                     "priceDiscountRate": desconto, "comissao": 0,
                     "categoria": "outros"}]

        with patch.object(main, "fontes_ativas", return_value=[shopee, ali]), \
             patch.object(main, "buscar_candidatos", side_effect=candidatos), \
             patch.object(main.store, "multiplicadores_desempenho", return_value={}), \
             patch.object(main.store, "ofertas_recentes", return_value=[]), \
             patch.object(main, "publicar", return_value=1) as publicar, \
             patch.object(main.store, "marcar_postada"), \
             patch.object(main.config, "MAX_POSTS_PER_RUN", 1), \
             patch.object(main.config, "peso_loja", return_value=1), \
             patch.object(main.config, "percentual_loja", return_value=0):
            self.assertEqual(1, main.rodar_uma_vez())

        self.assertEqual("AliExpress", publicar.call_args.args[0].NOME)

    def test_percentuais_distribuem_vinte_ofertas_entre_as_quatro_fontes(self):
        from collections import Counter
        fontes = ("Shopee", "Mercado Livre", "Amazon", "AliExpress")
        fila = []
        for fonte_nome in fontes:
            fonte = type("Fonte", (), {"NOME": fonte_nome})()
            for indice in range(20):
                fila.append({"_fonte_obj": fonte, "fonte": fonte_nome,
                             "oferta_id": f"{fonte_nome}-{indice}",
                             "productName": f"Produto {fonte_nome} {indice}",
                             "categoria": "outros"})
        with patch.object(main.store, "posts_por_fonte_desde", return_value={}), \
             patch.object(main.store, "posts_por_loja_hoje", return_value={}), \
             patch.object(main.store, "marcar_postada"), \
             patch.object(main, "publicar", return_value=1) as publicar, \
             patch.object(main.desempenho, "produtos_semelhantes", return_value=False), \
             patch.object(main.config, "DELAY_BETWEEN_POSTS_SECONDS", 0):
            self.assertEqual(20, main._publicar_fila(fila, 20))
        totais = Counter(chamada.args[0].NOME for chamada in publicar.call_args_list)
        self.assertEqual({"Shopee": 6, "Mercado Livre": 6,
                          "Amazon": 5, "AliExpress": 3}, dict(totais))

    def test_apos_tres_posts_da_mesma_fonte_prioriza_outra_disponivel(self):
        shopee = type("Fonte", (), {"NOME": "Shopee"})()
        amazon = type("Fonte", (), {"NOME": "Amazon"})()
        fila = [
            {"_fonte_obj": shopee, "fonte": "Shopee", "oferta_id": "s4",
             "productName": "Oferta Shopee", "categoria": "casa"},
            {"_fonte_obj": amazon, "fonte": "Amazon", "oferta_id": "a1",
             "productName": "Oferta Amazon", "categoria": "eletronicos"},
        ]
        with patch.object(main.store, "sequencia_fonte_recente",
                          return_value=("Shopee", 3)), \
             patch.object(main.store, "posts_por_fonte_desde", return_value={}), \
             patch.object(main.store, "posts_por_loja_hoje", return_value={}), \
             patch.object(main.store, "marcar_postada"), \
             patch.object(main, "publicar", return_value=1) as publicar, \
             patch.object(main.config, "MAX_POSTS_CONSECUTIVOS_FONTE", 3), \
             patch.object(main.config, "percentual_loja",
                          side_effect=lambda fonte: 100 if fonte == "Shopee" else 1):
            self.assertEqual(1, main._publicar_fila(fila, 1))
        self.assertEqual("Amazon", publicar.call_args.args[0].NOME)

    def test_apos_tres_posts_continua_mesma_fonte_se_nao_ha_alternativa(self):
        shopee = type("Fonte", (), {"NOME": "Shopee"})()
        fila = [{"_fonte_obj": shopee, "fonte": "Shopee", "oferta_id": "s4",
                 "productName": "Oferta Shopee", "categoria": "casa"}]
        with patch.object(main.store, "sequencia_fonte_recente",
                          return_value=("Shopee", 3)), \
             patch.object(main.store, "posts_por_fonte_desde", return_value={}), \
             patch.object(main.store, "posts_por_loja_hoje", return_value={}), \
             patch.object(main.store, "marcar_postada"), \
             patch.object(main, "publicar", return_value=1) as publicar, \
             patch.object(main.config, "MAX_POSTS_CONSECUTIVOS_FONTE", 3):
            self.assertEqual(1, main._publicar_fila(fila, 1))
        self.assertEqual("Shopee", publicar.call_args.args[0].NOME)

    def test_categoria_saturada_na_janela_da_lugar_a_outra(self):
        fonte = type("Fonte", (), {"NOME": "Shopee"})()
        fila = [
            {"_fonte_obj": fonte, "fonte": "Shopee", "oferta_id": "celular",
             "productName": "Smartphone premium", "categoria": "eletronicos"},
            {"_fonte_obj": fonte, "fonte": "Shopee", "oferta_id": "panela",
             "productName": "Panela antiaderente", "categoria": "cozinha"},
        ]
        recentes = [
            {"categoria": "eletronicos"}, {"categoria": "casa"},
            {"categoria": "eletronicos"},
        ]
        with patch.object(main.store, "ofertas_recentes", return_value=recentes), \
             patch.object(main.store, "sequencia_fonte_recente", return_value=(None, 0)), \
             patch.object(main.store, "posts_por_fonte_desde", return_value={}), \
             patch.object(main.store, "posts_por_loja_hoje", return_value={}), \
             patch.object(main.store, "marcar_postada"), \
             patch.object(main, "publicar", return_value=1) as publicar, \
             patch.object(main.config, "DIVERSIDADE_JANELA_POSTS", 6), \
             patch.object(main.config, "MAX_POSTS_CATEGORIA_NA_JANELA", 2):
            self.assertEqual(1, main._publicar_fila(fila, 1))
        self.assertEqual("panela", publicar.call_args.args[1]["oferta_id"])

    def _postadas_top(self):
        return [
            {"oferta_id": "shopee_1_2", "fonte": "Shopee", "titulo": "Panela antiaderente 24cm",
             "categoria": "cozinha", "preco": 79.9, "desconto": 50},
            {"oferta_id": "shopee_3_4", "fonte": "Shopee", "titulo": "Frigideira inox",
             "categoria": "cozinha", "preco": 59.9, "desconto": 45},
            {"oferta_id": "mercadolivre_MLB1", "fonte": "Mercado Livre",
             "titulo": "Fone Bluetooth sem fio", "categoria": "eletronicos",
             "preco": 99.0, "desconto": 40},
            {"oferta_id": "amazon_B0X", "fonte": "Amazon", "titulo": "Garrafa térmica",
             "categoria": "casa", "preco": 45.0, "desconto": 0},
        ]

    def test_top_whatsapp_prioriza_categorias_diferentes_e_usa_link_do_site(self):
        with patch.object(main.config, "SITE_PUBLICO_URL", "https://canaltabarato.com.br"), \
             patch.object(main.config, "TELEGRAM_CHANNEL", "@CanalTaBarato"):
            texto = main.montar_top_whatsapp(self._postadas_top(), limite=3)
        self.assertIn("1️⃣ Panela antiaderente 24cm", texto)
        self.assertIn("2️⃣ Fone Bluetooth sem fio", texto)
        self.assertIn("3️⃣ Garrafa térmica", texto)
        self.assertNotIn("Frigideira", texto)
        self.assertIn("https://canaltabarato.com.br/oferta/panela-antiaderente-24cm--shopee_1_2"
                      "?utm_source=whatsapp", texto)
        self.assertIn("https://t.me/CanalTaBarato", texto)
        self.assertIn("50% OFF", texto)
        self.assertEqual("", main.montar_top_whatsapp(self._postadas_top()[:2]))

    def test_top_whatsapp_sai_uma_vez_por_dia_depois_da_hora(self):
        estado = {}
        agora = datetime(2026, 10, 20, 18, 30, tzinfo=main.FUSO_BRASILIA)
        with patch.object(main.config, "TOP_WHATSAPP_ATIVO", True), \
             patch.object(main.config, "TOP_WHATSAPP_HORA", 18), \
             patch.object(main.config, "TELEGRAM_ADMIN_ID", "1"), \
             patch.object(main.site_publisher, "esta_configurado", return_value=True), \
             patch.object(main.store, "melhores_postadas_desde", return_value=self._postadas_top()), \
             patch.object(main.store, "_estado", side_effect=estado.get), \
             patch.object(main.store, "_definir_estado", side_effect=estado.__setitem__), \
             patch.object(main.monitor, "enviar_mensagem_privada") as enviar:
            self.assertFalse(main.enviar_top_whatsapp_se_preciso(agora.replace(hour=17)))
            self.assertTrue(main.enviar_top_whatsapp_se_preciso(agora))
            self.assertFalse(main.enviar_top_whatsapp_se_preciso(agora.replace(hour=21)))
        self.assertEqual(2, enviar.call_count)
        self.assertIn("TOP OFERTAS", enviar.call_args.args[0])

    def test_posts_whatsapp_tem_foto_e_legenda_por_produto(self):
        postadas = [dict(item, imagem=f"https://cf.shopee.com.br/{i}.jpg")
                    for i, item in enumerate(self._postadas_top())]
        with patch.object(main.config, "SITE_PUBLICO_URL", "https://canaltabarato.com.br"), \
             patch.object(main.config, "TELEGRAM_CHANNEL", "@CanalTaBarato"):
            posts = main.montar_posts_whatsapp(postadas, limite=3)
        self.assertEqual(3, len(posts))
        self.assertEqual("https://cf.shopee.com.br/0.jpg", posts[0]["imagem"])
        self.assertIn("*Oferta 1 de 3 de hoje*", posts[0]["legenda"])
        self.assertIn("*Panela antiaderente 24cm*", posts[0]["legenda"])
        self.assertIn("utm_source=whatsapp", posts[0]["legenda"])
        self.assertNotIn("t.me/CanalTaBarato", posts[0]["legenda"])
        self.assertIn("t.me/CanalTaBarato", posts[-1]["legenda"])
        self.assertEqual([], main.montar_posts_whatsapp(self._postadas_top()))

    def test_top_whatsapp_envia_fotos_quando_ha_imagens(self):
        estado = {}
        postadas = [dict(item, imagem=f"https://cf.shopee.com.br/{i}.jpg")
                    for i, item in enumerate(self._postadas_top())]
        agora = datetime(2026, 10, 20, 18, 30, tzinfo=main.FUSO_BRASILIA)
        with patch.object(main.config, "TOP_WHATSAPP_ATIVO", True), \
             patch.object(main.config, "TOP_WHATSAPP_HORA", 18), \
             patch.object(main.config, "TELEGRAM_ADMIN_ID", "1"), \
             patch.object(main.site_publisher, "esta_configurado", return_value=True), \
             patch.object(main.store, "melhores_postadas_desde", return_value=postadas), \
             patch.object(main.store, "_estado", side_effect=estado.get), \
             patch.object(main.store, "_definir_estado", side_effect=estado.__setitem__), \
             patch.object(main.monitor, "enviar_mensagem_privada") as texto, \
             patch.object(main.monitor, "enviar_foto_privada") as foto:
            self.assertTrue(main.enviar_top_whatsapp_se_preciso(agora))
        texto.assert_called_once()
        self.assertEqual(4, foto.call_count)

    def test_tipo_de_falha_da_loja(self):
        import requests
        resposta = requests.Response()
        resposta.status_code = 503
        self.assertEqual("bloqueio", main.tipo_falha_fonte(requests.HTTPError(response=resposta)))
        self.assertEqual("conexao", main.tipo_falha_fonte(requests.ConnectionError("x")))
        self.assertEqual("pagina_mudou", main.tipo_falha_fonte(
            RuntimeError("Nenhuma oferta válida encontrada na lista do Mercado Livre")))
        self.assertEqual("erro", main.tipo_falha_fonte(RuntimeError("outra coisa")))

    def test_diagnostico_amazon_avisa_uma_vez_quando_liberar(self):
        estado = {"amazon_api_status": "recusada"}
        dia1 = datetime(2026, 10, 23, 12, tzinfo=main.FUSO_BRASILIA)
        with patch.object(main.amazon, "credenciais_api_configuradas", return_value=True), \
             patch.object(main.amazon, "diagnosticar_api", return_value=("liberada", "1 produto")), \
             patch.object(main.store, "_estado", side_effect=estado.get), \
             patch.object(main.store, "_definir_estado", side_effect=estado.__setitem__), \
             patch.object(main.monitor, "enviar_mensagem_privada") as avisar:
            self.assertEqual("liberada", main.diagnosticar_amazon_api(dia1))
            self.assertIsNone(main.diagnosticar_amazon_api(dia1))
            self.assertEqual("liberada", main.diagnosticar_amazon_api(dia1.replace(day=24)))
        avisar.assert_called_once()

    def test_campanha_mais_vendido_ml_usa_so_a_api_e_publica_uma(self):
        capturada = {}

        def candidatos(fonte):
            capturada["fonte"] = fonte
            return fonte.buscar_ofertas()

        oferta = {"oferta_id": "mercadolivre_MLB1", "productName": "Air Fryer"}
        with patch.object(main.mercadolivre_api, "pode_publicar", return_value=True), \
             patch.object(main.mercadolivre_api, "buscar_mais_vendidos", return_value=[oferta]), \
             patch.object(main, "buscar_candidatos", side_effect=candidatos), \
             patch.object(main, "_ordenar_candidatos", side_effect=lambda fila: fila), \
             patch.object(main, "_publicar_fila", return_value=1) as publicar:
            self.assertTrue(main.executar_campanha("mercadolivre_mais_vendido"))
        self.assertEqual("Mercado Livre", capturada["fonte"].NOME)
        self.assertIs(main.mercadolivre.gerar_link, capturada["fonte"].gerar_link)
        publicar.assert_called_once_with([oferta], 1)
        with patch.object(main.mercadolivre_api, "pode_publicar", return_value=False):
            self.assertFalse(main.executar_campanha("mercadolivre_mais_vendido"))

    def test_completar_canais_secundarios_nao_consome_vaga_da_rodada(self):
        fonte = type("Fonte", (), {"NOME": "Shopee"})()
        fila = [
            {"_fonte_obj": fonte, "fonte": "Shopee", "oferta_id": "antiga-1",
             "productName": "Panela antiaderente", "categoria": "cozinha",
             "_motivo": "canal_pendente", "price": 50},
            {"_fonte_obj": fonte, "fonte": "Shopee", "oferta_id": "antiga-2",
             "productName": "Garrafa térmica", "categoria": "casa",
             "_motivo": "canal_pendente", "price": 40},
            {"_fonte_obj": fonte, "fonte": "Shopee", "oferta_id": "nova",
             "productName": "Fone Bluetooth", "categoria": "eletronicos",
             "_motivo": "inedita", "price": 80},
        ]
        with patch.object(main, "canais_ativos",
                          return_value=[main.telegram_poster, main.bluesky,
                                        main.facebook]), \
             patch.object(main.store, "ha_canal_pendente", return_value=False), \
             patch.object(main.store, "marcar_postada") as marcar, \
             patch.object(main, "publicar", return_value=1) as publicar, \
             patch.object(main.desempenho, "produtos_semelhantes", return_value=False), \
             patch.object(main.time, "sleep"):
            self.assertEqual(1, main._publicar_fila(fila, 1))

        # Só um complemento por rodada; a oferta nova ocupa a vaga normal.
        self.assertEqual(["antiga-1", "nova"],
                         [c.args[1]["oferta_id"] for c in publicar.call_args_list])
        marcar.assert_called_once()
        self.assertEqual("nova", marcar.call_args.args[0])

    def test_reenvio_pendente_no_telegram_continua_contando_na_rodada(self):
        fonte = type("Fonte", (), {"NOME": "Shopee"})()
        fila = [
            {"_fonte_obj": fonte, "fonte": "Shopee", "oferta_id": "falhou",
             "productName": "Panela antiaderente", "categoria": "cozinha",
             "_motivo": "canal_pendente", "price": 50},
            {"_fonte_obj": fonte, "fonte": "Shopee", "oferta_id": "nova",
             "productName": "Fone Bluetooth", "categoria": "eletronicos",
             "_motivo": "inedita", "price": 80},
        ]
        with patch.object(main, "canais_ativos",
                          return_value=[main.telegram_poster, main.bluesky]), \
             patch.object(main.store, "ha_canal_pendente", return_value=True), \
             patch.object(main.store, "marcar_postada"), \
             patch.object(main, "publicar", return_value=1) as publicar, \
             patch.object(main.time, "sleep"):
            self.assertEqual(1, main._publicar_fila(fila, 1))
        self.assertEqual(["falhou"],
                         [c.args[1]["oferta_id"] for c in publicar.call_args_list])

    def test_rodada_espera_intervalo_configurado_entre_posts(self):
        fonte = type("Fonte", (), {"NOME": "Shopee"})()
        fila = [
            {"_fonte_obj": fonte, "oferta_id": "a", "productName": "Oferta A"},
            {"_fonte_obj": fonte, "oferta_id": "b", "productName": "Oferta B"},
        ]
        with patch.object(main, "publicar", return_value=1), \
             patch.object(main.store, "marcar_postada"), \
             patch.object(main.config, "DELAY_BETWEEN_POSTS_SECONDS", 180), \
             patch.object(main.time, "sleep") as esperar:
            self.assertEqual(2, main._publicar_fila(fila, 2))

        esperar.assert_called_once_with(180)

    def test_rodada_prioriza_categoria_diferente_apos_primeira_oferta(self):
        fonte = type("Fonte", (), {"NOME": "Shopee"})()
        fila = [
            {"_fonte_obj": fonte, "oferta_id": "kit-a",
             "productName": "Kit organizador de maquiagem 10 peças",
             "categoria": "casa"},
            {"_fonte_obj": fonte, "oferta_id": "kit-b",
             "productName": "Kit organizador para maquiagem 8 peças",
             "categoria": "casa"},
            {"_fonte_obj": fonte, "oferta_id": "garrafa",
             "productName": "Garrafa térmica inox 1 litro",
             "categoria": "casa"},
            {"_fonte_obj": fonte, "oferta_id": "fone",
             "productName": "Fone Bluetooth sem fio",
             "categoria": "eletronicos"},
        ]
        with patch.object(main, "publicar", return_value=1) as publicar, \
             patch.object(main.store, "marcar_postada"), \
             patch.object(main.config, "DELAY_BETWEEN_POSTS_SECONDS", 0), \
             patch.object(main.time, "sleep"):
            self.assertEqual(2, main._publicar_fila(fila, 2))

        self.assertEqual(
            ["kit-a", "fone"],
            [call.args[1]["oferta_id"] for call in publicar.call_args_list],
        )

    def test_limite_de_posts_fora_do_pico_pode_ser_menor(self):
        with patch.object(main.config, "HORAS_PICO", [12, 13]), \
             patch.object(main.config, "MAX_POSTS_PER_RUN", 2), \
             patch.object(main.config, "MAX_POSTS_PER_RUN_FORA_PICO", 1):
            self.assertEqual(2, main.config.limite_posts_por_rodada(12))
            self.assertEqual(1, main.config.limite_posts_por_rodada(10))

    def test_desconto_vence_variedade_quando_prioridade_e_igual(self):
        fonte = type("Fonte", (), {"NOME": "Shopee"})()
        candidatos = [
            {"_fonte_obj": fonte, "_motivo": "inedita", "fonte": "Shopee",
             "oferta_id": "fone2", "productName": "Fone Bluetooth Lenovo LP40",
             "priceDiscountRate": 80, "comissao": 0, "categoria": "eletronicos"},
            {"_fonte_obj": fonte, "_motivo": "inedita", "fonte": "Shopee",
             "oferta_id": "panela", "productName": "Panela antiaderente 24 cm",
             "priceDiscountRate": 40, "comissao": 0, "categoria": "cozinha"},
        ]
        with patch.object(main.store, "multiplicadores_desempenho", return_value={}), \
             patch.object(main.store, "ofertas_recentes", return_value=[{
                 "titulo": "Fone Bluetooth Lenovo LP40 original",
                 "categoria": "eletronicos",
             }]):
            fila = main._ordenar_candidatos(candidatos)
        self.assertEqual("fone2", fila[0]["oferta_id"])

    def test_bloqueia_mesmo_produto_com_outro_identificador(self):
        fonte = type("Fonte", (), {"NOME": "Shopee"})()
        candidato = {"_fonte_obj": fonte, "_motivo": "inedita",
                     "fonte": "Shopee", "oferta_id": "novo-id",
                     "productName": "Liquidificador Mondial L-99 Turbo 550W",
                     "price": 100, "priceDiscountRate": 40,
                     "categoria": "cozinha"}
        historico = [{"oferta_id": "id-antigo",
                      "titulo": "Liquidificador Mondial L-99 Turbo 550W",
                      "preco": 109.99}]
        with patch.object(main.store, "ofertas_recentes", return_value=[]), \
             patch.object(main.store, "ofertas_desde", return_value=historico), \
             patch.object(main.store, "posts_por_loja_hoje", return_value={}), \
             patch.object(main.store, "multiplicadores_desempenho", return_value={}):
            self.assertEqual([], main._ordenar_candidatos([candidato]))

    def test_queda_real_libera_produto_semelhante(self):
        fonte = type("Fonte", (), {"NOME": "Shopee"})()
        candidato = {"_fonte_obj": fonte, "_motivo": "inedita",
                     "fonte": "Shopee", "oferta_id": "novo-id",
                     "productName": "Liquidificador Mondial L-99 Turbo 550W",
                     "price": 84.99, "priceDiscountRate": 45,
                     "categoria": "cozinha"}
        historico = [{"oferta_id": "id-antigo",
                      "titulo": "Liquidificador Mondial L-99 Turbo 550W",
                      "preco": 100}]
        with patch.object(main.store, "ofertas_recentes", return_value=[]), \
             patch.object(main.store, "ofertas_desde", return_value=historico), \
             patch.object(main.store, "posts_por_loja_hoje", return_value={}), \
             patch.object(main.store, "multiplicadores_desempenho", return_value={}):
            self.assertEqual("novo-id", main._ordenar_candidatos([candidato])[0]["oferta_id"])

    def test_limite_diario_evitar_busca_desnecessaria(self):
        with patch.object(main.store, "posts_hoje", return_value=50), \
             patch.object(main.config, "MAX_POSTS_POR_DIA", 50), \
             patch.object(main, "cupons_do_radar", return_value=[]), \
             patch.object(main, "fontes_ativas") as fontes:
            self.assertEqual(0, main.rodar_uma_vez())
            fontes.assert_not_called()

    def test_cupom_do_radar_sai_mesmo_com_a_cota_de_ofertas_esgotada(self):
        """Em 01/01/2027, às 11h25, a cota da manhã encerrou a rodada antes dos cupons."""
        cupom = {"id": "radar_shopee_A", "codigo": "A"}
        casos = (("turno", {"posts_entre": 10, "posts_hoje": 10}), ("dia", {"posts_entre": 0, "posts_hoje": 50}))
        for nome, contagens in casos:
            with self.subTest(nome), \
                 patch.object(main.turnos, "janela", return_value=("manha", 0, 1)), \
                 patch.object(main.store, "posts_entre", return_value=contagens["posts_entre"]), \
                 patch.object(main.store, "posts_hoje", return_value=contagens["posts_hoje"]), \
                 patch.object(main.config, "MAX_POSTS_POR_DIA", 50), \
                 patch.object(main.conferencia, "pedir"), \
                 patch.object(main, "cupons_do_radar", return_value=[cupom]), \
                 patch.object(main, "publicar_cupons", return_value=1) as publicar, \
                 patch.object(main, "publicar_assinaturas_se_preciso", return_value=0) as assinaturas, \
                 patch.object(main, "fontes_ativas") as fontes:
                self.assertEqual(1, main.rodar_uma_vez())
                publicar.assert_called_once_with([cupom])
                assinaturas.assert_called_once_with(alertas_cupom=1)
                fontes.assert_not_called()
        with patch.object(main, "cupons_do_radar", side_effect=RuntimeError("fora do ar")):
            self.assertEqual(0, main.publicar_cupons_sem_ofertas())   # cupom nunca derruba a rodada

    def test_desconto_baixo_exige_prova_comercial_forte(self):
        fraca = {"price": 50, "priceDiscountRate": 20, "ratingStar": 4.7,
                 "sales": 200, "comissao": 0.1}
        forte = dict(fraca, ratingStar=4.9, sales=5000)
        with patch.object(main.config, "MIN_DISCOUNT", 15), \
             patch.object(main.config, "DESCONTO_PREFERIDO", 30), \
             patch.object(main.config, "VENDAS_EXCECAO_DESCONTO", 1000), \
             patch.object(main.config, "MIN_RATING", 4), \
             patch.object(main.config, "MIN_SALES", 50), \
             patch.object(main.config, "MIN_PRICE", 10), \
             patch.object(main.config, "MIN_GANHO", 3):
            self.assertIsNotNone(main.motivo_rejeicao_filtro(fraca))
            self.assertIsNone(main.motivo_rejeicao_filtro(forte))

    def test_curadoria_manual_nao_exige_metrica_que_lista_nao_informa(self):
        oferta = {"price": 28.90, "priceDiscountRate": 0,
                  "ratingStar": 4.9, "sales": None, "comissao": None,
                  "curadoriaManual": True}
        with patch.object(main.config, "MIN_DISCOUNT", 15), \
             patch.object(main.config, "DESCONTO_PREFERIDO", 30), \
             patch.object(main.config, "MIN_RATING", 4), \
             patch.object(main.config, "MIN_PRICE", 10), \
             patch.object(main.config, "MIN_GANHO", 3):
            self.assertIsNone(main.motivo_rejeicao_filtro(oferta))

    def test_diagnostico_identifica_regra_comercial_que_rejeitou(self):
        oferta = {"price": 5, "priceDiscountRate": 80,
                  "ratingStar": 5, "sales": 1000, "comissao": 1}
        with patch.object(main.config, "MIN_PRICE", 10):
            self.assertEqual("preco", main.motivo_rejeicao_filtro(oferta))


if __name__ == "__main__":
    unittest.main()
