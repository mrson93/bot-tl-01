"""Publica no Facebook pelo Buffer usando a API GraphQL oficial."""
from io import BytesIO
import json
import os
import re
import time
from datetime import datetime
from zoneinfo import ZoneInfo
from typing import Optional

from PIL import Image
import requests

import config
import seguranca
import site_publisher
import store


API_URL = "https://api.buffer.com"
_CHANNEL_ID = re.compile(r"^[0-9a-f]{24}$", re.IGNORECASE)
_MAX_IMAGEM_HOSPEDADA = 850_000
# O plano grátis do Buffer aceita 1.000 chamadas em 30 dias por canal conectado
# (Facebook e X: 2.000), somando tudo. Fora do X, cada post confere o estado uma
# vez só, depois de uma espera, e "sending" já conta como entregue: insistir
# esgotava a cota e o Buffer passava a recusar tudo com 429.
_ESPERA_ANTES_DE_CONFERIR = 6
_ESTADO_CHAMADAS = "buffer_chamadas_24h"
_ESTADO_PAUSA = "buffer_pausado_ate"
# X (26/12/2026): conferir cada post sozinho gastava metade da cota. Os posts
# ficam anotados aqui e uma chamada só confere todos (o Buffer conta por pedido).
_ESTADO_A_CONFERIR = "buffer_a_conferir"
CANAIS_EM_GRUPO = ("X",)
CONFERIR_COM = 4               # posts esperando a conferência…
CONFERIR_APOS = 2 * 3600       # …ou o mais antigo esperando este tempo
_CONFERIR_MAXIMO = 25          # o Buffer aceita até 30 consultas num pedido
_REENVIAR_ATE = 3 * 3600       # oferta mais velha que isso não volta ao X
_ESQUECER_APOS = 24 * 3600
_POST_ID = re.compile(r"^[A-Za-z0-9_-]{6,64}$")
# O Buffer devolve em cada resposta quantas chamadas restam (RateLimit-*).
# Guardamos a leitura da janela de 30 dias para repartir o que sobra pelos
# dias até ela renovar: estourar essa janela parava Facebook e X por dias.
_ESTADO_LIMITE = "buffer_limite_30d"
_LIMITE_MENSAL_MINIMO = 1000  # abaixo disso o cabeçalho é de outra janela
_LIMITE_AVISADO = False
_PAUSA_PADRAO = {"15m": 15 * 60, "24h": 24 * 3600, "30d": 24 * 3600}

_CREATE_POST = """
mutation CreateFacebookPost($input: CreatePostInput!) {
  createPost(input: $input) {
    ... on PostActionSuccess { post { id status } }
    ... on MutationError { message }
  }
}
""".strip()

_GET_POST = """
query BufferPost($input: PostInput!) {
  post(input: $input) { id status }
}
""".strip()

_EDIT_POST = """
mutation RetryBufferPost($input: EditPostInput!) {
  editPost(input: $input) {
    ... on PostActionSuccess { post { id status } }
    ... on MutationError { message }
  }
}
""".strip()


_FUSO = ZoneInfo("America/Sao_Paulo")


class BufferSemCota(RuntimeError):
    """A cota de chamadas do Buffer acabou; tentar agora só piora o bloqueio."""


def _chamadas_recentes(agora=None):
    agora = agora or time.time()
    try:
        chamadas = [float(t) for t in str(store._estado(_ESTADO_CHAMADAS) or "").split(",") if t]
    except ValueError:
        chamadas = []
    return [t for t in chamadas if agora - t < 86400]


def pausado_ate(agora=None):
    """Momento até quando o Buffer recusa chamadas, ou 0 se está livre."""
    try:
        ate = float(store._estado(_ESTADO_PAUSA) or 0)
    except ValueError:
        ate = 0
    return ate if ate > (agora or time.time()) else 0


def _numero(valor):
    try:
        return float(str(valor).split(",")[0].split(";")[0].strip())
    except (TypeError, ValueError):
        return None


def _registrar_limite(cabecalhos, agora):
    """Guarda o saldo da janela de 30 dias que o Buffer informa."""
    try:
        limite = _numero(cabecalhos.get("RateLimit-Limit") or cabecalhos.get("X-RateLimit-Limit"))
        restante = _numero(cabecalhos.get("RateLimit-Remaining")
                           or cabecalhos.get("X-RateLimit-Remaining"))
        reset = _numero(cabecalhos.get("RateLimit-Reset") or cabecalhos.get("X-RateLimit-Reset"))
    except AttributeError:
        return
    if limite is None or restante is None or limite < _LIMITE_MENSAL_MINIMO:
        return
    # Reset pode vir em segundos até renovar ou como horário Unix.
    reset_em = (reset if reset and reset > 1_000_000_000 else agora + (reset or 30 * 86400))
    store._definir_estado(_ESTADO_LIMITE, f"{restante:.0f},{reset_em:.0f},{agora:.0f}")
    global _LIMITE_AVISADO
    if not _LIMITE_AVISADO:
        _LIMITE_AVISADO = True
        print(f"   📊 Buffer: {restante:.0f} de {limite:.0f} chamadas restantes, renova em "
              f"{max(0, reset_em - agora) / 86400:.1f} dia(s); teto de 24 h agora: "
              f"{limite_diario(agora)}.")


def limite_diario(agora=None) -> int:
    """Chamadas permitidas em 24 h: o teto fixo ou o saldo do mês por dia restante."""
    agora = agora or time.time()
    teto = config.BUFFER_MAX_CHAMADAS_DIA
    try:
        restante, reset_em, lido_em = (float(x) for x in
                                       str(store._estado(_ESTADO_LIMITE) or "").split(","))
    except ValueError:
        return teto
    if reset_em <= agora:
        return teto
    # O saldo lido já desconta as chamadas feitas antes da leitura; somamos as
    # das últimas 24 h feitas até ali para comparar com o total do dia.
    antes = len([t for t in _chamadas_recentes(agora) if t <= lido_em])
    dias = max(1.0, (reset_em - agora) / 86400)
    return max(0, min(teto, int((restante + antes) / dias)))


# A noite (18h–1h) é o horário de mais cliques: manhã e tarde gastam no
# máximo esta fração do teto do dia. Antes (08/12/2026) a cota de 24 h
# corridas acabava no fim da tarde e o X ficava sem postar à noite.
# 14/12/2026: pico 18h-22h (cliques 4-10x maiores) -> 55% fica para a noite.
FRACAO_ATE_18H = 0.45


def _inicio_do_dia(agora):
    """01h de hoje em Brasília, quando a manhã começa (turnos.janela)."""
    local = datetime.fromtimestamp(agora, _FUSO)
    return local.replace(hour=1, minute=0, second=0, microsecond=0).timestamp(), local.hour


def _registrar_sem_cota(agora):
    chave = f"buffer_sem_cota:{datetime.fromtimestamp(agora, _FUSO).date().isoformat()}"
    if not store._estado(chave):
        store._definir_estado(chave, f"{agora:.0f}")


def pode_chamar(quantidade=3, agora=None) -> bool:
    """Há cota para criar um post e conferir o estado dele nas últimas 24 h."""
    agora = agora or time.time()
    if pausado_ate(agora):
        return False
    recentes = _chamadas_recentes(agora)
    limite = limite_diario(agora)
    if len(recentes) + quantidade > limite:
        _registrar_sem_cota(agora)
        return False
    inicio, hora = _inicio_do_dia(agora)
    if 1 <= hora < 18:
        hoje = len([t for t in recentes if t >= inicio])
        if hoje + quantidade > int(limite * FRACAO_ATE_18H):
            return False
    return True


def _chamar(chave: str, corpo: dict, timeout: int):
    """Toda chamada ao Buffer passa aqui: conta a cota e pausa ao receber 429."""
    agora = time.time()
    if pausado_ate(agora):
        raise BufferSemCota("Buffer em pausa pelo limite de chamadas")
    chamadas = _chamadas_recentes(agora) + [agora]
    store._definir_estado(_ESTADO_CHAMADAS, ",".join(f"{t:.0f}" for t in chamadas))
    resposta = requests.post(
        API_URL,
        headers={"Authorization": f"Bearer {chave}", "Content-Type": "application/json"},
        json=corpo, timeout=timeout, allow_redirects=False,
    )
    _registrar_limite(getattr(resposta, "headers", None) or {}, agora)
    if resposta.status_code == 429:
        try:
            erro = ((resposta.json() or {}).get("errors") or [{}])[0]
        except ValueError:
            erro = {}
        extras = erro.get("extensions") or {}
        janela = str(extras.get("window") or "")
        try:
            espera = float(extras.get("retryAfter") or resposta.headers.get("Retry-After") or 0)
        except (TypeError, ValueError):
            espera = 0
        espera = espera or _PAUSA_PADRAO.get(janela, 3600)
        store._definir_estado(_ESTADO_PAUSA, f"{agora + espera:.0f}")
        raise BufferSemCota(
            f"Buffer atingiu o limite de chamadas (janela {janela or 'não informada'}); "
            f"pausado por {espera / 3600:.1f} h")
    return resposta


class FalhaHospedagemCard(RuntimeError):
    """O card não chegou a ser enviado ao Buffer e pode usar outra imagem."""


class ImagemIlegivel(RuntimeError):
    """O Buffer não conseguiu baixar a imagem e não criou o post."""


def _credenciais() -> tuple[str, str]:
    return (
        os.getenv("BUFFER_API_KEY", "").strip(),
        os.getenv("BUFFER_FACEBOOK_CHANNEL_ID", "").strip(),
    )


def esta_configurado() -> bool:
    chave, canal = _credenciais()
    return bool(len(chave) >= 20 and _CHANNEL_ID.fullmatch(canal))


def _compactar_para_hospedagem(conteudo: bytes) -> bytes:
    """Mantém o card abaixo do limite do endpoint público temporário."""
    if len(conteudo) <= _MAX_IMAGEM_HOSPEDADA:
        return conteudo
    with Image.open(BytesIO(conteudo)) as imagem:
        rgb = imagem.convert("RGB")
        for qualidade in (76, 68, 60):
            saida = BytesIO()
            rgb.save(saida, format="JPEG", quality=qualidade, optimize=True)
            compactada = saida.getvalue()
            if len(compactada) <= _MAX_IMAGEM_HOSPEDADA:
                return compactada
    raise RuntimeError("Não foi possível compactar o card para publicação")


def _url_imagem(card: Optional[bytes],
                imagem_original: Optional[str]) -> Optional[str]:
    if card:
        conteudo = _compactar_para_hospedagem(card)
        url = site_publisher.publicar_imagem_story(conteudo)
        site_publisher.verificar_imagem_publica_story(url, len(conteudo))
        return url
    if imagem_original:
        try:
            return seguranca.validar_url_https_publica(
                imagem_original, "Imagem da oferta"
            )
        except ValueError:
            return None
    return None


def publicar_no_canal(texto: str, card: Optional[bytes],
                      imagem_original: Optional[str], canal: str,
                      metadata: Optional[dict] = None,
                      api_key: Optional[str] = None) -> str:
    """Cria um post imediato em um canal conectado ao Buffer."""
    chave = (api_key or os.getenv("BUFFER_API_KEY", "")).strip()
    if len(chave) < 20 or not _CHANNEL_ID.fullmatch(canal):
        raise RuntimeError("Buffer não configurado para o canal")

    try:
        url_imagem = _url_imagem(card, imagem_original)
    except (OSError, RuntimeError, ValueError) as erro:
        if card:
            raise FalhaHospedagemCard(str(erro)) from None
        raise
    # Às vezes o Buffer não consegue baixar a imagem. Ele recusa sem criar o
    # post, então dá para tentar de novo com a foto do produto e, por fim, sem
    # imagem, em vez de perder a entrega no canal.
    imagens = [url_imagem]
    if card and url_imagem and imagem_original:
        imagens.append(_url_imagem(None, imagem_original))
    if url_imagem:
        imagens.append(None)
    imagens = list(dict.fromkeys(imagens))
    for posicao, imagem in enumerate(imagens):
        entrada = {
            "text": str(texto),
            "channelId": canal,
            "schedulingType": "automatic",
            "mode": "shareNow",
            "assets": ([{"image": {"url": imagem}}] if imagem else []),
        }
        if metadata:
            entrada["metadata"] = metadata
        try:
            return _criar_post(chave, entrada)
        except ImagemIlegivel:
            if posicao == len(imagens) - 1:
                raise
            proxima = "foto do produto" if imagens[posicao + 1] else "sem imagem"
            print(f"   ⚠️  Buffer não leu a imagem; tentando de novo com {proxima}.")


def _criar_post(chave: str, entrada: dict) -> str:
    try:
        resposta = _chamar(chave, {"query": _CREATE_POST, "variables": {"input": entrada}}, 30)
    except requests.RequestException:
        # Uma falha de transporte pode ocorrer depois de o Buffer aceitar o
        # post. Não repetimos automaticamente para não criar duplicatas.
        raise RuntimeError(
            "Buffer indisponível sem confirmação da publicação"
        ) from None

    try:
        corpo = resposta.json() or {}
    except ValueError:
        corpo = {}
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(f"Buffer recusou a publicação ({resposta.status_code})")
    if corpo.get("errors"):
        raise RuntimeError("Buffer recusou a publicação pela API")

    resultado = (corpo.get("data") or {}).get("createPost") or {}
    post_id = str((resultado.get("post") or {}).get("id") or "")
    if post_id:
        return post_id
    if resultado.get("message"):
        detalhe = seguranca.redigir_segredos(resultado["message"])[:300]
        erro = (ImagemIlegivel if "image could not be read" in detalhe.lower()
                else RuntimeError)
        raise erro(f"Buffer recusou os dados da publicação: {detalhe}")
    raise RuntimeError("Buffer respondeu sem confirmar a publicação")


def consultar_status(post_id: str, api_key: Optional[str] = None) -> str:
    """Consulta a entrega real; criar um post não significa que ele foi enviado."""
    chave = (api_key or os.getenv("BUFFER_API_KEY", "")).strip()
    try:
        resposta = _chamar(chave, {"query": _GET_POST, "variables": {"input": {"id": post_id}}}, 20)
        corpo = resposta.json() or {}
    except (requests.RequestException, ValueError):
        raise RuntimeError("Não foi possível confirmar a entrega pelo Buffer") from None
    if not 200 <= resposta.status_code < 300 or corpo.get("errors"):
        raise RuntimeError("Buffer recusou a consulta do estado da publicação")
    status = str(((corpo.get("data") or {}).get("post") or {}).get("status") or "")
    if status not in {"draft", "error", "needs_approval", "scheduled", "sending", "sent"}:
        raise RuntimeError("Buffer não informou o estado da publicação")
    return status


def _a_conferir() -> dict:
    try:
        dados = json.loads(store._estado(_ESTADO_A_CONFERIR) or "{}")
        return {"posts": [list(p) for p in dados.get("posts") or [] if len(p) == 5],
                "depois_de": float(dados.get("depois_de") or 0)}
    except (TypeError, ValueError, AttributeError):
        return {"posts": [], "depois_de": 0}


def _anotar_para_conferir(post_id, oferta_id, canal_nome, agora=None):
    if not _POST_ID.fullmatch(str(post_id)):
        return
    dados = _a_conferir()
    dados["posts"].append([str(post_id), str(oferta_id), canal_nome, int(agora or time.time()), 0])
    store._definir_estado(_ESTADO_A_CONFERIR, json.dumps(dados))


def consultar_varios(ids, api_key: Optional[str] = None) -> dict:
    """{post_id: estado} de vários posts com um pedido só."""
    chave = (api_key or os.getenv("BUFFER_API_KEY", "")).strip()
    campos = " ".join(f"p{i}: post(input: $i{i}) {{ id status }}" for i in range(len(ids)))
    consulta = f"query BufferPosts({', '.join(f'$i{i}: PostInput!' for i in range(len(ids)))}) {{ {campos} }}"
    try:
        resposta = _chamar(chave, {"query": consulta, "variables": {
            f"i{i}": {"id": post_id} for i, post_id in enumerate(ids)}}, 30)
        corpo = resposta.json() or {}
    except (requests.RequestException, ValueError):
        raise RuntimeError("Não foi possível conferir os posts no Buffer") from None
    # Um post apagado vem vazio e com erro, mas os outros continuam valendo.
    posts = [p for p in (corpo.get("data") or {}).values() if isinstance(p, dict)]
    if not 200 <= resposta.status_code < 300 or not posts:
        raise RuntimeError("Buffer recusou a conferência dos posts")
    return {str(p.get("id")): str(p.get("status") or "") for p in posts}


def conferir_entregas(api_key: Optional[str] = None, agora=None) -> list:
    """Confere em grupo os posts anotados. Devolve [(oferta_id, canal)] que falharam.

    Post com erro é reenviado uma vez, no mesmo registro (não duplica), se a
    oferta ainda for recente.
    """
    agora = agora or time.time()
    dados = _a_conferir()
    posts = dados["posts"]
    if (not posts or agora < dados["depois_de"]
            or (len(posts) < CONFERIR_COM and agora - min(p[3] for p in posts) < CONFERIR_APOS)
            or not pode_chamar(1, agora)):
        return []
    lote, resto = posts[:_CONFERIR_MAXIMO], posts[_CONFERIR_MAXIMO:]
    falhas = []
    try:
        estados = consultar_varios([p[0] for p in lote], api_key)
        esperando = []
        for post_id, oferta_id, canal_nome, criado, reenviado in lote:
            estado = estados.get(post_id)
            if estado in (None, "", "sent") or agora - criado > _ESQUECER_APOS:
                continue
            if estado == "error":
                if reenviado or agora - criado > _REENVIAR_ATE:
                    falhas.append((oferta_id, canal_nome))
                    continue
                try:
                    retentar_post_com_erro(post_id, api_key)
                    reenviado = 1
                except (BufferSemCota, RuntimeError):
                    falhas.append((oferta_id, canal_nome))
                    continue
            esperando.append([post_id, oferta_id, canal_nome, criado, reenviado])
        print(f"   📬 Buffer: {len(lote) - len(esperando) - len(falhas)} post(s) conferidos"
              f", {len(esperando)} em espera, {len(falhas)} com falha.")
        posts = esperando + resto
    finally:
        # Mesmo com falha, só tenta de novo mais tarde: insistir gasta a cota.
        store._definir_estado(_ESTADO_A_CONFERIR, json.dumps({
            "posts": [p for p in posts if agora - p[3] <= _ESQUECER_APOS],
            "depois_de": int(agora + CONFERIR_APOS / 4)}))
    return falhas


def retentar_post_com_erro(post_id: str, api_key: Optional[str] = None) -> None:
    """Reenvia o mesmo registro em erro, sem criar um segundo post na fila."""
    chave = (api_key or os.getenv("BUFFER_API_KEY", "")).strip()
    try:
        resposta = _chamar(chave, {"query": _EDIT_POST,
                                   "variables": {"input": {"id": post_id, "mode": "shareNow"}}}, 30)
        corpo = resposta.json() or {}
    except (requests.RequestException, ValueError):
        raise RuntimeError("Não foi possível reenviar o post em erro no Buffer") from None
    resultado = (corpo.get("data") or {}).get("editPost") or {}
    if (not 200 <= resposta.status_code < 300 or corpo.get("errors")
            or str((resultado.get("post") or {}).get("id") or "") != post_id):
        raise RuntimeError("Buffer recusou reenviar o post em erro")


def publicar_confirmado(oferta_id: str, canal_nome: str, criar,
                        api_key: Optional[str] = None) -> str:
    """Evita duplicar posts em fila e confirma a entrega com uma consulta só.

    No X a conferência é em grupo, nas rodadas seguintes (conferir_entregas).
    """
    if not pode_chamar():
        raise BufferSemCota("Cota diária de chamadas do Buffer esgotada; o canal espera")
    info = store.buffer_post_info(oferta_id, canal_nome)
    post_id = info[0] if info else None
    if not post_id:
        post_id = str(criar())
        store.registrar_buffer_post(oferta_id, canal_nome, post_id)
        if canal_nome in CANAIS_EM_GRUPO:
            _anotar_para_conferir(post_id, oferta_id, canal_nome)
            return post_id
        info = store.buffer_post_info(oferta_id, canal_nome)
        time.sleep(_ESPERA_ANTES_DE_CONFERIR)
    status = consultar_status(post_id, api_key)
    if status in {"sent", "sending"}:
        return post_id
    if status == "error" and info:
        criado_em, ultimo_retry = info[1], info[2]
        agora = int(time.time())
        if agora - criado_em >= 86400 and (not ultimo_retry or agora - ultimo_retry >= 86400):
            store.marcar_retry_buffer(oferta_id, canal_nome, agora)
            retentar_post_com_erro(post_id, api_key)
    raise RuntimeError(f"Buffer recebeu o post {post_id}, mas estado atual: {status}")


def publicar(texto: str, card: Optional[bytes],
             imagem_original: Optional[str] = None) -> str:
    """Cria um post imediato no canal do Facebook conectado ao Buffer."""
    _, canal = _credenciais()
    return publicar_no_canal(
        texto, card, imagem_original, canal,
        {"facebook": {"type": "post"}},
    )
