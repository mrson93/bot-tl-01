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
import seguranca
import texto_natural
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


def _preco(valor) -> str:
    try:
        n = float(valor)
    except (TypeError, ValueError):
        return str(valor)
    return f"{n:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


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
    """Baixa a imagem do produto e envia pro Bluesky. Retorna o 'blob' ou None."""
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
    pds = _pds()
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

    try:
        r = requests.post(
            f"{pds}/xrpc/com.atproto.repo.uploadBlob",
            data=bytes(dados),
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
    return blob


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


def montar_texto(oferta: dict, link_afiliado: str) -> tuple:
    """Monta o texto (<=300 chars) e devolve (texto, inicio_do_link_em_bytes)."""
    link_afiliado = seguranca.validar_url_https_publica(
        link_afiliado, "Link de afiliado"
    )
    link_exibido = _link_exibivel(link_afiliado)
    preco = oferta.get("price") or oferta.get("priceMin")
    import telegram_poster as fmt  # reaproveita a formatacao do texto

    desconto = fmt.desconto_exibido(oferta)
    # o "de" preferido e o que a loja informa, igual ao Telegram
    original = fmt.preco_de_exibido(oferta)
    linha_preco = ""
    sufixo_app = fmt.sufixo_preco(oferta)
    if original and preco:
        try:
            if float(original) > float(preco):
                linha_preco = (f"💰 De R$ {_preco(original)} por "
                               f"R$ {_preco(preco)}{sufixo_app}{fmt.sufixo_desconto(oferta)}")
            else:
                linha_preco = f"💰 R$ {_preco(preco)}{sufixo_app}" + (f" · {int(round(desconto))}% OFF" if desconto else "")
        except (ValueError, TypeError):
            linha_preco = f"💰 R$ {_preco(preco)}{sufixo_app}"
    elif preco:
        linha_preco = f"💰 R$ {_preco(preco)}{sufixo_app}" + (f" · {int(round(desconto))}% OFF" if desconto else "")

    humana = fmt.chamada_inicial(oferta)
    reputacao = []
    if oferta.get("ratingStar"):
        reputacao.append(f"⭐ {float(oferta['ratingStar']):.1f}")
    vendidos = texto_natural.item_vendas(oferta)
    if vendidos:
        reputacao.append(vendidos)
    loja = fmt.rotulo_loja(oferta, completo=False)
    if loja:
        reputacao.append(loja)
    cupom = str(oferta.get("cupom") or "").strip()
    condicao = str(oferta.get("cupomCondicao") or "").strip()[:80]
    rodape_prefixo = (f"🛒 {fmt.rotulo_publicidade(oferta)} · "
                      f"{fmt.chamada_compra(oferta)}:\n\n")
    if _eh_link_mercado_livre(link_afiliado):
        essenciais_com_link_completo = "\n\n".join(
            parte for parte in (linha_preco, rodape_prefixo + link_afiliado)
            if parte
        )
        if len(essenciais_com_link_completo) <= 300:
            link_exibido = link_afiliado
    rodape = rodape_prefixo + link_exibido

    def montar(titulo, chamada=humana, itens_reputacao=reputacao,
               detalhe_cupom=condicao, incluir_cupom=True):
        cabecalho = f"{chamada}\n\n{titulo}" if chamada else titulo
        cupom_linhas = []
        if cupom and incluir_cupom:
            cupom_linhas.append(f"🎟 Cupom: {cupom}")
            if detalhe_cupom:
                cupom_linhas.append(f"ℹ️ {detalhe_cupom}")
        blocos = [cabecalho, linha_preco, " · ".join(itens_reputacao),
                  "\n".join(cupom_linhas), rodape]
        return "\n\n".join(bloco for bloco in blocos if bloco)

    titulo = fmt.titulo_post(oferta) if config.TEXTO_NATURAL else fmt.limpar_titulo(
        oferta.get("productName", "Oferta"), config.TITULO_MAX_CARACTERES
    )
    # O histórico é um bônus: é o primeiro item a sair quando falta espaço.
    linha_preco_base = linha_preco
    historico = fmt.linha_historico(oferta)
    prazo = fmt.linha_prazo(oferta)
    # Sem o link do teste: o Bluesky só torna clicável o link da oferta.
    prime = "👑 Exclusivo para membros Prime" if oferta.get("exclusivoPrime") else ""
    extras = "\n".join(parte for parte in (prazo, prime, historico) if parte)
    if extras:
        linha_preco = f"{linha_preco}\n{extras}" if linha_preco else extras
    texto = montar(titulo)
    if len(texto) > 300 and link_exibido != _link_exibivel(link_afiliado):
        # O link do Mercado Livre por extenso ocupa até 200 dos 300 caracteres
        # e cortava o título ("Smart Tv Samsung 32''…"). Mostra só o domínio:
        # o clique continua abrindo o link inteiro, com o código de afiliado.
        link_exibido = _link_exibivel(link_afiliado)
        rodape = rodape_prefixo + link_exibido
        texto = montar(titulo)
    if len(texto) > 300 and extras:
        # O prazo é mais importante que o histórico: tenta manter só ele.
        linha_preco = f"{linha_preco_base}\n{prazo}" if prazo and linha_preco_base else linha_preco_base
        texto = montar(titulo)
    if len(texto) > 300 and extras:
        linha_preco = linha_preco_base
        texto = montar(titulo)
    if len(texto) > 300 and humana:
        humana = ""
        texto = montar(titulo, chamada="")
    if len(texto) > 300:
        excesso = len(texto) - 300
        titulo = fmt.limpar_titulo(titulo, max(50, len(titulo) - excesso - 1))
        texto = montar(titulo, chamada=humana)
    if len(texto) > 300 and loja:
        reputacao = [item for item in reputacao if not item.startswith(("🏬", "🏷"))]
        texto = montar(titulo, chamada=humana, itens_reputacao=reputacao)
    if len(texto) > 300:
        excesso = len(texto) - 300
        titulo = fmt.limpar_titulo(titulo, max(15, len(titulo) - excesso - 1))
        texto = montar(titulo, chamada=humana, itens_reputacao=reputacao)
    if len(texto) > 300 and reputacao:
        reputacao = []
        texto = montar(titulo, chamada=humana, itens_reputacao=[])
    if len(texto) > 300 and condicao:
        limite = max(0, len(condicao) - (len(texto) - 300) - 1)
        condicao = fmt.limpar_titulo(condicao, limite) if limite else ""
        texto = montar(titulo, chamada=humana, itens_reputacao=reputacao,
                       detalhe_cupom=condicao)
    if len(texto) > 300:
        excesso = len(texto) - 300
        titulo = fmt.limpar_titulo(titulo, max(5, len(titulo) - excesso - 1))
        texto = montar(titulo, chamada=humana, itens_reputacao=reputacao,
                       detalhe_cupom=condicao)
    if len(texto) > 300 and cupom:
        texto = montar(titulo, chamada=humana, itens_reputacao=reputacao,
                       incluir_cupom=False)
    if len(texto) > 300:
        excesso = len(texto) - 300
        titulo = fmt.limpar_titulo(titulo, max(1, len(titulo) - excesso - 1))
        texto = montar(titulo, chamada="", itens_reputacao=[],
                       incluir_cupom=False)
    if len(texto) > 300:
        # O link nunca é cortado. Mantemos preço, chamada de compra e o
        # máximo de título que ainda cabe no limite da rede.
        essenciais = "\n\n".join(parte for parte in (linha_preco, rodape) if parte)
        espaco = 300 - len(essenciais) - 2
        titulo = fmt.limpar_titulo(oferta.get("productName", "Oferta"), 0)
        titulo = titulo[:max(0, espaco)].rsplit(" ", 1)[0].rstrip(" ,;:-–—|/.")
        texto = "\n\n".join(parte for parte in (titulo, essenciais) if parte)
    if len(texto) > 300:
        raise RuntimeError("O link da oferta é longo demais para o Bluesky")
    inicio_link = len(texto[: texto.rindex(link_exibido)].encode("utf-8"))
    return texto, inicio_link


def postar(oferta: dict, link_afiliado: str) -> None:
    link_afiliado = seguranca.validar_url_https_publica(
        link_afiliado, "Link de afiliado"
    )
    sess = _sessao()
    jwt, did = sess["accessJwt"], sess["did"]
    texto, inicio_link = montar_texto(oferta, link_afiliado)

    record = {
        "$type": "app.bsky.feed.post", "langs": IDIOMAS,
        "text": texto,
        "createdAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "facets": [{
            "index": {"byteStart": inicio_link,
                      "byteEnd": len(texto.encode("utf-8"))},
            "features": [{"$type": "app.bsky.richtext.facet#link", "uri": link_afiliado}],
        }],
    }

    blob = _upload_imagem(jwt, oferta.get("imageUrl"), oferta)
    if blob:
        record["embed"] = {
            "$type": "app.bsky.embed.images",
            "images": [{"alt": oferta.get("productName", "Oferta"), "image": blob}],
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
    import telegram_poster as fmt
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
    import telegram_poster as fmt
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
    imagem = fmt.imagem_resumo_cupons(cupons)
    blob = _upload_imagem(sess["accessJwt"], imagem, hosts=("canaltabarato.com.br",)) if imagem else None
    if blob:
        record["embed"] = {"$type": "app.bsky.embed.images",
                           "images": [{"alt": "Cupons do momento", "image": blob}]}
    resposta = requests.post(
        f"{_pds()}/xrpc/com.atproto.repo.createRecord",
        headers={"Authorization": f"Bearer {sess['accessJwt']}"},
        json={"repo": sess["did"], "collection": "app.bsky.feed.post", "record": record},
        timeout=30, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(seguranca.redigir_segredos(
            f"Bluesky recusou o resumo de cupons: {resposta.text}"))
