import contextlib
import io
import unittest
from unittest.mock import patch

import catalogo_chamadas as cat
import desempenho
import main
import texto_natural as tn


def oferta(titulo, **extra):
    return {"oferta_id": "o1", "fonte": "Amazon", "productName": titulo, "price": 120, **extra}


class CatalogoTest(unittest.TestCase):
    def test_reconhece_produtos_que_ja_sairam_no_canal(self):
        casos = {
            "Ar Condicionado Hw Aufit Inverter Connect Wi-fi 9k Frio": "ar-condicionado",
            "GODZero Climatizador evaporativo portátil 17L com controle remoto": "climatizador",
            "Kit 2 Ventiladores 70cm Bivolt Industrial": "ventilador",
            "Panela de Pressão Vancouver Tramontina Vermelha 20 Cm 4,5L": "panela de pressão",
            "House Organizer Jogo de Panelas Antiaderente com Tampas de Vidro": "jogo de panelas",
            "Parafusadeira Furadeira De Impacto 12V Sem Fio": "parafusadeira",
            "Fritadeira Elétrica com Forno Electrolux EAF90": "air fryer",
            "Kit Creatina 100% Pura 300g + Coqueteleira Fuse": "creatina",
            "Motorola Moto G06 Dual Sim 128 gb": "celular",
            "Relógio Inteligente Smartwatch GPS Autônomo": "smartwatch",
            "Opk Original Relógio Masculino Quartzo": "relógio",
            "Roçadeira Aparador De Grama Cortador De Mato": "roçadeira",
            "Pacote 5 Carros Sortidos, Hot Wheels, Mattel": "carrinho Hot Wheels",
            "Finish Quantum, Detergente para Lava Louças em Tablete": "detergente",
            "Lavadora de Alta Pressão WAP Extreme Turbo 2800": "lavadora de alta pressão",
            "Impressora Cupom Epson Usb Serial Tm-t20x": "impressora de cupom",
            "Patinete Elétrico Drift Triciclo 36v Infantil Bluetooth": "patinete infantil",
            "Adega De Vinhos Brastemp Para 12 Garrafas": "adega",
            "Cama Elástica Eloria Pula Pula de 1.4m": "cama elástica",
        }
        for titulo, nome in casos.items():
            with self.subTest(titulo=titulo):
                self.assertEqual(nome, getattr(cat.reconhecer(titulo), "nome", None))

    def test_acessorio_ingrediente_e_saude_nao_herdam_a_chamada(self):
        for titulo in ("Suporte Articulado para Monitor 27", "Capa Galaxy S26 Silicone",
                       "Botão Compatível Air Fryer Mondial", "Máscara com Creatina 200ml",
                       "Hidratação Capilar com Creatina 1kg", "Tênis de Mesa Raquete Profissional",
                       "Sérum Íntimo Clareador Javône", "Numelvi 30 Comprimidos Cães",
                       "Cinta Pós Cirúrgica Emana", "Amêndoas- Idioma Português"):
            with self.subTest(titulo=titulo):
                self.assertIsNone(cat.reconhecer(titulo))
                self.assertEqual("", tn.abertura(oferta(titulo)))

    def test_frases_curtas_sem_promessa_nem_opiniao(self):
        nomes = set()
        for tipo in cat._CATALOGO:
            with self.subTest(tipo=tipo.nome):
                self.assertNotIn(tipo.nome, nomes)
                nomes.add(tipo.nome)
                self.assertIn(tipo.genero, ("m", "f"))
                self.assertTrue(tipo.uso)
                for termo in tipo.termos:
                    self.assertEqual(desempenho._normalizar(termo), termo)
                for frase in tipo.chamadas:
                    self.assertLessEqual(len(frase), 45)
                    self.assertNotRegex(frase.lower(), r"melhor|comprei|amei|garant|imperd|corre|clique|aprovad")

    def test_bebida_alcoolica_so_abre_com_fato(self):
        self.assertEqual("", tn.abertura(oferta("Whisky Johnnie Walker Red Label 1.0L")))
        self.assertIn("por menos de R$ 100", tn.abertura(oferta("Whisky Johnnie Walker Red Label 1.0L", price=95)))

    def test_abertura_diz_o_nome_do_produto_ou_para_que_serve(self):
        panela = "Panela de Pressão Vancouver Tramontina 4,5L"
        for i in range(20):
            self.assertRegex(tn.abertura(oferta(panela, price=172.98, oferta_id=f"p{i}")),
                             r"^Panela de pressão (saindo )?por menos de R\$ 200")
            self.assertIn(tn.abertura(oferta(panela, oferta_id=f"p{i}")),
                          cat.reconhecer(panela).chamadas)
        self.assertEqual("Essa panela de pressão teve mais de 2 mil compras no último mês",
                         tn.abertura(oferta(panela, comprasMes=2000)))

    def test_rodada_anota_o_que_falta_no_catalogo(self):
        class Fonte:
            NOME = "Amazon"
        def publicar(titulo):
            saida = io.StringIO()
            with patch.object(main, "_revalidar_antes_de_publicar", side_effect=lambda f, o: o), \
                 patch.object(main, "canais_ativos", return_value=[]), patch.object(main, "CANAIS", []), \
                 patch.object(main.site_publisher, "esta_configurado", return_value=False), \
                 contextlib.redirect_stdout(saida):
                main.publicar(Fonte, oferta(titulo))
            return saida.getvalue()
        self.assertIn("Sem tipo no catálogo de chamadas: Geringonça Xyz", publicar("Geringonça Xyz"))
        self.assertNotIn("Sem tipo", publicar("Ventilador de Mesa 40cm"))
        self.assertNotIn("Sem tipo", publicar("Sérum Íntimo Clareador"))


if __name__ == "__main__":
    unittest.main()
