"""Artes fixas do perfil do Instagram: post "Como comprar", destaques e capas.

Uso: python3 kit_perfil.py [pasta]   (padrão: kit-instagram, fora do git)

São peças que o dono do perfil publica à mão uma vez só: a API do Instagram
não fixa post nem cria destaque. Mesma identidade dos outros criativos.
"""
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw

import design

POST = (1080, 1350)
STORY = (1080, 1920)
CENTRO = design.LARGURA // 2

# (número ou None, título, texto) de cada slide do post fixado.
PASSOS = (
    ("1", "Escolha a oferta",
     "Os achados dos posts ficam no link do perfil: canaltabarato.com.br/achados"),
    ("2", "Toque no link",
     "Ele abre o produto direto no Mercado Livre, na Shopee, na Amazon ou no AliExpress."),
    ("3", "Compre na própria loja",
     "Pagamento, entrega e troca são com a loja. O Tá Barato não vende nada "
     "e nunca pede os dados do seu cartão."),
    (None, "Como a gente ganha?",
     "A loja paga uma comissão quando você compra pelo nosso link. "
     "Pra você, o preço não muda por causa disso."),
)

DESTAQUES = {
    "como-funciona": ("Como funciona", "É grátis e você compra na própria loja",
                      ("Escolha a oferta", "Toque no link", "Compre direto na loja")),
    "achados": ("Achados", "As ofertas dos nossos posts, com o link de cada uma",
                ("Lista nova todo dia", "Preço conferido na loja", "Link direto do produto")),
    "cupons": ("Cupons", "Os cupons que a gente encontra, num canal só deles",
               ("Mercado Livre, Shopee e mais", "De graça no Telegram", "Corre: cupom acaba rápido")),
    "telegram": ("Telegram", "As ofertas chegam primeiro no canal",
                 ("De graça", "Ofertas o dia todo", "Link direto da loja")),
}


def _tela(tamanho, fundo=design.AMARELO, topo=70):
    canvas = Image.new("RGB", tamanho, fundo)
    design.logo(canvas, topo, altura=104, fundo=fundo)
    return canvas, ImageDraw.Draw(canvas)


def capa_post():
    canvas, draw = _tela(POST, design.TINTA)
    linhas, fonte = design.ajustar(draw, "QUERO COMPRAR! COMO FAÇO?", 940, 520,
                                   (150, 138, 126, 114), peso="forte", max_linhas=4)
    y = design.texto_centro(draw, 330, linhas, fonte, cor=design.AMARELO)
    linhas = design.quebrar(draw, "Passo a passo pra aproveitar as ofertas do Tá Barato",
                            design.fonte(54, "semi"), 860)
    design.texto_centro(draw, y + 60, linhas, design.fonte(54, "semi"), cor=design.BRANCO)
    design.texto_centro(draw, 1210, "arrasta pro lado »", design.fonte(52, "forte"),
                        cor=design.AMARELO)
    return canvas


def slide_passo(numero, titulo, texto):
    canvas, draw = _tela(POST)
    caixa = (design.MARGEM, 250, design.LARGURA - design.MARGEM, 1230)
    draw.rounded_rectangle(caixa, radius=design.RAIO, fill=design.BRANCO)
    f_titulo = design.fonte(92, "forte")
    linhas_titulo = design.quebrar(draw, titulo, f_titulo, 820)
    f_texto = design.fonte(54, "semi")
    linhas_texto = design.quebrar(draw, texto, f_texto, 820)
    altura_numero = 220 if numero else 0
    total = (altura_numero + design.altura_bloco(linhas_titulo, f_titulo) + 48
             + design.altura_bloco(linhas_texto, f_texto))
    y = (caixa[1] + caixa[3] - total) // 2
    if numero:
        draw.ellipse((CENTRO - 85, y, CENTRO + 85, y + 170), fill=design.VERMELHO)
        draw.text((CENTRO, y + 85), numero, font=design.fonte(116, "forte"),
                  fill=design.BRANCO, anchor="mm")
        y += altura_numero
    y = design.texto_centro(draw, y, linhas_titulo, f_titulo)
    design.texto_centro(draw, y + 48, linhas_texto, f_texto, cor=design.CINZA)
    return canvas


def fechamento_post():
    canvas, draw = _tela(POST, design.TINTA)
    linhas = design.quebrar(draw, "Quer receber as ofertas primeiro?", design.fonte(104, "forte"), 900)
    y = design.texto_centro(draw, 330, linhas, design.fonte(104, "forte"), cor=design.AMARELO)
    y = design.texto_centro(draw, y + 80, "Canal gratuito no Telegram", design.fonte(56, "semi"),
                            cor=design.BRANCO)
    caixa = (design.MARGEM, y + 36, design.LARGURA - design.MARGEM, y + 176)
    draw.rounded_rectangle(caixa, radius=design.RAIO, fill=design.AMARELO)
    draw.text((CENTRO, (caixa[1] + caixa[3]) // 2), "@CanalTaBarato",
              font=design.fonte(76, "forte"), fill=design.TINTA, anchor="mm")
    design.texto_centro(draw, caixa[3] + 90, "Salva este post pra não esquecer",
                        design.fonte(48, "semi"), cor=design.BRANCO)
    return canvas


def story_destaque(chave):
    """Story que vai dentro do destaque, com o lugar do adesivo de link marcado."""
    titulo, frase, pontos = DESTAQUES[chave]
    canvas, draw = _tela(STORY, topo=250)
    linhas, fonte = design.ajustar(draw, titulo, 940, 170, (140, 124, 110), peso="forte", max_linhas=1)
    y = design.texto_centro(draw, 440, linhas, fonte)
    f_frase = design.fonte(54, "semi")
    y = design.texto_centro(draw, y + 30, design.quebrar(draw, frase, f_frase, 860), f_frase,
                            cor=design.CINZA)
    f_ponto = design.fonte(56, "forte")
    y += 70
    for i, ponto in enumerate(pontos, 1):
        caixa = (design.MARGEM, y, design.LARGURA - design.MARGEM, y + 150)
        draw.rounded_rectangle(caixa, radius=design.RAIO, fill=design.BRANCO)
        draw.ellipse((caixa[0] + 30, y + 30, caixa[0] + 120, y + 120), fill=design.VERMELHO)
        draw.text((caixa[0] + 75, y + 75), str(i), font=design.fonte(56, "forte"),
                  fill=design.BRANCO, anchor="mm")
        fonte_ponto = f_ponto
        while design.largura_texto(draw, ponto, fonte_ponto) > 760:
            fonte_ponto = design.fonte(fonte_ponto.size - 2, "forte")
        draw.text((caixa[0] + 155, y + 75), ponto, font=fonte_ponto, fill=design.TINTA, anchor="lm")
        y += 178
    design.texto_centro(draw, 1400, "toque no link", design.fonte(56, "forte"),
                        cor=design.VERMELHO)
    return canvas


def _icone(draw, chave, cx, cy):
    """Ícone simples em vermelho, dentro do círculo que o Instagram recorta."""
    cor = design.VERMELHO
    if chave == "como-funciona":
        draw.text((cx, cy), "?", font=design.fonte(460, "forte"), fill=cor, anchor="mm")
    elif chave == "cupons":
        draw.text((cx, cy), "%", font=design.fonte(380, "forte"), fill=cor, anchor="mm")
    elif chave == "telegram":
        # Avião de papel: duas asas, com a dobra na cor do fundo.
        draw.polygon([(cx - 190, cy + 5), (cx + 190, cy - 165), (cx + 95, cy + 175),
                      (cx - 25, cy + 80)], fill=cor)
        draw.polygon([(cx - 80, cy + 50), (cx + 190, cy - 165), (cx - 25, cy + 80),
                      (cx - 45, cy + 175)], fill=cor)
        draw.line([(cx - 80, cy + 48), (cx + 172, cy - 148)], fill=design.BRANCO, width=14)
        draw.line([(cx - 28, cy + 82), (cx + 172, cy - 148)], fill=design.BRANCO, width=14)
    else:
        # Estrela dos achados.
        pontos = []
        for i in range(10):
            raio = 205 if i % 2 == 0 else 88
            angulo = math.radians(-90 + i * 36)
            pontos.append((cx + raio * math.cos(angulo), cy + raio * math.sin(angulo)))
        draw.polygon(pontos, fill=cor)


def capa_destaque(chave):
    canvas = Image.new("RGB", STORY, design.AMARELO)
    draw = ImageDraw.Draw(canvas)
    cx, cy, raio = CENTRO, STORY[1] // 2, 330
    draw.ellipse((cx - raio, cy - raio, cx + raio, cy + raio), fill=design.BRANCO)
    _icone(draw, chave, cx, cy)
    return canvas


def montar():
    """{nome do arquivo: imagem} de todo o kit, na ordem de publicação."""
    pecas = {"1-post-fixado/1.jpg": capa_post()}
    for i, passo in enumerate(PASSOS, 2):
        pecas[f"1-post-fixado/{i}.jpg"] = slide_passo(*passo)
    pecas[f"1-post-fixado/{len(PASSOS) + 2}.jpg"] = fechamento_post()
    for chave in DESTAQUES:
        pecas[f"2-stories-dos-destaques/{chave}.jpg"] = story_destaque(chave)
        pecas[f"3-capas-dos-destaques/{chave}.jpg"] = capa_destaque(chave)
    return pecas


def main(pasta="kit-instagram"):
    destino = Path(pasta)
    for nome, imagem in montar().items():
        arquivo = destino / nome
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_bytes(design.jpeg(imagem, 1_500_000, qualidades=(92, 85, 78)))
    print(f"Kit do perfil salvo em {destino.resolve()}")


if __name__ == "__main__":
    main(*sys.argv[1:2])
