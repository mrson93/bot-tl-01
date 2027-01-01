"""Quadro "Espere um pouco": um produto conhecido que hoje está acima do preço normal dele.

Uma vez por dia no Telegram, no Bluesky (e no X, se ligado), com o botão que cria o alerta
para quando ele voltar ao normal. Sem link de compra e sem nome da loja. Só a
Shopee: é a loja que o bot confere ao vivo, na hora do post.
"""
import json
import re
import statistics
from datetime import date, timedelta

from PIL import Image, ImageDraw

import carrossel
import catalogo_chamadas
import config
import design
import feed_card
import post_com_arte
import seguranca
import shopee
import site_publisher
import store
import story_card

CAMPANHA = "espere_um_pouco"
NOME = "Espere um pouco"
MIN_DIAS = 20                  # dias de preço anotados antes de hoje
ACIMA_MIN, ACIMA_MAX = 0.10, 0.60   # mais que isso costuma ser outro produto no anúncio
DIFERENCA_MIN = 10             # R$ 5 a mais não faz ninguém esperar
RECENTES, CAROS = 21, 15       # caro em 15 dos últimos 21 dias já é o preço novo
SEM_REPETIR = 30
DEPOIS_DE_OFERTA = 14          # o que o canal indicou há pouco não vira "espere"
EM_ESPERA = 14                 # e o que está em espera não sai como oferta
CONFERIR, FALHAS = 15, 3       # produtos conferidos por rodada; erros da loja que encerram
# Remédio não se adia, e enfeite de Natal só interessa antes dele.
FORA = carrossel.TERMOS_INTIMOS + ("capsulas", "comprimidos", "remedio", "emagrecedor", "antiqueda", "minoxidil",
                                   "melatonina", "natal", "natalino", "natalina")
CHAMADA = "Me avise quando baixar (no Telegram)"
_CHAVE_DIA, _CHAVE_FEITOS = "espere_do_dia", "espere_feitos"


def avaliar(precos, preco, hoje):
    """{"normal", "menor", "dias", "pct"} se o preço está mesmo acima do normal; senão None."""
    dias = store._precos_do_site(precos, "", hoje.isoformat())
    if len(dias) < MIN_DIAS or not preco or preco <= 0:
        return None
    normal = round(statistics.median(dias.values()), 2)
    acima = preco / normal - 1
    ultimos = [dias[d] for d in sorted(dias)][-RECENTES:]
    if (not ACIMA_MIN <= acima <= ACIMA_MAX or round(preco - normal, 2) < DIFERENCA_MIN
            or sum(p >= preco * 0.97 for p in ultimos) >= CAROS):
        return None
    return {"normal": normal, "menor": min(dias.values()), "dias": len(dias), "pct": round(acima * 100)}


def _feitos():
    return json.loads(store._estado(_CHAVE_FEITOS) or "{}")


def _identificador(oferta_id):
    achado = re.fullmatch(r"shopee_(\d+_\d+)", str(oferta_id or ""))
    return achado.group(1) if achado else ""


def link_alerta(produto) -> str:
    return f"https://t.me/{config.ALERTA_BOT_USUARIO}?start=e_sp_{_identificador(produto['id'])}"


def _serve(candidata, feitos, hoje):
    nome = {"productName": candidata.get("title")}
    feito = feitos.get(candidata["id"])
    postada_ha = store.dias_desde_postagem(candidata["id"])
    return bool(
        _identificador(candidata["id"])
        and avaliar(candidata.get("precos"), candidata.get("price"), hoje)
        and not (feito and feito["data"] > (hoje - timedelta(days=SEM_REPETIR)).isoformat())
        and (postada_ha is None or postada_ha >= DEPOIS_DE_OFERTA)
        and not catalogo_chamadas.sem_chamada(nome["productName"])
        and not carrossel._tem_termo(nome, FORA))


def _conferir(candidata, agora):
    """Lê o preço agora na loja; None se mudou, acabou ou varia por cor e tamanho."""
    ident = _identificador(candidata["id"])
    lida = shopee.consultar_monitor([ident]).get(ident) or {}
    if not lida.get("disponivel") or lida.get("preco_max"):
        return None
    medida = avaliar(candidata.get("precos"), lida["preco"], agora.date())
    if not medida:
        return None
    return {**candidata, **medida, "preco": lida["preco"], "lido_em": agora.strftime("%d/%m, %Hh%M"),
            "imagem": lida.get("imagem") or candidata.get("image_url")}


def escolher(agora):
    """O mais vendido que serve, sem repetir a categoria dos dois últimos posts."""
    feitos, hoje = _feitos(), agora.date()
    ultimas = [f.get("categoria") for f in sorted(feitos.values(), key=lambda f: f["data"])[-2:]]
    servem = [c for c in site_publisher.ler_espere() if _serve(c, feitos, hoje)]
    servem.sort(key=lambda c: c.get("category") in ultimas)
    falhas = 0
    for candidata in servem[:CONFERIR]:
        try:
            produto = _conferir(candidata, agora)
        except Exception as erro:
            falhas += 1
            print(f"   ⚠️  {NOME}: preço não conferido ({seguranca.redigir_segredos(erro)})")
            if falhas >= FALHAS:
                break
            continue
        if produto:
            return produto
    print(f"   · {NOME}: nenhum dos {len(servem)} produto(s) confirmou o preço agora; sem post.")
    return None


def em_espera(oferta) -> bool:
    """Produto que saiu há pouco no quadro e ainda não voltou ao normal: não vira oferta."""
    feito = _feitos().get(str(oferta.get("oferta_id") or ""))
    if not feito:
        return False
    return (date.fromisoformat(feito["data"]) > date.today() - timedelta(days=EM_ESPERA)
            and float(oferta.get("price") or 0) > feito["normal"] * 1.02)


def _nome(produto):
    return design.nome_produto({"productName": produto["title"]})


def texto_completo(p):
    """Telegram, em texto puro."""
    return "\n".join((
        "⏳ Espere um pouco", "", _nome(p), "",
        f"💰 Agora: {design.preco_texto(p['preco'])}",
        f"📊 Preço normal: {design.preco_texto(p['normal'])}", "",
        f"Está {p['pct']}% acima do normal. Anotamos o preço dele em {p['dias']} dias, "
        f"e o menor foi {design.preco_texto(p['menor'])}.", "",
        "Toque no botão e a gente avisa quando ele voltar ao preço normal.", "",
        f"Preço lido em {p['lido_em']}."))


def texto_curto(p, chamada):
    """Bluesky (300) e X (280, com o link contando 23)."""
    return "\n".join((
        "⏳ Espere um pouco", "", _nome(p), "",
        f"💰 Agora: {design.preco_texto(p['preco'])}",
        f"📊 Normal: {design.preco_texto(p['normal'])} ({p['dias']} dias anotados)", "",
        f"Está {p['pct']}% acima do preço normal.", "",
        f"🔔 {chamada}"))


def descricao(p):
    return (f"{_nome(p)}: agora {design.preco_texto(p['preco'])}, {p['pct']}% acima do preço normal "
            f"de {design.preco_texto(p['normal'])}.")


def cartao(p) -> bytes:
    """4:5 branco: o nome do quadro, o produto, o preço de agora e o normal."""
    canvas = Image.new("RGB", (feed_card.LARGURA, feed_card.ALTURA), design.BRANCO)
    draw = ImageDraw.Draw(canvas)
    design.centro_junto(draw, 118, "Espere um pouco", design.fonte(84, "inter_forte"), aperto=-0.045)
    linhas, letra = design.ajustar_junto(_nome(p), feed_card.UTIL, (46, 42, 38, 34), "inter_semi", -0.025)
    y = 196
    for linha in linhas:
        design.centro_junto(draw, y, linha, letra, design.CINZA_TEXTO, -0.025)
        y += round(letra.size * 1.2)
    preco = y - round(letra.size * 1.2) + 148
    design.centro_junto(draw, preco, design.preco_texto(p["preco"]), design.fonte(116, "inter_semi"), aperto=-0.045)
    normal, acima = f"preço normal: {design.preco_texto(p['normal'])}", f"   {p['pct']}% acima"
    leve, forte = design.fonte(40, "inter"), design.fonte(40, "inter_semi")
    x = (feed_card.LARGURA - design.largura_junta(normal, leve, -0.01) - design.largura_junta(acima, forte, -0.01)) / 2
    x = design.escrever_junto(draw, x, preco + 74, normal, leve, design.CINZA_TEXTO, -0.01)
    design.escrever_junto(draw, x, preco + 74, acima, forte, design.TINTA, -0.01)
    design.foto_solta(canvas, (feed_card.MARGEM, preco + 126, feed_card.LARGURA - feed_card.MARGEM,
                               feed_card.ALTURA - 144), story_card._baixar_imagem(p["imagem"]))
    feed_card.rodape(canvas, f"Preço lido em {p['lido_em']}", com_ad=False)
    return design.jpeg(canvas, feed_card.MAX_JPEG, qualidades=(92, 86, 78, 68))


def _no_telegram(p, url, chave):
    post_com_arte.no_telegram(texto_completo(p), url, [("🔔 Me avise quando baixar", link_alerta(p))])


def _no_bluesky(p, url, chave):
    post_com_arte.no_bluesky(texto_curto(p, CHAMADA), url, descricao(p), CHAMADA, link_alerta(p))


def _no_x(p, url, chave):
    post_com_arte.no_x(texto_curto(p, f"Quer aviso quando baixar? {link_alerta(p)}"), url, chave)


def _redes():
    return post_com_arte.redes(_no_telegram, _no_bluesky, _no_x)


def _do_dia(agora, comecou):
    """O produto de hoje, com o preço conferido agora. Depois da primeira rede, não troca."""
    data = agora.date().isoformat()
    guardado = json.loads(store._estado(_CHAVE_DIA) or "{}")
    if guardado.get("data") == data:
        produto = _conferir(guardado["produto"], agora)
        if produto or comecou:
            return produto
    produto = escolher(agora)
    if produto:
        store._definir_estado(_CHAVE_DIA, json.dumps({"data": data, "produto": produto}))
    return produto


def _anotar(produto, data):
    limite = (date.fromisoformat(data) - timedelta(days=SEM_REPETIR)).isoformat()
    feitos = {oid: f for oid, f in _feitos().items() if f["data"] > limite}
    feitos[produto["id"]] = {"data": data, "normal": produto["normal"], "categoria": produto.get("category")}
    store._definir_estado(_CHAVE_FEITOS, json.dumps(feitos))


def publicar_se_preciso(agora) -> bool:
    """Uma vez por dia em cada rede; uma falha não segura as outras."""
    if not config.ESPERE_ATIVO or agora.hour not in config.ESPERE_HORAS:
        return False
    data, redes = agora.date().isoformat(), _redes()
    pendentes = post_com_arte.faltam(data, CAMPANHA, redes)
    if not pendentes:
        return False
    try:
        produto = _do_dia(agora, comecou=len(pendentes) < len(redes))
        if not produto:
            return False
        url = carrossel._hospedar([cartao(produto)])[0]
    except Exception as erro:
        print(f"   ⚠️  {NOME} adiado: {seguranca.redigir_segredos(erro)}")
        return False
    saiu = post_com_arte.publicar(data, CAMPANHA, NOME, pendentes, produto, url)
    if saiu:
        _anotar(produto, data)
    return bool(saiu)
