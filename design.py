"""Regras visuais únicas dos criativos: Story, feed, carrossel e Reels.

Cada layout monta a tela com os mesmos blocos (logo, cartão da foto, título,
bloco de preço, rodapé), na mesma fonte, nas mesmas cores e com o mesmo
desconto. Regras duras, cobradas pelos testes:

- nenhum texto menor que TEXTO_MINIMO px (numa tela de 1080 de largura);
- uma cor de preço só (TINTA) e um selo de queda só (VERMELHO);
- o desconto vem de queda(): média de 30 dias, preço normal medido ou o
  "de" da loja que passou pelo filtro de desconto inflado, nessa ordem;
- nada de sombra falsa, gradiente, emoji ou ícone decorativo na arte.
"""
from functools import lru_cache
from io import BytesIO
from pathlib import Path
import re

from PIL import Image, ImageColor, ImageDraw, ImageFont, ImageOps

import telegram_poster as fmt

ASSETS = Path(__file__).with_name("assets")
FONTES = {
    "regular": "Barlow-Regular.ttf",
    "semi": "Barlow-SemiBold.ttf",
    "forte": "Barlow-ExtraBold.ttf",
    # Cartão do feed (X e Facebook): Inter, latim, licença em OFL-Inter.txt.
    "inter": "Inter-Medium.ttf",
    "inter_semi": "Inter-SemiBold.ttf",
    "inter_forte": "Inter-Bold.ttf",
}

AMARELO = "#FFC400"
VERMELHO = "#E3161E"
TINTA = "#161616"
CINZA = "#4D4D4D"
CINZA_TEXTO = "#6E6E73"
CINZA_FUNDO = "#F5F5F7"
BRANCO = "#FFFFFF"

TEXTO_MINIMO = 28
MARGEM = 60
RAIO = 36
LARGURA = 1080


@lru_cache(maxsize=64)
def fonte(tamanho, peso="regular"):
    """Barlow no peso pedido ("regular", "semi" ou "forte")."""
    try:
        return ImageFont.truetype(str(ASSETS / "fonts" / FONTES[peso]), int(tamanho))
    except OSError as erro:
        raise RuntimeError("Fonte dos criativos não encontrada em assets/fonts") from erro


def largura_texto(draw, texto, fonte_):
    x0, _, x1, _ = draw.textbbox((0, 0), texto, font=fonte_)
    return x1 - x0


def quebrar(draw, texto, fonte_, largura):
    """Quebra o texto inteiro em linhas, sem cortar nem acrescentar nada."""
    linhas, atual = [], ""
    palavras = str(texto or "Oferta").split()
    # "R$" nunca fica sozinho no fim da linha: anda junto com o número.
    for i in range(len(palavras) - 2, -1, -1):
        if palavras[i] == "R$":
            palavras[i:i + 2] = [f"R$ {palavras[i + 1]}"]
    for palavra in palavras:
        teste = f"{atual} {palavra}".strip()
        if largura_texto(draw, teste, fonte_) <= largura:
            atual = teste
            continue
        if atual:
            linhas.append(atual)
            atual = ""
        # Código sem espaço maior que a caixa: quebra por letra, sem perder nada.
        pedaco = ""
        for caractere in palavra:
            if pedaco and largura_texto(draw, pedaco + caractere, fonte_) > largura:
                linhas.append(pedaco)
                pedaco = caractere
            else:
                pedaco += caractere
        atual = pedaco
    if atual:
        linhas.append(atual)
    return linhas


def largura_junta(texto, fonte_, aperto=0.0):
    """Largura do texto com o espaço entre letras alterado (fração do corpo)."""
    return fonte_.getlength(texto) + aperto * fonte_.size * max(0, len(texto) - 1)


def escrever_junto(draw, x, base, texto, fonte_, cor=TINTA, aperto=0.0):
    """Escreve a partir da linha de base, letra a letra; devolve o fim em x.

    Letra grande pede menos espaço entre as letras, e o Pillow não tem isso.
    """
    for i, letra in enumerate(texto):
        inicio = fonte_.getlength(texto[:i + 1]) - fonte_.getlength(letra)
        draw.text((x + inicio + aperto * fonte_.size * i, base), letra,
                  font=fonte_, fill=cor, anchor="ls")
    return x + largura_junta(texto, fonte_, aperto)


def entrelinha(fonte_):
    return round(fonte_.size * 1.14)


@lru_cache(maxsize=128)
def _folga_topo(fonte_):
    """Distância da linha de ascendente da fonte até o topo das maiúsculas."""
    rascunho = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    return rascunho.textbbox((0, 0), "H", font=fonte_, anchor="la")[1]


def altura_linha(fonte_):
    """Do topo das maiúsculas até o fim das descendentes (g, p, ç)."""
    subida, descida = fonte_.getmetrics()
    return subida + descida - _folga_topo(fonte_)


def altura_bloco(linhas, fonte_):
    if not linhas:
        return 0
    return (len(linhas) - 1) * entrelinha(fonte_) + altura_linha(fonte_)


def ajustar(draw, texto, largura, altura, tamanhos, peso="semi", max_linhas=4,
            cortar=False):
    """Maior fonte em que o texto cabe na caixa.

    Sem cortar, devolve o texto completo na menor fonte da lista mesmo que
    passe da altura (o layout reserva o espaço). Com cortar, para na última
    linha que cabe e fecha com reticências.
    """
    for tamanho in tamanhos:
        f = fonte(tamanho, peso)
        linhas = quebrar(draw, texto, f, largura)
        if len(linhas) <= max_linhas and altura_bloco(linhas, f) <= altura:
            return linhas, f
    f = fonte(tamanhos[-1], peso)
    linhas = quebrar(draw, texto, f, largura)
    if cortar and len(linhas) > max_linhas:
        linhas = linhas[:max_linhas]
        ultima = linhas[-1]
        while ultima and largura_texto(draw, ultima + "…", f) > largura:
            ultima = ultima.rsplit(" ", 1)[0] if " " in ultima else ultima[:-1]
        linhas[-1] = ultima.rstrip(" ,.;:-–") + "…"
    return linhas, f


def texto_centro(draw, y, linhas, fonte_, cor=TINTA, centro=LARGURA // 2):
    """Escreve linhas centradas a partir do topo y; devolve o fim do bloco."""
    if isinstance(linhas, str):
        linhas = [linhas]
    # Âncora na linha de ascendente (igual para toda linha), não no topo da
    # letra mais alta: assim linhas com e sem acento ficam no mesmo ritmo.
    topo = y
    for linha in linhas:
        draw.text((centro, y - _folga_topo(fonte_)), linha, font=fonte_, fill=cor, anchor="ma")
        y += entrelinha(fonte_)
    return topo + altura_bloco(linhas, fonte_)


_MINUSCULAS = {
    "a", "as", "o", "os", "de", "da", "das", "do", "dos", "e", "em", "com",
    "para", "pra", "por", "sem", "na", "nas", "no", "nos", "ou", "um", "uma",
    "kit", "jogo", "conjunto", "novo", "nova",
}
_SIGLAS = {
    "USB", "LED", "LCD", "HD", "FHD", "UHD", "TV", "PC", "SSD", "HDMI", "RGB", "GPS",
    "UV", "DVD", "XL", "XXL", "GG", "ABS", "INOX", "MDF", "PVC", "LG", "JBL", "AOC",
    "HP", "WIFI", "NFC", "SPF", "FPS", "SP", "RJ", "BR", "EUA",
}


@lru_cache(maxsize=8)
def _caixa_vazia(peso="semi"):
    return bytes(fonte(40, peso).getmask("\uE000"))


@lru_cache(maxsize=4096)
def tem_glifo(caractere, peso="semi"):
    """A fonte desenha esse caractere? (emoji e símbolos raros viram caixa)."""
    return (caractere.isspace()
            or bytes(fonte(40, peso).getmask(caractere)) != _caixa_vazia(peso))


def so_glifos(texto, peso="semi"):
    """Tira do texto o que a fonte não desenha (emoji, ideogramas, setas)."""
    return " ".join("".join(c for c in str(texto or "") if tem_glifo(c, peso)).split())


def titulo_legivel(texto):
    """Tira o grito dos títulos em CAIXA ALTA, preservando siglas e medidas."""
    texto = so_glifos(texto) or "Oferta"
    texto = re.sub(r"(?:\.{3,}|…)+$", "", texto).rstrip() or "Oferta"
    letras = [c for c in texto if c.isalpha()]
    if len(letras) < 8 or sum(c.isupper() for c in letras) / len(letras) < 0.6:
        return texto
    palavras = []
    for palavra in texto.split():
        base = re.sub(r"[^\wÀ-ÿ]", "", palavra)
        sigla = (any(c.isdigit() for c in base) or base.upper() in _SIGLAS
                 or (len(base) <= 2 and base.lower() not in _MINUSCULAS))
        palavras.append(palavra if sigla else palavra.lower())
    frase = " ".join(palavras)
    return frase[:1].upper() + frase[1:]


def preco_texto(valor):
    try:
        return f"R$ {float(valor):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    except (TypeError, ValueError):
        return "OFERTA"


def _numero(valor):
    try:
        return float(valor or 0)
    except (TypeError, ValueError):
        return 0.0


def queda(oferta):
    """O único desconto mostrado nas artes, ou None.

    Devolve {"rotulo", "antes", "hoje", "pct"}. Ordem: média de 30 dias medida
    pelo site, preço normal medido pelo bot (mediana dos dias anteriores) e,
    por último, o desconto da própria loja quando não é inflado.
    """
    hoje = _numero(oferta.get("price") or oferta.get("priceMin"))
    if hoje <= 0:
        return None
    media = _numero(oferta.get("_media_30d"))
    if media > hoje * 1.05:
        return {"rotulo": "média de 30 dias", "antes": media, "hoje": hoje,
                "pct": round((1 - hoje / media) * 100)}
    historico = oferta.get("_historico_preco") or {}
    mediana = _numero(historico.get("mediana"))
    try:
        dias = int(historico.get("dias_observados") or 0)
    except (TypeError, ValueError):
        dias = 0
    if mediana > hoje * 1.05 and dias >= 7:
        return {"rotulo": "preço normal", "antes": mediana, "hoje": hoje,
                "pct": round((1 - hoje / mediana) * 100)}
    desconto = fmt.desconto_exibido(oferta)
    if 5 <= desconto < 95:
        # O "de" da própria loja quando ela informa; a conta pela porcentagem
        # arredondada erra alguns reais.
        original = _numero(fmt.preco_de_exibido(oferta))
        if original <= hoje or abs((1 - hoje / original) * 100 - desconto) > 1.5:
            original = hoje / (1 - desconto / 100)
        return {"rotulo": "antes", "antes": original, "hoje": hoje,
                "pct": round(desconto)}
    return None


@lru_cache(maxsize=8)
def _logo(fundo, caixa):
    caminho = ASSETS / "canal-ta-barato-logo.jpg"
    try:
        with Image.open(caminho) as original:
            # Só o ingresso do avatar; o amarelo em volta vira a cor do fundo.
            logo = original.convert("RGB").crop((20, 92, 300, 232))
    except OSError as erro:
        raise RuntimeError("Logo original do canal não encontrada") from erro
    cor = ImageColor.getrgb(fundo)
    pixels = logo.load()
    for y in range(logo.height):
        for x in range(logo.width):
            vermelho, verde, azul = pixels[x, y]
            if vermelho > 200 and verde > 130 and azul < 90:
                pixels[x, y] = cor
    return ImageOps.contain(logo, caixa, Image.Resampling.LANCZOS)


def logo(canvas, topo, altura=104, fundo=AMARELO):
    """Logo centrada, sempre na mesma proporção; devolve o fim dela."""
    imagem = _logo(fundo, (round(altura * 2.8), altura))
    canvas.paste(imagem, ((canvas.width - imagem.width) // 2, topo))
    return topo + imagem.height


def pilula(draw, centro, texto, fonte_, fundo=TINTA, cor=BRANCO, folga=28, altura=None):
    """Etiqueta arredondada centrada em `centro`; devolve a caixa usada."""
    cx, cy = centro
    largura = largura_texto(draw, texto, fonte_) + 2 * folga
    altura = altura or round(fonte_.size * 1.5)
    caixa = (cx - largura / 2, cy - altura / 2, cx + largura / 2, cy + altura / 2)
    draw.rounded_rectangle(caixa, radius=altura / 2, fill=fundo)
    draw.text((cx, cy), texto, font=fonte_, fill=cor, anchor="mm")
    return caixa


def cartao_foto(canvas, caixa, foto, numero=None, loja=None):
    """Cartão branco com a foto inteira do produto, sem sombra nem moldura."""
    draw = ImageDraw.Draw(canvas)
    x0, y0, x1, y1 = caixa
    draw.rounded_rectangle(caixa, radius=RAIO, fill=BRANCO)
    folga = 36
    if foto is not None:
        ajustada = ImageOps.contain(
            foto, (x1 - x0 - 2 * folga, y1 - y0 - 2 * folga), Image.Resampling.LANCZOS)
        canvas.paste(ajustada, (x0 + (x1 - x0 - ajustada.width) // 2,
                                y0 + (y1 - y0 - ajustada.height) // 2))
    else:
        meio = (y0 + y1) // 2
        texto_centro(draw, meio - 60, "Foto na loja", fonte(56, "forte"), CINZA,
                     centro=(x0 + x1) // 2)
        texto_centro(draw, meio + 10, "toque no link pra ver o produto",
                     fonte(34, "semi"), CINZA, centro=(x0 + x1) // 2)
    if numero is not None:
        r = 64
        cx, cy = x0 + r + 20, y0 + r + 20
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=AMARELO)
        draw.text((cx, cy), str(numero), font=fonte(84, "forte"), fill=TINTA, anchor="mm")
    if loja:
        f = fonte(30, "semi")
        largura = largura_texto(draw, loja, f) + 48
        pilula(draw, (x0 + 24 + largura / 2, y0 + 24 + 25), loja, f, altura=50, folga=24)


def bloco_preco(draw, topo, oferta, tamanho=120, largura=LARGURA - 2 * MARGEM,
                centro=LARGURA // 2, rotulo_maiusculo=False, desenhar=True):
    """"média de 30 dias: R$ X" riscado, preço grande e selo -N%.

    Devolve o fim do bloco. O preço encolhe até caber com o selo ao lado.
    Com desenhar=False só mede (para montar o layout de baixo pra cima).
    """
    dados = queda(oferta)
    preco = preco_texto(dados["hoje"] if dados else
                        oferta.get("price") or oferta.get("priceMin"))
    y = topo
    if dados:
        f = fonte(max(TEXTO_MINIMO, round(tamanho * 0.32)), "semi")
        rotulo = dados["rotulo"].upper() if rotulo_maiusculo else dados["rotulo"]
        prefixo, valor = f"{rotulo}: ", preco_texto(dados["antes"])
        total = largura_texto(draw, prefixo + valor, f)
        x = centro - total / 2
        if desenhar:
            draw.text((x, y), prefixo + valor, font=f, fill=CINZA)
            inicio = x + largura_texto(draw, prefixo, f)
            meio = y + round(f.size * 0.58)
            draw.line((inicio - 4, meio, x + total + 4, meio), fill=TINTA,
                      width=max(3, f.size // 10))
        y += round(f.size * 1.5)
    selo = f"-{dados['pct']}%" if dados else ""
    for t in range(tamanho, 59, -6):
        f_preco = fonte(t, "forte")
        f_selo = fonte(max(TEXTO_MINIMO + 8, round(t * 0.42)), "forte")
        w_preco = largura_texto(draw, preco, f_preco)
        w_selo = largura_texto(draw, selo, f_selo) + 40 if selo else 0
        if w_preco + (24 + w_selo if selo else 0) <= largura:
            break
    altura_preco = round(f_preco.size * 0.74)
    x = centro - (w_preco + (24 + w_selo if selo else 0)) / 2
    caixa_preco = draw.textbbox((x, y), preco, font=f_preco, anchor="lt")
    if not desenhar:
        return max(caixa_preco[3], y + altura_preco)
    draw.text((x, y), preco, font=f_preco, fill=TINTA, anchor="lt")
    if selo:
        meio = (caixa_preco[1] + caixa_preco[3]) / 2
        pilula(draw, (x + w_preco + 24 + w_selo / 2, meio), selo, f_selo,
               fundo=VERMELHO, folga=20, altura=round(f_selo.size * 1.4))
    return max(caixa_preco[3], y + altura_preco)


def altura_preco(oferta, tamanho):
    """Altura do bloco de preço, sem desenhar."""
    rascunho = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    return bloco_preco(rascunho, 0, oferta, tamanho=tamanho, desenhar=False)


def jpeg(imagem, limite, qualidades=(88, 80, 72, 64)) -> bytes:
    for qualidade in qualidades:
        saida = BytesIO()
        imagem.save(saida, "JPEG", quality=qualidade, optimize=True, progressive=True)
        if saida.tell() <= limite:
            return saida.getvalue()
    raise RuntimeError("Arte passou do limite de tamanho do JPEG")
