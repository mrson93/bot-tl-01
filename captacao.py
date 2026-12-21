"""Controles pequenos de captação: termos em rodízio e repetição de falhas."""
import time

import requests


def termo_da_rodada(fixo=None, opcoes=(), agora=None):
    """Alterna termos opcionais em blocos de seis horas; sem lista, mantém o atual."""
    opcoes = tuple(termo.strip() for termo in opcoes if termo and termo.strip())
    if not opcoes:
        return fixo
    instante = time.time() if agora is None else agora
    return opcoes[int(instante // (6 * 3600)) % len(opcoes)]


def termos_da_rodada(fixo=None, opcoes=(), quantidade=2, agora=None):
    """Termos desta rodada, trocando a cada meia hora; sem lista, só o fixo."""
    opcoes = tuple(dict.fromkeys(t.strip() for t in opcoes if t and t.strip()))
    if not opcoes:
        return [fixo]
    quantidade = min(max(1, quantidade), len(opcoes))
    instante = time.time() if agora is None else agora
    inicio = int(instante // 1800) * quantidade
    return [opcoes[(inicio + i) % len(opcoes)] for i in range(quantidade)]


class ErroTransitorio(RuntimeError):
    """A loja respondeu, mas com uma falha interna dela que costuma passar."""


PAUSAS_ERRO_TRANSITORIO = (1, 3)


def buscar_pagina_com_retry(buscar, *args):
    """Repete falhas transitórias de leitura, nunca erros de pedido.

    Falha de conexão: uma repetição. Falha interna da loja: até duas.
    """
    for pausa in PAUSAS_ERRO_TRANSITORIO:
        try:
            return _buscar_com_uma_repeticao(buscar, *args)
        except ErroTransitorio:
            time.sleep(pausa)
    return _buscar_com_uma_repeticao(buscar, *args)


def _buscar_com_uma_repeticao(buscar, *args):
    try:
        return buscar(*args)
    except (requests.Timeout, requests.ConnectionError):
        time.sleep(1)
        return buscar(*args)
    except requests.HTTPError as erro:
        status = getattr(erro.response, "status_code", None)
        if status != 429 and (status is None or status < 500):
            raise
        time.sleep(1)
        return buscar(*args)
