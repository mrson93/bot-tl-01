"""Texto dos posts com jeito de conversa, feito só de fatos da oferta.

Nada aqui dá opinião nem finge experiência ("comprei e amei"): a abertura usa
preço, desconto, compras informadas pela loja ou uma pergunta sobre o tipo de
produto. A escolha depende da oferta, para sair igual em todas as redes.
"""
import re

import desempenho

# Tipo (desempenho.tipo_produto) → nome na frase e se é feminino.
_NOMES = {
    "creatina": ("Creatina", True), "whey": ("Whey", False), "air fryer": ("Air fryer", True),
    "perfume": ("Perfume", False), "body splash": ("Body splash", False),
    "celular": ("Celular", False), "notebook": ("Notebook", False), "tablet": ("Tablet", False),
    "impressora": ("Impressora", True), "fone": ("Fone", False),
    "caixa de som": ("Caixa de som", True), "relogio": ("Relógio", False),
    "camera": ("Câmera de segurança", True), "projetor": ("Projetor", False),
    "tv": ("Smart TV", True), "aspirador": ("Aspirador", False),
    "ventilador": ("Ventilador", False), "lavadora": ("Máquina de lavar", True),
    "liquidificador": ("Liquidificador", False), "micro-ondas": ("Micro-ondas", False),
    "tenis": ("Tênis", False), "garrafa": ("Garrafa", True), "racao": ("Ração", True),
    "protetor solar": ("Protetor solar", False),
}
_SOBRAS = {"a", "o", "e", "de", "da", "do", "das", "dos", "com", "c/", "para", "p/", "por", "em",
           "no", "na", "ou", "fps", "sem", "um", "uma", "+", "&"}
_TAMANHO = re.compile(
    r"\bfps\s?\d+\b|\b\d{2,}\s?g\b|\b\d+(?:[.,]\d+)?\s?(?:kg|ml|l|litros|gb|tb|c[áa]psulas|unidades|polegadas)\b", re.I)
_VOLTAGEM = re.compile(r"\b(?:110|127|220)\s?v\b|\bbivolt\b", re.I)


def arejar(linhas) -> str:
    """Uma linha em branco entre as informações; só os passos numerados ficam juntos."""
    texto = ""
    for linha in (str(item) for item in linhas if item):
        separador = "\n" if re.match(r"\d+\. ", linha) else "\n\n"
        texto += (separador if texto else "") + linha
    return texto


def compras_no_mes(oferta: dict) -> int:
    """"Compras no mês passado" que a própria Amazon mostra (já é um piso)."""
    try:
        return max(0, int(oferta.get("comprasMes") or 0))
    except (TypeError, ValueError):
        return 0


def texto_compras(oferta: dict) -> str:
    n = compras_no_mes(oferta)
    if n < 100:
        return ""
    quanto = "mil" if 1000 <= n < 2000 else f"{n // 1000} mil" if n >= 1000 else str(n)
    return f"mais de {quanto} compras no último mês"


def nome_curto(titulo: str, limite: int = 70) -> str:
    """Nome do produto sem a fila de palavras-chave, com tamanho e voltagem."""
    import telegram_poster as fmt
    completo = fmt.limpar_titulo(titulo, 0)
    completo = re.sub(r"(?:\.{3,}|…)+$", "", completo).strip()
    partes = [p.strip(" ()") for p in re.split(r"\s+[|–—-]\s+|,\s+|\s*\(", completo) if p.strip(" ()")]
    curto = partes[0] if partes else "Oferta"
    for parte in partes[1:]:
        # Só a marca antes do traço ("Euro Home - Conjunto de Panelas").
        if len(curto) >= 18 and len(curto.split()) >= 3:
            break
        curto = f"{curto} {parte}"
    if len(curto) > limite:
        curto = curto[:limite + 1].rsplit(" ", 1)[0]
    palavras = curto.split()
    while len(palavras) > 1 and palavras[-1].lower().strip(",.;:") in _SOBRAS:
        palavras.pop()
    curto = " ".join(palavras).rstrip(" ,;:.-–—|/")
    extras = []
    if not _TAMANHO.search(curto):
        # Só de um trecho curto (", 300g"): em "Suporta até 2 kg" não é o tamanho.
        achado = next((a for p in partes[1:] if len(p.split()) <= 4
                       and (a := _TAMANHO.search(p))), None)
        if achado:
            extras.append(achado.group(0))
    if not _VOLTAGEM.search(curto):
        # Duas voltagens no título = anúncio com escolha: não afirma nenhuma.
        voltagens = {v.lower().replace(" ", "") for v in _VOLTAGEM.findall(completo)}
        if len(voltagens) == 1:
            extras.append(_VOLTAGEM.search(completo).group(0))
    return ", ".join([curto, *extras])


def abertura(oferta: dict) -> str:
    """Primeira linha do post; vazia quando não há nada verdadeiro a dizer."""
    import telegram_poster as fmt
    historico = fmt._texto_historico(oferta)
    if historico:
        return historico
    titulo = str(oferta.get("productName") or "")
    nome, feminino = _NOMES.get(desempenho.tipo_produto(oferta), ("", False))
    opcoes = []
    preco = fmt._numero(oferta.get("price"))
    patamar = next((p for p in fmt._PATAMARES if preco < p), 0)
    if patamar and preco >= patamar * 0.85:
        valor = f"por menos de R$ {fmt._milhar(patamar)}{fmt.sufixo_preco(oferta)}"
        opcoes += ([f"{nome} {valor} 👀", f"{nome} saindo {valor}"] if nome
                   else [f"P{valor[1:]} 👀", f"Esse tá {valor}"])
    desconto = fmt.desconto_real(oferta)
    if desconto >= 50:
        metade = "pela metade do preço" if desconto == 50 else "por menos da metade do preço"
        opcoes += ([f"{nome} {metade}", f"Achei {nome[0].lower() + nome[1:]} {metade}"]
                   if nome and nome != "Smart TV" else [f"Saindo {metade}", f"Esse tá {metade}"])
    if compras_no_mes(oferta) >= 1000:
        compras = texto_compras(oferta)
        if nome and nome != "Smart TV":
            opcoes.append(f"{'Essa' if feminino else 'Esse'} {nome[0].lower() + nome[1:]} teve {compras}")
        else:
            opcoes += [compras[0].upper() + compras[1:], f"Esse aqui teve {compras}"]
    # Pergunta ou frase sobre o tipo: só sem fato, senão as mesmas duas de
    # cada categoria se repetem. A de esporte não serve para suplemento.
    if not opcoes and (nome or desempenho.classificar_produto(oferta)[0] != "esporte"):
        opcoes = [f.capitalize() for f in desempenho.chamadas_curtas(oferta)]
    if not opcoes:
        return ""
    chave = str(oferta.get("oferta_id") or titulo)
    return opcoes[sum((i + 1) * ord(c) for i, c in enumerate(chave)) % len(opcoes)]


def item_vendas(oferta: dict) -> str:
    """Prova social para a linha de reputação, sem repetir a abertura."""
    import telegram_poster as fmt
    if oferta.get("sales"):
        return f"🛍️ {fmt._milhar(oferta['sales'])} vendidos"
    compras = texto_compras(oferta)
    if not compras or "compras no último mês" in fmt.chamada_inicial(oferta):
        return ""
    return f"🛍️ {compras[0].upper()}{compras[1:]}"
