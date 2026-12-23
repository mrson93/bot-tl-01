import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

import main
import store


def oferta(i, fonte="Amazon", loja="Amazon", **extra):
    nomes = ["Fone bluetooth", "Panela de pressão", "Tênis corrida", "Ração para gato", "Perfume floral",
             "Mochila escolar", "Ventilador mesa", "Creatina pura"]
    return {"oferta_id": f"{fonte}_{i}", "fonte": fonte, "productName": nomes[i], "shopName": loja,
            "price": 50.0, "priceDiscountRate": 40, "_motivo": "inedita", "categoria": f"c{i}", **extra}


class EquilibrioLojas(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        for remendo in (patch.object(store, "_DB", Path(pasta.name) / "b.db"),
                        patch.object(main.config, "MAX_POSTS_POR_LOJA_DIA", 3),
                        patch.object(main.time, "sleep")):
            remendo.start()
            self.addCleanup(remendo.stop)

    def ordenar(self, itens):
        with redirect_stdout(io.StringIO()):
            return main._ordenar_candidatos(itens)

    def postar(self, quantas, loja, fonte="Amazon"):
        for i in range(quantas):
            store.marcar_postada(f"velha{loja}{i}", 10, 30, fonte, titulo=f"Item antigo {loja} {i}", loja=loja)

    def test_nome_da_plataforma_nao_conta_como_uma_loja_so(self):
        self.postar(6, "Amazon")
        self.assertEqual(2, len(self.ordenar([oferta(0), oferta(1)])))

    def test_marca_e_vendedor_seguem_com_tres_por_dia(self):
        self.postar(3, "Nike")
        self.postar(3, "Loja X", "Shopee")
        aptas = self.ordenar([oferta(0, loja="Nike"), oferta(1, "Shopee", "Loja X"), oferta(2, loja="Philips")])
        self.assertEqual(["Amazon_2"], [o["oferta_id"] for o in aptas])

    def test_amazon_abaixo_da_meta_ganha_a_vaga_mesmo_depois_de_tres(self):
        self.postar(4, "Amazon")
        for i in range(20):
            store.marcar_postada(f"ml{i}", 10, 30, "Mercado Livre", titulo=f"Coisa {i}")
        fontes = {"Amazon": Mock(NOME="Amazon"), "Mercado Livre": Mock(NOME="Mercado Livre")}
        fila = [oferta(0, "Mercado Livre", ""), oferta(1)]
        for o in fila:
            o["_fonte_obj"] = fontes[o["fonte"]]
        with patch.object(main, "publicar", return_value=1) as publicar, \
             patch.multiple(main.config, PERCENTUAL_AMAZON=35, PERCENTUAL_MERCADOLIVRE=30), \
             redirect_stdout(io.StringIO()):
            self.assertEqual(1, main._publicar_fila(self.ordenar(fila), 1))
        self.assertEqual("Amazon_1", publicar.call_args.args[1]["oferta_id"])

    def test_melhores_sao_escolhidas_dentro_de_cada_loja(self):
        for n in range(1, 31):
            store.registrar_nota_publicada(100 + n, fonte="Shopee")
            store.registrar_nota_publicada(n, fonte="Amazon")
        with patch.object(main.config, "BUFFER_NOTA_PERCENTIL", 60), \
             patch.object(main, "pontuacao", side_effect=lambda o: o["nota"]):
            self.assertTrue(main.merece_buffer({"fonte": "Amazon", "nota": 25}))
            self.assertFalse(main.merece_buffer({"fonte": "Amazon", "nota": 10}))
            self.assertFalse(main.merece_buffer({"fonte": "Shopee", "nota": 105}))
            # Loja ainda sem histórico: compara com todas.
            self.assertFalse(main.merece_buffer({"fonte": "Mercado Livre", "nota": 25}))

    def test_mesmo_tipo_de_produto_espera_6_horas_em_qualquer_loja(self):
        agora = main.time.time()
        store.marcar_postada("a1", 90, 30, "Amazon", titulo="Creatina Nutrata 300g", agora=agora - 3600)
        store.marcar_postada("a2", 90, 30, "Amazon", titulo="Fritadeira Oster 4,5L", agora=agora - 7 * 3600)
        fila = [oferta(0, "Shopee", "L1", productName="Vitafor Creatina Monohidratada"),
                oferta(1, productName="Air Fryer Mondial 5L"),
                oferta(2, productName="Pasta de amendoim 1kg"),
                oferta(3, productName="Creatina Nutrata 300g", oferta_id="a1", _motivo="canal_pendente")]
        self.assertEqual({"Amazon_1", "Amazon_2", "a1"}, {o["oferta_id"] for o in self.ordenar(fila)})
        with patch.object(main.config, "HORAS_ENTRE_MESMO_TIPO", 0):
            self.assertEqual(4, len(self.ordenar(fila)))

    def test_tipo_de_produto_ignora_acessorio_e_ingrediente(self):
        tipo = main.desempenho.tipo_produto
        self.assertEqual("creatina", tipo("Puravida Suplemento Creatina Pure 100% Creapure 300g"))
        self.assertEqual("air fryer", tipo("Fritadeira Black Perform 4,5L Oster"))
        self.assertEqual("panela", tipo("Euro Home - Conjunto de Panelas 4 peças"))
        self.assertEqual("relogio", tipo("Samsung Galaxy Fit3 Smartwatch Tela Amoled"))
        self.assertEqual("protetor solar", tipo("Kit Protetor Solar Nivea Sun"))
        for titulo in ("Botão Timer Termostato Compatível Air Fryer Philco", "Capa para iPhone 16",
                       "Hidratação De Cabelo Profissional E Recuperação banho de brilho com creatina",
                       "Tênis de mesa kit raquete", "Vela aromática", ""):
            self.assertEqual("", tipo(titulo), titulo)

    def test_top5_leva_ate_tres_por_loja_quando_ha_opcao(self):
        def escolher(itens):
            por_id = {o["oferta_id"]: o for o in itens}
            with patch.object(main.store, "candidatas_reel", side_effect=lambda *a, **k: [dict(o) for o in itens]), \
                 patch.object(main.store, "historico_preco", return_value=None), \
                 patch.object(main.site_publisher, "ler_medias_shopee", return_value={}), \
                 patch.object(main.site_publisher, "resumo_cliques", return_value={}), \
                 patch.object(main.telegram_poster, "desconto_inflado", return_value=False), \
                 patch.object(main.top5, "ordenar", side_effect=lambda c, _: c), \
                 patch.object(main.carrossel, "cabe_na_lista", return_value=True), \
                 patch.object(main, "_conferir_na_loja", side_effect=lambda o, m: (por_id[o["oferta_id"]], None)), \
                 patch.object(main.story_card, "_baixar_imagem", return_value=object()):
                return [o["fonte"] for o, *_ in main.escolher_top5(
                    main.datetime(2026, 12, 23, 12, tzinfo=main.FUSO_BRASILIA))]
        variadas = [oferta(i, "Shopee") for i in range(5)] + [oferta(5), oferta(6)]
        self.assertEqual({"Shopee": 3, "Amazon": 2},
                         {f: escolher(variadas).count(f) for f in ("Shopee", "Amazon")})
        self.assertEqual(["Shopee"] * 5, escolher([oferta(i, "Shopee") for i in range(6)]))


if __name__ == "__main__":
    unittest.main()
