import unittest
from unittest import mock

import requests

import monitor_precos as mp

AGORA = 1_796_600_000


def erro_http(status):
    resposta = requests.Response()
    resposta.status_code = status
    return requests.HTTPError(f"{status} Client Error", response=resposta)


class LeituraDaExtensaoTest(unittest.TestCase):
    """Catálogo do Mercado Livre: a API responde 403; vale a leitura da página feita pela extensão."""

    produto = {"id": 7, "loja": "mercadolivre", "id_produto": "MLB15345937", "tipo": "catalogo"}

    def coletar(self, efeito, leituras_extensao):
        with mock.patch.object(mp.mercadolivre_api, "esta_configurada", return_value=True), \
             mock.patch.object(mp.mercadolivre_api, "ler_monitorado", side_effect=efeito), \
             mock.patch.object(mp, "_leituras_da_extensao", return_value=leituras_extensao) as ext, \
             mock.patch.object(mp.time, "time", return_value=AGORA), \
             mock.patch.object(mp.time, "sleep"):
            return (*mp.coletar([self.produto], pausa=0), ext)

    def test_403_usa_a_leitura_recente_da_extensao(self):
        leituras, erros, ext = self.coletar(erro_http(403), {"MLB15345937": {
            "preco": 189.9, "disponivel": True, "nome": "Headset Havit", "lido_em": AGORA - 1800}})
        self.assertEqual(0, erros)
        leitura = leituras[7]
        self.assertEqual(189.9, leitura["preco"])
        self.assertTrue(leitura["disponivel"])
        self.assertEqual("https://www.mercadolivre.com.br/p/MLB15345937", leitura["url"])
        self.assertEqual(1, ext.call_count)

    def test_leitura_antiga_ou_ausente_conta_como_erro(self):
        leituras, erros, _ = self.coletar(erro_http(403), {"MLB15345937": {
            "preco": 189.9, "disponivel": True, "lido_em": AGORA - 4 * 3600}})
        self.assertEqual(({}, 1), (leituras, erros))
        leituras, erros, _ = self.coletar(erro_http(403), {})
        self.assertEqual(({}, 1), (leituras, erros))

    def test_outros_erros_nao_consultam_a_extensao(self):
        leituras, erros, ext = self.coletar(erro_http(500), {})
        self.assertEqual(({}, 1), (leituras, erros))
        ext.assert_not_called()

    def test_link_do_alerta_continua_com_codigo_de_afiliado(self):
        leitura = mp._leitura_da_extensao(self.produto, {"MLB15345937": {
            "preco": 189.9, "disponivel": True, "lido_em": AGORA}}, AGORA)
        with mock.patch.object(mp.mercadolivre_api.config, "MERCADOLIVRE_AFILIADO_PARAMETROS",
                               "matt_word=canaltabarato&matt_tool=71195511"):
            link = mp._link_afiliado(self.produto, leitura, "alerta")
        self.assertIn("matt_tool=71195511", link)
        self.assertTrue(link.startswith("https://www.mercadolivre.com.br/p/MLB15345937?"))

    def test_anuncio_inexistente_fica_marcado(self):
        leituras, erros, _ = self.coletar([None], {})
        self.assertTrue(leituras[7]["inexistente"])
        self.assertFalse(leituras[7]["disponivel"])


class SumidosTest(unittest.TestCase):
    sumido = {"id": 4, "loja": "mercadolivre", "id_produto": "MLB4079863189", "nome": None}

    def test_sai_depois_de_7_dias_sem_existir(self):
        leituras = {4: {"preco": None, "disponivel": False, "inexistente": True}}
        primeira = {"4": AGORA - 12 * 86400}
        self.assertEqual([self.sumido], mp.produtos_sumidos([self.sumido], leituras, {}, primeira, AGORA))

    def test_anuncio_encerrado_que_a_api_ainda_devolve_tambem_sai(self):
        encerrado = {4: {"preco": None, "preco_antigo": None, "disponivel": False}}
        self.assertEqual([self.sumido], mp.produtos_sumidos([self.sumido], encerrado, {}, {"4": AGORA - 12 * 86400}, AGORA))

    def test_fica_se_e_recente_se_teve_preco_ou_se_so_esta_sem_estoque(self):
        inexistente = {4: {"preco": None, "disponivel": False, "inexistente": True}}
        self.assertEqual([], mp.produtos_sumidos([self.sumido], inexistente, {}, {"4": AGORA - 3 * 86400}, AGORA))
        historico = {"4": [["2026-12-04", 99.9]]}
        self.assertEqual([], mp.produtos_sumidos([self.sumido], inexistente, historico, {"4": AGORA - 30 * 86400}, AGORA))
        # Sem estoque, mas com preço: continua no monitor (pode voltar).
        sem_estoque = {4: {"preco": 120.0, "disponivel": False}}
        self.assertEqual([], mp.produtos_sumidos([self.sumido], sem_estoque, {}, {"4": AGORA - 30 * 86400}, AGORA))
        # Sem leitura nesta rodada (erro na API): não decide nada.
        self.assertEqual([], mp.produtos_sumidos([self.sumido], {}, {}, {"4": AGORA - 30 * 86400}, AGORA))

    def test_remove_no_site_e_avisa_o_admin(self):
        leituras = {4: {"preco": None, "disponivel": False, "inexistente": True}}
        dados = {"primeira_leitura": {"4": AGORA - 12 * 86400}, "historico": {}}
        with mock.patch.object(mp, "gravar") as gravar, mock.patch.object(mp, "_avisar_admin") as avisar:
            self.assertEqual([4], mp._remover_sumidos([self.sumido], leituras, dados, AGORA))
        gravar.assert_called_once_with({"remover": [4]})
        self.assertIn("Mercado Livre MLB4079863189", avisar.call_args.args[0])
        self.assertIn("sem preço e sem estoque", avisar.call_args.args[0])
        self.assertIn("alertas de preço dele foram encerrados", avisar.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
