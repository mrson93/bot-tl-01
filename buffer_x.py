"""Publica ofertas no X pelo canal conectado ao Buffer."""
import os
import re

import buffer_facebook as buffer_api
import config
import feed_card
import seguranca
import texto_curto
import telegram_poster as fmt
import store
import turnos
import time
from datetime import datetime


NOME = "X"
TRACKING_ID = "x"
DUAS_TENTATIVAS = True   # cupom recusado duas vezes não volta (ver main.publicar_cupons)
_CHANNEL_ID = re.compile(r"^[0-9a-f]{24}$", re.IGNORECASE)
# Hashtags no fim de todo post do X (só no X), separadas por espaço. Vazio desliga.
HASHTAG = " ".join(os.getenv("X_HASHTAG", "#ofertas").split())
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


def _da_oferta(texto: str) -> str:
    """Oferta: hashtags e, por último, o "#ad"."""
    return f"{texto.rstrip()}\n\n{fmt.com_ad(HASHTAG)}"


def _estreou(agora=None) -> bool:
    """Perfil novo com dia (e hora) marcado para começar: antes, nada sai no X."""
    if not config.X_ESTREIA_EM:
        return True
    try:
        inicio = datetime.fromisoformat(config.X_ESTREIA_EM).replace(tzinfo=turnos._FUSO)
    except ValueError:
        return False   # data mal escrita: melhor parado do que no dia errado
    return (agora or datetime.now(turnos._FUSO)) >= inicio


def esta_configurada() -> bool:
    return bool(len(_chave()) >= 20 and _CHANNEL_ID.fullmatch(_canal()) and _estreou())


def aceita_campanhas() -> bool:
    """Posts que não são oferta nem cupom (Raio-X, convites...) só com o dono ligando."""
    return esta_configurada() and not config.X_SO_OFERTAS_E_CUPONS


def vagas_reservadas() -> int:
    """No dia da thread, o dono posta à mão e os posts dele contam no limite do X."""
    import thread_semanal  # aqui dentro: ela também usa este módulo
    return thread_semanal.vagas_no_x(datetime.now(turnos._FUSO))


def _cabe_em_24h(folga=0) -> bool:
    """O X aceita 50 posts em 24 h: ofertas e cupons dividem as mesmas 45 vagas."""
    desde = time.time() - 86400
    return (store.posts_canal_desde(NOME, desde) + store.cupons_avulsos(NOME, desde)
            < 45 - vagas_reservadas() - folga)


def pode_publicar() -> bool:
    turno, inicio, fim = turnos.janela()
    return (esta_configurada()
            and (store.posts_canal_entre(NOME, inicio, fim) + store.cupons_avulsos(NOME, inicio, fim)
                 < turnos.COTAS[NOME][turno])
            and _cabe_em_24h()
            and buffer_api.pode_chamar())


# Vagas de cada turno que os cupons costumam usar (cupom_fila: 6 por dia).
CUPONS_POR_TURNO = 2


def sobra(reserva) -> bool:
    """Cabe uma oferta fora da lista do dia sem tirar a vaga da lista nem dos cupons?"""
    turno, inicio, fim = turnos.janela()
    livres = (turnos.COTAS[NOME][turno] - store.posts_canal_entre(NOME, inicio, fim)
              - max(CUPONS_POR_TURNO, store.cupons_avulsos(NOME, inicio, fim)))
    return livres > reserva and _cabe_em_24h(folga=1)


def cabe_cupom() -> bool:
    """Cupom não espera a vez do turno (acaba rápido); só respeita o limite do X e do Buffer."""
    return esta_configurada() and _cabe_em_24h() and buffer_api.pode_chamar()


def conferir_entregas() -> list:
    """Confere de uma vez os últimos posts do X (ver buffer_facebook)."""
    return buffer_api.conferir_entregas(_chave()) if esta_configurada() else []


def montar_texto(oferta: dict, link_afiliado: str) -> str:
    """Direto ao ponto: a frase de abertura sai primeiro; o cupom nunca sai."""
    link = seguranca.validar_url_https_publica(link_afiliado, "Link de afiliado")
    return texto_curto.montar(oferta, link, 280 - len(_da_oferta("")), _comprimento_x, texto_curto.ORDEM_X,
                              cupom_com_preco=True, prime_com_link=True)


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
                _da_oferta(texto), card, oferta.get("imageUrl"), _canal(), api_key=chave,
            )
        except buffer_api.FalhaHospedagemCard as erro:
            print("   ⚠️  X via Buffer sem card personalizado: "
                  f"{seguranca.redigir_segredos(erro)}")
            return buffer_api.publicar_no_canal(
                _da_oferta(texto), None, oferta.get("imageUrl"), _canal(), api_key=chave,
            )
    buffer_api.publicar_confirmado(
        str(oferta.get("oferta_id") or ""), NOME, criar, api_key=chave,
    )


def montar_cupom(cupom: dict, link_afiliado: str) -> str:
    """Um cupom num post. Se faltar espaço, saem os detalhes; o código e o link, nunca."""
    link = seguranca.validar_url_https_publica(link_afiliado, "Link do cupom")
    codigo = str(cupom.get("codigo") or "").strip()
    titulo = " ".join(str(cupom.get("titulo") or "").split())[:80]
    principal = [f"🔑 Código: {codigo}"] if codigo else []
    if titulo and titulo != codigo:
        principal.append(f"🏷 {titulo}")
    detalhes = fmt.linhas_do_cupom(cupom)
    chamada = "👉 Copie o código e compre por aqui:" if codigo else "👉 Não tem código, é só ativar aqui:"

    def juntar():
        blocos = [f"🎟 CUPOM · {str(cupom.get('fonte') or 'loja').upper()}", "\n".join(principal + detalhes),
                  "⏳ Pode acabar a qualquer momento.", f"{chamada}\n{link}"]
        return _da_oferta("\n\n".join(b for b in blocos if b))

    while detalhes and _comprimento_x(juntar()) > 280:
        detalhes.pop()
    return juntar()


def postar_cupom(cupom: dict, link_afiliado: str) -> None:
    """Cupom com a imagem da loja, na mesma conta das ofertas."""
    if not esta_configurada():
        raise RuntimeError("Buffer não configurado para o X")
    texto = montar_cupom(cupom, link_afiliado)
    chave = _chave()
    buffer_api.publicar_confirmado(
        str(cupom.get("id") or ""), NOME,
        lambda: buffer_api.publicar_no_canal(texto, None, fmt.imagem_cupom(cupom.get("fonte")), _canal(), api_key=chave),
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
