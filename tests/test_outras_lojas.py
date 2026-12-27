import time
import unittest
from unittest.mock import patch

import main
import outras_lojas
import telegram_poster

VSP = "Ventilador de Mesa 40cm Super Power Mondial Preto - VSP-40-B"


def outra(preco=116.76, loja="Amazon", oid="amazon_B0VSP40000", horas=2):
    return {"id": oid, "loja": loja, "nome": VSP, "preco": preco, "lido_em": time.time() - horas * 3600}


def oferta(preco=219.9, **extra):
    return {"oferta_id": "mercadolivre_MLB1", "fonte": "Mercado Livre", "productName": VSP,
            "categoria": "casa", "price": preco, **extra}


class OutrasLojasTest(unittest.TestCase):
    def setUp(self):
        self.achadas = []
        for p in (patch.object(outras_lojas.config, "COMPARAR_LOJAS_ATIVO", True),
                  patch.object(outras_lojas.site_publisher, "esta_configurado", return_value=True),
                  patch.object(outras_lojas.observabilidade, "evento")):
            p.start()
            self.addCleanup(p.stop)
        p = patch.object(outras_lojas.site_publisher, "comparar_lojas", side_effect=lambda o: self.achadas)
        self.comparar = p.start()
        self.addCleanup(p.stop)

    def test_mais_barata_em_outra_loja(self):
        self.achadas = [outra(150.0, "Shopee", "shopee_1_2"), outra()]
        self.assertEqual("amazon_B0VSP40000", outras_lojas.conferir(oferta())["id"])

    def test_diferenca_pequena_nao_troca_nem_vira_frase(self):
        for preco, deles in ((100.0, 97.0), (20.0, 18.5), (97.0, 100.0)):
            self.achadas = [outra(deles)]
            o = oferta(preco)
            self.assertIsNone(outras_lojas.conferir(o))
            self.assertEqual("", outras_lojas.linha(o))

    def test_site_fora_ou_desligado_segue_como_antes(self):
        self.comparar.side_effect = RuntimeError("500")
        self.assertIsNone(outras_lojas.conferir(oferta()))
        self.comparar.reset_mock()
        with patch.object(outras_lojas.config, "COMPARAR_LOJAS_ATIVO", False):
            self.assertIsNone(outras_lojas.conferir(oferta()))
        self.comparar.assert_not_called()

    def test_frase_quando_a_nossa_e_a_mais_barata(self):
        self.achadas = [outra(134.9)]
        o = oferta(107.11)
        self.assertIsNone(outras_lojas.conferir(o))
        frase = "🏆 Mais barato que na Amazon, onde estava por R$ 134,90"
        self.assertEqual(frase, outras_lojas.linha(o))
        self.assertIn(frase, telegram_poster.montar_legenda(o, "https://go.canaltabarato.com.br/x"))
        # Preço que subiu na revalidação ou leitura de mais de um dia: sem a frase.
        self.assertEqual("", outras_lojas.linha({**o, "price": 133.0}))
        self.assertEqual("", outras_lojas.linha({**o, "_outra_loja": outra(134.9, horas=25)}))
        self.assertIn("no Mercado Livre", outras_lojas.linha({**o, "_outra_loja": outra(134.9, "Mercado Livre")}))

    def test_queda_de_preco_vale_mais_que_a_comparacao(self):
        o = oferta(100.0, _motivo="queda_preco", _preco_publicacao_anterior=150, _outra_loja=outra(134.9))
        self.assertIn("Baixou de", telegram_poster._texto_historico(o))

    def rodar(self, fila, limite=1):
        with patch.object(main.store, "ofertas_recentes", return_value=[]), \
             patch.object(main.store, "sequencia_fonte_recente", return_value=(None, 0)), \
             patch.object(main.store, "posts_por_fonte_desde", return_value={}), \
             patch.object(main.store, "posts_por_loja_hoje", return_value={}), \
             patch.object(main.store, "marcar_postada"), \
             patch.object(main.store, "registrar_nota_publicada"), \
             patch.object(main, "_so_completa_canais_secundarios", return_value=False), \
             patch.object(main.conferencia, "deve_esperar", return_value=False), \
             patch.object(main.time, "sleep"), \
             patch.object(main, "publicar", return_value=1) as publicar:
            main._publicar_fila(fila, limite)
        return [c.args[1] for c in publicar.call_args_list]

    def fila(self, *extras):
        ml = type("Fonte", (), {"NOME": "Mercado Livre"})()
        amazon = type("Fonte", (), {"NOME": "Amazon"})()
        return [oferta(_fonte_obj=ml), *(
            {"_fonte_obj": amazon, "fonte": "Amazon", "oferta_id": oid, "productName": nome,
             "categoria": categoria, "price": preco} for oid, nome, categoria, preco in extras)]

    def comparar_so_a_cara(self):
        self.comparar.side_effect = lambda o: [outra()] if o["oferta_id"] == "mercadolivre_MLB1" else []

    def test_fila_posta_a_da_loja_mais_barata(self):
        self.comparar_so_a_cara()
        saiu = self.rodar(self.fila(("amazon_B0PANELA00", "Panela de pressão", "cozinha", 90.0),
                                    ("amazon_B0VSP40000", VSP, "casa", 116.76)))
        self.assertEqual(["amazon_B0VSP40000"], [o["oferta_id"] for o in saiu])
        self.assertIn("Mercado Livre, onde estava por R$ 219,90", outras_lojas.linha(saiu[0]))

    def test_fila_pula_a_cara_quando_a_barata_nao_esta_nela(self):
        self.comparar_so_a_cara()
        saiu = self.rodar(self.fila(("amazon_B0PANELA00", "Panela de pressão", "cozinha", 90.0)))
        self.assertEqual(["amazon_B0PANELA00"], [o["oferta_id"] for o in saiu])

    def test_no_maximo_tres_trocas_por_rodada(self):
        self.comparar.side_effect = lambda o: [outra(1.0, oid="amazon_B0FORA0000")]
        nomes = ("Panela", "Tênis de corrida", "Furadeira", "Perfume", "Livro")
        fila = self.fila(*((f"amazon_{i}", nome, f"c{i}", 90.0) for i, nome in enumerate(nomes)))
        self.assertEqual(1, len(self.rodar(fila)))
        self.assertEqual(outras_lojas.MAX_TROCAS, self.comparar.call_count)


if __name__ == "__main__":
    unittest.main()
