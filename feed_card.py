"""Cartão das ofertas no feed: Facebook, X e cada produto do carrossel.

Mesma tela dos Stories: fundo branco, loja, nome e preço em cima e o produto
embaixo. Em 4:5 a imagem aparece inteira no post das três redes; o carrossel
do Facebook usa a versão quadrada.
"""
from PIL import Image, ImageDraw

import design
import grafico_preco
import observabilidade
import seguranca
import story_card as base
import texto_natural


LARGURA, ALTURA, QUADRADO = 1080, 1350, 1080
MAX_JPEG = 1_000_000
MARGEM = 72
UTIL = LARGURA - 2 * MARGEM
AVISO = 32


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


def rodape(canvas, aviso, com_ad=True):
    """Aviso à esquerda (com "#ad" quando há link de afiliado) e logo à direita."""
    linha = canvas.height - 52
    draw = ImageDraw.Draw(canvas)
    fim = design.escrever_junto(draw, MARGEM, linha, aviso, design.fonte(AVISO, "inter"), design.CINZA_TEXTO, -0.01)
    if com_ad:
        design.ad(draw, fim, linha)
    logo = design._logo(design.BRANCO, (170, 60))
    canvas.paste(logo, (LARGURA - MARGEM - logo.width, linha - 10 - logo.height // 2))


def tela(oferta, foto, fatos="", altura=ALTURA, numero=None, grafico=None):
    """Imagem do produto; `fatos` é a linha cinza logo abaixo da foto.

    O `grafico` (grafico_preco.dados) fica no lugar dos fatos."""
    canvas = Image.new("RGB", (LARGURA, altura), design.BRANCO)
    if fatos:
        design.centro_junto(ImageDraw.Draw(canvas), altura - 142, fatos[:1].upper() + fatos[1:],
                            design.fonte(36, "inter"), design.CINZA_TEXTO, -0.01)
    medidas = ({"loja": 84, "titulos": (60, 56, 50, 46), "folga": 36} if altura == QUADRADO
               else {"loja": 104, "titulos": (68, 62, 56, 50, 46)})
    fim_foto = altura - (210 if fatos else 144)
    if grafico:
        topo = altura - 130 - grafico_preco.ALTURA
        grafico_preco.desenhar(canvas, topo, grafico, MARGEM)
        # O preço riscado é o mesmo "normal" do gráfico, não a média de 30 dias.
        oferta = {**oferta, "_media_30d": None, "_historico_preco": grafico["resumo"]}
        fim_foto, medidas = topo - 30, {**medidas, "folga": 40}
    base.desenhar_oferta(canvas, oferta, foto, fim_foto, numero, **medidas)
    rodape(canvas, "Preço pode mudar")
    return canvas


def _grafico(oferta):
    """O gráfico é um extra: sem ele, a oferta sai como sempre saiu."""
    try:
        return grafico_preco.dados(oferta)
    except Exception as erro:
        print(f"   ⚠️  Arte sem gráfico de preço: {seguranca.redigir_segredos(erro)}")
        return None


def gerar(oferta: dict) -> bytes:
    """Devolve um JPEG 4:5 pronto para ser anexado ao post do feed."""
    grafico = _grafico(oferta)
    canvas = tela(oferta, base._baixar_imagem(oferta.get("imageUrl")),
                  "" if grafico else _fatos(oferta, UTIL), grafico=grafico)
    return design.jpeg(canvas, MAX_JPEG, qualidades=(92, 86, 78, 68))


def com_grafico(oferta: dict, canal: str):
    """Arte para as redes que mandam a foto da loja; None quando não há gráfico."""
    grafico = _grafico(oferta)
    if not grafico:
        return None
    try:
        foto = base._baixar_imagem(oferta.get("imageUrl"))
        if foto is None:
            return None
        arte = design.jpeg(tela(oferta, foto, grafico=grafico), MAX_JPEG, qualidades=(92, 86, 78, 68))
    except Exception as erro:
        print(f"   ⚠️  {canal} segue com a foto da loja: {seguranca.redigir_segredos(erro)}")
        return None
    observabilidade.evento("arte_com_grafico", oferta_id=oferta.get("oferta_id"), canal=canal,
                           fonte=oferta.get("fonte"))
    return arte
