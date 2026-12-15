import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import amazon
import monitor
import store

FOTO = "https://m.media-amazon.com/images/I/71abc.jpg"


def item(asin="B000000001", **extra):
    base = {"asin": asin, "title": "Fritadeira Air Fryer Mondial 4L 1500W", "price": 196,
            "original_price": 319, "image": FOTO, "sales_month": 1000}
    base.update(extra)
    return base


class OfertasAutomaticasTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = patch.object(store, "_DB", Path(self.tmp.name) / "estado.db")
        self.p.start()
        self.cfg = [patch.object(amazon.config, "AMAZON_OFERTAS_AUTO_MINUTOS", 120),
                    patch.object(amazon.config, "AMAZON_ASSOCIATE_TAG", "canaltabarato-20"),
                    patch.object(amazon.config, "AMAZON_TAGS_CANAIS", {}),
                    patch.object(amazon.config, "AMAZON_LIST_URL", "https://www.amazon.com.br/shop/x/list/ABC123"),
                    patch.object(amazon.site_publisher, "esta_configurado", return_value=True),
                    patch.object(amazon, "_avisar_busca")]
        for c in self.cfg:
            c.start()

    def tearDown(self):
        for c in self.cfg:
            c.stop()
        self.p.stop()
        self.tmp.cleanup()

    def test_oferta_automatica_com_tag_desconto_real_e_sem_curadoria(self):
        oferta = amazon._oferta_automatica(item(prime=True, low_days=30, black_friday=True))
        self.assertEqual("https://www.amazon.com.br/dp/B000000001?tag=canaltabarato-20", oferta["productUrl"])
        self.assertEqual((196, 319, 38), (oferta["price"], oferta["precoOriginal"], oferta["priceDiscountRate"]))
        self.assertFalse(oferta["curadoriaManual"])
        self.assertEqual("automatico", oferta["origem"])
        self.assertTrue(oferta["exclusivoPrime"] and oferta["blackFriday"])
        self.assertEqual(30, oferta["menorPrecoLojaDias"])
        self.assertIsNone(oferta["sales"])   # compras no mês não viram "vendidos"
        for ruim in (item(asin="b0"), item(original_price=196), item(image="https://evil.com/a.jpg"), item(title="")):
            with self.assertRaises(ValueError):
                amazon._oferta_automatica(ruim)

    def test_titulo_do_cartao_sem_selo_prazo_e_precos_colados(self):
        sujos = {
            "O segredo55% offTermina amanhãR$ 40,40R$4040De:R$ 89,90R$ 89,90": "O segredo",
            "Bartleby e eu: Pelas ruas de Nova York77% offOfertas 12.12R$ 22,45R$2245Preço de capa sugerido:R$ 99,90": "Bartleby e eu: Pelas ruas de Nova York",
            "Perfume Hanaan, Eau de Parfum, 100ml48% offTermina em R$ 92,28R$9228De:R$ 179,40": "Perfume Hanaan, Eau de Parfum, 100ml",
            "Fritadeira Air Fryer Mondial 4L 1500W": "Fritadeira Air Fryer Mondial 4L 1500W",
        }
        for sujo, limpo in sujos.items():
            self.assertEqual(limpo, amazon._oferta_automatica(item(title=sujo))["productName"])

    def test_foto_grande_e_titulo_sem_reticencia(self):
        oferta = amazon._oferta_automatica(item(
            title="soundcore P20i da Anker, Fone de Ouvido Bluetooth …",
            image="https://m.media-amazon.com/images/W/X-T4/images/I/31i+RFyCGSL._AC_SR240,220_.jpg"))
        self.assertEqual("soundcore P20i da Anker, Fone de Ouvido Bluetooth", oferta["productName"])
        self.assertEqual("https://m.media-amazon.com/images/W/X-T4/images/I/31i+RFyCGSL._AC_SL1000_.jpg",
                         oferta["imageUrl"])
        self.assertEqual(FOTO, amazon._oferta_automatica(item())["imageUrl"])

    def test_lista_tem_prioridade_e_leitura_velha_e_ignorada(self):
        da_lista = {"oferta_id": "amazon_B000000001", "curadoriaManual": True, "price": 150}
        agora = time.time()
        copia = (agora - 600, [item("B000000001"), item("B000000002"), item("XX")])
        with patch.object(amazon.site_publisher, "ler_ofertas_amazon", return_value=copia), \
             patch.object(amazon, "_buscar_lista", return_value=[da_lista]):
            ofertas = amazon.buscar_ofertas()
        self.assertEqual(["amazon_B000000001", "amazon_B000000002"], [o["oferta_id"] for o in ofertas])
        self.assertIs(da_lista, ofertas[0])
        velha = (agora - 3 * 3600, [item("B000000002")])
        with patch.object(amazon.site_publisher, "ler_ofertas_amazon", return_value=velha), \
             patch.object(amazon, "_buscar_lista", return_value=[da_lista]):
            self.assertEqual([da_lista], amazon.buscar_ofertas())
        # Lista fora do ar: segue com a busca automática.
        with patch.object(amazon.site_publisher, "ler_ofertas_amazon", return_value=copia), \
             patch.object(amazon, "_buscar_lista", side_effect=RuntimeError("503")):
            self.assertEqual(2, len(amazon.buscar_ofertas()))

    def test_conferencia_final_acha_a_oferta_da_busca_automatica(self):
        amazon._memo_automaticas.update(em=None, ofertas=[])
        da_lista = {"oferta_id": "amazon_B000000001", "curadoriaManual": True, "price": 150}
        copia = (time.time() - 600, [item("B000000002")])
        with patch.object(amazon.site_publisher, "ler_ofertas_amazon", return_value=copia) as ler, \
             patch.object(amazon, "_lista_recente", return_value=[da_lista]):
            achadas = amazon.consultar_produtos(["amazon_B000000002", "amazon_B000000001"])
            self.assertEqual({"amazon_B000000001", "amazon_B000000002"}, set(achadas))
            self.assertEqual(da_lista, achadas["amazon_B000000001"])  # cópia: a conferência pela API não altera a lista
            amazon.consultar_produtos(["amazon_B000000002"])
        self.assertEqual(1, ler.call_count)   # a segunda consulta usa a mesma leitura

    def test_origem_fica_registrada_no_post(self):
        store.marcar_postada("amazon_B000000002", 196, 38, "Amazon", origem="automatico")
        with store._conn() as con:
            self.assertEqual("automatico", con.execute(
                "SELECT origem FROM postadas WHERE id='amazon_B000000002'").fetchone()[0])


class AvisoBuscaAmazonTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = patch.object(store, "_DB", Path(self.tmp.name) / "estado.db")
        self.p.start()

    def tearDown(self):
        self.p.stop()
        self.tmp.cleanup()

    @patch("config.AVISOS_LEITURA_LOJAS", True)
    def test_avisa_entre_24_e_72_h_de_dia_e_no_maximo_a_cada_6_h(self):
        dia = datetime(2026, 12, 1, 15, 0, tzinfo=timezone.utc)   # 12h em Brasília
        with patch.object(monitor, "_enviar_privado", return_value=True) as enviar:
            self.assertFalse(monitor.avisar_busca_amazon(13, dia))           # menos de 24 h
            self.assertFalse(monitor.avisar_busca_amazon(80, dia))           # desligada
            self.assertFalse(monitor.avisar_busca_amazon(25, dia.replace(hour=5)))  # madrugada
            self.assertTrue(monitor.avisar_busca_amazon(25, dia))
            self.assertFalse(monitor.avisar_busca_amazon(26, dia.replace(hour=16)))
        self.assertEqual(1, enviar.call_count)
        self.assertIn("busca automática", enviar.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
