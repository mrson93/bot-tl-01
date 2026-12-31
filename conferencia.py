"""Preço e estoque conferidos ao vivo pela extensão, pouco antes do post.

No fim de cada rodada o bot avisa ao site quais ofertas devem sair em seguida
(pedir). A extensão abre esses produtos e, na rodada seguinte, aplicar() usa a
leitura. Sem leitura, ou com a extensão desligada, tudo segue como antes.
"""
import time

import config
import mercadolivre
import observabilidade
import seguranca
import site_publisher

VALIDADE_SEGUNDOS = 30 * 60
# Leitura da Amazon mais velha que isto espera a conferência, se a extensão
# estiver ativa; no máximo MAX_ESPERAS por rodada, para nunca faltar post.
PRECO_VELHO_SEGUNDOS = 60 * 60
MAX_ESPERAS = 5
_LIMITES = {"Amazon": 5, "Mercado Livre": 3}
_TOLERANCIA = 0.01
_memo = {"em": None, "leituras": {}}


def leituras(validade=VALIDADE_SEGUNDOS) -> dict:
    """{oferta_id: leitura} dos últimos 30 min; vazio se o site não responder."""
    if not config.CONFERENCIA_ATIVA or not site_publisher.esta_configurado():
        return {}
    if _memo["em"] is None or time.monotonic() - _memo["em"] > 120:
        try:
            lidas = site_publisher.ler_conferencia()
        except Exception as erro:
            print(f"   ⚠️  Conferência ao vivo indisponível: {seguranca.redigir_segredos(erro)}")
            lidas = {}
        _memo.update(em=time.monotonic(), leituras=lidas)
    limite = time.time() - validade
    return {oid: lida for oid, lida in _memo["leituras"].items()
            if float(lida.get("lido_em") or 0) >= limite}


def _com_condicoes_ao_vivo(oferta: dict, lida: dict) -> dict:
    """Pix e cupons como a página mostra agora, no lugar do que o cartão disse. Só
    com o preço igual: senão a página está com outro vendedor, e valem para ele."""
    if oferta.get("fonte") != "Mercado Livre":
        return oferta
    nova = dict(oferta)
    if "pix" in lida:
        nova["precoNoPix"] = lida["pix"] is True
        if nova["precoNoPix"]:
            nova.pop("precoAVista", None)
    if "com_cupom" in lida:
        nova["precoComCupom"] = lida["com_cupom"] is True
    if "cupom" in lida:
        nova.pop("cupomPagina", None)
        cupom = mercadolivre.cupom_da_pagina(lida["cupom"], nova.get("price"))
        if cupom:
            nova["cupomPagina"] = cupom
            print("   🎟 Cupom do anúncio conferido ao vivo.")
    return nova


def aplicar(oferta: dict):
    """(oferta com o preço da página, "") ou (None, motivo) se não deve sair."""
    lida = leituras().get(str(oferta.get("oferta_id") or ""))
    if not lida:
        return oferta, ""
    if not lida.get("disponivel"):
        return None, "esgotada_ao_vivo"
    preco, agora = float(oferta.get("price") or 0), float(lida.get("preco") or 0)
    if preco <= 0 or agora <= 0:
        return oferta, ""
    if abs(agora - preco) <= preco * _TOLERANCIA:
        print("   🔎 Preço conferido ao vivo: igual ao da lista.")
        observabilidade.evento("preco_ao_vivo", fonte=oferta.get("fonte"), motivo="igual")
        return _com_condicoes_ao_vivo(oferta, lida), ""
    if oferta.get("fonte") != "Amazon":
        # No Mercado Livre a página pode estar com outro vendedor: mais barato,
        # fica o preço da lista; mais caro, não sai agora.
        return (oferta, "") if agora < preco else (None, "preco_subiu_ao_vivo")
    if oferta.get("exclusivoPrime"):
        return oferta, ""   # a página pública não mostra o preço Prime
    original = float(oferta.get("precoOriginal") or 0)
    if not 0.5 <= agora / preco <= 1.5:
        return None, "preco_duvidoso_ao_vivo"
    if original and agora >= original:
        return None, "preco_subiu_ao_vivo"
    print(f"   🔎 Preço atualizado ao vivo: R$ {preco:.2f} → R$ {agora:.2f}.")
    observabilidade.evento("preco_ao_vivo", fonte="Amazon", motivo="atualizado")
    nova = {**oferta, "price": agora}
    if original:
        nova["priceDiscountRate"] = int((1 - agora / original) * 100)
    if agora > preco:
        nova.pop("menorPrecoLojaDias", None)
    return nova, ""


def deve_esperar(oferta: dict, esperas: int) -> bool:
    """Preço antigo da Amazon sem conferência: melhor ir para a próxima oferta."""
    lida_em = float(oferta.get("_lidaEm") or 0)
    if (oferta.get("fonte") != "Amazon" or oferta.get("_motivo") == "canal_pendente"
            or not lida_em or time.time() - lida_em <= PRECO_VELHO_SEGUNDOS or esperas >= MAX_ESPERAS):
        return False
    lidas = leituras()
    return bool(lidas) and str(oferta.get("oferta_id")) not in lidas


def conferivel(oferta) -> bool:
    fonte, oid = oferta.get("fonte"), str(oferta.get("oferta_id") or "")
    if fonte == "Mercado Livre":   # só produto de catálogo tem página pelo código
        codigo = oid[len("mercadolivre_"):]
        return bool(codigo) and f"/p/{codigo}" in str(oferta.get("productUrl") or "")
    return fonte == "Amazon"


def pedir(fila, diversa, tambem=(), antes=()) -> int:
    """Pede a conferência das próximas ofertas prováveis de cada loja.

    `diversa(oferta, escolhidas)`: a mesma regra de variedade da rodada.
    `tambem`: ids já postados que precisam de leitura nova (acompanha_post.py).
    `antes`: ids da thread do dia, que não podem ficar fora do limite do site."""
    if not config.CONFERENCIA_ATIVA or not site_publisher.esta_configurado():
        return 0
    saiu = [o for o in fila if o.get("_saiu")]
    pedidos = list(antes)
    for fonte, limite in _LIMITES.items():
        escolhidas = []
        for oferta in fila:
            if len(escolhidas) >= limite:
                break
            if (oferta.get("fonte") == fonte and not oferta.get("_saiu") and conferivel(oferta)
                    and oferta.get("_motivo") != "canal_pendente" and diversa(oferta, saiu + escolhidas)):
                escolhidas.append(oferta)
        pedidos += [str(o["oferta_id"]) for o in escolhidas if str(o["oferta_id"]) not in pedidos]
    pedidos += [oid for oid in tambem if oid not in pedidos]
    if not pedidos:
        return 0
    try:
        site_publisher.pedir_conferencia(pedidos)
        print(f"   🔎 Conferência ao vivo pedida para {len(pedidos)} oferta(s).")
        return len(pedidos)
    except Exception as erro:
        print(f"   ⚠️  Pedido de conferência ao vivo falhou: {seguranca.redigir_segredos(erro)}")
        return 0
