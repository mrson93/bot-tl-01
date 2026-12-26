"""Top 5 numerado nos Stories do Instagram (teste iniciado em dez/2026).

A API não aceita link clicável no Story. Aqui o Story mostra um número e os
links ficam, na mesma ordem, no topo de canaltabarato.com.br/achados (link do
perfil) e de /stories (botão da resposta automática ao QUERO).
"""
import time

import carrossel
import carrossel_card
import config
import design
import instagram_stories
import story_card

NOME = "Instagram Top 5"
NOME_FACEBOOK = "Facebook Top 5"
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


def facebook_configurado() -> bool:
    """O álbum do Facebook acompanha FACEBOOK_SO_TOP5, sem depender dos Stories."""
    return bool(config.FACEBOOK_ATIVO and config.FACEBOOK_SO_TOP5
                and config.FACEBOOK_PAGE_ID and config.FACEBOOK_PAGE_ACCESS_TOKEN)


def titulo(agora) -> str:
    return "TOP 5 DA NOITE" if agora.hour >= 18 else "TOP 5 DO DIA"


def ordenar(candidatas, cliques):
    """Mais clicadas primeiro; no empate, a maior queda de preço."""
    return sorted(candidatas, reverse=True, key=lambda o: (
        cliques.get(o["oferta_id"], 0), carrossel._queda(o)))


def _chamada(texto):
    if config.INSTAGRAM_DIRECT_ATIVO:
        texto += " ou responda QUERO"
    return [(texto, design.fonte(44, "inter_semi"), design.TINTA)]


def capa(titulo_, ofertas, fotos):
    canvas, draw = story_card.tela()
    design.logo(canvas, TOPO + 30, altura=82, fundo=design.BRANCO)
    design.centro_junto(draw, TOPO + 260, titulo_.capitalize(), design.fonte(128, "inter_forte"),
                        aperto=-0.05)
    quedas = [q["pct"] for q in map(design.queda, ofertas) if q]
    gancho = f"Até {max(quedas)}% abaixo do preço anterior" if quedas else "Preço conferido agora"
    design.centro_junto(draw, TOPO + 340, gancho, design.fonte(44, "inter"),
                        design.CINZA_TEXTO, -0.02)
    # O número é o que a pessoa vai procurar no link do perfil.
    design.mosaico(canvas, TOPO + 410, FIM - 150, fotos)
    story_card.rodape(draw, _chamada("Links no perfil"), "Preços podem mudar")
    return canvas


def cartao(numero, oferta, foto):
    canvas, draw = story_card.tela()
    topo = story_card.rodape(draw, _chamada(f"Nº {numero} no link do perfil"),
                             "Preço pode mudar")
    story_card.desenhar_oferta(canvas, oferta, foto, topo - 30, numero=numero)
    return canvas


def fechamento():
    canvas, draw = story_card.tela()
    design.logo(canvas, 520, altura=110, fundo=design.BRANCO)
    y = 850
    for linha in ("Qual você", "levaria?"):
        design.centro_junto(draw, y, linha, design.fonte(150, "inter_forte"), aperto=-0.05)
        y += 150
    y += 20
    for linha in ("Abra o link do perfil", "e procure o número."):
        design.centro_junto(draw, y, linha, design.fonte(60, "inter"), design.CINZA_TEXTO, -0.025)
        y += 74
    story_card.rodape(draw, [
        ("Mais ofertas todo dia no Telegram", design.fonte(44, "inter_semi"), design.TINTA),
        ("canal Tá Barato", design.fonte(44, "inter"), design.CINZA_TEXTO),
    ], carrossel_card.ENDERECO_ACHADOS)
    return canvas


def gerar(titulo_, ofertas, fotos):
    """JPEGs na ordem de publicação: capa, uma por oferta e fechamento."""
    telas = [capa(titulo_, ofertas, fotos)]
    telas += [cartao(i, o, f) for i, (o, f) in enumerate(zip(ofertas, fotos), 1)]
    telas.append(fechamento())
    return [design.jpeg(t, 850_000) for t in telas]


def gerar_facebook(ofertas, fotos):
    """Um cartão quadrado e numerado por oferta: a montagem do álbum não corta."""
    return [carrossel_card.jpeg(carrossel_card.slide_produto(i, o, f, carrossel_card.QUADRADO))
            for i, (o, f) in enumerate(zip(ofertas, fotos), 1)]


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
