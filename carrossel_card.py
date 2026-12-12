"""Slides do carrossel do Instagram (1080×1350, 4:5): capa, 1 por produto e fechamento.

Usa as fontes, a logo e o download de fotos dos Stories. Cada slide sai em
JPEG de até 850 KB, o limite da hospedagem temporária do site.
"""
from io import BytesIO

from PIL import Image, ImageDraw, ImageOps

import story_card as card
import video_reel

LARGURA, ALTURA = 1080, 1350
AMARELO, PRETO, VERDE, CINZA, VERMELHO = "#FFC400", "#111111", "#0A7D32", "#666666", "#DD1111"
LIMITE_BYTES = 850_000
ENDERECO_ACHADOS = "canaltabarato.com.br/achados"


def _base(fundo="white"):
    canvas = Image.new("RGB", (LARGURA, ALTURA), fundo)
    draw = ImageDraw.Draw(canvas)
    card._desenhar_logo(canvas, draw)
    return canvas, draw


def _centro(draw, y, texto, fonte, cor=PRETO, largura=980):
    for linha in card._quebrar_completo(draw, texto, fonte, largura):
        x0, _, x1, _ = draw.textbbox((0, 0), linha, font=fonte)
        draw.text(((LARGURA - (x1 - x0)) // 2, y), linha, font=fonte, fill=cor)
        y += fonte.size + 14
    return y


def _colar(canvas, foto, caixa, fundo=None):
    x0, y0, x1, y1 = caixa
    if fundo:
        ImageDraw.Draw(canvas).rounded_rectangle(caixa, radius=28, fill=fundo)
    if foto is None:
        return
    margem = 14 if fundo else 0
    ajustada = ImageOps.contain(foto, (x1 - x0 - 2 * margem, y1 - y0 - 2 * margem),
                                Image.Resampling.LANCZOS)
    canvas.paste(ajustada, (x0 + (x1 - x0 - ajustada.width) // 2,
                            y0 + (y1 - y0 - ajustada.height) // 2))


def _titulo(draw, texto, y, largura=960, max_linhas=2, tamanho=50):
    fonte = card._fonte(tamanho, True)
    linhas = card._quebrar_completo(draw, texto, fonte, largura)
    if len(linhas) > max_linhas:
        linhas = linhas[:max_linhas]
        linhas[-1] = linhas[-1].rstrip(" ,.-:") + "…"
    for linha in linhas:
        x0, _, x1, _ = draw.textbbox((0, 0), linha, font=fonte)
        draw.text(((LARGURA - (x1 - x0)) // 2, y), linha, font=fonte, fill=PRETO)
        y += tamanho + 12
    return y


def capa(titulo_tema, fotos):
    canvas, draw = _base(AMARELO)
    fonte = card._fonte(96, True)
    linhas = card._quebrar_completo(draw, titulo_tema, fonte, 960)
    if len(linhas) > 3:
        fonte = card._fonte(78, True)
    y = _centro(draw, 280, titulo_tema, fonte, largura=960)
    # Miniaturas: 3 em cima e 2 embaixo, em cartões brancos.
    topo = max(y + 40, 640)
    lado = min(300, (ALTURA - 150 - topo - 30) // 2)
    posicoes = [(0, 0), (1, 0), (2, 0), (0.5, 1), (1.5, 1)]
    inicio_x = (LARGURA - (3 * lado + 2 * 30)) // 2
    for (coluna, linha), foto in zip(posicoes, fotos):
        x = int(inicio_x + coluna * (lado + 30))
        y0 = topo + linha * (lado + 30)
        _colar(canvas, foto, (x, y0, x + lado, y0 + lado), fundo="white")
    _centro(draw, ALTURA - 110, "arrasta pro lado  →", card._fonte(54, True))
    return canvas


def slide_produto(numero, oferta, foto):
    canvas, draw = _base()
    _colar(canvas, foto, (150, 260, 930, 800))
    draw.ellipse((50, 250, 230, 430), fill=AMARELO)
    fonte_n = card._fonte(110, True)
    x0, y0, x1, y1 = draw.textbbox((0, 0), str(numero), font=fonte_n)
    draw.text((140 - (x1 - x0) // 2 - x0, 340 - (y1 - y0) // 2 - y0), str(numero),
              font=fonte_n, fill=PRETO)
    y = _titulo(draw, video_reel._titulo_curto(oferta, 80), 830)
    valores = video_reel.precos(oferta)
    y = max(y + 20, 980)
    if valores:
        rotulo, antes, hoje, queda = valores
        legenda = "média de 30 dias" if rotulo.startswith("MÉDIA") else "antes"
        texto = f"{legenda}: {card._preco(antes)}"
        fonte = card._fonte(46)
        x0, ya, x1, yb = draw.textbbox((0, 0), texto, font=fonte)
        x = (LARGURA - (x1 - x0)) // 2
        draw.text((x, y), texto, font=fonte, fill=CINZA)
        meio = y + (yb - ya) // 2 + 8
        rotulo_w = draw.textbbox((0, 0), f"{legenda}: ", font=fonte)[2]
        draw.line((x + rotulo_w - 6, meio, x + (x1 - x0) + 6, meio), fill=VERMELHO, width=5)
        y += 70
        fonte_preco = card._fonte(108, True)
        preco = card._preco(hoje)
        selo = f"-{queda}%"
        fonte_selo = card._fonte(64, True)
        largura_preco = draw.textbbox((0, 0), preco, font=fonte_preco)[2]
        largura_selo = draw.textbbox((0, 0), selo, font=fonte_selo)[2] + 50
        x = (LARGURA - (largura_preco + 30 + largura_selo)) // 2
        draw.text((x, y), preco, font=fonte_preco, fill=VERDE)
        xs = x + largura_preco + 30
        draw.rounded_rectangle((xs, y + 14, xs + largura_selo, y + 114), radius=30, fill=VERMELHO)
        draw.text((xs + 25, y + 26), selo, font=fonte_selo, fill="white")
    else:
        _centro(draw, y + 60, card._preco(oferta.get("price")), card._fonte(108, True), VERDE)
    _centro(draw, ALTURA - 80, f"{oferta.get('fonte') or 'Loja'} · preço pode mudar",
            card._fonte(36), CINZA)
    return canvas


def fechamento():
    canvas, draw = _base(AMARELO)
    y = _centro(draw, 300, "SALVA PRA NÃO PERDER", card._fonte(80, True))
    y = _centro(draw, y + 10, "e manda pra quem precisa", card._fonte(54))
    y = _centro(draw, y + 90, "LINKS NO PERFIL", card._fonte(88, True))
    fonte = card._fonte(56, True)
    draw.rounded_rectangle((60, y + 20, 1020, y + 60 + fonte.size + 40), radius=36, fill="white")
    y = _centro(draw, y + 60, ENDERECO_ACHADOS, fonte)
    y = _centro(draw, y + 110, "Mais ofertas todo dia no canal", card._fonte(50, True))
    _centro(draw, y, "Tá Barato no Telegram", card._fonte(50, True))
    _centro(draw, ALTURA - 80, "#ad · preços podem mudar", card._fonte(36), "#333333")
    return canvas


def jpeg(imagem) -> bytes:
    for qualidade in (88, 80, 72, 64):
        saida = BytesIO()
        imagem.save(saida, "JPEG", quality=qualidade, optimize=True, progressive=True)
        if saida.tell() <= LIMITE_BYTES:
            return saida.getvalue()
    raise ValueError("Slide do carrossel passou de 850 KB")


def gerar(titulo_tema, ofertas, baixar=card._baixar_imagem):
    """Lista de JPEGs: capa, um por oferta (na ordem) e fechamento."""
    fotos = [baixar(o.get("imageUrl")) for o in ofertas]
    slides = [capa(titulo_tema, fotos)]
    slides += [slide_produto(i, o, f) for i, (o, f) in enumerate(zip(ofertas, fotos), 1)]
    slides.append(fechamento())
    return [jpeg(s) for s in slides]
