"""Horários do Bluesky: o que sai na hora e o que espera pela faixa forte.

Nas horas fortes sai tudo. Nas fracas, só as melhores; as outras esperam aqui
(com o preço conferido de novo ao sair). Se o dia estiver fraco, nada espera,
para não ficar abaixo de BLUESKY_MIN_POSTS_DIA.
"""
from datetime import datetime
import json
from zoneinfo import ZoneInfo

import config
import store

CANAL = "Bluesky"
_FUSO = ZoneInfo("America/Sao_Paulo")
_CHAVE = "bluesky_fila"
VALIDADE = 12 * 3600
# Quem perdeu a vez não volta como "canal pendente", que furaria a fila das
# ofertas novas; depois disso vale a regra normal de repetição.
FORA_POR = 10 * 86400
MAXIMO = 40
# Ofertas novas que costumam sair das 19h à meia-noite (medido em 12/2026).
NOITE_ESPERADA = 21
RODADAS_POR_HORA = 4


def _agora(agora=None):
    return agora or datetime.now(_FUSO)


def hora_forte(agora=None) -> bool:
    return _agora(agora).hour in config.BLUESKY_HORAS_FORTES


def _ler(agora=None) -> dict:
    momento = _agora(agora).timestamp()
    try:
        dados = json.loads(store._estado(_CHAVE) or "{}")
        espera, fora = dict(dados.get("espera") or {}), dict(dados.get("fora") or {})
    except (TypeError, ValueError, AttributeError):
        espera, fora = {}, {}
    for oid in [o for o, item in espera.items() if momento - float(item["em"]) > VALIDADE]:
        fora[oid] = espera.pop(oid)["em"]
    fora = {oid: em for oid, em in fora.items() if momento - float(em) <= FORA_POR}
    return {"espera": espera, "fora": fora}


def _gravar(dados):
    store._definir_estado(_CHAVE, json.dumps(dados, ensure_ascii=False))


def ids_retidos(agora=None) -> set:
    """Ofertas que o Bluesky não deve tratar como entrega pendente."""
    if not config.BLUESKY_HORARIOS_ATIVO:
        return set()
    dados = _ler(agora)
    return set(dados["espera"]) | set(dados["fora"])


def _dia_no_ritmo(espera, agora) -> bool:
    """Dá para segurar ofertas e ainda chegar ao mínimo do dia?"""
    ate_a_noite = max(0, config.BLUESKY_MIN_POSTS_DIA - NOITE_ESPERADA)
    hora = agora.hour + agora.minute / 60
    necessario = ate_a_noite * min(1.0, max(0.0, (hora - 8) / 11))
    # Metade das que esperam pode cair (preço subiu, oferta acabou).
    garantidos = store.posts_canal_hoje(CANAL, agora.timestamp()) + len(espera) / 2
    return garantidos >= necessario


def segurar(oferta, nota, restante=None, agora=None) -> bool:
    """Guarda a oferta para a faixa forte; False quando ela deve sair já."""
    agora = _agora(agora)
    if not config.BLUESKY_HORARIOS_ATIVO or hora_forte(agora):
        return False
    if restante is not None and restante <= VALIDADE:
        return False
    notas = sorted(store.notas_publicadas(oferta.get("fonte")))
    if len(notas) < 20 or nota >= notas[len(notas) // 2]:
        return False
    dados = _ler(agora)
    if len(dados["espera"]) >= MAXIMO or not _dia_no_ritmo(dados["espera"], agora):
        return False
    limpa = {}
    for chave, valor in oferta.items():
        try:
            json.dumps(valor)
        except (TypeError, ValueError):
            continue
        limpa[chave] = valor
    oid = str(oferta["oferta_id"])
    dados["fora"].pop(oid, None)
    dados["espera"][oid] = {"em": int(agora.timestamp()), "nota": round(float(nota), 2),
                            "oferta": limpa}
    _gravar(dados)
    return True


def esperando(agora=None) -> list:
    """Ofertas guardadas, da melhor para a pior nota."""
    itens = _ler(agora)["espera"].values()
    return [i["oferta"] for i in sorted(itens, key=lambda i: -float(i["nota"]))]


def retirar(oid, agora=None):
    dados = _ler(agora)
    item = dados["espera"].pop(str(oid), None)
    if item:
        dados["fora"][str(oid)] = item["em"]
        _gravar(dados)


def quantas_liberar(agora=None) -> int:
    """Uma por rodada; duas quando a fila não acabaria até a meia-noite."""
    agora = _agora(agora)
    if not config.BLUESKY_HORARIOS_ATIVO or not hora_forte(agora):
        return 0
    fila = len(_ler(agora)["espera"])
    if agora.hour < 12:
        return min(1, fila)
    return min(fila, 2 if fila > RODADAS_POR_HORA * (24 - agora.hour) else 1)
