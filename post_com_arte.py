"""Post próprio do canal (arte e texto) no Telegram e no Bluesky (no X, só se o dono ligar).

Serve ao Raio-X dos descontos e ao "Espere um pouco": sai uma vez por data em
cada rede, e uma falha só repete na rede que falhou. Sem Facebook: por decisão
do dono, a página fica só com o Top 5.
"""
import requests

import bluesky
import buffer_facebook
import buffer_x
import config
import observabilidade
import seguranca
import store
import telegram_poster as fmt

TENTATIVAS = 3


def no_telegram(texto, url, botoes):
    corpo = requests.post(fmt.API.format(token=config.TELEGRAM_BOT_TOKEN, metodo="sendPhoto"), json={
        "chat_id": config.TELEGRAM_CHANNEL, "photo": url, "caption": texto,
        "reply_markup": {"inline_keyboard": [[{"text": nome, "url": link}] for nome, link in botoes]},
    }, timeout=30).json()
    if not corpo.get("ok"):
        raise RuntimeError(f"Telegram recusou o post: {corpo}")


def no_bluesky(texto, url, descricao, exibido, link):
    bluesky.postar_thread([(texto, [(exibido, link)], [(url, descricao)])], [], lambda _: None)


def no_x(texto, url, chave):
    buffer_facebook.publicar_confirmado(chave, buffer_x.NOME, lambda: buffer_facebook.publicar_no_canal(
        buffer_x._com_hashtag(texto), None, url, buffer_x._canal(), api_key=buffer_x._chave()),
        api_key=buffer_x._chave())


def redes(telegram, no_bsky, x):
    """[(nome, função(conteúdo, url, chave))] das redes ligadas."""
    todas = ((fmt.NOME, telegram, fmt.esta_configurada()),
             (bluesky.NOME, no_bsky, bluesky.esta_configurada()),
             (buffer_x.NOME, x, buffer_x.aceita_campanhas()))
    return [rede[:2] for rede in todas if rede[2]]


def faltam(data, campanha, ligadas):
    return [r for r in ligadas if not store.campanha_enviada(data, campanha, r[0])]


def publicar(data, campanha, nome, pendentes, conteudo, url) -> list:
    """Publica nas redes pendentes; uma falha não segura as outras. Devolve onde saiu."""
    saiu = []
    for rede, enviar in pendentes:
        chave = f"{campanha}_{data}"
        tentativas = f"{chave}:{rede}"
        try:
            enviar(conteudo, url, chave)
        except Exception as erro:
            vezes = int(store._estado(tentativas) or 0) + 1
            store._definir_estado(tentativas, str(vezes))
            print(f"   ⚠️  {nome} no {rede} não saiu ({vezes}/{TENTATIVAS}): {seguranca.redigir_segredos(erro)}")
            observabilidade.evento("campanha_falha", canal=rede, fonte=nome, motivo="erro_canal_automatico")
            if vezes >= TENTATIVAS:
                store.marcar_campanha_enviada(data, campanha, rede)
            continue
        store.marcar_campanha_enviada(data, campanha, rede)
        observabilidade.evento("campanha_publicada", canal=rede, fonte=nome, motivo="automatica")
        print(f"🔎 {nome} publicado no {rede}.")
        saiu.append(rede)
    return saiu
