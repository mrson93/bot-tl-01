"""Slides do carrossel: capa, 1 por produto e fechamento, na arte dos Stories.

Instagram em 4:5 (1080×1350). O Facebook junta as fotos do post numa montagem
de quadrados e cortava o topo e a base: para ele os slides saem em 1080×1080.
Cada slide é um JPEG de até 850 KB, o limite da hospedagem temporária do site.
"""
from PIL import Image, ImageDraw

import amazon
import desempenho
import design
import feed_card
import story_card as card

LARGURA, ALTURA, QUADRADO = feed_card.LARGURA, feed_card.ALTURA, feed_card.QUADRADO
LIMITE_BYTES = 850_000
ENDERECO_ACHADOS = "canaltabarato.com.br/achados"
# Regras do carrossel (14/12/2026), para não sair com cara de arte genérica:
# nenhum texto abaixo de 32 px (legível no celular) e título sem resto de
# selo/preço da loja.
FONTE_MINIMA = 32
UTIL = feed_card.UTIL


def titulo_do_slide(oferta):
    """Nome limpo: sem "60% off", "Termina amanhã" e preços colados do cartão."""
    bruto = amazon.limpar_titulo_do_cartao(" ".join(str(oferta.get("productName") or "").split()))
    if len(bruto) < 3:
        raise ValueError("Oferta sem nome legível para o carrossel")
    return design.titulo_legivel(bruto)


def gancho_da_capa(ofertas):
    """"Até 46% menor · a partir de R$ 43,02": o motivo para abrir."""
    quedas = [d["pct"] for d in (design.queda(o) for o in ofertas) if d]
    precos = [design._numero(o.get("price") or o.get("priceMin")) for o in ofertas]
    precos = [p for p in precos if p > 0]
    partes = []
    if quedas and max(quedas) >= 5:
        partes.append(f"até {max(quedas)}% menor")
    if precos:
        partes.append(f"a partir de {design.preco_texto(min(precos))}")
    texto = " · ".join(partes)
    return texto[:1].upper() + texto[1:]


def linha_de_confianca(oferta):
    """Até dois fatos reais que fazem confiar na oferta."""
    partes = []
    try:
        dias = int(oferta.get("menorPrecoLojaDias") or 0)
    except (TypeError, ValueError):
        dias = 0
    if dias >= 15:
        partes.append(f"menor preço em {dias} dias")
    nota = design._numero(oferta.get("ratingStar"))
    if nota >= 4.5:
        partes.append(f"nota {nota:.1f}".replace(".", ","))
    try:
        vendas = int(oferta.get("sales") or 0)
    except (TypeError, ValueError):
        vendas = 0
    if vendas >= 100:
        partes.append(f"{design.fmt._milhar(vendas)} vendidos")
    if desempenho.loja_oficial(oferta):
        partes.append("loja oficial")
    return " · ".join(partes[:2])


def titulo_da_capa(titulo_tema):
    """"COZINHA ATÉ R$ 50" vira "Cozinha até R$ 50"."""
    return titulo_tema.capitalize().replace("r$", "R$")


def capa(titulo_tema, fotos, ofertas=(), altura=ALTURA):
    """Tema, a maior queda com o menor preço e os achados numerados."""
    quadrado = altura == QUADRADO
    canvas = Image.new("RGB", (LARGURA, altura), design.BRANCO)
    draw = ImageDraw.Draw(canvas)
    design.logo(canvas, 40 if quadrado else 60, altura=66 if quadrado else 78, fundo=design.BRANCO)
    linhas, fonte = design.ajustar_junto(
        titulo_da_capa(titulo_tema), UTIL,
        (84, 76, 68, 60, 52) if quadrado else (104, 96, 88, 80, 72, 64, 56), "inter_forte", -0.045)
    y = (124 if quadrado else 170) + fonte.size
    for linha in linhas:
        design.centro_junto(draw, y, linha, fonte, aperto=-0.045)
        y += round(fonte.size * 1.08)
    y += round(66 - fonte.size * 1.08) + (0 if quadrado else 14)
    design.centro_junto(draw, y, gancho_da_capa(ofertas) or f"{len(fotos)} achados com preço em queda",
                        design.fonte(42, "inter"), design.CINZA_TEXTO, -0.02)
    # Na montagem do Facebook não há lado para arrastar: sem a chamada, sobra foto.
    design.mosaico(canvas, y + (40 if quadrado else 54), altura - (40 if quadrado else 130), fotos)
    if not quadrado:
        design.centro_junto(draw, altura - 60, "Arraste para o lado", design.fonte(44, "inter_semi"),
                            aperto=-0.02)
    return canvas


def slide_produto(numero, oferta, foto, altura=ALTURA):
    oferta = {**oferta, "productName": titulo_do_slide(oferta)}
    return feed_card.tela(oferta, foto, linha_de_confianca(oferta), altura, numero)


def fechamento(altura=ALTURA):
    quadrado = altura == QUADRADO
    canvas = Image.new("RGB", (LARGURA, altura), design.BRANCO)
    draw = ImageDraw.Draw(canvas)
    topo = 150 if quadrado else 240
    design.logo(canvas, topo, altura=100, fundo=design.BRANCO)
    # No Facebook cada achado já tem o link na legenda.
    links = "Links no texto do post" if quadrado else "Links no perfil"
    for texto, desce, tamanho, peso, cor, aperto in (
            ("Salva pra", 260, 124, "inter_forte", design.TINTA, -0.05),
            ("não perder.", 128, 124, "inter_forte", design.TINTA, -0.05),
            ("E manda pra quem precisa.", 92, 52, "inter", design.CINZA_TEXTO, -0.025),
            (links, 136, 52, "inter_semi", design.TINTA, -0.02),
            (ENDERECO_ACHADOS, 62, 44, "inter", design.CINZA_TEXTO, -0.02)):
        topo += desce
        design.centro_junto(draw, topo, texto, design.fonte(tamanho, peso), cor, aperto)
    design.centro_junto(draw, altura - 122, "Mais ofertas todo dia no Telegram: canal Tá Barato",
                        design.fonte(36, "inter"), design.CINZA_TEXTO, -0.02)
    design.centro_junto(draw, altura - 60, "#ad · preços podem mudar",
                        design.fonte(FONTE_MINIMA, "inter"), design.CINZA_TEXTO, -0.01)
    return canvas


def jpeg(imagem) -> bytes:
    try:
        return design.jpeg(imagem, LIMITE_BYTES)
    except RuntimeError as erro:
        raise ValueError("Slide do carrossel passou de 850 KB") from erro


def gerar(titulo_tema, ofertas, baixar=card._baixar_imagem, altura=ALTURA):
    """Lista de JPEGs: capa, um por oferta (na ordem) e fechamento."""
    fotos = [baixar(o.get("imageUrl")) for o in ofertas]
    slides = [capa(titulo_tema, fotos, ofertas, altura)]
    slides += [slide_produto(i, o, f, altura) for i, (o, f) in enumerate(zip(ofertas, fotos), 1)]
    slides.append(fechamento(altura))
    return [jpeg(s) for s in slides]
