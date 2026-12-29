"""Publica uma oferta no Bluesky (AT Protocol).

Diferente do Telegram: limite de 300 caracteres, a imagem precisa ser enviada
(upload) e o link vira um "facet" pra ficar clicavel.
"""
from datetime import datetime, timezone
from io import BytesIO
from urllib.parse import urlsplit

import requests
from PIL import Image

import config
import feed_card
import seguranca
import telegram_poster as fmt
import texto_curto
import observabilidade

NOME = "Bluesky"
TRACKING_ID = config.BLUESKY_TRACKING_ID  # vazio = usa o padrao da loja
MAX_IMAGEM_BYTES = 1_000_000
# Sem o idioma, o post some para quem filtra o feed por português.
IDIOMAS = ["pt"]
# Fotos maiores que o limite do Bluesky são baixadas até aqui e comprimidas.
MAX_DOWNLOAD_BYTES = 8_000_000


def _link_exibivel(link: str) -> str:
    """Mantém links curtos; em URLs longas, mostra só o domínio clicável."""
    if len(link) <= 100:
        return link
    host = urlsplit(link).netloc.removeprefix("www.")
    return host or link


def _eh_link_mercado_livre(link: str) -> bool:
    host = urlsplit(link).netloc.lower().split(":", 1)[0]
    return host == "mercadolivre.com.br" or host.endswith(".mercadolivre.com.br")


def _imagem_omitida(motivo: str, codigo="indisponivel", oferta=None):
    """Registra o fallback sem expor URL, conteúdo remoto ou credenciais."""
    print(f"   ⚠️  Bluesky publicado sem imagem: {motivo}.")
    oferta = oferta or {}
    observabilidade.evento(
        "fallback", oferta_id=oferta.get("oferta_id"), canal=NOME,
        fonte=oferta.get("fonte"), motivo=f"bluesky_imagem_{codigo}",
    )
    return None


def esta_configurada() -> bool:
    return bool(config.BLUESKY_HANDLE and config.BLUESKY_APP_PASSWORD)


def _pds() -> str:
    return seguranca.validar_origem_https_publica(
        config.BLUESKY_PDS, "PDS do Bluesky"
    )


def _sessao() -> dict:
    pds = _pds()
    r = requests.post(
        f"{pds}/xrpc/com.atproto.server.createSession",
        json={"identifier": config.BLUESKY_HANDLE, "password": config.BLUESKY_APP_PASSWORD},
        timeout=30,
        allow_redirects=False,
    )
    if not 200 <= r.status_code < 300:
        raise RuntimeError(seguranca.redigir_segredos(
            f"Bluesky recusou a sessao ({r.status_code}): {r.text[:300]}"
        ))
    r.raise_for_status()
    return r.json()  # tem accessJwt e did


def _upload_imagem(jwt: str, url_imagem: str, oferta=None, hosts=None):
    """Baixa a imagem do produto e envia pro Bluesky.

    Retorna {"image": blob, "aspectRatio": ...} para o post, ou None.
    """
    if not url_imagem:
        return _imagem_omitida("imagem ausente na oferta", "ausente", oferta)
    try:
        url_imagem = seguranca.validar_url_https_em_hosts(
            url_imagem, hosts or config.IMAGEM_HOSTS_PERMITIDOS, "URL da imagem"
        )
        url_imagem = seguranca.validar_url_https_publica(
            url_imagem, "URL da imagem", resolver=True
        )
    except ValueError:
        return _imagem_omitida("URL da imagem rejeitada pela segurança", "seguranca", oferta)
    try:
        img = requests.get(
            url_imagem, timeout=30, stream=True, allow_redirects=False
        )
    except requests.RequestException:
        return _imagem_omitida("falha ao baixar a imagem", "download", oferta)
    try:
        if not 200 <= img.status_code < 300:
            if 300 <= img.status_code < 400:
                return _imagem_omitida("redirecionamento não permitido")
            return _imagem_omitida(f"download recusado (HTTP {img.status_code})")
        img.raise_for_status()
        tipo = img.headers.get("Content-Type", "").split(";", 1)[0].strip()
        if tipo and not tipo.lower().startswith("image/"):
            return _imagem_omitida("conteúdo recebido não é uma imagem")
        try:
            tamanho = int(img.headers.get("Content-Length", 0))
        except (TypeError, ValueError):
            tamanho = 0
        if tamanho > MAX_DOWNLOAD_BYTES:
            return _imagem_omitida("imagem original maior que 8 MB")

        dados = bytearray()
        for pedaco in img.iter_content(chunk_size=64 * 1024):
            if not pedaco:
                continue
            dados.extend(pedaco)
            if len(dados) > MAX_DOWNLOAD_BYTES:
                return _imagem_omitida("imagem baixada ultrapassou 8 MB")
    finally:
        img.close()
    tipo_envio = img.headers.get("Content-Type", "image/jpeg")
    if len(dados) > MAX_IMAGEM_BYTES:
        try:
            dados, tipo_envio = _comprimir(bytes(dados)), "image/jpeg"
        except (OSError, ValueError, Image.DecompressionBombError):
            return _imagem_omitida("não foi possível reduzir a imagem para 1 MB")
    return _enviar_imagem(jwt, bytes(dados), tipo_envio)


def _enviar_imagem(jwt: str, dados: bytes, tipo_envio="image/jpeg"):
    try:
        r = requests.post(
            f"{_pds()}/xrpc/com.atproto.repo.uploadBlob",
            data=dados,
            headers={
                "Authorization": f"Bearer {jwt}",
                "Content-Type": tipo_envio,
            },
            timeout=30,
            allow_redirects=False,
        )
    except requests.RequestException:
        return _imagem_omitida("falha ao enviar a imagem ao Bluesky")
    if not 200 <= r.status_code < 300:
        return _imagem_omitida(f"upload recusado pelo Bluesky (HTTP {r.status_code})")
    r.raise_for_status()
    blob = r.json().get("blob")
    if not blob:
        return _imagem_omitida("Bluesky não retornou o identificador da imagem")
    return {"image": blob, **_proporcao(dados)}


def _proporcao(dados: bytes) -> dict:
    """Largura e altura da foto: sem isso o app mostra um quadrado com faixas."""
    try:
        with Image.open(BytesIO(dados)) as foto:
            largura, altura = foto.size
            if foto.getexif().get(0x0112, 1) >= 5:  # foto deitada pela câmera
                largura, altura = altura, largura
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return {}
    # Muito comprida, o app cortaria: no quadrado ela continua inteira.
    if min(largura, altura) < 1 or altura > 2 * largura:
        return {}
    return {"aspectRatio": {"width": largura, "height": altura}}


def _comprimir(dados: bytes) -> bytes:
    """Reduz uma foto grande a um JPEG dentro do limite do Bluesky."""
    with Image.open(BytesIO(dados)) as original:
        foto = original.convert("RGB")
    for lado, qualidade in ((2000, 85), (1600, 80), (1200, 75), (1000, 70)):
        copia = foto.copy()
        copia.thumbnail((lado, lado))
        saida = BytesIO()
        copia.save(saida, format="JPEG", quality=qualidade, optimize=True)
        if saida.tell() <= MAX_IMAGEM_BYTES:
            return saida.getvalue()
    raise ValueError("imagem continua maior que 1 MB")


FIM_OFERTA = "\n\n" + fmt.com_ad()


def montar_texto(oferta: dict, link_afiliado: str) -> tuple:
    """Texto até o link (com o FIM_OFERTA cabe nos 300) e onde o link começa, em bytes."""
    link_afiliado = seguranca.validar_url_https_publica(
        link_afiliado, "Link de afiliado"
    )
    # O link do Mercado Livre por extenso ocupa até 200 dos 300 caracteres: só
    # aparece inteiro se couber tudo. Senão mostra o domínio, e o clique
    # continua abrindo o link inteiro, com o código de afiliado.
    curto = _link_exibivel(link_afiliado)
    exibido = link_afiliado if _eh_link_mercado_livre(link_afiliado) else curto
    texto = texto_curto.montar(oferta, exibido, 300 - len(FIM_OFERTA), len, texto_curto.ORDEM_BLUESKY,
                               link_curto=curto)
    if not texto.endswith(exibido):
        exibido = curto
    return texto, len(texto[: texto.rindex(exibido)].encode("utf-8"))


def postar(oferta: dict, link_afiliado: str) -> None:
    link_afiliado = seguranca.validar_url_https_publica(
        link_afiliado, "Link de afiliado"
    )
    sess = _sessao()
    jwt, did = sess["accessJwt"], sess["did"]
    texto, inicio_link = montar_texto(oferta, link_afiliado)

    record = {
        "$type": "app.bsky.feed.post", "langs": IDIOMAS,
        "text": texto + FIM_OFERTA,
        "createdAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "facets": [{
            "index": {"byteStart": inicio_link,
                      "byteEnd": len(texto.encode("utf-8"))},
            "features": [{"$type": "app.bsky.richtext.facet#link", "uri": link_afiliado}],
        }],
    }

    alt = str(oferta.get("productName") or "Oferta")
    arte = feed_card.com_grafico(oferta, NOME)
    imagem = _enviar_imagem(jwt, arte) if arte else None
    if imagem:
        alt += f". Gráfico do preço dia a dia: hoje, R$ {fmt._preco(oferta['price'])}, abaixo do normal."
    else:
        imagem = _upload_imagem(jwt, oferta.get("imageUrl"), oferta)
    if imagem:
        record["embed"] = {
            "$type": "app.bsky.embed.images",
            "images": [{"alt": alt, **imagem}],
        }

    pds = _pds()
    r = requests.post(
        f"{pds}/xrpc/com.atproto.repo.createRecord",
        headers={"Authorization": f"Bearer {jwt}"},
        json={"repo": did, "collection": "app.bsky.feed.post", "record": record},
        timeout=30,
        allow_redirects=False,
    )
    if not 200 <= r.status_code < 300:
        raise RuntimeError(seguranca.redigir_segredos(
            f"Bluesky recusou a postagem: {r.text}"
        ))


def postar_bom_dia(mensagem: str) -> None:
    """Publica a saudacao diaria sem link nem imagem."""
    sess = _sessao()
    record = {
        "$type": "app.bsky.feed.post", "langs": IDIOMAS,
        "text": mensagem,
        "createdAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }
    pds = _pds()
    resposta = requests.post(
        f"{pds}/xrpc/com.atproto.repo.createRecord",
        headers={"Authorization": f"Bearer {sess['accessJwt']}"},
        json={"repo": sess["did"], "collection": "app.bsky.feed.post", "record": record},
        timeout=30,
        allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(seguranca.redigir_segredos(
            f"Bluesky recusou o bom dia: {resposta.text}"
        ))


def postar_thread(posts, feitos, salvar) -> list:
    """Posts encadeados: [(texto, [(trecho exibido, link)], [(url da imagem, descrição)])].

    `feitos` traz os que já saíram numa tentativa anterior e `salvar` guarda
    cada um assim que sai: uma falha no meio continua de onde parou.
    """
    if any(len(texto) > 300 for texto, _, _ in posts):
        raise ValueError("Um post da thread passa de 300 caracteres no Bluesky")
    sess = _sessao()
    feitos = list(feitos)
    for texto, links, imagens in posts[len(feitos):]:
        record = {
            "$type": "app.bsky.feed.post", "langs": IDIOMAS, "text": texto,
            "createdAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        }
        facetas, busca = [], 0
        for exibido, link in links:
            inicio = texto.index(exibido, busca)
            busca = inicio + len(exibido)
            facetas.append({
                "index": {"byteStart": len(texto[:inicio].encode("utf-8")),
                          "byteEnd": len(texto[:busca].encode("utf-8"))},
                "features": [{"$type": "app.bsky.richtext.facet#link",
                              "uri": seguranca.validar_url_https_publica(link, "Link da thread")}],
            })
        if facetas:
            record["facets"] = facetas
        if feitos:
            record["reply"] = {"root": feitos[0], "parent": feitos[-1]}
        enviadas = [(alt, _upload_imagem(sess["accessJwt"], url, hosts=("canaltabarato.com.br",)))
                    for url, alt in imagens]
        enviadas = [{"alt": alt, **imagem} for alt, imagem in enviadas if imagem]
        if enviadas:
            record["embed"] = {"$type": "app.bsky.embed.images", "images": enviadas}
        resposta = requests.post(
            f"{_pds()}/xrpc/com.atproto.repo.createRecord",
            headers={"Authorization": f"Bearer {sess['accessJwt']}"},
            json={"repo": sess["did"], "collection": "app.bsky.feed.post", "record": record},
            timeout=30, allow_redirects=False,
        )
        if not 200 <= resposta.status_code < 300:
            raise RuntimeError(seguranca.redigir_segredos(f"Bluesky recusou a thread: {resposta.text}"))
        corpo = resposta.json()
        feitos.append({"uri": corpo["uri"], "cid": corpo["cid"]})
        salvar(feitos)
    return feitos


def postar_assinatura(texto_sem_link: str, link_afiliado: str, nome: str,
                      chamada: str = "Confira as condições:") -> None:
    """Divulga uma assinatura em texto curto, com o link clicável no fim."""
    link_afiliado = seguranca.validar_url_https_publica(
        link_afiliado, f"Link do {nome}"
    )
    texto = f"{texto_sem_link}\n\n{chamada} {link_afiliado}"
    if len(texto) > 300:
        raise ValueError(f"A mensagem do {nome} ultrapassa 300 caracteres")
    inicio = len(texto[:texto.rindex(link_afiliado)].encode("utf-8"))
    sess = _sessao()
    record = {
        "$type": "app.bsky.feed.post", "langs": IDIOMAS,
        "text": texto,
        "createdAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "facets": [{
            "index": {
                "byteStart": inicio,
                "byteEnd": inicio + len(link_afiliado.encode("utf-8")),
            },
            "features": [{
                "$type": "app.bsky.richtext.facet#link", "uri": link_afiliado,
            }],
        }],
    }
    resposta = requests.post(
        f"{_pds()}/xrpc/com.atproto.repo.createRecord",
        headers={"Authorization": f"Bearer {sess['accessJwt']}"},
        json={"repo": sess["did"], "collection": "app.bsky.feed.post", "record": record},
        timeout=30, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(seguranca.redigir_segredos(
            f"Bluesky recusou {nome}: {resposta.text}"
        ))


def postar_shopee_vip(link_afiliado: str, variante=0) -> None:
    """Divulga o Shopee VIP em texto curto, com o link clicável."""
    del variante  # Mantém a mesma interface usada pela campanha do Telegram.
    postar_assinatura(
        "👑 SHOPEE VIP\n\n"
        "🆓 Contas elegíveis: 1 mês grátis\n"
        "💳 Depois: R$ 9,90/mês; renovação automática\n\n"
        "✓ Frete grátis acima de R$ 10\n"
        "✓ Cupons mensais\n"
        "✓ Atendimento prioritário\n"
        "✓ 35% off Meu Pet Club", link_afiliado, "Shopee VIP")


def postar_amazon_prime(link_afiliado: str, variante=0) -> None:
    del variante
    postar_assinatura(
        "🎬 AMAZON PRIME\n\n"
        "🆓 Contas elegíveis: teste grátis\n\n"
        "✓ Frete grátis em produtos elegíveis\n"
        "✓ Prime Video e Amazon Music\n"
        "✓ Ofertas exclusivas para membros", link_afiliado, "Amazon Prime")


def postar_cartao_amazon(link_afiliado: str, variante=0) -> None:
    del variante
    postar_assinatura(
        "💳 CARTÃO AMAZON\n\n"
        f"🎟 35% off na 1ª compra com o cartão (até R$ 50): {config.CARTAO_AMAZON_CUPOM}\n\n"
        "✓ Prime em até 21x sem juros\n"
        "✓ Cartão Amazon em até 18x sem juros\n"
        "Sujeito a análise de crédito.", link_afiliado, "Cartão Amazon",
        chamada="Veja as regras:")


_TEXTOS_ALERTA_BOT = (
    "🔔 AVISE-ME QUANDO BAIXAR\n\n"
    "Mande o link de um produto do Mercado Livre para o nosso bot no Telegram e "
    "diga quanto quer pagar. Ele acompanha o preço e te avisa quando chegar lá. Grátis.",
    "🔔 Cansou de conferir o preço todo dia?\n\n"
    "Nosso bot no Telegram faz isso: cole o link do produto e ele avisa quando "
    "for o menor preço real, sem desconto falso. Grátis.",
)


def postar_alerta_bot(link: str, variante=0) -> None:
    postar_assinatura(_TEXTOS_ALERTA_BOT[int(variante) % len(_TEXTOS_ALERTA_BOT)],
                      link, "Bot de alertas", chamada="Crie o seu:")


# Um por dia da semana, para quem segue não ler o mesmo texto dois dias seguidos.
_CONVITES_ALERTAS = (
    "🔔 Está de olho em um produto?\n\n"
    "Mande o link para o nosso bot no Telegram e diga quanto quer pagar. Quando o "
    "preço chegar lá, ele avisa. Grátis.",
    "📉 Caiu de verdade ou subiu antes?\n\n"
    "Nosso bot no Telegram acompanha o preço do produto que você escolher e diz no "
    "aviso se ele subiu antes de cair. Grátis.",
    "🔎 Sem link? Mande só o nome.\n\n"
    "Escreva \"air fryer\" para o nosso bot no Telegram, escolha o produto e receba um "
    "aviso quando o preço baixar. Grátis.",
    "🛒 Mercado Livre, Shopee e AliExpress\n\n"
    "Um bot só no Telegram acompanha o preço nas três lojas e avisa quando baixar. "
    "Grátis e sem cadastro.",
    "👨‍👩‍👧 Lista de desejos da família\n\n"
    "Coloque o nosso bot no grupo do Telegram: cada um manda o que quer comprar e "
    "ele avisa quando o preço cair. Grátis.",
    "⏰ Não precisa olhar o preço todo dia\n\n"
    "Nosso bot no Telegram confere por você, várias vezes por dia, e só chama quando "
    "baixar. Grátis.",
    "🎯 Você escolhe quando ser avisado\n\n"
    "Menor preço, o valor que quer pagar ou uma queda em %. Nosso bot no Telegram "
    "cuida do resto. Grátis.",
)


def postar_convite_alertas(link: str, variante=0) -> None:
    postar_assinatura(_CONVITES_ALERTAS[int(variante) % len(_CONVITES_ALERTAS)],
                      link, "Convite do bot de alertas", chamada="Crie o seu alerta:")


def postar_claude_pro(link: str, variante=0) -> None:
    del variante
    postar_assinatura(
        "🤖 CLAUDE PRO GRÁTIS POR 1 SEMANA\n\n"
        "Temos 3 passes de convidado do Claude, a IA da Anthropic. "
        "Quem chegar primeiro leva.\n\n"
        "Depois o plano é pago, em dólar. Se você assinar, o canal ganha créditos.",
        link, "Claude Pro", chamada="Pegue o seu:")


_CONVITES_TELEGRAM = (
    "📣 Ofertas o dia todo no Telegram\n\n"
    "Shopee, Amazon e Mercado Livre com preço conferido, cupons e Black Friday, "
    "direto no seu celular.",
    "🔔 Não perca as próximas ofertas\n\n"
    "No nosso canal do Telegram chegam primeiro os cupons e as promoções que "
    "acabam rápido.",
    "🎟 Cupons em tempo real no Telegram\n\n"
    "Shopee, Amazon e Mercado Livre: os códigos saem no canal de cupons "
    "assim que aparecem. t.me/CanalTaBaratoCupons",
)


def postar_convite_telegram(link: str, variante=0) -> None:
    """Convida quem segue no Bluesky para o canal do Telegram."""
    postar_assinatura(_CONVITES_TELEGRAM[int(variante) % len(_CONVITES_TELEGRAM)],
                      link, "Convite do Telegram", chamada="Entre no canal:")



def postar_post_do_dia(texto_sem_link: str, link: str, oferta_id: str = "") -> None:
    """Melhor oferta do dia com o convite do canal (o link da oferta fica lá)."""
    postar_assinatura(texto_sem_link, link, "Post do dia",
                      chamada="📣 Link e mais ofertas no canal:")

def postar_cupom(cupom: dict, link_afiliado: str) -> None:
    """Publica alerta de cupom sem imagem, mantendo o link clicavel."""
    link_afiliado = seguranca.validar_url_https_publica(link_afiliado, "Link do cupom")
    corpo = fmt.texto_cupom(cupom, html_ok=False)
    espaco = 300 - len("\n🔗 ") - len(link_afiliado)
    if len(corpo) > espaco:
        corpo = corpo[:espaco].rsplit("\n", 1)[0]
    texto = corpo + "\n🔗 " + link_afiliado
    inicio = len(texto[:texto.rindex(link_afiliado)].encode("utf-8"))
    sess = _sessao()
    record = {
        "$type": "app.bsky.feed.post", "langs": IDIOMAS, "text": texto,
        "createdAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "facets": [{"index": {"byteStart": inicio,
                                "byteEnd": inicio + len(link_afiliado.encode("utf-8"))},
                    "features": [{"$type": "app.bsky.richtext.facet#link", "uri": link_afiliado}]}],
    }
    pds = _pds()
    resposta = requests.post(
        f"{pds}/xrpc/com.atproto.repo.createRecord",
        headers={"Authorization": f"Bearer {sess['accessJwt']}"},
        json={"repo": sess["did"], "collection": "app.bsky.feed.post", "record": record},
        timeout=30, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(seguranca.redigir_segredos(
            f"Bluesky recusou cupom: {resposta.text}"
        ))


def postar_resumo_cupons(cupons: list, link: str, chave_resumo: str = "") -> None:
    """Vários cupons num post só, com o logo da loja e o link da página de cupons."""
    del chave_resumo
    link = seguranca.validar_url_https_publica(link, "Página de cupons") + "?c=bsky"
    cabeca, linhas, rodape = fmt.texto_resumo_redes(cupons, link)
    while linhas and len("\n".join([cabeca, *linhas, rodape])) > 300:
        linhas.pop()
    if not linhas:
        raise RuntimeError("Nenhum cupom coube no post do Bluesky")
    texto = "\n".join([cabeca, *linhas, rodape])
    fim = len(texto.encode("utf-8"))
    sess = _sessao()
    record = {
        "$type": "app.bsky.feed.post", "langs": IDIOMAS, "text": texto,
        "createdAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "facets": [{"index": {"byteStart": fim - len(link.encode("utf-8")), "byteEnd": fim},
                    "features": [{"$type": "app.bsky.richtext.facet#link", "uri": link}]}],
    }
    url_imagem = fmt.imagem_resumo_cupons(cupons)
    imagem = (_upload_imagem(sess["accessJwt"], url_imagem, hosts=("canaltabarato.com.br",))
              if url_imagem else None)
    if imagem:
        record["embed"] = {"$type": "app.bsky.embed.images",
                           "images": [{"alt": "Cupons do momento", **imagem}]}
    resposta = requests.post(
        f"{_pds()}/xrpc/com.atproto.repo.createRecord",
        headers={"Authorization": f"Bearer {sess['accessJwt']}"},
        json={"repo": sess["did"], "collection": "app.bsky.feed.post", "record": record},
        timeout=30, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(seguranca.redigir_segredos(
            f"Bluesky recusou o resumo de cupons: {resposta.text}"))
