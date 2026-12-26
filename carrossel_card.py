"""Slides do carrossel: capa, 1 por produto e fechamento.

Instagram em 4:5 (1080×1350). O Facebook junta as fotos do post numa montagem
de quadrados e cortava o topo e a base: para ele os slides saem em 1080×1080.

Usa os blocos de design.py (logo, cartão da foto, bloco de preço) e o
download de fotos dos Stories. Cada slide sai em JPEG de até 850 KB, o limite
da hospedagem temporária do site.
"""
from PIL import Image, ImageDraw, ImageOps

import amazon
import desempenho
import design
import story_card as card

LARGURA, ALTURA = 1080, 1350
QUADRADO = 1080
LIMITE_BYTES = 850_000
ENDERECO_ACHADOS = "canaltabarato.com.br/achados"
MARGEM_BASE = 50
# Regras do carrossel (14/12/2026), para não sair com cara de arte genérica:
# nenhum texto abaixo de 32 px (legível no celular), "R$" sempre junto do
# número (design.quebrar), título sem resto de selo/preço da loja.
FONTE_MINIMA = 32


def titulo_do_slide(oferta):
    """Nome limpo: sem "60% off", "Termina amanhã" e preços colados do cartão."""
    bruto = amazon.limpar_titulo_do_cartao(" ".join(str(oferta.get("productName") or "").split()))
    if len(bruto) < 3:
        raise ValueError("Oferta sem nome legível para o carrossel")
    return design.titulo_legivel(bruto)


def gancho_da_capa(ofertas):
    """"até -46% · a partir de R$ 43,02": o motivo para arrastar."""
    quedas = [d["pct"] for d in (design.queda(o) for o in ofertas) if d]
    precos = [design._numero(o.get("price") or o.get("priceMin")) for o in ofertas]
    precos = [p for p in precos if p > 0]
    partes = []
    if quedas and max(quedas) >= 5:
        partes.append(f"até -{max(quedas)}%")
    if precos:
        partes.append(f"a partir de {design.preco_texto(min(precos))}")
    return " · ".join(partes)


def economia(oferta):
    """"você economiza R$ 123,00", só quando a queda é medida e passa de R$ 1."""
    dados = design.queda(oferta)
    if not dados or dados["antes"] - dados["hoje"] < 1:
        return ""
    return f"você economiza {design.preco_texto(dados['antes'] - dados['hoje'])}"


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


def _base(fundo=design.AMARELO, altura=ALTURA):
    canvas = Image.new("RGB", (LARGURA, altura), fundo)
    if altura == QUADRADO:
        design.logo(canvas, 34, altura=74, fundo=fundo)
    else:
        design.logo(canvas, 50, altura=96, fundo=fundo)
    return canvas, ImageDraw.Draw(canvas)


def capa(titulo_tema, fotos, ofertas=(), escura=False, altura=ALTURA):
    """Título do tema, o gancho (maior queda e menor preço), o primeiro achado
    em destaque e os demais em miniatura: no feed, 5 miniaturas iguais ficavam
    pequenas demais para dizer o que tem dentro. A versão escura alterna com a
    amarela, para o feed não virar uma parede da mesma capa."""
    cor = design.AMARELO if escura else design.TINTA
    quadrado = altura == QUADRADO
    canvas, draw = _base(design.TINTA if escura else design.AMARELO, altura)
    linhas, fonte = design.ajustar(draw, titulo_tema, 960, 210 if quadrado else 260,
                                   (96, 88, 80, 72, 64) if quadrado else (104, 96, 88, 80, 72),
                                   peso="forte", max_linhas=3, cortar=True)
    y = design.texto_centro(draw, 132 if quadrado else 200, linhas, fonte, cor=cor)
    texto_gancho = gancho_da_capa(ofertas) or f"{len(fotos)} achados com preço em queda"
    f_gancho = design.fonte(44, "forte")
    caixa = design.pilula(draw, (LARGURA // 2, y + 30 + 33), texto_gancho, f_gancho,
                          fundo=design.VERMELHO, folga=32, altura=66)
    lado, vao = 180, 24
    # Na montagem do Facebook não há lado para arrastar: sem a chamada, sobra foto.
    linha_mini = altura - (44 if quadrado else 150) - lado
    design.cartao_foto(canvas, (design.MARGEM, int(caixa[3]) + 32, LARGURA - design.MARGEM,
                                linha_mini - vao), fotos[0] if fotos else None, numero=1)
    resto = list(fotos[1:5])
    inicio_x = (LARGURA - (len(resto) * lado + (len(resto) - 1) * vao)) // 2
    for i, foto in enumerate(resto):
        x = inicio_x + i * (lado + vao)
        draw.rounded_rectangle((x, linha_mini, x + lado, linha_mini + lado), radius=24,
                               fill=design.BRANCO)
        if foto is not None:
            ajustada = ImageOps.contain(foto, (lado - 28, lado - 28), Image.Resampling.LANCZOS)
            canvas.paste(ajustada, (x + (lado - ajustada.width) // 2,
                                    linha_mini + (lado - ajustada.height) // 2))
    if not quadrado:
        design.texto_centro(draw, altura - 104, "arrasta pro lado »", design.fonte(52, "forte"),
                            cor=cor)
    return canvas


def slide_produto(numero, oferta, foto, altura=ALTURA):
    canvas, draw = _base(altura=altura)
    base = altura - MARGEM_BASE
    titulo = titulo_do_slide(oferta)
    texto_economia, confianca = economia(oferta), linha_de_confianca(oferta)
    f_economia = design.fonte(40, "forte")
    f_confianca = design.fonte(34, "semi")
    fim_preco = base - 44 - (60 if texto_economia else 0)
    preco_topo = fim_preco - design.altura_preco(oferta, 112)
    topo_confianca = preco_topo - (24 + design.altura_linha(f_confianca) if confianca else 0)
    linhas, fonte = design.ajustar(draw, titulo, 960, 120, (46, 42, 38, 34),
                                   max_linhas=2, cortar=True)
    titulo_topo = topo_confianca - 24 - design.altura_bloco(linhas, fonte)
    design.cartao_foto(canvas, (design.MARGEM, 128 if altura == QUADRADO else 176,
                                LARGURA - design.MARGEM, titulo_topo - 32),
                       foto, numero=numero)
    design.texto_centro(draw, titulo_topo, linhas, fonte)
    if confianca:
        design.texto_centro(draw, topo_confianca, confianca, f_confianca, cor=design.CINZA)
    design.bloco_preco(draw, preco_topo, oferta, tamanho=112)
    if texto_economia:
        design.texto_centro(draw, fim_preco + 16, texto_economia, f_economia, cor=design.VERMELHO)
    design.texto_centro(draw, base - 14,
                        f"{oferta.get('fonte') or 'Loja'} · #ad · preço pode mudar",
                        design.fonte(FONTE_MINIMA, "semi"))
    return canvas


def fechamento(altura=ALTURA):
    canvas, draw = _base(altura=altura)
    quadrado = altura == QUADRADO
    y = design.texto_centro(draw, 200 if quadrado else 330, "Salva pra não perder", design.fonte(84, "forte"))
    y = design.texto_centro(draw, y + 18, "e manda pra quem precisa", design.fonte(46, "semi"))
    y = design.texto_centro(draw, y + (80 if quadrado else 110), "Links no perfil", design.fonte(72, "forte"))
    fonte = design.fonte(54, "forte")
    caixa = (design.MARGEM, y + 28, LARGURA - design.MARGEM, y + 140)
    draw.rounded_rectangle(caixa, radius=design.RAIO, fill=design.BRANCO)
    draw.text((LARGURA // 2, (caixa[1] + caixa[3]) // 2), ENDERECO_ACHADOS,
              font=fonte, fill=design.TINTA, anchor="mm")
    y = design.texto_centro(draw, caixa[3] + (90 if quadrado else 150), "Mais ofertas todo dia no Telegram:",
                            design.fonte(42, "semi"))
    design.texto_centro(draw, y + 12, "canal Tá Barato", design.fonte(48, "forte"))
    design.texto_centro(draw, altura - MARGEM_BASE - 14, "#ad · preços podem mudar",
                        design.fonte(FONTE_MINIMA, "semi"))
    return canvas


def jpeg(imagem) -> bytes:
    try:
        return design.jpeg(imagem, LIMITE_BYTES)
    except RuntimeError as erro:
        raise ValueError("Slide do carrossel passou de 850 KB") from erro


def gerar(titulo_tema, ofertas, baixar=card._baixar_imagem, escura=False, altura=ALTURA):
    """Lista de JPEGs: capa, um por oferta (na ordem) e fechamento."""
    fotos = [baixar(o.get("imageUrl")) for o in ofertas]
    slides = [capa(titulo_tema, fotos, ofertas, escura, altura)]
    slides += [slide_produto(i, o, f, altura) for i, (o, f) in enumerate(zip(ofertas, fotos), 1)]
    slides.append(fechamento(altura))
    return [jpeg(s) for s in slides]
