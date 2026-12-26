"""Folha de revisão das artes do bot: todos os layouts, com dados normais e de pior caso.

Uso: python scripts/folha_layouts.py [pasta_de_saida]

Gera cada arte (Story, Top 5, feed, X, carrossel e cenas do Reel) com uma foto
desenhada aqui (não baixa nada) e monta folha.jpg e pior_caso.jpg para
olhar antes de publicar mudanças de layout.
"""
import io
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import carrossel_card  # noqa: E402
import feed_card  # noqa: E402
import story_card  # noqa: E402
import top5  # noqa: E402
import video_reel  # noqa: E402

LINK = "https://go.canaltabarato.com.br/abc123"

NORMAL = {
    "productName": "Jogo de Panelas Antiaderente Tramontina Turim 10 Peças com Tampa de Vidro",
    "price": 189.9, "precoOriginal": 299.9, "priceDiscountRate": 37,
    "fonte": "Shopee", "imageUrl": "https://exemplo/foto.jpg", "_media_30d": 259.9,
}
PIOR = {
    "productName": ("🔥 KIT 3 PEÇAS CONJUNTO ORGANIZADOR MULTIUSO DOBRÁVEL PARA GUARDA-ROUPA "
                    "CLOSET GAVETA COM DIVISÓRIAS TECIDO NÃO TECIDO PREMIUM ENVIO IMEDIATO"),
    "price": 12345.67, "priceDiscountRate": 38, "fonte": "Mercado Livre",
    "imageUrl": "", "_media_30d": 15999.0,
}


def foto(cor="#4A90D9"):
    imagem = Image.new("RGB", (800, 800), "white")
    draw = ImageDraw.Draw(imagem)
    draw.ellipse((150, 150, 650, 650), fill=cor)
    draw.rectangle((300, 500, 500, 700), fill="#555555")
    return imagem


def _abrir(arte):
    return Image.open(io.BytesIO(arte)) if isinstance(arte, (bytes, bytearray)) else arte


def artes(oferta, com_foto=True):
    imagem = foto() if com_foto else None
    original = story_card._baixar_imagem
    story_card._baixar_imagem = lambda url: imagem
    try:
        lista = [("story", story_card.gerar(oferta, LINK)), ("feed", feed_card.gerar(oferta)),
                 ("x", feed_card.gerar_x(oferta))]
    finally:
        story_card._baixar_imagem = original
    lista.append(("capa", carrossel_card.capa("Casa até R$ 50", [imagem] * 5)))
    lista.append(("slide", carrossel_card.slide_produto(1, oferta, imagem)))
    lista.append(("fechamento", carrossel_card.fechamento()))
    lista.append(("top5_oferta", top5.cartao(1, oferta, imagem)))
    if com_foto:
        lista.append(("top5_capa", top5.capa("TOP 5 DO DIA", [oferta] * 5, [imagem] * 5)))
        lista.append(("top5_fechamento", top5.fechamento()))
        for nome, cena in zip(("gancho", "foto", "preco", "chamada"),
                              video_reel.cenas(oferta, LINK, imagem)):
            lista.append((f"reel_{nome}", cena))
    return [(nome, _abrir(arte).convert("RGB")) for nome, arte in lista]


def folha(imagens, altura=900, por_linha=5):
    miniaturas = [im.resize((round(im.width * altura / im.height), altura)) for im in imagens]
    linhas = [miniaturas[i:i + por_linha] for i in range(0, len(miniaturas), por_linha)]
    largura = max(sum(m.width for m in linha) + 12 * (len(linha) - 1) for linha in linhas)
    saida = Image.new("RGB", (largura, len(linhas) * (altura + 12)), "#888888")
    for indice, linha in enumerate(linhas):
        x = 0
        for miniatura in linha:
            saida.paste(miniatura, (x, indice * (altura + 12)))
            x += miniatura.width + 12
    return saida


def main(pasta):
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    for nome_folha, oferta, com_foto in (("folha", NORMAL, True), ("pior_caso", PIOR, False)):
        geradas = artes(oferta, com_foto)
        for nome, imagem in geradas:
            imagem.save(pasta / f"{nome_folha}_{nome}.jpg", quality=85)
        folha([im for _, im in geradas]).save(pasta / f"{nome_folha}.jpg", quality=80)
    print(f"Folhas em {pasta}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "relatorios/layouts")
