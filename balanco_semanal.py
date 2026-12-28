"""Raio-X dos descontos: um post por semana com o que as lojas anunciaram e o que medimos.

Todo domingo, no começo da noite, compara o preço das ofertas da semana que anunciam
20% ou mais de desconto com o preço normal (a mediana dos dias que anotamos). Só
números, sem nome de loja e sem link de afiliado.
"""
import json
import statistics
from datetime import timedelta
from io import BytesIO

import requests
from PIL import Image, ImageDraw

import bluesky
import buffer_facebook
import buffer_x
import carrossel
import config
import design
import observabilidade
import seguranca
import site_publisher
import store
import telegram_poster as fmt

CAMPANHA = "balanco_descontos"
MIN_DIAS = 7           # dias de preço para existir um "normal"
MARGEM = 0.05          # menos de 5% de diferença é o preço de sempre
MIN_OFERTAS = 100      # abaixo disso o número não diz nada: a semana fica sem post
TENTATIVAS = 3
LADO = 1080
PAGINA = "/quedas-de-hoje"
CINZA_BARRA = "#C7C7CC"
_CHAVE_NUMEROS = "balanco_descontos_numeros"


def calcular(linhas, hoje):
    """Conta quantas ofertas estavam mesmo mais baratas que o preço normal delas."""
    corte = hoje.isoformat()
    medidos, anunciados = [], []
    for _, preco, anunciado, precos in linhas:
        dias = store._precos_do_site(precos, "", "9999")
        if not dias:
            continue
        # Produto do caderno não tem preço à parte: vale o do último dia anotado.
        ultimo = max(dias)
        anteriores = [v for d, v in dias.items() if d < (corte if preco else ultimo)]
        preco = float(preco or dias[ultimo])
        if len(anteriores) < MIN_DIAS or preco <= 0:
            continue
        medidos.append(1 - preco / statistics.median(anteriores))
        anunciados.append(float(anunciado or 0))
    if not medidos:
        return None
    caiu = sum(m >= MARGEM for m in medidos)
    caro = sum(m < -MARGEM for m in medidos)
    return {"total": len(medidos), "caiu": caiu, "igual": len(medidos) - caiu - caro, "caro": caro,
            "anunciado": round(statistics.median(anunciados)),
            "medido": round(statistics.median(medidos) * 100) + 0}


def porcentos(n):
    """Porcentagens inteiras que somam 100 (a sobra vai para a maior fatia)."""
    partes = {k: round(n[k] * 100 / n["total"]) for k in ("caiu", "igual", "caro")}
    maior = max(partes, key=lambda k: n[k])
    partes[maior] += 100 - sum(partes.values())
    return partes


def _periodo(hoje):
    return f"{(hoje - timedelta(days=6)).strftime('%d/%m')} a {hoje.strftime('%d/%m')}"


def _linhas(n):
    p = porcentos(n)
    # As mesmas cores da arte.
    return (f"🟥 {fmt._milhar(n['caiu'])} ({p['caiu']}%) estavam mesmo mais baratas",
            f"⬜ {fmt._milhar(n['igual'])} ({p['igual']}%) no preço de sempre",
            f"⬛ {fmt._milhar(n['caro'])} ({p['caro']}%) mais caras que o normal")


def texto_completo(n):
    """Telegram, em texto puro."""
    return "\n".join((
        "🔎 Raio-X dos descontos da semana", "",
        f"Das {fmt._milhar(n['total'])} ofertas que acompanhamos com 20% ou mais de desconto anunciado:", "",
        *_linhas(n), "",
        f"Na oferta típica, o desconto anunciado era de {n['anunciado']}%. O medido por nós: {n['medido']}%.", "",
        "É por isso que anotamos os preços todo dia e mostramos o desconto medido nos posts.", "",
        "Preço normal é o do meio entre os que anotamos em 7 dias ou mais."))


def texto_curto(n, link):
    """Bluesky (300) e X (280, com o link contando 23)."""
    return "\n".join((
        "🔎 Raio-X dos descontos da semana", "",
        f"De {fmt._milhar(n['total'])} ofertas que anunciavam 20% ou mais:", "",
        *_linhas(n), "", f"O que caiu de verdade hoje: {link}"))


def descricao(n):
    p = porcentos(n)
    return (f"De {fmt._milhar(n['total'])} ofertas com 20% ou mais de desconto anunciado, {p['caiu']}% estavam mesmo "
            f"mais baratas, {p['igual']}% no preço de sempre e {p['caro']}% mais caras que o normal.")


def cartao(n, hoje):
    """Quadrado branco: o número da semana, a barra das três fatias e a contagem de cada uma."""
    canvas = Image.new("RGB", (LADO, LADO), design.BRANCO)
    draw = ImageDraw.Draw(canvas)
    p, esquerda, direita = porcentos(n), 90, LADO - 90
    design.centro_junto(draw, 122, "Raio-X dos descontos", design.fonte(60, "inter_forte"), aperto=-0.04)
    design.centro_junto(draw, 174, f"Semana de {_periodo(hoje)}", design.fonte(34, "inter"), design.CINZA_TEXTO, -0.02)
    design.centro_junto(draw, 424, f"{p['caiu']}%", design.fonte(260, "inter_forte"), aperto=-0.05)
    design.centro_junto(draw, 496, "estavam mesmo mais baratas", design.fonte(52, "inter_semi"), aperto=-0.03)
    design.centro_junto(draw, 548, f"de {fmt._milhar(n['total'])} ofertas com 20% ou mais de desconto anunciado",
                        design.fonte(32, "inter"), design.CINZA_TEXTO, -0.02)

    fatias = (("caiu", design.VERMELHO, "Mais baratas que o normal"),
              ("igual", CINZA_BARRA, "No preço de sempre"),
              ("caro", design.TINTA, "Mais caras que o normal"))
    vao, x = 6, esquerda
    visiveis = [f for f in fatias if n[f[0]]]
    util = direita - esquerda - vao * (len(visiveis) - 1)
    minimo = 14                     # fatia muito pequena ainda aparece
    larguras = [max(minimo, util * n[c] / n["total"]) for c, _, _ in visiveis]
    escala = util / sum(larguras)
    for (_, cor, _), largura in zip(visiveis, larguras):
        fim = x + largura * escala
        draw.rounded_rectangle((round(x), 610, round(fim), 666), radius=7, fill=cor)
        x = fim + vao

    letra, forte = design.fonte(38, "inter"), design.fonte(38, "inter_semi")
    for i, (chave, cor, nome) in enumerate(fatias):
        base = 748 + i * 66
        draw.rounded_rectangle((esquerda, base - 27, esquerda + 28, base + 1), radius=6, fill=cor)
        design.escrever_junto(draw, esquerda + 48, base, nome, letra, aperto=-0.02)
        valor = f"{p[chave]}%"
        design.escrever_junto(draw, direita - design.largura_junta(valor, forte, -0.02), base, valor, forte, aperto=-0.02)
    design.logo(canvas, LADO - 118, altura=70, fundo=design.BRANCO)
    saida = BytesIO()
    canvas.save(saida, "JPEG", quality=92, subsampling=0, optimize=True)
    return saida.getvalue()


def _no_telegram(n, url, chave):
    base = config.SITE_PUBLICO_URL.rstrip("/")
    corpo = requests.post(fmt.API.format(token=config.TELEGRAM_BOT_TOKEN, metodo="sendPhoto"), json={
        "chat_id": config.TELEGRAM_CHANNEL, "photo": url, "caption": texto_completo(n),
        "reply_markup": {"inline_keyboard": [
            [{"text": "📉 O que caiu de verdade hoje", "url": f"{base}{PAGINA}"}],
            [{"text": "🔔 Criar alerta de preço", "url": config.ALERTA_BOT_URL}]]},
    }, timeout=30).json()
    if not corpo.get("ok"):
        raise RuntimeError(f"Telegram recusou o balanço: {corpo}")


def _no_bluesky(n, url, chave):
    link = f"{config.SITE_PUBLICO_URL.rstrip('/')}{PAGINA}"
    exibido = link.removeprefix("https://")
    bluesky.postar_thread([(texto_curto(n, exibido), [(exibido, link)], [(url, descricao(n))])], [], lambda _: None)


def _no_x(n, url, chave):
    texto = texto_curto(n, f"{config.SITE_PUBLICO_URL.rstrip('/')}{PAGINA}")
    buffer_facebook.publicar_confirmado(chave, buffer_x.NOME, lambda: buffer_facebook.publicar_no_canal(
        buffer_x._com_hashtag(texto), None, url, buffer_x._canal(), api_key=buffer_x._chave()),
        api_key=buffer_x._chave())


def _redes():
    """Sem Facebook: por decisão do dono, a página fica só com o Top 5."""
    todas = (
        (fmt.NOME, _no_telegram, fmt.esta_configurada()),
        (bluesky.NOME, _no_bluesky, bluesky.esta_configurada()),
        (buffer_x.NOME, _no_x, buffer_x.esta_configurada()),
    )
    return [rede[:2] for rede in todas if rede[2]]


def _numeros(agora):
    """Os números do dia: a consulta pesa no banco, então roda uma vez só."""
    hoje = agora.date()
    guardado = json.loads(store._estado(_CHAVE_NUMEROS) or "{}")
    if guardado.get("data") != hoje.isoformat():
        guardado = {"data": hoje.isoformat(), "numeros": calcular(site_publisher.ler_balanco(), hoje)}
        store._definir_estado(_CHAVE_NUMEROS, json.dumps(guardado))
    return guardado["numeros"]


def publicar_se_preciso(agora) -> bool:
    """Uma vez por semana em cada rede; uma falha não segura as outras."""
    if (not config.BALANCO_ATIVO or agora.weekday() not in config.BALANCO_DIAS
            or agora.hour not in config.BALANCO_HORAS):
        return False
    data = agora.date().isoformat()
    faltam = [r for r in _redes() if not store.campanha_enviada(data, CAMPANHA, r[0])]
    if not faltam:
        return False
    try:
        n = _numeros(agora)
        if not n or n["total"] < MIN_OFERTAS:
            print(f"   · Raio-X dos descontos: só {n['total'] if n else 0} oferta(s) com histórico; sem post.")
            return False
        url = carrossel._hospedar([cartao(n, agora.date())])[0]
    except Exception as erro:
        print(f"   ⚠️  Raio-X dos descontos adiado: {seguranca.redigir_segredos(erro)}")
        return False
    saiu = False
    for rede, publicar in faltam:
        chave = f"{CAMPANHA}_{data}"
        tentativas = f"{chave}:{rede}"
        try:
            publicar(n, url, chave)
        except Exception as erro:
            vezes = int(store._estado(tentativas) or 0) + 1
            store._definir_estado(tentativas, str(vezes))
            print(f"   ⚠️  Raio-X no {rede} não saiu ({vezes}/{TENTATIVAS}): {seguranca.redigir_segredos(erro)}")
            observabilidade.evento("campanha_falha", canal=rede, fonte="Raio-X", motivo="erro_canal_automatico")
            if vezes >= TENTATIVAS:
                store.marcar_campanha_enviada(data, CAMPANHA, rede)
            continue
        store.marcar_campanha_enviada(data, CAMPANHA, rede)
        observabilidade.evento("campanha_publicada", canal=rede, fonte="Raio-X", motivo="automatica")
        print(f"🔎 Raio-X dos descontos publicado no {rede} ({n['total']} ofertas).")
        saiu = True
    return saiu
