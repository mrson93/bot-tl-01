"""Produtos da Amazon que o Botize (outro serviço do dono) já postou no canal.

O Botize publica no mesmo @CanalTaBarato sem saber do bot. Para não repetir o
produto, o bot lê a página pública do canal a cada rodada, guarda os ASINs dos
posts do Botize (links com a tag dele) e pula esses produtos por algumas horas.
"""
import json
import re
import time

import requests

import config
import store

_CHAVE = "botize_asins"
_ASIN = re.compile(r"amazon\.com\.br/(?:[^\"'\s]*/)?dp/([A-Z0-9]{10})[^\"'\s]*tag=canaltb-botize-20")
_lidos = {"em": None}


def _canal():
    # O canal pode estar configurado pelo id numérico: a página pública usa o nome.
    canal = str(config.TELEGRAM_CHANNEL or "").strip().lstrip("@")
    return canal if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{3,63}", canal) else "CanalTaBarato"


def asins_na_pagina(html: str) -> set:
    return set(_ASIN.findall(html.replace("&amp;", "&")))


def asins_recentes(agora=None, sessao=requests) -> set:
    """ASINs postados pelo Botize nas últimas BOTIZE_DEDUPE_HORAS horas."""
    agora = int(agora or time.time())
    try:
        guardados = {k: int(v) for k, v in json.loads(store._estado(_CHAVE) or "{}").items()}
    except (TypeError, ValueError):
        guardados = {}
    canal = _canal()
    if canal and _lidos["em"] is None:
        _lidos["em"] = agora
        try:
            resposta = sessao.get(f"https://t.me/s/{canal}", timeout=15,
                                  headers={"User-Agent": "Mozilla/5.0 (compatible; canaltabarato-bot)"})
            if resposta.status_code == 200:
                for asin in asins_na_pagina(resposta.text):
                    guardados.setdefault(asin, agora)
        except requests.RequestException:
            pass
    limite = agora - config.BOTIZE_DEDUPE_HORAS * 3600
    guardados = {k: v for k, v in guardados.items() if v >= limite}
    store._definir_estado(_CHAVE, json.dumps(guardados))
    return set(guardados)
