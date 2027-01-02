"""Lista única do dia: as melhores ofertas têm vaga garantida em todas as redes.

Em 30/12/2026 e 01/01/2027 saíram 58 e 46 ofertas novas, e só 15 e 13 chegaram
ao Telegram, ao Bluesky, ao X e aos Stories: cada rede enchia com ofertas
diferentes. Agora a escolha do Telegram (telegram_ritmo) vale para todas, e o X
e os Stories só recebem as outras quando sobra vaga. O que ficou para trás
entra na última hora do turno, depois das novas.

Enquanto durar o teste do Telegram, a lista é o que ele publica; depois, o mesmo
corte segue valendo só para o X e os Stories. LISTA_DO_DIA=0 desliga.
"""
from datetime import datetime
import json
import math
from zoneinfo import ZoneInfo

import config
import store
import telegram_ritmo
import turnos

REDES = {"X", "Instagram Stories"}
_FUSO = ZoneInfo("America/Sao_Paulo")
_CHAVE = "lista_do_dia"
_CHAVE_X = "lista_do_dia_falta_x"
GUARDA = 2 * 86400
RODADAS_POR_HORA = 4


def _agora(agora=None):
    return agora or datetime.now(_FUSO)


def ativa() -> bool:
    return config.LISTA_DO_DIA > 0


def _ler(agora=None, chave=_CHAVE) -> dict:
    momento = _agora(agora).timestamp()
    try:
        return {oid: em for oid, em in dict(json.loads(store._estado(chave) or "{}")).items()
                if momento - float(em) <= GUARDA}
    except (TypeError, ValueError):
        return {}


def _anotar(oid, agora, chave):
    agora = _agora(agora)
    itens = _ler(agora, chave)
    itens[str(oid)] = int(agora.timestamp())
    store._definir_estado(chave, json.dumps(itens))


def _hoje(oid, agora, chave) -> bool:
    agora = _agora(agora)
    em = _ler(agora, chave).get(str(oid))
    return em is not None and datetime.fromtimestamp(float(em), _FUSO).date() == agora.astimezone(_FUSO).date()


def entrou(oid, agora=None):
    _anotar(oid, agora, _CHAVE)


def contem(oid, agora=None) -> bool:
    """A oferta é da lista de hoje (a de ontem já é atrasada)."""
    return _hoje(oid, agora, _CHAVE)


def faltou_no_x(oid, agora=None):
    """O X estava cheio na hora do post. Anota porque, numa oferta repetida, a
    entrega antiga faria o bot achar que o X já a recebeu."""
    _anotar(oid, agora, _CHAVE_X)


def falta_no_x(oid, agora=None) -> bool:
    return (ativa() and _hoje(oid, agora, _CHAVE_X)
            and store.entregue_em(oid, "X") < int(_ler(agora, _CHAVE_X)[str(oid)]))


def _no_turno(agora) -> int:
    _, inicio, fim = turnos.janela(agora)
    return sum(inicio <= float(em) < fim for em in _ler(agora).values())


def _meta(agora) -> int:
    return config.TELEGRAM_MELHORES_DIA if telegram_ritmo.ativo(agora) else config.LISTA_DO_DIA


def escolher(oferta, nota, agora=None) -> bool:
    """Depois do teste do Telegram: a oferta está entre as melhores do turno?"""
    agora = _agora(agora)
    return not telegram_ritmo.cortada(oferta, nota, agora, _meta(agora), _no_turno(agora))


def reserva(agora=None) -> int:
    """Vagas que o X e os Stories ainda devem guardar para a lista neste turno."""
    agora = _agora(agora)
    turno, _, fim = turnos.janela(agora)
    if turno == "noite":
        fim -= 3600                 # o bot para à meia-noite
    faltam = telegram_ritmo.cota_do_turno(turno, _meta(agora)) - _no_turno(agora)
    rodadas = math.ceil(max(0, fim - agora.timestamp()) / 3600 * RODADAS_POR_HORA)
    return max(0, min(faltam, rodadas))


def hora_das_sobras(agora=None) -> bool:
    """Última hora do turno: o que não foi usado pode ir para as atrasadas."""
    return _agora(agora).astimezone(_FUSO).hour in (11, 17, 23)
