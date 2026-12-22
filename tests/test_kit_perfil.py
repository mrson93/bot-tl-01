import unittest

import kit_perfil


class KitPerfilTest(unittest.TestCase):
    def test_monta_todas_as_pecas_no_tamanho_do_instagram(self):
        pecas = kit_perfil.montar()
        self.assertEqual(6 + 2 * len(kit_perfil.DESTAQUES), len(pecas))
        for nome, imagem in pecas.items():
            esperado = kit_perfil.POST if nome.startswith("1-") else kit_perfil.STORY
            self.assertEqual(esperado, imagem.size, nome)


if __name__ == "__main__":
    unittest.main()
