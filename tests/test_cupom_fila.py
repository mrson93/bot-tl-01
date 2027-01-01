import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

import cupom_fila
import main
import relatorio
import store


def _as(hora, minuto=0):
    return datetime(2027, 1, 1, hora, minuto, tzinfo=main.FUSO_BRASILIA)


def _radar(codigo, condicao, chegou=None):
    return {"id": f"radar_shopee_{codigo}", "fonte": "Shopee", "codigo": codigo, "titulo": codigo,
            "condicao": condicao, "destino": f"https://canaltabarato.com.br/cupom/radar_shopee_{codigo}",
            "_fonte_obj": main._LinkPronto, "_radar": True,
            "_chegou_em": int((chegou or _as(8)).timestamp())}


def _da_loja(numero, titulo, condicao):
    return {"id": f"mercadolivre_cupom_{numero}", "fonte": "Mercado Livre", "codigo": "", "titulo": titulo,
            "condicao": condicao, "destino": "https://www.mercadolivre.com.br/cupons", "_fonte_obj": main._LinkPronto}


class DescontoTest(unittest.TestCase):
    def test_le_o_desconto_em_reais_nos_textos_do_radar_e_do_mercado_livre(self):
        casos = {("B3MV1ND0", "R$ 200 OFF · compra mínima R$ 1.200"): 200,
                 ("R$ 100 OFF", "compra mínima R$ 999 · Só em Tecnologia"): 100,
                 ("50% OFF", "máximo R$ 15"): 15,
                 ("10% OFF", "Compra mínima R$ 800 · Limite de R$ 100 · ative na página"): 80,
                 ("20% OFF", "Compra mínima R$ 599 · Limite de R$ 50"): 50,
                 ("25% OFF em SBP", "Compra mínima R$ 59,9 · Limite de R$ 40"): 20,
                 ("SAIR", "50% OFF"): 40,
                 ("FRETE", "Frete grátis"): 0, ("", ""): 0}
        for (titulo, condicao), esperado in casos.items():
            with self.subTest(titulo=titulo, condicao=condicao):
                self.assertAlmostEqual(esperado, cupom_fila.desconto({"titulo": titulo, "condicao": condicao}))
        self.assertEqual(0, cupom_fila.desconto({"titulo": None, "condicao": None}))

    def test_maior_desconto_primeiro_e_os_que_duram_dias_no_fim(self):
        lista = [_da_loja(1, "10% OFF", "Compra mínima R$ 800 · Limite de R$ 100"),
                 _radar("A5", "R$ 5 OFF · compra mínima R$ 25"), _radar("B10", "R$ 10 OFF · compra mínima R$ 59"),
                 _radar("C10", "R$ 10 OFF · compra mínima R$ 40"), _radar("D70", "R$ 70 OFF · compra mínima R$ 350")]
        self.assertEqual(["D70", "C10", "B10", "A5", ""], [c["codigo"] for c in cupom_fila.ordenar(lista)])

    def test_vagas_liberadas_por_turno(self):
        comum = _radar("A", "R$ 20 OFF", _as(8))
        grande = _radar("B", "R$ 70 OFF", _as(8))
        loja = _da_loja(1, "10% OFF", "Compra mínima R$ 800")
        def em(cupom, teto=6):
            return [cupom_fila.vagas(teto, _as(h), cupom) for h in (8, 11, 12, 17, 18, 21)]
        self.assertEqual([2, 2, 4, 4, 0, 6], em(comum))      # às 18h já é sobra da manhã
        self.assertEqual([5, 5, 5, 5, 6, 6], em(grande))     # não espera o turno, mas deixa uma
        self.assertEqual([0, 0, 0, 0, 0, 6], em(loja))
        self.assertEqual(6, cupom_fila.vagas(6, _as(18, 10), _radar("N", "R$ 10 OFF", _as(18, 3))))
        for cupom in (comum, grande, loja):
            self.assertEqual([0] * 6, em(cupom, teto=0))
            self.assertLessEqual(max(em(cupom, teto=1)), 1)


class FilaDoDiaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = patch.object(store, "_DB", Path(self.tmp.name) / "estado.db")
        self.p.start()

    def tearDown(self):
        self.p.stop()
        self.tmp.cleanup()

    def _rodada(self, canais, cupons, agora):
        with patch.multiple(main.config, CUPOM_ALERTA_SEPARADO=True, CUPOM_ALERTAS_POR_RODADA=1,
                            CUPOM_BLUESKY_POR_RODADA=3, CUPOM_REDES_POR_DIA=6, CUPOM_REDES_RESUMO={"Facebook"}), \
             patch.object(main.site_publisher, "esta_configurado", return_value=False), \
             patch.object(main, "canais_ativos", return_value=canais):
            return main.publicar_cupons(cupons, agora)

    def test_dia_01_01_2027_guarda_vaga_para_a_noite(self):
        x, saiu = Mock(NOME="X", TRACKING_ID="x"), []
        todos = [_radar("V200", "R$ 200 OFF · compra mínima R$ 1.200", _as(0, 6)),
                 _radar("V100", "R$ 100 OFF · compra mínima R$ 999", _as(0, 4)),
                 _radar("V10", "R$ 10 OFF · compra mínima R$ 40", _as(9, 1)),
                 _radar("V35", "R$ 35 OFF · compra mínima R$ 170", _as(10, 4)),
                 _radar("V20", "R$ 20 OFF · compra mínima R$ 99", _as(10, 18)),
                 _radar("V5", "R$ 5 OFF · compra mínima R$ 25", _as(12, 6)),
                 _radar("V70", "R$ 70 OFF · compra mínima R$ 350", _as(15, 8)),
                 _radar("V15", "R$ 15 OFF · compra mínima R$ 75", _as(18, 18))]
        loja = _da_loja(1, "10% OFF", "Compra mínima R$ 800 · Limite de R$ 100")
        for minuto in range(8 * 60, 24 * 60, 20):
            agora = _as(minuto // 60, minuto % 60)
            x.postar_cupom.side_effect = lambda c, _l, a=agora: saiu.append((a.hour, c["codigo"]))
            self._rodada([x], [c for c in todos if c["_chegou_em"] <= agora.timestamp()] + [loja], agora)
        self.assertEqual([(8, "V200"), (8, "V100"), (12, "V35"), (12, "V20"), (15, "V70"), (18, "V15")], saiu)

    def test_outras_redes_seguem_na_ordem_de_chegada_e_na_hora(self):
        telegram, azul = Mock(NOME="Telegram", TRACKING_ID=""), Mock(NOME="Bluesky", TRACKING_ID="")
        telegram.postar_cupom.return_value = None
        pequeno, grande = _radar("P5", "R$ 5 OFF"), _radar("G90", "R$ 90 OFF")
        loja = _da_loja(1, "10% OFF", "Compra mínima R$ 800")
        self._rodada([telegram, azul], [pequeno, grande, loja], _as(8))
        self.assertEqual(["P5", "G90", ""], [c.args[0]["codigo"] for c in azul.postar_cupom.call_args_list])
        telegram.postar_cupom.assert_called_once()
        self.assertEqual(loja["id"], telegram.postar_cupom.call_args.args[0]["id"])

    def test_cupom_do_radar_leva_a_hora_em_que_chegou(self):
        agora = int(_as(18, 20).timestamp())
        resposta = Mock(status_code=200)
        resposta.json.return_value = {"coupons": [{"id": "radar_shopee_A", "source": "Shopee", "code": "A",
                                                   "published_at": agora - 120, "expires_at": agora + 3600}]}
        with patch.object(main.requests, "get", return_value=resposta), \
             patch.object(main.site_publisher, "_api_path", side_effect=lambda c: "https://canaltabarato.com.br" + c):
            self.assertEqual(agora - 120, main.cupons_do_radar(agora)[0]["_chegou_em"])


class PlacarCuponsTest(unittest.TestCase):
    def test_cupons_aparecem_ao_lado_das_ofertas(self):
        linhas = relatorio.placar_cupons({"cupons_por_canal": {"x": 3, "bsky": 1, "site": 9, "facebook": 1, "telegram": 4}},
                                         {"X": 6, "Bluesky": 20, "Telegram": 30, "Site": 40})
        self.assertEqual(["🎟 Cupons no X: 6 posts · 3 cliques · 50,00 a cada 100 posts",
                          "🎟 Cupons no Bluesky: 20 posts · 1 cliques · 5,00 a cada 100 posts",
                          "🎟 Cupons no Facebook: 1 cliques"], linhas)
        self.assertEqual([], relatorio.placar_cupons(None, {}))

    def test_soma_dos_provedores_mantem_os_cupons(self):
        total = relatorio._somar_cliques([{"total": 2}, {"total": 5, "cupons_por_canal": {"x": 3}}])
        self.assertEqual({"x": 3}, total["cupons_por_canal"])

    def test_conta_so_os_cupons_que_sairam_no_periodo(self):
        with tempfile.TemporaryDirectory() as pasta, patch.object(store, "_DB", Path(pasta) / "estado.db"):
            store.registrar_entrega_cupom("a", "X", True, agora=1000)
            store.registrar_entrega_cupom("b", "X", False, agora=1000)
            store.registrar_entrega_cupom("c", "X", True, agora=10)
            store.registrar_entrega_cupom("a", "Bluesky", True, agora=1500)
            self.assertEqual({"X": 1, "Bluesky": 1}, store.cupons_por_canal(900, 2000))


if __name__ == "__main__":
    unittest.main()
