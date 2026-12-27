"""Retrato da saúde do bot para o painel (canaltabarato.com.br/admin/saude).

Cada rodada manda um resumo das últimas 24 h, e o site guarda só o último.
Vão contagens, horários e o tipo do erro: nada de link, produto ou pessoa.
"""
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import bluesky_fila
import config
import monitor
import seguranca
import site_publisher
import store
import turnos

FUSO = ZoneInfo("America/Sao_Paulo")
DIA = 24 * 3600


def _por_hora(agora):
    """Rodadas e publicações de cada uma das últimas 24 horas cheias, com a atual."""
    primeira = int(agora // 3600 * 3600) - 23 * 3600
    horas = {primeira + i * 3600: [0, 0] for i in range(24)}
    for hora, tipo, vezes, quantidade in store.eventos_por_hora(primeira, agora + 1):
        if hora in horas:
            if tipo == "execucao_iniciada":
                horas[hora][0] += vezes
            else:
                horas[hora][1] += quantidade
    return [[hora, *valores] for hora, valores in sorted(horas.items())]


def _loja(nome, leituras):
    slug = nome.lower().replace(" ", "_")
    fora = monitor._estado_api(nome)
    try:
        com_ofertas = int(float(store._estado(f"loja_com_ofertas:{slug}") or 0)) or None
    except ValueError:
        com_ofertas = None
    return {"nome": nome, "leituras": int((leituras or {}).get("ok") or 0),
            "falhas": dict((leituras or {}).get("falhas") or {}),
            "fora_desde": int(fora[0]) if fora else None, "com_ofertas_em": com_ofertas}


def _canal(nome, entregas):
    item = entregas.get(nome) or {}
    return {"nome": nome, "enviados": int(item.get("ok") or 0), "falhas": int(item.get("falhas") or 0),
            "seguidas": store.falhas_consecutivas(nome), "ultimo_em": item.get("ultimo_em"),
            "erro": seguranca.redigir_segredos(item.get("erro") or "")[:160] or None}


def _agenda(agora):
    """O que tem hora marcada hoje, e se já saiu."""
    hoje = datetime.fromtimestamp(agora, FUSO)
    dia = hoje.date().isoformat()
    ontem = (hoje.date() - timedelta(days=1)).isoformat()
    itens = [{"hora": f"{hora:02d}:00", "nome": "Resumo dos cupons ativos",
              "feito": store.resumo_cupons_enviado(f"{dia}-{hora:02d}")}
             for hora in sorted(config.CUPOM_RESUMO_HORAS)]
    if config.TELEGRAM_CANAL_CUPONS:
        itens.append({"hora": "20:00", "nome": "Convite para o canal de cupons",
                      "feito": bool(store._estado(f"convite_cupons:{dia}"))})
    itens.append({"hora": f"{config.RELATORIO_HORA:02d}:{config.RELATORIO_MINUTO:02d}",
                  "nome": "Relatório de ontem no painel",
                  "feito": (store._estado("painel_ultimo") or "") >= ontem})
    return sorted(itens, key=lambda item: item["hora"])


def montar(lojas, canais, agora=None) -> dict:
    agora = float(agora or time.time())
    leituras = store.saude_fontes(agora - DIA, agora + 1)
    entregas = store.entregas_por_canal(agora - DIA, agora + 1)
    eventos = store.resumo_eventos(agora - DIA, agora + 1)
    turno, inicio, fim = turnos.janela(datetime.fromtimestamp(agora, FUSO))
    rejeicoes = sorted(eventos["rejeicoes"].items(), key=lambda item: (-item[1], item[0]))
    return {
        "gerado_em": int(agora),
        "proxima": store.proximo_post(),
        "horario": [config.HORA_INICIO, config.HORA_FIM],
        "turno": {"nome": turno, "feitas": store.posts_entre(inicio, fim), "cota": turnos.COTAS["Ofertas"][turno]},
        "horas": _por_hora(agora),
        "lojas": [_loja(nome, leituras.get(nome)) for nome in lojas],
        "canais": [_canal(nome, entregas) for nome in dict.fromkeys([*canais, *sorted(entregas)])],
        "limite_falhas": max(1, config.FALHAS_CONSECUTIVAS_ALERTA),
        "rejeicoes": [[motivo, total] for motivo, total in rejeicoes if total][:8],
        "fila_bluesky": len(bluesky_fila.esperando()) if config.BLUESKY_HORARIOS_ATIVO else None,
        "listas": [{"loja": loja, "ineditas": item["ineditas"], "total": item["total"]}
                   for loja, item in sorted(store.estoque_listas(agora=agora).items())],
        "agenda": _agenda(agora),
    }


def publicar(lojas, canais, agora=None) -> bool:
    """Manda o retrato ao painel; uma falha aqui nunca atrapalha a rodada."""
    if not site_publisher.esta_configurado():
        return False
    try:
        site_publisher.salvar_saude(montar(lojas, canais, agora))
        return True
    except Exception as erro:
        print(f"   ⚠️  Saúde do bot não chegou ao painel: {seguranca.redigir_segredos(erro)}")
        return False
