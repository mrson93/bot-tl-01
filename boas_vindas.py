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
    f"{post_fixado.texto_servicos('ofertas')}\n\n"
    "👉 Ative as notificações deste canal\n\n"
    '📲 Siga também: <a href="https://www.instagram.com/ofertascanaltabarato/">Instagram</a> · '
    '<a href="https://x.com/canaltabarato">X</a> · '
    '<a href="https://www.facebook.com/canaltabarato">Facebook</a> · '
    '<a href="https://bsky.app/profile/canaltabarato.com.br">Bluesky</a>\n\n'
    "⚠️ Não vendemos nada no privado. Se oferecerem em nosso nome, é golpe"
)
TEXTO_BLUESKY = (
    "👋 Bem-vindo ao Tá Barato, agora de cara nova!\n\n"
    "✅ Ofertas com preço conferido\n\n"
    "🎟 Cupons em tempo real\n\n"
    "🔔 Alerta de preço grátis: t.me/TaBaratoAlertaDePrecoBot?start=bsky\n\n"
    "🌐 canaltabarato.com.br\n\n"
    "📲 t.me/CanalTaBarato"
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
    "🦋 Bluesky: https://bsky.app/profile/canaltabarato.com.br"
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


def _rodar(campanha, redes):
    """Uma vez por rede: rodar de novo só repete as que falharam."""
    publicadas = 0
    for nome, configurada, publicar in redes:
        if store.campanha_enviada(DATA, campanha, nome):
            print(f"   · {nome}: já feito antes.")
            continue
        if not configurada():
            print(f"   ⚠️ {nome}: não configurado.")
            continue
        try:
            resultado = publicar()
        except Exception as erro:
            print(f"   ❌ {nome}: {seguranca.redigir_segredos(erro)[:200]}")
            continue
        store.marcar_campanha_enviada(DATA, campanha, nome)
        publicadas += 1
        print(f"   ✅ {nome}: {resultado}.")
    return publicadas > 0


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
    return _rodar(CAMPANHA, REDES)


# --- Ajuste do que já foi publicado (26/12/2026) -------------------------------
# O aviso de afiliado saiu dos posts e foi para a descrição de cada perfil.
# Instagram, Facebook e X foram ajustados pelo navegador.
CAMPANHA_AJUSTE = "boas_vindas_ajuste"
INICIO_POST = "👋 Bem-vindo ao Tá Barato"


def _sem_mudanca(erro):
    return "not modified" in str(erro)


def _ajustar_canal(chamar, descricao, editar):
    """Descrição do canal e texto do post fixado, sem publicar nada de novo."""
    if len(descricao) > 255:
        raise RuntimeError("Descrição do canal passa de 255 caracteres.")
    fixado = (chamar("getChat") or {}).get("pinned_message") or {}
    texto = str(fixado.get("caption") or fixado.get("text") or "")
    if "Bem-vindo ao Tá Barato" not in texto:
        raise RuntimeError("o post fixado não é o de boas-vindas; nada foi mudado")
    for metodo, corpo in (("setChatDescription", {"description": descricao}),
                          editar(fixado["message_id"], "caption" in fixado)):
        try:
            chamar(metodo, **corpo)
        except RuntimeError as erro:
            if not _sem_mudanca(erro):
                raise
    return f"descrição e post fixado {fixado['message_id']} atualizados"


def _editar(texto, botoes):
    def montar(mensagem, com_foto):
        # Sem repetir os botões, o Telegram os apaga na edição.
        corpo = {"message_id": mensagem, "parse_mode": "HTML", "reply_markup": botoes}
        return (("editMessageCaption", {**corpo, "caption": texto}) if com_foto else
                ("editMessageText", {**corpo, "text": texto, "disable_web_page_preview": True}))
    return montar


def _ajustar_ofertas():
    return _ajustar_canal(post_fixado._canal, post_fixado.DESCRICAO_CANAL, _editar(TEXTO_TELEGRAM, BOTOES))


def _ajustar_cupons():
    return _ajustar_canal(post_fixado._cupons, post_fixado.DESCRICAO_CUPONS,
                          _editar(post_fixado.POST_CUPONS, post_fixado.BOTOES_CUPONS))


def _trocar_bluesky():
    """O Bluesky não edita post: publica o novo, fixa e só então apaga o antigo."""
    sess, pds = bluesky._sessao(), bluesky._pds()
    cabecalho = {"Authorization": f"Bearer {sess['accessJwt']}"}

    def registro(colecao, chave):
        resposta = requests.get(f"{pds}/xrpc/com.atproto.repo.getRecord", headers=cabecalho, timeout=30,
                                params={"repo": sess["did"], "collection": colecao, "rkey": chave})
        resposta.raise_for_status()
        return resposta.json()["value"]

    antigo = str((registro("app.bsky.actor.profile", "self").get("pinnedPost") or {}).get("uri") or "").rsplit("/", 1)[-1]
    if not antigo or not registro("app.bsky.feed.post", antigo)["text"].startswith(INICIO_POST):
        raise RuntimeError("o post fixado não é o de boas-vindas; nada foi mudado")
    resultado = _bluesky()
    if resultado != "publicado e fixado":
        return f"{resultado}; o antigo continua no perfil"
    try:
        apagado = requests.post(f"{pds}/xrpc/com.atproto.repo.deleteRecord", headers=cabecalho, timeout=30,
                                json={"repo": sess["did"], "collection": "app.bsky.feed.post", "rkey": antigo})
    except requests.RequestException:
        return f"{resultado}; não consegui apagar o antigo"
    return f"{resultado}; o antigo foi apagado" if apagado.ok else f"{resultado}; não consegui apagar o antigo"


FEED_ANTIGO = "promocoes-brasil"


def _excluir_feed():
    """Tira do ar o cadastro do feed Promoções Brasil (cópia guardada em 26/12/2026)."""
    sess, pds = bluesky._sessao(), bluesky._pds()
    apagado = requests.post(f"{pds}/xrpc/com.atproto.repo.deleteRecord", timeout=30,
                            headers={"Authorization": f"Bearer {sess['accessJwt']}"},
                            json={"repo": sess["did"], "collection": "app.bsky.feed.generator", "rkey": FEED_ANTIGO})
    apagado.raise_for_status()
    return "feed Promoções Brasil excluído"


AJUSTES = (
    ("Canal de ofertas", telegram_poster.esta_configurada, _ajustar_ofertas),
    ("Canal de cupons", lambda: bool(config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CANAL_CUPONS), _ajustar_cupons),
    # O feed sai antes: o post fixado novo já não fala dele.
    ("Feed do Bluesky", bluesky.esta_configurada, _excluir_feed),
    ("Bluesky", bluesky.esta_configurada, _trocar_bluesky),
)


def ajustar():
    return _rodar(CAMPANHA_AJUSTE, AJUSTES)
