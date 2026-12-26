"""Story de cada oferta, pronto para o dono do canal postar com a figurinha de link.

A API do Instagram não aceita a figurinha de link. Por isso, assim que a oferta
sai no Telegram, o bot manda no privado do dono a arte e o link do produto; ele
posta pelo aplicativo e cola o link na figurinha.
"""
import html
import json
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

import config
import seguranca
import story_card
import telegram_poster

NOME = "Instagram Story"   # nome do canal nos links curtos: mede os cliques
TRACKING_ID = config.INSTAGRAM_TRACKING_ID
VALIDADE_SEGUNDOS = 2 * 3600
LIMITE_COPIAR = 256        # limite do botão "copiar" do Telegram
FUSO = ZoneInfo("America/Sao_Paulo")


def esta_configurada() -> bool:
    return bool(config.STORY_PRONTO_ATIVO and config.TELEGRAM_BOT_TOKEN
                and config.TELEGRAM_ADMIN_ID)


def _lido_em(oferta, agora):
    """Hora em que o preço foi lido na loja; sem registro, foi nesta rodada."""
    lida = float(oferta.get("_lidaEm") or 0)
    return datetime.fromtimestamp(lida, FUSO) if 0 < lida <= agora.timestamp() else agora


def _hora(momento, agora):
    """"14h05" no mesmo dia; "25/12 às 23h10" em outro."""
    texto = momento.strftime("%Hh%M")
    return texto if momento.date() == agora.date() else f"{momento:%d/%m} às {texto}"


def legenda(oferta, link, agora) -> str:
    """Texto do privado, com uma linha em branco entre as informações."""
    preco = story_card.preco_do_story(oferta)
    lido = _lido_em(oferta, agora)
    quando = ("às " if lido.date() == agora.date() else "em ") + _hora(lido, agora)
    limite = datetime.fromtimestamp(agora.timestamp() + VALIDADE_SEGUNDOS, FUSO)
    nome = html.escape(story_card.design.nome_produto(oferta))
    return "\n\n".join((
        f"📲 <b>Story pronto · {html.escape(telegram_poster.nome_plataforma(oferta))}</b>",
        f"{nome}\n{preco} · preço lido {quando}",
        f"⏱️ Poste até {_hora(limite, agora)}. Depois disso, confira o preço antes.",
        f"🔗 Toque no link para copiar:\n<code>{html.escape(link)}</code>",
        "Abra a arte, compartilhe no Story do Instagram, escolha a figurinha Link e cole.",
    ))


def enviar(oferta, link, agora=None) -> None:
    """Manda a arte e o link no privado; levanta erro se o Telegram recusar."""
    agora = (agora or datetime.now(FUSO)).astimezone(FUSO)
    link = seguranca.validar_url_https_publica(link, "Link do Story")
    # Com a data: o Story fica 24 horas no ar.
    imagem = story_card.gerar_com_figurinha(
        oferta, _lido_em(oferta, agora).strftime("%d/%m às %Hh%M"))
    dados = {"chat_id": config.TELEGRAM_ADMIN_ID, "caption": legenda(oferta, link, agora),
             "parse_mode": "HTML"}
    if len(link) <= LIMITE_COPIAR:
        dados["reply_markup"] = json.dumps({"inline_keyboard": [[
            {"text": "📋 Copiar link", "copy_text": {"text": link}}]]})
    resposta = requests.post(
        telegram_poster.API.format(token=config.TELEGRAM_BOT_TOKEN, metodo="sendPhoto"),
        data=dados, files={"photo": ("story.jpg", imagem, "image/jpeg")}, timeout=30)
    corpo = resposta.json()
    if not corpo.get("ok"):
        raise RuntimeError(f"Telegram recusou o Story pronto: {corpo.get('description')}")
    maior = max((corpo.get("result") or {}).get("photo") or [{}],
                key=lambda f: int(f.get("height") or 0))
    print(f"   📲 Story pronto enviado no privado ({maior.get('width')}x{maior.get('height')}).")
