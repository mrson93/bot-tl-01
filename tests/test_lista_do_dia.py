import os
import tempfile
import unittest
from datetime import datetime, timedelta
from unittest.mock import Mock, patch

import buffer_x
import instagram_stories
import lista_do_dia
import main
import store
import telegram_ritmo
import turnos


def hora(h, minuto=0, dia=28):
    return datetime(2026, 12, dia, h, minuto, tzinfo=main.FUSO_BRASILIA)


def oferta(oid="shopee_1", **extra):
    return {"oferta_id": oid, "fonte": "Shopee", "productName": "Fone", "price": 50.0,
            "productUrl": "https://shopee.com.br/x", "_motivo": "inedita", **extra}


class ListaDoDia(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        for remendo in (patch.object(store, "_DB", os.path.join(pasta.name, "b.db")),
                        patch.object(main.config, "LISTA_DO_DIA", 28),
                        patch.object(main.config, "TELEGRAM_MELHORES_DIA", 28),
                        patch.object(main.config, "TELEGRAM_MELHORES_ATE", "2027-01-10")):
            remendo.start()
            self.addCleanup(remendo.stop)
        for n in range(1, 81):
            store.registrar_nota_publicada(n)

    def relogio(self, agora):
        for remendo in (patch.object(lista_do_dia, "_agora", side_effect=lambda a=None: a or agora),
                        patch.object(telegram_ritmo, "_agora", side_effect=lambda a=None: a or agora)):
            remendo.start()
            self.addCleanup(remendo.stop)

    def test_reserva_acompanha_o_que_falta_no_turno(self):
        self.assertEqual(9, lista_do_dia.reserva(hora(12)))
        for n in range(4):
            lista_do_dia.entrou(f"o{n}", hora(13, n))
        self.assertEqual(5, lista_do_dia.reserva(hora(14)))
        self.assertEqual(2, lista_do_dia.reserva(hora(17, 30)))    # só restam duas rodadas
        self.assertEqual(13, lista_do_dia.reserva(hora(18)))       # turno novo, conta nova
        self.assertEqual(1, lista_do_dia.reserva(hora(23, 50)))    # o bot para à meia-noite
        self.assertEqual(0, lista_do_dia.reserva(hora(0, 10, 29)))

    def test_a_de_ontem_ja_e_atrasada(self):
        lista_do_dia.entrou("a", hora(22))
        self.assertTrue(lista_do_dia.contem("a", hora(23)))
        self.assertFalse(lista_do_dia.contem("a", hora(8, dia=29)))
        self.assertFalse(lista_do_dia.contem("b", hora(23)))
        self.assertEqual([11, 17, 23], [h for h in range(24) if lista_do_dia.hora_das_sobras(hora(h))])

    def test_enquanto_dura_o_teste_vale_a_escolha_do_telegram(self):
        self.relogio(hora(15))
        with patch.object(main, "pontuacao", side_effect=AssertionError("não escolhe de novo")):
            self.assertTrue(main._na_lista_do_dia(oferta("a"), {"Telegram": "✅ publicado"}))
            self.assertTrue(main._na_lista_do_dia(oferta("b"), {"Telegram": "❌ falhou"}))
            self.assertFalse(main._na_lista_do_dia(oferta("c"), {"Telegram": main.FORA_DO_TELEGRAM}))
        # Volta para completar outra rede: a da lista mantém a vaga, a outra não ganha uma.
        self.assertTrue(main._na_lista_do_dia(oferta("a", _motivo="canal_pendente"), {}))
        for situacao in ("✅ já entregue", "⏭ já tinha ficado fora", main.FORA_DO_TELEGRAM):
            self.assertFalse(main._na_lista_do_dia(oferta("c", _motivo="canal_pendente"), {"Telegram": situacao}))

    def test_depois_do_teste_a_lista_escolhe_sozinha(self):
        depois = datetime(2027, 1, 12, 15, tzinfo=main.FUSO_BRASILIA)
        self.relogio(depois)
        self.assertFalse(telegram_ritmo.ativo())
        for nota, esperado in ((80, True), (1, False)):
            with patch.object(main, "pontuacao", return_value=nota):
                self.assertEqual(esperado, main._na_lista_do_dia(oferta(f"n{nota}"), {"Telegram": "✅ publicado"}))
        for n in range(9):
            lista_do_dia.entrou(f"o{n}", depois)
        with patch.object(main, "pontuacao", return_value=80):      # a parte da tarde já está completa
            self.assertFalse(main._na_lista_do_dia(oferta("z"), {"Telegram": "✅ publicado"}))
            self.assertTrue(main._na_lista_do_dia(oferta("m", _manual=True), {}))

    def test_repetida_que_achou_o_x_cheio_volta_para_ele(self):
        agora = main.datetime.now(main.FUSO_BRASILIA)
        antes = int((agora - timedelta(days=22)).timestamp())
        for canal in ("Telegram", "Bluesky", "X", "Instagram Stories"):
            store.registrar_entrega("a", canal, True, 50.0, "Shopee", agora=antes)
        volta = {"_motivo": "repescagem_boa"}
        self.assertEqual(["Telegram", "Bluesky", "Instagram Stories"],
                         self.publicar(oferta("a", **volta), sobra=False, x_cheio=True))
        self.assertTrue(lista_do_dia.falta_no_x("a"))
        self.assertEqual("canal_pendente", self.buscar("a")["_motivo"])
        # Com vaga, só o X recebe; depois disso, a oferta não volta mais.
        self.assertEqual(["X"], self.publicar(oferta("a", _motivo="canal_pendente"), sobra=False))
        self.assertFalse(lista_do_dia.falta_no_x("a"))
        self.assertIsNone(self.buscar("a"))
        self.assertEqual([], self.publicar(oferta("a", _motivo="canal_pendente"), sobra=True))

    def test_so_volta_para_o_x_o_que_ele_ainda_devia_receber(self):
        # Fora da lista: o X cheio não cria pendência.
        store.registrar_entrega("b", "X", True, 50.0, "Shopee", agora=1)
        self.publicar(oferta("b", _motivo="repescagem_boa"), sobra=False, telegram_fora=True, x_cheio=True)
        self.assertFalse(lista_do_dia.falta_no_x("b"))
        # Queda de preço que o X já recebeu por este preço também não.
        store.registrar_entrega("c", "X", True, 50.0, "Shopee")
        self.publicar(oferta("c", _motivo="queda_preco"), sobra=False, x_cheio=True)
        self.assertFalse(lista_do_dia.falta_no_x("c"))
        # A pendência acaba no fim do dia e com a lista desligada.
        lista_do_dia.faltou_no_x("d", hora(15))
        self.assertTrue(lista_do_dia.falta_no_x("d", hora(23)))
        self.assertFalse(lista_do_dia.falta_no_x("d", hora(8, dia=29)))
        with patch.object(main.config, "LISTA_DO_DIA", 0):
            self.assertFalse(lista_do_dia.falta_no_x("d", hora(23)))

    def buscar(self, oid):
        fonte = Mock(NOME="Shopee")
        fonte.buscar_ofertas.return_value = [oferta(oid, priceDiscountRate=40)]
        store.marcar_postada(oid, 50.0, 40, "Shopee")
        canais = [Mock(NOME=n) for n in ("Telegram", "Bluesky", "X", "Instagram Stories")]
        with patch.object(main, "canais_ativos", return_value=canais), \
             patch.object(main, "motivo_rejeicao_filtro", return_value=None), \
             patch.object(main, "aplicar_desconto_medido"), \
             patch.object(main, "completar_historicos"), \
             patch.object(main, "_ofertas_da_reserva", return_value=[]), \
             patch.object(main, "ofertas_mais_clicadas", return_value={}), \
             patch.object(main.site_publisher, "esta_configurado", return_value=False):
            achadas = main.buscar_candidatos(fonte)
        return achadas[0] if achadas else None

    def publicar(self, item, sobra, telegram_fora=False, x_cheio=False):
        fonte = Mock(NOME="Shopee")
        fonte.gerar_link.return_value = "https://s.shopee.com.br/x"
        canais = {n: Mock(NOME=n, TRACKING_ID="") for n in ("Telegram", "Bluesky", "X", "Instagram Stories")}
        for nome in lista_do_dia.REDES:
            canais[nome].sobra.return_value = sobra
        lista = list(canais.values())
        ativos = [c for c in lista if not (x_cheio and c.NOME == "X")]
        with patch.object(main, "_revalidar_antes_de_publicar", side_effect=lambda f, o: o), \
             patch.object(main, "canais_ativos", return_value=ativos), patch.object(main, "CANAIS", lista), \
             patch.object(main.config, "STORIES_OFERTAS_ATIVO", True), \
             patch.object(main, "_espera_no_bluesky", return_value=False), \
             patch.object(main, "_mandar_story_pronto"), \
             patch.object(main, "merece_buffer", return_value=True), \
             patch.object(main, "_fora_do_telegram",
                          return_value=main.FORA_DO_TELEGRAM if telegram_fora else ""), \
             patch.object(main.shortlinks, "esta_configurado", return_value=False), \
             patch.object(main.idempotencia, "reservar_oferta", return_value=True), \
             patch.object(main.site_publisher, "esta_configurado", return_value=True), \
             patch.object(main.site_publisher, "publicar"), \
             patch.object(main.monitor, "avisar_falha_total_publicacao"):
            main.publicar(fonte, item)
        return [nome for nome, canal in canais.items() if canal.postar.called]

    def test_vaga_guardada_so_para_as_melhores(self):
        self.relogio(hora(15))
        todas = ["Telegram", "Bluesky", "X", "Instagram Stories"]
        self.assertEqual(todas, self.publicar(oferta("a"), sobra=False))
        item = oferta("b")
        self.assertEqual(["Bluesky"], self.publicar(item, sobra=False, telegram_fora=True))
        self.assertIn("vaga guardada", item["_resultados"]["X"])
        self.assertEqual("✅ publicado", item["_resultados"]["Site"])
        self.assertEqual(todas[1:], self.publicar(oferta("c"), sobra=True, telegram_fora=True))
        with patch.object(main.config, "LISTA_DO_DIA", 0):          # desligada: como antes
            self.assertEqual(todas[1:], self.publicar(oferta("d"), sobra=False, telegram_fora=True))

    def test_pendente_que_sai_agora_no_telegram_tambem_tem_vaga(self):
        # 02/01/2027, 12h07: creatina no Telegram, no Bluesky e no X, e sem vaga nos Stories.
        self.relogio(hora(12, 7))
        self.assertEqual(["Telegram", "Bluesky", "X", "Instagram Stories"],
                         self.publicar(oferta("a", _motivo="canal_pendente"), sobra=False))
        self.assertTrue(lista_do_dia.contem("a"))
        # A que o Telegram já tinha recebido continua atrasada.
        store.registrar_entrega("b", "Telegram", True, 50.0, "Shopee")
        self.assertEqual(["Bluesky"], self.publicar(oferta("b", _motivo="canal_pendente"), sobra=False))

    def test_atrasadas_esperam_a_sobra(self):
        self.relogio(hora(15))
        lista_do_dia.entrou("a", hora(14))
        with patch.object(main, "merece_buffer", return_value=True) as merece:
            self.assertTrue(main._completa_no_buffer(oferta("a"), "X", lambda: False))
            self.assertFalse(main._completa_no_buffer(oferta("b"), "X", lambda: False))
            merece.assert_not_called()
            self.assertTrue(main._completa_no_buffer(oferta("b"), "X", lambda: True))
            merece.return_value = False
            self.assertFalse(main._completa_no_buffer(oferta("b"), "X", lambda: True))
            merece.return_value = True
            # A conta das vagas é do X: o Facebook segue a regra dele.
            self.assertTrue(main._completa_no_buffer(oferta("b"), "Facebook", lambda: False))
            with patch.object(main.config, "LISTA_DO_DIA", 0):
                self.assertTrue(main._completa_no_buffer(oferta("b"), "X", lambda: False))

    def test_sobra_do_x_conta_a_lista_e_os_cupons(self):
        def sobra(ofertas, cupons, reserva, em_24h=10):
            with patch.object(turnos, "janela", return_value=("tarde", 0, 1)), \
                 patch.object(store, "posts_canal_entre", return_value=ofertas), \
                 patch.object(store, "posts_canal_desde", return_value=em_24h), \
                 patch.object(buffer_x, "vagas_reservadas", return_value=0), \
                 patch.object(store, "cupons_avulsos", side_effect=lambda c, i, f=None: cupons if f else 0):
                return buffer_x.sobra(reserva)
        self.assertTrue(sobra(3, 0, 9))             # 15 - 3 - 2 dos cupons = 10 livres
        self.assertFalse(sobra(4, 0, 9))
        self.assertFalse(sobra(3, 4, 9))            # cupons a mais também ocupam vaga
        self.assertTrue(sobra(3, 0, 9, em_24h=43))
        self.assertFalse(sobra(3, 0, 9, em_24h=44))

    def test_sobra_dos_stories_guarda_folga_para_o_dia_seguinte(self):
        def sobra(no_turno, em_24h, reserva):
            with patch.object(turnos, "janela", return_value=("tarde", 0, 1)), \
                 patch.object(main.config, "TOP5_ATIVO", True), \
                 patch.object(store, "posts_canal_entre", return_value=no_turno), \
                 patch.object(store, "posts_canal_desde", return_value=em_24h):
                return instagram_stories.sobra(reserva)
        self.assertTrue(sobra(0, 10, 9))
        self.assertFalse(sobra(1, 10, 9))
        self.assertTrue(sobra(1, 25, 2))
        self.assertFalse(sobra(1, 26, 2))

    def test_a_parte_da_lista_cabe_em_cada_turno(self):
        for turno in ("manha", "tarde", "noite"):
            parte = telegram_ritmo.cota_do_turno(turno, 28)
            self.assertLessEqual(parte, turnos.COTAS["Instagram Stories com Top 5"][turno])
            self.assertLessEqual(parte + buffer_x.CUPONS_POR_TURNO, turnos.COTAS["X"][turno])

    def test_um_dia_cheio_nao_tira_a_vaga_das_melhores(self):
        """60 ofertas, metade boa: todas as da lista acham vaga no X e nos Stories."""
        feitos = {"X": [], "Instagram Stories": []}
        relogio, faltou = [hora(8)], []
        def entre(canal, inicio, fim):
            return sum(inicio <= t < fim for t in feitos[canal])
        with patch.object(lista_do_dia, "_agora", side_effect=lambda a=None: a or relogio[0]), \
             patch.object(turnos, "janela", wraps=turnos.janela) as janela, \
             patch.object(main.config, "TOP5_ATIVO", True), \
             patch.object(buffer_x, "vagas_reservadas", return_value=0), \
             patch.object(store, "cupons_avulsos", return_value=0), \
             patch.object(store, "posts_canal_entre", side_effect=entre), \
             patch.object(store, "posts_canal_desde", side_effect=lambda c, d: len(feitos[c])):
            original = janela._mock_wraps
            janela.side_effect = lambda agora=None: original(agora or relogio[0])
            escolhidas = {"manha": 0, "tarde": 0, "noite": 0}
            for n in range(60):
                relogio[0] = hora(8) + timedelta(minutes=16 * n)
                turno = original(relogio[0])[0]
                boa = n % 2 == 1 and escolhidas[turno] < telegram_ritmo.cota_do_turno(turno, 28)
                if boa:
                    escolhidas[turno] += 1
                    lista_do_dia.entrou(f"o{n}")
                for modulo in (buffer_x, instagram_stories):
                    _, inicio, fim = original(relogio[0])
                    cota = turnos.COTAS["X" if modulo is buffer_x else "Instagram Stories com Top 5"][turno]
                    cabe = entre(modulo.NOME, inicio, fim) < cota
                    if boa and not cabe:
                        faltou.append((modulo.NOME, n))
                    if cabe and (boa or modulo.sobra(lista_do_dia.reserva())):
                        feitos[modulo.NOME].append(relogio[0].timestamp())
        self.assertEqual([], faltou)
        self.assertGreaterEqual(sum(escolhidas.values()), 24)


if __name__ == "__main__":
    unittest.main()
