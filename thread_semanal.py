"""Thread semanal: um assunto que ensina algo, com produtos só no último post.

O texto entra em THREADS com "aprovada": False e aparece em /admin/conteudo, onde
o dono aprova ou cancela; sem aprovação nada sai. No dia marcado, às 20h, o bot publica no
Bluesky (thread) e no Facebook (post único com imagem). A do X vai pronta no
privado do dono, que posta pelo site: um post por mensagem, com as imagens.
"""
import hashlib
import json
import re
from datetime import date, timedelta

from PIL import Image, ImageDraw

import bluesky
import buffer_x
import carrossel
import carrossel_card
import conferencia
import config
import design
import facebook
import monitor
import observabilidade
import reels
import seguranca
import shortlinks
import site_publisher
import store
import telegram_poster as fmt
import video_reel

HORAS = (20, 21, 22)
ATRASO_MAXIMO = 2      # dias em que ainda tenta, se a rede ou o site falhar
TENTATIVAS = 3         # por rede; depois disso desiste e registra a falha
QUANTIDADE = 2         # produtos no último post
ESPERA_ATE = 21        # com menos produtos que isso, a thread espera até esta hora
HORA_LEITURAS = 19     # a extensão começa a ler a Amazon e o Mercado Livre
LEITURA_VALE = 3600    # segundos; é o que o site guarda
RELER_DEPOIS = 40 * 60
MAXIMO_LEITURAS = 8    # páginas pedidas à extensão por vez
MAXIMO_CONSULTAS = 12  # ofertas conferidas por grupo
BASTAM = 5             # confirmadas por grupo
X, BLUESKY, FACEBOOK = "X Thread", "Bluesky Thread", "Facebook Thread"
DOSE_CREATINA = 3      # gramas
_CHAVE_DECISOES = "thread_decisoes"
_memo_site = {}

THREADS = (
    {
        "id": "creatina",
        "data": "2026-12-30",
        "aprovada": True,  # pelo dono, em 26/12/2026
        "capa": "Tipos de creatina: o que muda?",
        "subtitulo": "Monohidratada, micronizada, HCl e Creapure",
        "posts": (
            "Monohidratada, micronizada, HCl, Creapure… O pote muda e o preço também.\n\n"
            "Mas o que muda de verdade entre os tipos de creatina? 🧵",
            "Monohidratada: a mais estudada. É com ela que as outras são comparadas.\n\n"
            "Micronizada: a mesma monohidratada, só que em pó mais fino. Dissolve melhor no copo.",
            "HCl: outra forma de creatina. As pesquisas até agora não mostraram que ela funciona "
            "melhor que a monohidratada.\n\n"
            "Creapure: não é outro tipo. É uma marca alemã de creatina monohidratada.",
            "Pra comparar preço, esquece o tamanho do pote e faz a conta por dose:\n\n"
            "300 g ÷ 3 g = 100 doses\nR$ 39,90 ÷ 100 = R$ 0,40 por dose\n\n"
            "Um pote mais barato pode sair mais caro.",
            "A Anvisa testou 41 creatinas vendidas no Brasil: só 1 tinha menos creatina que o previsto.\n\n"
            "Já no rótulo, 40 das 41 tinham algum erro. Vale ler antes de comprar.",
        ),
        "facebook": (
            "Tipos de creatina: o que muda de verdade? 👇\n\n"
            "• Monohidratada: a mais estudada. É com ela que as outras são comparadas.\n"
            "• Micronizada: a mesma monohidratada, em pó mais fino. Dissolve melhor no copo.\n"
            "• HCl: as pesquisas até agora não mostraram que funciona melhor que a monohidratada.\n"
            "• Creapure: não é outro tipo. É uma marca alemã de monohidratada.\n\n"
            "💰 Compare por dose, não pelo pote: 300 g ÷ 3 g = 100 doses. A R$ 39,90, cada uma sai por R$ 0,40.\n\n"
            "🔎 A Anvisa testou 41 creatinas: só 1 tinha menos creatina que o previsto, mas 40 tinham "
            "algum erro no rótulo."
        ),
        "abre_produtos": "Menor preço por dose das que conferimos hoje:",
        "fecho": "Você usa qual?\n\nDúvida sobre dose? Fale com um nutricionista.",
        "produtos": "creatina",
    },
    {
        "id": "air_fryer",
        "data": "2027-01-06",
        "aprovada": True,  # pelo dono, em 26/12/2026
        "capa": "Air fryer: 4 ou 6 litros?",
        "capa_linhas": ("Air fryer:", "4 ou 6 litros?"),
        "subtitulo": "Qual tamanho serve para a sua casa",
        "posts": (
            "Air fryer de 4 ou de 6 litros?\n\n"
            "A maior custa mais. A menor pode te fazer cozinhar duas vezes.\n\n"
            "Como escolher sem errar no tamanho 🧵",
            "4 litros: costuma dar conta de até 3 pessoas no dia a dia e ocupa menos espaço na bancada.\n\n"
            "6 litros: melhor para 4 pessoas ou mais, para quem faz marmita e para assar um frango inteiro.",
            "O número da caixa nem sempre é o que cabe no cesto.\n\n"
            "A Consumer Reports, que testa produtos nos Estados Unidos, mediu uma vendida com 5,7 litros. "
            "No cesto cabiam 4,1.\n\n"
            "Ficou entre dois tamanhos? Vá no maior.",
            "Cesto lotado atrapalha: o ar quente não circula e a comida não doura por igual.\n\n"
            "Deixe espaço entre os pedaços. Se não couber, faça em duas vezes.",
            "E na conta de luz?\n\n"
            "4 litros, 1.500 W, duas vezes de 20 min: até 1 kWh\n"
            "6 litros, 1.700 W, uma vez de 20 min: até 0,57 kWh\n\n"
            "Para família grande, a pequena pode gastar mais.",
        ),
        "facebook": (
            "Air fryer de 4 ou de 6 litros? 👇\n\n"
            "• 4 litros: costuma dar conta de até 3 pessoas no dia a dia e ocupa menos espaço na bancada.\n"
            "• 6 litros: melhor para 4 pessoas ou mais, para quem faz marmita e para assar um frango inteiro.\n\n"
            "📏 O número da caixa nem sempre é o que cabe no cesto: a Consumer Reports, que testa produtos nos "
            "Estados Unidos, mediu uma vendida com 5,7 litros e no cesto cabiam 4,1.\n\n"
            "💡 Cozinhar duas vezes na pequena pode gastar mais luz que uma vez na grande.\n\n"
            "🔌 Antes de comprar, confira se é 110 V ou 220 V."
        ),
        "abre_produtos": "Menor preço por tamanho das que conferimos hoje:",
        "fecho": "Quantas pessoas comem aí na sua casa?",
        "produtos": "air_fryer",
    },
)

# Só pote de pó puro: com sabor, mistura ou kit, a conta por dose engana. Creme
# de cabelo com creatina também não é suplemento. A página do site faz a mesma
# conta (site/functions/_tema_ofertas.js); tests/creatina_titulos.json confere as duas.
_CREATINA_FORA = re.compile(
    r"\b(kit|combo|pack|c[aá]ps\w*|caps|comprimidos?|tabletes?|gom\w+|gumm\w+|balas?|whey|beta|pr[eé]|sabor\w*|"
    r"gourmet|coqueteleira|hipercal\w*|bcaa|glutamina|hmb|taurina|\d+\s*(?:x|un|unidades|potes|frascos)|"
    r"cabelos?|capilar|hidrata[cç][aã]o|queratina|shampoo|m[aá]scara|"
    r"morango|lim[aã]o|lemonade|melancia|uva|laranja|abacaxi|maracuj[aá]|frutas|tangerina|cereja|ma[cç][aã]|"
    r"baunilha|chocolate|a[cç]a[ií]|7 ?belo)\b|\+", re.IGNORECASE)


def dose_creatina(oferta):
    """Preço de uma dose de 3 g, ou None se o título não permite a conta."""
    titulo = re.sub(r"\b(?:sabor )?sem sabor\b", "", str(oferta.get("productName") or ""), flags=re.IGNORECASE)
    if not re.search(r"creatin", titulo, re.IGNORECASE) or _CREATINA_FORA.search(titulo):
        return None
    pesos = {float(n.replace(",", ".")) * (1000 if u.lower() == "kg" else 1)
             for n, u in re.findall(r"(\d+(?:[.,]\d+)?)\s*(kg|gr?s?|gramas)\b", titulo, re.IGNORECASE)}
    pesos = {p for p in pesos if p >= 100}
    preco = float(oferta.get("price") or 0)
    if len(pesos) != 1 or preco <= 0:
        return None
    return preco / (pesos.pop() / DOSE_CREATINA)


# Peça, acessório, forno e cesto duplo não respondem "4 ou 6 litros?".
_AIR_FRYER_FORA = re.compile(
    r"\b(kit|combo|compat[ií]ve(?:l|is)|pe[cç]as?|refil|papel|formas?|forro|tapete|capa|acess[oó]rios?|bot[aã]o|"
    r"suporte|oven|forno|dupl[ao] (?:cesto|gaveta|zona)|(?:cesto|gaveta)s? dupl[ao]|dual|(?:2|duas|dois) (?:cestos|gavetas))\b",
    re.IGNORECASE)
AIR_FRYER_PRECO_MINIMO = 120   # abaixo disso é peça ou anúncio errado


def litros_air_fryer(oferta):
    """Litros do título, ou None se não for air fryer de cesto com um tamanho só."""
    titulo = str(oferta.get("productName") or "")
    if (not re.search(r"\bair ?fr[iy]er|\bfritadeira", titulo, re.IGNORECASE) or _AIR_FRYER_FORA.search(titulo)
            or float(oferta.get("price") or 0) < AIR_FRYER_PRECO_MINIMO):
        return None
    litros = [float(n.replace(",", ".")) for n in
              re.findall(r"(\d{1,2}(?:[.,]\d+)?)\s*(?:l|lts?|litros?)\b", titulo, re.IGNORECASE)]
    # "4,2L ... 4 litros" é o mesmo aparelho; "4L ou 6L" não dá para saber.
    return litros[0] if litros and max(litros) - min(litros) < 1 else None


def tamanho_air_fryer(oferta):
    """"4" ou "6": a faixa que o texto da thread compara; None fora das duas."""
    litros = litros_air_fryer(oferta) or 0
    return "4" if 3.8 <= litros <= 4.6 else "6" if 5.8 <= litros <= 6.6 else None


def _no_pix(oferta) -> str:
    return " no Pix" if oferta.get("precoNoPix") else ""


def _rotulo_air_fryer(preco, oferta):
    voltagens = set(re.findall(r"\b(110|127|220)\s*v", str(oferta.get("productName")), re.IGNORECASE))
    volts = f", {voltagens.pop()} V" if len(voltagens) == 1 else ""
    litros = f"{litros_air_fryer(oferta):g}".replace(".", ",")
    return f"{reels._preco(preco)}{_no_pix(oferta)} ({litros} L{volts})"


# Cada assunto diz como medir o produto (menor é melhor), como mostrar a medida,
# os grupos (o melhor de cada um; None = os melhores entre todos) e quantos dias
# de ofertas postadas olhar, além das do site. O preço é sempre conferido na loja.
PRODUTOS = {
    "creatina": {"medir": dose_creatina, "mostrar": lambda valor, o: f"{reels._preco(valor)} por dose{_no_pix(o)}",
                 "grupo": None, "dias": 7},
    "air_fryer": {"medir": lambda o: float(o["price"]) if tamanho_air_fryer(o) else None,
                  "mostrar": _rotulo_air_fryer, "grupo": tamanho_air_fryer, "dias": 14},
}


def versao(thread) -> str:
    """Muda quando muda qualquer texto ou a data: aprovação de um texto não vale para outro."""
    partes = [thread["data"], thread["capa"], thread["subtitulo"], *thread["posts"], thread["facebook"],
              thread["abre_produtos"], thread["fecho"]]
    return hashlib.sha256("\x1f".join(partes).encode("utf-8")).hexdigest()[:16]


def aprovada(thread) -> bool:
    """A decisão do dono no painel, para este texto, vale mais que a marca do código."""
    decisao = json.loads(store._estado(_CHAVE_DECISOES) or "{}").get(thread["id"]) or {}
    if decisao.get("versao") == versao(thread):
        return decisao.get("decisao") == "aprovada"
    return thread["aprovada"]


def sincronizar() -> None:
    """Mostra as threads no painel e traz o que o dono decidiu lá."""
    if not site_publisher.esta_configurado():
        return
    decisoes = site_publisher.enviar_conteudo({"acao": "threads", "threads": [{
        "id": t["id"], "data": t["data"], "titulo": t["capa"], "subtitulo": t["subtitulo"],
        "posts": [*t["posts"], f"{t['abre_produtos']}\n\n(produtos e links, escolhidos na hora)\n\n{fmt.com_ad(t['fecho'])}"],
        "facebook": t["facebook"], "versao": versao(t), "aprovada": t["aprovada"],
        "saiu": [r for r in (X, BLUESKY, FACEBOOK) if store.campanha_enviada(t["data"], f"thread_{t['id']}", r)],
    } for t in THREADS]})["decisoes"]
    antes = {t["id"]: aprovada(t) for t in THREADS}
    store._definir_estado(_CHAVE_DECISOES, json.dumps(decisoes))
    for t in THREADS:
        if aprovada(t) != antes[t["id"]]:
            monitor.enviar_mensagem_privada(
                f"🧵 Thread \"{t['capa']}\" ({t['data'][8:]}/{t['data'][5:7]}) "
                f"{'aprovada' if aprovada(t) else 'cancelada'} pelo painel do site.\n\n"
                "Se não foi você, saia do painel e troque a senha do Google.")


def _no_prazo(thread, agora, dias=ATRASO_MAXIMO) -> bool:
    dia = date.fromisoformat(thread["data"])
    return dia <= agora.date() <= dia + timedelta(days=dias)


def da_vez(agora):
    """A thread aprovada do dia (ou atrasada até ATRASO_MAXIMO dias), ou None."""
    return next((t for t in THREADS if _no_prazo(t, agora) and aprovada(t)), None)


def vagas_no_x(agora) -> int:
    """Posts que o dono vai publicar à mão no X: o bot deixa espaço no limite de 24 h."""
    return next((len(t["posts"]) + 1 for t in THREADS if _no_prazo(t, agora, 1) and aprovada(t)), 0)


def _do_site(tema) -> list:
    """Ofertas do site inteiro sobre o assunto; uma leitura por rodada."""
    if tema not in _memo_site:
        _memo_site[tema] = []
        if site_publisher.esta_configurado():
            try:
                _memo_site[tema] = site_publisher.ler_tema(tema)
            except Exception as erro:
                print(f"   ⚠️  Thread sem as ofertas do site: {seguranca.redigir_segredos(erro)}")
    return _memo_site[tema]


def candidatas(thread, agora) -> list:
    """Listas de ofertas do assunto, uma por grupo, da menor medida para a maior: as
    que o bot postou nos últimos dias e as do site inteiro."""
    regra = PRODUTOS[thread["produtos"]]
    fim = agora.timestamp()
    postadas = store.candidatas_reel(fim - regra["dias"] * 86400, fim, 0, limite=4000)
    todas = {o["oferta_id"]: o for o in (*postadas, *_do_site(thread["produtos"]))}   # a do site tem o preço mais novo
    medidas = sorted(((regra["medir"](o), o) for o in todas.values() if regra["medir"](o)), key=lambda par: par[0])
    grupos = {}
    for _, oferta in medidas:
        grupos.setdefault(regra["grupo"](oferta) if regra["grupo"] else "", []).append(oferta)
    return [grupos[g] for g in sorted(grupos)]


def _faltam(thread) -> list:
    return [r for r in _redes() if not store.campanha_enviada(thread["data"], f"thread_{thread['id']}", r[0])]


def paginas_para_abrir(agora) -> list:
    """Das 19h até a thread sair: as mais baratas da Amazon e do Mercado Livre, para a
    extensão confirmar o preço. As da Shopee são conferidas pela API na hora."""
    thread = da_vez(agora)
    if thread is None or agora.hour not in (HORA_LEITURAS, *HORAS) or not _faltam(thread):
        return []
    lidas, pedidos = conferencia.leituras(LEITURA_VALE), []
    grupos = candidatas(thread, agora)
    for ofertas in grupos:
        vivas = [o for o in ofertas if lidas.get(o["oferta_id"], {}).get("disponivel", True)
                 and not lidas.get(o["oferta_id"], {}).get("com_cupom")]
        for oferta in vivas[:MAXIMO_LEITURAS // len(grupos)]:
            lida_em = float(lidas.get(oferta["oferta_id"], {}).get("lido_em") or 0)
            if conferencia.conferivel(oferta) and agora.timestamp() - lida_em > RELER_DEPOIS:
                pedidos.append(oferta["oferta_id"])
    return pedidos


def escolher_produtos(thread, agora, conferir, quantidade=QUANTIDADE):
    """[(oferta, fonte, rótulo)] com o preço de agora na loja: o melhor de cada grupo ou,
    sem grupos, os melhores de lojas diferentes."""
    regra = PRODUTOS[thread["produtos"]]
    medir, grupo = regra["medir"], regra["grupo"]
    conferidas, usados = [], set()
    for ofertas in candidatas(thread, agora):
        achadas = 0
        for oferta in ofertas[:MAXIMO_CONSULTAS]:
            par = conferir(oferta)
            valor = medir(par[0]) if par else None
            if valor:
                conferidas.append((valor, *par))
                achadas += 1
            if grupo and achadas == BASTAM:   # sem grupos, as primeiras podem ser todas da mesma loja
                break
    escolhidas = []
    for valor, oferta, fonte in sorted(conferidas, key=lambda c: c[0]):
        marca = grupo(oferta) if grupo else (fonte.NOME, str(oferta.get("shopName") or oferta["oferta_id"]).lower())
        if marca not in usados and len(escolhidas) < quantidade:
            usados.add(marca)
            escolhidas.append((oferta, fonte, regra["mostrar"](valor, oferta)))
    return sorted(escolhidas, key=lambda e: grupo(e[0])) if grupo else escolhidas


def ultimo_post(thread, itens, limite, medir=len, exibir=lambda link: link):
    """Produtos, pergunta e "#ad"; encurta os nomes e, por fim, tira o segundo produto."""
    fecho = thread["fecho"]
    while itens:
        for tamanho in (60, 50, 42, 36, 30, 24):
            linhas = [f"{f'{i}. ' if len(itens) > 1 else ''}{video_reel._titulo_curto(o, tamanho)} · {rotulo}\n👉 {exibir(link)}"
                      for i, (o, rotulo, link) in enumerate(itens, 1)]
            texto = "\n\n".join([thread["abre_produtos"], "\n".join(linhas), f"{fecho} {fmt.com_ad()}"])
            if medir(texto) <= limite:
                return texto
        itens = itens[:-1]
    return fecho


def capa(thread, foto=None):
    """Quadrado branco com o assunto em destaque e a foto do primeiro produto."""
    lado = carrossel_card.QUADRADO
    canvas = Image.new("RGB", (design.LARGURA, lado), design.BRANCO)
    draw = ImageDraw.Draw(canvas)
    y = 60 if foto is not None else 300
    linhas, letra = design.ajustar_junto(thread["capa"], carrossel_card.UTIL, (104, 96, 88, 80, 72, 64),
                                         "inter_forte", -0.045)
    linhas = thread.get("capa_linhas") or linhas
    y += letra.size
    for linha in linhas:
        design.centro_junto(draw, y, linha, letra, aperto=-0.045)
        y += round(letra.size * 1.08)
    y += round(62 - letra.size * 1.08)
    design.centro_junto(draw, y, thread["subtitulo"], design.fonte(42, "inter"), design.CINZA_TEXTO, -0.02)
    if foto is not None:
        design.foto_solta(canvas, (design.MARGEM, y + 44, design.LARGURA - design.MARGEM, lado - 130), foto)
    design.logo(canvas, lado - 100, altura=62, fundo=design.BRANCO)
    return carrossel_card.jpeg(canvas)


def imagens(thread, ofertas, baixar=None):
    """Capa e um cartão quadrado por produto, na ordem."""
    fotos = [(baixar or carrossel_card.card._baixar_imagem)(o.get("imageUrl")) for o in ofertas]
    cartoes = [carrossel_card.jpeg(carrossel_card.slide_produto(i if len(ofertas) > 1 else None, o, f, carrossel_card.QUADRADO))
               for i, (o, f) in enumerate(zip(ofertas, fotos), 1)]
    return [capa(thread, fotos[0] if fotos else None), *cartoes]


def _links(escolhidas, tracking, canal, etiquetas):
    """[(oferta, rótulo, link)] com o link de afiliado e a medição daquela rede."""
    itens = []
    for oferta, fonte, rotulo in escolhidas:
        link = fonte.gerar_link(oferta.get("productUrl"), tracking, etiquetas(oferta))
        if fonte.NOME != "Mercado Livre" and shortlinks.esta_configurado():
            try:
                link = shortlinks.criar(link, oferta["oferta_id"], canal, fonte.NOME)
            except Exception as erro:
                print(f"   ⚠️  Thread com link oficial: {seguranca.redigir_segredos(erro)}")
        itens.append((oferta, rotulo, link))
    return itens


def _no_x(thread, urls, itens):
    """No privado do dono, na ordem de colar no site do X."""
    ultimo = ultimo_post(thread, itens, 280, buffer_x._comprimento_x)
    posts = [*thread["posts"], ultimo]
    monitor.enviar_mensagem_privada(
        f"🧵 Thread do X pronta: {len(posts)} posts, um por mensagem.\n\n"
        "No site do X, cole o primeiro, toque no + para abrir o próximo e poste tudo de uma vez. "
        "As imagens dizem em qual post entram.")
    for i, texto in enumerate(posts, 1):
        monitor.enviar_mensagem_privada(texto)
        for url in urls[:1] if i == 1 else urls[1:len(itens) + 1] if i == len(posts) else ():
            monitor.enviar_foto_privada(url, f"🖼 Imagem do post {i}")


def _no_bluesky(thread, urls, itens):
    ultimo = ultimo_post(thread, itens, 300, len, bluesky._link_exibivel)
    links = [(bluesky._link_exibivel(link), link) for _, _, link in itens if bluesky._link_exibivel(link) in ultimo]
    fotos = [(url, video_reel._titulo_curto(o, 200)) for url, (o, _, _) in zip(urls[1:], itens)]
    posts = [(texto, [], [(urls[0], thread["capa"])] if i == 0 else []) for i, texto in enumerate(thread["posts"])]
    posts.append((ultimo, links, fotos))
    chave = f"thread_bluesky:{thread['id']}"
    feitos = json.loads(store._estado(chave) or "[]")
    bluesky.postar_thread(posts, feitos, lambda lista: store._definir_estado(chave, json.dumps(lista)))


def _no_facebook(thread, urls, itens):
    texto = f"{thread['facebook']}\n\n{ultimo_post(thread, itens, 1200, len, lambda l: reels.link_clicavel(l, 'Link da thread'))}"
    carrossel.postar_facebook(urls, texto)


def _redes():
    """(nome da rede, código de afiliado, canal do link curto, função), só as ligadas."""
    todas = (
        (X, buffer_x.TRACKING_ID, buffer_x.NOME, _no_x,
         config.TELEGRAM_ADMIN_ID and config.TELEGRAM_BOT_TOKEN),
        (BLUESKY, bluesky.TRACKING_ID, bluesky.NOME, _no_bluesky, bluesky.esta_configurada()),
        (FACEBOOK, facebook.TRACKING_ID, facebook.NOME, _no_facebook,
         config.FACEBOOK_ATIVO and config.FACEBOOK_PAGE_ID and config.FACEBOOK_PAGE_ACCESS_TOKEN),
    )
    return [rede[:4] for rede in todas if rede[4]]


def _pode_ter_saido(rede, erro) -> bool:
    """Facebook sem recusa clara (4xx) pode ter publicado: repetir duplicaria."""
    return rede == FACEBOOK and not re.search(r"recusou .*\(4\d\d\)", str(erro))


def publicar_se_preciso(agora, conferir, etiquetas) -> bool:
    """Publica a thread do dia nas redes que ainda faltam. Uma falha não segura as outras."""
    if agora.hour not in HORAS or not any(_no_prazo(t, agora) for t in THREADS):
        return False
    try:
        sincronizar()                # aprovação ou cancelamento de última hora
    except Exception as erro:
        print(f"   ⚠️  Thread adiada, sem confirmar a aprovação: {seguranca.redigir_segredos(erro)}")
        return False
    thread = da_vez(agora)
    if thread is None:
        return False
    campanha = f"thread_{thread['id']}"
    faltam = _faltam(thread)
    if not faltam:
        return False
    try:
        escolhidas = escolher_produtos(thread, agora, conferir)
        if len(escolhidas) < QUANTIDADE and agora.hour < ESPERA_ATE and len(faltam) == len(_redes()):
            print(f"   ⏳ Thread com {len(escolhidas)} de {QUANTIDADE} produtos conferidos: espera até as {ESPERA_ATE}h.")
            return False
        urls = carrossel._hospedar(imagens(thread, [o for o, _, _ in escolhidas]))
    except Exception as erro:
        print(f"   ⚠️  Thread adiada: {seguranca.redigir_segredos(erro)}")
        return False
    saiu = False
    for rede, tracking, canal, publicar in faltam:
        chave = f"thread_tentativas:{thread['id']}:{rede}"
        try:
            publicar(thread, urls, _links(escolhidas, tracking, canal, etiquetas))
        except Exception as erro:
            vezes = int(store._estado(chave) or 0) + 1
            store._definir_estado(chave, str(vezes))
            print(f"   ⚠️  {rede} não saiu ({vezes}/{TENTATIVAS}): {seguranca.redigir_segredos(erro)}")
            observabilidade.evento("campanha_falha", canal=rede, fonte="Thread", motivo="erro_canal_automatico")
            if vezes >= TENTATIVAS or _pode_ter_saido(rede, erro):
                store.marcar_campanha_enviada(thread["data"], campanha, rede)
            continue
        store.marcar_campanha_enviada(thread["data"], campanha, rede)
        observabilidade.evento("campanha_publicada", canal=rede, fonte="Thread", motivo="automatica")
        print(f"🧵 {rede}: {thread['id']} ({len(escolhidas)} produto(s)).")
        saiu = True
    return saiu
