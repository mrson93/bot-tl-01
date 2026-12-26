"""Carrossel diário no Instagram: 5 achados com queda real de preço, num tema.

Posts que o público salva e manda para os amigos crescem o perfil. Os links
ficam na página fixa canaltabarato.com.br/achados (link da bio), que o bot
atualiza com a lista de cada carrossel.
"""
import time
from datetime import datetime

import carrossel_card
import config
import desempenho
import instagram_stories
import reels
import seguranca
import site_publisher
import telegram_poster as fmt
import video_reel

NOME_INSTAGRAM = "Instagram Carrossel"
NOME_FACEBOOK = "Facebook Carrossel"
TRACKING_ID = "carrossel"
QUANTIDADE = 5
MAX_POR_CATEGORIA = 2
CATEGORIAS_CASA = {"casa", "cozinha"}


def _categoria(oferta):
    return str(oferta.get("categoria") or "").strip().lower()


def _preco(oferta):
    try:
        return float(oferta.get("price") or 0)
    except (TypeError, ValueError):
        return 0.0


def _queda(oferta):
    valores = video_reel.precos(oferta)
    return valores[3] if valores else float(oferta.get("priceDiscountRate") or 0)


# chave, título da capa, filtro, ordenação (maior primeiro), meses (vazio = sempre)
TEMAS = (
    ("casa50", "5 ACHADOS DE CASA ATÉ R$ 50",
     lambda o, c: _categoria(o) in CATEGORIAS_CASA and 0 < _preco(o) <= 50, _queda, ()),
    ("quedas", "CAIU DE PREÇO ESTA SEMANA", lambda o, c: _preco(o) > 0, _queda, ()),
    ("presentes", "PRESENTES ATÉ R$ 100",
     lambda o, c: 20 <= _preco(o) <= 100 and _categoria(o) not in {"mercado", "alimentos"},
     _queda, (11, 12)),
    ("cliques", "OS MAIS CLICADOS DA SEMANA",
     lambda o, c: c.get(o["oferta_id"], 0) > 0, lambda o, c=None: 0, ()),
    ("casa100", "5 ACHADOS DE CASA ATÉ R$ 100",
     lambda o, c: _categoria(o) in CATEGORIAS_CASA and 0 < _preco(o) <= 100, _queda, ()),
    ("cozinha", "COZINHA NOVA GASTANDO POUCO", lambda o, c: _categoria(o) == "cozinha", _queda, ()),
    ("beleza", "ACHADOS DE BELEZA QUE VALEM CADA CENTAVO",
     lambda o, c: _categoria(o) == "beleza", _queda, ()),
    ("moda", "LOOK NOVO SEM ESTOURAR O CARTÃO",
     lambda o, c: _categoria(o) == "moda" and 0 < _preco(o) <= 200, _queda, ()),
    ("esportes", "PRA TREINAR GASTANDO MENOS",
     lambda o, c: _categoria(o) == "esportes", _queda, ()),
    ("infantil", "A CRIANÇADA VAI AMAR",
     lambda o, c: _categoria(o) == "infantil", _queda, ()),
    ("pet", "MIMOS PRO SEU PET", lambda o, c: _categoria(o) == "pet", _queda, ()),
)
TEMAS_DE_UMA_CATEGORIA = {"casa50", "casa100", "cozinha", "beleza", "moda", "esportes",
                          "infantil", "pet"}
# O tema geral é o que mais sai (serve para qualquer produto): o título muda a
# cada vez, para o feed não mostrar a mesma capa.
TITULOS_ALTERNADOS = {
    # 5 títulos: quem volta depois de 7 ou 8 dias nunca cai no mesmo.
    "quedas": ("CAIU DE PREÇO ESTA SEMANA", "5 PREÇOS QUE VALEM O PRINT",
               "O PREÇO CAIU, A GENTE AVISA", "5 OFERTAS SEM DESCONTO FAKE",
               "PRA COMPRAR SEM PESO NA CONSCIÊNCIA"),
}
# Pergunta da legenda: comentário é o que faz o post chegar a quem não segue.
PERGUNTAS = {
    "casa50": "Qual desses vai pra sua casa?",
    "casa100": "Qual desses falta na sua casa?",
    "quedas": "Qual você estava esperando baixar?",
    "presentes": "Pra quem você daria um desses?",
    "cliques": "Você também clicaria em qual?",
    "cozinha": "Qual desses ia facilitar a sua vida na cozinha?",
    "beleza": "Qual desses você já usa e recomenda?",
    "moda": "Qual combina mais com você?",
    "esportes": "Qual ia te fazer voltar a treinar?",
    "infantil": "Qual ia fazer a festa aí em casa?",
    "pet": "Conta aqui o nome do seu pet: qual ele ia escolher?",
}


def temas_do_dia(data, usados=None):
    """Temas na ordem de tentativa: o do dia primeiro, depois os seguintes.

    `usados` é {tema: quando saiu}. Quem saiu há pouco vai para o fim da fila,
    do mais antigo para o mais recente, e só volta se nenhum outro fechar.
    """
    usados = usados or {}
    validos = [t for t in TEMAS if not t[4] or data.month in t[4]]
    inicio = data.toordinal() % len(validos)
    ordem = validos[inicio:] + validos[:inicio]
    return ([t for t in ordem if t[0] not in usados]
            + sorted((t for t in ordem if t[0] in usados), key=lambda t: usados[t[0]]))


def titulo_do_tema(tema, data):
    """Título da capa; o do tema geral alterna conforme o dia."""
    opcoes = TITULOS_ALTERNADOS.get(tema[0]) or (tema[1],)
    return opcoes[data.toordinal() % len(opcoes)]


def ordenar(tema, candidatas, cliques):
    _, _, filtro, chave, _ = tema
    aptas = [o for o in candidatas if filtro(o, cliques)]
    if tema[0] == "cliques":
        return sorted(aptas, key=lambda o: cliques.get(o["oferta_id"], 0), reverse=True)
    return sorted(aptas, key=chave, reverse=True)


# Itens íntimos não entram no carrossel: a capa mostra os 5 produtos no feed.
TERMOS_INTIMOS = ("intimo", "intima", "intimos", "intimas", "preservativo", "camisinha",
                  "lubrificante intimo", "sexual", "vibrador", "erotico", "erotica",
                  "libido", "absorvente", "fralda geriatrica", "hemorroida")
# Ninguém dá de presente: suplemento, remédio e cuidado de saúde.
TERMOS_NAO_PRESENTE = ("creatina", "whey", "colageno", "suplemento", "suplementos", "capsulas",
                       "comprimidos", "vitamina", "multivitaminico", "omega 3", "pre treino",
                       "termogenico", "bcaa", "glutamina", "melatonina", "remedio",
                       "emagrecedor", "refil", "clareador", "antiqueda", "minoxidil")
SEMELHANCA_MAXIMA = 0.4
_SEM_TIPO = {"kit", "combo", "conjunto", "jogo", "novo", "nova", "original", "promocao", "oferta"}


def _tem_termo(oferta, termos):
    titulo = desempenho._normalizar(oferta.get("productName"))
    return any(desempenho._contem_termo(titulo, termo) for termo in termos)


def tipo_do_produto(oferta):
    """Primeira palavra que diz o que é o produto ("kit 2x sérum..." -> "serum")."""
    for palavra in desempenho._normalizar(oferta.get("productName")).split():
        if len(palavra) >= 3 and not palavra[0].isdigit() and palavra not in _SEM_TIPO:
            return palavra
    return ""


def _repete_produto(escolhidas, oferta, limite_do_tipo):
    """Já há um quase igual (mesma marca e tipo) ou itens demais do mesmo tipo?"""
    if any(desempenho.produtos_semelhantes(o, oferta, SEMELHANCA_MAXIMA) for o in escolhidas):
        return True
    tipo = tipo_do_produto(oferta)
    return bool(tipo) and sum(tipo_do_produto(o) == tipo for o in escolhidas) >= limite_do_tipo


def cabe_na_lista(escolhidas, oferta, tema):
    """Produtos variados: sem quase iguais, sem itens íntimos e no máximo 2 da
    mesma categoria (nos temas de uma categoria só, no máximo 2 do mesmo tipo)."""
    if any(o["oferta_id"] == oferta["oferta_id"] for o in escolhidas):
        return False
    # Regra do carrossel: sem nome legível (só selo e preço), a oferta fica de fora.
    try:
        carrossel_card.titulo_do_slide(oferta)
    except ValueError:
        return False
    if _tem_termo(oferta, TERMOS_INTIMOS):
        return False
    if tema[0] == "presentes" and _tem_termo(oferta, TERMOS_NAO_PRESENTE):
        return False
    uma_categoria = tema[0] in TEMAS_DE_UMA_CATEGORIA
    if _repete_produto(escolhidas, oferta, 2 if uma_categoria else 1):
        return False
    if uma_categoria:
        return True
    categoria = _categoria(oferta)
    return not categoria or sum(_categoria(o) == categoria for o in escolhidas) < MAX_POR_CATEGORIA


def esta_configurado():
    return bool(config.CAROSSEL_ATIVO and config.FACEBOOK_PAGE_ID
                and config.FACEBOOK_PAGE_ACCESS_TOKEN)


def _nome_curto(oferta, limite=60):
    return video_reel._titulo_curto(oferta, limite)


def _condicoes(oferta):
    """" no Pix, cupom X": o que o preço exige, ao lado dele."""
    extras = [("cupom" + c[5:]) if c.startswith("Cupom:") else "membros Prime" for c in reels.condicoes_preco(oferta)]
    return fmt.sufixo_preco(oferta) + "".join(f", {e}" for e in extras)


def legenda(titulo_tema, ofertas, pergunta=""):
    frase = titulo_tema.capitalize().replace("r$", "R$")
    linhas = [f"{frase} 👇", ""]
    for i, oferta in enumerate(ofertas, 1):
        valores = video_reel.precos(oferta)
        queda = f" (-{valores[3]}%)" if valores else ""
        linhas.append(f"{i}. {_nome_curto(oferta)}: {reels._preco(oferta.get('price'))}{_condicoes(oferta)}{queda}")
        linhas.append("")
    # No máximo 2 emojis na legenda (👇 e 🔗): mais que isso tem cara de spam.
    rodape = [*([pergunta] if pergunta else []),
               "Salva pra não perder e manda pra quem precisa.",
               "🔗 Links no perfil: canaltabarato.com.br/achados",
               "Mais ofertas todo dia no canal Tá Barato no Telegram.",
               "Preços podem mudar.", fmt.com_ad(config.CAROSSEL_HASHTAGS)]
    return ("\n".join(linhas) + "\n" + "\n\n".join(rodape)).strip()[:2100]


def legenda_facebook(titulo_tema, ofertas, itens, pergunta=""):
    """Facebook aceita link clicável na legenda: cada achado com o seu link."""
    frase = titulo_tema.capitalize().replace("r$", "R$")
    linhas = [f"{frase} 👇", ""]
    for i, (oferta, item) in enumerate(zip(ofertas, itens), 1):
        valores = video_reel.precos(oferta)
        queda = f" (-{valores[3]}%)" if valores else ""
        linhas.append(f"{i}. {_nome_curto(oferta)}: {reels._preco(oferta.get('price'))}{_condicoes(oferta)}{queda}")
        linhas.append(f"👉 {reels.link_clicavel(item['link'], 'Link do carrossel')}")
        linhas.append("")
    rodape = [*([pergunta] if pergunta else []), "💾 Salva pra não perder e manda pra quem precisa.",
               "📣 Mais ofertas todo dia no canal Tá Barato no Telegram.",
               "Preços podem mudar.", fmt.com_ad(config.CAROSSEL_HASHTAGS)]
    return ("\n".join(linhas) + "\n" + "\n\n".join(rodape)).strip()[:2100]


def _hospedar(slides):
    urls = []
    for slide in slides:
        url = site_publisher.publicar_imagem_story(slide)
        site_publisher.verificar_imagem_publica_story(url, len(slide))
        urls.append(url)
    return urls


def postar_instagram(urls, texto) -> str:
    """Um contêiner por imagem, o contêiner do carrossel e a publicação."""
    conta = instagram_stories._conta_instagram()
    filhos = []
    for url in urls:
        item = reels._graph("POST", f"{conta}/media", {"image_url": url, "is_carousel_item": "true"},
                            prefixo="Instagram recusou uma imagem do carrossel")
        filhos.append(reels._id(item.get("id"), "Imagem do carrossel"))
    container = reels._graph("POST", f"{conta}/media", {
        "media_type": "CAROUSEL", "children": ",".join(filhos), "caption": texto,
    }, prefixo="Instagram recusou o carrossel")
    container_id = reels._id(container.get("id"), "Contêiner do carrossel")
    for tentativa in range(config.REELS_ESPERA_TENTATIVAS):
        corpo = reels._graph("GET", container_id, params={"fields": "status_code"},
                             prefixo="Instagram recusou a consulta do carrossel")
        status = str(corpo.get("status_code") or "").upper()
        if status in {"FINISHED", ""}:
            break
        if status in {"ERROR", "EXPIRED"}:
            raise RuntimeError("Instagram não processou o carrossel")
        if tentativa + 1 < config.REELS_ESPERA_TENTATIVAS:
            time.sleep(config.REELS_ESPERA_SEGUNDOS)
    else:
        raise RuntimeError("Instagram demorou demais para processar o carrossel")
    # Sem nova tentativa: uma falha de rede aqui pode vir depois de publicar.
    publicado = reels._graph("POST", f"{conta}/media_publish", {"creation_id": container_id},
                             prefixo="Instagram recusou a publicação do carrossel")
    return reels._id(publicado.get("id"), "Carrossel publicado")


def postar_facebook(urls, texto) -> str:
    """Álbum na Página: fotos não publicadas e um post com todas anexadas."""
    pagina = reels._id(config.FACEBOOK_PAGE_ID, "ID da Página")
    fotos = []
    for url in urls:
        foto = reels._graph("POST", f"{pagina}/photos", {"url": url, "published": "false"},
                            prefixo="Facebook recusou uma imagem do carrossel")
        fotos.append(reels._id(foto.get("id"), "Foto do carrossel"))
    dados = {"message": texto}
    for i, foto in enumerate(fotos):
        dados[f"attached_media[{i}]"] = f'{{"media_fbid":"{foto}"}}'
    post = reels._graph("POST", f"{pagina}/feed", dados, prefixo="Facebook recusou o carrossel")
    post_id = str(post.get("id") or "")
    if not post_id:
        raise RuntimeError("Facebook não confirmou o carrossel")
    return post_id


def item_da_pagina(numero, oferta, link):
    valores = video_reel.precos(oferta)
    return {
        "n": numero, "oferta_id": str(oferta.get("oferta_id") or ""),
        "titulo": _nome_curto(oferta, 120), "preco": _preco(oferta),
        "antes": round(valores[1], 2) if valores else None,
        "queda": valores[3] if valores else None,
        "media_30d": bool(valores and valores[0].startswith("MÉDIA")),
        "loja": str(oferta.get("fonte") or ""),
        "imagem": str(oferta.get("imageUrl") or ""),
        "link": seguranca.validar_url_https_publica(link, "Link do carrossel"),
    }


def publicar_na_pagina(chave_tema, titulo_tema, itens, agora=None):
    """Grava a lista do carrossel na página /achados (link da bio)."""
    agora = agora or datetime.now()
    site_publisher.publicar_achados({
        "id": f"{agora.strftime('%Y%m%d%H')}-{chave_tema}", "tema": titulo_tema,
        "criado_em": int(agora.timestamp()), "itens": itens,
    })
