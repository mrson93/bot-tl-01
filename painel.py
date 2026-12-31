"""Resumo diário do painel administrativo (canaltabarato.com.br/admin).

O relatório monta um resumo por dia, só com contagens e valores somados, e o
site guarda uma linha por dia. Vendas e comissão só aparecem atrás do login:
nada daqui vai para o log (os logs do GitHub Actions são públicos).
"""
from datetime import date, datetime, timedelta

import seguranca
import shortlinks
import site_publisher
import store

DIAS_HISTORICO = 60       # quanto do passado o painel recebe
DIAS_POR_ENVIO = 30       # em lotes, para não atrasar a rodada do bot
DIAS_COM_HORARIO = 10     # a conta por hora lê todos os links do banco
MAX_ITENS = 10

_REDES = {"telegram": "Telegram", "bluesky": "Bluesky", "bsky": "Bluesky", "x": "X",
          "twitter": "X", "facebook": "Facebook", "instagram": "Instagram",
          "instagram stories": "Instagram", "instagram top 5": "Top 5",
          "instagram story": "Story com link", "site": "Site", "reels": "Reels",
          "instagram reels": "Reels", "facebook reels": "Reels",
          "carrossel": "Carrossel", "instagram carrossel": "Carrossel",
          "facebook carrossel": "Carrossel"}


def rede(nome):
    return _REDES.get(str(nome or "").strip().lower())


def _por_rede(contagem):
    resultado = {}
    for nome, qtd in (contagem or {}).items():
        chave = rede(nome) or "Outros"
        resultado[chave] = resultado.get(chave, 0) + int(qtd or 0)
    return resultado


def _dinheiro(valores):
    return {str(moeda): round(float(valor or 0), 2)
            for moeda, valor in (valores or {}).items() if float(valor or 0)}


def _vendas(validas, canceladas, comissao, por_tracking, comissao_por_tracking):
    redes = {}
    for nome in set(por_tracking or {}) | set(comissao_por_tracking or {}):
        item = redes.setdefault(rede(nome) or "Outros", {"validas": 0, "comissao": {}})
        item["validas"] += int((por_tracking or {}).get(nome) or 0)
        for moeda, valor in _dinheiro((comissao_por_tracking or {}).get(nome)).items():
            item["comissao"][moeda] = round(item["comissao"].get(moeda, 0) + valor, 2)
    return {"validas": int(validas or 0), "canceladas": int(canceladas or 0),
            "comissao": _dinheiro(comissao),
            "redes": {nome: item for nome, item in redes.items()
                      if item["validas"] or item["comissao"]}}


def vendas_loja(fonte, resumo):
    """Vendas de um dia no formato do painel; None quando a loja não respondeu."""
    if resumo is None:
        return None
    if fonte == "AliExpress":
        return _vendas(int(resumo.get("pagos") or 0) + int(resumo.get("confirmados") or 0),
                       resumo.get("invalidos"), resumo.get("comissoes"),
                       resumo.get("por_tracking"), resumo.get("comissoes_por_tracking"))
    total = float(resumo.get("comissao_estimada") or 0) + float(resumo.get("comissao_liquida") or 0)
    return _vendas(int(resumo.get("pendentes") or 0) + int(resumo.get("concluidas") or 0),
                   resumo.get("canceladas"), {"BRL": total}, resumo.get("por_tracking"),
                   {canal: {"BRL": valor} for canal, valor in
                    (resumo.get("comissao_por_tracking") or {}).items()})


def _mais_clicados(cliques):
    por_oferta = (cliques or {}).get("por_oferta") or {}
    maiores = sorted(por_oferta.items(), key=lambda item: (-item[1], item[0]))[:MAX_ITENS]
    metas = store.metadados_ofertas([oferta for oferta, _ in maiores])
    return [[str(metas[oferta]["titulo"])[:120], str(metas[oferta].get("fonte") or ""), int(qtd)]
            for oferta, qtd in maiores if (metas.get(oferta) or {}).get("titulo")]


def _mais_vendidos(resumos):
    itens = [[str(produto.get("nome") or "Produto")[:120], fonte, int(produto.get("quantidade") or 0)]
             for fonte, resumo in (resumos or {}).items()
             for produto in ((resumo or {}).get("produtos") or [])[:MAX_ITENS]]
    return sorted(itens, key=lambda item: (-item[2], item[0]))[:MAX_ITENS]


def montar(dia, *, cliques=None, horas=None, descartados=None, vendas=None,
           produtos=None, alertas=(), parcial=False):
    """Um dia no formato do painel. `cliques` já vem somado (links curtos + site)."""
    inicio = datetime.combine(dia, datetime.min.time()).timestamp()
    fim = inicio + 86400
    canais = {}
    for por_canal in store.publicacoes_por_fonte_canal(inicio, fim).values():
        for canal, qtd in por_canal.items():
            canais[canal] = canais.get(canal, 0) + qtd
    lojas = store.publicacoes_por_fonte(inicio, fim)
    falhas = sum(qtd for _, ok, _, qtd in store.resumo_periodo(inicio, fim) if not ok)
    return {
        "v": 1,
        "visitas": int((cliques or {}).get("visitas") or 0) or None,
        "origens": {str(nome): int(qtd) for nome, qtd in
                    ((cliques or {}).get("por_origem") or {}).items() if qtd},
        "cliques": None if cliques is None else {
            "total": int(cliques.get("total") or 0),
            "lojas": dict(cliques.get("por_fonte") or {}),
            "redes": _por_rede(cliques.get("por_canal")),
            "descartados": sum(int(qtd or 0) for qtd in (descartados or {}).values()),
            "parcial": bool(parcial),
        },
        "posts": {"total": sum(lojas.values()), "falhas": falhas,
                  "sem_confirmacao": sum(store.sem_confirmacao(inicio, fim).values()),
                  "lojas": lojas, "redes": _por_rede(canais)},
        "horas": {str(hora): [item["links"], item["cliques"]]
                  for hora, item in (horas or {}).items()},
        "vendas": vendas or {},
        "mais_clicados": _mais_clicados(cliques),
        "mais_vendidos": _mais_vendidos(produtos),
        "alertas": [str(alerta)[:200] for alerta in list(alertas)[:MAX_ITENS]],
    }


def _vendas_guardadas(dia, moeda_ali):
    """Vendas de um dia passado, das séries que o bot já guardava."""
    vendas = {}
    for fonte, canais in store.metricas_do_dia(dia.isoformat()).items():
        total = canais.get("")
        if not total:
            continue
        moeda = "BRL" if fonte == "Shopee" else moeda_ali
        vendas[fonte] = _vendas(
            total["conversoes"], total["canceladas"], {moeda: total["comissao"]},
            {canal: item["conversoes"] for canal, item in canais.items() if canal},
            {canal: {moeda: item["comissao"]} for canal, item in canais.items() if canal})
    return vendas


def historico(ate, dias, somar, moeda_ali="USD", hoje=None):
    """Resumos dos `dias` anteriores a `ate` (sem incluir `ate`)."""
    hoje = hoje or date.today()
    resumos = []
    for passo in range(1, dias + 1):
        dia = ate - timedelta(days=passo)
        inicio = datetime.combine(dia, datetime.min.time())
        fim = inicio + timedelta(days=1)
        partes, horas, descartados = [], None, None
        if shortlinks.esta_configurado():
            links = shortlinks.resumo_cliques(
                inicio, fim, por_hora=(hoje - dia).days <= DIAS_COM_HORARIO)
            horas, descartados = links.get("por_hora_post"), links.get("descartados")
            partes.append(links)
        if site_publisher.esta_configurado():
            partes.append(site_publisher.resumo_cliques(inicio, fim))
        dados = montar(dia, cliques=somar(partes) if partes else None, horas=horas,
                       descartados=descartados, vendas=_vendas_guardadas(dia, moeda_ali))
        if dados["posts"]["total"] or dados["visitas"] or (dados["cliques"] or {}).get("total"):
            resumos.append({"data": dia.isoformat(), "dados": dados})
    return resumos


def completar_historico(ontem, somar, moeda_ali="USD"):
    """Repõe dias que o painel perdeu e manda um lote do passado por relatório,
    até completar DIAS_HISTORICO."""
    ultimo = store._estado("painel_ultimo")
    perdidos = (ontem - date.fromisoformat(ultimo)).days - 1 if ultimo else 0
    if perdidos > 0:
        repostos = historico(ontem, min(perdidos, DIAS_POR_ENVIO), somar, moeda_ali)
        if repostos:
            site_publisher.salvar_relatorio(repostos)
    if not ultimo or ontem.isoformat() > ultimo:
        store._definir_estado("painel_ultimo", ontem.isoformat())
    desde = date.fromisoformat(store._estado("painel_historico") or ontem.isoformat())
    faltam = DIAS_HISTORICO - (ontem - desde).days
    if faltam <= 0 or (ontem - desde).days < 0:
        return 0
    lote = min(DIAS_POR_ENVIO, faltam)
    resumos = historico(desde, lote, somar, moeda_ali)
    if resumos:
        site_publisher.salvar_relatorio(resumos)
    store._definir_estado("painel_historico", (desde - timedelta(days=lote)).isoformat())
    return len(resumos)


def publicar(dia, dados, texto):
    """Grava o dia no painel. Devolve False (sem derrubar o relatório) se falhar."""
    if not site_publisher.esta_configurado():
        return False
    try:
        site_publisher.salvar_relatorio([{"data": dia.isoformat(), "dados": dados, "texto": texto}])
        return True
    except Exception as erro:
        print(f"⚠️ Painel não recebeu o relatório: {seguranca.redigir_segredos(erro)}")
        return False


_SIMBOLOS = {"BRL": "R$", "USD": "US$"}


def texto_curto(dia, dados, link):
    """As poucas linhas que continuam no Telegram quando o painel tem o resto."""
    def numero(valor):
        return f"{valor:,}".replace(",", ".")

    cliques, vendas = dados.get("cliques"), dados.get("vendas") or {}
    disponiveis = [loja for loja in vendas.values() if loja]
    comissao = {}
    for loja in disponiveis:
        for moeda, valor in loja["comissao"].items():
            comissao[moeda] = comissao.get(moeda, 0) + valor
    partes = [
        f"👁 {numero(dados['visitas'])} visitas" if dados.get("visitas") else "👁 visitas indisponíveis",
        f"🔗 {numero(cliques['total'])} cliques" if cliques else "🔗 cliques indisponíveis",
        f"🛒 {numero(sum(loja['validas'] for loja in disponiveis))} vendas" if disponiveis
        else "🛒 vendas indisponíveis",
    ]
    if disponiveis and len(disponiveis) < len(vendas):
        partes[2] += " (parcial)"
    linhas = [f"📊 Ontem, {dia.strftime('%d/%m')}", " · ".join(partes)]
    if comissao:
        linhas.append("💰 Comissão: " + " · ".join(
            f"{_SIMBOLOS.get(moeda, moeda)} " + f"{valor:.2f}".replace(".", ",")
            for moeda, valor in sorted(comissao.items())))
    alertas = dados.get("alertas") or []
    if alertas:
        linhas.append(f"⚠️ {alertas[0]}" + (f" (e mais {len(alertas) - 1} no painel)"
                                            if len(alertas) > 1 else ""))
    linhas.append(f"📈 Gráficos e relatório completo: {link}")
    return "\n".join(linhas)
