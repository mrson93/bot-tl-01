"""Gera o cartão 4:5 usado nas ofertas do feed do Facebook."""
import re

from PIL import Image, ImageDraw

import design
import story_card as base
import telegram_poster as fmt


LARGURA = 1080
ALTURA = 1350
MAX_JPEG = 1_000_000
CTA_TOPO = 1196
RODAPE = 1300
FOTO_MINIMA = 420


def _ajustar_titulo(draw, texto, largura=960, altura=220):
    """Maior fonte que comporta o título completo (sem reticências)."""
    linhas, fonte = design.ajustar(
        draw, texto, largura, altura, (48, 44, 40, 36, 33, 30, 28), max_linhas=5)
    return linhas, fonte, design.entrelinha(fonte)


def _altura_preco(oferta):
    return design.altura_preco(oferta, 108)


def _layout(draw, oferta, titulo):
    """Posições de baixo pra cima: botão, preço, título e foto."""
    preco_topo = CTA_TOPO - 36 - _altura_preco(oferta)
    foto_topo = 176
    espaco = preco_topo - 28 - (foto_topo + FOTO_MINIMA + 32)
    linhas, fonte, _ = _ajustar_titulo(draw, titulo, altura=espaco)
    titulo_topo = preco_topo - 28 - design.altura_bloco(linhas, fonte)
    return {
        "foto": (design.MARGEM, foto_topo, LARGURA - design.MARGEM, titulo_topo - 32),
        "linhas": linhas, "titulo_fonte": fonte, "titulo_topo": titulo_topo,
        "titulo_fim": titulo_topo + design.altura_bloco(linhas, fonte),
        "preco_topo": preco_topo, "cta_topo": CTA_TOPO,
    }


def gerar(oferta: dict) -> bytes:
    """Devolve um JPEG 4:5 pronto para ser anexado ao post do feed."""
    canvas = Image.new("RGB", (LARGURA, ALTURA), design.AMARELO)
    draw = ImageDraw.Draw(canvas)
    design.logo(canvas, 50, altura=96)

    titulo = fmt.limpar_titulo(oferta.get("productName") or "Oferta", 0)
    # Alguns catálogos já devolvem o nome visualmente truncado. Não repetimos
    # as reticências no criativo, onde parecem um corte feito pelo nosso bot.
    titulo = re.sub(r"(?:\.{3,}|…)+$", "", titulo).rstrip() or "Oferta"
    titulo = design.titulo_legivel(titulo)
    layout = _layout(draw, oferta, titulo)
    design.cartao_foto(canvas, layout["foto"], base._baixar_imagem(oferta.get("imageUrl")),
                       loja=fmt.nome_plataforma(oferta).upper())
    design.texto_centro(draw, layout["titulo_topo"], layout["linhas"], layout["titulo_fonte"])
    design.bloco_preco(draw, layout["preco_topo"], oferta, tamanho=108)
    design.pilula(draw, (LARGURA // 2, CTA_TOPO + 36), "CONFIRA O LINK NA LEGENDA",
                  design.fonte(34, "forte"), altura=72, folga=56)
    design.texto_centro(draw, RODAPE - 14, "#ad · preço pode mudar",
                        design.fonte(design.TEXTO_MINIMO, "semi"), design.TINTA)
    return design.jpeg(canvas, MAX_JPEG, qualidades=(88, 78, 68))
