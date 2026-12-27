"""O mesmo produto em outra loja, conferido pouco antes do post.

O site compara (mesma marca, medidas e modelo; preço lido há no máximo 2 dias,
_compare_stores.js). Se em outra loja está mais barato, esta oferta não sai: vai
a da outra loja, quando ela também está na fila da rodada. Se a nossa é a mais
barata, isso vira o fato do post. Site fora do ar: tudo segue como antes.
"""
import time

import config
import observabilidade
import seguranca
import site_publisher

# Diferença pequena não paga a troca (frete e centavos): 5% e R$ 2 no mínimo.
DIFERENCA_MINIMA = 0.05
REAIS_MINIMOS = 2.0
# Para nunca faltar post por causa da comparação.
MAX_TROCAS = 3
# No texto do post só entra preço da outra loja lido nas últimas 24 h.
VALIDADE_TEXTO_SEGUNDOS = 24 * 3600


def _numero(valor) -> float:
    try:
        return max(0.0, float(valor or 0))
    except (TypeError, ValueError):
        return 0.0


def _bem_mais_barato(menor, maior) -> bool:
    return 0 < menor <= maior * (1 - DIFERENCA_MINIMA) and maior - menor >= REAIS_MINIMOS


def conferir(oferta: dict):
    """A opção mais barata em outra loja, ou None. Guarda na oferta, em
    `_outra_loja`, a menor das outras quando a nossa é a mais barata."""
    oferta.pop("_outra_loja", None)
    preco = _numero(oferta.get("price"))
    if not config.COMPARAR_LOJAS_ATIVO or not preco or not site_publisher.esta_configurado():
        return None
    try:
        outras = site_publisher.comparar_lojas(oferta)
    except Exception as erro:
        print(f"   ⚠️  Comparação entre lojas indisponível: {seguranca.redigir_segredos(erro)}")
        return None
    outras = sorted((o for o in outras if _numero(o.get("preco"))), key=lambda o: _numero(o["preco"]))
    if not outras:
        return None
    menor = outras[0]
    if _bem_mais_barato(_numero(menor["preco"]), preco):
        observabilidade.evento("outra_loja_mais_barata", oferta_id=str(oferta.get("oferta_id") or ""),
                               fonte=oferta.get("fonte"), motivo=str(menor.get("loja") or ""))
        return menor
    if _bem_mais_barato(preco, _numero(menor["preco"])):
        oferta["_outra_loja"] = menor
    return None


def levar_fato(cara: dict, preferida: str, pendentes) -> bool:
    """Marca na oferta mais barata, se ela está na fila, o preço da loja mais cara."""
    for oferta in pendentes:
        if preferida and oferta.get("oferta_id") == preferida:
            oferta["_outra_loja"] = {"id": cara.get("oferta_id"), "loja": cara.get("fonte"),
                                     "preco": _numero(cara.get("price")),
                                     "lido_em": _numero(cara.get("_lidaEm")) or time.time()}
            return True
    return False


def linha(oferta: dict) -> str:
    """'🏆 Mais barato que na Amazon, onde estava por R$ 134,90', ou vazio."""
    import telegram_poster as fmt
    outra = oferta.get("_outra_loja") or {}
    preco, preco_outra = _numero(oferta.get("price")), _numero(outra.get("preco"))
    # O preço pode ter mudado na revalidação: a conta é refeita aqui.
    if (not outra.get("loja") or not _bem_mais_barato(preco, preco_outra)
            or time.time() - _numero(outra.get("lido_em")) > VALIDADE_TEXTO_SEGUNDOS):
        return ""
    loja = str(outra["loja"])
    artigo = "no" if loja in ("Mercado Livre", "AliExpress") else "na"
    return f"🏆 Mais barato que {artigo} {loja}, onde estava por R$ {fmt._preco(preco_outra)}"
