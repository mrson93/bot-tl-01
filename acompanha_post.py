"""Acompanha por 3 dias cada oferta postada no Telegram.

Se o preço subir 5% ou mais, ou o produto acabar, o próprio post ganha um aviso
no topo, com o preço e a hora em que foi conferido. Voltou ao preço do post, o
aviso sai. A edição não notifica ninguém. Só os posts que o bot fez por
telegram_poster.postar: Bluesky, X e os posts do Botize ficam de fora.

De onde vem o preço de agora, sempre comparando a mesma coisa:
- Shopee e AliExpress: a API da loja, poucos produtos por rodada;
- Amazon: as listas da extensão e a página aberta por ela (conferencia.py);
- Mercado Livre: a lista, e só com o mesmo anúncio do post. A página do catálogo
  pode mostrar outro vendedor: dela só vale "não tem mais".
Sem leitura nova, o post fica como está.
"""
import json
import re
import time
from datetime import datetime
from urllib.parse import unquote
from zoneinfo import ZoneInfo

import aliexpress
import amazon
import conferencia
import config
import mercadolivre
import observabilidade
import seguranca
import shopee
import store
import telegram_poster

SUBIU = 0.05
MUDOU = 0.01                   # aviso no ar: diferença que vale trocar o preço dele
DUVIDOSO = 2                   # mais que o dobro pode ser outra variação
CONFIRMAR = 30 * 60            # "acabou" e preço duvidoso só com duas leituras
RELER_API = 4 * 3600
API_POR_RODADA = 8
FALHAS_SEGUIDAS = 3            # erros da loja que encerram a conferência da rodada
REPEDIR_PAGINA = 4 * 3600
PAGINAS_POR_RODADA = 3
MAX_RECUSAS = 3                # edição que o Telegram recusa
TEMPO_MAX = 60
_FUSO = ZoneInfo("America/Sao_Paulo")
_APIS = (shopee, aliexpress)


def ativo() -> bool:
    return config.AVISO_POST_DIAS > 0


def _condicao(oferta) -> str:
    """Do que o preço depende. Só se compara preço com a mesma condição."""
    return "+".join(nome for nome, campo in (("pix", "precoNoPix"), ("cupom", "precoComCupom"),
                                             ("prime", "exclusivoPrime")) if oferta.get(campo) is True)


def _anuncio(oferta) -> str:
    """No Mercado Livre, o anúncio (vendedor) que o link do post abre."""
    achado = re.search(r"item_id:(MLB\d+)", unquote(str(oferta.get("productUrl") or "")), re.I)
    return achado.group(1).upper() if achado else ""


def guardar(oferta: dict, enviado, agora=None) -> bool:
    """Lembra o post que acabou de sair. `enviado` é o que telegram_poster.postar devolve."""
    preco = float(oferta.get("price") or 0)
    if not ativo() or not isinstance(enviado, dict) or not enviado.get("mensagem") or preco <= 0:
        return False
    store.guardar_post_telegram({
        "mensagem_id": int(enviado["mensagem"]), "oferta_id": str(oferta["oferta_id"]),
        "fonte": str(oferta.get("fonte") or ""), "preco": preco, "condicao": _condicao(oferta),
        "anuncio": _anuncio(oferta), "pagina": int(bool(conferencia.conferivel(oferta))), "legenda": enviado["legenda"],
        "botoes": json.dumps(enviado["botoes"], ensure_ascii=False), "publicado_em": int(agora or time.time()),
    })
    return True


def _posts(agora) -> list:
    if not ativo():
        return []
    return [p for p in store.posts_telegram_desde(agora - config.AVISO_POST_DIAS * 86400)
            if p["recusas"] < MAX_RECUSAS]


# --- leituras -----------------------------------------------------------------
def _consultar(fonte, oid, agora):
    produto = fonte.consultar_produtos([oid]).get(oid)
    preco = float((produto or {}).get("price") or 0)
    if preco <= 0:
        return {"disponivel": False, "em": agora}
    # Anúncio com tamanhos ou cores: o preço é o da opção mais barata que sobrou.
    return {"disponivel": True, "preco": preco, "em": agora, "condicao": _condicao(produto),
            "opcoes": float(produto.get("priceMax") or 0) > preco * (1 + MUDOU)}


def _da_api(posts, agora) -> dict:
    leituras = {}
    for fonte in _APIS:
        meus = [p for p in posts if p["fonte"] == fonte.NOME]
        if not meus or not fonte.esta_configurada():
            continue
        vencidos = sorted((p for p in meus if agora - (p["lido_em"] or p["publicado_em"])
                           >= (CONFIRMAR if p["suspeita"] else RELER_API)),
                          key=lambda p: (not p["suspeita"], p["lido_em"] or p["publicado_em"]))
        ids = list(dict.fromkeys(p["oferta_id"] for p in vencidos))[:API_POR_RODADA]
        # Testemunha: se nenhum dos conferidos aparecer, um post que estava à
        # venda diz se foi o produto que sumiu ou a API que não respondeu.
        testemunha = next((p["oferta_id"] for p in reversed(meus)
                           if p["oferta_id"] not in ids and not p["suspeita"] and p["situacao"] != "acabou"), None)
        lidas, falhas = {}, 0
        for oid in ids + [testemunha]:
            if oid is None or falhas >= FALHAS_SEGUIDAS:
                break
            if oid == testemunha and (not lidas or any(l["disponivel"] for l in lidas.values())):
                break
            try:
                lidas[oid] = _consultar(fonte, oid, agora)
                falhas = 0
            except Exception as erro:
                falhas += 1
                print(f"   ⚠️  Post do Telegram sem conferência em {fonte.NOME}: {seguranca.redigir_segredos(erro)}")
        if any(l["disponivel"] for l in lidas.values()):
            leituras.update(lidas)
    return leituras


def _das_listas() -> dict:
    """O que a rodada já leu da Amazon e do Mercado Livre, sem nenhum acesso novo."""
    leituras = {}
    for oferta in amazon.vistas_na_rodada() + mercadolivre.vistas_na_rodada():
        em = float(oferta.get("_vistoEm") or oferta.get("_lidaEm") or 0)
        preco = float(oferta.get("price") or 0)
        if em > 0 and preco > 0:
            leituras.setdefault(oferta["oferta_id"], []).append(
                {"disponivel": True, "preco": preco, "em": em, "condicao": _condicao(oferta),
                 "anuncio": _anuncio(oferta)})
    return leituras


def _das_paginas() -> dict:
    return {oid: {"disponivel": bool(lida.get("disponivel")), "preco": float(lida.get("preco") or 0),
                  "em": float(lida.get("lido_em") or 0), "condicao": "", "pagina": True}
            for oid, lida in conferencia.leituras(3600).items()}


def _serve(post, leitura) -> bool:
    """A leitura é mais nova que o post e fala do mesmo preço que ele anunciou?"""
    if leitura["em"] <= max(post["publicado_em"], post["lido_em"] or 0):
        return False
    if not leitura["disponivel"]:
        return True
    if leitura["preco"] <= 0 or leitura["condicao"] != post["condicao"]:
        return False
    if post["fonte"] == mercadolivre.NOME:
        return bool(post["anuncio"]) and leitura.get("anuncio") == post["anuncio"]
    return True


# --- decisão e texto ----------------------------------------------------------
def avaliar(post, leitura) -> dict:
    """O que muda no post com esta leitura: campos para gravar; com "situacao", edita."""
    em, preco = int(leitura["em"]), leitura.get("preco") or 0
    if not leitura["disponivel"]:
        nova, certa = "acabou", False
    elif preco >= round(post["preco"] * (1 + SUBIU), 2):
        nova, certa = "subiu", preco <= post["preco"] * DUVIDOSO
    else:
        nova, certa = "", True
    if nova == post["situacao"] and (nova != "subiu" or
                                     abs(preco - post["preco_aviso"]) < post["preco_aviso"] * MUDOU):
        return {"lido_em": em, "suspeita": "", "suspeita_em": 0}
    if not certa:
        if post["suspeita"] != nova:
            return {"lido_em": em, "suspeita": nova, "suspeita_em": em}
        if em - post["suspeita_em"] < CONFIRMAR:
            return {}
    return {"lido_em": em, "suspeita": "", "suspeita_em": 0, "situacao": nova,
            "preco_aviso": preco if nova == "subiu" else None}


def aviso(post, situacao, leitura) -> str:
    hora = datetime.fromtimestamp(leitura["em"], _FUSO).strftime("%d/%m, às %Hh%M")
    loja = f"{telegram_poster._PREPOSICAO.get(post['fonte'], 'na')} {post['fonte']}"
    if situacao == "subiu":
        pix = " no Pix" if "pix" in post["condicao"].split("+") else ""
        desde = "a partir de " if leitura.get("opcoes") else ""
        return (f"⚠️ <b>O preço subiu depois deste post:</b> {desde}"
                f"R$ {telegram_poster._preco(leitura['preco'])}{pix} (conferido em {hora})")
    if situacao == "acabou":
        # A API não informa estoque, só deixa de devolver o produto.
        return (f"⛔ <b>Acabou {loja}</b> (conferido em {hora})" if leitura.get("pagina") else
                f"⛔ <b>Parece ter acabado:</b> não achamos mais este produto {loja} (conferido em {hora})")
    return ""


def _editar(post, mudanca, leitura) -> bool:
    topo = aviso(post, mudanca["situacao"], leitura)
    texto = f"{topo}\n\n{post['legenda']}" if topo else post["legenda"]
    try:
        telegram_poster.editar_oferta(post["mensagem_id"], texto, json.loads(post["botoes"]))
    except telegram_poster.PostNaoExiste:
        store.atualizar_post_telegram(post["mensagem_id"], recusas=MAX_RECUSAS)
        return False
    except Exception as erro:
        # Sem gravar a leitura: a próxima rodada tenta de novo.
        store.atualizar_post_telegram(post["mensagem_id"], recusas=post["recusas"] + 1)
        print(f"   ⚠️  Post do Telegram não editado: {seguranca.redigir_segredos(erro)}")
        return False
    store.atualizar_post_telegram(post["mensagem_id"], recusas=0, **mudanca)
    observabilidade.evento("post_avisado", oferta_id=post["oferta_id"], canal=telegram_poster.NOME,
                           fonte=post["fonte"], motivo=mudanca["situacao"] or "voltou")
    return True


def conferir(agora=None) -> int:
    """Fim da rodada: relê os posts dos últimos dias e edita os que mudaram."""
    agora, inicio = int(agora or time.time()), time.monotonic()
    posts = _posts(agora)
    if not posts:
        return 0
    listas, paginas, api = _das_listas(), _das_paginas(), _da_api(posts, agora)
    editados = 0
    for post in posts:
        oid = post["oferta_id"]
        candidatas = list(listas.get(oid, [])) + [l[oid] for l in (paginas, api) if oid in l]
        servem = [l for l in candidatas if _serve(post, l)]
        if not servem:
            continue
        leitura = max(servem, key=lambda l: l["em"])
        mudanca = avaliar(post, leitura)
        if "situacao" in mudanca:
            if time.monotonic() - inicio > TEMPO_MAX:
                break
            editados += _editar(post, mudanca, leitura)
        elif mudanca:
            store.atualizar_post_telegram(post["mensagem_id"], **mudanca)
    print(f"   📝 Posts do Telegram acompanhados: {len(posts)}; editados agora: {editados}.")
    return editados


def paginas_para_abrir(agora=None) -> list:
    """Posts da Amazon e do Mercado Livre que a extensão deve abrir: os sob suspeita primeiro."""
    agora = int(agora or time.time())
    vez = [p for p in _posts(agora) if p["pagina"] and "prime" not in p["condicao"].split("+")
           and agora - max(p["pedido_em"], p["lido_em"] or 0, p["publicado_em"])
           >= (CONFIRMAR if p["suspeita"] else REPEDIR_PAGINA)]
    vez.sort(key=lambda p: (not p["suspeita"], max(p["pedido_em"], p["publicado_em"])))
    ids = list(dict.fromkeys(p["oferta_id"] for p in vez))[:PAGINAS_POR_RODADA]
    for post in vez:
        if post["oferta_id"] in ids:
            store.atualizar_post_telegram(post["mensagem_id"], pedido_em=agora)
    return ids
