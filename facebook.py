"""Publica ofertas em uma Pagina do Facebook usando a Graph API."""
import json
import re
import time
from datetime import datetime

import requests

import buffer_facebook
import config
import feed_card
import seguranca
import texto_natural
import store
import turnos
import telegram_poster as fmt


NOME = "Facebook"
TRACKING_ID = config.FACEBOOK_TRACKING_ID
_VERSAO = re.compile(r"^v\d{1,3}\.\d{1,2}$")


class RespostaFacebookError(RuntimeError):
    """A Meta respondeu de forma definitiva e permite fallback seguro."""


def esta_configurada() -> bool:
    direta = bool(config.FACEBOOK_PAGE_ID and config.FACEBOOK_PAGE_ACCESS_TOKEN)
    return bool(config.FACEBOOK_ATIVO and (buffer_facebook.esta_configurado() or direta))


def _direto() -> bool:
    """Posts do feed direto pela Graph API (como os Reels e o carrossel).

    Desde 14/12/2026 o Buffer fica só para o X: a cota grátis dele (2000
    chamadas em 30 dias) era dividida com o Facebook e acabava à noite.
    FACEBOOK_VIA_BUFFER=true volta ao caminho antigo.
    """
    return bool(config.FACEBOOK_PAGE_ID and config.FACEBOOK_PAGE_ACCESS_TOKEN
                and not config.FACEBOOK_VIA_BUFFER)


def _com_recurso_ao_buffer(direto, pelo_buffer):
    """Tenta a Graph API; se a Meta recusar de vez (nada publicado), usa o Buffer."""
    if _direto():
        try:
            direto()
            return
        except RespostaFacebookError as erro:
            if not buffer_facebook.esta_configurado():
                raise
            print("   ⚠️  Facebook direto recusou; vai pelo Buffer: "
                  f"{seguranca.redigir_segredos(erro)}")
    if buffer_facebook.esta_configurado():
        pelo_buffer()
        return
    direto()


def _limite_agora(limite, agora=None):
    """Antes das 18h só parte do limite diário: o resto espera o pico da noite."""
    if not limite:
        return 0
    hora = (agora or datetime.now(turnos._FUSO)).astimezone(turnos._FUSO).hour
    if 1 <= hora < 18:
        return int(limite * config.FACEBOOK_FRACAO_ATE_18H)
    return limite


def pode_publicar(agora=None) -> bool:
    limite = config.FACEBOOK_MAX_POSTS_DIA
    turno, inicio, fim = turnos.janela(agora)
    # Direto na Graph API e com FACEBOOK_MAX_POSTS_DIA=0, acompanha todas as
    # ofertas; a cota por turno existia para caber no Buffer.
    sem_teto = limite == 0 and _direto()
    return (esta_configurada()
            and (limite == 0 or store.posts_canal_hoje(NOME) < _limite_agora(limite, agora))
            and (sem_teto or store.posts_canal_entre(NOME, inicio, fim)
                 < turnos.COTAS[NOME][turno])
            and (_direto() or not buffer_facebook.esta_configurado()
                 or (store.posts_canal_desde(NOME, time.time() - 86400) < 30
                     and buffer_facebook.pode_chamar())))


def _endpoint(recurso: str) -> str:
    versao = str(config.FACEBOOK_GRAPH_API_VERSION or "")
    pagina = str(config.FACEBOOK_PAGE_ID or "")
    if not _VERSAO.fullmatch(versao):
        raise ValueError("Versao da Graph API do Facebook invalida")
    if not pagina.isdigit():
        raise ValueError("ID da pagina do Facebook invalido")
    return f"https://graph.facebook.com/{versao}/{pagina}/{recurso}"


def _preco(valor) -> str:
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return str(valor)
    return f"{numero:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def montar_texto(oferta: dict, link_afiliado: str) -> str:
    link_afiliado = seguranca.validar_url_https_publica(
        link_afiliado, "Link de afiliado"
    )
    # O Facebook comporta a legenda completa; limitar aqui criava reticências
    # desnecessárias mesmo quando o card ainda tinha espaço para o título.
    titulo = fmt.titulo_post(oferta)
    preco = oferta.get("price") or oferta.get("priceMin")
    desconto = fmt.desconto_exibido(oferta)
    original = fmt.preco_de_exibido(oferta)
    humana = fmt.chamada_inicial(oferta)
    linhas = []
    if humana:
        linhas.extend((humana, ""))
    linhas.append(titulo)
    linhas.append("")
    try:
        if original and preco and float(original) > float(preco):
            linhas.append(f"💰 De R$ {_preco(original)} por R$ {_preco(preco)}{fmt.sufixo_desconto(oferta)}")
        elif preco:
            sufixo = f" · {int(round(desconto))}% OFF" if desconto else ""
            linhas.append(f"💰 R$ {_preco(preco)}{sufixo}")
    except (TypeError, ValueError):
        if preco:
            linhas.append(f"💰 R$ {_preco(preco)}")
    historico = fmt.linha_historico(oferta)
    if historico:
        linhas.append(historico)
    prazo = fmt.linha_prazo(oferta)
    if prazo:
        linhas.append(prazo)
    parcelas = fmt.linha_parcelas(oferta)
    if parcelas:
        linhas.append(parcelas)
    unidade = fmt.linha_preco_unidade(oferta)
    if unidade:
        linhas.append(unidade)
    passos = fmt.passos_para_o_valor(oferta)
    if passos:
        linhas.extend(("", "PRA CHEGAR NO VALOR:"))
        linhas.extend(f"{i}. {passo}" for i, passo in enumerate(passos, 1))
    prime = fmt.linha_prime(oferta)
    if prime and not passos:
        linhas.append(prime)

    reputacao = []
    if oferta.get("ratingStar"):
        reputacao.append(f"⭐ {float(oferta['ratingStar']):.1f}")
    vendidos = texto_natural.item_vendas(oferta)
    if vendidos:
        reputacao.append(vendidos)
    loja = str(oferta.get("shopName") or "").strip()
    oficial = fmt.linha_loja_oficial(oferta)
    rotulo = fmt.rotulo_loja(oferta)
    if loja and rotulo:
        reputacao.append(rotulo)
    if reputacao:
        linhas.extend(("", " · ".join(reputacao)))
    if oficial:
        linhas.append(oficial)

    cupom = str(oferta.get("cupom") or "").strip()
    if cupom and not passos:
        linhas.extend(("", f"🎟 Cupom: {cupom}"))
        condicao = str(oferta.get("cupomCondicao") or "").strip()
        if condicao:
            linhas.append("ℹ️ " + condicao[:180])
    linhas.extend(("", f"🛒 {fmt.rotulo_publicidade(oferta)} · "
                   f"{fmt.chamada_compra(oferta)}: {link_afiliado}"))
    tag = fmt.hashtags_post(oferta)
    if tag:
        linhas.append(tag)
    return "\n".join(linhas)


def _publicar(recurso: str, dados: dict, arquivo=None) -> dict:
    url = _endpoint(recurso)
    headers = {"Authorization": f"Bearer {config.FACEBOOK_PAGE_ACCESS_TOKEN}"}
    ultimo = None
    for tentativa in range(config.HTTP_MAX_TENTATIVAS):
        try:
            argumentos = {"headers": headers, "data": dados, "timeout": 30,
                          "allow_redirects": False}
            if arquivo is not None:
                argumentos["files"] = {
                    "source": ("oferta-feed.jpg", arquivo, "image/jpeg")
                }
            resposta = requests.post(url, **argumentos)
        except requests.RequestException as erro:
            ultimo = erro
            if tentativa + 1 < config.HTTP_MAX_TENTATIVAS:
                time.sleep(tentativa + 1)
                continue
            raise RuntimeError(seguranca.redigir_segredos(
                f"Facebook indisponivel sem confirmacao da publicacao: {ultimo}"
            )) from None
        try:
            corpo = resposta.json() or {}
        except ValueError:
            corpo = {}
        if 200 <= resposta.status_code < 300:
            if corpo.get("id") or corpo.get("post_id"):
                return corpo
            raise RuntimeError("Facebook respondeu sem confirmar o identificador da publicacao")
        detalhe = corpo.get("error", {}).get("message") or resposta.text[:300]
        erro = RespostaFacebookError(seguranca.redigir_segredos(
            f"Facebook recusou a publicacao ({resposta.status_code}): {detalhe}"
        ))
        if resposta.status_code == 429 or resposta.status_code >= 500:
            ultimo = erro
            if tentativa + 1 < config.HTTP_MAX_TENTATIVAS:
                time.sleep(tentativa + 1)
                continue
            raise RuntimeError(seguranca.redigir_segredos(str(ultimo)))
        raise erro
    raise RuntimeError(seguranca.redigir_segredos(str(ultimo)))


def postar(oferta: dict, link_afiliado: str) -> None:
    link_afiliado = seguranca.validar_url_https_publica(
        link_afiliado, "Link de afiliado"
    )
    texto = montar_texto(oferta, link_afiliado)
    try:
        card = feed_card.gerar(oferta)
    except (OSError, RuntimeError, ValueError) as erro:
        print("   ⚠️  Facebook sem card personalizado: "
              f"{seguranca.redigir_segredos(erro)}")
        card = None
    def pelo_buffer():
        def criar():
            try:
                return buffer_facebook.publicar(texto, card, oferta.get("imageUrl"))
            except buffer_facebook.FalhaHospedagemCard as erro:
                # Falha antes do envio: podemos tentar com a imagem original.
                print("   ⚠️  Facebook via Buffer sem card personalizado: "
                      f"{seguranca.redigir_segredos(erro)}")
                return buffer_facebook.publicar(texto, None, oferta.get("imageUrl"))
        buffer_facebook.publicar_confirmado(
            str(oferta.get("oferta_id") or ""), NOME, criar,
        )

    def direto():
        if card:
            try:
                foto = _publicar("photos", {"published": "false"}, arquivo=card)
                foto_id = str(foto.get("id") or "")
                if not foto_id:
                    raise RuntimeError("Facebook respondeu sem confirmar o identificador da foto")
                _publicar("feed", {
                    "message": texto,
                    "published": "true",
                    "attached_media[0]": json.dumps({"media_fbid": foto_id}),
                })
                return
            except RespostaFacebookError:
                pass

        imagem = oferta.get("imageUrl")
        if imagem:
            try:
                imagem = seguranca.validar_url_https_publica(imagem, "URL da imagem")
            except ValueError:
                imagem = None
        if imagem:
            try:
                # Primeiro cria apenas o ativo de imagem, sem publica-lo como uma
                # entrada independente da secao Fotos. Depois anexa esse ativo a
                # um post criado explicitamente no feed da Pagina.
                foto = _publicar("photos", {"url": imagem, "published": "false"})
                foto_id = str(foto.get("id") or "")
                if not foto_id:
                    raise RuntimeError("Facebook respondeu sem confirmar o identificador da foto")
                _publicar("feed", {
                    "message": texto,
                    "published": "true",
                    "attached_media[0]": json.dumps({"media_fbid": foto_id}),
                })
                return
            except RespostaFacebookError:
                # Uma recusa definitiva ao upload permite criar o post de link sem
                # risco de duplicar uma publicacao visivel.
                pass
        _publicar("feed", {"message": texto, "link": link_afiliado})

    _com_recurso_ao_buffer(direto, pelo_buffer)


def postar_cupom(cupom: dict, link_afiliado: str) -> None:
    """Cupom em texto na mesma página das ofertas."""
    import telegram_poster as fmt
    link_afiliado = seguranca.validar_url_https_publica(link_afiliado, "Link do cupom")
    texto = fmt.texto_cupom(cupom, html_ok=False) + "\n\n🔗 " + link_afiliado
    _com_recurso_ao_buffer(
        lambda: _publicar("feed", {"message": texto, "link": link_afiliado, "published": "true"}),
        lambda: buffer_facebook.publicar_confirmado(
            str(cupom.get("id") or ""), NOME,
            lambda: buffer_facebook.publicar(texto, None, fmt.imagem_cupom(cupom.get("fonte")))))


def postar_resumo_cupons(cupons: list, link: str, chave_resumo: str) -> None:
    """Vários cupons num post só na página das ofertas."""
    import telegram_poster as fmt
    link = seguranca.validar_url_https_publica(link, "Página de cupons")
    cabeca, linhas, rodape = fmt.texto_resumo_redes(cupons, link)
    texto = "\n".join([cabeca, "", *linhas, "", rodape])
    _com_recurso_ao_buffer(
        lambda: _publicar("feed", {"message": texto, "link": link, "published": "true"}),
        lambda: buffer_facebook.publicar_confirmado(
            f"resumo_cupons_{chave_resumo}", NOME,
            lambda: buffer_facebook.publicar(texto, None, fmt.imagem_resumo_cupons(cupons))))
