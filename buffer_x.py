"""Publica ofertas no X pelo canal conectado ao Buffer."""
import os
import re

import buffer_facebook as buffer_api
import config
import feed_card
import seguranca
import texto_natural
import telegram_poster as fmt
import store
import turnos
import time


NOME = "X"
TRACKING_ID = "x"
_CHANNEL_ID = re.compile(r"^[0-9a-f]{24}$", re.IGNORECASE)
# Hashtags no fim de todo post do X (só no X), separadas por espaço. Vazio desliga.
HASHTAG = " ".join(os.getenv("X_HASHTAG", "#SDV #ofertas").split())
_SUFIXO = f"\n\n{HASHTAG}" if HASHTAG else ""
# O texto montado deixa espaço para a hashtag (ASCII: 1 caractere cada).
_LIMITE_TEXTO = 280 - len(_SUFIXO)
_URL = re.compile(r"https://[^\s]+", re.IGNORECASE)
_TCO_TAMANHO = 23


# Faixas que o X conta como 1 caractere; o resto (emojis, CJK) conta 2.
_PESO_SIMPLES = ((0x0000, 0x10FF), (0x2000, 0x200D), (0x2010, 0x201F), (0x2032, 0x2037))


def _peso(trecho: str) -> int:
    total = 0
    for letra in trecho:
        codigo = ord(letra)
        if codigo == 0xFE0F:  # seletor de emoji: faz parte do emoji anterior
            continue
        total += 1 if any(ini <= codigo <= fim for ini, fim in _PESO_SIMPLES) else 2
    return total


def _comprimento_x(texto: str) -> int:
    """Conta como o X: URLs viram t.co e emojis valem 2 caracteres."""
    total = 0
    inicio = 0
    for encontrado in _URL.finditer(texto):
        total += _peso(texto[inicio:encontrado.start()]) + _TCO_TAMANHO
        inicio = encontrado.end()
    return total + _peso(texto[inicio:])


def _canal() -> str:
    return os.getenv("BUFFER_X_CHANNEL_ID", "").strip()


def _chave() -> str:
    """Reaproveita a chave do Facebook quando ambos estão no mesmo Buffer."""
    return (os.getenv("BUFFER_X_API_KEY", "").strip()
            or os.getenv("BUFFER_API_KEY", "").strip())


def _com_hashtag(texto: str) -> str:
    if not _SUFIXO or texto.rstrip().endswith(HASHTAG):
        return texto
    return texto.rstrip() + _SUFIXO


def esta_configurada() -> bool:
    return bool(len(_chave()) >= 20 and _CHANNEL_ID.fullmatch(_canal()))


def pode_publicar() -> bool:
    turno, inicio, fim = turnos.janela()
    return (esta_configurada()
            and store.posts_canal_entre(NOME, inicio, fim) < turnos.COTAS[NOME][turno]
            and store.posts_canal_desde(NOME, time.time() - 86400) < 45
            and buffer_api.pode_chamar())


def _preco(valor) -> str:
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return str(valor)
    return f"{numero:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _cortar_palavras(texto: str, limite: int) -> str:
    """Encurta sem cortar palavra e sem acrescentar reticências."""
    texto = " ".join(str(texto).split())
    if len(texto) <= limite:
        return texto
    trecho = texto[:limite + 1]
    if " " in trecho:
        trecho = trecho.rsplit(" ", 1)[0]
    return trecho.rstrip(" ,;:-–—|/.")


def montar_texto(oferta: dict, link_afiliado: str) -> str:
    link = seguranca.validar_url_https_publica(link_afiliado, "Link de afiliado")
    preco = oferta.get("price") or oferta.get("priceMin")
    desconto = fmt.desconto_exibido(oferta)
    linha_preco = f"💰 R$ {_preco(preco)}" if preco else ""
    original = fmt.preco_de_exibido(oferta)
    try:
        if original and preco and float(original) > float(preco):
            linha_preco = f"💰 De R$ {_preco(original)} por R$ {_preco(preco)}{fmt.sufixo_desconto(oferta)}"
        elif desconto:
            linha_preco += f" · {int(round(desconto))}% OFF"
    except (TypeError, ValueError):
        linha_preco += f" · {int(round(desconto))}% OFF"

    cupom = str(oferta.get("cupom") or "").strip()
    linha_cupom = f"🎟 Cupom: {cupom}" if cupom else ""
    condicao = str(oferta.get("cupomCondicao") or "").strip()[:80]
    linha_condicao = f"ℹ️ {condicao}" if cupom and condicao else ""
    reputacao = []
    if oferta.get("ratingStar"):
        reputacao.append(f"⭐ {float(oferta['ratingStar']):.1f}")
    vendidos = texto_natural.item_vendas(oferta)
    if vendidos:
        reputacao.append(vendidos)
    if fmt.rotulo_loja(oferta, completo=False):
        reputacao.append(fmt.rotulo_loja(oferta, completo=False))
    rodape = (f"🛒 {fmt.rotulo_publicidade(oferta)} · "
              f"{fmt.chamada_compra(oferta)}:\n\n{link}")
    selo = fmt.chamada_inicial(oferta)
    prime = fmt.linha_prime(oferta)
    titulo = fmt.limpar_titulo(oferta.get("productName") or "Oferta", 0)
    titulo = re.sub(r"(?:\.{3,}|…)+$", "", titulo).rstrip() or "Oferta"
    if config.TEXTO_NATURAL:
        titulo = fmt.titulo_post(oferta)

    def montar(titulo_atual):
        return "\n\n".join(parte for parte in (
            selo, titulo_atual, "\n".join(p for p in (linha_preco, prime) if p), " · ".join(reputacao),
            "\n".join(parte for parte in (linha_cupom, linha_condicao) if parte),
            rodape,
        ) if parte)

    texto = montar(titulo)
    for reduzir in ("vendedor", "vendas", "avaliacao", "condicao", "cupom", "prime"):
        if _comprimento_x(texto) <= _LIMITE_TEXTO:
            break
        if reduzir == "vendedor":
            reputacao = [item for item in reputacao if not item.startswith(("🏬", "🏷"))]
        elif reduzir == "vendas":
            reputacao = [item for item in reputacao if not item.startswith("🛍️")]
        elif reduzir == "avaliacao":
            reputacao = [item for item in reputacao if not item.startswith("⭐")]
        elif reduzir == "condicao":
            linha_condicao = ""
        elif reduzir == "cupom":
            linha_cupom = ""
        elif prime:
            prime = "👑 Exclusivo para membros Prime"
        texto = montar(titulo)
    if _comprimento_x(texto) > _LIMITE_TEXTO:
        fixos = montar("")
        titulo = _cortar_palavras(
            titulo, max(1, _LIMITE_TEXTO - _comprimento_x(fixos) - 2),
        ) or "Oferta"
        texto = montar(titulo)
    if _comprimento_x(texto) > _LIMITE_TEXTO:
        raise RuntimeError("Não foi possível ajustar o texto do X ao limite")
    return texto


def postar(oferta: dict, link_afiliado: str) -> None:
    if not esta_configurada():
        raise RuntimeError("Buffer não configurado para o X")
    texto = montar_texto(oferta, link_afiliado)
    try:
        card = feed_card.gerar(oferta)
    except (OSError, RuntimeError, ValueError) as erro:
        print("   ⚠️  X sem card personalizado: "
              f"{seguranca.redigir_segredos(erro)}")
        card = None
    chave = _chave()
    def criar():
        try:
            return buffer_api.publicar_no_canal(
                _com_hashtag(texto), card, oferta.get("imageUrl"), _canal(), api_key=chave,
            )
        except buffer_api.FalhaHospedagemCard as erro:
            print("   ⚠️  X via Buffer sem card personalizado: "
                  f"{seguranca.redigir_segredos(erro)}")
            return buffer_api.publicar_no_canal(
                _com_hashtag(texto), None, oferta.get("imageUrl"), _canal(), api_key=chave,
            )
    buffer_api.publicar_confirmado(
        str(oferta.get("oferta_id") or ""), NOME, criar, api_key=chave,
    )


def postar_cupom(cupom: dict, link_afiliado: str) -> None:
    """Cupom em texto (sem card) na mesma conta das ofertas."""
    if not esta_configurada():
        raise RuntimeError("Buffer não configurado para o X")
    corpo = fmt.texto_cupom(cupom, html_ok=False)
    # O X conta cada link como 23 caracteres.
    while _comprimento_x(corpo + "\n🔗 " + link_afiliado) > _LIMITE_TEXTO and "\n" in corpo:
        corpo = corpo.rsplit("\n", 1)[0]
    texto = corpo + "\n🔗 " + link_afiliado
    chave = _chave()
    buffer_api.publicar_confirmado(
        str(cupom.get("id") or ""), NOME,
        lambda: buffer_api.publicar_no_canal(_com_hashtag(texto), None, fmt.imagem_cupom(cupom.get("fonte")), _canal(), api_key=chave),
        api_key=chave,
    )


def postar_resumo_cupons(cupons: list, link: str, chave_resumo: str) -> None:
    """Vários cupons num post só (cabe nos 280 caracteres; o link vai sempre)."""
    if not esta_configurada():
        raise RuntimeError("Buffer não configurado para o X")
    cabeca, linhas, rodape = fmt.texto_resumo_redes(cupons, link)
    while linhas and _comprimento_x("\n".join([cabeca, *linhas, rodape])) > _LIMITE_TEXTO:
        linhas.pop()
    if not linhas:
        raise RuntimeError("Nenhum cupom coube no post do X")
    texto = "\n".join([cabeca, *linhas, rodape])
    chave = _chave()
    buffer_api.publicar_confirmado(
        f"resumo_cupons_{chave_resumo}", NOME,
        lambda: buffer_api.publicar_no_canal(_com_hashtag(texto), None, fmt.imagem_resumo_cupons(cupons), _canal(), api_key=chave),
        api_key=chave,
    )


def postar_convite_telegram(link: str, variante=0) -> None:
    """Convite para o canal do Telegram (mesmos textos do Bluesky), em texto."""
    import bluesky
    if not esta_configurada():
        raise RuntimeError("Buffer não configurado para o X")
    textos = bluesky._CONVITES_TELEGRAM
    texto = f"{textos[int(variante) % len(textos)]}\n\nEntre no canal: {link}"
    if _comprimento_x(texto) > _LIMITE_TEXTO:
        raise ValueError("Convite do Telegram passa de 280 caracteres no X")
    chave = _chave()
    buffer_api.publicar_confirmado(
        f"convite_telegram_{variante}", NOME,
        lambda: buffer_api.publicar_no_canal(_com_hashtag(texto), None, None, _canal(), api_key=chave),
        api_key=chave,
    )


CHAMADA_POST_DO_DIA = "📣 Link e mais ofertas no canal:"


def postar_post_do_dia(texto_sem_link: str, link: str, oferta_id: str) -> None:
    """Melhor oferta do dia, em texto, com o convite do canal no lugar do link."""
    if not esta_configurada():
        raise RuntimeError("Buffer não configurado para o X")
    texto = f"{texto_sem_link}\n\n{CHAMADA_POST_DO_DIA} {link}"
    if _comprimento_x(texto) > _LIMITE_TEXTO:
        raise ValueError("Post do dia passa de 280 caracteres no X")
    chave = _chave()
    buffer_api.publicar_confirmado(
        f"post_do_dia_{oferta_id}", NOME,
        lambda: buffer_api.publicar_no_canal(_com_hashtag(texto), None, None, _canal(), api_key=chave),
        api_key=chave,
    )
