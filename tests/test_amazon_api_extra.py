import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import amazon
import main
import store

FOTO = "https://m.media-amazon.com/images/I/71abc.jpg"


def item_api(asin="B000000001", preco=100.0, cheio=150.0, estoque="IN_STOCK", foto=FOTO, titulo="Fone Bluetooth X"):
    listagem = {"price": {"money": {"amount": preco}}, "availability": {"type": estoque}}
    if cheio:
        listagem["price"]["savingBasis"] = {"money": {"amount": cheio}}
    return {"asin": asin, "itemInfo": {"title": {"displayValue": titulo}},
            "images": {"primary": {"large": {"url": foto}}},
            "offersV2": {"listings": [listagem]}}


def oferta_lista(asin="B000000001", preco=120.0, original=200.0):
    return {"fonte": "Amazon", "oferta_id": f"amazon_{asin}", "productName": "Produto da lista",
            "price": preco, "precoOriginal": original, "priceDiscountRate": 40,
            "imageUrl": FOTO, "productUrl": f"https://www.amazon.com.br/dp/{asin}?tag=canaltabarato-20",
            "curadoriaManual": True, "selo": "lista"}


class AmazonApiJuntoComListaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patches = [
            patch.object(store, "_DB", Path(self.tmp.name) / "estado.db"),
            patch.object(amazon.config, "AMAZON_ASSOCIATE_TAG", "canaltabarato-20"),
            patch.object(amazon.config, "AMAZON_TAGS_CANAIS", {"telegram": "canaltb-telegram-20"}),
            patch.object(amazon.config, "AMAZON_LIST_URL", "https://www.amazon.com.br/shop/x/list/ABC123"),
            patch.object(amazon.config, "AMAZON_CREDENTIAL_ID", "id"),
            patch.object(amazon.config, "AMAZON_CREDENTIAL_SECRET", "segredo"),
            patch.object(amazon.config, "AMAZON_KEYWORD", None),
            patch.object(amazon.config, "AMAZON_KEYWORDS", ("fone bluetooth", "air fryer")),
            patch.object(amazon.config, "AMAZON_API_PAGINAS_EXTRA", 1),
            patch.object(amazon.config, "MIN_DISCOUNT", 15),
            patch.object(amazon.config, "MIN_RATING", 4.5),
            patch.object(amazon, "_ofertas_automaticas", return_value=[]),
            patch.object(amazon, "_ofertas_automaticas_memo", return_value=[]),
        ]
        for p in self.patches:
            p.start()
        amazon._memo_api.update(em=None, ofertas=[])

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def liberar(self):
        store._definir_estado("amazon_api_status", "liberada")

    def test_sem_liberacao_nao_chama_a_api(self):
        store._definir_estado("amazon_api_status", "recusada")
        with patch.object(amazon, "_chamar") as chamar, \
                patch.object(amazon, "_buscar_lista", return_value=[oferta_lista()]):
            ofertas = amazon.buscar_ofertas()
            resultado = amazon.consultar_produtos(["amazon_B000000001"])
        chamar.assert_not_called()
        self.assertEqual(["amazon_B000000001"], [o["oferta_id"] for o in ofertas])
        self.assertEqual(120.0, resultado["amazon_B000000001"]["price"])

    def test_busca_pela_api_completa_a_lista_sem_duplicar(self):
        self.liberar()
        resposta = {"searchResult": {"items": [
            item_api("B000000001", 90, 150),            # já está na lista: fica a da lista
            item_api("B000000002", 100, 150),
            item_api("B000000003", 100, None),          # sem preço cheio: fora
            item_api("B000000004", 100, 150, estoque="OUT_OF_STOCK"),
            item_api("B000000005", 100, 150, foto="https://evil.com/a.jpg"),
        ]}}
        with patch.object(amazon, "_chamar", return_value=resposta) as chamar, \
                patch.object(amazon, "_buscar_lista", return_value=[oferta_lista()]):
            ofertas = amazon.buscar_ofertas()
        self.assertEqual(["amazon_B000000001", "amazon_B000000002"], [o["oferta_id"] for o in ofertas])
        self.assertEqual("lista", ofertas[0]["selo"])
        nova = ofertas[1]
        self.assertEqual((100, 150, 33), (nova["price"], nova["precoOriginal"], nova["priceDiscountRate"]))
        self.assertFalse(nova["curadoriaManual"])
        self.assertEqual("api", nova["origem"])
        self.assertEqual("https://www.amazon.com.br/dp/B000000002?tag=canaltabarato-20", nova["productUrl"])
        operacao, corpo = chamar.call_args.args
        self.assertEqual("searchItems", operacao)
        self.assertIn(corpo["keywords"], ("fone bluetooth", "air fryer"))
        self.assertEqual((15, 4, 1), (corpo["minSavingPercent"], corpo["minReviewsRating"], corpo["itemPage"]))

    def test_link_da_api_ganha_a_tag_do_canal(self):
        self.liberar()
        oferta = amazon._oferta_api(item_api("B000000002"))
        link = amazon.gerar_link(oferta["productUrl"], "telegram")
        self.assertIn("tag=canaltb-telegram-20", link)
        self.assertNotIn("canaltabarato-20", link)

    def test_falha_da_busca_pela_api_nao_trava_a_lista(self):
        self.liberar()
        with patch.object(amazon, "_chamar", side_effect=RuntimeError("Amazon recusou (500)")), \
                patch.object(amazon, "_buscar_lista", return_value=[oferta_lista()]):
            ofertas = amazon.buscar_ofertas()
        self.assertEqual(["amazon_B000000001"], [o["oferta_id"] for o in ofertas])

    def test_lista_fora_do_ar_segue_com_a_api(self):
        self.liberar()
        resposta = {"searchResult": {"items": [item_api("B000000002")]}}
        with patch.object(amazon, "_chamar", return_value=resposta), \
                patch.object(amazon, "_buscar_lista", side_effect=RuntimeError("503")):
            ofertas = amazon.buscar_ofertas()
        self.assertEqual(["amazon_B000000002"], [o["oferta_id"] for o in ofertas])

    def test_oferta_da_api_continua_vigente_na_conferencia(self):
        self.liberar()
        busca = {"searchResult": {"items": [item_api("B000000002", 100, 150)]}}
        confere = {"itemsResult": {"items": [item_api("B000000002", 95, 150)]}}
        with patch.object(amazon, "_chamar", side_effect=[busca, confere]), \
                patch.object(amazon, "_buscar_lista", return_value=[oferta_lista()]):
            amazon.buscar_ofertas()
            with patch.object(amazon, "_lista_recente", return_value=[oferta_lista()]):
                resultado = amazon.consultar_produtos(["amazon_B000000002"])
        self.assertEqual(95, resultado["amazon_B000000002"]["price"])

    def test_conferencia_atualiza_preco_e_tira_esgotado(self):
        self.liberar()
        lista = [oferta_lista("B000000001"), oferta_lista("B000000002"), oferta_lista("B000000003")]
        confere = {"itemsResult": {"items": [
            item_api("B000000001", 110, 200),
            item_api("B000000002", estoque="OUT_OF_STOCK"),
            # B000000003 não volta: fica com os dados da lista
        ]}}
        with patch.object(amazon, "_lista_recente", return_value=lista), \
                patch.object(amazon, "_chamar", return_value=confere) as chamar:
            resultado = amazon.consultar_produtos(
                ["amazon_B000000001", "amazon_B000000002", "amazon_B000000003"])
        self.assertEqual({"amazon_B000000001", "amazon_B000000003"}, set(resultado))
        atual = resultado["amazon_B000000001"]
        self.assertEqual((110, 200, 45), (atual["price"], atual["precoOriginal"], atual["priceDiscountRate"]))
        self.assertTrue(atual["productUrl"].endswith("tag=canaltabarato-20"))
        self.assertEqual("lista", atual["selo"])
        self.assertEqual(120.0, resultado["amazon_B000000003"]["price"])
        self.assertEqual("getItems", chamar.call_args.args[0])
        self.assertEqual(120.0, lista[0]["price"])   # a leitura da lista não é alterada

    def test_preco_subiu_alem_do_cheio_zera_desconto(self):
        self.liberar()
        confere = {"itemsResult": {"items": [item_api("B000000001", 210, None)]}}
        with patch.object(amazon, "_lista_recente", return_value=[oferta_lista()]), \
                patch.object(amazon, "_chamar", return_value=confere):
            resultado = amazon.consultar_produtos(["amazon_B000000001"])
        self.assertEqual(0, resultado["amazon_B000000001"]["priceDiscountRate"])

    def test_falha_da_conferencia_mantem_dados_da_lista(self):
        self.liberar()
        with patch.object(amazon, "_lista_recente", return_value=[oferta_lista()]), \
                patch.object(amazon, "_chamar", side_effect=RuntimeError("Amazon recusou (429)")):
            resultado = amazon.consultar_produtos(["amazon_B000000001"])
        self.assertEqual(120.0, resultado["amazon_B000000001"]["price"])


class AvisoDaCreatorsApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patches = [patch.object(store, "_DB", Path(self.tmp.name) / "estado.db"),
                        patch.object(main.amazon, "credenciais_api_configuradas", return_value=True)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def test_avisa_quando_libera_e_quando_volta_a_recusar(self):
        from datetime import datetime
        dia1 = datetime(2026, 12, 7, 8, tzinfo=main.FUSO_BRASILIA)
        dia2 = datetime(2026, 12, 8, 8, tzinfo=main.FUSO_BRASILIA)
        store._definir_estado("amazon_api_status", "recusada")
        with patch.object(main.monitor, "enviar_mensagem_privada") as enviar:
            with patch.object(main.amazon, "diagnosticar_api", return_value=("liberada", "1 produto")):
                main.diagnosticar_amazon_api(dia1)
            with patch.object(main.amazon, "diagnosticar_api", return_value=("recusada", "403 AssociateNotEligible")):
                main.diagnosticar_amazon_api(dia2)
        textos = [c.args[0] for c in enviar.call_args_list]
        self.assertEqual(2, len(textos))
        self.assertIn("foi liberada", textos[0])
        self.assertIn("recusou", textos[1])
        self.assertIn("403 AssociateNotEligible", textos[1])
        self.assertEqual("recusada", store._estado("amazon_api_status"))


if __name__ == "__main__":
    unittest.main()
