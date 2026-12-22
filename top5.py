"""Top 5 numerado nos Stories do Instagram (teste iniciado em dez/2026).

A API não aceita link clicável no Story. Aqui o Story mostra um número e os
links ficam, na mesma ordem, no topo de canaltabarato.com.br/achados (link do
perfil) e de /stories (botão da resposta automática ao QUERO).
"""
import time

from PIL import Image, ImageDraw, ImageOps

import carrossel
import carrossel_card
import config
import design
import instagram_stories
import story_card

NOME = "Instagram Top 5"
TRACKING_ID = "instagram"
CHAVE = "top5"
QUANTIDADE = 5
TOTAL_STORIES = QUANTIDADE + 2
LARGURA, ALTURA = story_card.LARGURA, story_card.ALTURA
TOPO, FIM = story_card.ZONA_TOPO, story_card.ZONA_FIM
# Filtro geral para as regras de variedade do carrossel (sem quase iguais).
TEMA = (CHAVE, "TOP 5", lambda o, c: True, carrossel._queda, ())


def esta_configurado() -> bool:
    return instagram_stories.esta_configurada()


def titulo(agora) -> str:
    return "TOP 5 DA NOITE" if agora.hour >= 18 else "TOP 5 DO DIA"


def ordenar(candidatas, cliques):
    """Mais clicadas primeiro; no empate, a maior queda de preço."""
    return sorted(candidatas, reverse=True, key=lambda o: (
        cliques.get(o["oferta_id"], 0), carrossel._queda(o)))


def _base():
    canvas = Image.new("RGB", (LARGURA, ALTURA), design.AMARELO)
    design.logo(canvas, TOPO + 10, altura=110)
    return canvas, ImageDraw.Draw(canvas)


def _painel(draw, topo, chamada, detalhe):
    draw.rounded_rectangle((design.MARGEM, topo, LARGURA - design.MARGEM, FIM),
                           radius=design.RAIO, fill=design.BRANCO)
    y = design.texto_centro(draw, topo + 44, chamada, design.fonte(66, "forte"),
                            cor=design.VERMELHO)
    if config.INSTAGRAM_DIRECT_ATIVO:
        y = design.texto_centro(draw, y + 16, "ou responda QUERO", design.fonte(46, "forte"))
    design.texto_centro(draw, FIM - 54, detalhe, design.fonte(design.TEXTO_MINIMO, "semi"),
                        cor=design.CINZA)


def capa(titulo_, ofertas, fotos):
    canvas, draw = _base()
    y = design.texto_centro(draw, 390, titulo_, design.fonte(120, "forte"))
    gancho = carrossel_card.gancho_da_capa(ofertas) or "preço conferido agora"
    caixa = design.pilula(draw, (LARGURA // 2, y + 65), gancho, design.fonte(46, "forte"),
                          fundo=design.VERMELHO, folga=32, altura=72)
    painel = FIM - 250
    vao, topo = 24, int(caixa[3]) + 40
    alto = (painel - 40 - topo - vao) // 2
    # Três em cima e duas embaixo, com o número que a pessoa vai procurar.
    for linha, indices in enumerate(((0, 1, 2), (3, 4))):
        largo = (LARGURA - 2 * design.MARGEM - (len(indices) - 1) * vao) // len(indices)
        y0 = topo + linha * (alto + vao)
        for coluna, i in enumerate(indices):
            x0 = design.MARGEM + coluna * (largo + vao)
            draw.rounded_rectangle((x0, y0, x0 + largo, y0 + alto), radius=design.RAIO,
                                   fill=design.BRANCO)
            foto = ImageOps.contain(fotos[i], (largo - 48, alto - 48), Image.Resampling.LANCZOS)
            canvas.paste(foto, (x0 + (largo - foto.width) // 2, y0 + (alto - foto.height) // 2))
            draw.ellipse((x0 + 14, y0 + 14, x0 + 98, y0 + 98), fill=design.AMARELO)
            draw.text((x0 + 56, y0 + 56), str(i + 1), font=design.fonte(56, "forte"),
                      fill=design.TINTA, anchor="mm")
    _painel(draw, painel, "Links no perfil", "#ad · preços podem mudar")
    return canvas


def cartao(numero, oferta, foto):
    canvas, draw = _base()
    painel = FIM - 250
    preco = painel - 40 - design.altura_preco(oferta, 124)
    linhas, fonte = design.ajustar(draw, carrossel_card.titulo_do_slide(oferta), 960, 170,
                                   (50, 46, 42, 38), max_linhas=3, cortar=True)
    topo_titulo = preco - 32 - design.altura_bloco(linhas, fonte)
    design.cartao_foto(canvas, (design.MARGEM, 380, LARGURA - design.MARGEM, topo_titulo - 36),
                       foto, numero=numero)
    design.texto_centro(draw, topo_titulo, linhas, fonte)
    design.bloco_preco(draw, preco, oferta, tamanho=124)
    _painel(draw, painel, f"Nº {numero} no link do perfil",
            f"{oferta.get('fonte') or 'Loja'} · #ad · preço pode mudar")
    return canvas


def fechamento():
    canvas, draw = _base()
    y = design.texto_centro(draw, 560, "Qual você levaria?", design.fonte(104, "forte"))
    y = design.texto_centro(draw, y + 40, "Toque no link do perfil", design.fonte(60, "semi"))
    y = design.texto_centro(draw, y + 12, "e procure o número", design.fonte(60, "semi"))
    y = design.texto_centro(draw, y + 130, "Mais ofertas todo dia no Telegram:",
                            design.fonte(46, "semi"))
    design.texto_centro(draw, y + 16, "canal Tá Barato", design.fonte(60, "forte"))
    _painel(draw, FIM - 250, "Links no perfil", carrossel_card.ENDERECO_ACHADOS + " · #ad")
    return canvas


def gerar(titulo_, ofertas, fotos):
    """JPEGs na ordem de publicação: capa, uma por oferta e fechamento."""
    telas = [capa(titulo_, ofertas, fotos)]
    telas += [cartao(i, o, f) for i, (o, f) in enumerate(zip(ofertas, fotos), 1)]
    telas.append(fechamento())
    return [design.jpeg(t, 850_000, qualidades=(86, 76, 66)) for t in telas]


def cabe_no_limite(conta) -> bool:
    """Há espaço para a sequência inteira no limite de 24 h do Instagram?"""
    try:
        dados = (instagram_stories._get(f"{conta}/content_publishing_limit", {
            "fields": "quota_usage,config"}).get("data") or [{}])[0]
        total = int((dados.get("config") or {}).get("quota_total") or 0)
        return not total or int(dados.get("quota_usage") or 0) + TOTAL_STORIES <= total
    except Exception:
        return True   # sem a informação, a própria publicação dirá


def preparar(conta, urls):
    """Cria e aguarda todos os contêineres antes de publicar o primeiro Story."""
    ids = [str(instagram_stories._post(f"{conta}/media", {
        "media_type": "STORIES", "image_url": url})["id"]) for url in urls]
    for container in ids:
        instagram_stories._aguardar_container(container)
    return ids


def publicar(conta, containers):
    """Publica em ordem e para na primeira falha. Devolve (publicados, erro)."""
    for feitos, container in enumerate(containers):
        try:
            # Sem repetição: a falha de rede pode vir depois de publicar.
            instagram_stories._post(f"{conta}/media_publish", {"creation_id": container},
                                    repetir_rede=False)
        except Exception as erro:
            return feitos, erro
        time.sleep(2)
    return len(containers), None
