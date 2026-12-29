"""Regras duras das artes: tamanho mínimo, margens, zona segura, fonte e desconto único."""
import contextlib
import io
import unittest
from unittest.mock import patch

from PIL import Image, ImageChops, ImageDraw

import carrossel_card
import design
import feed_card
import story_card
import telegram_poster
import top5
import video_reel

LINK = "https://go.canaltabarato.com.br/abc123"
NORMAL = {"productName": "Jogo de Panelas Antiaderente Tramontina Turim 10 Peças",
          "price": 189.9, "priceDiscountRate": 37, "fonte": "Shopee", "_media_30d": 259.9}
PIOR = {"productName": ("🔥 KIT 3 PEÇAS CONJUNTO ORGANIZADOR MULTIUSO DOBRÁVEL PARA "
                        "GUARDA-ROUPA CLOSET GAVETA COM DIVISÓRIAS TECIDO NÃO TECIDO "
                        "PREMIUM ENVIO IMEDIATO PROMOÇÃO BLACK FRIDAY"),
        "price": 12345.67, "priceDiscountRate": 38, "fonte": "Mercado Livre",
        "_media_30d": 15999.0}


@contextlib.contextmanager
def registrar_textos():
    """Guarda (texto, tamanho da fonte, caixa na tela) de cada draw.text."""
    original = ImageDraw.ImageDraw.text
    textos = []

    def escrever(self, xy, texto, *args, **kwargs):
        fonte = kwargs.get("font")
        caixa = self.textbbox(xy, texto, font=fonte, anchor=kwargs.get("anchor"))
        textos.append((texto, getattr(fonte, "size", 0), caixa, self.im.size))
        return original(self, xy, texto, *args, **kwargs)

    with patch.object(ImageDraw.ImageDraw, "text", escrever):
        yield textos


def foto():
    return Image.new("RGB", (700, 500), "red")


def gerar_tudo(oferta, imagem):
    """[(nome, textos)] de cada arte, gerada de verdade."""
    resultado = []
    with patch.object(story_card, "_baixar_imagem", return_value=imagem):
        for nome, gerar in (
            ("story", lambda: story_card.gerar(oferta, LINK)),
            ("feed", lambda: feed_card.gerar(oferta)),
            ("capa", lambda: carrossel_card.capa("Casa até R$ 50", [imagem] * 5)),
            ("slide", lambda: carrossel_card.slide_produto(5, oferta, imagem)),
            ("fechamento", carrossel_card.fechamento),
            ("capa_quadrada", lambda: carrossel_card.capa(
                "Presentes até R$ 100 para quem tem pressa", [imagem] * 5, altura=1080)),
            ("slide_quadrado", lambda: carrossel_card.slide_produto(5, oferta, imagem, 1080)),
            ("fechamento_quadrado", lambda: carrossel_card.fechamento(1080)),
            ("top5_oferta", lambda: top5.cartao(5, oferta, imagem)),
            ("top5_capa", lambda: top5.capa("TOP 5 DA NOITE", [oferta] * 5, [foto()] * 5)),
            ("top5_fechamento", top5.fechamento),
        ):
            with registrar_textos() as textos:
                gerar()
            resultado.append((nome, textos))
    if imagem is not None:
        for indice, cena in enumerate(("gancho", "foto", "preco", "chamada")):
            with registrar_textos() as textos:
                video_reel.cenas(oferta, LINK, imagem)[indice]
            resultado.append((f"reel_{cena}", textos))
    return resultado


class RegrasDasArtesTest(unittest.TestCase):
    def casos(self):
        for oferta in (NORMAL, PIOR):
            for imagem in (foto(), None):
                for nome, textos in gerar_tudo(oferta, imagem):
                    self.assertTrue(textos, f"nenhum texto registrado na arte {nome}")
                    yield nome, textos

    def test_nenhum_texto_menor_que_o_minimo_nem_fora_da_margem(self):
        for nome, textos in self.casos():
            for texto, tamanho, (x0, y0, x1, y1), (largura, altura) in textos:
                with self.subTest(arte=nome, texto=texto[:30]):
                    # Só o "#ad" pode ser menor (as artes registram letra a letra).
                    minimo = design.AD_TAMANHO if texto in design.AD else design.TEXTO_MINIMO
                    self.assertGreaterEqual(tamanho, minimo)
                    self.assertGreaterEqual(x0, 40)
                    self.assertLessEqual(x1, largura - 40)
                    self.assertGreaterEqual(y0, 40)
                    self.assertLessEqual(y1, altura - 30)

    def test_story_e_reel_deixam_texto_fora_das_faixas_do_instagram(self):
        for nome, textos in self.casos():
            if not nome.startswith(("story", "top5", "reel_")):
                continue
            fim = video_reel.ZONA_FIM if nome.startswith("reel_") else story_card.ZONA_FIM
            for texto, _, (_, y0, _, y1), _ in textos:
                with self.subTest(arte=nome, texto=texto[:30]):
                    self.assertGreaterEqual(y0, story_card.ZONA_TOPO)
                    self.assertLessEqual(y1, fim)

    def test_textos_nao_tem_caracteres_sem_desenho_na_fonte(self):
        for nome, textos in self.casos():
            for texto, *_ in textos:
                with self.subTest(arte=nome, texto=texto[:30]):
                    peso = "semi" if nome.startswith("reel_") else "inter_semi"
                    self.assertTrue(all(design.tem_glifo(c, peso) for c in texto), texto)

    def test_mesmo_desconto_em_todas_as_artes(self):
        for nome, textos in gerar_tudo(NORMAL, foto()):
            if nome == "reel_preco":
                with self.subTest(arte=nome):
                    selos = [t for t, *_ in textos if t.startswith("-") and t.endswith("%")]
                    self.assertEqual(["-27%"], selos)
            elif nome in ("story", "top5_oferta", "feed", "slide", "slide_quadrado"):
                with self.subTest(arte=nome):  # escrito letra a letra, sem selo
                    frase = "".join(t for t, *_ in textos)
                    self.assertEqual(1, frase.count("27% menor"))
                    self.assertEqual(1, frase.count("%"))

    def test_artes_saem_no_tamanho_e_no_limite_de_bytes(self):
        with patch.object(story_card, "_baixar_imagem", return_value=foto()):
            story = story_card.gerar(PIOR, LINK)
            feed = feed_card.gerar(PIOR)
        self.assertEqual((1080, 1920), Image.open(io.BytesIO(story)).size)
        self.assertEqual((1080, 1350), Image.open(io.BytesIO(feed)).size)
        self.assertLessEqual(len(story), 850_000)
        self.assertLessEqual(len(feed), feed_card.MAX_JPEG)


class FotoDoStoryTest(unittest.TestCase):
    CAIXA = (72, 600, 1008, 1500)

    def colar(self, imagem):
        canvas = Image.new("RGB", (1080, 1920), "white")
        design.foto_solta(canvas, self.CAIXA, imagem)
        pintado = ImageChops.difference(canvas, Image.new("RGB", canvas.size, "white"))
        return canvas, pintado.getbbox()

    def test_fundo_branco_ou_quase_branco_some_e_o_produto_cresce(self):
        for fundo in ("#FFFFFF", "#F6F6F6"):
            with self.subTest(fundo=fundo):
                imagem = Image.new("RGB", (900, 900), fundo)
                imagem.paste("#204080", (300, 400, 600, 500))
                _, (x0, y0, x1, y1) = self.colar(imagem)
                # 300 px de produto viram 600 (o dobro é o limite), sem moldura em volta.
                self.assertAlmostEqual(600, x1 - x0, delta=12)
                self.assertAlmostEqual(200, y1 - y0, delta=12)

    def test_foto_com_cenario_entra_inteira_e_arredondada(self):
        canvas, (x0, y0, x1, y1) = self.colar(Image.new("RGB", (800, 600), "#886644"))
        self.assertAlmostEqual(800 / 600, (x1 - x0) / (y1 - y0), delta=0.01)
        self.assertEqual((255, 255, 255), canvas.getpixel((x0, y0)))

    def test_foto_vazia_ou_minuscula_nao_derruba_a_arte(self):
        for imagem in (None, Image.new("RGB", (4, 4), "white"),
                       Image.new("RGB", (600, 600), "white")):
            self.colar(imagem)


class CapaTest(unittest.TestCase):
    def test_foto_alta_de_fundo_liso_entra_inteira_no_quadro_largo(self):
        foto_alta = Image.new("RGB", (600, 600), "#AA6633")
        foto_alta.paste("#101010", (250, 10, 350, 590))  # produto de ponta a ponta
        quadro = design._quadro(foto_alta, 490, 300)
        self.assertEqual((490, 300), quadro.size)
        coluna = [quadro.getpixel((245, y)) for y in range(300)]
        self.assertGreater(sum(max(p) > 60 for p in coluna), 4)  # sobra fundo em cima e embaixo
        self.assertLess(max(abs(a - b) for a, b in zip(quadro.getpixel((3, 150)), (170, 102, 51))), 6)

    def test_cenario_cobre_o_quadro_e_sem_foto_fica_cinza(self):
        cena = Image.linear_gradient("L").resize((600, 600)).convert("RGB")
        self.assertEqual((490, 300), design._quadro(cena, 490, 300).size)
        cinza = design._quadro(None, 490, 300)
        self.assertEqual({(245, 245, 247)}, set(cinza.getdata()))


class DescontoTest(unittest.TestCase):
    def test_ordem_media_preco_normal_e_loja(self):
        self.assertEqual("média de 30 dias", design.queda(NORMAL)["rotulo"])
        normal = {"price": 80, "_historico_preco": {"mediana": 100, "dias_observados": 10}}
        self.assertEqual(("preço normal", 20), (design.queda(normal)["rotulo"],
                                                design.queda(normal)["pct"]))
        self.assertEqual("antes", design.queda({"price": 60, "priceDiscountRate": 40})["rotulo"])
        self.assertIsNone(design.queda({"price": 60, "priceDiscountRate": 2}))
        self.assertIsNone(design.queda({"price": 0, "priceDiscountRate": 40}))

    def test_preco_anterior_e_o_que_a_loja_informa(self):
        oferta = {"price": 62.07, "priceDiscountRate": 76, "precoOriginal": 259.99}
        self.assertEqual(259.99, design.queda(oferta)["antes"])
        # Sem relação com o desconto anunciado: vale a conta pela porcentagem.
        self.assertAlmostEqual(258.625, design.queda({**oferta, "precoOriginal": 900})["antes"])

    def test_imagem_mostra_o_mesmo_desconto_do_texto(self):
        for preco, de, pct in ((378.39, 699.99, 45), (90, 100, 10), (944.91, 1909.90, 50),
                               (180.47, 399.99, 54), (70, 100, 30)):
            with self.subTest(preco=preco, de=de):
                oferta = {"price": preco, "precoOriginal": de,
                          "priceDiscountRate": (1 - preco / de) * 100}
                self.assertEqual(pct, design.queda(oferta)["pct"])
                self.assertEqual(f" (-{pct}%)", telegram_poster.sufixo_desconto(oferta))

    def test_desconto_inflado_da_loja_nao_aparece(self):
        inflado = {"price": 99, "priceDiscountRate": 60,
                   "_historico_preco": {"mediana": 100, "dias_observados": 20}}
        self.assertIsNone(design.queda(inflado))
        self.assertIsNone(video_reel.precos(inflado))


class TituloTest(unittest.TestCase):
    def test_caixa_alta_ganha_iniciais_mas_siglas_e_medidas_ficam(self):
        for bruto, esperado in {
            "KIT 3 PEÇAS ORGANIZADOR USB LED 4K NÃO TECIDO":
                "Kit 3 Peças Organizador USB LED 4K Não Tecido",
            "FRAN BY FRANCINY EHLKE Base Mate Real Filter C-02":
                "Fran by Franciny Ehlke Base Mate Real Filter C-02",
            "MICRO-ONDAS ELECTROLUX 31L EM AÇO INOX 220V":
                "Micro-Ondas Electrolux 31L em Aço Inox 220V",
            "RELÓGIO À PROVA D'ÁGUA": "Relógio à Prova D'Água",
            "DE LINHO A BERMUDA": "De Linho a Bermuda",
        }.items():
            with self.subTest(bruto):
                self.assertEqual(esperado, design.titulo_legivel(bruto))

    def test_maiuscula_no_meio_da_palavra_e_consertada(self):
        # Títulos reais da Shopee (29/12/2026); marcas com maiúscula no meio ficam.
        for bruto, esperado in {
            "Escorredor De LouçA De Aço InoxidáVel 2 Andares": "Escorredor De Louça De Aço Inoxidável 2 Andares",
            "Spray Bucal HáLito Puro": "Spray Bucal Hálito Puro",
            "Capa iPhone 15 e Loção CeraVe 5000mAh": "Capa iPhone 15 e Loção CeraVe 5000mAh",
            "Café Água Óleo": "Café Água Óleo",
        }.items():
            with self.subTest(bruto):
                self.assertEqual(esperado, design.titulo_legivel(bruto))
                self.assertEqual(esperado, telegram_poster.limpar_titulo(bruto))

    def test_titulo_normal_fica_como_veio(self):
        titulo = "Air Fryer Philco 4L Preta PFR15PG"
        self.assertEqual(titulo, design.titulo_legivel(titulo))

    def test_emoji_e_reticencias_do_catalogo_saem(self):
        self.assertEqual("Mini Video Game 400 Jogos",
                         design.titulo_legivel("🔥 Mini Video Game 400 Jogos..."))


if __name__ == "__main__":
    unittest.main()
