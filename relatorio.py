"""Resumo diário privado e opcional do funcionamento do bot."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import requests

import aliexpress
import config
import painel
import seguranca
import shopee
import shortlinks
import site_publisher
import store
import desempenho

_FUSO = ZoneInfo("America/Sao_Paulo")


def _numero(valor):
    return f"{float(valor):.2f}".replace(".", ",")


def _top(contadores, limite=3):
    return sorted((contadores or {}).items(), key=lambda item: (-item[1], item[0]))[:limite]


def _resumo_editorial(cliques, limite=3):
    editorial=(cliques or {}).get("editorial") or {}
    visitas=int(editorial.get("visitas") or 0)
    quantidade=int(editorial.get("cliques") or 0)
    if not visitas and not quantidade:
        return []
    taxa=100*quantidade/visitas if visitas else 0
    linhas=[f"Blog: {quantidade} cliques em {visitas} exposicoes ({_numero(taxa)}%)"]
    materias=sorted((editorial.get("por_materia") or {}).items(),
                    key=lambda item:(-int(item[1].get("cliques") or 0),item[0]))[:limite]
    materias=[(slug,dados) for slug,dados in materias if int(dados.get("cliques") or 0)>0]
    if materias:
        linhas.append("Materias do blog mais clicadas: " + "; ".join(
            f"{slug.replace('-', ' ')} ({dados.get('cliques',0)})" for slug,dados in materias
        ))
    produtos=sorted((editorial.get("por_produto") or {}).values(),
                    key=lambda item:(-int(item.get("cliques") or 0),item.get("product_name","")))[:limite]
    produtos=[item for item in produtos if int(item.get("cliques") or 0)>0]
    if produtos:
        linhas.append("Modelos do blog mais clicados: " + "; ".join(
            f"{str(item.get('product_name') or 'Produto')[:40]} ({item.get('cliques',0)})"
            for item in produtos
        ))
    return linhas


def _somar_cliques(resumos):
    total = {"total": 0, "visitas": 0, "por_canal": {}, "por_fonte": {},
             "por_fonte_canal": {}, "por_oferta": {}, "por_origem": {}, "cupons_por_canal": {},
             "editorial": {"visitas": 0, "cliques": 0, "por_materia": {},
                           "por_produto": {}, "por_loja": {}, "por_origem": {}}}
    for resumo in resumos:
        total["total"] += int(resumo.get("total") or 0)
        total["visitas"] += int(resumo.get("visitas") or 0)
        for campo in ("por_canal", "por_fonte", "por_oferta", "por_origem", "cupons_por_canal"):
            for chave, valor in (resumo.get(campo) or {}).items():
                total[campo][chave] = total[campo].get(chave, 0) + int(valor or 0)
        for fonte, canais in (resumo.get("por_fonte_canal") or {}).items():
            destino = total["por_fonte_canal"].setdefault(fonte, {})
            for canal, quantidade in canais.items():
                destino[canal] = destino.get(canal, 0) + int(quantidade or 0)
        editorial=total["editorial"]
        for campo in ("visitas", "cliques"):
            editorial[campo]+=int((resumo.get("editorial") or {}).get(campo) or 0)
        for campo in ("por_materia", "por_produto", "por_loja", "por_origem"):
            for chave,metricas in ((resumo.get("editorial") or {}).get(campo) or {}).items():
                destino=editorial[campo].setdefault(chave,{"visitas":0,"cliques":0})
                for tipo in ("visitas","cliques"):
                    destino[tipo]+=int(metricas.get(tipo) or 0)
                if metricas.get("product_name"):
                    destino["product_name"]=metricas["product_name"]
    return total


LOJAS = ("Amazon", "Mercado Livre", "Shopee", "AliExpress")


def _cliques_marketplaces(resumo):
    """Resume cliques por loja e os canais conhecidos.

    Amazon e Mercado Livre aparecem sempre: não têm vendas no relatório, então
    o clique é o único sinal delas. Shopee e AliExpress só quando houve clique.
    """
    if not resumo:
        return []
    linhas = []
    por_fonte = resumo.get("por_fonte") or {}
    por_fonte_canal = resumo.get("por_fonte_canal") or {}
    for fonte in LOJAS:
        quantidade = int(por_fonte.get(fonte) or 0)
        if not quantidade and fonte in ("Shopee", "AliExpress"):
            continue
        canais = por_fonte_canal.get(fonte) or {}
        detalhe = " · ".join(
            f"{canal} {qtd}" for canal, qtd in sorted(canais.items()) if qtd
        )
        linhas.append(f"{fonte}: {quantidade}" + (f" ({detalhe})" if detalhe else ""))
    return linhas


def _eficiencia_lojas(cliques, posts):
    """Compara, por loja, cliques por post e fatia dos cliques com a meta."""
    if not cliques or not posts:
        return []
    por_fonte = cliques.get("por_fonte") or {}
    lojas = [f for f in LOJAS if posts.get(f) or por_fonte.get(f)]
    total_cliques = sum(int(por_fonte.get(f) or 0) for f in lojas)
    soma_metas = sum(config.percentual_loja(f) for f in lojas)
    if not lojas or not total_cliques:
        return []
    linhas = []
    for fonte in lojas:
        qtd_posts = int(posts.get(fonte) or 0)
        qtd_cliques = int(por_fonte.get(fonte) or 0)
        por_post = _numero(qtd_cliques / qtd_posts) if qtd_posts else "-"
        fatia = 100 * qtd_cliques / total_cliques
        meta = 100 * config.percentual_loja(fonte) / soma_metas if soma_metas else 0
        linhas.append(f"{fonte}: {qtd_posts} posts · {qtd_cliques} cliques · "
                      f"{por_post}/post · {fatia:.0f}% dos cliques (meta {meta:.0f}%)")
    return linhas


def _enriquecer_com_historico(conversoes):
    produtos = conversoes.get("produtos") or []
    metadados = store.metadados_ofertas(p.get("oferta_id") for p in produtos)
    if not conversoes.get("por_faixa_preco"):
        for produto in produtos:
            meta = metadados.get(produto.get("oferta_id"), {})
            if meta.get("preco") is not None:
                desempenho.somar(conversoes["por_faixa_preco"],
                                  desempenho.faixa_preco(meta["preco"]),
                                  produto.get("quantidade", 1))
    if not conversoes.get("por_faixa_desconto"):
        for produto in produtos:
            meta = metadados.get(produto.get("oferta_id"), {})
            if meta.get("desconto") is not None:
                desempenho.somar(conversoes["por_faixa_desconto"],
                                  desempenho.faixa_desconto(meta["desconto"]),
                                  produto.get("quantidade", 1))


def _valor_moeda(moeda, valor):
    simbolos = {"BRL": "R$", "USD": "US$", "EUR": "€"}
    return f"{simbolos.get(moeda, moeda)} {_numero(valor)}"


def _tracking(resumo):
    itens = resumo.get("por_tracking") or {}
    return " · ".join(f"{nome}: {qtd}" for nome, qtd in sorted(itens.items()))


def _destaques(resumo, fonte):
    """Só os sinais úteis para decidir o que publicar a seguir."""
    if not resumo:
        return []
    linhas = []
    produtos = resumo.get("produtos") or []
    if produtos:
        linhas.append("Produtos: " + "; ".join(
            f"{str(item.get('nome') or 'Produto')[:38]} ({item.get('quantidade', 0)})"
            for item in produtos[:2]
        ))
    for titulo, chave in (("Horários", "por_hora"), ("Categorias", "por_categoria"),
                          ("Preço", "por_faixa_preco"), ("Desconto", "por_faixa_desconto")):
        itens = _top(resumo.get(chave), 2)
        if itens:
            linhas.append(titulo + ": " + ", ".join(f"{nome} {qtd}" for nome, qtd in itens))
    return [f"{fonte} — {linha}" for linha in linhas]


def _vencedora_ab(testes, minimo_posts=30):
    """Indica uma variante só com amostra mínima e vantagem clara de conversão."""
    if len(testes) != 2 or any(t.get("posts", 0) < minimo_posts for t in testes):
        return ""
    taxas = sorted(((t.get("conversoes", 0) / t["posts"], t) for t in testes),
                   key=lambda par: par[0], reverse=True)
    (melhor, vencedor), (pior, perdedor) = taxas
    diferenca = vencedor.get("conversoes", 0) - perdedor.get("conversoes", 0)
    if melhor <= 0 or melhor < pior * 1.5 or diferenca < 5:
        return ""
    return (f"Variante {vencedor['variante']} converte mais "
            f"({100 * melhor:.1f}% vs {100 * pior:.1f}% por post). "
            "Considere mantê-la e encerrar o teste.")


_ROTULOS_FALHA = {"bloqueio": "bloqueio da loja", "pagina_mudou": "página mudou",
                  "conexao": "sem conexão", "erro": "erro"}


def linhas_saude_fontes(saude):
    """Uma linha por loja: rodadas lidas com sucesso e o motivo das falhas."""
    linhas = []
    for fonte, item in sorted((saude or {}).items()):
        falhas = sum(item["falhas"].values())
        total = item["ok"] + falhas
        if not total:
            continue
        icone = "✅" if not falhas else "⚠️" if item["ok"] >= falhas else "❌"
        texto = f"{icone} {fonte}: {item['ok']}/{total} rodadas"
        if falhas:
            texto += " · " + " · ".join(
                f"{_ROTULOS_FALHA.get(motivo, motivo)} {qtd}"
                for motivo, qtd in sorted(item["falhas"].items(), key=lambda par: -par[1]))
        linhas.append(texto)
    return linhas


def alertas_saude_fontes(saude):
    alertas = []
    for fonte, item in sorted((saude or {}).items()):
        falhas = sum(item["falhas"].values())
        total = item["ok"] + falhas
        if total >= 4 and item["ok"] < total / 2:
            principal = max(item["falhas"], key=item["falhas"].get)
            dica = (" — o formato da página mudou e o bot precisa de ajuste"
                    if principal == "pagina_mudou" else "")
            alertas.append(f"{fonte} funcionou em só {item['ok']} de {total} rodadas"
                           f" ({_ROTULOS_FALHA.get(principal, principal)}){dica}")
    return alertas


_ROTULOS_DESCARTE = {"robo": "robô", "pais": "fora do BR", "repetido": "repetido",
                     "limite": "limite de acessos", "metodo": "robô",
                     "sem_segredo": "sem segredo", "vazio": "robô"}


def linha_descartes(cliques_links_dia):
    """Cliques contados e acessos descartados pelo contador dos links curtos."""
    if cliques_links_dia is None:
        return None
    descartados = cliques_links_dia.get("descartados") or {}
    grupos, robos = {}, {}
    for motivo, qtd in descartados.items():
        tipo, _, detalhe = str(motivo).partition(":")
        rotulo = _ROTULOS_DESCARTE.get(tipo, tipo.replace("_", " "))
        grupos[rotulo] = grupos.get(rotulo, 0) + int(qtd)
        if tipo == "robo" and detalhe:
            robos[detalhe] = robos.get(detalhe, 0) + int(qtd)
    texto = f"🔗 Links: {int(cliques_links_dia.get('total') or 0)} cliques contados"
    if grupos:
        texto += f" · {sum(grupos.values())} descartados (" + ", ".join(
            f"{nome} {qtd}" for nome, qtd in sorted(grupos.items(), key=lambda par: (-par[1], par[0]))) + ")"
        if robos:
            texto += " · robôs: " + ", ".join(f"{nome} {qtd}" for nome, qtd in _top(robos, 3))
    return texto


def linha_extensao(resumo):
    if not resumo or not (resumo.get("horas_com_leitura") or resumo.get("ultimo_ok")):
        return None
    texto = (f"🧩 Extensão ML: leu em {resumo['horas_com_leitura']} de {resumo['horas']} h"
             f" · {resumo['horas_sem_leitura']} h sem leitura")
    if resumo.get("verificacao"):
        texto += f" · verificação pedida {resumo['verificacao']}x"
    return texto


def linha_sem_cota(momento):
    if not momento:
        return None
    hora = datetime.fromtimestamp(float(momento), _FUSO).strftime("%Hh%M")
    return f"📵 Buffer sem cota a partir das {hora}: o X parou até a cota renovar"



def linha_reserva(quantidade):
    if not quantidade:
        return None
    return (f"🛟 Shopee pela reserva: {quantidade} oferta(s) com queda real, "
            "postadas com a busca da API fora")

def linha_reels(quantidade):
    if not quantidade:
        return None
    return f"🎬 Reels publicados: {quantidade} (Instagram e Facebook contam separados)"


def linha_carrossel(quantidade):
    if not quantidade:
        return None
    return f"🖼 Carrosséis publicados: {quantidade} (Instagram e Facebook contam separados)"


def linha_selos(eventos):
    selos = (eventos or {}).get("selos") or {}
    if not selos:
        return None
    return (f"🏷 Selos (ofertas candidatas): {selos.get('abaixo_normal', 0)} abaixo do preço normal"
            f" · {selos.get('desconto_inflado', 0)} com desconto inflado (de/por escondido)")


def linhas_landing(resumo):
    """Funil da landing page por versão e o saldo de membros do canal."""
    if not resumo:
        return []
    linhas = []
    ativas = [(v, item) for v, item in sorted(resumo.get("versoes", {}).items())
              if item.get("visitas") or item.get("entradas")]
    if ativas:
        linhas.append("📣 Landing: " + " · ".join(
            f"{v.upper()} {item['visitas']}→{item['cliques']}→{item['entradas']}" for v, item in ativas)
            + " (visitas→cliques→entradas)")
    if resumo.get("entradas_canal") or resumo.get("saidas_canal"):
        linhas.append(f"👥 Canal: +{resumo['entradas_canal']} entradas · −{resumo['saidas_canal']} saídas")
    return linhas


_rede = painel.rede


def placar_redes(cliques, posts_por_fonte_canal, minimo_posts=20):
    """Por rede: posts, cliques de pessoas e cliques a cada 100 posts (7 dias).

    Os cliques são os do redirecionador e do site, que descartam robôs; o painel
    da Amazon conta também as leituras automáticas dos links.
    """
    posts = {}
    for canais in (posts_por_fonte_canal or {}).values():
        for canal, qtd in (canais or {}).items():
            rede = _rede(canal)
            if rede and rede != "Site":
                posts[rede] = posts.get(rede, 0) + int(qtd or 0)
    por_clique, visitas = {}, {}
    for canal, qtd in ((cliques or {}).get("por_canal") or {}).items():
        rede = _rede(canal)
        if rede and rede != "Site":
            por_clique[rede] = por_clique.get(rede, 0) + int(qtd or 0)
    for origem, qtd in ((cliques or {}).get("por_origem") or {}).items():
        rede = _rede(origem)
        if rede and rede != "Site":
            visitas[rede] = visitas.get(rede, 0) + int(qtd or 0)
    redes = set(posts) | set(por_clique)
    if not redes:
        return []

    def taxa(rede):
        return 100 * por_clique.get(rede, 0) / posts[rede] if posts.get(rede) else 0

    linhas = []
    for rede in sorted(redes, key=lambda r: (-taxa(r), -por_clique.get(r, 0), r)):
        qtd_posts, qtd_cliques = posts.get(rede, 0), por_clique.get(rede, 0)
        linha = f"{rede}: {qtd_posts} posts · {qtd_cliques} cliques"
        if qtd_posts:
            linha += f" · {_numero(taxa(rede))} a cada 100 posts"
        if visitas.get(rede):
            linha += f" · {visitas[rede]} visitas ao site"
        if qtd_posts >= minimo_posts and not qtd_cliques and not visitas.get(rede):
            linha = "⚠️ " + linha + " · nenhum retorno: vale pausar?"
        linhas.append(linha)
    return linhas


def placar_cupons(cliques, posts_por_canal):
    """Os mesmos números, só dos cupons, para comparar com as ofertas da rede.

    O Telegram fica de fora: lá o cupom sai no canal próprio, com link direto.
    """
    por_clique, posts = {}, {}
    for destino, origem in ((por_clique, (cliques or {}).get("cupons_por_canal")), (posts, posts_por_canal)):
        for canal, qtd in (origem or {}).items():
            rede = _rede(canal)
            if rede and rede not in ("Site", "Telegram"):
                destino[rede] = destino.get(rede, 0) + int(qtd or 0)
    linhas = []
    for rede in sorted(set(posts) | set(por_clique), key=lambda r: (-por_clique.get(r, 0), r)):
        qtd_posts, qtd_cliques = posts.get(rede, 0), por_clique.get(rede, 0)
        linha = f"🎟 Cupons no {rede}: " + (f"{qtd_posts} posts · " if qtd_posts else "") + f"{qtd_cliques} cliques"
        if qtd_posts:
            linha += f" · {_numero(100 * qtd_cliques / qtd_posts)} a cada 100 posts"
        linhas.append(linha)
    return linhas


FAIXAS_HORARIO = ((6, 9), (9, 12), (12, 15), (15, 18), (18, 21), (21, 24), (0, 6))


def linhas_horario(por_hora_post, minimo_links=10):
    """Cliques a cada 100 posts, pela faixa de horário do post (Brasília)."""
    if not por_hora_post:
        return []
    faixas = []
    for inicio, fim in FAIXAS_HORARIO:
        links = sum(int((por_hora_post.get(h) or {}).get("links") or 0) for h in range(inicio, fim))
        cliques = sum(int((por_hora_post.get(h) or {}).get("cliques") or 0) for h in range(inicio, fim))
        if links:
            faixas.append((f"{inicio:02d}–{fim:02d}h", links, cliques))
    if not faixas:
        return []
    linhas = [f"{nome}: {links} posts · {cliques} cliques · "
              f"{_numero(100 * cliques / links)} a cada 100" for nome, links, cliques in faixas]
    validas = [f for f in faixas if f[1] >= minimo_links]
    if validas and any(c for _, _, c in validas):
        melhor = max(validas, key=lambda f: (f[2] / f[1], f[2]))
        pior = min(validas, key=lambda f: (f[2] / f[1], -f[1]))
        resumo = f"Melhor horário: {melhor[0]}"
        if pior is not melhor:
            resumo += f" · pior: {pior[0]}"
        linhas.append(resumo)
    return linhas

def alerta_cliques_zerados(cliques_links_dia, posts_dia, minimo_posts=10):
    """Dia com posts e nenhum clique nos links curtos é contagem quebrada.

    Aconteceu em 05/11/2026: o redirecionador foi publicado sem o segredo
    ABUSE_HASH_SECRET e parou de registrar cliques sem dar erro nenhum.
    """
    if cliques_links_dia is None or posts_dia < minimo_posts:
        return None
    if int(cliques_links_dia.get("total") or 0) > 0:
        return None
    return (f"Links curtos: 0 cliques ontem com {posts_dia} posts. O contador "
            "deve estar quebrado; confira o segredo ABUSE_HASH_SECRET do "
            "redirecionador (go.canaltabarato.com.br)")


def _caber_no_telegram(texto):
    if len(texto) <= 3900:
        return texto
    return texto[:3900].rsplit("\n", 1)[0] + "\n\n… detalhes extras omitidos para caber no Telegram."


def _texto(linhas, data, conversoes=None, conversoes_shopee=None,
           alertas=None, sem_conversao=None, cliques=None, tendencias=None,
           testes_ab=None, eventos=None, diario_ali=None, diario_shopee=None,
           cliques_dia=None, saude=None, posts_7d=None, funcionamento=None,
           placar=None, horarios=None, cortar=True, sem_confirmacao=None):
    """Relatório curto, em blocos estáveis, para leitura rápida no Telegram."""
    sem_confirmacao = sem_confirmacao or {}
    sucessos = sum(qtd for _, ok, _, qtd in linhas if ok)
    falhas = sum(qtd for _, ok, _, qtd in linhas if not ok)
    por_loja, por_canal = {}, {}
    for canal, ok, fonte, qtd in linhas:
        if ok:
            por_loja[fonte or "Desconhecida"] = por_loja.get(fonte or "Desconhecida", 0) + qtd
            por_canal[canal] = por_canal.get(canal, 0) + qtd

    vendas_dia = {}
    for fonte, resumo, campos in (
        ("AliExpress", diario_ali, ("pagos", "confirmados")),
        ("Shopee", diario_shopee, ("pendentes", "concluidas")),
    ):
        vendas_dia[fonte] = (sum(int(resumo.get(campo, 0)) for campo in campos)
                             if resumo is not None else None)
    disponiveis = [v for v in vendas_dia.values() if v is not None]
    total_vendas = (str(sum(disponiveis)) if disponiveis else "indisponível")
    if disponiveis and len(disponiveis) < len(vendas_dia):
        total_vendas += " (parcial)"
    total_cliques = str(cliques_dia["total"]) if cliques_dia is not None else "indisponível"
    total_visitas = (str(cliques_dia.get("visitas", 0))
                     if cliques_dia is not None else "indisponível")
    cliques_lojas_dia = _cliques_marketplaces(cliques_dia)
    blocos = [f"📊 RELATÓRIO DIÁRIO · {data}", "━━━━━━━━━━━━━━",
              "📈 RESULTADOS DE ONTEM · 00h–23h59",
              f"👁 Visitas no site: {total_visitas}",
              f"🔗 Cliques: {total_cliques} (saídas para lojas)",
              f"🛒 Vendas: {total_vendas} (Shopee + AliExpress)",
              " · ".join(f"{fonte}: {valor if valor is not None else 'indisponível'}"
                         for fonte, valor in vendas_dia.items()),
              "Amazon e Mercado Livre: vendas não incluídas (painéis sem API de relatório).",
              "Vendas = conversões válidas; inclui pendentes, exclui canceladas.",
              "", "📮 OPERAÇÃO DE ONTEM",
              f"✅ {sucessos} entregas · ⚠️ {falhas} falhas"]
    if sem_confirmacao:
        blocos.append("❔ Sem confirmação: " + " · ".join(
            f"{canal} {qtd}" for canal, qtd in sorted(sem_confirmacao.items()))
            + " (a rede não respondeu; pode estar no ar)")
    if cliques_lojas_dia:
        blocos.insert(6, "Cliques por loja: " + " · ".join(cliques_lojas_dia))
        blocos.insert(7, "Mercado Livre: só cliques do site; os das redes ficam no painel de afiliados.")
    if por_canal:
        blocos.append("Canais: " + " · ".join(f"{nome} {qtd}" for nome, qtd in sorted(por_canal.items())))
    if por_loja:
        blocos.append("Lojas: " + " · ".join(f"{nome} {qtd}" for nome, qtd in sorted(por_loja.items())))
    eventos = eventos or {}
    tipos = eventos.get("por_tipo") or {}
    rejeicoes = eventos.get("rejeicoes") or {}
    fallbacks = eventos.get("fallbacks") or {}
    if tipos or rejeicoes or fallbacks:
        blocos.extend(["", "🧭 DIAGNÓSTICO"])
        if tipos.get("ofertas_recebidas") is not None:
            blocos.append(
                f"Ofertas: {tipos.get('ofertas_recebidas', 0)} recebidas · "
                f"{tipos.get('ofertas_elegiveis', 0)} elegíveis · "
                f"{tipos.get('ofertas_rejeitadas', 0)} rejeitadas"
            )
        if rejeicoes:
            blocos.append("Filtros: " + " · ".join(
                f"{motivo.replace('_', ' ')} {qtd}"
                for motivo, qtd in sorted(rejeicoes.items(), key=lambda item: (-item[1], item[0]))[:5]
            ))
        if fallbacks:
            rotulos_fallback = {
                "telegram_foto_para_texto": "Telegram foto→texto",
                "bluesky_imagem_ausente": "Bluesky sem imagem",
                "bluesky_imagem_seguranca": "Bluesky imagem bloqueada",
                "bluesky_imagem_download": "Bluesky falha na imagem",
                "bluesky_imagem_indisponivel": "Bluesky imagem indisponível",
            }
            blocos.append("Alternativas usadas: " + " · ".join(
                f"{rotulos_fallback.get(motivo, motivo.replace('_', ' '))} {qtd}"
                for motivo, qtd in sorted(fallbacks.items())
            ))
        falhas_canal = {canal: qtd - sem_confirmacao.get(canal, 0)
                        for canal, qtd in (eventos.get("falhas_por_canal") or {}).items()
                        if qtd > sem_confirmacao.get(canal, 0)}
        if falhas_canal:
            blocos.append("Falhas: " + " · ".join(
                f"{canal} {qtd}" for canal, qtd in sorted(falhas_canal.items())
            ))

    linhas_saude = linhas_saude_fontes(saude)
    if linhas_saude:
        blocos.extend(["", "🩺 SAÚDE DAS LOJAS · ONTEM"])
        blocos.extend(linhas_saude)
    funcionamento = [linha for linha in (funcionamento or []) if linha]
    if funcionamento:
        blocos.extend(["", "⚙️ FUNCIONAMENTO · ONTEM"])
        blocos.extend(funcionamento)

    if placar or horarios:
        blocos.extend(["", "🏁 PLACAR DAS REDES · 7 DIAS"])
        blocos.extend(f"• {linha}" for linha in placar or [])
    if horarios:
        blocos.append("Por horário do post (links curtos):")
        blocos.extend(f"• {linha}" for linha in horarios)
    if placar or horarios:
        blocos.append("(Cliques de pessoas; robôs ficam de fora. Vendas por rede "
                      "não aparecem: a Amazon esconde volumes baixos.)")

    blocos.extend(["", "💰 RESULTADO · ÚLTIMOS 7 DIAS"])
    if conversoes_shopee:
        blocos.extend([
            "🛍 Shopee",
            f"✅ {conversoes_shopee['concluidas']} concluídas · ⏳ {conversoes_shopee['pendentes']} pendentes · ❌ {conversoes_shopee['canceladas']} canceladas",
            f"Comissão: R$ {_numero(conversoes_shopee['comissao_estimada'])} estimada · R$ {_numero(conversoes_shopee['comissao_liquida'])} líquida",
        ])
        tracking = _tracking(conversoes_shopee)
        if tracking:
            blocos.append("Por canal: " + tracking)
        if conversoes_shopee.get("comissao_por_tracking"):
            blocos.append("Comissão por canal: " + " · ".join(
                f"{canal} R$ {_numero(valor)}" for canal, valor in sorted(conversoes_shopee["comissao_por_tracking"].items())
            ))
    if conversoes:
        blocos.extend([
            "🛒 AliExpress",
            f"✅ {conversoes['confirmados']} confirmados · ⏳ {conversoes['pagos']} pagos · ❌ {conversoes['invalidos']} inválidos",
        ])
        if conversoes.get("comissoes"):
            blocos.append("Comissão: " + " · ".join(
                _valor_moeda(moeda, valor) for moeda, valor in sorted(conversoes["comissoes"].items())
            ))
        tracking = _tracking(conversoes)
        if tracking:
            blocos.append("Por canal: " + tracking)
        for canal, moedas in sorted(conversoes.get("comissoes_por_tracking", {}).items()):
            blocos.append(f"Comissão {canal}: " + " · ".join(
                _valor_moeda(moeda, valor) for moeda, valor in sorted(moedas.items())
            ))
    if not conversoes and not conversoes_shopee:
        blocos.append("Dados de conversão indisponíveis hoje.")

    destaques = _destaques(conversoes_shopee, "Shopee") + _destaques(conversoes, "AliExpress")
    if destaques:
        blocos.extend(["", "✨ DESTAQUES"])
        blocos.extend(f"• {item}" for item in destaques[:6])

    if cliques:
        blocos.extend(["", f"🔗 CLIQUES · {cliques['total']} nos últimos 7 dias"])
        cliques_lojas = _cliques_marketplaces(cliques)
        if cliques_lojas:
            blocos.append("Por loja: " + " · ".join(cliques_lojas))
        eficiencia = _eficiencia_lojas(cliques, posts_7d)
        if eficiencia:
            blocos.append("Cliques por post, por loja:")
            blocos.extend(f"• {linha}" for linha in eficiencia)
            if "Mercado Livre" in " ".join(eficiencia):
                blocos.append("(Mercado Livre conta só os cliques do site.)")
        if cliques.get("por_canal"):
            blocos.append("Por canal: " + " · ".join(
                f"{nome} {qtd}" for nome, qtd in sorted(cliques["por_canal"].items())
            ))
        if cliques.get("por_origem"):
            blocos.append("Origem das visitas: " + " · ".join(
                f"{nome} {qtd}" for nome, qtd in sorted(cliques["por_origem"].items())
            ))
        if cliques.get("por_produto"):
            blocos.append("Mais clicados: " + "; ".join(
                f"{str(nome)[:38]} ({qtd})" for nome, qtd in _top(cliques["por_produto"], 2)
            ))
        if cliques.get("somente_cliques"):
            blocos.append("Sem conversão: " + "; ".join(
                f"{str(nome)[:38]} ({qtd})" for nome, qtd in cliques["somente_cliques"][:2]
            ))
        blocos.extend(_resumo_editorial(cliques,2))

    atencao = list(alertas or [])
    if sem_conversao:
        atencao.append("Sem conversão: " + "; ".join(
            f"{fonte} — {str(titulo)[:36]}" for _, fonte, titulo in sem_conversao[:2]
        ))
    if atencao:
        blocos.extend(["", "⚠️ ATENÇÃO"])
        blocos.extend(f"• {item}" for item in atencao[:4])

    linhas_tendencia = []
    for fonte, periodos in sorted((tendencias or {}).items()):
        atual, anterior = periodos.get("atual", {}), periodos.get("anterior", {})
        if not atual.get("dias"):
            continue
        taxa = 100 * atual.get("conversoes", 0) / atual.get("posts", 1) if atual.get("posts") else 0
        texto = f"{fonte}: {atual.get('posts', 0)} posts · {atual.get('conversoes', 0)} conversões · {taxa:.1f}%"
        if anterior.get("dias"):
            texto += f" (antes: {anterior.get('conversoes', 0)})"
        linhas_tendencia.append(texto)
    if linhas_tendencia:
        blocos.extend(["", "📈 TENDÊNCIA SEMANAL"])
        blocos.extend(f"• {item}" for item in linhas_tendencia[:3])

    testes_validos = [item for item in (testes_ab or []) if item.get("posts", 0) >= 10]
    if testes_validos:
        blocos.extend(["", "🧪 TESTE A/B · 30 DIAS"])
        blocos.extend(
            f"• {item['variante']}: {item['posts']} posts · {item['conversoes']} conversões · comissão R$ {_numero(item['comissao'])}"
            for item in sorted(testes_validos, key=lambda item: item["variante"])
        )
        vencedora = _vencedora_ab(testes_validos)
        if vencedora:
            blocos.append(f"➡️ {vencedora}")

    texto = "\n".join(blocos)
    return _caber_no_telegram(texto) if cortar else texto


def _enviar_ao_painel(dia, texto, conversoes, cliques, cliques_links, alertas,
                      diarios, parcial=False):
    """Manda o dia ao painel e devolve o texto do Telegram.

    Com o painel no ar, o Telegram recebe só o resumo com o link; se o painel
    falhar, o relatório completo sai no Telegram como antes.
    """
    if not site_publisher.esta_configurado():
        return _caber_no_telegram(texto)
    configuradas = {"Shopee": shopee.esta_configurada(),
                    "AliExpress": aliexpress.esta_configurada()}
    try:
        dados = painel.montar(
            dia, cliques=cliques, horas=(cliques_links or {}).get("por_hora_post"),
            descartados=(cliques_links or {}).get("descartados"),
            vendas={fonte: painel.vendas_loja(fonte, resumo)
                    for fonte, resumo in diarios.items() if configuradas[fonte]},
            produtos=diarios, alertas=alertas, parcial=parcial)
    except Exception as erro:
        print(f"⚠️ Resumo do painel não montado: {seguranca.redigir_segredos(erro)}")
        return _caber_no_telegram(texto)
    if not painel.publicar(dia, dados, texto):
        return _caber_no_telegram(texto)
    try:
        moedas = list((conversoes or {}).get("comissoes") or {})
        painel.completar_historico(dia, _somar_cliques,
                                   moedas[0] if len(moedas) == 1 else "USD")
    except Exception as erro:
        print(f"⚠️ Histórico do painel fica para o próximo relatório: "
              f"{seguranca.redigir_segredos(erro)}")
    return painel.texto_curto(dia, dados, site_publisher.link_painel())


TENTATIVAS_PAINEL = 3


def atualizar_painel_se_devido(agora=None):
    """Uma vez por dia, leva o relatório de ontem ao painel sem mandar nada no
    Telegram: o painel não depende de alguém pedir o relatório."""
    agora = agora or datetime.now()
    if (not site_publisher.esta_configurado()
            or (agora.hour, agora.minute) < (config.RELATORIO_HORA, config.RELATORIO_MINUTO)):
        return False
    ontem = (agora - timedelta(days=1)).date().isoformat()
    if (store._estado("painel_ultimo") or "") >= ontem:
        return False
    dia, _, feitas = str(store._estado("painel_tentativas") or "").partition(":")
    feitas = int(feitas) if dia == ontem and feitas.isdigit() else 0
    if feitas >= TENTATIVAS_PAINEL:
        return False
    store._definir_estado("painel_tentativas", f"{ontem}:{feitas + 1}")
    return enviar_se_devido(agora, so_painel=True)


def enviar_se_devido(agora=None, forcar=False, so_painel=False):
    agora = agora or datetime.now()
    if not so_painel and (not config.TELEGRAM_ADMIN_ID or not config.TELEGRAM_BOT_TOKEN):
        return False
    if (not forcar and
            (agora.hour, agora.minute) <
            (config.RELATORIO_HORA, config.RELATORIO_MINUTO)):
        return False
    ontem = (agora - timedelta(days=1)).date()
    chave = ontem.isoformat()
    if not forcar and not so_painel and store.relatorio_enviado(chave):
        return False
    inicio = datetime.combine(ontem, datetime.min.time()).timestamp()
    fim = inicio + 86400
    conversoes = None
    conversoes_shopee = None
    diario_ali = None
    diario_shopee = None
    inicio_7d = agora - timedelta(days=7)
    if aliexpress.esta_configurada():
        try:
            conversoes = aliexpress.resumo_conversoes(inicio_7d, agora)
            _enriquecer_com_historico(conversoes)
            store.salvar_desempenho("AliExpress", conversoes.get("produtos"))
            try:
                diario_ali = aliexpress.resumo_conversoes(
                    datetime.fromtimestamp(inicio), datetime.fromtimestamp(fim)
                )
            except Exception as erro:
                print("⚠️ Serie diaria AliExpress indisponivel: "
                      f"{seguranca.redigir_segredos(erro)}")
        except Exception as erro:
            print("⚠️ Conversoes AliExpress indisponiveis: "
                  f"{seguranca.redigir_segredos(erro)}")
    if shopee.esta_configurada():
        try:
            conversoes_shopee = shopee.resumo_conversoes(inicio_7d, agora)
            _enriquecer_com_historico(conversoes_shopee)
            store.salvar_desempenho("Shopee", conversoes_shopee.get("produtos"))
            try:
                diario_shopee = shopee.resumo_conversoes(
                    datetime.fromtimestamp(inicio), datetime.fromtimestamp(fim)
                )
            except Exception as erro:
                print("⚠️ Serie diaria Shopee indisponivel: "
                      f"{seguranca.redigir_segredos(erro)}")
        except Exception as erro:
            print("⚠️ Conversoes Shopee indisponiveis: "
                  f"{seguranca.redigir_segredos(erro)}")
    publicacoes = store.publicacoes_por_fonte(inicio_7d.timestamp(), agora.timestamp())
    validas = {
        "AliExpress": ((conversoes or {}).get("pagos", 0)
                       + (conversoes or {}).get("confirmados", 0)),
        "Shopee": ((conversoes_shopee or {}).get("pendentes", 0)
                   + (conversoes_shopee or {}).get("concluidas", 0)),
    }
    alertas = [
        f"{fonte}: {qtd} posts em 7 dias e nenhuma conversao"
        for fonte, qtd in sorted(publicacoes.items())
        if qtd >= config.RELATORIO_ALERTA_MIN_POSTS and not validas.get(fonte, 0)
    ]
    eventos = store.resumo_eventos(inicio, fim)
    saude = store.saude_fontes(inicio, fim)
    alertas = alertas_saude_fontes(saude) + alertas
    if eventos.get("imagens_omitidas", 0) >= 3:
        alertas.append(
            f"Bluesky: {eventos['imagens_omitidas']} posts saíram sem imagem"
        )
    for loja, estoque in sorted(store.estoque_listas().items()):
        if estoque["ineditas"] <= config.ESTOQUE_LISTA_ALERTA:
            alertas.append(
                f"Lista {loja}: só {estoque['ineditas']} produto(s) inédito(s) "
                f"de {estoque['total']}; adicione itens novos"
            )
    for canal in ("Telegram", "Bluesky", "Facebook", "X", "Instagram Stories", "Site"):
        falhas = store.falhas_consecutivas(canal)
        if falhas >= config.FALHAS_CONSECUTIVAS_ALERTA:
            alertas.append(f"{canal}: {falhas} entregas consecutivas falharam")
    ids_convertidos = {
        p.get("oferta_id")
        for resumo in (conversoes, conversoes_shopee) if resumo
        for p in resumo.get("produtos") or []
    }
    sem_conversao = store.ofertas_sem_conversao(
        inicio_7d.timestamp(), ids_convertidos
    )
    cliques_resumos, cliques_dia_resumos = [], []
    cliques_links_dia = None
    links_7d = None
    provedores_cliques = []
    if shortlinks.esta_configurado():
        provedores_cliques.append(("links próprios", shortlinks))
    if site_publisher.esta_configurado():
        provedores_cliques.append(("site", site_publisher))
    for nome_provedor, provedor in provedores_cliques:
        try:
            resumo_dia = provedor.resumo_cliques(
                datetime.fromtimestamp(inicio), datetime.fromtimestamp(fim)
            )
            cliques_dia_resumos.append(resumo_dia)
            if provedor is shortlinks:
                cliques_links_dia = resumo_dia
        except Exception as erro:
            print(f"⚠️ Cliques de ontem ({nome_provedor}) indisponiveis: "
                  f"{seguranca.redigir_segredos(erro)}")
        try:
            resumo_7d = provedor.resumo_cliques(inicio_7d, agora)
            cliques_resumos.append(resumo_7d)
            if provedor is shortlinks:
                links_7d = resumo_7d
        except Exception as erro:
            print(f"⚠️ Cliques ({nome_provedor}) indisponiveis: "
                  f"{seguranca.redigir_segredos(erro)}")
    cliques = _somar_cliques(cliques_resumos) if cliques_resumos else None
    cliques_dia = (_somar_cliques(cliques_dia_resumos)
                   if cliques_dia_resumos else None)
    if cliques is not None:
        try:
            metas_cliques = store.metadados_ofertas(cliques["por_oferta"])
            cliques["por_produto"] = {
                (metas_cliques.get(oid, {}).get("titulo") or oid): qtd
                for oid, qtd in cliques["por_oferta"].items()
            }
            cliques["somente_cliques"] = sorted((
                (metas_cliques.get(oid, {}).get("titulo") or oid, qtd)
                for oid, qtd in cliques["por_oferta"].items()
                if oid not in ids_convertidos
            ), key=lambda item: (-item[1], item[0]))
        except Exception as erro:
            print("⚠️ Detalhes dos cliques indisponiveis: "
                  f"{seguranca.redigir_segredos(erro)}")

    publicacoes_dia = store.publicacoes_por_fonte(inicio, fim)
    alerta_cliques = alerta_cliques_zerados(
        cliques_links_dia, sum(publicacoes_dia.values()))
    if alerta_cliques:
        alertas.insert(0, alerta_cliques)
    publicacoes_dia_canal = store.publicacoes_por_fonte_canal(inicio, fim)
    for fonte, resumo_diario in (("AliExpress", diario_ali),
                                 ("Shopee", diario_shopee)):
        if resumo_diario is None:
            continue
        posts_canal = {
            str(canal).lower(): qtd
            for canal, qtd in publicacoes_dia_canal.get(fonte, {}).items()
        }
        store.salvar_metricas_diarias(
            chave, fonte, resumo_diario, posts_canal,
            posts_total=publicacoes_dia.get(fonte, 0)
        )
        store.salvar_experimentos_diarios(
            chave, fonte, resumo_diario.get("produtos"), inicio, fim
        )
    extensao = landing = None
    if site_publisher.esta_configurado():
        try:
            extensao = site_publisher.resumo_extensao_ml(inicio, fim)
        except Exception as erro:
            print("⚠️ Status da extensão do ML indisponível: "
                  f"{seguranca.redigir_segredos(erro)}")
        try:
            landing = site_publisher.resumo_landing(chave)
        except Exception as erro:
            print("⚠️ Funil da landing indisponível: "
                  f"{seguranca.redigir_segredos(erro)}")
    funcionamento = [linha_descartes(cliques_links_dia), linha_extensao(extensao),
                     linha_selos(eventos),
                     linha_reserva(store.posts_da_reserva(inicio, fim)),
                     linha_reels(store.reels_publicados(inicio, fim)),
                     linha_carrossel(store.carrosseis_publicados(inicio, fim)),
                     linha_sem_cota(store._estado(f"buffer_sem_cota:{chave}"))] + linhas_landing(landing)
    # Placar das redes: uma vez por semana, no relatório de segunda-feira.
    placar = (placar_redes(cliques, store.publicacoes_por_fonte_canal(
        inicio_7d.timestamp(), agora.timestamp()))
        + placar_cupons(cliques, store.cupons_por_canal(inicio_7d.timestamp(), agora.timestamp()))
        if forcar or agora.weekday() == 0 else None)
    horarios = (linhas_horario((links_7d or {}).get("por_hora_post"))
                if placar is not None else None)
    tendencias = store.tendencias_diarias(agora.date())
    testes_ab = store.resumo_experimentos(agora.date())
    texto = _texto(store.resumo_periodo(inicio, fim), ontem.strftime("%d/%m/%Y"),
                   conversoes, conversoes_shopee, alertas,
                   sem_conversao, cliques, tendencias, testes_ab,
                   eventos, diario_ali=diario_ali,
                   diario_shopee=diario_shopee,
                   cliques_dia=cliques_dia, saude=saude,
                   posts_7d=publicacoes,
                   funcionamento=funcionamento,
                   placar=placar, horarios=horarios, cortar=False,
                   sem_confirmacao=store.sem_confirmacao(inicio, fim))
    texto = _enviar_ao_painel(
        ontem, texto, conversoes, cliques_dia, cliques_links_dia, alertas,
        {"Shopee": diario_shopee, "AliExpress": diario_ali},
        parcial=len(cliques_dia_resumos) < len(provedores_cliques))
    if so_painel:
        return (store._estado("painel_ultimo") or "") >= chave
    url = f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/sendMessage"
    resposta = requests.post(url, json={
        "chat_id": config.TELEGRAM_ADMIN_ID, "text": texto,
        "disable_web_page_preview": True}, timeout=30)
    corpo = resposta.json()
    if not corpo.get("ok"):
        raise RuntimeError(f"Telegram recusou o relatório: {corpo}")
    store.marcar_relatorio_enviado(chave)
    return True
