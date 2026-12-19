"""Criativos para anúncio do canal no Meta, com preços reais que saíram no canal.

Gancho dos anúncios de canais de ofertas que rodam há semanas na Biblioteca de
Anúncios: "olha os preços de X que saíram no canal" + "a gente não vende nada"
+ aviso de que preço muda rápido. Tudo vem do histórico do site: só aparece
produto que de fato foi postado nos últimos 7 dias, com o preço daquele dia.

Uso:  python3 criativos_anuncio.py [--dias 7] [--saida criativos]
Gera, por tema, feed 1080x1080, story 1080x1920 e textos.txt (texto principal,
título, descrição e link para cada versão da página /entrar).
"""
import argparse
import json
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

from PIL import Image, ImageDraw, ImageOps

import design

BANCO = "canaltabarato-ofertas"
SITE = "https://canaltabarato.com.br"
FUSO = timezone(timedelta(hours=-3))
LIMITE_BYTES = 900_000
AVISO = "Preços do dia em que cada oferta saiu. Preço e estoque mudam rápido."
# Mesma regra da versão b do /entrar: "de" acima de 3x o preço costuma ser inflado.
SQL = """SELECT id,title,price,original_price,image_url,category,source,published_at
FROM offers WHERE published_at>={desde} AND availability!='unavailable' AND image_url!=''
AND price>=50 AND original_price>price AND original_price<=price*3
ORDER BY price DESC,published_at DESC LIMIT 300"""
TEMAS = {
    "geral": "Olha os preços que saíram no canal esta semana",
    "eletronicos": "Olha os preços de celular, TV e eletrônicos que saíram no canal",
    "casa": "Olha os preços de coisas pra casa que saíram no canal",
    "cozinha": "Olha os preços de cozinha que saíram no canal",
    "beleza": "Olha os preços de beleza que saíram no canal",
    "esportes": "Olha os preços de esporte que saíram no canal",
    "moda": "Olha os preços de moda que saíram no canal",
    "infantil": "Olha os preços pra criançada que saíram no canal",
}
NOMES_TEMA = {"geral": "ofertas", "eletronicos": "celular, TV e eletrônicos", "casa": "casa",
              "cozinha": "cozinha", "beleza": "beleza", "esportes": "esporte", "moda": "moda",
              "infantil": "itens infantis"}


def buscar_ofertas(dias=7, agora=None):
    desde = int((agora or time.time()) - dias * 86400)
    saida = subprocess.run(
        ["npx", "wrangler", "d1", "execute", BANCO, "--remote", "--json",
         "--command", SQL.format(desde=desde)],
        capture_output=True, text=True, check=True, timeout=120)
    dados = json.loads(saida.stdout)
    dados = dados if isinstance(dados, list) else [dados]
    return dados[0].get("results", [])


def nome_curto(titulo, palavras=6, limite=46):
    """Começo legível do título, sem cortar palavra no meio."""
    texto = design.titulo_legivel(" ".join(str(titulo or "").split()))
    texto = re.split(r"\s[-|–]\s|,", texto)[0]
    # "iPhone 16 (256 GB)" vira "iPhone 16 256 GB": parêntese cortado no meio fica feio.
    texto = " ".join(texto.replace("(", " ").replace(")", " ").split())
    partes = texto.split()[:palavras]
    while partes and len(" ".join(partes)) > limite:
        partes.pop()
    curto = " ".join(partes) or texto[:limite]
    return re.sub(r"\b(com|de|da|do|e|para|pra|c/)$", "", curto, flags=re.I).strip()


def dia(segundos):
    n = float(segundos or 0)
    if n > 1e11:
        n /= 1000
    return datetime.fromtimestamp(n, FUSO).strftime("%d/%m") if n else ""


def escolher(ofertas, quantidade):
    """As mais caras (chamam mais atenção no anúncio), sem repetir o mesmo produto."""
    vistos, escolhidas = set(), []
    for oferta in sorted(ofertas, key=lambda o: -float(o.get("price") or 0)):
        chave = nome_curto(oferta.get("title"), 4).lower()
        if not chave or chave in vistos:
            continue
        vistos.add(chave)
        escolhidas.append(oferta)
        if len(escolhidas) == quantidade:
            break
    return escolhidas


def temas(ofertas, minimo=4, maximo=3):
    """'geral' e as categorias com mais ofertas da semana (com nome de tema)."""
    grupos = {"geral": list(ofertas)}
    contagem = {}
    for oferta in ofertas:
        cat = str(oferta.get("category") or "")
        if cat in TEMAS and cat != "geral":
            contagem.setdefault(cat, []).append(oferta)
    for cat, lista in sorted(contagem.items(), key=lambda par: -len(par[1]))[:maximo]:
        if len(escolher(lista, minimo)) >= minimo:
            grupos[cat] = lista
    return grupos


def textos(tema, ofertas):
    """Texto principal, título e descrição para as versões b e c do /entrar."""
    itens = [f"{nome_curto(o['title'], 6, 40)} por {design.preco_texto(o['price'])}"
             for o in ofertas[:5]]
    lista = ", ".join(itens[:-1]) + f" e {itens[-1]}" if len(itens) > 1 else "".join(itens)
    nome = NOMES_TEMA.get(tema, "ofertas")
    rodape = ("A gente não vende nada: avisa as promoções e você compra direto na loja. "
              "Entra grátis no canal do Tá Barato no Telegram e pega a próxima antes de acabar.\n\n"
              f"{AVISO} Contém links de afiliado.")
    de = "" if tema == "geral" else f" de {nome}"
    b = f"Olha os preços{de} que saíram no canal esta semana 👇 {lista}.\n{rodape}"
    c = (f"Vai comprar {'celular, TV ou notebook' if tema in ('geral', 'eletronicos') else nome} "
         f"este mês? Não compre antes de ver o canal 👇 Esta semana saiu {lista}.\n{rodape}")
    campanha = f"utm_source=meta&utm_medium=anuncio&utm_campaign=canal-{tema}"
    return (
        f"TEMA: {tema}\n\n"
        f"== Anúncio 1 (preços que saíram) → {SITE}/entrar?v=b&{campanha}\n"
        f"Texto principal:\n{b}\n\n"
        "Título: Canal de ofertas grátis no Telegram\n"
        "Descrição: Ofertas conferidas no histórico de preço\n"
        "Botão: Saiba mais\n\n"
        f"== Anúncio 2 (intenção de compra) → {SITE}/entrar?v=c&{campanha}\n"
        f"Texto principal:\n{c}\n\n"
        "Título: Não compre antes de ver o canal\n"
        "Descrição: Grátis, sem spam e sai quando quiser\n"
        "Botão: Saiba mais\n\n"
        "Ofertas usadas (conferir antes de subir):\n"
        + "\n".join(f"- {dia(o.get('published_at'))} · {design.preco_texto(o['price'])} · "
                    f"{' '.join(str(o['title']).split())[:90]}" for o in ofertas)
        + "\n"
    )


def _linha(canvas, caixa, oferta, foto):
    """Cartão branco: foto à esquerda, nome, preço grande e 'saiu em DD/MM'."""
    draw = ImageDraw.Draw(canvas)
    x0, y0, x1, y1 = caixa
    draw.rounded_rectangle(caixa, radius=28, fill=design.BRANCO)
    lado = y1 - y0 - 32
    if foto is not None:
        ajustada = ImageOps.contain(foto, (lado, lado), Image.Resampling.LANCZOS)
        canvas.paste(ajustada, (x0 + 16 + (lado - ajustada.width) // 2,
                                y0 + 16 + (lado - ajustada.height) // 2))
    tx = x0 + lado + 44
    largura = x1 - tx - 28
    altura = y1 - y0
    nome = nome_curto(oferta.get("title"), 8, 60)
    linhas, f_nome = design.ajustar(draw, nome, largura, round(altura * 0.36), (40, 36, 32, 30),
                                    peso="semi", max_linhas=2, cortar=True)
    y = y0 + round(altura * 0.12)
    for linha in linhas:
        draw.text((tx, y), linha, font=f_nome, fill=design.TINTA)
        y += design.altura_linha(f_nome)
    f_preco = design.fonte(min(72, round(altura * 0.28)), "forte")
    draw.text((tx, y + 6), design.preco_texto(oferta["price"]), font=f_preco, fill=design.TINTA)
    y += round(f_preco.size * 1.05) + 6
    draw.text((tx, y + 4), f"saiu no canal em {dia(oferta.get('published_at'))}",
              font=design.fonte(30, "semi"), fill=design.CINZA)


def arte(titulo, ofertas, fotos, altura):
    """Feed (altura 1080, 3 ofertas) ou story (1920, 4 ofertas)."""
    canvas = Image.new("RGB", (design.LARGURA, altura), design.AMARELO)
    draw = ImageDraw.Draw(canvas)
    topo = design.logo(canvas, 40 if altura < 1500 else 150, altura=84)
    linhas, f = design.ajustar(draw, titulo, 960, 200 if altura < 1500 else 280,
                               (76, 70, 64, 58, 52), peso="forte", max_linhas=3, cortar=True)
    y = design.texto_centro(draw, topo + 24, linhas, f)
    rodape = 190 if altura < 1500 else 360
    n = len(ofertas)
    vao = 20
    alto = (altura - rodape - (y + 28) - vao * (n - 1)) // max(1, n)
    for i, (oferta, foto) in enumerate(zip(ofertas, fotos)):
        y0 = y + 28 + i * (alto + vao)
        _linha(canvas, (design.MARGEM, y0, design.LARGURA - design.MARGEM, y0 + alto), oferta, foto)
    base = altura - rodape + 30
    design.pilula(draw, (design.LARGURA // 2, base + 40), "Entre grátis no canal do Telegram",
                  design.fonte(44, "forte"), fundo=design.VERMELHO, folga=36, altura=80)
    design.texto_centro(draw, base + 100, "Preços do dia em que saíram. Mudam rápido.",
                        design.fonte(30, "semi"), design.TINTA)
    return canvas


CAMPANHA_CARROSSEL = "utm_source=meta&utm_medium=anuncio&utm_campaign=produtos"


def link_loja(oferta):
    """Link do cartão: /go/<id> do site, que conta o clique e redireciona na
    hora para o link de afiliado da loja (ou para a página da oferta, se acabou)."""
    return f"{SITE}/go/{quote(str(oferta['id']), safe='')}"


def cartao_produto(oferta, foto):
    """Um cartão do carrossel: foto grande, nome, preço do dia e 'Ver na loja'."""
    canvas = Image.new("RGB", (design.LARGURA, design.LARGURA), design.AMARELO)
    draw = ImageDraw.Draw(canvas)
    m = design.MARGEM
    draw.rounded_rectangle((m, m, design.LARGURA - m, 640), radius=36, fill=design.BRANCO)
    if foto is not None:
        ajustada = ImageOps.contain(foto, (design.LARGURA - 2 * m - 80, 640 - m - 60),
                                    Image.Resampling.LANCZOS)
        canvas.paste(ajustada, ((design.LARGURA - ajustada.width) // 2,
                                m + 30 + (640 - m - 60 - ajustada.height) // 2))
    linhas, f = design.ajustar(draw, nome_curto(oferta.get("title"), 9, 70), 960, 120,
                               (50, 46, 42, 38), peso="forte", max_linhas=2, cortar=True)
    y = design.texto_centro(draw, 668, linhas, f)
    f_preco = design.fonte(96, "forte")
    draw.text((design.LARGURA // 2, y + 12), design.preco_texto(oferta["price"]), font=f_preco,
              fill=design.TINTA, anchor="mt")
    design.texto_centro(draw, y + 122, f"saiu no canal em {dia(oferta.get('published_at'))}",
                        design.fonte(32, "semi"), design.CINZA)
    design.pilula(draw, (design.LARGURA // 2, 1000), "Ver na loja  »", design.fonte(48, "forte"),
                  fundo=design.VERMELHO, folga=48, altura=84)
    return canvas


def cartao_redes():
    """Último cartão: chama para a página com o canal e as redes sociais."""
    canvas = Image.new("RGB", (design.LARGURA, design.LARGURA), design.AMARELO)
    draw = ImageDraw.Draw(canvas)
    fim = design.logo(canvas, 170, altura=150)
    y = design.texto_centro(draw, fim + 60, ["Quer as próximas?"], design.fonte(84, "forte"))
    y = design.texto_centro(draw, y + 30, ["Ofertas conferidas todo dia, grátis,",
                                           "no canal e nas nossas redes"],
                            design.fonte(44, "semi"))
    design.texto_centro(draw, y + 40, ["Telegram · Instagram · Facebook · X · Bluesky"],
                        design.fonte(38, "forte"), design.CINZA)
    design.pilula(draw, (design.LARGURA // 2, 960), "Seguir o Tá Barato  »",
                  design.fonte(48, "forte"), fundo=design.VERMELHO, folga=48, altura=84)
    return canvas


TIPOS_PRODUTO = (
    (("iphone", "celular", "smartphone", "galaxy s", "galaxy a", "motorola", "xiaomi", "redmi"), "celular"),
    (("smart tv", " tv ", "tv ", "televis"), "TV"),
    (("notebook", "macbook", "laptop"), "notebook"),
    (("ar condicionado", "ar-condicionado", "split"), "ar-condicionado"),
    (("geladeira", "refrigerador"), "geladeira"),
    (("lavadora", "máquina de lavar", "lava e seca"), "máquina de lavar"),
    (("airfryer", "air fryer", "fritadeira"), "air fryer"),
    (("fone", "headphone", "earbuds"), "fone"),
    (("smartwatch", "relógio"), "smartwatch"),
    (("console", "playstation", "xbox", "nintendo"), "videogame"),
)


def categorias_texto(ofertas):
    """'celular, TV e ar-condicionado': tipos dos produtos, na ordem do carrossel."""
    tipos = []
    for oferta in ofertas:
        titulo = f" {str(oferta.get('title') or '').lower()} "
        tipo = next((nome for chaves, nome in TIPOS_PRODUTO if any(c in titulo for c in chaves)), None)
        if tipo and tipo not in tipos:
            tipos.append(tipo)
    if not tipos:
        return ""
    return tipos[0] if len(tipos) == 1 else ", ".join(tipos[:-1]) + " e " + tipos[-1]


def textos_carrossel(ofertas):
    """Texto do anúncio e, por cartão, título, descrição e link."""
    linhas = [
        "TEXTO PRINCIPAL:",
        f"Ofertas{' em ' + categorias_texto(ofertas) if categorias_texto(ofertas) else ' boas'} "
        "que saíram no canal esta semana 👇 Arraste pro lado e veja direto na loja.",
        "",
        "Preço do dia em que cada oferta saiu no canal; confira o preço atual na loja. "
        "Contém links de afiliado.",
        "",
    ]
    for i, oferta in enumerate(ofertas, 1):
        linhas += [f"== Cartão {i} (cartao-{i}.jpg)",
                   f"Título: {nome_curto(oferta['title'], 5, 32)}",
                   f"Descrição: {design.preco_texto(oferta['price'])} em {dia(oferta.get('published_at'))}",
                   f"Link: {link_loja(oferta)}",
                   f"Produto: {' '.join(str(oferta['title']).split())[:90]}", ""]
    linhas += [f"== Cartão {len(ofertas) + 1} (cartao-redes.jpg)",
               "Título: Siga o Tá Barato",
               "Descrição: Canal e redes com ofertas todo dia",
               f"Link: {SITE}/comecar", "",
               f"Parâmetros de URL (Rastreamento): {CAMPANHA_CARROSSEL}", ""]
    return "\n".join(linhas)


def gerar_carrossel(ofertas, saida, baixar, hoje, quantidade=5):
    """Pasta carrossel/ com um cartão por produto mais caro e o cartão das redes."""
    escolhidas, fotos = [], []
    for oferta in escolher(ofertas, quantidade * 2):
        foto = baixar(oferta.get("image_url"))
        if foto is not None:
            escolhidas.append(oferta)
            fotos.append(foto)
        if len(escolhidas) == quantidade:
            break
    if len(escolhidas) < 3:
        return None
    pasta = Path(saida) / hoje / "carrossel"
    pasta.mkdir(parents=True, exist_ok=True)
    for i, (oferta, foto) in enumerate(zip(escolhidas, fotos), 1):
        (pasta / f"cartao-{i}.jpg").write_bytes(design.jpeg(cartao_produto(oferta, foto), LIMITE_BYTES))
    (pasta / "cartao-redes.jpg").write_bytes(design.jpeg(cartao_redes(), LIMITE_BYTES))
    (pasta / "textos.txt").write_text(textos_carrossel(escolhidas), encoding="utf-8")
    return pasta


def gerar(ofertas, saida, baixar=None, agora=None):
    """Grava os criativos por tema em saida/AAAA-MM-DD/<tema>/; devolve as pastas."""
    if baixar is None:
        import story_card
        baixar = story_card._baixar_imagem
    hoje = datetime.fromtimestamp(agora or time.time(), FUSO).strftime("%Y-%m-%d")
    pastas = []
    for tema, lista in temas(ofertas).items():
        escolhidas = escolher(lista, 5)
        if len(escolhidas) < 3:
            continue
        fotos = [baixar(o.get("image_url")) for o in escolhidas]
        # Sem foto, a oferta não entra na arte (mas continua no texto).
        com_foto = [(o, f) for o, f in zip(escolhidas, fotos) if f is not None]
        if len(com_foto) < 3:
            continue
        pasta = Path(saida) / hoje / tema
        pasta.mkdir(parents=True, exist_ok=True)
        for nome, altura, qtd in (("feed-1080x1080.jpg", 1080, 3), ("story-1080x1920.jpg", 1920, 4)):
            pares = com_foto[:qtd]
            imagem = arte(TEMAS[tema], [o for o, _ in pares], [f for _, f in pares], altura)
            (pasta / nome).write_bytes(design.jpeg(imagem, LIMITE_BYTES))
        (pasta / "textos.txt").write_text(textos(tema, escolhidas), encoding="utf-8")
        pastas.append(pasta)
    carrossel = gerar_carrossel(ofertas, saida, baixar, hoje)
    if carrossel:
        pastas.append(carrossel)
    return pastas


def main(argv=None):
    args = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    args.add_argument("--dias", type=int, default=7)
    args.add_argument("--saida", default="criativos")
    opcoes = args.parse_args(argv)
    ofertas = buscar_ofertas(opcoes.dias)
    if not ofertas:
        print("Nenhuma oferta com preço real nos últimos dias; nada gerado.")
        return 1
    for pasta in gerar(ofertas, opcoes.saida):
        print(f"✅ {pasta}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
