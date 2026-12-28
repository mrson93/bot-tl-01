"""Texto da oferta para redes com pouco espaço (X e Bluesky).

As informações são sempre as mesmas; muda a ordem em que saem quando o texto
não cabe. Produto, preço (com "no Pix"/"no app"), cupom, exigência do Prime
e link nunca saem: o preço pode depender deles.
"""
import re

import config
import telegram_poster as fmt
import texto_natural

CONDICAO_CURTA = "ℹ️ Veja as condições na loja"
# Nome mínimo enquanto ainda há prazo ou condição para resumir.
TITULO_MINIMO = 45

# Do primeiro ao último item a sair. "titulo" encurta o nome até o mínimo;
# "prime" troca o convite do teste pelo aviso curto; "condicao" vira aviso curto.
# "medido" tira o preço normal da linha do desconto medido e "sem_medido" tira a
# linha. O histórico de preço é a marca do canal: o nome encurta antes dele.
ORDEM_X = ("frase", "loja", "vendas", "nota", "prime", "medido", "titulo", "sem_medido", "motivo",
           "cupom_pagina", "prazo", "condicao")
ORDEM_BLUESKY = ("link", "frase", "loja", "vendas", "medido", "nota", "titulo", "sem_medido", "motivo",
                 "cupom_pagina", "prazo", "condicao")

_UNIDADE = re.compile(r"(?:kg|g|mg|ml|l|litros?|w|v|gb|tb|cm|mm|m|metros?|polegadas|unidades|un|"
                      r"peças|pçs|cápsulas|velocidades|bocas|portas|em|x)\b", re.I)


def cortar_palavras(texto: str, limite: int) -> str:
    """Encurta sem cortar palavra, sem reticências e sem deixar sobra no fim
    ("Inox 4 Litros" não vira "Inox 4", nem "Panela com" fica pendurado)."""
    palavras = " ".join(str(texto).split()).split(" ")
    total = len(palavras)
    while len(palavras) > 1 and len(" ".join(palavras)) > limite:
        seguinte = palavras.pop()
        if len(palavras) > 1 and re.fullmatch(r"[\d.,]+", palavras[-1]) and _UNIDADE.match(seguinte):
            palavras.pop()
    if len(palavras) < total:
        while len(palavras) > 1 and palavras[-1].lower().strip(",.;:") in texto_natural._SOBRAS:
            palavras.pop()
    return " ".join(palavras)[:max(1, limite)].rstrip(" ,;:-–—|/.")


def linha_preco(oferta: dict) -> str:
    """Preço com "de/por", desconto e onde ele vale ("no Pix", "no app")."""
    preco = fmt._numero(oferta.get("price") or oferta.get("priceMin"))
    if not preco:
        return ""
    original = fmt._numero(fmt.preco_de_exibido(oferta))
    onde = fmt.sufixo_preco(oferta)
    if original > preco:
        return (f"💰 De R$ {fmt._preco(original)} por R$ {fmt._preco(preco)}{onde}"
                f"{fmt.sufixo_desconto(oferta)}")
    desconto = int(round(fmt.desconto_exibido(oferta)))
    return f"💰 R$ {fmt._preco(preco)}{onde}" + (f" · {desconto}% OFF" if desconto else "")


def titulo_com_preco(oferta: dict) -> str:
    """Primeira linha do Facebook: "Produto por R$ 21,99 (78% OFF)"."""
    titulo = fmt.titulo_post(oferta)
    preco = fmt._numero(oferta.get("price") or oferta.get("priceMin"))
    if not preco:
        return titulo
    desconto = int(round(fmt.desconto_exibido(oferta)))
    queda = fmt.sufixo_desconto(oferta) or (f" ({desconto}% OFF)" if desconto else "")
    return f"{titulo} por R$ {fmt._preco(preco)}{fmt.sufixo_preco(oferta)}{queda}"


def abertura_e_fato(oferta: dict, abertura: str) -> bool:
    """Menor preço ou selo da loja, e não uma frase como "Hora de se cuidar"."""
    return bool(abertura) and (
        bool(oferta.get("blackFriday")) or abertura == fmt._texto_historico(oferta))


def condicao_cupom(oferta: dict, limite: int) -> str:
    """Condição do cupom; se for longa, corta em palavra inteira e avisa com "…"."""
    texto = " ".join(str(oferta.get("cupomCondicao") or "").split())
    if len(texto) > limite:
        texto = cortar_palavras(texto, limite - 1) + "…"
    return f"ℹ️ {texto}" if texto else ""


def montar(oferta: dict, link: str, limite: int, medir, ordem,
           link_curto: str = "", cupom_com_preco: bool = False, prime_com_link: bool = False) -> str:
    """Monta o texto completo e tira itens, na ordem da rede, até caber."""
    abertura = fmt.chamada_inicial(oferta)
    historico = fmt.linha_historico(oferta)
    # Fato que ajuda a decidir (menor preço, selo da loja) vale mais que a frase.
    abre_com_fato = abertura_e_fato(oferta, abertura)
    cupom = str(oferta.get("cupom") or "").strip()
    prime_curto = "👑 Exclusivo para membros Prime" if oferta.get("exclusivoPrime") else ""
    itens = {
        "abertura": abertura,
        "titulo": (fmt.titulo_post(oferta) if config.TEXTO_NATURAL
                   else cortar_palavras(fmt.limpar_titulo(oferta.get("productName") or "Oferta", 0),
                                        config.TITULO_MAX_CARACTERES)).rstrip(" .…") or "Oferta",
        "historico": "" if historico == abertura else historico,
        "cupom_pagina": fmt.linha_cupom_pagina(oferta),
        "medido": fmt.linha_medido(oferta),
        "prazo": fmt.linha_prazo(oferta),
        "prime": fmt.linha_prime(oferta) if prime_com_link else prime_curto,
        "nota": f"⭐ {float(oferta['ratingStar']):.1f}" if oferta.get("ratingStar") else "",
        "vendas": texto_natural.item_vendas(oferta),
        "loja": fmt.rotulo_loja(oferta, completo=False),
        "condicao": condicao_cupom(oferta, 80) if cupom else "",
        "link": link,
    }

    def texto():
        preco = [linha_preco(oferta), itens["cupom_pagina"], itens["medido"], itens["prime"], itens["prazo"], itens["historico"]]
        desconto = [f"🎟 Cupom: {cupom}" if cupom else "", itens["condicao"]]
        if cupom_com_preco:
            preco[1:1], desconto = desconto, []
        blocos = (
            itens["abertura"], itens["titulo"], *preco,
            " · ".join(itens[k] for k in ("nota", "vendas", "loja") if itens[k]),
            *desconto,
            f"🛒 {fmt.chamada_compra(oferta)}:\n\n{itens['link']}",
        )
        return texto_natural.arejar(blocos)

    def encurtar_titulo(minimo):
        excesso = medir(texto()) - limite
        itens["titulo"] = cortar_palavras(itens["titulo"], max(minimo, len(itens["titulo"]) - excesso))

    for item in ordem:
        if medir(texto()) <= limite:
            break
        if item == "titulo":
            encurtar_titulo(TITULO_MINIMO)
        elif item == "link":
            itens["link"] = link_curto or link
        elif item == "prime":
            itens["prime"] = prime_curto
        elif item == "medido":
            itens["medido"] = fmt.linha_medido(oferta, curta=True)
        elif item == "sem_medido":
            itens["medido"] = ""
        elif item == "condicao":
            if len(itens["condicao"]) > len(CONDICAO_CURTA):
                itens["condicao"] = CONDICAO_CURTA
        elif item == "frase":
            if not abre_com_fato:
                itens["abertura"] = ""
        elif item == "motivo":
            itens["historico"] = ""
            if abre_com_fato:
                itens["abertura"] = ""
        else:
            itens[item] = ""
    if medir(texto()) > limite:
        encurtar_titulo(1)
    if medir(texto()) > limite:
        raise RuntimeError("Não foi possível ajustar o texto da oferta ao limite da rede")
    return texto()
