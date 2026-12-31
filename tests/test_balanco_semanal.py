import io
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import balanco_semanal as balanco
import buffer_x
import store

HOJE = date(2027, 1, 3)       # domingo
NUMEROS = {"total": 1346, "caiu": 117, "igual": 981, "caro": 248, "anunciado": 48, "medido": 0}


def precos(valor, dias=8, ate=1):
    return ";".join(f"{(HOJE - timedelta(days=i)).isoformat()}={valor}" for i in range(dias + ate - 1, ate - 1, -1))


class CalculoTest(unittest.TestCase):
    def test_separa_mais_barata_preco_de_sempre_e_mais_cara(self):
        linhas = [["a", 80, 50, precos(100)], ["b", 96, 40, precos(100)], ["c", 104, 30, precos(100)],
                  ["d", 130, 20, precos(100)],
                  ["e", 50, 60, precos(100, dias=6)],                 # pouco histórico
                  ["f", 80, 60, precos(100, dias=6) + ";2027-01-03=80"],  # hoje não conta como histórico
                  ["g", 80, 60, ""]]
        self.assertEqual({"total": 4, "caiu": 1, "igual": 2, "caro": 1, "anunciado": 35, "medido": 0,
                          "faixas": {"20": [2, 0], "40": [2, 1], "60": [0, 0]}}, balanco.calcular(linhas, HOJE))
        self.assertIsNone(balanco.calcular([], HOJE))

    def test_produto_do_caderno_usa_o_ultimo_dia_como_preco(self):
        linha = ["amazon_B000000001", None, 30, precos(100, dias=7, ate=3) + ";2027-01-01=70"]
        self.assertEqual((1, 1, 30), tuple(balanco.calcular([linha], HOJE)[k] for k in ("total", "caiu", "medido")))
        so_seis = ["amazon_B000000001", None, 30, precos(100, dias=6, ate=3) + ";2027-01-01=70"]
        self.assertIsNone(balanco.calcular([so_seis], HOJE))

    def test_faixas_do_desconto_anunciado(self):
        linhas = [[str(i), preco, anunciado, precos(100)] for i, (preco, anunciado) in enumerate(
            ((80, 20), (100, 39.9), (100, 40), (80, 59.9), (80, 60), (130, 95)))]
        n = balanco.calcular(linhas, HOJE)
        self.assertEqual({"20": [2, 1], "40": [2, 1], "60": [2, 1]}, n["faixas"])
        self.assertEqual((n["total"], n["caiu"]), tuple(sum(f[i] for f in n["faixas"].values()) for i in (0, 1)))

    def test_porcentagens_somam_cem(self):
        self.assertEqual({"caiu": 9, "igual": 73, "caro": 18}, balanco.porcentos(NUMEROS))
        for caiu, igual, caro in ((1, 1, 1), (0, 200, 1), (333, 333, 334), (0, 5, 0)):
            n = {"total": caiu + igual + caro, "caiu": caiu, "igual": igual, "caro": caro}
            self.assertEqual(100, sum(balanco.porcentos(n).values()))


class PostTest(unittest.TestCase):
    def test_textos_cabem_nas_redes_e_nao_citam_loja(self):
        grande = dict(NUMEROS, total=12346, caiu=1117, igual=8981, caro=2248)
        for n in (NUMEROS, grande):
            curto = balanco.texto_curto(n, "canaltabarato.com.br/quedas-de-hoje")
            self.assertLessEqual(len(curto), 300)
            no_x = buffer_x._com_hashtag(balanco.texto_curto(n, "https://canaltabarato.com.br/quedas-de-hoje"))
            self.assertLessEqual(buffer_x._comprimento_x(no_x), 280)
            self.assertLessEqual(len(balanco.texto_completo(n)), 1024)
            for loja in ("Shopee", "Amazon", "Mercado Livre", "AliExpress"):
                self.assertNotIn(loja, balanco.texto_completo(n) + curto)
        self.assertIn("🟥 117 (9%) estavam mesmo mais baratas", balanco.texto_completo(NUMEROS))

    def test_arte_quadrada_e_branca(self):
        for n in (NUMEROS, dict(NUMEROS, caiu=0, igual=1098), dict(NUMEROS, caiu=1346, igual=0, caro=0)):
            imagem = Image.open(io.BytesIO(balanco.cartao(n, HOJE)))
            self.assertEqual((1080, 1080), imagem.size)
            self.assertTrue(all(c > 250 for c in imagem.getpixel((5, 5))))


    def test_telegram_tem_o_botao_da_pagina(self):
        with patch.object(balanco.post_com_arte, "no_telegram") as enviar, \
             patch.object(balanco.config, "SITE_PUBLICO_URL", "https://canaltabarato.com.br/"):
            balanco._no_telegram(NUMEROS, "https://canaltabarato.com.br/x.jpg", "k")
        self.assertIn(("📊 Ver o Raio-X completo", "https://canaltabarato.com.br/raio-x"), enviar.call_args.args[2])


class PublicacaoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.saiu = []
        self.falhas = {}

        def rede(nome):
            def publicar(n, url, chave):
                if self.falhas.get(nome):
                    self.falhas[nome] -= 1
                    raise RuntimeError("fora do ar")
                self.saiu.append((nome, n["total"], url, chave))
            return nome, publicar
        for alvo, nome, valor in ((store, "_DB", Path(self.tmp.name) / "postadas.db"),
                                  (balanco, "_redes", lambda: [rede("Telegram"), rede("Bluesky")]),
                                  (balanco.carrossel, "_hospedar", lambda imagens: ["https://canaltabarato.com.br/x.jpg"])):
            remendo = patch.object(alvo, nome, valor)
            remendo.start()
            self.addCleanup(remendo.stop)
        remendo = patch.object(balanco.site_publisher, "ler_balanco",
                               return_value=[[str(i), 80, 50, precos(100)] for i in range(120)])
        self.ler = remendo.start()
        self.addCleanup(remendo.stop)
        remendo = patch.object(balanco.site_publisher, "guardar_raio_x")
        self.guardar = remendo.start()
        self.addCleanup(remendo.stop)

    def rodar(self, dia=3, hora=18, **config):
        with patch.multiple(balanco.config, **{"BALANCO_ATIVO": True, **config}), patch("builtins.print"):
            return balanco.publicar_se_preciso(datetime(2027, 1, dia, hora, 5))

    def test_so_domingo_no_horario_e_uma_vez_por_rede(self):
        self.assertFalse(self.rodar(dia=4))
        self.assertFalse(self.rodar(hora=17))
        self.assertFalse(self.rodar(BALANCO_ATIVO=False))
        self.ler.assert_not_called()
        self.assertTrue(self.rodar())
        self.assertFalse(self.rodar(hora=19))
        self.assertEqual([("Telegram", 120), ("Bluesky", 120)], [s[:2] for s in self.saiu])
        self.assertEqual("balanco_descontos_2027-01-03", self.saiu[0][3])

    def test_numeros_ficam_no_site_uma_vez_e_tentam_de_novo_se_falhar(self):
        self.guardar.side_effect = [RuntimeError("fora do ar"), None]
        self.assertTrue(self.rodar())
        self.assertFalse(self.rodar(hora=19))      # já saiu nas redes: só guarda os números
        self.assertFalse(self.rodar(hora=20))
        self.assertEqual(2, self.guardar.call_count)
        dia, numeros = self.guardar.call_args.args
        self.assertEqual(("2027-01-03", 120, 120), (dia, numeros["total"], numeros["caiu"]))
        self.assertEqual((2, 1), (len(self.saiu), self.ler.call_count))

    def test_falha_em_uma_rede_tenta_de_novo_sem_repetir_a_outra_nem_a_consulta(self):
        self.falhas["Telegram"] = 1
        self.assertTrue(self.rodar())
        self.assertTrue(self.rodar(hora=19))
        self.assertEqual(["Bluesky", "Telegram"], [s[0] for s in self.saiu])
        self.assertEqual(1, self.ler.call_count)

    def test_desiste_depois_de_tres_falhas(self):
        self.falhas["Telegram"] = 9
        for minuto in range(4):
            self.rodar(hora=18 + minuto % 3)
        self.assertEqual(6, self.falhas["Telegram"])

    def test_semana_com_poucas_ofertas_ou_site_fora_fica_sem_post(self):
        self.ler.return_value = self.ler.return_value[:99]
        self.assertFalse(self.rodar())
        self.ler.side_effect = RuntimeError("fora")
        self.assertFalse(self.rodar(dia=10))
        self.assertEqual([], self.saiu)


if __name__ == "__main__":
    unittest.main()
