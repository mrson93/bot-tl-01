"""Post de boas-vindas com a logo nova, para quem chega no perfil de cada rede.

Disparo manual único (campanha "boas_vindas"). Cada rede fica marcada no estado
do bot: rodar de novo só tenta as que falharam. Telegram, Bluesky e Facebook
também fixam o post; X e Instagram não têm fixação pela API usada aqui.
"""
import json
from pathlib import Path

import requests

import bluesky
import buffer_facebook
import buffer_x
import config
import facebook
import instagram_stories
import post_fixado
import seguranca
import store
import telegram_poster

CAMPANHA = "boas_vindas"
DATA = "logo-2026-12"  # marcação única desta versão do post
ARTE = Path(__file__).parent / "site" / "public" / "img" / "post-boas-vindas.jpg"
ARTE_URL = "https://canaltabarato.com.br/img/post-boas-vindas.jpg"
TAMANHO = (1080, 1350)
BOT = post_fixado.BOT
ALT = (
    "Logo do Tá Barato. Ofertas de verdade, todos os dias: preço conferido com o histórico, "
    "cupons em tempo real e alerta de preço grátis. Mercado Livre, Shopee e Amazon. canaltabarato.com.br"
)

TEXTO_TELEGRAM = (
    "👋 <b>Bem-vindo ao Tá Barato, agora de cara nova!</b>\n\n"
    "Todo dia, ofertas do Mercado Livre, da Shopee e da Amazon com o preço comparado "
    "com o histórico.\n\n"
    "🔥 Ative as notificações deste canal\n\n"
    "🎟 Cupons em tempo real: @CanalTaBaratoCupons\n\n"
    "🔔 Quer um produto específico? @TaBaratoAlertaDePrecoBot avisa quando baixar. Grátis\n\n"
    '📲 Siga também: <a href="https://www.instagram.com/ofertascanaltabarato/">Instagram</a> · '
    '<a href="https://x.com/canaltabarato">X</a> · '
    '<a href="https://www.facebook.com/canaltabarato">Facebook</a> · '
    '<a href="https://bsky.app/profile/canaltabarato.com.br">Bluesky</a>\n\n'
    "⚠️ Não vendemos nada no privado. Se oferecerem em nosso nome, é golpe\n\n"
    "<i>Links oficiais das lojas. Podemos ganhar comissão, sem custo para você.</i>"
)
TEXTO_BLUESKY = (
    "👋 Bem-vindo ao Tá Barato, agora de cara nova!\n\n"
    "✅ Ofertas com preço conferido\n\n"
    "🎟 Cupons em tempo real\n\n"
    "🔔 Alerta de preço grátis: t.me/TaBaratoAlertaDePrecoBot?start=bsky\n\n"
    "🌐 canaltabarato.com.br\n\n"
    "📲 t.me/CanalTaBarato\n\n"
    "📌 Feed: bsky.app/profile/canaltabarato.com.br/feed/promocoes-brasil"
)
TEXTO_FACEBOOK = (
    "👋 Bem-vindo ao Tá Barato, agora de cara nova!\n\n"
    "Todo dia, ofertas do Mercado Livre, da Shopee e da Amazon com o preço comparado com o "
    "histórico, para você não cair em desconto falso.\n\n"
    f"🔔 Alerta de preço grátis: mande o link do produto e avisamos quando baixar\n👉 {BOT}?start=facebook\n\n"
    "📲 Ofertas no Telegram: https://t.me/CanalTaBarato\n\n"
    "🎟 Cupons em tempo real: https://t.me/CanalTaBaratoCupons\n\n"
    "🌐 Site: https://canaltabarato.com.br\n\n"
    "📸 Instagram: https://www.instagram.com/ofertascanaltabarato/\n\n"
    "𝕏 X: https://x.com/canaltabarato\n\n"
    "🦋 Bluesky: https://bsky.app/profile/canaltabarato.com.br\n\n"
    "Links oficiais das lojas. Podemos ganhar comissão, sem custo para você."
)
TEXTO_X = (
    "👋 Bem-vindo ao Tá Barato, agora de cara nova!\n\n"
    "✅ Ofertas com preço conferido\n\n"
    "🎟 Cupons em tempo real\n\n"
    f"🔔 Alerta de preço grátis: {BOT}?start=x\n\n"
    "🌐 https://canaltabarato.com.br\n\n"
    "📲 https://t.me/CanalTaBarato"
)
TEXTO_INSTAGRAM = (
    "👋 Bem-vindo ao Tá Barato, agora de cara nova!\n\n"
    "✅ Todo dia, ofertas do Mercado Livre, da Shopee e da Amazon com o preço comparado com o histórico\n\n"
    "🎟 Cupons em tempo real, com aviso de quando acabam\n\n"
    "🔔 Alerta de preço grátis: procure @TaBaratoAlertaDePrecoBot no Telegram, mande o link do "
    "produto e avisamos quando baixar\n\n"
    "🔗 Site e canal do Telegram no link da bio\n\n"
    "Links oficiais das lojas. Podemos ganhar comissão, sem custo para você.\n\n"
    "#ofertas #promoção #descontos #cupons #economia"
)
BOTOES = {"inline_keyboard": [
    [{"text": "🔔 Criar alerta de preço", "url": BOT + "?start=canal_fixado"}],
    [{"text": "🎟 Canal de cupons", "url": post_fixado.CANAL_CUPONS},
     {"text": "🌐 Comece aqui", "url": "https://canaltabarato.com.br/comecar"}],
]}


def _telegram():
    antigo = ((post_fixado._canal("getChat") or {}).get("pinned_message") or {}).get("message_id")
    with open(ARTE, "rb") as arquivo:
        corpo = requests.post(
            telegram_poster.API.format(token=config.TELEGRAM_BOT_TOKEN, metodo="sendPhoto"),
            data={"chat_id": config.TELEGRAM_CHANNEL, "caption": TEXTO_TELEGRAM, "parse_mode": "HTML",
                  "reply_markup": json.dumps(BOTOES)},
            files={"photo": (ARTE.name, arquivo, "image/jpeg")}, timeout=60).json()
    if not corpo.get("ok"):
        raise RuntimeError(f"Telegram recusou: {corpo}")
    novo = corpo["result"]["message_id"]
    # Daqui em diante o post já saiu: falha ao fixar não pode virar post repetido.
    try:
        post_fixado._canal("pinChatMessage", message_id=novo, disable_notification=True)
    except (RuntimeError, requests.RequestException, ValueError):
        return f"post {novo} publicado, mas não consegui fixar"
    if antigo and antigo != novo:
        try:
            post_fixado._canal("unpinChatMessage", message_id=antigo)
        except (RuntimeError, requests.RequestException, ValueError):
            return f"post {novo} publicado e fixado (o {antigo} também segue fixado)"
    return f"post {novo} publicado e fixado"


def _bluesky():
    return post_fixado.publicar_bluesky(ARTE, TEXTO_BLUESKY, ALT, TAMANHO)


def _facebook():
    novo = facebook._publicar("photos", {"message": TEXTO_FACEBOOK}, arquivo=ARTE.read_bytes())
    post_id = str(novo.get("post_id") or novo.get("id"))
    try:
        fixado = requests.post(post_fixado._graph(post_id), data={"is_pinned": "true"}, timeout=30,
                               headers={"Authorization": f"Bearer {config.FACEBOOK_PAGE_ACCESS_TOKEN}"})
    except requests.RequestException:
        return "publicado (fixe à mão)"
    return "publicado e fixado" if fixado.ok else f"publicado (não fixou: {fixado.status_code}; fixe à mão)"


def _x():
    buffer_facebook.publicar_no_canal(buffer_x._com_hashtag(TEXTO_X), None, ARTE_URL, buffer_x._canal(),
                                      api_key=buffer_x._chave())
    return "enviado pelo Buffer (fixe à mão)"


def _instagram():
    return post_fixado.publicar_instagram(ARTE_URL, TEXTO_INSTAGRAM)


REDES = (
    ("Telegram", telegram_poster.esta_configurada, _telegram),
    ("Bluesky", bluesky.esta_configurada, _bluesky),
    ("Facebook", facebook.esta_configurada, _facebook),
    ("X", buffer_x.esta_configurada, _x),
    ("Instagram", instagram_stories.esta_configurada, _instagram),
)


def executar():
    if not ARTE.exists():
        print("❌ Arte das boas-vindas não encontrada.")
        return False
    # Buffer e Instagram buscam a arte pelo site: sem ela no ar, nada é postado.
    try:
        no_ar = requests.get(ARTE_URL, timeout=20)
        pronta = no_ar.ok and str(no_ar.headers.get("Content-Type") or "").startswith("image/")
    except requests.RequestException:
        pronta = False
    if not pronta:
        print("❌ A arte das boas-vindas ainda não está no site. Tente de novo em alguns minutos.")
        return False
    publicadas = 0
    for nome, configurada, publicar in REDES:
        if store.campanha_enviada(DATA, CAMPANHA, nome):
            print(f"   · {nome}: já publicado antes.")
            continue
        if not configurada():
            print(f"   ⚠️ {nome}: não configurado.")
            continue
        try:
            resultado = publicar()
        except Exception as erro:
            print(f"   ❌ {nome}: {seguranca.redigir_segredos(erro)[:200]}")
            continue
        store.marcar_campanha_enviada(DATA, CAMPANHA, nome)
        publicadas += 1
        print(f"   ✅ {nome}: {resultado}.")
    return publicadas > 0
