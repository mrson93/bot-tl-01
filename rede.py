"""Regras de repetição de chamadas HTTP, para não duplicar post nem perder rodada."""
import time

import requests
from urllib3.exceptions import NewConnectionError


def antes_do_envio(erro) -> bool:
    """A conexão nem abriu (DNS, recusa, tempo de conexão): nada chegou ao servidor.

    Nos demais erros de rede o pedido pode ter sido atendido, e repetir um POST
    de publicação criaria um post duplicado.
    """
    if isinstance(erro, requests.ConnectTimeout):
        return True
    causa = erro.args[0] if getattr(erro, "args", None) else None
    return isinstance(getattr(causa, "reason", causa), NewConnectionError)


def ler(buscar, tentativas=3):
    """Repete uma LEITURA (GET) em erro de rede ou 5xx; devolve a última resposta."""
    for tentativa in range(1, tentativas + 1):
        try:
            resposta = buscar()
            if resposta.status_code < 500 or tentativa == tentativas:
                return resposta
        except (requests.ConnectionError, requests.Timeout):
            if tentativa == tentativas:
                raise
        time.sleep(tentativa)
