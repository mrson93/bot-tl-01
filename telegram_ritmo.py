"""Telegram só com as melhores ofertas do dia (teste de 2 semanas).

Cada turno tem uma parte da meta (TELEGRAM_MELHORES_DIA). A oferta passa se a
nota dela estiver entre as melhores das últimas publicadas da mesma loja; o
corte sobe quando o canal está adiantado e desce quando está atrasado, para o
dia terminar perto da meta. As que ficam de fora saem normalmente nas outras
redes e no site. Vale até TELEGRAM_MELHORES_ATE (inclusive).
"""
from datetime import datetime
import json
from zoneinfo import ZoneInfo

import config
import store
import turnos

CANAL = "Telegram"
_FUSO = ZoneInfo("America/Sao_Paulo")
_CHAVE = "telegram_ritmo"
PARTES = {"manha": 0.20, "tarde": 0.32, "noite": 0.48}
# Quem ficou de fora não volta como "canal pendente", mesmo depois do teste;
# passado este prazo vale a regra normal de repetição.
FORA_POR = 10 * 86400


def _agora(agora=None):
    return agora or datetime.now(_FUSO)


def ativo(agora=None) -> bool:
    if config.TELEGRAM_MELHORES_DIA <= 0:
        return False
    ate = config.TELEGRAM_MELHORES_ATE
    return not ate or _agora(agora).astimezone(_FUSO).date().isoformat() <= ate


def _ler(agora=None) -> dict:
    momento = _agora(agora).timestamp()
    try:
        return {oid: em for oid, em in dict(json.loads(store._estado(_CHAVE) or "{}")).items()
                if momento - float(em) <= FORA_POR}
    except (TypeError, ValueError):
        return {}


def ids_fora(agora=None) -> set:
    """Ofertas que o Telegram não deve tratar como entrega pendente."""
    return set(_ler(agora))


def esquecer(oid, agora=None):
    fora = _ler(agora)
    if fora.pop(str(oid), None) is not None:
        store._definir_estado(_CHAVE, json.dumps(fora))


def cota_do_turno(turno, meta=None) -> int:
    return max(1, round((config.TELEGRAM_MELHORES_DIA if meta is None else meta) * PARTES[turno]))


def _percentil(feitos, esperado) -> float:
    # Medido em simulação com ~55 ofertas por dia: 25 a 28 saem no Telegram.
    if feitos >= esperado + 1:
        return 0.70
    return 0.15 if feitos <= esperado - 1 else 0.40


def cortada(oferta, nota, agora, meta, feitos) -> bool:
    """A oferta fica fora das "meta" melhores do dia, com "feitos" já escolhidas no turno?"""
    turno, inicio, fim = turnos.janela(agora)
    cota = cota_do_turno(turno, meta)
    if feitos >= cota:
        return True
    notas = sorted(store.notas_publicadas(oferta.get("fonte")))
    if len(notas) < 20:
        return False
    decorrido = min(1.0, max(0.0, (agora.timestamp() - inicio) / (fim - inicio)))
    return nota < notas[int(len(notas) * _percentil(feitos, cota * decorrido))]


def deixar_fora(oferta, nota, agora=None) -> bool:
    """Anota e devolve True quando a oferta não deve sair no Telegram."""
    agora = _agora(agora)
    if not ativo(agora):
        return False
    _, inicio, fim = turnos.janela(agora)
    if not cortada(oferta, nota, agora, config.TELEGRAM_MELHORES_DIA,
                   store.posts_canal_entre(CANAL, inicio, fim)):
        return False
    fora = _ler(agora)
    fora[str(oferta["oferta_id"])] = int(agora.timestamp())
    store._definir_estado(_CHAVE, json.dumps(fora))
    return True
