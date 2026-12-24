"""Gera o cartão 4:5 das ofertas no feed do Facebook e do X.

Foto do produto num cartão branco sobre cinza-claro e, embaixo, loja, nome,
preço com o selo de desconto e uma linha de fatos. O espaço que sobra vai
sempre para a foto: a medida é feita de baixo pra cima.
"""
from PIL import Image, ImageDraw

import design
import story_card as base
import telegram_poster as fmt
import texto_natural


LARGURA = 1080
ALTURA = 1350
MAX_JPEG = 1_000_000
MARGEM = 72
UTIL = LARGURA - 2 * MARGEM
BORDA_FOTO = 40
FOTO_MINIMA = 420
RODAPE_BASE = 1298
FATOS_BASE = 1226
PRECO_BASE = 1152
APERTO_TITULO = -0.022
APERTO_PRECO = -0.045


def _titulo(oferta):
    nome = design.titulo_legivel(texto_natural.nome_curto(oferta.get("productName") or "Oferta"))
    return design.so_glifos(nome, "inter_semi") or "Oferta"


def _quebrar(texto, fonte, largura):
    linhas, atual = [], ""
    for palavra in texto.split():
        teste = f"{atual} {palavra}".strip()
        if design.largura_junta(teste, fonte, APERTO_TITULO) <= largura:
            atual = teste
            continue
        if atual:
            linhas.append(atual)
        atual = ""
        for letra in palavra:  # código sem espaço maior que a linha
            if atual and design.largura_junta(atual + letra, fonte, APERTO_TITULO) > largura:
                linhas.append(atual)
                atual = ""
            atual += letra
    return linhas + ([atual] if atual else [])


def _ajustar_titulo(texto, largura=UTIL):
    """Título completo na maior fonte com até 2 linhas, sem palavra solta no fim."""
    for tamanho in (48, 44, 40):
        fonte = design.fonte(tamanho, "inter_semi")
        linhas = _quebrar(texto, fonte, largura)
        if len(linhas) <= 2:
            break
    # Linhas de tamanho parecido: estreita a caixa enquanto não criar outra.
    total = len(linhas)
    while total > 1 and largura > UTIL // 2:
        tentativa = _quebrar(texto, fonte, largura - 20)
        if len(tentativa) > total:
            break
        linhas, largura = tentativa, largura - 20
    return linhas, fonte


def _layout(titulo):
    linhas, fonte = _ajustar_titulo(titulo)
    passo = round(fonte.size * 1.2)
    ultima = PRECO_BASE - 174
    primeira = ultima - passo * (len(linhas) - 1)
    loja = primeira - round(fonte.size * 1.3)
    return {"linhas": linhas, "titulo_fonte": fonte, "passo": passo,
            "titulo_base": primeira, "titulo_fim": ultima, "loja_base": loja,
            "foto": (BORDA_FOTO, BORDA_FOTO, LARGURA - BORDA_FOTO, loja - 72)}


def _vendas(oferta):
    try:
        vendidos = int(oferta.get("sales") or 0)
    except (TypeError, ValueError):
        vendidos = 0
    if vendidos >= 100:
        mil = vendidos // 1000
        quanto = "mil" if mil == 1 else f"{mil} mil" if mil else str(vendidos)
        return f"mais de {quanto} vendidos" if mil else f"{quanto} vendidos"
    return texto_natural.texto_compras(oferta)


def _nota(oferta):
    try:
        nota = float(oferta.get("ratingStar") or 0)
    except (TypeError, ValueError):
        return ""
    return f"nota {nota:.1f}".replace(".", ",") if 4 <= nota <= 5 else ""


def _fatos(oferta, livre):
    """Vendas e nota que a loja informa, só o que couber inteiro na linha."""
    fonte = design.fonte(36, "inter")
    texto = ""
    for parte in filter(None, (_vendas(oferta), _nota(oferta))):
        teste = f"{texto} · {parte}" if texto else parte
        if design.largura_junta(teste, fonte, -0.01) <= livre:
            texto = teste
    return texto


def _preco(draw, oferta, dados):
    """Preço grande com o selo de desconto ao lado."""
    texto = design.preco_texto(dados["hoje"] if dados else
                               oferta.get("price") or oferta.get("priceMin"))
    selo = f"-{dados['pct']}%" if dados else ""
    fonte_selo = design.fonte(52, "inter_forte")
    largura_selo = fonte_selo.getlength(selo) + 52 if selo else 0
    livre = UTIL - (largura_selo + 34 if selo else 0)
    for tamanho in range(148, 59, -4):
        fonte = design.fonte(tamanho, "inter_forte")
        if design.largura_junta(texto, fonte, APERTO_PRECO) <= livre:
            break
    fim = design.escrever_junto(draw, MARGEM - 6, PRECO_BASE, texto, fonte,
                                design.TINTA, APERTO_PRECO)
    if selo:
        design.pilula(draw, (fim + 34 + largura_selo / 2, PRECO_BASE - fonte.size * 0.364),
                      selo, fonte_selo, fundo=design.VERMELHO, folga=26, altura=84)


def _linha_fatos(draw, oferta, dados):
    """Preço anterior riscado (com o nome da referência) e os fatos da loja."""
    fonte, cor = design.fonte(36, "inter"), design.CINZA_TEXTO
    x = MARGEM
    if dados:
        if dados["rotulo"] != "antes":
            x = design.escrever_junto(draw, x, FATOS_BASE, f"{dados['rotulo']}: ",
                                      fonte, cor, -0.01)
        fim = design.escrever_junto(draw, x, FATOS_BASE, design.preco_texto(dados["antes"]),
                                    fonte, cor, -0.01)
        draw.line((x - 2, FATOS_BASE - 12, fim + 2, FATOS_BASE - 12), fill=cor, width=3)
        x = fim
    separador = "  ·  " if dados else ""
    livre = LARGURA - MARGEM - x - design.largura_junta(separador, fonte, -0.01)
    fatos = _fatos(oferta, livre)
    if fatos:
        fatos = separador + fatos if dados else fatos[:1].upper() + fatos[1:]
        design.escrever_junto(draw, x, FATOS_BASE, fatos, fonte, cor, -0.01)


def gerar(oferta: dict) -> bytes:
    """Devolve um JPEG 4:5 pronto para ser anexado ao post do feed."""
    canvas = Image.new("RGB", (LARGURA, ALTURA), design.CINZA_FUNDO)
    draw = ImageDraw.Draw(canvas)
    layout = _layout(_titulo(oferta))
    dados = design.queda(oferta)

    design.cartao_foto(canvas, layout["foto"], base._baixar_imagem(oferta.get("imageUrl")))
    design.escrever_junto(draw, MARGEM, layout["loja_base"], fmt.nome_plataforma(oferta),
                          design.fonte(34, "inter_semi"), design.CINZA_TEXTO, -0.01)
    y = layout["titulo_base"]
    for linha in layout["linhas"]:
        design.escrever_junto(draw, MARGEM, y, linha, layout["titulo_fonte"],
                              design.TINTA, APERTO_TITULO)
        y += layout["passo"]
    _preco(draw, oferta, dados)
    _linha_fatos(draw, oferta, dados)

    design.escrever_junto(draw, MARGEM, RODAPE_BASE, "#ad · preço pode mudar",
                          design.fonte(design.TEXTO_MINIMO, "inter"), design.CINZA_TEXTO)
    logo = design._logo(design.CINZA_FUNDO, (170, 60))
    canvas.paste(logo, (LARGURA - MARGEM - logo.width, RODAPE_BASE - 10 - logo.height // 2))
    return design.jpeg(canvas, MAX_JPEG, qualidades=(92, 86, 78, 68))
