"""Slides do carrossel do Instagram (1080×1350, 4:5): capa, 1 por produto e fechamento.

Usa os blocos de design.py (logo, cartão da foto, bloco de preço) e o
download de fotos dos Stories. Cada slide sai em JPEG de até 850 KB, o limite
da hospedagem temporária do site.
"""
from PIL import Image, ImageDraw, ImageOps

import design
import story_card as card

LARGURA, ALTURA = 1080, 1350
LIMITE_BYTES = 850_000
ENDERECO_ACHADOS = "canaltabarato.com.br/achados"
RODAPE = 1300


def _base(fundo=design.AMARELO):
    canvas = Image.new("RGB", (LARGURA, ALTURA), fundo)
    design.logo(canvas, 50, altura=96, fundo=fundo)
    return canvas, ImageDraw.Draw(canvas)


def capa(titulo_tema, fotos):
    canvas, draw = _base()
    linhas, fonte = design.ajustar(draw, titulo_tema, 960, 260, (104, 96, 88, 80, 72),
                                   peso="forte", max_linhas=3, cortar=True)
    y = design.texto_centro(draw, 200, linhas, fonte)
    y = design.texto_centro(draw, y + 20, f"{len(fotos)} achados com preço em queda",
                            design.fonte(40, "semi"))
    # Miniaturas: 3 em cima e 2 embaixo, ocupando o espaço até a chamada.
    topo, base_grade, vao = y + 48, ALTURA - 140, 24
    lado = min(312, (base_grade - topo - vao) // 2,
               (LARGURA - 2 * design.MARGEM - 2 * vao) // 3)
    inicio_x = (LARGURA - (3 * lado + 2 * vao)) // 2
    topo += (base_grade - topo - (2 * lado + vao)) // 2
    posicoes = [(0, 0), (1, 0), (2, 0), (0.5, 1), (1.5, 1)]
    for (coluna, linha), foto in zip(posicoes, fotos):
        x = int(inicio_x + coluna * (lado + vao))
        y0 = topo + linha * (lado + vao)
        draw.rounded_rectangle((x, y0, x + lado, y0 + lado), radius=28, fill=design.BRANCO)
        if foto is not None:
            ajustada = ImageOps.contain(foto, (lado - 32, lado - 32), Image.Resampling.LANCZOS)
            canvas.paste(ajustada, (x + (lado - ajustada.width) // 2,
                                    y0 + (lado - ajustada.height) // 2))
    design.texto_centro(draw, ALTURA - 104, "arrasta pro lado »", design.fonte(52, "forte"))
    return canvas


def slide_produto(numero, oferta, foto):
    canvas, draw = _base()
    titulo = design.titulo_legivel(oferta.get("productName") or "Oferta")
    preco_topo = RODAPE - 44 - design.altura_preco(oferta, 112)
    linhas, fonte = design.ajustar(draw, titulo, 960, 120, (46, 42, 38, 34),
                                   max_linhas=2, cortar=True)
    titulo_topo = preco_topo - 28 - design.altura_bloco(linhas, fonte)
    design.cartao_foto(canvas, (design.MARGEM, 176, LARGURA - design.MARGEM, titulo_topo - 32),
                       foto, numero=numero)
    design.texto_centro(draw, titulo_topo, linhas, fonte)
    design.bloco_preco(draw, preco_topo, oferta, tamanho=112)
    design.texto_centro(draw, RODAPE - 14,
                        f"{oferta.get('fonte') or 'Loja'} · #ad · preço pode mudar",
                        design.fonte(design.TEXTO_MINIMO, "semi"))
    return canvas


def fechamento():
    canvas, draw = _base()
    y = design.texto_centro(draw, 330, "Salva pra não perder", design.fonte(84, "forte"))
    y = design.texto_centro(draw, y + 18, "e manda pra quem precisa", design.fonte(46, "semi"))
    y = design.texto_centro(draw, y + 110, "Links no perfil", design.fonte(72, "forte"))
    fonte = design.fonte(54, "forte")
    caixa = (design.MARGEM, y + 28, LARGURA - design.MARGEM, y + 140)
    draw.rounded_rectangle(caixa, radius=design.RAIO, fill=design.BRANCO)
    draw.text((LARGURA // 2, (caixa[1] + caixa[3]) // 2), ENDERECO_ACHADOS,
              font=fonte, fill=design.TINTA, anchor="mm")
    y = design.texto_centro(draw, caixa[3] + 150, "Mais ofertas todo dia no Telegram:",
                            design.fonte(42, "semi"))
    design.texto_centro(draw, y + 12, "canal Tá Barato", design.fonte(48, "forte"))
    design.texto_centro(draw, RODAPE - 14, "#ad · preços podem mudar",
                        design.fonte(design.TEXTO_MINIMO, "semi"))
    return canvas


def jpeg(imagem) -> bytes:
    try:
        return design.jpeg(imagem, LIMITE_BYTES)
    except RuntimeError as erro:
        raise ValueError("Slide do carrossel passou de 850 KB") from erro


def gerar(titulo_tema, ofertas, baixar=card._baixar_imagem):
    """Lista de JPEGs: capa, um por oferta (na ordem) e fechamento."""
    fotos = [baixar(o.get("imageUrl")) for o in ofertas]
    slides = [capa(titulo_tema, fotos)]
    slides += [slide_produto(i, o, f) for i, (o, f) in enumerate(zip(ofertas, fotos), 1)]
    slides.append(fechamento())
    return [jpeg(s) for s in slides]
