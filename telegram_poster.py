"""Publica uma oferta, ja formatada, no seu canal do Telegram."""
import html
import json
import re
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

import config
import desempenho
import experimentos
import rede
import seguranca
import texto_natural
import observabilidade

API = "https://api.telegram.org/bot{token}/{metodo}"

NOME = "Telegram"
TRACKING_ID = config.TELEGRAM_TRACKING_ID  # vazio = usa o padrao da loja


def sufixo_preco(oferta) -> str:
    """De que o preço mostrado depende: onde ele vale e, no Mercado Livre, se já conta com cupom."""
    return _onde_vale(oferta) + (" com cupom" if oferta.get("precoComCupom") else "")


def _onde_vale(oferta) -> str:
    """" no app" (AliExpress), " no Pix" ou " à vista" (Mercado Livre)."""
    if oferta.get("precoNoApp"):
        return " no app"
    if oferta.get("precoNoPix"):
        return " no Pix"
    if oferta.get("precoAVista"):
        return " à vista"
    return ""


def linha_parcelas(oferta) -> str:
    """"💳 ou 12x de R$ 55,77 sem juros", só quando a loja mostra parcela sem juros."""
    parcelas = oferta.get("parcelas") or {}
    try:
        vezes, valor = int(parcelas.get("n") or 0), float(parcelas.get("valor") or 0)
    except (TypeError, ValueError):
        return ""
    if vezes < 2 or valor <= 0:
        return ""
    return f"💳 ou {vezes}x de R$ {_preco(valor)} sem juros"


def _reais(valor) -> str:
    """R$ 183 (sem centavos quando é redondo, como a loja escreve no cupom)."""
    valor = float(valor)
    return f"R$ {_preco(valor)[:-3] if valor == int(valor) else _preco(valor)}"


def linha_cupom_pagina(oferta) -> str:
    """Cupom sem código do Mercado Livre: quanto fica e onde ativar."""
    cupom = oferta.get("cupomPagina") or {}
    if oferta.get("cupom") or not (cupom.get("preco") or cupom.get("tira")):
        return ""
    quanto = (f"{_reais(cupom['preco'])}{_onde_vale(oferta)}" if cupom.get("preco")
              else f"Mais {_reais(cupom['tira'])} OFF")
    qual = "cupom"
    if cupom.get("percentual"):
        percentual, teto = cupom["percentual"], cupom.get("teto") or 0
        qual = f"o cupom de {percentual:g}%".replace(".", ",")
        # O limite só aparece quando é ele que manda no desconto.
        if 0 < teto < _numero(oferta.get("price")) * percentual / 100:
            qual += f" (até {_reais(teto)})"
    elif cupom.get("valor") and cupom.get("preco"):
        qual = f"o cupom de {_reais(cupom['valor'])}"
    return f"🎟 {quanto} com {qual}: ative na página do produto"


def rotulo_pagamento(oferta):
    """Rótulo do site para o mesmo caso: "Preço no app" ou "Preço no Pix"."""
    sufixo = sufixo_preco(oferta)
    return f"Preço{sufixo}" if sufixo else None

def esta_configurada() -> bool:
    return bool(config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHANNEL)


def _preco(valor) -> str:
    """Formata numero como preco em reais: 1234.5 -> '1.234,50'."""
    try:
        n = float(valor)
    except (TypeError, ValueError):
        return str(valor)
    return f"{n:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


# preposicao certa pra cada loja ("na Shopee", "no AliExpress")
_PREPOSICAO = {
    "Shopee": "na", "AliExpress": "no", "Amazon": "na",
    "Mercado Livre": "no",
}

# Chamada por faixa de desconto, da mais forte para a mais fraca. Abaixo de
# 40% o post vai direto ao produto: anunciar "OFERTA" num desconto pequeno
# gasta a atencao de quem le e faz o canal parecer que exagera sempre.
_ABERTURAS = []

def abertura(desconto: float) -> str:
    """Primeira linha do post. Devolve vazio quando o desconto nao merece
    chamada -- ai o post comeca direto no nome do produto."""
    for piso, modelo in _ABERTURAS:
        if desconto >= piso:
            return modelo.format(d=int(round(desconto)))
    return ""


def linha_black_friday(oferta: dict) -> str:
    """Selo "Oferta Black Friday" que a própria Amazon mostra no produto."""
    if not oferta.get("blackFriday"):
        return ""
    return f"🖤 Oferta Black Friday {desempenho.com_artigo('d', nome_plataforma(oferta))}"


def link_teste_prime(oferta: dict) -> str:
    """Link afiliado do teste grátis do Prime, só em oferta exclusiva Prime."""
    if not oferta.get("exclusivoPrime") or not config.AMAZON_PRIME_TESTE_URL:
        return ""
    try:
        return seguranca.validar_url_https_publica(
            config.AMAZON_PRIME_TESTE_URL, "Link do teste Prime")
    except ValueError:
        return ""


def linha_prime(oferta: dict) -> str:
    """Aviso em texto puro, com o link do teste quando houver."""
    if not oferta.get("exclusivoPrime"):
        return ""
    link = link_teste_prime(oferta)
    aviso = "👑 Exclusivo para membros Prime"
    return f"{aviso} · Teste o Prime grátis: {link}" if link else aviso


def chamada_inicial(oferta: dict) -> str:
    """Usa a mesma abertura editorial em todas as redes sociais."""
    # O selo da loja vale mais que a frase editorial e abre o post.
    selo = linha_black_friday(oferta)
    if selo:
        return selo
    if config.TEXTO_NATURAL:
        return texto_natural.abertura(oferta)
    if experimentos.usa_formato_fatos(oferta):
        # Fato da oferta primeiro; sem ele, a chamada curta do tipo de produto.
        return chamada_fato(oferta) or desempenho.chamada_curta(oferta)
    return (desempenho.chamada_humana(oferta)
            if config.CHAMADAS_HUMANAS_ATIVAS
            and experimentos.usa_chamada_humana(oferta) else "")


# Valores redondos para "POR MENOS DE R$ X": só quando o preço fica até 15%
# abaixo do valor (R$ 196 → "menos de R$ 200"; R$ 120 não).
_PATAMARES = (20, 30, 50, 100, 150, 200, 300, 400, 500, 1000, 1500, 2000,
              2500, 3000, 4000, 5000, 7000, 10000)


def _numero(valor):
    try:
        n = float(valor)
    except (TypeError, ValueError):
        return 0.0
    return n if n > 0 else 0.0


# Desconto inflado (08/12/2026): a loja anuncia 20%+ de desconto, mas o preço
# não está nem 3% abaixo do preço normal (mediana) que vimos em 7+ dias. O post
# esconde o "de/por" e o "% OFF" da loja; o site mostra o selo.
_MIN_DIAS_MEDIANA = 7
_DESCONTO_INFLADO_MIN = 20


def _historico_numeros(oferta: dict):
    historico = oferta.get("_historico_preco") or {}
    try:
        return (float(historico.get("mediana") or 0), int(historico.get("dias_observados") or 0),
                int(historico.get("desde_dias") or 0))
    except (TypeError, ValueError):
        return 0.0, 0, 0


def desconto_inflado(oferta: dict) -> bool:
    preco = _numero(oferta.get("price"))
    mediana, observados, _ = _historico_numeros(oferta)
    if not preco or not mediana or observados < _MIN_DIAS_MEDIANA:
        return False
    try:
        anunciado = float(oferta.get("priceDiscountRate") or 0)
    except (TypeError, ValueError):
        anunciado = 0.0
    original = _numero(oferta.get("precoOriginal"))
    if original > preco:
        anunciado = max(anunciado, (1 - preco / original) * 100)
    return anunciado >= _DESCONTO_INFLADO_MIN and preco > mediana * 0.97


def preco_de_exibido(oferta: dict):
    """O "de" da loja, ou None quando o desconto dela é inflado."""
    return None if desconto_inflado(oferta) else oferta.get("precoOriginal")


def desconto_exibido(oferta: dict) -> float:
    if desconto_inflado(oferta):
        return 0.0
    try:
        return float(oferta.get("priceDiscountRate") or 0)
    except (TypeError, ValueError):
        return 0.0


def faixa_preco(oferta: dict) -> int:
    """2: preço que caiu de verdade; 0: preço de sempre; 1: sem como saber.

    Compara com a mediana dos dias que vimos, não com o "de" da loja. Cupom
    muda o que a pessoa paga, então nunca conta como preço de sempre.
    """
    if (oferta.get("_motivo") == "queda_preco" or _numero(oferta.get("menorPrecoLojaDias"))
            or _numero(oferta.get("_desconto_medido")) >= 5):
        return 2
    preco = _numero(oferta.get("price"))
    mediana, observados, dias = _historico_numeros(oferta)
    if not preco or not mediana or min(observados, dias) < _MIN_DIAS_MEDIANA:
        return 1
    if preco <= mediana * 0.95:
        return 2
    return 0 if preco > mediana * 0.97 and not str(oferta.get("cupom") or "").strip() else 1


def linha_preco_normal(oferta: dict) -> str:
    """'📊 R$ 40,00 abaixo do preço normal (R$ 189,00 nos últimos 30 dias)'."""
    preco = _numero(oferta.get("price"))
    mediana, observados, dias = _historico_numeros(oferta)
    if (not preco or not mediana or observados < _MIN_DIAS_MEDIANA
            or dias < _MIN_DIAS_MEDIANA or preco > mediana * 0.95):
        return ""
    return (f"📊 R$ {_preco(mediana - preco)} abaixo do preço normal "
            f"(R$ {_preco(mediana)} nos últimos {min(90, dias)} dias)")


def linha_medido(oferta: dict, curta: bool = False) -> str:
    """'🔎 Desconto anunciado: 50% · medido por nós: 19% (normal: R$ 36,99)'.

    Só com 7+ dias de preço e queda de verdade (5%+ sobre a mediana). Sem o
    preço normal na forma curta ou quando a abertura do post já o disse.
    """
    preco = _numero(oferta.get("price"))
    mediana, observados, dias = _historico_numeros(oferta)
    if (not preco or not mediana or min(observados, dias) < _MIN_DIAS_MEDIANA
            or preco > mediana * 0.95):
        return ""
    anunciado = desconto_real(oferta) or int(round(desconto_exibido(oferta)))
    if anunciado <= 0:
        return ""
    texto = (f"🔎 Desconto anunciado: {anunciado}% · medido por nós: "
             f"{round((1 - preco / mediana) * 100)}%")
    if curta or "do preço normal" in _texto_historico(oferta):
        return texto
    return f"{texto} (normal: R$ {_preco(mediana)})"


def desconto_real(oferta: dict) -> int:
    """Desconto calculado do preço "de" que a própria loja mostra (0 sem ele)."""
    preco, original = _numero(oferta.get("price")), _numero(preco_de_exibido(oferta))
    if not preco or not original or original <= preco:
        return 0
    # Sem a folga, R$ 100 por R$ 90 dava 9,999...% e virava 9%.
    return int((1 - preco / original) * 100 + 1e-6)


def chamada_fato(oferta: dict) -> str:
    """Chamada em maiúsculas feita só de fatos da oferta; vazio se não houver."""
    historico = _texto_historico(oferta)
    if historico:
        return historico.upper()
    desconto = desconto_real(oferta)
    if desconto >= 50:
        return f"🔥 {desconto}% DE DESCONTO"
    preco = _numero(oferta.get("price"))
    for patamar in _PATAMARES:
        if preco < patamar:
            if preco >= patamar * 0.85:
                sufixo = sufixo_preco(oferta).upper()
                return f"💸 POR MENOS DE R$ {_milhar(patamar)}{sufixo}"
            break
    return ""


# Quantidade de unidades no título ("Kit com 12", "Pack 6 unidades", "Kit 3x").
# Faixas ("de 2 a 10") e peças de um conjunto ficam de fora: o preço por
# unidade só sai quando o título diz sem dúvida quantas unidades vêm.
_UNIDADES = (
    re.compile(r"\b(?:kit|pack|caixa|combo|fardo|leve)\s+(?:com\s+|de\s+|c/\s*)?(\d{1,3})\s*(?:x\b|un\b|unid|unidades\b)?(?!\s*(?:a|à|-|ou)\s*\d)(?!\s*(?:peças|pçs|pcs|em\s+1|cm|mm|ml|l\b|g\b|kg|m\b|w\b|v\b|gb|tb|metros|litros|portas|bocas|lugares|camadas|velocidades|funções|cores)\b)", re.I),
    re.compile(r"\b(\d{1,3})\s*(?:unidades|unids?\.?|latas|garrafas|pacotes|rolos|sachês)\b", re.I),
)


def unidades_no_titulo(titulo: str) -> int:
    for padrao in _UNIDADES:
        achado = padrao.search(str(titulo or ""))
        if achado:
            n = int(achado.group(1))
            return n if 2 <= n <= 200 else 0
    return 0


def linha_preco_unidade(oferta: dict) -> str:
    if not experimentos.usa_formato_fatos(oferta):
        return ""
    n = unidades_no_titulo(oferta.get("productName"))
    preco = _numero(oferta.get("price"))
    if not n or not preco:
        return ""
    return f"👉 R$ {_preco(preco / n)} cada ({n} unidades)"


def passos_para_o_valor(oferta: dict) -> list:
    """Condições reais do preço; só vira passo a passo com duas ou mais."""
    if not experimentos.usa_formato_fatos(oferta):
        return []
    passos = []
    if oferta.get("exclusivoPrime"):
        passos.append("Oferta exclusiva para membros Prime")
    cupom = str(oferta.get("cupom") or "").strip()
    if cupom:
        passos.append(f"Use o cupom {cupom}")
    elif oferta.get("cupomResgate"):
        passos.append("Resgate o cupom do anúncio")
    elif oferta.get("precoComCupom"):
        passos.append("Use o cupom do anúncio")
    if oferta.get("precoNoPix"):
        passos.append("Pague no Pix")
    if oferta.get("precoNoApp"):
        passos.append("Compre pelo app")
    return passos if len(passos) >= 2 else []


def linha_loja_oficial(oferta: dict) -> str:
    """Selo "Loja oficial" lido do próprio cartão da loja."""
    if not experimentos.usa_formato_fatos(oferta):
        return ""
    loja = " ".join(str(oferta.get("lojaOficial") or "").split())[:60]
    if not loja:
        return ""
    plataforma = nome_plataforma(oferta)
    return f"✅ Loja oficial {loja} {_PREPOSICAO.get(plataforma, 'na')} {plataforma}"


def sufixo_desconto(oferta: dict) -> str:
    """" (-22%)" ao lado de "De ... por ...", do preço "de" da própria loja."""
    desconto = desconto_real(oferta)
    return f" (-{desconto}%)" if desconto > 0 else ""


def rotulo_loja(oferta: dict, completo: bool = True) -> str:
    """Na Amazon o campo é a marca; no Mercado Livre e na Shopee, o vendedor.
    Some quando repete a plataforma ou quando já há a linha de loja oficial."""
    nome = " ".join(str(oferta.get("shopName") or "").split())[:60]
    plataforma = nome_plataforma(oferta)
    if not nome or nome.lower() == plataforma.lower() or oferta.get("lojaOficial") and \
            experimentos.usa_formato_fatos(oferta):
        return ""
    if plataforma == "Amazon":
        return f"🏷 Marca: {nome}" if completo else f"🏷 {nome}"
    return f"🏬 Loja: {nome}" if completo else f"🏬 {nome}"


_HASHTAGS = {
    "casa": "#Casa", "cozinha": "#Cozinha", "eletronicos": "#Eletronicos", "beleza": "#Beleza",
    "moda": "#Moda", "esporte": "#Esporte", "pet": "#Pet", "infantil": "#Infantil",
    "ferramentas": "#Ferramentas", "automotivo": "#Automotivo", "mercado": "#Mercado",
    "livros": "#Livros", "hidratacao": "#Cozinha",   # garrafas e copos térmicos
}


_HASHTAGS_LOJA = {"Mercado Livre": "#MercadoLivre", "Shopee": "#Shopee",
                  "Amazon": "#Amazon", "AliExpress": "#AliExpress"}


def hashtags_post(oferta: dict) -> str:
    """Loja + categoria (clicáveis no Telegram): "#MercadoLivre #Casa"."""
    partes = [_HASHTAGS_LOJA.get(nome_plataforma(oferta), ""), hashtag_categoria(oferta)]
    return " ".join(p for p in partes if p)


def com_ad(hashtags: str = "") -> str:
    """"#ad" discreto: a última palavra do post, longe do link."""
    return f"{hashtags} #ad".strip()


def hashtag_categoria(oferta: dict) -> str:
    """Hashtag da categoria (clicável no Telegram); vazia se a classificação for incerta."""
    try:
        categoria, confianca = desempenho.classificar_produto(oferta)
    except Exception:
        return ""
    certa = confianca >= 0.6 or desempenho.comeca_pelo_produto(oferta.get("productName"), categoria)
    return _HASHTAGS.get(categoria, "") if certa else ""


def titulo_post(oferta: dict) -> str:
    """Nome do produto até ~90 caracteres, sem cortar palavra (o completo fica no site)."""
    if config.TEXTO_NATURAL:
        return texto_natural.nome_curto(oferta.get("productName"))
    titulo = limpar_titulo(oferta.get("productName", "Oferta"), config.TITULO_MAX_CARACTERES)
    # "Nome do produto | lista de recursos": fica só com o nome.
    titulo = titulo.split(" | ")[0]
    return re.sub(r"(?:\.{3,}|…)+$", "", titulo).rstrip(" ,;:-") or "Oferta"


def nome_plataforma(oferta: dict) -> str:
    """Nome curto da plataforma para identificar o destino antes do link."""
    return str(oferta.get("fonte") or "Loja").strip()[:30] or "Loja"


def chamada_compra(oferta: dict) -> str:
    """Identifica a plataforma no CTA com a preposição apropriada."""
    fonte = nome_plataforma(oferta)
    prep = _PREPOSICAO.get(fonte, "na")
    if config.TEXTO_NATURAL:
        return f"{'Pegar o cupom' if oferta.get('cupomResgate') else 'Ver'} {prep} {fonte}"
    acao = "RESGATAR CUPOM" if oferta.get("cupomResgate") else "COMPRAR"
    return f"{acao} {prep.upper()} {fonte.upper()}"


def limpar_titulo(titulo: str, limite: int = None) -> str:
    """Deixa o nome do produto apresentavel SEM cortar no meio da palavra.

    Os marketplaces montam o titulo como "Nome do Produto, clausula de
    palavra-chave, outra clausula...". Ficamos com o trecho ate o primeiro
    separador, que costuma ser o nome de verdade, e tiramos palavras repetidas
    ("Ampoule 30ml pdrn rosa creme 30ml").
    """
    texto = texto_natural.consertar_maiusculas(" ".join((titulo or "Oferta").split()))
    # Remove etiquetas promocionais que não identificam o produto.
    texto = re.sub(
        r"^\s*(?:[\[\{【](?:novo\s*\d{0,4}|original|promo(?:cao|ção)?)[\]\}】]\s*)+",
        "", texto, flags=re.IGNORECASE,
    )
    texto = re.sub(r"\b(super\s+promo(?:cao|ção)|promo(?:cao|ção))\b",
                   "", texto, flags=re.IGNORECASE)
    texto = " ".join(texto.split()).strip(" ,;:-–—|/")

    # Tira so repeticao COLADA ("Fone Fone Bluetooth"). Tirar toda palavra
    # repetida estraga o sentido: em "fio de solda ... rolo de fio de solda",
    # sumir com o segundo "solda" deixa "rolo de fio de".
    palavras = []
    for palavra in texto.split():
        if palavras and palavra.lower() == palavras[-1].lower():
            continue
        palavras.append(palavra)
    texto = " ".join(palavras).strip(" ,;:-–—|/")

    # 3) titulo todo em minusculo fica com cara de descuido
    if texto and texto[0].islower():
        texto = texto[0].upper() + texto[1:]

    # 4) aplica o limite editorial comum aos dois canais.
    if limite is None:
        limite = config.TITULO_MAX_CARACTERES
    if limite and len(texto) > limite:
        texto = texto[:limite].rsplit(" ", 1)[0].rstrip(" ,-–|/") + "…"
    return texto or "Oferta"


# Só afirmamos "menor preço" com pelo menos uma semana de observação própria.
_MIN_DIAS_HISTORICO = 7


def linha_historico(oferta: dict) -> str:
    """Motivo verificável para comprar agora; no formato novo ele vira a chamada."""
    texto = _texto_historico(oferta)
    if texto and experimentos.usa_formato_fatos(oferta) and not oferta.get("blackFriday"):
        return ""
    return texto


def _texto_historico(oferta: dict) -> str:
    """Motivo verificável para comprar agora, a partir do histórico do bot."""
    try:
        preco = float(oferta.get("price") or 0)
    except (TypeError, ValueError):
        return ""
    if preco <= 0:
        return ""
    anterior = oferta.get("_preco_publicacao_anterior")
    try:
        if oferta.get("_motivo") == "queda_preco" and anterior and float(anterior) > preco:
            return f"📉 Baixou de R$ {_preco(anterior)} desde o nosso último post"
    except (TypeError, ValueError):
        pass
    # Selo informado pela própria loja na vitrine (hoje, só a Amazon).
    try:
        dias_loja = int(oferta.get("menorPrecoLojaDias") or 0)
    except (TypeError, ValueError):
        dias_loja = 0
    if dias_loja > 0:
        loja = oferta.get("fonte") or "loja"
        return f"📉 Menor preço em {dias_loja} dias, segundo a {loja}"
    historico = oferta.get("_historico_preco") or {}
    try:
        minimo = float(historico.get("minimo_anterior") or 0)
        dias = int(historico.get("desde_dias") or 0)
        observados = int(historico.get("dias_observados") or 0)
    except (TypeError, ValueError):
        return ""
    if (observados >= _MIN_DIAS_HISTORICO and dias >= _MIN_DIAS_HISTORICO
            and 0 < preco < minimo * 0.99):
        return f"📉 Menor preço que vimos nos últimos {min(90, dias)} dias"
    # Empatado com o menor já visto; só se estiver mesmo abaixo do normal, para
    # não elogiar produto que nunca muda de preço.
    if (observados >= _MIN_DIAS_HISTORICO and dias >= _MIN_DIAS_HISTORICO
            and 0 < preco <= minimo and preco <= _historico_numeros(oferta)[0] * 0.95):
        return f"📉 No menor preço que vimos nos últimos {min(90, dias)} dias"
    import outras_lojas  # aqui dentro: ela usa o site_publisher, que usa este módulo
    return outras_lojas.linha(oferta) or linha_preco_normal(oferta)


def linha_prazo(oferta: dict, agora=None) -> str:
    """Aviso de fim da oferta, só com prazo informado pela loja e menos de 24 h."""
    import time as _time
    from datetime import datetime as _dt
    expira = oferta.get("expira_em")
    if not expira:
        return ""
    try:
        if isinstance(expira, str) and not expira.isdigit():
            fim = _dt.fromisoformat(expira.replace("Z", "+00:00")).timestamp()
        else:
            fim = float(expira)
        if fim > 10_000_000_000:
            fim /= 1000
    except (TypeError, ValueError, OverflowError):
        return ""
    restante = fim - (agora or _time.time())
    if restante <= 0 or restante > 24 * 3600:
        return ""
    if restante < 3600:
        return f"⏰ Termina em {max(1, int(restante // 60))} min"
    return f"⏰ Termina em {int(restante // 3600)} h"


def _milhar(valor) -> str:
    """7137 -> '7.137'"""
    try:
        return f"{int(valor):,}".replace(",", ".")
    except (TypeError, ValueError):
        return str(valor)


def montar_legenda(oferta: dict, link_afiliado: str) -> str:
    """Monta o texto da postagem em HTML (o que o assinante do canal ve)."""
    link_afiliado = seguranca.validar_url_https_publica(
        link_afiliado, "Link de afiliado"
    )
    link_html = html.escape(link_afiliado, quote=True)
    titulo = html.escape(titulo_post(oferta))
    preco = oferta.get("price") or oferta.get("priceMin")
    desconto = desconto_exibido(oferta)
    rating = oferta.get("ratingStar")
    loja = html.escape(oferta.get("shopName") or "")

    linhas = []
    humana = chamada_inicial(oferta)
    if humana:
        linhas.append(html.escape(humana))
        linhas.append("")
    linhas.append(f"<b>{titulo}</b>")
    linhas.append("")

    # linha de preco. O "de" preferido e o que a propria loja informa; so
    # calculamos a partir do desconto quando ela nao manda esse campo.
    original = preco_de_exibido(oferta)
    if original and preco:
        try:
            if float(original) > float(preco):
                sufixo = sufixo_preco(oferta)
                linhas.append(f"💰 De <s>R$ {_preco(original)}</s> por <b>R$ {_preco(preco)}</b>{sufixo}"
                              f"{sufixo_desconto(oferta)}")
            else:
                linhas.append(f"💰 <b>R$ {_preco(preco)}</b>" + (f" · {int(round(desconto))}% OFF" if desconto else ""))
        except (ValueError, TypeError):
            linhas.append(f"💰 <b>R$ {_preco(preco)}</b>")
    elif preco:
        sufixo = sufixo_preco(oferta)
        linhas.append(f"💰 <b>R$ {_preco(preco)}</b>{sufixo}" + (f" · {int(round(desconto))}% OFF" if desconto else ""))
    cupom_pagina = linha_cupom_pagina(oferta)
    if cupom_pagina:
        linhas.append(html.escape(cupom_pagina))
    medido = linha_medido(oferta)
    if medido:
        linhas.append(html.escape(medido))
    historico = linha_historico(oferta)
    if historico:
        linhas.append(f"<b>{historico}</b>")
    prazo = linha_prazo(oferta)
    if prazo:
        linhas.append(f"<b>{prazo}</b>")
    parcelas = linha_parcelas(oferta)
    if parcelas:
        linhas.append(html.escape(parcelas))
    unidade = linha_preco_unidade(oferta)
    if unidade:
        linhas.append(html.escape(unidade))
    passos = passos_para_o_valor(oferta)
    if passos:
        linhas.extend(("", "<b>PRA CHEGAR NO VALOR:</b>"))
        cupom_passo = str(oferta.get("cupom") or "").strip()
        for i, passo in enumerate(passos, 1):
            texto_passo = html.escape(passo)
            if cupom_passo and passo == f"Use o cupom {cupom_passo}":
                texto_passo = f"Use o cupom <code>{html.escape(cupom_passo)}</code>"
            linhas.append(f"{i}. {texto_passo}")
        link_prime = link_teste_prime(oferta)
        if link_prime:
            linhas.append(f'👑 <a href="{html.escape(link_prime, quote=True)}">Teste o Prime grátis</a>')
    elif oferta.get("exclusivoPrime"):
        link_prime = link_teste_prime(oferta)
        linhas.append("<b>👑 Exclusivo para membros Prime</b>" + (
            f' · <a href="{html.escape(link_prime, quote=True)}">Teste o Prime grátis</a>'
            if link_prime else ""))

    # linha de reputacao
    reput = []
    if rating:
        reput.append(f"⭐ {float(rating):.1f}")
    vendidos = texto_natural.item_vendas(oferta)
    if vendidos:
        reput.append(vendidos)
    oficial = linha_loja_oficial(oferta)
    rotulo = rotulo_loja(oferta)
    if loja and rotulo:
        reput.append(html.escape(rotulo))
    if reput:
        linhas.append("")
        linhas.append(" · ".join(reput))
    if oficial:
        linhas.append(html.escape(oficial))

    cupom = str(oferta.get("cupom") or "").strip()
    if cupom:
        condicao = str(oferta.get("cupomCondicao") or "").strip()
        if len(condicao) > 140:  # nunca corta no meio de um valor
            condicao = condicao[:140].rsplit(" ", 1)[0] + "…"
        if condicao or not passos:
            linhas.append("")
        if not passos:
            linhas.append(f"🎟 Cupom: <code>{html.escape(cupom)}</code>")
        if condicao:
            linhas.append(("ℹ️ Cupom: " if passos else "ℹ️ ") + html.escape(condicao))
    linhas.append("")
    linhas.append(f'🛒 <a href="{link_html}">'
                  f'{html.escape(chamada_compra(oferta))}</a>')
    linhas.append(com_ad(hashtags_post(oferta)))

    return texto_natural.arejar(linhas)


def link_alerta(oferta: dict) -> str:
    """Link que abre o bot de alertas já com o produto (vazio se não couber).

    Só para lojas que o monitor lê pela API oficial: Mercado Livre e Shopee.
    """
    if not config.ALERTA_BOT_BOTAO_POSTS or not re.fullmatch(r"[A-Za-z0-9_]{5,32}", config.ALERTA_BOT_USUARIO):
        return ""
    oferta_id = str(oferta.get("oferta_id") or "")
    ml = re.fullmatch(r"mercadolivre_(MLB\d+)", oferta_id, re.I)
    sp = re.fullmatch(r"shopee_(\d+)_(\d+)", oferta_id)
    ae = re.fullmatch(r"aliexpress_(\d{6,20})", oferta_id)
    if ml:
        payload = f"ml_{ml.group(1).upper()}"
    elif sp:
        payload = f"sp_{sp.group(1)}_{sp.group(2)}"
    elif ae:
        payload = f"ae_{ae.group(1)}"
    else:
        return ""
    return f"https://t.me/{config.ALERTA_BOT_USUARIO}?start={payload}" if len(payload) <= 64 else ""


def _sem_confirmacao(item, erro) -> RuntimeError:
    """A mensagem pode já estar no canal: não se repete nem se envia de outro jeito."""
    return RuntimeError(seguranca.redigir_segredos(
        f"Telegram sem confirmacao ao enviar {item}: {erro}"))


def postar(oferta: dict, link_afiliado: str) -> dict:
    """Envia a oferta para o canal, com foto, texto e botao de compra.

    Devolve o que foi ao ar ({mensagem, legenda, botoes}), para editar depois."""
    link_afiliado = seguranca.validar_url_https_publica(
        link_afiliado, "Link de afiliado"
    )
    legenda = montar_legenda(oferta, link_afiliado)
    botao = {
        "inline_keyboard": [[{"text": "🛒 Ver oferta", "url": link_afiliado}]]
    }
    alerta = link_alerta(oferta)
    if alerta:
        botao["inline_keyboard"].append([{"text": "🔔 Avisar quando baixar", "url": alerta}])
    dados = {
        "chat_id": config.TELEGRAM_CHANNEL,
        "photo": oferta.get("imageUrl"),
        "caption": legenda,
        "parse_mode": "HTML",
        "reply_markup": botao,
    }
    url = API.format(token=config.TELEGRAM_BOT_TOKEN, metodo="sendPhoto")
    import feed_card  # aqui dentro: a arte também usa este módulo
    arte = feed_card.com_grafico(oferta, NOME)
    ultimo = None
    for tentativa in range(config.HTTP_MAX_TENTATIVAS):
        try:
            corpo = _mandar_foto(url, dados, arte)
            if arte and not corpo.get("ok"):
                arte, corpo = None, _mandar_foto(url, dados)   # a foto da loja
            if corpo.get("ok"):
                return _enviado(corpo, legenda, botao)
            ultimo = RuntimeError(f"Telegram recusou a foto: {corpo}")
            break
        except requests.RequestException as exc:
            if not rede.antes_do_envio(exc):
                raise _sem_confirmacao("a foto", exc) from None
            ultimo = exc
            if tentativa + 1 < config.HTTP_MAX_TENTATIVAS:
                time.sleep(tentativa + 1)

    # Imagem quebrada nao deve fazer a oferta desaparecer.
    texto = dict(dados)
    texto.pop("photo", None)
    texto["text"] = texto.pop("caption")
    url_texto = API.format(token=config.TELEGRAM_BOT_TOKEN, metodo="sendMessage")
    try:
        resp = requests.post(url_texto, json=texto, timeout=30)
        corpo = resp.json()
    except Exception as exc:
        erro = seguranca.redigir_segredos(
            f"Telegram falhou ao enviar o texto: {exc}"
        )
        raise RuntimeError(erro) from None
    if not corpo.get("ok"):
        erro = seguranca.redigir_segredos(
            f"Telegram recusou foto e texto: {ultimo}; {corpo}"
        )
        raise RuntimeError(erro)
    observabilidade.evento(
        "fallback", oferta_id=oferta.get("oferta_id"), canal=NOME,
        fonte=oferta.get("fonte"), motivo="telegram_foto_para_texto",
    )
    return _enviado(corpo, legenda, botao)


def _mandar_foto(url, dados, arte=None) -> dict:
    """A foto da loja vai pelo endereço dela; a arte, como arquivo."""
    if not arte:
        return requests.post(url, json=dados, timeout=30).json()
    campos = {**dados, "reply_markup": json.dumps(dados["reply_markup"])}
    campos.pop("photo", None)
    return requests.post(url, data=campos, files={"photo": ("oferta.jpg", arte, "image/jpeg")},
                         timeout=60).json()


def _enviado(corpo, legenda, botoes) -> dict:
    return {"mensagem": (corpo.get("result") or {}).get("message_id"), "legenda": legenda, "botoes": botoes}


class PostNaoExiste(RuntimeError):
    """A mensagem foi apagada do canal ou não pode mais ser editada."""


def editar_oferta(mensagem_id, texto, botoes) -> None:
    """Troca o texto de uma oferta já postada (legenda da foto ou, sem foto, o texto)."""
    dados = {"chat_id": config.TELEGRAM_CHANNEL, "message_id": int(mensagem_id),
             "parse_mode": "HTML", "reply_markup": botoes}
    erro = ""
    for metodo, campo in (("editMessageCaption", "caption"), ("editMessageText", "text")):
        corpo = requests.post(API.format(token=config.TELEGRAM_BOT_TOKEN, metodo=metodo),
                              json={**dados, campo: texto}, timeout=30).json()
        erro = str(corpo.get("description") or "")
        if corpo.get("ok") or "not modified" in erro:
            return
        if re.search(r"message to edit not found|message can't be edited|MESSAGE_ID_INVALID", erro):
            raise PostNaoExiste("Telegram: a mensagem não existe mais")
        if "no caption" not in erro:       # só o post sem foto pede o outro método
            break
    raise RuntimeError(seguranca.redigir_segredos(f"Telegram recusou editar a oferta: {erro}"))


def postar_bom_dia(mensagem: str) -> None:
    """Publica uma saudacao simples, sem imagem nem botao de venda."""
    url = API.format(token=config.TELEGRAM_BOT_TOKEN, metodo="sendMessage")
    ultimo = None
    for tentativa in range(config.HTTP_MAX_TENTATIVAS):
        try:
            resposta = requests.post(url, json={
                "chat_id": config.TELEGRAM_CHANNEL,
                "text": mensagem,
            }, timeout=30)
            corpo = resposta.json()
            if corpo.get("ok"):
                return
            ultimo = RuntimeError(f"Telegram recusou o bom dia: {corpo}")
        except requests.RequestException as erro:
            if not rede.antes_do_envio(erro):
                raise _sem_confirmacao("o bom dia", erro) from None
            ultimo = erro
        if tentativa + 1 < config.HTTP_MAX_TENTATIVAS:
            time.sleep(tentativa + 1)
    raise RuntimeError(seguranca.redigir_segredos(
        f"Nao foi possivel publicar o bom dia: {ultimo}"
    ))


_MENSAGENS_SHOPEE_VIP = (
    ("👑 <b>CONHEÇA O SHOPEE VIP</b>\n\n"
     "A assinatura pode liberar benefícios extras em compras elegíveis. "
     "Veja as condições atuais e confira se faz sentido para você."),
    ("🛍️ <b>VOCÊ JÁ VIU O SHOPEE VIP?</b>\n\n"
     "Quem compra com frequência pode encontrar vantagens adicionais. "
     "Confira os benefícios e as regras diretamente na Shopee."),
    ("👑 <b>MAIS VANTAGENS NA SHOPEE</b>\n\n"
     "Conheça a assinatura Shopee VIP e veja os benefícios disponíveis "
     "para a sua conta antes de assinar."),
    ("💡 <b>DICA PARA QUEM COMPRA NA SHOPEE</b>\n\n"
     "O Shopee VIP reúne benefícios para compras elegíveis. Abra a página "
     "oficial, consulte o valor e confirme as condições atuais."),
)


_BENEFICIOS_SHOPEE_VIP = (
    "🆓 <b>Para contas elegíveis:</b> teste grátis por 1 mês\n"
    "💳 Depois, R$ 9,90 por mês, com renovação automática\n\n"
    "🎁 <b>Benefícios atuais informados pela Shopee:</b>\n"
    "• Frete grátis ilimitado em pedidos acima de R$ 10\n"
    "• 2 cupons de R$ 5 em compras acima de R$ 40 (até R$ 10 por mês)\n"
    "• Cupons extras em datas duplas\n"
    "• Atendimento prioritário\n"
    "• 35% de desconto nos planos de assistência Meu Pet Club"
)


_MENSAGENS_AMAZON_PRIME = (
    ("🎬 <b>TESTE O AMAZON PRIME GRÁTIS</b>\n\n"
     "Prime Video, frete grátis e ofertas exclusivas para membros na mesma "
     "assinatura. Veja se o período de teste aparece para a sua conta."),
    ("📦 <b>FRETE GRÁTIS E PRIME VIDEO</b>\n\n"
     "Quem compra na Amazon com frequência pode aproveitar o Prime. Confira os "
     "benefícios e as regras diretamente na Amazon."),
    ("💡 <b>DICA PARA AS OFERTAS EXCLUSIVAS PRIME</b>\n\n"
     "Algumas ofertas da Amazon só valem para membros Prime. Veja se o teste "
     "grátis está disponível para a sua conta."),
)

_BENEFICIOS_AMAZON_PRIME = (
    "🎁 <b>Benefícios informados pela Amazon:</b>\n"
    "• Frete grátis em milhões de produtos elegíveis\n"
    "• Prime Video\n"
    "• Amazon Music\n"
    "• Ofertas exclusivas para membros Prime"
)

_AVISO_ASSINATURA = ("<i>Confira se o período grátis aparece para a sua conta. "
                     "Preço, benefícios, elegibilidade e disponibilidade podem "
                     "mudar; confirme tudo antes de assinar.</i>")


def postar_assinatura(link_afiliado: str, mensagens, beneficios, botao,
                      nome: str, variante=0, aviso=None) -> None:
    """Divulga uma assinatura (Shopee VIP, Prime) com texto cauteloso."""
    link_afiliado = seguranca.validar_url_https_publica(
        link_afiliado, f"Link do {nome}"
    )
    texto = mensagens[int(variante) % len(mensagens)]
    texto += "\n\n" + beneficios + "\n\n" + (aviso or _AVISO_ASSINATURA)
    dados = {
        "chat_id": config.TELEGRAM_CHANNEL,
        "text": texto,
        "parse_mode": "HTML",
        "reply_markup": {"inline_keyboard": [[{
            "text": botao, "url": link_afiliado,
        }]]},
    }
    ultimo = None
    for tentativa in range(config.HTTP_MAX_TENTATIVAS):
        try:
            resposta = requests.post(
                API.format(token=config.TELEGRAM_BOT_TOKEN, metodo="sendMessage"),
                json=dados, timeout=30,
            )
            corpo = resposta.json()
            if corpo.get("ok"):
                return
            ultimo = RuntimeError(f"Telegram recusou {nome}: {corpo}")
        except requests.RequestException as erro:
            if not rede.antes_do_envio(erro):
                raise _sem_confirmacao(nome, erro) from None
            ultimo = erro
        if tentativa + 1 < config.HTTP_MAX_TENTATIVAS:
            time.sleep(tentativa + 1)
    raise RuntimeError(seguranca.redigir_segredos(
        f"Nao foi possivel publicar o {nome}: {ultimo}"
    ))


def postar_shopee_vip(link_afiliado: str, variante=0) -> None:
    """Divulga a assinatura com um resumo cauteloso dos benefícios oficiais."""
    postar_assinatura(link_afiliado, _MENSAGENS_SHOPEE_VIP, _BENEFICIOS_SHOPEE_VIP,
                      "👑 Conhecer o Shopee VIP", "Shopee VIP", variante)


def postar_amazon_prime(link_afiliado: str, variante=0) -> None:
    postar_assinatura(
        link_afiliado, _MENSAGENS_AMAZON_PRIME,
        "🆓 <b>Para contas elegíveis:</b> teste grátis\n\n" + _BENEFICIOS_AMAZON_PRIME,
        "🎬 Testar o Prime grátis", "Amazon Prime", variante)


_MENSAGENS_CARTAO_AMAZON = (
    ("💳 <b>CARTÃO AMAZON COM 35% OFF NA 1ª COMPRA</b>\n\n"
     "Quem pedir o Cartão Amazon ganha 35% de desconto na primeira compra com "
     "ele, até R$ 50, usando o cupom <code>{cupom}</code>."),
    ("💡 <b>VAI COMPRAR NA AMAZON? VEJA O CARTÃO DELA</b>\n\n"
     "Parcelamento maior nas compras da Amazon e cupom de 35% (até R$ 50) na "
     "primeira compra com o cartão: <code>{cupom}</code>."),
)

_BENEFICIOS_CARTAO_AMAZON = (
    "🎁 <b>Vantagens informadas pela Amazon:</b>\n"
    "• 35% off na 1ª compra com o cartão, até R$ 50 (cupom <code>{cupom}</code>)\n"
    "• Cartão Amazon Prime em até 21x sem juros\n"
    "• Cartão Amazon em até 18x sem juros"
)

_AVISO_CARTAO = ("<i>Sujeito a análise de crédito. O cupom vale só na primeira compra "
                 "de quem pedir o cartão a partir de 19/11/2026; confira as regras "
                 "na página da Amazon antes de pedir.</i>")


def postar_cartao_amazon(link_afiliado: str, variante=0) -> None:
    cupom = html.escape(config.CARTAO_AMAZON_CUPOM)
    postar_assinatura(
        link_afiliado, tuple(m.format(cupom=cupom) for m in _MENSAGENS_CARTAO_AMAZON),
        _BENEFICIOS_CARTAO_AMAZON.format(cupom=cupom),
        "💳 Pedir o Cartão Amazon", "Cartão Amazon", variante, aviso=_AVISO_CARTAO)


_MENSAGENS_CLAUDE_PRO = (
    ("🤖 <b>CLAUDE PRO GRÁTIS POR 1 SEMANA</b>\n\n"
     "Temos poucos passes de convidado do Claude, a IA da Anthropic: cada um "
     "libera uma semana grátis do plano Pro. Quem chegar primeiro leva."),
)

_BENEFICIOS_CLAUDE_PRO = (
    "🎁 <b>No plano Pro:</b>\n"
    "• Muito mais uso do Claude que no plano grátis\n"
    "• Acesso aos modelos mais avançados\n"
    "• Ajuda com textos, estudos, planilhas e programação"
)

_AVISO_CLAUDE_PRO = ("<i>Só existem 3 passes; se acabarem, o link deixa de valer. "
                     "Depois da semana grátis o plano é pago, em dólar. Se você "
                     "assinar, o canal ganha créditos de uso do Claude.</i>")


_MENSAGENS_ALERTA_BOT = (
    ("🔔 <b>AVISE-ME QUANDO BAIXAR</b>\n\n"
     "Está de olho em um produto mas o preço ainda não convenceu? Mande o link "
     "para o nosso bot e diga quanto quer pagar: ele acompanha o preço e te "
     "chama no privado quando chegar lá."),
    ("🔔 <b>PARE DE CONFERIR O PREÇO TODO DIA</b>\n\n"
     "Nosso bot de alertas faz isso por você. Cole o link do produto do "
     "Mercado Livre e, se quiser, o preço que você quer pagar. Quando baixar de "
     "verdade, você recebe a mensagem."),
)

_BENEFICIOS_ALERTA_BOT = (
    "✅ <b>Como funciona:</b>\n"
    "• Cole o link do produto e o preço desejado, ex.: <code>199,90</code>\n"
    "• Sem preço, ele avisa quando for o menor preço real do histórico\n"
    "• Também aceita palavras, como <i>air fryer</i> ou <i>fone bluetooth</i>"
)

_AVISO_ALERTA_BOT = ("<i>Grátis. Guardamos só o número do seu chat, e o /parar apaga "
                     "tudo. Por enquanto os alertas de preço são do Mercado Livre.</i>")


def postar_alerta_bot(link: str, variante=0) -> None:
    postar_assinatura(link, _MENSAGENS_ALERTA_BOT, _BENEFICIOS_ALERTA_BOT,
                      "🔔 Criar meu alerta", "Bot de alertas", variante,
                      aviso=_AVISO_ALERTA_BOT)


def postar_claude_pro(link: str, variante=0) -> None:
    postar_assinatura(link, _MENSAGENS_CLAUDE_PRO, _BENEFICIOS_CLAUDE_PRO,
                      "🤖 Pegar a semana grátis", "Claude Pro", variante,
                      aviso=_AVISO_CLAUDE_PRO)


def canal_cupons():
    """Canal só de cupons (@CanalTaBaratoCupons); sem ele, o canal principal."""
    return config.TELEGRAM_CANAL_CUPONS or config.TELEGRAM_CHANNEL


def linhas_do_cupom(cupom: dict) -> list:
    """Regra do cupom em linhas fixas: desconto, compra mínima, máximo, aviso e validade.

    Aceita a condição dos cupons do Mercado Livre ("Compra mínima R$ 599 ·
    Limite de R$ 300 · ative…") e a do radar ("R$ 200 OFF · compra mínima
    R$ 500 · máximo R$ 60 · Só no cartão Mercado Pago").
    """
    linhas = []
    for parte in str(cupom.get("condicao") or "").split("·"):
        parte = " ".join(parte.split()).rstrip(".")
        baixo = parte.lower()
        if not parte or baixo.startswith("ative na página") or baixo.startswith("confira"):
            continue
        if baixo.startswith("sem compra mínima"):
            linhas.append("🛒 Sem compra mínima")
        elif baixo.startswith("compra mínima"):
            linhas.append("🛒 Compra mínima " + parte[len("compra mínima"):].strip())
        elif baixo.startswith("limite de") or baixo.startswith("máximo"):
            valor = parte.split(" ", 2)[-1] if baixo.startswith("limite de") else parte[len("máximo"):].strip()
            linhas.append("🔝 Desconto máximo " + valor)
        elif re.search(r"\bOFF\b", parte, re.I):
            linhas.append("💸 " + parte)
        else:
            linhas.append("💳 " + parte)
    expira = cupom.get("expira_em")
    if expira:
        try:
            quando = datetime.fromtimestamp(int(expira), ZoneInfo("America/Sao_Paulo")).strftime("%d/%m")
            linhas.append(f"⏰ Válido até {quando}")
        except (TypeError, ValueError, OverflowError, OSError):
            pass
    return linhas


def linha_resumo_cupom(cupom: dict) -> str:
    """Uma linha curta (texto puro) do cupom para o resumo nas redes."""
    codigo = str(cupom.get("codigo") or "").strip()
    titulo = " ".join(str(cupom.get("titulo") or "").split())
    partes = [" ".join(p.split()).rstrip(".") for p in str(cupom.get("condicao") or "").split("·")]
    desconto = titulo if titulo and titulo != codigo else next(
        (p for p in partes if re.search(r"\bOFF\b", p, re.I)), "")
    linha = f"• {cupom.get('fonte') or 'Loja'}: " + (desconto or "cupom")
    if codigo:
        linha += f" · código {codigo}"
    minimo = next((p for p in partes if p.lower().startswith("compra mínima")), "")
    if minimo:
        linha += " (mín. " + minimo[len("compra mínima"):].strip() + ")"
    return linha


def texto_resumo_redes(cupons: list, link: str) -> tuple:
    """Cabeçalho, linhas dos cupons e o rodapé com o link da página de cupons."""
    return ("🎟 CUPONS DO MOMENTO", [linha_resumo_cupom(c) for c in cupons],
            "👉 Ative com o nosso link: " + link)


def imagem_resumo_cupons(cupons: list):
    """Logo da loja com mais cupons no resumo."""
    contagem = {}
    for cupom in cupons:
        contagem[cupom.get("fonte")] = contagem.get(cupom.get("fonte"), 0) + 1
    return imagem_cupom(max(contagem, key=contagem.get)) if contagem else None


def texto_cupom(cupom: dict, html_ok: bool = True) -> str:
    """Post do cupom (Telegram em HTML; nas outras redes em texto puro)."""
    esc = html.escape if html_ok else (lambda t: t)
    fonte = esc(str(cupom.get("fonte") or "loja").upper())
    codigo = str(cupom.get("codigo") or "").strip()
    titulo = str(cupom.get("titulo") or "").strip()[:120]
    linhas = [f"🎟 <b>CUPOM DISPONÍVEL · {fonte}</b>" if html_ok else f"🎟 CUPOM DISPONÍVEL · {fonte}", ""]
    if codigo:
        linhas.append(f"🔑 Código: <code>{esc(codigo)}</code>" if html_ok else f"🔑 Código: {codigo}")
        if titulo and titulo != codigo:
            linhas.append(f"🏷 {esc(titulo)}")
    elif titulo:
        linhas.append(f"🏷 <b>{esc(titulo)}</b>" if html_ok else f"🏷 {titulo}")
    linhas += [esc(l) for l in linhas_do_cupom(cupom)]
    linhas.append("")
    if codigo:
        linhas.append("👉 Copie o código e use no carrinho.")
    else:
        # Cupom de ativar (Mercado Livre): não tem código para digitar.
        botao = "Ativar cupom" if html_ok else "o link abaixo"
        linhas += ["✅ Não precisa de código:",
                   f"1️⃣ Toque em {botao} e entre na sua conta",
                   "2️⃣ Na página de cupons, toque em Aplicar neste cupom",
                   "3️⃣ Compre normalmente: o desconto entra sozinho no carrinho"]
    # No Telegram, a hashtag da loja filtra os cupons daquela loja.
    tag = _HASHTAGS_LOJA.get(str(cupom.get("fonte") or ""), "") if html_ok else ""
    if tag:
        linhas += ["", tag]
    return "\n".join(linhas)


IMAGENS_CUPOM = {"Mercado Livre": "mercadolivre", "Shopee": "shopee", "Amazon": "amazon"}


def imagem_cupom(fonte):
    """Imagem do cupom com o logo da loja (site/public/img/cupom-<loja>.jpg)."""
    slug = IMAGENS_CUPOM.get(str(fonte or ""))
    return f"https://canaltabarato.com.br/img/cupom-{slug}.jpg" if slug else None


def linha_votos_cupom(cupom_id):
    """Botões "funcionou / não funcionou"; o Worker do canal conta os votos
    (telegram-control/src/votos.js) e o site usa para ordenar os cupons."""
    cupom_id = str(cupom_id or "")
    dados = [f"cv:{voto}:{cupom_id}" for voto in (1, 0)]
    if not cupom_id or any(len(d.encode("utf-8")) > 64 for d in dados):
        return None
    return [{"text": "👍 Funcionou", "callback_data": dados[0]},
            {"text": "👎 Não funcionou", "callback_data": dados[1]}]


def postar_cupom(cupom: dict, link_afiliado: str) -> None:
    """Cupom no canal de cupons: foto da loja, código para copiar e botão para ativar."""
    link_afiliado = seguranca.validar_url_https_publica(link_afiliado, "Link do cupom")
    codigo = str(cupom.get("codigo") or "").strip()
    texto = texto_cupom(cupom) + "\n⏳ Pode acabar a qualquer momento."
    # Com código: "Copiar código" (copia com um toque) e "Ativar na loja".
    botoes = ([[{"text": "📋 Copiar código", "copy_text": {"text": codigo}}],
               [{"text": "🛒 Ativar na loja", "url": link_afiliado}]] if codigo
              else [[{"text": "✅ Ativar cupom", "url": link_afiliado}]])
    if cupom.get("produtos"):
        import mercadolivre_api
        produtos = mercadolivre_api.etiqueta_do_canal(cupom["produtos"], TRACKING_ID)
        botoes.append([{"text": "🛍 Ver produtos do cupom", "url": produtos}])
    votos = linha_votos_cupom(cupom.get("id"))
    if votos:
        botoes.append(votos)
    marcacao = {"inline_keyboard": botoes}
    imagem = imagem_cupom(cupom.get("fonte"))
    corpo = {}
    if imagem:
        corpo = requests.post(API.format(token=config.TELEGRAM_BOT_TOKEN, metodo="sendPhoto"), json={
            "chat_id": canal_cupons(), "photo": imagem, "caption": texto[:1024],
            "parse_mode": "HTML", "reply_markup": marcacao,
        }, timeout=30).json()
    if not corpo.get("ok"):
        # Sem imagem (ou o Telegram não baixou a foto): vai em texto.
        corpo = requests.post(API.format(token=config.TELEGRAM_BOT_TOKEN, metodo="sendMessage"), json={
            "chat_id": canal_cupons(), "text": texto, "disable_web_page_preview": True,
            "parse_mode": "HTML", "reply_markup": marcacao,
        }, timeout=30).json()
    if not corpo.get("ok"):
        raise RuntimeError(seguranca.redigir_segredos(f"Telegram recusou cupom: {corpo}"))
    return (corpo.get("result") or {}).get("message_id")


def editar_post_cupom(mensagem_id, texto, marcacao):
    """Edita a legenda (post com foto) ou, se o post for só texto, o texto."""
    url = API.format(token=config.TELEGRAM_BOT_TOKEN, metodo="editMessageCaption")
    corpo = requests.post(url, json={"chat_id": canal_cupons(), "message_id": int(mensagem_id),
                                     "caption": texto[:1024], "parse_mode": "HTML", "reply_markup": marcacao},
                          timeout=30).json()
    if not corpo.get("ok") and "not modified" not in str(corpo.get("description", "")):
        corpo = requests.post(API.format(token=config.TELEGRAM_BOT_TOKEN, metodo="editMessageText"), json={
            "chat_id": canal_cupons(), "message_id": int(mensagem_id), "text": texto,
            "parse_mode": "HTML", "reply_markup": marcacao}, timeout=30).json()
    return corpo


def encerrar_cupom(cupom: dict, mensagem_id) -> None:
    """Edita o alerta do cupom: título "encerrado" e sem o botão de resgate."""
    fonte = html.escape(str(cupom.get("fonte") or "loja"))
    codigo = html.escape(str(cupom.get("codigo") or "").strip())
    titulo = html.escape(str(cupom.get("titulo") or "").strip()[:180])
    linhas = [f"❌ <b>CUPOM ENCERRADO · {fonte.upper()}</b>", ""]
    if codigo:
        linhas.append(f"🔑 <s>{codigo}</s>")
    elif titulo:
        linhas.append(f"🎟 <s>{titulo}</s>")
    linhas += ["", "Este cupom acabou ou saiu da página da loja. Fique de olho no canal: "
               "avisamos os próximos assim que aparecerem."]
    corpo = editar_post_cupom(mensagem_id, "\n".join(linhas), {"inline_keyboard": []})
    # "message is not modified" = já estava encerrada: tudo certo.
    if not corpo.get("ok") and "not modified" not in str(corpo.get("description", "")):
        raise RuntimeError(seguranca.redigir_segredos(f"Telegram recusou editar o cupom: {corpo}"))


def _bloco_resumo_cupom(cupom: dict, link: str = None, agora=None) -> str:
    """Um cupom do resumo: desconto em destaque (com o link) e a regra embaixo."""
    codigo = str(cupom.get("codigo") or "").strip()
    titulo = " ".join(str(cupom.get("titulo") or "").split())[:90]
    regras = linhas_do_cupom({**cupom, "expira_em": None})
    if not titulo or titulo == codigo:
        titulo = next((r[2:] for r in regras if r.startswith("💸 ")), "") or "Cupom disponível"
    # "15% OFF em Limpeza" vira "15% OFF · Limpeza".
    partes = re.fullmatch(r"((?:R\$ ?[\d.,]+|\d+ ?%) OFF)\s*(?:em\s+)?(.*)", titulo, re.IGNORECASE)
    desconto, onde = partes.groups() if partes else (titulo, "")
    if onde.lower() == "multicategoria":
        onde = "várias categorias"
    elif codigo and re.sub(r"^com\s+", "", onde, flags=re.IGNORECASE).upper() == codigo.upper():
        onde = ""   # "30% OFF com GARANTIDO": o código já tem a linha dele
    elif onde.isupper() and (" " in onde or len(onde) > 4):
        onde = onde.capitalize()   # "IBRAMED" sozinho parecia um código para copiar
    destaque = f"<b>{html.escape(desconto)}</b>"
    if link:
        alvo = html.escape(seguranca.validar_url_https_publica(link, "Link do cupom"), quote=True)
        destaque = f'<a href="{alvo}">{destaque}</a>'
    linhas = [f"🏷 {destaque}" + (f" · {html.escape(onde)}" if onde else "")]
    if codigo:
        linhas.append(f"🔑 Código: <code>{html.escape(codigo)}</code>")
    minimo = next((r[2:] for r in regras if r.startswith("🛒 ")), "")
    maximo = next((r[len("🔝 Desconto máximo "):] for r in regras if r.startswith("🔝 ")), "")
    # Em "R$ 350 OFF", o limite de R$ 350 só repete o desconto.
    if maximo and re.sub(r"\D", "", maximo) == re.sub(r"\D", "", desconto) and "%" not in desconto:
        maximo = ""
    regra = " · ".join(filter(None, (minimo, f"desconto até {maximo}" if maximo else "")))
    if regra:
        linhas.append(html.escape(regra[:1].upper() + regra[1:]))
    linhas += [html.escape(r[2:]) for r in regras if r.startswith("💳 ")][:1]
    try:
        fuso = ZoneInfo("America/Sao_Paulo")
        dias = (datetime.fromtimestamp(int(cupom["expira_em"]), fuso).date()
                - (agora or datetime.now(fuso)).date()).days
        if dias in (0, 1):
            linhas.append("⏰ Acaba hoje" if dias == 0 else "⏰ Acaba amanhã")
    except (KeyError, TypeError, ValueError, OverflowError, OSError):
        pass
    # "R$ 79,9" vira "R$ 79,90".
    return "\n".join([linhas[0], *(re.sub(r"(R\$ ?[\d.]+,\d)(?!\d)", r"\g<1>0", linha) for linha in linhas[1:])])


def texto_resumo_cupons(cupons: list, links: dict, agora=None) -> str:
    """Um bloco por cupom, com espaço entre eles; o nome da loja aparece uma vez só."""
    lojas = list(dict.fromkeys(str(c["fonte"]) for c in cupons))
    titulo = "CUPONS ATIVOS" if len(cupons) > 1 else "CUPOM ATIVO"
    blocos = [f"🎟 <b>{titulo}" + (f" · {html.escape(lojas[0].upper())}" if len(lojas) == 1 else "") + "</b>"]
    for loja in lojas:
        if len(lojas) > 1:
            blocos.append(f"<b>{html.escape(loja.upper())}</b>")
        blocos += [_bloco_resumo_cupom(c, links.get(c["id"]), agora) for c in cupons if str(c["fonte"]) == loja]
    com_codigo = [c for c in cupons if str(c.get("codigo") or "").strip()]
    rodape = ["👆 Toque no desconto para abrir."]
    if com_codigo:
        rodape.append("🔑 Toque no código para copiar.")
    if len(com_codigo) < len(cupons):
        rodape.append("✅ " + ("Os outros não têm" if com_codigo else "Não precisa de")
                      + " código: é só ativar na página da loja.")
    return "\n\n".join([*blocos, "\n".join(rodape)])


def postar_resumo_cupons(cupons: list, links: dict, link_todos: str = None) -> None:
    """Resumo dos cupons ativos; cada um tem o seu link (lista de produtos ou resgate)."""
    dados = {"chat_id": canal_cupons(), "text": texto_resumo_cupons(cupons, links),
             "parse_mode": "HTML", "disable_web_page_preview": True}
    botao = link_todos or links.get(cupons[0]["id"])
    if botao:
        dados["reply_markup"] = {"inline_keyboard": [[{
            "text": "🎟 Ver todos os cupons" if link_todos else "🎟 Ver cupom", "url": botao
        }]]}
    resposta = requests.post(API.format(token=config.TELEGRAM_BOT_TOKEN,
                                        metodo="sendMessage"), json=dados, timeout=30)
    if not resposta.json().get("ok"):
        raise RuntimeError("Telegram recusou resumo de cupons")
