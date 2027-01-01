"""Fila dos cupons nas redes com teto por dia (hoje, o X): qual sai primeiro e
quantas vagas já podem ser usadas.

Em 01/01/2027 os 6 cupons do dia acabaram às 14h: dois eram do Mercado Livre,
que valem por vários dias, e três da Shopee que chegaram depois (um de R$ 70)
ficaram de fora. Agora o teto é liberado aos poucos (um terço de manhã, dois
terços até as 18h e o resto à noite, para os recém-chegados) e os que duram dias
só ficam com a sobra.
"""
import re

INICIO_TARDE, INICIO_NOITE = 12, 18
# No que sobrar do dia entram os cupons das lojas, que duram dias, e os que
# passaram a tarde na fila: às 18h a vaga é de quem acabou de chegar.
INICIO_SOBRA = 21
RECENTE_S = 3 * 3600
# Cupom grande acaba rápido: não espera o próximo turno, mas deixa uma vaga à noite.
VALOR_GRANDE = 50
# Porcentagem sem compra mínima nem limite informados: conta sobre uma compra comum.
COMPRA_COMUM = 80

_NUMERO = r"R\$\s*(\d[\d.]*(?:,\d+)?)"
_REAIS_OFF = re.compile(_NUMERO + r"\s*(?:OFF\b|de desconto)", re.I)
_PORCENTO_OFF = re.compile(r"(\d+(?:,\d+)?)\s*%\s*(?:OFF\b|de desconto)", re.I)
_MINIMA = re.compile(r"compra m[íi]nima\s*(?:de\s*)?" + _NUMERO, re.I)
_MAXIMO = re.compile(r"(?:m[áa]ximo|limite)\s*(?:de\s*)?" + _NUMERO, re.I)


def _valor(padrao, texto):
    achado = padrao.search(texto)
    return float(achado.group(1).replace(".", "").replace(",", ".")) if achado else 0.0


def _texto(cupom):
    return f"{cupom.get('titulo') or ''} · {cupom.get('condicao') or ''}"


def desconto(cupom) -> float:
    """Quanto o cupom tira, em reais. 0 quando o texto não diz."""
    texto = _texto(cupom)
    reais = _valor(_REAIS_OFF, texto)
    if reais:
        return reais
    maximo = _valor(_MAXIMO, texto)
    estimado = _valor(_PORCENTO_OFF, texto) / 100 * max(_valor(_MINIMA, texto), COMPRA_COMUM)
    return min(estimado, maximo) if maximo else estimado


def _relampago(cupom) -> bool:
    """Cupom do radar: acaba em horas."""
    return bool(cupom.get("_radar"))


def ordenar(cupons) -> list:
    """Os relâmpago na frente, do maior desconto para o menor; no empate, a menor compra mínima."""
    return sorted(cupons, key=lambda c: (not _relampago(c), -desconto(c), _valor(_MINIMA, _texto(c))))


def vagas(teto, agora, cupom) -> int:
    """Quantos cupons do dia já podem ter saído para este ainda entrar."""
    teto, hora = max(0, int(teto)), agora.hour
    if hora >= INICIO_SOBRA:
        return teto
    if not _relampago(cupom):
        return 0
    grande = desconto(cupom) >= VALOR_GRANDE
    if hora >= INICIO_NOITE:
        chegou = cupom.get("_chegou_em")
        antigo = bool(chegou) and agora.timestamp() - chegou > RECENTE_S
        return 0 if antigo and not grande else teto
    if grande:
        return min(teto, max(1, teto - 1))
    return teto * (1 if hora < INICIO_TARDE else 2) // 3
