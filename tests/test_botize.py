import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import botize
import store

PAGINA = ('<a href="https://www.amazon.com.br/dp/B0FNY5CGX3/?tag=canaltb-botize-20">COMPRAR</a>'
          '<a href="https://www.amazon.com.br/prime?tag=canaltb-botize-20">Prime</a>'
          '<a href="https://www.amazon.com.br/dp/B000000BOT/?tag=canaltb-telegram-20">do bot</a>')


class BotizeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = patch.object(store, "_DB", Path(self.tmp.name) / "estado.db")
        self.p.start()
        botize._lidos["em"] = None

    def tearDown(self):
        self.p.stop()
        self.tmp.cleanup()

    def test_so_os_produtos_com_a_tag_do_botize(self):
        self.assertEqual({"B0FNY5CGX3"}, botize.asins_na_pagina(PAGINA))

    def test_guarda_por_48_h_e_le_a_pagina_uma_vez_por_execucao(self):
        sessao = Mock(get=Mock(return_value=Mock(status_code=200, text=PAGINA)))
        agora = int(time.time())
        with patch.object(botize.config, "BOTIZE_DEDUPE_HORAS", 48), \
             patch.object(botize.config, "TELEGRAM_CHANNEL", "-1001452492355"):
            self.assertEqual({"B0FNY5CGX3"}, botize.asins_recentes(agora, sessao))
            botize.asins_recentes(agora, sessao)
            self.assertEqual(1, sessao.get.call_count)
            self.assertIn("t.me/s/CanalTaBarato", sessao.get.call_args.args[0])
            # Depois de 48 h o produto volta a poder sair pelo bot.
            store._definir_estado("botize_asins", json.dumps({"B0FNY5CGX3": agora - 49 * 3600}))
            self.assertEqual(set(), botize.asins_recentes(agora, sessao))


if __name__ == "__main__":
    unittest.main()
