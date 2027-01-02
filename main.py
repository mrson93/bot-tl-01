"""
BOT DE OFERTAS  ->  TELEGRAM + BLUESKY + FACEBOOK + INSTAGRAM

Como usar:
  python main.py            roda pra sempre, procurando e postando ofertas
  python main.py --once     roda so uma vez (bom pra testar)
  python main.py --check    so confere se as configuracoes estao certas
"""
import functools
import json
import random
import sys
import time
import hashlib
import math
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

# Faz o console do Windows aceitar emojis (evita travar ao imprimir).
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass

import re
import requests

import acompanha_post
import catalogo_chamadas
import conferencia
import config
import desempenho
import experimentos
import guias
import shopee
import texto_natural
import aliexpress
import amazon
import mercadolivre
import mercadolivre_api
import store
import telegram_poster
import balanco_semanal
import espere
import bluesky
import bluesky_fila
import telegram_ritmo
import lista_do_dia
import boas_vindas
import facebook
import botize
import buffer_x
import turnos
import instagram_stories
import carrossel
import carrossel_card
import reels
import video_reel
import relatorio
import saude
import seguranca
import shortlinks
import story_card
import story_pronto
import thread_semanal
import top5
import site_publisher
import observabilidade
import outras_lojas
import monitor
import monitor_precos
import radar_cupons
import post_fixado
import idempotencia
import conteudo
import cupom_fila

# Lojas de onde vem as ofertas.
FONTES = [shopee, aliexpress, amazon, mercadolivre]
# Lojas lidas só por API: fora do ar, o bot avisa e espaça as tentativas.
LOJAS_DE_API = {"Shopee", "AliExpress"}
# Canais onde as ofertas sao publicadas.
CANAIS = [telegram_poster, bluesky, facebook, buffer_x, instagram_stories]
# Canais que definem uma "oferta nova". Completar só os demais (cotas por
# turno de Facebook, X e Stories) não consome a vaga da rodada.
CANAIS_PRINCIPAIS = [telegram_poster, bluesky]
MAX_COMPLEMENTOS_POR_RODADA = 1
FUSO_BRASILIA = ZoneInfo("America/Sao_Paulo")

MENSAGENS_BOM_DIA = [
    "Bom dia, pessoal! ☀️ Semana começando e eu já estou de olho nas melhores ofertas. Bora economizar! 🛍️",
    "Bom dia! ☕ Já comecei a procurar os preços e cupons que realmente valem a pena hoje. Fiquem de olho! 👀",
    "Bom dia, pessoal! 😊 Metade da semana chegando e a caça às promoções já começou. Quando aparecer coisa boa, mando aqui!",
    "Bom dia! 🌤️ Já estou de olho nas ofertas de hoje para separar só o que realmente compensar. 🛒",
    "Bom dia, pessoal! 😄 Sextou, mas a busca por preço baixo não para. Bora encontrar boas ofertas! 🔥",
    "Bom dia! ☀️ Sábado também é dia de economizar. Já estou procurando as melhores oportunidades de hoje! 🛍️",
    "Bom dia, pessoal! ☕ Domingo tranquilo e ofertas boas quando aparecerem. Vou ficar de olho por aqui! 👀",
]


def fontes_ativas():
    return [f for f in FONTES if f.esta_configurada() and config.loja_ativa(f.NOME)]


def canais_ativos(cupom=False):
    """Canais com vaga agora. Com "cupom", o X usa a regra dele para cupons, que
    não espera o próximo turno de ofertas (cabe_cupom)."""
    ativos = []
    for canal in CANAIS:
        if not canal.esta_configurada():
            continue
        pode_publicar = ((cupom and getattr(canal, "cabe_cupom", None))
                         or getattr(canal, "pode_publicar", None))
        if callable(pode_publicar) and not pode_publicar():
            continue
        ativos.append(canal)
    return ativos


def sincronizar_links_lojas_site(lojas, agora=None):
    """Atualiza uma vez ao dia os atalhos afiliados exibidos na vitrine."""
    if not site_publisher.esta_configurado():
        return 0
    data = (agora or datetime.now(FUSO_BRASILIA)).date().isoformat()
    atualizados = 0
    for fonte in lojas:
        if store.link_loja_site_sincronizado(data, fonte.NOME):
            continue
        try:
            site_publisher.publicar_loja(fonte)
            store.marcar_link_loja_site_sincronizado(data, fonte.NOME)
            atualizados += 1
            print(f"🏬 Atalho afiliado de {fonte.NOME} atualizado no site.")
        except Exception as erro:
            print(f"   ⚠️  Atalho de {fonte.NOME} indisponível: "
                  f"{seguranca.redigir_segredos(erro)}")
    # Páginas de cupons das lojas (botão "Ativar na loja" dos cupons).
    if not store.link_loja_site_sincronizado(data, "Paginas de cupons"):
        feitas = site_publisher.publicar_paginas_cupons()
        if len(feitas) == len(site_publisher.PAGINAS_CUPONS):
            store.marcar_link_loja_site_sincronizado(data, "Paginas de cupons")
        if feitas:
            print(f"🎟 Páginas de cupons atualizadas no site: {', '.join(feitas)}.")
    return atualizados


# Assinaturas divulgadas em campanha recorrente. Cada uma tem link afiliado,
# hosts aceitos, atalho rastreável no site e textos próprios por rede.
ASSINATURAS = {
    "shopee_vip": {
        "nome": "Shopee VIP", "slug": "shopee-vip", "hosts": ("shopee.com.br",),
        "url": "SHOPEE_VIP_URL", "ativo": "SHOPEE_VIP_ATIVO",
        "dias": "SHOPEE_VIP_DIAS", "horas": "SHOPEE_VIP_HORAS",
        "postar": "postar_shopee_vip", "emoji": "👑",
    },
    "amazon_prime": {
        "nome": "Amazon Prime", "slug": "amazon-prime",
        "hosts": ("amzn.to", "amazon.com.br"),
        "url": "AMAZON_PRIME_TESTE_URL", "ativo": "AMAZON_PRIME_ATIVO",
        "dias": "AMAZON_PRIME_DIAS", "horas": "AMAZON_PRIME_HORAS",
        "postar": "postar_amazon_prime", "emoji": "🎬",
    },
    "cartao_amazon": {
        "nome": "Cartão Amazon", "slug": "cartao-amazon",
        "hosts": ("amzn.to", "amazon.com.br"),
        "url": "CARTAO_AMAZON_URL", "ativo": "CARTAO_AMAZON_ATIVO",
        "dias": "CARTAO_AMAZON_DIAS", "horas": "CARTAO_AMAZON_HORAS",
        "postar": "postar_cartao_amazon", "emoji": "💳",
    },
    # Passe de convidado: poucos usos, só por disparo manual (sem dias/horas).
    "claude_pro": {
        "nome": "Claude Pro", "slug": None, "hosts": ("claude.ai",),
        "url": "CLAUDE_PRO_URL", "ativo": "CLAUDE_PRO_ATIVO",
        "dias": "CLAUDE_PRO_DIAS", "horas": "CLAUDE_PRO_HORAS",
        "postar": "postar_claude_pro", "emoji": "🤖",
    },
    # Bot público de alertas de preço: não é assinatura, é um serviço do canal.
    "alerta_bot": {
        "nome": "Bot de alertas", "slug": None, "hosts": ("t.me",),
        "url": "ALERTA_BOT_URL", "ativo": "ALERTA_BOT_ATIVO",
        "dias": "ALERTA_BOT_DIAS", "horas": "ALERTA_BOT_HORAS",
        "postar": "postar_alerta_bot", "emoji": "🔔", "canais": ("Telegram",),
    },
    # O mesmo serviço para quem segue no Bluesky: um convite por dia, no
    # horário forte. O link próprio mostra quantos chegaram por ele.
    "alerta_bot_bluesky": {
        "nome": "Convite do bot de alertas", "slug": None, "hosts": ("t.me",),
        "url": "ALERTA_BOT_BLUESKY_URL", "ativo": "ALERTA_BOT_BLUESKY_ATIVO",
        "dias": "ALERTA_BOT_BLUESKY_DIAS", "horas": "ALERTA_BOT_BLUESKY_HORAS",
        "postar": "postar_convite_alertas", "emoji": "🔔", "canais": ("Bluesky",),
    },
    # Sem atalho no site, no Bluesky e no X: não é assinatura, é o próprio canal.
    "convite_telegram": {
        "nome": "Convite do Telegram", "slug": None, "hosts": ("t.me",),
        "url": "CONVITE_TELEGRAM_URL", "ativo": "CONVITE_TELEGRAM_ATIVO",
        "dias": "CONVITE_TELEGRAM_DIAS", "horas": "CONVITE_TELEGRAM_HORAS",
        "postar": "postar_convite_telegram", "emoji": "📣", "canais": ("Bluesky", "X"),
    },
}


def _link_assinatura(chave):
    item = ASSINATURAS[chave]
    url = getattr(config, item["url"])
    if not getattr(config, item["ativo"]) or not url:
        return ""
    try:
        return seguranca.validar_url_https_em_hosts(
            url, item["hosts"], f"Link do {item['nome']}"
        )
    except ValueError as erro:
        print(f"   ⚠️  {erro}")
        return ""


def sincronizar_assinatura_site(chave, agora=None):
    """Publica uma vez ao dia o destino do atalho rastreável da assinatura."""
    item = ASSINATURAS[chave]
    link = _link_assinatura(chave)
    if not link or not item.get("slug") or not site_publisher.esta_configurado():
        return False
    agora = agora or datetime.now(FUSO_BRASILIA)
    data = agora.date().isoformat()
    if store.link_loja_site_sincronizado(data, item["nome"]):
        return True
    try:
        site_publisher.publicar_assinatura(item["nome"], link, item["hosts"])
        store.marcar_link_loja_site_sincronizado(data, item["nome"])
        print(f"{item['emoji']} Link do {item['nome']} atualizado no site.")
        return True
    except Exception as erro:
        print(f"   ⚠️  Link do {item['nome']} indisponível no site: "
              f"{seguranca.redigir_segredos(erro)}")
        return False


def sincronizar_shopee_vip_site(agora=None):
    """Publica uma vez ao dia o destino do banner rastreável do Shopee VIP."""
    return sincronizar_assinatura_site("shopee_vip", agora)


def publicar_assinatura_se_preciso(chave, agora=None, alertas_cupom=0, forcar=False):
    """Publica em cada rede pendente ou imediatamente quando solicitado."""
    item = ASSINATURAS[chave]
    agora = agora or datetime.now(FUSO_BRASILIA)
    if agora.tzinfo is None:
        agora = agora.replace(tzinfo=FUSO_BRASILIA)
    else:
        agora = agora.astimezone(FUSO_BRASILIA)
    destinos = []
    canais = item.get("canais", ("Telegram", "Bluesky"))
    if "Telegram" in canais and telegram_poster.esta_configurada():
        destinos.append(("Telegram", getattr(telegram_poster, item["postar"])))
    if "Bluesky" in canais and bluesky.esta_configurada():
        destinos.append(("Bluesky", getattr(bluesky, item["postar"])))
    if "X" in canais and buffer_x.aceita_campanhas() and hasattr(buffer_x, item["postar"]):
        destinos.append(("X", getattr(buffer_x, item["postar"])))
    if (not getattr(config, item["ativo"]) or not getattr(config, item["url"])
            or not destinos):
        return False
    if (not forcar and (agora.weekday() not in getattr(config, item["dias"])
                        or agora.hour not in getattr(config, item["horas"])
                        or alertas_cupom)):
        return False
    link_direto = _link_assinatura(chave)
    if not link_direto:
        return False
    data = agora.date().isoformat()
    janela = "manha" if agora.hour < 15 else "noite"
    campanha = f"{chave}_{janela}"
    if not forcar:
        destinos = [
            (canal, postar) for canal, postar in destinos
            if not store.campanha_enviada(data, campanha, canal)
        ]
        if not destinos:
            return False
    no_site = sincronizar_assinatura_site(chave, agora)
    publicadas = 0
    for canal, postar in destinos:
        # Atalho do site com o canal (?c=): a tag/sub_id do canal entra no link.
        link = link_direto
        if no_site:
            try:
                link = site_publisher.link_publico_loja(item["slug"], canal)
            except Exception:
                link = link_direto
        try:
            postar(link, agora.toordinal())
            store.marcar_campanha_enviada(data, campanha, canal)
            observabilidade.evento(
                "campanha_publicada", canal=canal, fonte=item["nome"],
                motivo="manual" if forcar else "automatica",
            )
            print(f"{item['emoji']} {item['nome']} divulgado no {canal}.")
            publicadas += 1
        except Exception as erro:
            observabilidade.evento(
                "campanha_falha", canal=canal, fonte=item["nome"],
                motivo="erro_canal_manual" if forcar else "erro_canal_automatico",
            )
            print(f"   ⚠️  Divulgação do {item['nome']} no {canal} adiada: "
                  f"{seguranca.redigir_segredos(erro)}")
    return bool(publicadas)


def publicar_shopee_vip_se_preciso(agora=None, alertas_cupom=0, forcar=False):
    return publicar_assinatura_se_preciso("shopee_vip", agora, alertas_cupom, forcar)


def publicar_assinaturas_se_preciso(agora=None, alertas_cupom=0):
    """Campanhas automáticas de todas as assinaturas; devolve quantas saíram."""
    return (sum(int(publicar_assinatura_se_preciso(chave, agora, alertas_cupom))
                for chave in ASSINATURAS)
            + int(publicar_post_do_dia_se_preciso(agora))
            + int(publicar_reels_se_preciso(agora))
            + int(publicar_carrossel_se_preciso(agora))
            + int(publicar_top5_se_preciso(agora))
            + int(publicar_thread_se_preciso(agora))
            + int(balanco_semanal.publicar_se_preciso(agora or datetime.now(FUSO_BRASILIA)))
            + int(espere.publicar_se_preciso(agora or datetime.now(FUSO_BRASILIA))))


def publicar_thread_se_preciso(agora=None):
    """Thread semanal aprovada pelo dono (thread_semanal.py), com preço conferido agora."""
    agora = agora or datetime.now(FUSO_BRASILIA)
    return thread_semanal.publicar_se_preciso(agora, _conferir_para_thread, etiquetas)


def texto_post_do_dia(oferta, limite_titulo=110):
    titulo = " ".join(str(oferta.get("productName") or "").split())
    if len(titulo) > limite_titulo:
        titulo = titulo[:limite_titulo - 1].rsplit(" ", 1)[0].rstrip(" ,.-:") + "…"
    desconto = float(oferta.get("priceDiscountRate") or 0)
    return (f"🏆 OFERTA DO DIA\n\n{titulo}\n\n"
            f"💰 R$ {telegram_poster._preco(oferta.get('price'))} · {desconto:.0f}% off "
            f"{desempenho.com_artigo('n', oferta.get('fonte'))}")


def escolher_post_do_dia(agora):
    """Maior desconto postado hoje no canal, sem desconto inflado pela loja."""
    inicio = agora.replace(hour=0, minute=0, second=0, microsecond=0)
    fora = telegram_ritmo.ids_fora(agora)   # o convite diz que o link está no canal
    for oferta in store.ofertas_do_dia(inicio.timestamp(), agora.timestamp()):
        if str(oferta["oferta_id"]) in fora:
            continue
        try:
            oferta["_historico_preco"] = store.historico_preco(
                oferta["fonte"], oferta["oferta_id"], agora.timestamp())
        except Exception:
            oferta["_historico_preco"] = None
        if not telegram_poster.desconto_inflado(oferta):
            return oferta
    return None


def publicar_post_do_dia_se_preciso(agora=None, forcar=False):
    """Uma vez por dia, a melhor oferta vai ao Bluesky (e ao X, se ligado) com o
    convite do canal: quem quiser o link entra no Telegram."""
    agora = agora or datetime.now(FUSO_BRASILIA)
    agora = (agora.replace(tzinfo=FUSO_BRASILIA) if agora.tzinfo is None
             else agora.astimezone(FUSO_BRASILIA))
    if not config.POST_DO_DIA_ATIVO or not config.CONVITE_TELEGRAM_URL:
        return False
    if not forcar and (agora.weekday() not in config.POST_DO_DIA_DIAS
                       or agora.hour not in config.POST_DO_DIA_HORAS):
        return False
    destinos = []
    if bluesky.esta_configurada():
        destinos.append(("Bluesky", bluesky.postar_post_do_dia))
    if buffer_x.aceita_campanhas():
        destinos.append(("X", buffer_x.postar_post_do_dia))
    data = agora.date().isoformat()
    if not forcar:
        destinos = [(canal, postar) for canal, postar in destinos
                    if not store.campanha_enviada(data, "post_do_dia", canal)]
    if not destinos:
        return False
    oferta = escolher_post_do_dia(agora)
    if not oferta:
        print("🏆 Post do dia: nenhuma oferta de hoje com desconto real de 20% ou mais.")
        return False
    try:
        link = seguranca.validar_url_https_em_hosts(
            config.CONVITE_TELEGRAM_URL, ("t.me",), "Convite do Telegram")
    except ValueError as erro:
        print(f"   ⚠️  {erro}")
        return False
    texto = texto_post_do_dia(oferta)
    publicadas = 0
    for canal, postar in destinos:
        try:
            postar(texto, link, oferta["oferta_id"])
            store.marcar_campanha_enviada(data, "post_do_dia", canal)
            observabilidade.evento("campanha_publicada", canal=canal, fonte="Post do dia",
                                   motivo="manual" if forcar else "automatica")
            print(f"🏆 Post do dia no {canal}: {oferta['productName'][:60]}")
            publicadas += 1
        except Exception as erro:
            observabilidade.evento("campanha_falha", canal=canal, fonte="Post do dia",
                                   motivo="erro_canal_manual" if forcar else "erro_canal_automatico")
            print(f"   ⚠️  Post do dia no {canal} adiado: "
                  f"{seguranca.redigir_segredos(erro)}")
    return bool(publicadas)


REELS_FONTES = ("Shopee", "Amazon")  # Mercado Livre: API bloqueada e sem encurtador


def escolher_reel(agora):
    """Oferta das últimas 24 h com queda real, de preferência de casa, que não
    apareceu em Reel nos últimos dias; o preço e a foto são conferidos na loja."""
    fim = agora.timestamp()
    candidatas = [
        o for o in store.candidatas_reel(fim - 86400, fim, config.REELS_DESCONTO_MINIMO)
        if o["fonte"] in REELS_FONTES
        and not store.reel_recente(o["oferta_id"], fim - config.REELS_DIAS_SEM_REPETIR * 86400)
    ]
    aprovadas = []
    for oferta in candidatas:
        try:
            oferta["_historico_preco"] = store.historico_preco(
                oferta["fonte"], oferta["oferta_id"], fim)
        except Exception:
            oferta["_historico_preco"] = None
        if not telegram_poster.desconto_inflado(oferta):
            aprovadas.append(oferta)
    prioridade = config.REELS_CATEGORIAS_PRIORIDADE
    aprovadas.sort(key=lambda o: (str(o.get("categoria") or "").lower() in prioridade,
                                  float(o.get("priceDiscountRate") or 0)), reverse=True)
    medias = {}
    if any(o["fonte"] == "Shopee" for o in aprovadas[:6]):
        try:
            medias = site_publisher.ler_medias_shopee()
        except Exception as erro:
            print(f"   ⚠️  Reel sem médias do site: {seguranca.redigir_segredos(erro)}")
    for oferta in aprovadas[:6]:
        fonte = next((f for f in FONTES if f.NOME == oferta["fonte"]), None)
        if fonte is None or not callable(getattr(fonte, "consultar_produtos", None)):
            continue
        oid = oferta["oferta_id"]
        try:
            atual = fonte.consultar_produtos([oid]).get(oid)
        except Exception as erro:
            print(f"   ⚠️  Reel: {oid} não conferido na loja: {seguranca.redigir_segredos(erro)}")
            continue
        try:
            preco = float((atual or {}).get("price") or 0)
        except (TypeError, ValueError):
            preco = 0
        if (not atual or preco <= 0 or not atual.get("imageUrl") or not atual.get("productUrl")
                or preco > float(oferta["price"]) * 1.03):
            continue
        atual = dict(atual)
        atual["categoria"] = oferta.get("categoria") or desempenho.categoria_produto(atual)
        media, dias = medias.get(oid, (0, 0))
        if dias >= DESCONTO_MEDIDO_DIAS:
            atual["_media_30d"] = media
        return atual, fonte
    return None


def _link_do_reel(fonte, oferta):
    link = fonte.gerar_link(oferta.get("productUrl"), reels.TRACKING_ID, etiquetas(oferta))
    if shortlinks.esta_configurado():
        try:
            link = shortlinks.criar(link, oferta["oferta_id"], "Reels", fonte.NOME)
        except Exception as erro:
            print("   ⚠️  Reel com o link oficial do afiliado: "
                  f"{seguranca.redigir_segredos(erro)}")
    return link


def publicar_reels_se_preciso(agora=None, forcar=False):
    """Nos horários de REELS_HORAS, um vídeo curto da melhor oferta recente no
    Instagram e no Facebook. Devolve True se algum Reel saiu."""
    agora = agora or datetime.now(FUSO_BRASILIA)
    agora = (agora.replace(tzinfo=FUSO_BRASILIA) if agora.tzinfo is None
             else agora.astimezone(FUSO_BRASILIA))
    if not reels.esta_configurado():
        return False
    if not forcar and agora.hour not in config.REELS_HORAS:
        return False
    data, campanha = agora.date().isoformat(), f"reels_{agora.hour:02d}"
    destinos = [(reels.NOME_INSTAGRAM, reels.postar_instagram)]
    if config.REELS_FACEBOOK_ATIVO:
        destinos.append((reels.NOME_FACEBOOK, reels.postar_facebook))
    if not forcar:
        destinos = [(canal, postar) for canal, postar in destinos
                    if not store.campanha_enviada(data, campanha, canal)]
    if not destinos:
        return False
    escolha = escolher_reel(agora)
    if not escolha:
        print("🎬 Reel: nenhuma oferta recente com queda real conferida na loja.")
        return False
    oferta, fonte = escolha
    try:
        link = _link_do_reel(fonte, oferta)
        video = video_reel.gerar(oferta, link)
        gancho, valores = video_reel.gancho(oferta), video_reel.precos(oferta)
        textos = {reels.NOME_INSTAGRAM: reels.legenda(oferta, link, gancho, valores),
                  reels.NOME_FACEBOOK: reels.legenda_facebook(oferta, link, gancho, valores)}
    except Exception as erro:
        print(f"   ⚠️  Reel não montado: {seguranca.redigir_segredos(erro)}")
        observabilidade.evento("campanha_falha", canal="Reels", fonte="Reels",
                               motivo="video")
        return False
    publicados, falhas = 0, []
    for canal, postar in destinos:
        try:
            media_id = postar(video, textos[canal])
        except Exception as erro:
            falhas.append(canal)
            observabilidade.evento("campanha_falha", canal=canal, fonte="Reels",
                                   motivo="erro_canal_manual" if forcar else "erro_canal_automatico")
            print(f"   ⚠️  Reel no {canal} não publicado: {seguranca.redigir_segredos(erro)}")
            continue
        publicados += 1
        store.registrar_reel(oferta["oferta_id"], canal, media_id, agora.timestamp())
        store.marcar_campanha_enviada(data, campanha, canal)
        observabilidade.evento("campanha_publicada", canal=canal, fonte="Reels",
                               motivo="manual" if forcar else "automatica")
        print(f"🎬 Reel no {canal}: {str(oferta.get('productName'))[:60]} "
              f"({len(video) // 1024} KB)")
    # Se uma rede publicou, a outra não tenta de novo neste horário: outra
    # rodada escolheria outra oferta (a desta já virou Reel).
    if publicados:
        for canal in falhas:
            store.marcar_campanha_enviada(data, campanha, canal)
    return bool(publicados)


def _conferir_na_loja(oferta, medias):
    """Preço e foto atuais na loja (até 3% acima do postado); None se não passar."""
    fonte = next((f for f in FONTES if f.NOME == oferta["fonte"]), None)
    if fonte is None or not callable(getattr(fonte, "consultar_produtos", None)):
        return None
    oid = oferta["oferta_id"]
    try:
        atual = fonte.consultar_produtos([oid]).get(oid)
    except Exception as erro:
        print(f"   ⚠️  {oid} não conferido na loja: {seguranca.redigir_segredos(erro)}")
        return None
    try:
        preco = float((atual or {}).get("price") or 0)
    except (TypeError, ValueError):
        preco = 0
    if (not atual or preco <= 0 or not atual.get("imageUrl") or not atual.get("productUrl")
            or preco > float(oferta["price"]) * 1.03):
        return None
    atual = dict(atual)
    atual["oferta_id"] = oid
    atual["fonte"] = fonte.NOME
    atual["categoria"] = oferta.get("categoria") or desempenho.categoria_produto(atual)
    media, dias = medias.get(oid, (0, 0))
    if dias >= DESCONTO_MEDIDO_DIAS:
        atual["_media_30d"] = media
    return atual, fonte


def _conferir_para_thread(oferta):
    """(oferta de agora, fonte) ou None, com o histórico: sem ele a arte mostraria o
    desconto da loja mesmo quando o preço é o de sempre."""
    par = _preco_para_thread(oferta)
    if par:
        try:
            par[0]["_historico_preco"] = store.historico_preco(par[1].NOME, oferta["oferta_id"])
        except Exception as erro:
            print(f"   ⚠️  Thread sem o histórico de preço: {seguranca.redigir_segredos(erro)}")
            par[0]["priceDiscountRate"], par[0]["precoOriginal"] = 0, None
    return par


def _preco_para_thread(oferta):
    """Na Amazon e no Mercado Livre vale a página lida pela extensão na última hora;
    sem leitura, segue o caminho das outras lojas."""
    oid = oferta["oferta_id"]
    lida = conferencia.leituras(thread_semanal.LEITURA_VALE).get(oid)
    if not lida:
        return _conferir_na_loja(oferta, {})
    if not lida.get("disponivel") or lida.get("com_cupom"):   # o preço depende de ativar um cupom
        return None
    try:
        atual = conteudo._da_leitura(oid, {"nome": oferta["productName"], "preco": lida["preco"],
                                           "imagem": oferta["imageUrl"], "pix": lida.get("pix")})
    except Exception as erro:
        print(f"   ⚠️  {oid} fora da thread: {seguranca.redigir_segredos(erro)}")
        return None
    fonte = next((f for f in FONTES if f.NOME == oferta["fonte"]), None)
    return ({**atual, "categoria": oferta.get("categoria")}, fonte) if fonte and atual.get("productUrl") else None


def escolher_carrossel(agora):
    """(tema, [(oferta, fonte)...]) com 5 achados da semana conferidos na loja, ou None."""
    fim = agora.timestamp()
    candidatas = []
    for o in store.candidatas_reel(fim - 7 * 86400, fim, config.CAROSSEL_DESCONTO_MINIMO, limite=200):
        if (o["fonte"] not in REELS_FONTES or store.carrossel_recente(
                o["oferta_id"], fim - config.CAROSSEL_DIAS_SEM_REPETIR * 86400)):
            continue
        try:
            o["_historico_preco"] = store.historico_preco(o["fonte"], o["oferta_id"], fim)
        except Exception:
            o["_historico_preco"] = None
        if not telegram_poster.desconto_inflado(o):
            candidatas.append(o)
    if len(candidatas) < carrossel.QUANTIDADE:
        return None
    medias, cliques, conferidas = {}, {}, {}
    try:
        medias = site_publisher.ler_medias_shopee()
    except Exception as erro:
        print(f"   ⚠️  Carrossel sem médias do site: {seguranca.redigir_segredos(erro)}")
    usados = store.temas_carrossel_recentes(fim - config.CAROSSEL_DIAS_SEM_REPETIR_TEMA * 86400)
    for tema in carrossel.temas_do_dia(agora.date(), usados):
        if tema[0] == "cliques" and not cliques:
            try:
                cliques = site_publisher.resumo_cliques(
                    agora - timedelta(days=7), agora).get("por_oferta") or {}
            except Exception:
                continue
        escolhidas, consultas = [], 0
        for oferta in carrossel.ordenar(tema, candidatas, cliques):
            if len(escolhidas) == carrossel.QUANTIDADE or consultas >= 15:
                break
            if not carrossel.cabe_na_lista([o for o, _ in escolhidas], oferta, tema):
                continue
            oid = oferta["oferta_id"]
            if oid not in conferidas:
                conferidas[oid] = _conferir_na_loja(oferta, medias)
                consultas += 1
            par = conferidas[oid]
            if par and tema[2](par[0], cliques):
                escolhidas.append(par)
        if len(escolhidas) == carrossel.QUANTIDADE:
            return tema, escolhidas
    return None


def publicar_carrossel_se_preciso(agora=None, forcar=False):
    """No horário de CAROSSEL_HORAS, 5 achados num tema no Instagram (e no Facebook)."""
    agora = agora or datetime.now(FUSO_BRASILIA)
    agora = (agora.replace(tzinfo=FUSO_BRASILIA) if agora.tzinfo is None
             else agora.astimezone(FUSO_BRASILIA))
    if not carrossel.esta_configurado() or not site_publisher.esta_configurado():
        return False
    if not forcar and agora.hour not in config.CAROSSEL_HORAS:
        return False
    data, campanha = agora.date().isoformat(), f"carrossel_{agora.hour:02d}"
    destinos = [(carrossel.NOME_INSTAGRAM, carrossel.postar_instagram)]
    if config.CAROSSEL_FACEBOOK_ATIVO and not config.FACEBOOK_SO_TOP5:
        destinos.append((carrossel.NOME_FACEBOOK, carrossel.postar_facebook))
    if not forcar:
        destinos = [(canal, postar) for canal, postar in destinos
                    if not store.campanha_enviada(data, campanha, canal)]
    if not destinos:
        return False
    escolha = escolher_carrossel(agora)
    if not escolha:
        print("🖼 Carrossel: nenhum tema com 5 achados conferidos na loja.")
        # Não tenta de novo a cada rodada da hora: as candidatas não mudam.
        for canal, _ in destinos:
            store.marcar_campanha_enviada(data, campanha, canal)
        return False
    tema, pares = escolha
    ofertas = [o for o, _ in pares]
    titulo = carrossel.titulo_do_tema(tema, agora.date())
    pergunta = carrossel.PERGUNTAS.get(tema[0], "")
    try:
        itens = []
        for i, (oferta, fonte) in enumerate(pares, 1):
            link = fonte.gerar_link(oferta.get("productUrl"), carrossel.TRACKING_ID, etiquetas(oferta))
            if shortlinks.esta_configurado():
                try:
                    link = shortlinks.criar(link, oferta["oferta_id"], "Carrossel", fonte.NOME)
                except Exception as erro:
                    print(f"   ⚠️  Carrossel com link oficial: {seguranca.redigir_segredos(erro)}")
            itens.append(carrossel.item_da_pagina(i, oferta, link))
        # Uma foto por produto, baixada uma vez só para as duas redes.
        baixar = functools.cache(story_card._baixar_imagem)
        slides = {canal: carrossel_card.gerar(
            titulo, ofertas, baixar,
            altura=(carrossel_card.QUADRADO if canal == carrossel.NOME_FACEBOOK
                    else carrossel_card.ALTURA)) for canal, _ in destinos}
        textos = {carrossel.NOME_INSTAGRAM: carrossel.legenda(titulo, ofertas, pergunta),
                  carrossel.NOME_FACEBOOK: carrossel.legenda_facebook(
                      titulo, ofertas, itens, pergunta)}
        # A página dos links vai antes do post: quem abrir a bio já encontra a lista.
        carrossel.publicar_na_pagina(tema[0], titulo, itens, agora)
        urls = {canal: carrossel._hospedar(imagens) for canal, imagens in slides.items()}
    except Exception as erro:
        print(f"   ⚠️  Carrossel não montado: {seguranca.redigir_segredos(erro)}")
        observabilidade.evento("campanha_falha", canal="Carrossel", fonte="Carrossel", motivo="montagem")
        return False
    time.sleep(3)
    publicados, falhas = 0, []
    for canal, postar in destinos:
        try:
            media_id = postar(urls[canal], textos[canal])
        except Exception as erro:
            falhas.append(canal)
            observabilidade.evento("campanha_falha", canal=canal, fonte="Carrossel",
                                   motivo="erro_canal_manual" if forcar else "erro_canal_automatico")
            print(f"   ⚠️  Carrossel no {canal} não publicado: {seguranca.redigir_segredos(erro)}")
            continue
        publicados += 1
        store.registrar_carrossel([o["oferta_id"] for o in ofertas], canal, tema[0],
                                  media_id, agora.timestamp())
        store.marcar_campanha_enviada(data, campanha, canal)
        observabilidade.evento("campanha_publicada", canal=canal, fonte="Carrossel",
                               motivo="manual" if forcar else "automatica")
        print(f"🖼 Carrossel no {canal}: {titulo} ({len(slides[canal])} imagens)")
    if publicados:
        for canal in falhas:
            store.marcar_campanha_enviada(data, campanha, canal)
    return bool(publicados)


def _top5_recentes():
    """{oferta_id: quando saiu} das sequências dos últimos 3 dias."""
    try:
        dados = json.loads(store._estado("top5_recentes") or "{}")
        return {str(k): int(v) for k, v in dados.items()}
    except (TypeError, ValueError, AttributeError):
        return {}


def escolher_top5(agora):
    """5 (oferta, fonte, foto) já postadas, variadas e conferidas na loja, ou None."""
    fim = agora.timestamp()
    recentes = {k for k, v in _top5_recentes().items() if v >= fim - 3 * 86400}
    medias, cliques = {}, {}
    try:
        medias = site_publisher.ler_medias_shopee()
    except Exception as erro:
        print(f"   ⚠️  Top 5 sem médias do site: {seguranca.redigir_segredos(erro)}")
    try:
        cliques = site_publisher.resumo_cliques(
            agora - timedelta(days=3), agora).get("por_oferta") or {}
    except Exception:
        pass
    escolhidas, vistos, consultas = [], set(), 0
    # Até 3 por loja (são só duas lojas aqui); só amplia a janela (e depois solta esse teto) se faltar oferta.
    for dias, por_loja in ((1, 3), (3, 3), (3, top5.QUANTIDADE)):
        candidatas = []
        for o in store.candidatas_reel(fim - dias * 86400, fim,
                                       config.CAROSSEL_DESCONTO_MINIMO, limite=200):
            if (o["fonte"] not in REELS_FONTES or o["oferta_id"] in recentes
                    or o["oferta_id"] in vistos):
                continue
            try:
                o["_historico_preco"] = store.historico_preco(o["fonte"], o["oferta_id"], fim)
            except Exception:
                o["_historico_preco"] = None
            if not telegram_poster.desconto_inflado(o):
                candidatas.append(o)
        for oferta in top5.ordenar(candidatas, cliques):
            if len(escolhidas) == top5.QUANTIDADE or consultas >= 25:
                break
            if sum(o["fonte"] == oferta["fonte"] for o, _, _ in escolhidas) >= por_loja:
                continue
            if not carrossel.cabe_na_lista([o for o, _, _ in escolhidas], oferta, top5.TEMA):
                continue
            vistos.add(oferta["oferta_id"])
            consultas += 1
            par = _conferir_na_loja(oferta, medias)
            # A loja pode devolver outro nome: a variedade vale para o atual.
            if not par or not carrossel.cabe_na_lista(
                    [o for o, _, _ in escolhidas], par[0], top5.TEMA):
                continue
            foto = story_card._baixar_imagem(par[0].get("imageUrl"))
            if foto is not None:
                escolhidas.append((*par, foto))
        if len(escolhidas) == top5.QUANTIDADE:
            return escolhidas
    return None


def _lembrar_top5(agora, ofertas):
    """As cinco não voltam ao Top 5 por 3 dias."""
    corte = int(agora.timestamp()) - 3 * 86400
    recentes = {k: v for k, v in _top5_recentes().items() if v >= corte}
    recentes.update({o["oferta_id"]: int(agora.timestamp()) for o in ofertas})
    store._definir_estado("top5_recentes", json.dumps(recentes))


def _top5_no_facebook(agora, campanha, escolhidas, forcar=False):
    """As mesmas cinco num álbum da Página, cada uma com o seu link no texto."""
    data, canal = agora.date().isoformat(), top5.NOME_FACEBOOK
    ofertas = [o for o, _, _ in escolhidas]
    enviando = False
    try:
        itens = []
        for i, (oferta, fonte, _) in enumerate(escolhidas, 1):
            link = fonte.gerar_link(oferta.get("productUrl"), facebook.TRACKING_ID, etiquetas(oferta))
            if fonte.NOME != "Mercado Livre" and shortlinks.esta_configurado():
                try:
                    link = shortlinks.criar(link, oferta["oferta_id"], facebook.NOME, fonte.NOME)
                except Exception as erro:
                    print(f"   ⚠️  {canal} com link oficial: {seguranca.redigir_segredos(erro)}")
            itens.append(carrossel.item_da_pagina(i, oferta, link))
        urls = carrossel._hospedar(top5.gerar_facebook(ofertas, [f for _, _, f in escolhidas]))
        time.sleep(3)
        enviando = True
        carrossel.postar_facebook(urls, carrossel.legenda_facebook(
            top5.titulo(agora), ofertas, itens, "Qual você levaria?"))
    except Exception as erro:
        print(f"   ⚠️  {canal} não publicado: {seguranca.redigir_segredos(erro)}")
        observabilidade.evento("campanha_falha", canal=canal, fonte="Top 5",
                               motivo="erro_canal_manual" if forcar else "erro_canal_automatico")
        # Só tenta de novo quando é certo que o álbum não saiu.
        if enviando and not re.search(r"recusou .*\(4\d\d\)", str(erro)):
            store.marcar_campanha_enviada(data, campanha, canal)
        return False
    store.marcar_campanha_enviada(data, campanha, canal)
    _lembrar_top5(agora, ofertas)
    observabilidade.evento("campanha_publicada", canal=canal, fonte="Top 5",
                           motivo="manual" if forcar else "automatica")
    print(f"🏆 {top5.titulo(agora)} no Facebook: álbum com {len(ofertas)} ofertas.")
    return True


def publicar_top5_se_preciso(agora=None, forcar=False):
    """Em TOP5_HORAS, as cinco melhores nos Stories e num álbum do Facebook."""
    agora = agora or datetime.now(FUSO_BRASILIA)
    agora = (agora.replace(tzinfo=FUSO_BRASILIA) if agora.tzinfo is None
             else agora.astimezone(FUSO_BRASILIA))
    if not forcar and agora.hour not in config.TOP5_HORAS:
        return False
    data, campanha = agora.date().isoformat(), f"top5_{agora.hour:02d}"
    # Cada rede tem a sua chave: desligar ou falhar numa não segura a outra.
    destinos = [nome for nome, ligado in (
        (top5.NOME_FACEBOOK, top5.facebook_configurado()),
        (top5.NOME, top5.esta_configurado() and (forcar or config.TOP5_ATIVO)),
    ) if ligado and (forcar or not store.campanha_enviada(data, campanha, nome))]
    if not destinos:
        return False
    try:
        escolhidas = escolher_top5(agora)
    except Exception as erro:
        print(f"   ⚠️  Top 5 não montado: {seguranca.redigir_segredos(erro)}")
        observabilidade.evento("campanha_falha", canal=top5.NOME, fonte="Top 5", motivo="montagem")
        return False
    if not escolhidas:
        print("🏆 Top 5: menos de 5 ofertas variadas conferidas na loja.")
        for nome in destinos:
            store.marcar_campanha_enviada(data, campanha, nome)
        return False
    saiu = top5.NOME_FACEBOOK in destinos and _top5_no_facebook(agora, campanha, escolhidas, forcar)
    if top5.NOME in destinos:
        saiu = _top5_nos_stories(agora, campanha, escolhidas, forcar) or saiu
    return saiu


def _top5_nos_stories(agora, campanha, escolhidas, forcar=False):
    """A sequência numerada nos Stories, com os links em /achados."""
    data = agora.date().isoformat()
    try:
        conta = instagram_stories._conta_instagram()
        if not top5.cabe_no_limite(conta):
            print("🏆 Top 5: sem espaço no limite de 24 h do Instagram.")
            return False
        titulo = top5.titulo(agora)
        ofertas = [o for o, _, _ in escolhidas]
        itens = []
        for i, (oferta, fonte, _) in enumerate(escolhidas, 1):
            link = fonte.gerar_link(oferta.get("productUrl"), top5.TRACKING_ID, etiquetas(oferta))
            if shortlinks.esta_configurado():
                try:
                    link = shortlinks.criar(link, oferta["oferta_id"], top5.NOME, fonte.NOME)
                except Exception as erro:
                    print(f"   ⚠️  Top 5 com link oficial: {seguranca.redigir_segredos(erro)}")
            itens.append(carrossel.item_da_pagina(i, oferta, link))
        urls = carrossel._hospedar(top5.gerar(titulo, ofertas, [f for _, _, f in escolhidas]))
        time.sleep(3)
        containers = top5.preparar(conta, urls)
        # A página vem antes do primeiro Story, e só com tudo pronto na Meta:
        # assim os números da página nunca ficam diferentes dos que estão no ar.
        carrossel.publicar_na_pagina(top5.CHAVE, titulo, itens, agora)
    except Exception as erro:
        print(f"   ⚠️  Top 5 não montado: {seguranca.redigir_segredos(erro)}")
        observabilidade.evento("campanha_falha", canal=top5.NOME, fonte="Top 5", motivo="montagem")
        return False
    feitos, erro = top5.publicar(conta, containers)
    # Mesmo com falha não há nova tentativa: repetir duplicaria os que saíram.
    store.marcar_campanha_enviada(data, campanha, top5.NOME)
    if erro is not None:
        print(f"   ⚠️  Top 5 parou no Story {feitos + 1} de {len(containers)}: "
              f"{seguranca.redigir_segredos(erro)}")
        observabilidade.evento("campanha_falha", canal=top5.NOME, fonte="Top 5",
                               motivo="erro_canal_manual" if forcar else "erro_canal_automatico")
    if not feitos:
        return False
    _lembrar_top5(agora, ofertas)
    if erro is None:
        observabilidade.evento("campanha_publicada", canal=top5.NOME, fonte="Top 5",
                               motivo="manual" if forcar else "automatica")
    print(f"🏆 {titulo}: {feitos} de {len(containers)} Stories publicados.")
    return erro is None


class _MaisVendidosMercadoLivre:
    """Mercado Livre restrito aos mais vendidos da API (sem a lista manual)."""
    NOME = mercadolivre.NOME
    VALIDA_ANTES_PUBLICAR = True

    @staticmethod
    def buscar_ofertas():
        return mercadolivre_api.buscar_mais_vendidos()

    @staticmethod
    def revalidar_oferta(oferta):
        oferta_id = str(oferta.get("oferta_id") or "")
        return mercadolivre_api.consultar([oferta_id]).get(oferta_id)

    @staticmethod
    def consultar_produtos(ids):
        return mercadolivre_api.consultar(list(ids))

    def __getattr__(self, nome):
        return getattr(mercadolivre, nome)


def publicar_mais_vendido_mercadolivre() -> bool:
    """Publica agora a melhor oferta dos mais vendidos da API que passe nos filtros."""
    if not mercadolivre_api.pode_publicar():
        print("❌ API do Mercado Livre sem autorização ou sem parâmetros de afiliado.")
        return False
    fonte = _MaisVendidosMercadoLivre()
    fila = _ordenar_candidatos(buscar_candidatos(fonte))
    print(f"🔎 Mais vendidos do Mercado Livre aptos: {len(fila)} "
          f"({mercadolivre_api.resumo_diagnostico()}).")
    return _publicar_fila(fila, 1) > 0


def executar_campanha(nome):
    """Executa somente uma campanha conhecida, sem iniciar a busca de ofertas."""
    campanhas = {
        "shopee_vip": lambda: publicar_shopee_vip_se_preciso(forcar=True),
        "amazon_prime": lambda: publicar_assinatura_se_preciso("amazon_prime", forcar=True),
        "cartao_amazon": lambda: publicar_assinatura_se_preciso("cartao_amazon", forcar=True),
        "claude_pro": lambda: publicar_assinatura_se_preciso("claude_pro", forcar=True),
        "alerta_bot": lambda: publicar_assinatura_se_preciso("alerta_bot", forcar=True),
        "post_do_dia": lambda: publicar_post_do_dia_se_preciso(forcar=True),
        "reels": lambda: publicar_reels_se_preciso(forcar=True),
        "top5": lambda: publicar_top5_se_preciso(forcar=True),
        "carrossel": lambda: publicar_carrossel_se_preciso(forcar=True),
        "post_fixado_alerta": lambda: post_fixado.executar(),
        "post_fixado_facebook": lambda: post_fixado.trocar_facebook(),
        "post_fixado_canal": lambda: post_fixado.atualizar_canal(),
        "descricao_canal": lambda: post_fixado.atualizar_descricao_canal(),
        "canal_cupons": lambda: post_fixado.configurar_canal_cupons(),
        "fotos_canais": lambda: post_fixado.atualizar_fotos_canais(),
        "boas_vindas": lambda: boas_vindas.executar(),
        "boas_vindas_ajuste": lambda: boas_vindas.ajustar(),
        "mercadolivre_mais_vendido": publicar_mais_vendido_mercadolivre,
        "monitor_precos": lambda: monitor_precos.executar(),
        "conteudo": lambda: conteudo.executar(motivo_rejeicao_filtro, etiquetas, situacao_dos_canais,
                                              publicar_pedido_do_painel),
        "direct_teste": lambda: instagram_stories.diagnosticar_direct(),
        "monitor_teste": lambda: monitor_precos.executar_teste(),
    }
    executar = campanhas.get(str(nome or "").strip().lower())
    if executar is None:
        print(f"❌ Campanha desconhecida: {nome}")
        return False
    return executar()


def atualizar_catalogo_site(lojas):
    """Atualiza preços sem permitir que a vitrine interrompa as publicações."""
    if not site_publisher.esta_configurado():
        return 0
    try:
        resultado = site_publisher.atualizar_catalogo(lojas)
        total = resultado["consultados"]
        if total:
            print(f"🔄 Catálogo: {resultado['encontrados']} de {total} produto(s) "
                  "confirmado(s) com dados atuais.")
            observabilidade.evento(
                "catalogo_atualizado", quantidade=resultado["encontrados"],
            )
        return total
    except Exception as erro:
        print("⚠️ Atualização do catálogo adiada: "
              f"{seguranca.redigir_segredos(erro)}")
        observabilidade.evento("catalogo_atualizacao_falha")
        return 0


def atualizar_historico_diario(lojas):
    """Um preço por dia para Mercado Livre e AliExpress, sem travar a rodada."""
    if not site_publisher.esta_configurado():
        return 0
    try:
        resultado = site_publisher.atualizar_catalogo_diario(lojas)
        if resultado["consultados"]:
            print(f"📅 Histórico diário: {resultado['encontrados']} de {resultado['consultados']} "
                  "oferta(s) com o preço de hoje.")
        return resultado["consultados"]
    except Exception as erro:
        print(f"⚠️ Histórico diário adiado: {seguranca.redigir_segredos(erro)}")
        return 0


def enviar_bom_dia_se_preciso(agora=None) -> bool:
    """Envia uma saudacao por dia, na primeira execucao da manha."""
    agora = agora or datetime.now(FUSO_BRASILIA)
    if agora.tzinfo is None:
        agora = agora.replace(tzinfo=FUSO_BRASILIA)
    else:
        agora = agora.astimezone(FUSO_BRASILIA)
    if agora.hour < 5 or agora.hour >= 12:
        return False
    data = agora.date().isoformat()
    mensagem = MENSAGENS_BOM_DIA[agora.weekday()]
    publicou = False
    for canal in (telegram_poster, bluesky):
        if not canal.esta_configurada() or store.bom_dia_enviado(data, canal.NOME):
            continue
        try:
            if not idempotencia.reservar_bom_dia(data, canal.NOME):
                store.marcar_bom_dia_enviado(data, canal.NOME)
                print(f"☀️ Bom dia já reservado no {canal.NOME}; repetição evitada.")
                continue
            canal.postar_bom_dia(mensagem)
            publicou = True
            store.marcar_bom_dia_enviado(data, canal.NOME)
            print(f"☀️ Mensagem de bom dia publicada no {canal.NOME}.")
        except Exception as erro:
            erro_seguro = seguranca.redigir_segredos(erro)
            print(f"⚠️ Bom dia falhou no {canal.NOME}: {erro_seguro}")
    return publicou


def _revalidar_antes_de_publicar(fonte, oferta):
    """Atualiza ofertas de fontes que exigem confirmação no último instante."""
    if oferta.get("_manual"):        # conteudo.py acabou de conferir
        return oferta
    if getattr(fonte, "VALIDA_ANTES_PUBLICAR", False) is not True:
        return oferta
    oferta_id = str(oferta.get("oferta_id") or "")
    try:
        atual = fonte.revalidar_oferta(oferta)
    except Exception as erro:
        print("   ⚠️  Oferta não publicada: não foi possível confirmar preço e "
              f"disponibilidade ({seguranca.redigir_segredos(erro)}).")
        observabilidade.evento(
            "publicacao_ignorada", oferta_id=oferta_id,
            fonte=fonte.NOME, motivo="revalidacao_indisponivel",
        )
        return None
    if not atual or str(atual.get("oferta_id") or "") != oferta_id:
        print("   ⚠️  Oferta não publicada: produto não está mais vigente na lista.")
        observabilidade.evento(
            "publicacao_ignorada", oferta_id=oferta_id,
            fonte=fonte.NOME, motivo="oferta_nao_vigente",
        )
        return None
    atual, motivo = conferencia.aplicar(atual)
    if motivo:
        print(f"   ⚠️  Oferta não publicada: conferência na loja ({motivo.replace('_', ' ')}).")
        observabilidade.evento("publicacao_ignorada", oferta_id=oferta_id,
                                fonte=fonte.NOME, motivo=motivo)
        return None

    internos = {chave: valor for chave, valor in oferta.items()
                if chave.startswith("_") or chave in {"categoria", "experimento", "variante"}}
    oferta.clear()
    oferta.update(atual)
    oferta.update(internos)
    motivo = motivo_rejeicao_filtro(oferta)
    if motivo:
        print(f"   ⚠️  Oferta não publicada após atualização: {motivo}.")
        observabilidade.evento(
            "publicacao_ignorada", oferta_id=oferta_id,
            fonte=fonte.NOME, motivo=f"revalidacao_{motivo}",
        )
        return None
    return oferta


def _publicacao_recusada(erro) -> bool:
    """Indica falha em que a publicação com certeza não saiu.

    Só essas liberam a reserva do diário para nova tentativa. Erro de rede ou
    resposta sem confirmação fica reservado: o post pode estar no ar.
    """
    texto = str(erro).lower()
    if "sem confirma" in texto:
        return False
    return (isinstance(erro, (ValueError, buffer_x.buffer_api.BufferSemCota))
            or "recusou" in texto or "mas estado atual" in texto)


def _liberar_reserva(oid, canal, fonte, erro):
    if not _publicacao_recusada(erro):
        return
    try:
        idempotencia.liberar_oferta(oid, canal, fonte)
    except Exception as erro_diario:
        print(f"   ⚠️  Reserva de {canal} não liberada: "
              f"{seguranca.redigir_segredos(erro_diario)}")


def _acompanhar_post(oferta, enviado) -> None:
    """O post já saiu: uma falha aqui não pode virar "Telegram recusou"."""
    try:
        acompanha_post.guardar(oferta, enviado)
    except Exception as erro:
        print(f"   ⚠️  Post sem acompanhamento de preço: {seguranca.redigir_segredos(erro)}")


def conferir_posts_do_telegram() -> int:
    """Aviso no post que subiu de preço ou acabou; nunca atrapalha a rodada."""
    try:
        return acompanha_post.conferir()
    except Exception as erro:
        print(f"   ⚠️  Conferência dos posts do Telegram adiada: {seguranca.redigir_segredos(erro)}")
        return 0


def _paginas_da_thread() -> list:
    try:
        return thread_semanal.paginas_para_abrir(datetime.now(FUSO_BRASILIA))
    except Exception as erro:
        print(f"   ⚠️  Thread fora da conferência ao vivo: {seguranca.redigir_segredos(erro)}")
        return []


def _paginas_dos_posts() -> list:
    try:
        return acompanha_post.paginas_para_abrir()
    except Exception as erro:
        print(f"   ⚠️  Posts do Telegram fora da conferência ao vivo: {seguranca.redigir_segredos(erro)}")
        return []


def publicar(fonte, oferta: dict, somente=None) -> int:
    """Publica em todos os canais ativos, cada um com seu link rastreado.
    Com `somente` (nome do canal), publica só nele: é a oferta que esperou
    pela faixa forte. Retorna quantos canais aceitaram."""
    oferta = _revalidar_antes_de_publicar(fonte, oferta)
    if oferta is None:
        return 0
    ok = 0
    oid = oferta["oferta_id"]
    preco = float(oferta.get("price") or 0)
    preco_pendencia = None if oferta.get("curadoriaManual") and fonte.NOME in {"Amazon", "Mercado Livre"} else preco
    resultados = {}
    if catalogo_chamadas.sem_tipo(oferta):
        print("   🏷️  Sem tipo no catálogo de chamadas: "
              f"{str(oferta.get('productName') or '')[:80]}")
    repeticao = ({"repetir_apos_dias": config.DIAS_ANTES_DE_REPETIR}
                 if oferta.get("_motivo") == "repescagem" else
                 {"repetir_apos_dias": config.REPESCAGEM_BOA_DIAS}
                 if oferta.get("_motivo") == "repescagem_boa" else
                 {"repetir_apos_dias": 0}
                 if oferta.get("_motivo") in {"mais_clicada", "manual"} else {})
    repostar = oferta.get("_motivo") in {"queda_preco", "repescagem", "repescagem_boa", "mais_clicada", "manual"}
    ativos = [c for c in canais_ativos() if somente in (None, c.NOME)]
    for canal in CANAIS:
        if somente is None and canal not in ativos and canal.esta_configurada():
            resultados[canal.NOME] = ("⏭ só o Top 5" if canal is facebook and config.FACEBOOK_SO_TOP5
                                      else SEM_VAGA)
    na_lista = None
    for canal in ativos:
        # O Telegram vem primeiro em CANAIS: a escolha dele vale para as outras redes.
        if na_lista is None and somente is None and canal.NOME != telegram_ritmo.CANAL:
            na_lista = _na_lista_do_dia(oferta, resultados)
        garantida = na_lista and canal.NOME in lista_do_dia.REDES
        if canal.NOME in config.BUFFER_CANAIS and not garantida and not merece_buffer(oferta):
            resultados[canal.NOME] = "⏭ fora das melhores do dia"
            continue
        if (not store.canal_pendente(oid, canal.NOME, preco_pendencia, **repeticao)
                and not (canal.NOME == buffer_x.NOME and lista_do_dia.falta_no_x(oid))):
            observabilidade.evento("publicacao_ignorada", oferta_id=oid,
                                  canal=canal.NOME, motivo="entrega_ja_concluida")
            resultados[canal.NOME] = "✅ já entregue"
            continue
        if somente is None and canal.NOME == telegram_ritmo.CANAL:
            motivo_fora = _fora_do_telegram(oferta)
            if motivo_fora:
                resultados[canal.NOME] = motivo_fora
                continue
        # O Story sai na hora do post ou não sai: nunca para completar oferta antiga.
        if (_story_acompanha_o_telegram(canal)
                and resultados.get(telegram_poster.NOME) not in ("✅ publicado", FORA_DO_TELEGRAM)):
            resultados[canal.NOME] = "⏭ só na hora do post"
            continue
        if (canal.NOME in lista_do_dia.REDES and lista_do_dia.ativa() and somente is None
                and not garantida and not canal.sobra(lista_do_dia.reserva())):
            resultados[canal.NOME] = "⏭ vaga guardada para as melhores do dia"
            observabilidade.evento("publicacao_ignorada", oferta_id=oid,
                                   canal=canal.NOME, motivo="vaga_da_lista")
            continue
        if somente is None and _espera_no_bluesky(canal, oferta):
            resultados[canal.NOME] = "⏳ espera o horário forte"
            continue
        reservado = False
        try:
            link = fonte.gerar_link(oferta.get("productUrl"),
                                    getattr(canal, "TRACKING_ID", "") or None,
                                    etiquetas(oferta))
            # O programa de afiliados do Mercado Livre exige que o endereço
            # oficial seja compartilhado sem encurtador externo. Além de
            # cumprir essa regra, isso preserva matt_tool/tracking_id até o
            # navegador do comprador e evita perder a atribuição do clique.
            if fonte.NOME != "Mercado Livre" and shortlinks.esta_configurado():
                try:
                    link = shortlinks.criar(link, oid, canal.NOME, fonte.NOME)
                except Exception as erro_link:
                    print("   ⚠️  Link proprio indisponivel; usando afiliado oficial: "
                          f"{seguranca.redigir_segredos(erro_link)}")
            if not idempotencia.reservar_oferta(
                    oid, canal.NOME, preco, fonte.NOME, oferta=oferta,
                    repostar=repostar):
                store.registrar_reservada(oid, canal.NOME, preco, fonte.NOME)
                resultados[canal.NOME] = "✅ já entregue"
                print(f"   🛡️  {canal.NOME}: repetição evitada pelo diário remoto.")
                continue
            reservado = True
            enviado = canal.postar(oferta, link)
            store.registrar_entrega(oid, canal.NOME, True, preco, fonte.NOME)
            observabilidade.evento("publicacao_sucesso", oferta_id=oid,
                                    canal=canal.NOME, fonte=fonte.NOME)
            ok += 1
            resultados[canal.NOME] = "✅ publicado"
            if canal is telegram_poster:
                _acompanhar_post({**oferta, "fonte": fonte.NOME}, enviado)
        except idempotencia.DiarioRemotoIndisponivel:
            raise
        except Exception as e:
            erro = seguranca.redigir_segredos(e)[:500]
            store.registrar_entrega(oid, canal.NOME, False, preco, fonte.NOME, erro)
            observabilidade.evento("publicacao_falha", oferta_id=oid,
                                    canal=canal.NOME, fonte=fonte.NOME,
                                    motivo="erro_canal")
            print(f"   ⚠️  {canal.NOME} recusou: {erro}")
            resultados[canal.NOME] = "❌ falhou"
            if reservado:
                _liberar_reserva(oid, canal.NOME, fonte.NOME, e)
    if somente is not None:
        return ok
    if (na_lista and resultados.get(buffer_x.NOME) == SEM_VAGA
            and store.canal_pendente(oid, buffer_x.NOME, preco_pendencia, **repeticao)):
        lista_do_dia.faltou_no_x(oid)
    # O site funciona como o feed próprio: toda oferta escolhida para uma
    # nova rodada deve atualizar sua data de publicação, mesmo que o produto
    # já exista no catálogo.
    if site_publisher.esta_configurado() and store.canal_pendente(
            oid, "Site", preco_pendencia, **repeticao):
        reservado = False
        try:
            reservado = idempotencia.reservar_oferta(
                oid, "Site", preco, fonte.NOME, oferta=oferta, repostar=repostar
            )
            if not reservado:
                store.registrar_reservada(oid, "Site", preco, fonte.NOME)
                resultados["Site"] = "✅ já entregue"
                print("   🛡️  Site: repetição evitada pelo diário remoto.")
            else:
                site_publisher.publicar(fonte, oferta)
                store.registrar_entrega(oid, "Site", True, preco, fonte.NOME)
                observabilidade.evento("publicacao_sucesso", oferta_id=oid,
                                        canal="Site", fonte=fonte.NOME)
                resultados["Site"] = "✅ publicado"
        except idempotencia.DiarioRemotoIndisponivel:
            raise
        except Exception as e:
            erro = seguranca.redigir_segredos(e)[:500]
            store.registrar_entrega(oid, "Site", False, preco, fonte.NOME, erro)
            observabilidade.evento("publicacao_falha", oferta_id=oid,
                                    canal="Site", fonte=fonte.NOME,
                                    motivo="erro_site")
            print(f"   ⚠️  Site recusou: {erro}")
            resultados["Site"] = "❌ falhou"
            if reservado:
                _liberar_reserva(oid, "Site", fonte.NOME, e)
    elif site_publisher.esta_configurado():
        resultados["Site"] = "✅ já entregue"
    # Fora do Telegram e esperando a vez no Bluesky: o site já conta como publicada.
    if (not ok and resultados.get(telegram_poster.NOME) == FORA_DO_TELEGRAM
            and resultados.get("Site") == "✅ publicado"):
        ok = 1
    oferta["_resultados"] = resultados
    # Só junto com o post do Telegram: assim o mesmo Story nunca chega duas vezes.
    if resultados.get(telegram_poster.NOME) == "✅ publicado":
        _mandar_story_pronto(fonte, oferta)
    if resultados:
        try:
            monitor.avisar_falha_total_publicacao(
                fonte.NOME, oferta.get("productName"), resultados)
        except Exception as erro_alerta:
            print("   ⚠️  Resumo privado indisponível: "
                  f"{seguranca.redigir_segredos(erro_alerta)}")
    return ok


FORA_DO_TELEGRAM = "⏭ fora das melhores do dia"
SEM_VAGA = "⏸ limite do turno ou de 24 h"


def _fora_do_telegram(oferta) -> str:
    """Por que a oferta não sai no Telegram agora, ou "" se ela deve sair."""
    oid = str(oferta["oferta_id"])
    if oferta.get("_manual"):        # o dono pediu para sair em todos os canais
        telegram_ritmo.esquecer(oid)
        return ""
    # Voltou só para completar outra rede: continua fora.
    if oferta.get("_motivo") == "canal_pendente" and oid in telegram_ritmo.ids_fora():
        return "⏭ já tinha ficado fora"
    if not telegram_ritmo.deixar_fora(oferta, pontuacao(oferta)):
        telegram_ritmo.esquecer(oid)
        return ""
    observabilidade.evento("publicacao_ignorada", oferta_id=oid,
                           canal=telegram_ritmo.CANAL, motivo="fora_das_melhores")
    return FORA_DO_TELEGRAM


def _na_lista_do_dia(oferta, resultados) -> bool:
    """A oferta tem vaga garantida no X e nos Stories? (ver lista_do_dia)"""
    if not lista_do_dia.ativa():
        return False
    oid = str(oferta["oferta_id"])
    if lista_do_dia.contem(oid):
        return True
    if oferta.get("_manual"):
        escolhida = True
    elif (oferta.get("_motivo") == "canal_pendente"
          and resultados.get(telegram_poster.NOME) != "✅ publicado"):
        return False                 # atrasada: fica com a sobra
    elif telegram_ritmo.ativo() and telegram_poster.NOME in resultados:
        escolhida = resultados[telegram_poster.NOME] != FORA_DO_TELEGRAM
    else:
        escolhida = lista_do_dia.escolher(oferta, pontuacao(oferta))
    if escolhida:
        lista_do_dia.entrou(oid)
    return escolhida


def _completa_no_buffer(oferta, canal, cabe_atrasada) -> bool:
    """A oferta que já saiu nas outras redes ainda deve ir para o X (ou o Facebook)?"""
    if canal in lista_do_dia.REDES and lista_do_dia.ativa():
        if lista_do_dia.contem(oferta["oferta_id"]):
            return True
        if not cabe_atrasada():
            return False
    return merece_buffer(oferta)


def _story_acompanha_o_telegram(canal) -> bool:
    return canal.NOME == instagram_stories.NOME and config.STORIES_OFERTAS_ATIVO


def _mandar_story_pronto(fonte, oferta) -> bool:
    """Arte e link do produto no privado do dono; falhar aqui não afeta os posts."""
    if not story_pronto.esta_configurada():
        return False
    try:
        link = fonte.gerar_link(oferta.get("productUrl"), story_pronto.TRACKING_ID, etiquetas(oferta))
        # Mercado Livre: o programa exige o endereço oficial, sem encurtador.
        if fonte.NOME != "Mercado Livre" and shortlinks.esta_configurado():
            try:
                link = shortlinks.criar(link, oferta["oferta_id"], story_pronto.NOME, fonte.NOME)
            except Exception as erro_link:
                print("   ⚠️  Story pronto com link oficial: "
                      f"{seguranca.redigir_segredos(erro_link)}")
        story_pronto.enviar(oferta, link)
        return True
    except Exception as erro:
        print(f"   ⚠️  Story pronto não enviado: {seguranca.redigir_segredos(erro)}")
        observabilidade.evento("story_pronto_falha", oferta_id=oferta.get("oferta_id"),
                               canal=story_pronto.NOME, fonte=fonte.NOME, motivo="envio")
        return False


def _espera_no_bluesky(canal, oferta) -> bool:
    """Bluesky fora da faixa forte: só as melhores saem na hora."""
    if canal.NOME != bluesky_fila.CANAL or not config.BLUESKY_HORARIOS_ATIVO:
        return False
    if oferta.get("_manual"):        # o dono pediu para sair agora
        bluesky_fila.retirar(oferta["oferta_id"])
        return False
    # Voltou só para completar outra rede: segue esperando (ou já perdeu a vez).
    if (oferta.get("_motivo") == "canal_pendente"
            and str(oferta["oferta_id"]) in bluesky_fila.ids_retidos()):
        return True
    if not bluesky_fila.segurar(oferta, pontuacao(oferta), segundos_restantes(oferta)):
        bluesky_fila.retirar(oferta["oferta_id"])
        return False
    observabilidade.evento("publicacao_adiada", oferta_id=oferta["oferta_id"],
                           canal=canal.NOME, motivo="horario_fraco")
    return True


def liberar_fila_bluesky(agora=None) -> int:
    """Na faixa forte, publica no Bluesky as ofertas que esperaram, se o preço vale."""
    vagas = bluesky_fila.quantas_liberar(agora)
    if not vagas or bluesky not in canais_ativos():
        return 0
    feitas = 0
    # O que não está à mão agora (a leitura das lojas gira) tenta de novo depois.
    for guardada in bluesky_fila.esperando(agora)[:vagas + 4]:
        if feitas >= vagas:
            break
        conferido = _conferir_na_loja(guardada, {})
        if conferido is None:
            continue
        atual, fonte = conferido
        oferta = {**guardada, **atual}
        if motivo_rejeicao_filtro(oferta):
            continue
        bluesky_fila.retirar(guardada["oferta_id"], agora)
        feitas += publicar(fonte, oferta, somente=bluesky_fila.CANAL)
    print(f"🦋 Bluesky: {feitas} oferta(s) que esperavam o horário forte; "
          f"{len(bluesky_fila.esperando(agora))} ainda na fila.")
    return feitas


def liberar_fila_bluesky_seguro():
    try:
        liberar_fila_bluesky()
    except Exception as erro:
        print(f"⚠️ Fila do Bluesky falhou: {seguranca.redigir_segredos(erro)}")


def _timestamp_cupom(valor):
    """Converte data oficial de cupom em epoch, sem supor uma validade."""
    if valor in (None, ""):
        return None
    try:
        numero = float(valor)
        return int(numero / 1000 if numero > 10_000_000_000 else numero)
    except (TypeError, ValueError):
        pass
    try:
        return int(datetime.fromisoformat(str(valor).replace("Z", "+00:00")).timestamp())
    except ValueError:
        return None


def cupons_oficiais(ofertas):
    """Extrai somente cupons com codigo e pagina de resgate da API afiliada."""
    vistos, resultado = set(), []
    for oferta in ofertas:
        codigo = str(oferta.get("cupom") or "").strip()
        destino = str(oferta.get("productUrl") or "").strip()
        if not (codigo and destino and oferta.get("cupomResgate")):
            continue
        bruto = "|".join((str(oferta.get("fonte") or ""), codigo,
                           str(oferta.get("cupomCondicao") or ""), destino,
                           str(oferta.get("cupomExpiraEm") or "")))
        identificador = "cupom_" + hashlib.sha256(bruto.encode("utf-8")).hexdigest()[:24]
        if identificador in vistos:
            continue
        vistos.add(identificador)
        resultado.append({
            "id": identificador, "fonte": oferta.get("fonte"), "codigo": codigo,
            "titulo": str(oferta.get("cupomCondicao") or codigo), "tipo": "codigo",
            "condicao": oferta.get("cupomCondicao"), "destino": destino,
            "ativo_em": _timestamp_cupom(oferta.get("cupomAtivoEm")),
            "expira_em": _timestamp_cupom(oferta.get("cupomExpiraEm")),
            "_fonte_obj": oferta["_fonte_obj"],
        })
    return resultado


def cupons_das_plataformas(lojas):
    """Consulta feeds oficiais de campanhas sem depender de páginas externas."""
    resultado = []
    for fonte in lojas:
        buscar = getattr(fonte, "buscar_cupons", None)
        if not callable(buscar):
            continue
        try:
            encontrados = buscar()
            resultado.extend(encontrados)
            print(f"🎟 {fonte.NOME}: {len(encontrados)} campanha(s) de cupom ativa(s).")
        except Exception as erro:
            print(f"   ⚠️  Campanhas de {fonte.NOME} indisponíveis: "
                  f"{seguranca.redigir_segredos(erro)}")
    return resultado


def diagnosticar_cupons_aliexpress(agora=None):
    """Uma vez por dia registra no log as promoções oficiais do AliExpress."""
    agora = agora or datetime.now(FUSO_BRASILIA)
    chave = f"diag_cupons_aliexpress:{agora.date().isoformat()}"
    if (not aliexpress.esta_configurada() or not config.loja_ativa(aliexpress.NOME)
            or store._estado(chave)):
        return
    try:
        nomes = aliexpress.diagnosticar_promocoes()
        print(f"🎟 Diagnostico promoções AliExpress: {len(nomes)}; "
              f"exemplos: {'; '.join(n for n in nomes[:10] if n) or 'nenhuma'}.")
    except Exception as erro:
        print("   ⚠️  Diagnostico de promoções AliExpress indisponível: "
              f"{seguranca.redigir_segredos(erro)}")
    store._definir_estado(chave, "feito")


def diagnosticar_amazon_api(agora=None):
    """Uma vez por dia testa se a Creators API já libera dados de produtos."""
    agora = agora or datetime.now(FUSO_BRASILIA)
    chave = f"diag_amazon_api:{agora.date().isoformat()}"
    if not amazon.credenciais_api_configuradas() or store._estado(chave):
        return None
    store._definir_estado(chave, "feito")
    try:
        status, detalhe = amazon.diagnosticar_api()
    except Exception as erro:
        status, detalhe = "recusada", seguranca.redigir_segredos(erro)[:120]
    detalhe = seguranca.redigir_segredos(detalhe)
    print(f"🔑 Diagnostico Creators API (Amazon): {status} · {detalhe}.")
    anterior = store._estado("amazon_api_status")
    store._definir_estado("amazon_api_status", status)
    if status == "liberada" and anterior != "liberada":
        try:
            monitor.enviar_mensagem_privada(
                "🎉 A Creators API da Amazon foi liberada para a sua conta. Já dá "
                "para buscar ofertas da Amazon automaticamente, sem depender da lista."
            )
        except Exception as erro:
            print(f"   ⚠️  Aviso da Creators API não enviado: {seguranca.redigir_segredos(erro)}")
    elif anterior == "liberada" and status != "liberada":
        try:
            monitor.enviar_mensagem_privada(
                "⚠️ A Creators API da Amazon recusou a conta no teste de hoje "
                f"({detalhe}). O bot voltou a usar só a lista e a extensão; "
                "o teste se repete amanhã."
            )
        except Exception as erro:
            print(f"   ⚠️  Aviso da Creators API não enviado: {seguranca.redigir_segredos(erro)}")
    return status


def _deduplicar_cupons(cupons):
    unicos = {}
    for cupom in cupons:
        if cupom.get("id"):
            unicos[str(cupom["id"])] = cupom
    return list(unicos.values())


def publicar_cupons(cupons, agora=None) -> int:
    """Registra e alerta uma vez por canal sobre cupons oficiais novos."""
    cupons = list(cupons)
    agora = agora or datetime.now(FUSO_BRASILIA)
    site_ativo = site_publisher.esta_configurado()
    if not config.CUPOM_ALERTA_SEPARADO and not site_ativo:
        return 0
    publicados = 0
    limite_site = config.CUPOM_RESUMO_MAX_ITENS if site_ativo else 0
    publicados_site = 0
    dia = agora.date().isoformat()
    # Teto por canal e por dia: no canal de cupons cabem mais; nas redes das
    # ofertas (Bluesky, Facebook, X) poucos, para não abafar as ofertas.
    feitos_hoje, nesta_rodada = {}, {}

    def limite_do_canal(nome):
        if nome == telegram_poster.NOME:
            return config.CUPOM_ALERTAS_POR_DIA
        if nome == "Bluesky":
            return None  # sem teto por dia
        return config.CUPOM_REDES_POR_DIA

    def limite_da_rodada(nome):
        return config.CUPOM_BLUESKY_POR_RODADA if nome == "Bluesky" else config.CUPOM_ALERTAS_POR_RODADA

    def com_fila(nome):
        """Redes com poucas vagas por dia: a vaga vai para o maior desconto."""
        return nome not in (telegram_poster.NOME, "Bluesky")

    def tem_vaga(nome, cupom):
        limite = limite_do_canal(nome)
        if limite is None:
            return True
        if com_fila(nome):
            limite = cupom_fila.vagas(limite, agora, cupom)
        return ja_feitos(nome) < limite

    def ja_feitos(nome):
        if nome not in feitos_hoje:
            feitos_hoje[nome] = int(store._estado(f"cupom_alertas:{dia}:{nome}") or 0)
        return feitos_hoje[nome]

    def entregar(cupom, fila):
        nonlocal publicados
        # Poucos cupons por canal a cada rodada, até o teto do dia. As redes do
        # resumo (CUPOM_REDES_RESUMO) recebem um post só com vários cupons.
        pendentes = [canal for canal in canais_ativos(cupom=True)
                     if hasattr(canal, "postar_cupom")
                     and canal.NOME not in redes_do_resumo()
                     and nesta_rodada.get(canal.NOME, 0) < limite_da_rodada(canal.NOME)
                     and com_fila(canal.NOME) is fila
                     and tem_vaga(canal.NOME, cupom)
                     and store.cupom_pendente(cupom["id"], canal.NOME)]
        for canal in pendentes:
            try:
                link = cupom["_fonte_obj"].gerar_link(
                    cupom["destino"], getattr(canal, "TRACKING_ID", "") or None,
                    ["cupom", "resgate"],
                )
                mensagem_id = canal.postar_cupom(cupom, link)
                store.registrar_entrega_cupom(cupom["id"], canal.NOME, True)
                if mensagem_id and canal.NOME == telegram_poster.NOME:
                    store.registrar_mensagem_cupom(cupom["id"], canal.NOME, mensagem_id)
                publicados += 1
                nesta_rodada[canal.NOME] = nesta_rodada.get(canal.NOME, 0) + 1
                feitos_hoje[canal.NOME] = ja_feitos(canal.NOME) + 1
                store._definir_estado(f"cupom_alertas:{dia}:{canal.NOME}", feitos_hoje[canal.NOME])
            except Exception as erro:
                # No X, cada tentativa gasta a cota do Buffer: duas e desiste.
                store.registrar_entrega_cupom(cupom["id"], canal.NOME, False,
                                              desistir=getattr(canal, "DUAS_TENTATIVAS", False) is True)
                print(f"   ⚠️  Alerta de cupom falhou no {canal.NOME}: "
                      f"{seguranca.redigir_segredos(erro)}")

    for cupom in cupons:
        store.salvar_cupom(cupom)
        if cupom.get("_radar"):
            # O Worker já publicou no canal de cupons e no site.
            store.registrar_entrega_cupom(cupom["id"], telegram_poster.NOME, True)
            store.registrar_entrega_cupom(cupom["id"], "Site", True)
        if (site_ativo and publicados_site < limite_site
                and store.cupom_pendente(cupom["id"], "Site")):
            try:
                link_site = cupom["_fonte_obj"].gerar_link(
                    cupom["destino"], config.SITE_TRACKING_ID,
                    ["site", "cupom", "resgate"],
                )
                site_publisher.publicar_cupom(cupom, link_site)
                store.registrar_entrega_cupom(cupom["id"], "Site", True)
                store.registrar_mensagem_cupom(cupom["id"], "Site")
                publicados_site += 1
            except Exception as erro:
                store.registrar_entrega_cupom(cupom["id"], "Site", False)
                print("   ⚠️  Cupom recusado pelo Site: "
                      f"{seguranca.redigir_segredos(erro)}")
        if config.CUPOM_ALERTA_SEPARADO:
            entregar(cupom, fila=False)
    if config.CUPOM_ALERTA_SEPARADO:
        for cupom in cupom_fila.ordenar(cupons):
            entregar(cupom, fila=True)
    return publicados


class _LinkPronto:
    """Cupom do radar: o link /cupom/<id> do site já leva ao nosso afiliado;
    o canal vai junto (?c=) para a loja usar a tag/etiqueta dele."""
    @staticmethod
    def gerar_link(url, tracking_id=None, *_args, **_kwargs):
        codigo = site_publisher.codigo_canal(tracking_id)
        if not codigo or "?" in url:
            return url
        return f"{url}?c={codigo}"


# O bot para das 23h59 às 8h: a janela precisa alcançar os cupons da meia-noite.
JANELA_RADAR_S = 12 * 3600


def cupons_do_radar(agora=None) -> list:
    """Cupons que o radar (Worker) publicou nas últimas 12 h e ainda valem, para levar às redes."""
    momento = int(agora or time.time())
    try:
        resposta = requests.get(site_publisher._api_path("/api/coupons"), timeout=15,
                                allow_redirects=False)
        lista = (resposta.json() or {}).get("coupons") or [] if resposta.status_code == 200 else []
    except Exception as erro:
        print(f"   ⚠️  Cupons do radar indisponíveis: {seguranca.redigir_segredos(erro)}")
        return []
    resultado = []
    for item in lista:
        cid = str(item.get("id") or "")
        if not cid.startswith("radar_") or int(item.get("published_at") or 0) < momento - JANELA_RADAR_S:
            continue
        if item.get("expires_at") and int(item["expires_at"]) <= momento:
            continue
        resultado.append({
            "id": cid, "fonte": str(item.get("source") or ""), "codigo": str(item.get("code") or ""),
            # Cupom de resgate não tem código: o título é o desconto.
            "titulo": str(item.get("code") or item.get("title") or ""),
            "tipo": "code" if item.get("code") else "voucher", "condicao": str(item.get("condition") or ""),
            # A validade do radar é estimada por nós (12 h): guarda para parar de
            # divulgar, mas não vira "Válido até" no post.
            "destino": f"https://canaltabarato.com.br/cupom/{cid}", "ativo_em": None, "expira_em": None,
            "vale_ate": int(item["expires_at"]) if item.get("expires_at") else None,
            "_fonte_obj": _LinkPronto, "_radar": True, "_chegou_em": int(item.get("published_at") or 0),
        })
    return resultado


def publicar_cupons_sem_ofertas() -> int:
    """Rodada com a cota de ofertas esgotada: o cupom do radar acaba rápido e
    não espera o próximo turno. Os das lojas têm data e ficam para depois."""
    try:
        alertas = publicar_cupons(_deduplicar_cupons(cupons_do_radar()))
    except Exception as erro:
        print(f"   ⚠️  Cupons fora da cota de ofertas falharam: {seguranca.redigir_segredos(erro)}")
        return 0
    if alertas:
        print(f"🎟 {alertas} cupom(ns) publicado(s) sem oferta nesta rodada.")
    return alertas


def encerrar_cupons(cupons_atuais, agora=None) -> int:
    """Cupom vencido, ou que sumiu da página de cupons do Mercado Livre numa
    cópia nova da extensão: a mensagem do Telegram vira "encerrado" e o site
    mostra "Encerrado" por 24 h."""
    momento = int(agora or time.time())
    ids_atuais = {str(c.get("id")) for c in cupons_atuais}
    # Só dá para dizer que um cupom do Mercado Livre sumiu se a cópia veio.
    copia_ml = any(c.get("fonte") == mercadolivre.NOME for c in cupons_atuais)
    encerrados = 0
    for pub in store.cupons_publicados_abertos():
        vencido = bool(pub.get("expira_em")) and int(pub["expira_em"]) <= momento
        sumiu = (copia_ml and str(pub["id"]).startswith("mercadolivre_cupom_")
                 and str(pub["id"]) not in ids_atuais)
        if not (vencido or sumiu):
            continue
        try:
            if pub["canal"] == telegram_poster.NOME and pub.get("mensagem_id"):
                telegram_poster.encerrar_cupom(pub, pub["mensagem_id"])
            elif pub["canal"] == "Site" and site_publisher.esta_configurado():
                site_publisher.encerrar_cupom(pub["id"])
            store.marcar_cupom_encerrado(pub["id"], pub["canal"], momento)
            encerrados += 1
        except Exception as erro:
            print(f"   ⚠️  Aviso de cupom encerrado falhou no {pub['canal']}: "
                  f"{seguranca.redigir_segredos(erro)}")
    if encerrados:
        print(f"🎟 Cupons encerrados avisados: {encerrados}.")
    return encerrados


# À noite, quando o canal mais clica (14/12/2026: das 19h às 21h).
CONVITE_CUPONS_HORA = 20


def enviar_convite_cupons_se_preciso(agora=None) -> bool:
    """Uma vez por dia, um convite curto no canal de ofertas para o canal de cupons."""
    agora = agora or datetime.now(FUSO_BRASILIA)
    if (agora.hour != CONVITE_CUPONS_HORA or not telegram_poster.esta_configurada()
            or not config.TELEGRAM_CANAL_CUPONS):
        return False
    chave = f"convite_cupons:{agora.date().isoformat()}"
    if store._estado(chave):
        return False
    store._definir_estado(chave, "feito")
    link = "https://t.me/" + config.TELEGRAM_CANAL_CUPONS.lstrip("@")
    try:
        ativos = len(cupons_valendo(agora.timestamp()))
    except Exception:
        ativos = 0
    destaque = (f"Agora tem <b>{ativos} cupons ativos</b> por lá" if ativos > 1
                else "Os cupons agora saem só por lá")
    try:
        resposta = requests.post(telegram_poster.API.format(token=config.TELEGRAM_BOT_TOKEN, metodo="sendMessage"), json={
            "chat_id": config.TELEGRAM_CHANNEL, "parse_mode": "HTML", "disable_web_page_preview": True,
            "text": (f"🎟 <b>Cupons em tempo real</b>\n\n{destaque}: Mercado Livre, Shopee e Amazon, "
                     "com o botão de copiar o código, o aviso 5 minutos antes dos cupons com hora marcada "
                     "e o aviso de quando acabam.\n\n👇 Entre e ative as notificações."),
            "reply_markup": {"inline_keyboard": [[{"text": "🎟 Entrar no canal de cupons", "url": link}]]},
        }, timeout=30).json()
        return bool(resposta.get("ok"))
    except Exception as erro:
        print(f"⚠️ Convite do canal de cupons falhou: {seguranca.redigir_segredos(erro)}")
        return False


def radar_cupons_seguro():
    """Radar de cupons dos canais do Telegram (só avisa o admin); nunca derruba a rodada."""
    try:
        radar_cupons.executar()
    except Exception as erro:
        print(f"⚠️ Radar de cupons falhou: {seguranca.redigir_segredos(erro)}")


def cupons_valendo(agora, limite=200) -> list:
    """Cupons do resumo. Os do Mercado Livre só entram se ainda estão na página
    de cupons (última cópia da extensão), com o código e a lista de produtos."""
    try:
        na_pagina = {c["id"]: c for c in mercadolivre.buscar_cupons()}
    except Exception as erro:
        print(f"   ⚠️  Página de cupons do Mercado Livre indisponível: {seguranca.redigir_segredos(erro)}")
        na_pagina = {}
    resultado, vistos = [], set()
    for cupom in store.cupons_ativos(200, agora):
        cid, fonte = str(cupom["id"]), str(cupom.get("fonte") or "")
        if cid.startswith("mercadolivre_cupom_"):
            atual = na_pagina.get(cid)
            if not atual:
                continue
            cupom = {**cupom, **{c: atual.get(c) for c in ("codigo", "titulo", "tipo", "condicao", "produtos")}}
        elif cid.startswith("radar_"):
            cupom = {**cupom, "expira_em": None}   # estimada: não vai escrita no post
        codigo = str(cupom.get("codigo") or "").upper()
        # O mesmo código pode vir da página da loja e do radar.
        if codigo and (fonte, codigo) in vistos:
            continue
        vistos.add((fonte, codigo))
        resultado.append(cupom)
    return resultado[:limite]


def link_do_cupom_no_resumo(cupom):
    """Link de cada linha do resumo, sempre com o nosso afiliado (ou None).

    Mercado Livre: a lista de produtos onde o cupom vale, quando a página de
    cupons informou o link; senão, a própria página de cupons. Radar: a página
    do cupom no site; o resto: a página de resgate da loja.
    """
    cid = str(cupom.get("id") or "")
    try:
        if cid.startswith("mercadolivre_cupom_"):
            return mercadolivre_api.link_afiliado(
                cupom.get("produtos") or mercadolivre.PAGINA_CUPONS, telegram_poster.TRACKING_ID)
        if cid.startswith("radar_"):
            destino = str(cupom.get("destino") or "")
            return f"{destino}?c=telegram" if destino.startswith("https://") and "?" not in destino else destino or None
        fonte = {f.NOME: f for f in FONTES}.get(cupom.get("fonte"))
        return fonte.gerar_link(cupom["destino"], telegram_poster.TRACKING_ID, ["cupom", "resumo"]) if fonte else None
    except Exception as erro:
        print(f"   ⚠️  Link do cupom {cid} no resumo indisponível: {seguranca.redigir_segredos(erro)}")
        return None


def enviar_resumo_cupons_se_preciso(agora=None) -> bool:
    """Publica no Telegram um resumo de cupons ainda ativos em horas configuradas."""
    agora = agora or datetime.now(FUSO_BRASILIA)
    if agora.hour not in config.CUPOM_RESUMO_HORAS or not telegram_poster.esta_configurada():
        return False
    chave = agora.strftime("%Y-%m-%d-%H")
    if store.resumo_cupons_enviado(chave):
        return False
    cupons = cupons_valendo(agora.timestamp(), config.CUPOM_RESUMO_MAX_ITENS)
    if not cupons:
        return False
    links = {}
    try:
        for cupom in cupons:
            link = link_do_cupom_no_resumo(cupom)
            if link:
                links[cupom["id"]] = link
        if not links:
            return False
        try:
            todos = site_publisher._api_path("/cupons") + "?c=telegram"
        except Exception:
            todos = None
        telegram_poster.postar_resumo_cupons(cupons, links, todos)
        store.marcar_resumo_cupons_enviado(chave)
        return True
    except Exception as erro:
        print(f"⚠️ Resumo de cupons falhou: {seguranca.redigir_segredos(erro)}")
        return False


def redes_do_resumo() -> set:
    """Redes que juntam os cupons num post só, em vez de um post por cupom."""
    extra = {bluesky_fila.CANAL} if config.BLUESKY_HORARIOS_ATIVO else set()
    return set(config.CUPOM_REDES_RESUMO) | extra


def enviar_resumo_cupons_redes(agora=None) -> int:
    """X, Facebook e Bluesky: um post com os cupons novos desde o último resumo."""
    agora = agora or datetime.now(FUSO_BRASILIA)
    chave = agora.strftime("%Y-%m-%d-%H")
    feitos, valendo = 0, None
    for canal in canais_ativos():
        if canal.NOME not in redes_do_resumo() or not hasattr(canal, "postar_resumo_cupons"):
            continue
        horas = (config.BLUESKY_RESUMO_CUPONS_HORAS if canal.NOME == bluesky_fila.CANAL
                 else config.CUPOM_RESUMO_HORAS)
        if agora.hour not in horas:
            continue
        estado = f"resumo_cupons_redes:{canal.NOME}:{chave}"
        if store._estado(estado) == "1":
            continue
        if valendo is None:
            valendo = cupons_valendo(agora.timestamp())
        novos = [c for c in valendo
                 if store.cupom_pendente(c["id"], canal.NOME)]
        if not novos:
            continue
        try:
            canal.postar_resumo_cupons(novos[:config.CUPOM_RESUMO_MAX_ITENS],
                                       site_publisher._api_path("/cupons"), chave)
        except Exception as erro:
            print(f"   ⚠️  Resumo de cupons falhou no {canal.NOME}: {seguranca.redigir_segredos(erro)}")
            continue
        # Os que ficaram de fora estão na página de cupons do site.
        for cupom in novos:
            store.registrar_entrega_cupom(cupom["id"], canal.NOME, True)
        store._definir_estado(estado, "1")
        feitos += 1
        print(f"🎟 Resumo com {min(len(novos), config.CUPOM_RESUMO_MAX_ITENS)} cupom(ns) no {canal.NOME}.")
    return feitos


def _escolher_top(ofertas, limite=5):
    """Uma oferta por categoria primeiro; depois completa com as melhores."""
    escolhidas, categorias = [], set()
    for repetir_categoria in (False, True):
        for oferta in ofertas:
            if len(escolhidas) >= limite:
                break
            categoria = str(oferta.get("categoria") or "outros")
            if oferta in escolhidas or (not repetir_categoria and categoria in categorias):
                continue
            escolhidas.append(oferta)
            categorias.add(categoria)
    return escolhidas


def _linha_preco_whatsapp(oferta) -> str:
    preco = f"💰 R$ {telegram_poster._preco(oferta.get('preco'))}"
    desconto = float(oferta.get("desconto") or 0)
    return preco + (f" · {int(round(desconto))}% OFF" if desconto >= 1 else "")


def _chamada_telegram() -> str:
    canal = str(config.TELEGRAM_CHANNEL or "").lstrip("@")
    if canal and not canal.lstrip("-").isdigit():
        return f"📲 Receba todas na hora, grátis, no Telegram: https://t.me/{canal}"
    return ""


def montar_top_whatsapp(ofertas, limite=5):
    """Texto pronto para colar em grupos/canais do WhatsApp (sem API oficial)."""
    escolhidas = _escolher_top(ofertas, limite)
    if len(escolhidas) < 3:
        return ""
    numeros = ("1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣")
    linhas = ["🔥 *TOP OFERTAS DE HOJE · Tá Barato*", ""]
    for numero, oferta in zip(numeros, escolhidas):
        titulo = telegram_poster.limpar_titulo(oferta.get("titulo"), 70)
        link = site_publisher.link_publico_oferta(
            oferta["oferta_id"], oferta.get("titulo"), origem="whatsapp"
        )
        linhas.extend([f"{numero} {titulo}", _linha_preco_whatsapp(oferta), f"👉 {link}", ""])
    chamada = _chamada_telegram()
    if chamada:
        linhas.append(chamada)
    linhas.append("_Preços podem mudar. Contém links de afiliado._")
    return "\n".join(linhas)


def montar_posts_whatsapp(ofertas, limite=5):
    """Uma postagem por produto: foto do anúncio + legenda pronta para colar."""
    com_imagem = [o for o in ofertas if str(o.get("imagem") or "").startswith("https://")]
    escolhidas = _escolher_top(com_imagem, limite)
    if len(escolhidas) < 3:
        return []
    posts = []
    for posicao, oferta in enumerate(escolhidas, start=1):
        titulo = telegram_poster.limpar_titulo(oferta.get("titulo"), 90)
        link = site_publisher.link_publico_oferta(
            oferta["oferta_id"], oferta.get("titulo"), origem="whatsapp"
        )
        linhas = [f"🔥 *Oferta {posicao} de {len(escolhidas)} de hoje*", "",
                  f"*{titulo}*", _linha_preco_whatsapp(oferta), "", f"👉 {link}"]
        if posicao == len(escolhidas):
            chamada = _chamada_telegram()
            if chamada:
                linhas.extend(["", chamada])
        linhas.extend(["", "_Preço pode mudar. Link de afiliado._"])
        posts.append({"imagem": oferta["imagem"], "legenda": "\n".join(linhas)})
    return posts


def enviar_top_whatsapp_se_preciso(agora=None) -> bool:
    """Entrega uma vez por dia, no privado, o Top 5 para encaminhar no WhatsApp."""
    agora = agora or datetime.now(FUSO_BRASILIA)
    if (not config.TOP_WHATSAPP_ATIVO or agora.hour < config.TOP_WHATSAPP_HORA
            or not config.TELEGRAM_ADMIN_ID or not site_publisher.esta_configurado()):
        return False
    chave = f"top_whatsapp:{agora.date().isoformat()}"
    if store._estado(chave):
        return False
    try:
        ofertas = store.melhores_postadas_desde(agora.timestamp() - 86400)
        posts = montar_posts_whatsapp(ofertas)
        if posts:
            monitor.enviar_mensagem_privada(
                f"📋 {len(posts)} ofertas do dia prontas para o WhatsApp. Para cada uma: "
                "copie a legenda, compartilhe a foto no canal e cole a legenda."
            )
            for post in posts:
                monitor.enviar_foto_privada(post["imagem"], post["legenda"])
        else:
            # Sem fotos suficientes (ex.: ofertas antigas), mantém o resumo em texto.
            texto = montar_top_whatsapp(ofertas)
            if not texto:
                return False
            monitor.enviar_mensagem_privada(
                "📋 Top do dia pronto para o WhatsApp: copie a próxima mensagem e "
                "cole nos seus grupos ou no canal."
            )
            monitor.enviar_mensagem_privada(texto)
        store._definir_estado(chave, "enviado")
        return True
    except Exception as erro:
        print(f"⚠️ Top do WhatsApp falhou: {seguranca.redigir_segredos(erro)}")
        return False


def motivo_rejeicao_filtro(oferta: dict):
    """Retorna a primeira regra comercial que rejeitou a oferta."""
    desconto = float(oferta.get("priceDiscountRate") or 0)
    rating = float(oferta.get("ratingStar") or 0)
    vendas = oferta.get("sales")
    preco = float(oferta.get("price") or 0)

    # Quando a loja informa preço cheio e preço atual, o cálculo verificável
    # prevalece sobre um percentual promocional possivelmente inflado.
    original = float(oferta.get("precoOriginal") or 0)
    if original > preco > 0:
        desconto_real = max(0.0, (1 - preco / original) * 100)
        desconto = min(desconto, desconto_real) if desconto else desconto_real
        oferta["priceDiscountRate"] = round(desconto, 2)

    # Desconto medido por nós (queda sobre a média de 30 dias do site) vale
    # para o filtro quando é maior que o informado pela loja (Shopee).
    desconto = max(desconto, float(oferta.get("_desconto_medido") or 0))

    if preco < config.MIN_PRICE:
        return "preco"
    # Listas curadas já passaram pelo olho do operador.
    if not oferta.get("curadoriaManual") and desempenho.parece_replica(oferta):
        return "replica"
    if not oferta.get("curadoriaManual") and desempenho.parece_modelo_antigo(oferta):
        return "modelo_antigo"
    minimo_desconto = (min(config.MIN_DISCOUNT, config.SHOPEE_MIN_DISCOUNT)
                       if oferta.get("fonte") == "Shopee" else config.MIN_DISCOUNT)
    if desconto < minimo_desconto and not oferta.get("curadoriaManual"):
        return "desconto"
    if (desconto < config.DESCONTO_PREFERIDO and not oferta.get("cupom")
            and not oferta.get("curadoriaManual")):
        vendas_fortes = ((vendas is not None
                          and int(vendas) >= config.VENDAS_EXCECAO_DESCONTO
                          and (not rating or rating >= max(config.MIN_RATING, 4.8)))
                         # Estar entre os mais vendidos da categoria no Mercado
                         # Livre é prova social equivalente.
                         or bool(oferta.get("_ml_mais_vendido"))
                         or texto_natural.compras_no_mes(oferta) >= config.COMPRAS_MES_POPULAR)
        # Desconto abaixo do mínimo geral (só a Shopee chega aqui) não entra
        # pela comissão: precisa ser campeão de vendas.
        ganho_forte = (config.MIN_GANHO > 0 and desconto >= config.MIN_DISCOUNT
                       and ganho_por_venda(oferta) >= config.MIN_GANHO * 2)
        if not (vendas_fortes or ganho_forte):
            return "desconto_preferido"
    # so exige nota se o produto tiver nota (produtos novos podem nao ter)
    nota_minima = (max(config.MIN_RATING, config.SHOPEE_MIN_RATING)
                   if oferta.get("fonte") == "Shopee" else config.MIN_RATING)
    if rating and rating < nota_minima:
        return "avaliacao"
    # loja que nao informa numero de vendas (ex: Amazon) fica fora desse filtro
    minimo_vendas = (config.SHOPEE_MIN_SALES if oferta.get("fonte") == "Shopee"
                     else config.MIN_SALES)
    if vendas is not None and int(vendas) < minimo_vendas:
        return "vendas"
    # promocao de 80% num produto de R$ 18 rende R$ 2: ocupa o mesmo espaco no
    # canal que uma que rende R$ 40, entao exigimos um minimo por venda
    if (config.MIN_GANHO and oferta.get("comissao") is not None
            and ganho_por_venda(oferta) < config.MIN_GANHO):
        return "comissao"
    if oferta.get("fonte") == "Shopee" and espere.em_espera(oferta):
        return "espere"
    return None


def merece_buffer(oferta: dict) -> bool:
    """Facebook e X ficam com as melhores ofertas, dentro da cota do Buffer.

    Compara a nota com as das últimas publicadas da mesma loja, para cada rede
    receber as melhores de todas (a nota da Shopee, com comissão, é sempre
    maior). Com pouco histórico (menos de 20), todas passam.
    """
    if "_buffer" in oferta:
        return oferta["_buffer"]
    notas = sorted(store.notas_publicadas(oferta.get("fonte")))
    percentil = config.BUFFER_NOTA_PERCENTIL
    if percentil <= 0 or len(notas) < 20:
        oferta["_buffer"] = True
    else:
        corte = notas[min(len(notas) - 1, int(len(notas) * percentil / 100))]
        oferta["_buffer"] = pontuacao(oferta) >= corte
    return oferta["_buffer"]


def ofertas_mais_clicadas(agora=None) -> dict:
    """Cliques das últimas 48 h por oferta, lidos no máximo uma vez por hora."""
    if (not config.REPOST_CLICADAS_ATIVO or not config.REPOST_CLICADAS_POR_DIA
            or not shortlinks.esta_configurado()):
        return {}
    agora = agora or datetime.now(FUSO_BRASILIA)
    chave = "cliques_48h"
    try:
        salvo = json.loads(store._estado(chave) or "null")
    except (TypeError, ValueError):
        salvo = None
    if not salvo or agora.timestamp() - float(salvo.get("em") or 0) > 3600:
        try:
            resumo = shortlinks.resumo_cliques(agora - timedelta(hours=48), agora, por_hora=False)
            salvo = {"em": agora.timestamp(), "por_oferta": resumo.get("por_oferta") or {}}
        except Exception as erro:
            print(f"   ⚠️  Cliques por oferta indisponíveis: {seguranca.redigir_segredos(erro)}")
            salvo = {"em": agora.timestamp(), "por_oferta": {}}
        store._definir_estado(chave, json.dumps(salvo))
    return {oid: int(qtd) for oid, qtd in salvo["por_oferta"].items()
            if int(qtd) >= config.REPOST_CLICADAS_MIN_CLIQUES}


def cliques_para_repescagem(agora=None):
    """Cliques por oferta nos últimos REPESCAGEM_DIAS_CLIQUES dias (cache de 1 h).

    None quando não dá para saber (encurtador fora ou não configurado): aí a
    repescagem fica parada, em vez de voltar a repostar sem olhar cliques.
    """
    if not shortlinks.esta_configurado():
        return None
    agora = agora or datetime.now(FUSO_BRASILIA)
    chave = "cliques_repescagem"
    try:
        salvo = json.loads(store._estado(chave) or "null")
    except (TypeError, ValueError):
        salvo = None
    if not salvo or agora.timestamp() - float(salvo.get("em") or 0) > 3600:
        inicio = max(agora - timedelta(days=config.REPESCAGEM_DIAS_CLIQUES),
                     datetime.fromtimestamp(config.REPESCAGEM_CLIQUES_DESDE, FUSO_BRASILIA))
        try:
            resumo = shortlinks.resumo_cliques(inicio, agora, por_hora=False)
        except Exception as erro:
            print(f"   ⚠️  Cliques de {config.REPESCAGEM_DIAS_CLIQUES} dias indisponíveis; "
                  f"repescagem parada nesta rodada: {seguranca.redigir_segredos(erro)}")
            return None
        salvo = {"em": agora.timestamp(), "por_oferta": resumo.get("por_oferta") or {}}
        store._definir_estado(chave, json.dumps(salvo))
    return {str(oid): int(qtd) for oid, qtd in salvo["por_oferta"].items()}


def _pode_repostar_clicada(oid, preco, clicadas, agora=None) -> bool:
    """Postada num dia anterior recente, bem clicada, sem aumento de preço e
    ainda não repostada por este motivo."""
    if oid not in clicadas:
        return False
    agora = agora or datetime.now(FUSO_BRASILIA)
    postada = store.quando_postada(oid)
    inicio_hoje = agora.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    if not postada or postada >= inicio_hoje or postada < inicio_hoje - 3 * 86400:
        return False
    anterior = store.preco_quando_postada(oid)
    if anterior and preco > float(anterior):
        return False
    if store._estado(f"repost_clicada:{oid}"):
        return False
    feitos = int(store._estado(f"repost_clicadas:{agora.date().isoformat()}") or 0)
    return feitos < config.REPOST_CLICADAS_POR_DIA


def ganho_por_venda(oferta: dict) -> float:
    """Quanto essa venda deve pagar de comissao, em reais."""
    return float(oferta.get("price") or 0) * float(oferta.get("comissao") or 0)


def etiquetas(oferta: dict) -> list:
    """Marcas de rastreio para descobrir DEPOIS o que converte: faixa de preco
    e faixa de desconto. Viram subIds no link da Shopee."""
    preco = float(oferta.get("price") or 0)
    faixa = "ate50" if preco < 50 else "de50a150" if preco < 150 else "acima150"
    desconto = float(oferta.get("priceDiscountRate") or 0)
    resultado = [faixa, "desc70mais" if desconto >= 70 else "descAte69"]
    variante = str(oferta.get("variante") or "")
    if variante in {"A", "B"}:
        resultado.append(f"ab{variante}")
    return resultado


def pontuacao(oferta: dict) -> float:
    """Nota da oferta: desconto e a base, a comissao e um multiplicador.

    Multiplica em vez de somar de proposito -- somando, um produto de 20% de
    desconto com comissao gorda passaria na frente de uma promocao de 60%,
    e quem le o canal quer a promocao. Assim a comissao so desempata entre
    ofertas parecidas.
    """
    desconto = max(float(oferta.get("priceDiscountRate") or 0),
                   float(oferta.get("_desconto_medido") or 0))
    comissao = float(oferta.get("comissao") or 0)
    base = desconto * (1 + comissao * config.PESO_COMISSAO)
    # Desconto da loja inflado (preço no normal que vimos): metade do peso.
    if telegram_poster.desconto_inflado(oferta):
        base *= 0.5
    elif telegram_poster.faixa_preco(oferta) == 2:
        base += config.PRECO_CAIU_BONUS
    multiplicador = oferta.get("_multiplicador_desempenho")
    if multiplicador is None:
        multiplicador = store.multiplicador_desempenho(oferta)
    nota = base * float(multiplicador) * config.peso_loja(oferta.get("fonte"))
    # Avaliação, prova social e ganho estimado deixam de ser meros dados
    # decorativos e ajudam a escolher entre descontos parecidos.
    rating = float(oferta.get("ratingStar") or 0)
    vendas = max(0, int(oferta.get("sales") or 0))
    if rating:
        nota += max(0, rating - 4.0) * 8
        if rating >= config.NOTA_ALTA:
            nota += config.NOTA_ALTA_BONUS
        elif rating < config.NOTA_BAIXA:
            nota -= config.NOTA_BAIXA_PENALIDADE
    if vendas:
        nota += min(18, math.log10(vendas + 1) * 4)
    compras = texto_natural.compras_no_mes(oferta)
    if compras:
        nota += min(30, math.log10(compras + 1) * 7)
    nota += min(12, ganho_por_venda(oferta) / 4)
    # Loja oficial passa mais confiança a quem ainda não conhece o canal.
    if desempenho.loja_oficial(oferta):
        nota += config.LOJA_OFICIAL_BONUS
    # Tipos de produto e faixa de preço que já viraram venda no canal.
    categoria = oferta.get("categoria") or desempenho.categoria_produto(oferta)
    if categoria in config.CATEGORIAS_QUE_VENDEM:
        nota += config.CATEGORIA_QUE_VENDE_BONUS
    try:
        preco = float(oferta.get("price") or 0)
    except (TypeError, ValueError):
        preco = 0
    minimo, maximo = config.FAIXA_PRECO_QUE_VENDE
    if minimo <= preco <= maximo:
        nota += config.FAIXA_PRECO_QUE_VENDE_BONUS
    minimo, maximo = config.FAIXA_PRECO_CLIQUE
    if minimo <= preco <= maximo:
        nota += config.FAIXA_PRECO_CLIQUE_BONUS
    if (categoria == "eletronicos" and preco >= config.ELETRONICO_CARO_A_PARTIR
            and desconto < config.ELETRONICO_CARO_DESCONTO_LIVRE):
        nota -= config.ELETRONICO_CARO_PENALIDADE
    # Cupons retornados oficialmente pelas plataformas são escassos e podem
    # acabar antes da próxima rodada; entram no topo sem ignorar filtros.
    if str(oferta.get("cupom") or "").strip():
        nota += config.CUPOM_PRIORIDADE_BONUS
    if oferta.get("blackFriday"):
        nota += config.BLACK_FRIDAY_BONUS
    return nota


def dentro_do_horario() -> bool:
    hora = datetime.now().hour
    if config.HORA_INICIO <= config.HORA_FIM:
        return config.HORA_INICIO <= hora <= config.HORA_FIM
    # janela que atravessa a meia-noite (ex: 6 as 1 = 06:00 ate 01:59)
    return hora >= config.HORA_INICIO or hora <= config.HORA_FIM


def minutos_para_proximo(agora=None) -> int:
    """Sorteia uma vez o intervalo real; o resultado sera persistido."""
    agora = agora or datetime.now()
    minimo, maximo = config.MIN_MINUTOS_ENTRE_POSTS, config.MAX_MINUTOS_ENTRE_POSTS
    if agora.hour not in config.HORAS_PICO:
        minimo = config.MIN_MINUTOS_FORA_PICO
        maximo = config.MAX_MINUTOS_FORA_PICO
    return random.randint(min(minimo, maximo), max(minimo, maximo))


def agendar_proxima(tentativa_curta=False, agora=None):
    agora = agora or datetime.now()
    minutos = minutos_para_proximo(agora)
    if tentativa_curta and minutos > 0:
        minutos = config.RETRY_MINUTES
    alvo = int(agora.timestamp()) + minutos * 60
    store.definir_proximo_post(alvo)
    print(f"⏰ Proxima tentativa: {datetime.fromtimestamp(alvo).strftime('%H:%M')} ({minutos} min).")


def tipo_falha_fonte(erro) -> str:
    """Separa bloqueio da loja de mudança na página, que exige ajuste no bot."""
    resposta = getattr(erro, "response", None)
    status = getattr(resposta, "status_code", None)
    if status in {403, 429} or (status and status >= 500):
        return "bloqueio"
    if isinstance(erro, (requests.ConnectionError, requests.Timeout)):
        return "conexao"
    texto = str(erro).lower()
    if "nenhuma oferta" in texto or "incompleto" in texto or isinstance(erro, ValueError):
        return "pagina_mudou"
    return "erro"


def repescagem_boa(oferta, preco, agora=None) -> bool:
    """Sem cliques, mas ainda boa: postada há REPESCAGEM_BOA_DIAS dias ou mais,
    desconto do dia alto e preço que não subiu; até N por dia."""
    oid = str(oferta.get("oferta_id") or "")
    hoje = datetime.now(FUSO_BRASILIA).date().isoformat()
    if int(store._estado(f"repescagem_boa:{hoje}") or 0) >= config.REPESCAGEM_BOA_POR_DIA:
        return False
    dias = store.dias_desde_postagem(oid, agora)
    if dias is None or dias < config.REPESCAGEM_BOA_DIAS:
        return False
    if float(oferta.get("priceDiscountRate") or 0) < config.REPESCAGEM_BOA_DESCONTO:
        return False
    anterior = store.preco_quando_postada(oid)
    return bool(preco) and (anterior is None or preco <= anterior)


DESCONTO_MEDIDO_DIAS = 5


def aplicar_desconto_medido(ofertas, medias=None):
    """Anota a queda real de cada produto sobre a média de 30 dias do site.

    Não muda o desconto que a loja informa (é ele que aparece no post); entra
    no filtro e na nota. Com 7+ dias, também alimenta o selo "abaixo do preço
    normal" quando o bot ainda não tem histórico próprio do produto.
    """
    if medias is None:
        if not site_publisher.esta_configurado():
            return 0
        try:
            medias = site_publisher.ler_medias_shopee()
        except Exception as erro:
            print(f"   ⚠️  Médias da Shopee indisponíveis: {seguranca.redigir_segredos(erro)}")
            return 0
    marcadas = 0
    for oferta in ofertas:
        media, dias = medias.get(str(oferta.get("oferta_id") or ""), (0, 0))
        try:
            preco = float(oferta.get("price") or 0)
        except (TypeError, ValueError):
            preco = 0
        if not preco or not media or dias < DESCONTO_MEDIDO_DIAS or preco >= media:
            continue
        oferta["_desconto_medido"] = round((1 - preco / media) * 100, 1)
        oferta["_media_site"] = {"mediana": round(media, 2), "dias_observados": dias,
                                 "desde_dias": 30}
        marcadas += 1
    if marcadas:
        print(f"   📉 Shopee: {marcadas} produto(s) abaixo da média de 30 dias do site.")
    return marcadas


def completar_historicos(ofertas, loja=""):
    """Busca no site os preços de dias anteriores de quem pode ser postado.

    Sem o site, vale o que o bot anotou sozinho; a rodada não para.
    """
    if not ofertas or not site_publisher.esta_configurado():
        return 0
    try:
        faltam = store.historicos_a_buscar([o.get("oferta_id") for o in ofertas])
        if not faltam:
            return 0
        historicos = site_publisher.ler_historicos(faltam)
        store.guardar_historicos_site(faltam, historicos)
    except Exception as erro:
        print(f"   ⚠️  Histórico de preços do site indisponível: {seguranca.redigir_segredos(erro)}")
        return 0
    print(f"   📒 {loja}: {len(historicos)} de {len(faltam)} produto(s) já tinham preço anotado no site.")
    return len(historicos)


def _ofertas_da_reserva(fonte) -> list:
    """Reserva da loja (hoje só a Shopee) quando a busca geral da API falha."""
    buscar = getattr(fonte, "buscar_reserva", None)
    if not callable(buscar):
        return []
    try:
        ofertas = buscar() or []
    except Exception as erro:
        print(f"   ⚠️  Reserva {fonte.NOME} indisponível: "
              f"{seguranca.redigir_segredos(erro)}")
        return []
    if ofertas:
        observabilidade.evento("reserva_usada", fonte=fonte.NOME, quantidade=len(ofertas))
    return ofertas


# Motivo provável de cada loja ter ficado sem ofertas aptas nesta rodada,
# usado só no aviso "loja sem ofertas" (monitor.avisar_loja_sem_ofertas).
MOTIVO_SEM_OFERTAS = {}


def buscar_candidatos(fonte, so_reserva=False) -> list:
    """Busca e filtra uma loja; a publicação acontece só após comparar todas.

    Com so_reserva, filtra só a reserva da loja (a busca já rodou sem aptas).
    """
    api = fonte.NOME in LOJAS_DE_API
    via_reserva = False
    if so_reserva:
        ofertas = _ofertas_da_reserva(fonte)
        if not ofertas:
            return []
        via_reserva = True
    elif api and monitor.api_em_espera(fonte.NOME):
        print(f"⏸️  {fonte.NOME}: API fora do ar; próxima tentativa em até 30 min.")
        MOTIVO_SEM_OFERTAS[fonte.NOME] = "a API da loja está fora do ar"
        ofertas = _ofertas_da_reserva(fonte)
        if not ofertas:
            return []
        via_reserva = True
    else:
        print(f"🔎 Buscando ofertas em {fonte.NOME}...")
    try:
        if not via_reserva:
            ofertas = fonte.buscar_ofertas()
    except Exception as e:
        erro = seguranca.redigir_segredos(e)
        print(f"   ❌ Erro ao buscar ofertas em {fonte.NOME}: {erro}")
        MOTIVO_SEM_OFERTAS[fonte.NOME] = f"a leitura falhou ({erro})"
        observabilidade.evento("fonte_falha", fonte=fonte.NOME,
                                motivo=tipo_falha_fonte(e))
        if api:
            try:
                monitor.registrar_api_fora(fonte.NOME, erro)
            except Exception as erro_alerta:
                print("   ⚠️  Aviso de API fora indisponível: "
                      f"{seguranca.redigir_segredos(erro_alerta)}")
        if fonte.NOME in {"Amazon", "Mercado Livre"}:
            try:
                monitor.avisar_falha_lista(fonte.NOME, erro)
            except Exception as erro_alerta:
                print("   ⚠️  Aviso da lista indisponível: "
                      f"{seguranca.redigir_segredos(erro_alerta)}")
        ofertas = _ofertas_da_reserva(fonte)
        if not ofertas:
            return []
        via_reserva = True

    if fonte.NOME in {"Amazon", "Mercado Livre"}:
        store._definir_estado(f"falha_lista:{fonte.NOME.lower().replace(' ', '_')}", "normal")
    if api and not via_reserva:
        try:
            monitor.registrar_api_ok(fonte.NOME)
        except Exception as erro_alerta:
            print("   ⚠️  Aviso de API de volta indisponível: "
                  f"{seguranca.redigir_segredos(erro_alerta)}")

    print(f"   {len(ofertas)} ofertas recebidas. Aplicando filtros...")
    if not so_reserva:
        MOTIVO_SEM_OFERTAS[fonte.NOME] = (
            f"a busca funcionou ({len(ofertas)} produtos lidos), mas nenhum passou nos "
            "filtros ou já tinha sido postado" if ofertas
            else "a leitura não trouxe nenhuma oferta (extensão ou lista sem produtos)")
    for oferta in ofertas:
        oferta["fonte"] = oferta.get("fonte") or fonte.NOME
    observabilidade.evento("ofertas_recebidas", fonte=fonte.NOME,
                            quantidade=len(ofertas))

    nomes_canais = [c.NOME for c in canais_ativos()]
    if site_publisher.esta_configurado():
        nomes_canais.append("Site")
    clicadas = ofertas_mais_clicadas()
    cliques_periodo = None   # lidos só se aparecer alguma repescagem
    canais_buffer = [n for n in nomes_canais if n in config.BUFFER_CANAIS]
    canais_gerais = [n for n in nomes_canais if n not in config.BUFFER_CANAIS
                     and not (n == instagram_stories.NOME and config.STORIES_OFERTAS_ATIVO)]
    # O que espera o horário forte do Bluesky não é entrega que falhou.
    retidas_bluesky = bluesky_fila.ids_retidos()
    fora_do_telegram = telegram_ritmo.ids_fora()
    cabe_atrasada = functools.cache(
        lambda: lista_do_dia.hora_das_sobras() and buffer_x.sobra(lista_do_dia.reserva()))
    candidatos = []
    comerciais = []
    rejeicoes = {
        "sem_id": 0, "preco": 0, "desconto": 0,
        "desconto_preferido": 0, "avaliacao": 0, "vendas": 0,
        "comissao": 0, "repetida": 0, "replica": 0, "modelo_antigo": 0,
        "repescagem_sem_cliques": 0, "botize": 0, "espere": 0,
    }
    if fonte.NOME == "Shopee":
        aplicar_desconto_medido(ofertas)
    # Amazon: pula o que o Botize já postou no canal (mesmo produto duas vezes).
    do_botize = set()
    if fonte.NOME == "Amazon" and config.BOTIZE_DEDUPE_HORAS:
        try:
            do_botize = botize.asins_recentes()
        except Exception as erro:
            print(f"   ⚠️  Posts do Botize indisponíveis: {seguranca.redigir_segredos(erro)}")
    for oferta in ofertas:
        if do_botize and str(oferta.get("oferta_id") or "").removeprefix("amazon_") in do_botize:
            rejeicoes["botize"] += 1
            continue
        oferta["categoria"] = (oferta.get("categoria")
                               or desempenho.categoria_produto(oferta))
        oferta["_fonte_obj"] = fonte
        experimentos.aplicar(oferta)
        if not oferta.get("oferta_id"):
            rejeicoes["sem_id"] += 1
            continue
        motivo_filtro = motivo_rejeicao_filtro(oferta)
        if motivo_filtro:
            rejeicoes[motivo_filtro] += 1
            continue
        comerciais.append(oferta)

    # O histórico de velocidade só precisa dos produtos aptos a concorrer por
    # uma publicação. Guardar centenas de itens já rejeitados em toda rodada
    # fazia o snapshot crescer continuamente sem melhorar a seleção comercial.
    velocidades = store.registrar_vendas_produtos(
        comerciais, janela_dias=config.PICO_JANELA_VENDAS_DIAS
    )
    store.registrar_precos_produtos(comerciais)
    completar_historicos(comerciais, fonte.NOME)
    for oferta in comerciais:
        chave_velocidade = (
            oferta["fonte"], str(oferta.get("oferta_id") or "")
        )
        velocidade = velocidades.get(chave_velocidade, {})
        oferta["_vendas_24h"] = velocidade.get("24h")
        oferta["_vendas_janela"] = velocidade.get("janela")
        oid = oferta["oferta_id"]
        preco = float(oferta.get("price") or 0)
        curada = bool(oferta.get("curadoriaManual")) and fonte.NOME in {"Amazon", "Mercado Livre"}
        # Item da lista curada que segue em promoção (ou com selo Black Friday)
        # volta pela regra normal: após DIAS_ANTES_DE_REPETIR dias ou com queda
        # de preço. Sem desconto, sai uma vez só.
        em_promocao = float(oferta.get("priceDiscountRate") or 0) > 0
        uma_vez = curada and not oferta.get("blackFriday") and not em_promocao
        motivo = (None if uma_vez and store.ja_postada(oid) else
                  store.avaliar_elegibilidade(oid, preco,
                      config.DIAS_ANTES_DE_REPETIR, config.QUEDA_PRECO_REPOST_PERCENT))
        if motivo == "repescagem":
            # Sem inéditas, volta só o que o público clicou (as mais clicadas
            # primeiro, na ordenação). Sem saber os cliques, não reposta.
            if cliques_periodo is None:
                cliques_periodo = cliques_para_repescagem() or {}
            oferta["_cliques_periodo"] = cliques_periodo.get(oid, 0)
            if oferta["_cliques_periodo"] < config.REPESCAGEM_MIN_CLIQUES:
                motivo = "repescagem_boa" if repescagem_boa(oferta, preco) else None
                if motivo is None:
                    rejeicoes["repescagem_sem_cliques"] += 1
        if motivo is None and _pode_repostar_clicada(oid, preco, clicadas):
            motivo = "mais_clicada"
            oferta["_cliques"] = clicadas[oid]
        # Uma entrega que falhou continua elegivel mesmo durante o cooldown.
        # Facebook e X só contam como pendentes para as melhores ofertas.
        preco_pendente = None if curada else preco
        gerais = ([c for c in canais_gerais if c != bluesky_fila.CANAL]
                  if str(oid) in retidas_bluesky else canais_gerais)
        if str(oid) in fora_do_telegram:
            gerais = [c for c in gerais if c != telegram_ritmo.CANAL]
        pendente = (store.ha_canal_pendente(oid, gerais, preco_pendente)
                    or any((store.ha_canal_pendente(oid, [canal], preco_pendente)
                            or (canal == buffer_x.NOME and lista_do_dia.falta_no_x(oid)))
                           and _completa_no_buffer(oferta, canal, cabe_atrasada)
                           for canal in canais_buffer))
        if motivo or pendente:
            oferta["_motivo"] = motivo or "canal_pendente"
            if motivo == "queda_preco":
                oferta["_preco_publicacao_anterior"] = store.preco_quando_postada(oid)
            oferta["_historico_preco"] = (store.historico_preco(fonte.NOME, oid)
                                          or oferta.get("_media_site"))
            if telegram_poster.desconto_inflado(oferta):
                observabilidade.evento("selo_preco", fonte=fonte.NOME, motivo="desconto_inflado")
            elif telegram_poster._texto_historico(oferta).startswith("📊"):
                observabilidade.evento("selo_preco", fonte=fonte.NOME, motivo="abaixo_normal")
            candidatos.append(oferta)
        else:
            rejeicoes["repetida"] += 1
    detalhes = ", ".join(
        f"{nome}={total}" for nome, total in rejeicoes.items() if total
    ) or "nenhuma rejeicao"
    com_cupom = sum(bool(str(o.get("cupom") or "").strip()) for o in ofertas)
    com_prazo = sum(1 for o in ofertas if segundos_restantes(o))
    black_friday = sum(1 for o in candidatos if o.get("blackFriday"))
    print(f"   Diagnostico {fonte.NOME}: elegiveis={len(candidatos)}; {detalhes}; "
          f"com_cupom_na_api={com_cupom}; com_prazo={com_prazo}; "
          f"black_friday={black_friday}.")
    observabilidade.evento("ofertas_elegiveis", fonte=fonte.NOME,
                            quantidade=len(candidatos))
    for motivo, total in rejeicoes.items():
        if total:
            observabilidade.evento("ofertas_rejeitadas", fonte=fonte.NOME,
                                    motivo=motivo, quantidade=total)
    # Sem lista manual (Mercado Livre só pela API) não há estoque para repor.
    if (fonte.NOME == "Amazon"
            or (fonte.NOME == "Mercado Livre" and config.MERCADOLIVRE_LIST_URL)):
        ineditas = sum(not store.ja_postada(o["oferta_id"]) for o in comerciais)
        store.registrar_estoque_lista(fonte.NOME, ineditas, len(ofertas))
        try:
            monitor.avisar_estoque_lista(fonte.NOME, ineditas)
        except Exception as erro_alerta:
            print("   ⚠️  Aviso de estoque indisponível: "
                  f"{seguranca.redigir_segredos(erro_alerta)}")
    # A busca funcionou mas nada passou nos filtros: tenta a reserva da loja.
    if not candidatos and not via_reserva and callable(getattr(fonte, "buscar_reserva", None)):
        print(f"   🛟 {fonte.NOME}: busca sem ofertas aptas; tentando a reserva.")
        return buscar_candidatos(fonte, so_reserva=True)
    return candidatos


URGENTE_SEGUNDOS = 6 * 3600


def segundos_restantes(oferta, agora=None):
    """Tempo até o fim informado da oferta (expira_em), ou None se não houver."""
    expira = oferta.get("expira_em")
    if not expira:
        return None
    try:
        if isinstance(expira, str) and not expira.isdigit():
            prazo = datetime.fromisoformat(expira.replace("Z", "+00:00")).timestamp()
        else:
            prazo = float(expira)
        if prazo > 10_000_000_000:
            prazo /= 1000
    except (TypeError, ValueError, OverflowError):
        return None
    restante = prazo - (agora or time.time())
    return restante if restante > 0 else None


def faixa_urgencia(restante) -> int:
    if not restante:
        return 0
    if restante <= URGENTE_SEGUNDOS:
        return 3
    if restante <= 24 * 3600:
        return 2
    return 1 if restante <= 48 * 3600 else 0


def _vendedor(oferta) -> str:
    """Vendedor ou marca para o limite diário por loja.

    Vazio quando o campo só repete a plataforma ("Amazon", nas buscas da
    extensão): senão todos os produtos dela dividiriam 3 vagas por dia."""
    loja = str(oferta.get("shopName") or "").strip().casefold()
    return "" if loja in {str(f.NOME).casefold() for f in FONTES} else loja


def faixa_popular(oferta) -> int:
    """Quanto o produto vende, em faixas: dentro da loja, vem antes do desconto."""
    compras = texto_natural.compras_no_mes(oferta)
    if not compras:
        # Sem o número: a lista escolhida à mão fica no meio; o resto, no fim.
        return 1 if oferta.get("curadoriaManual") else 0
    popular = config.COMPRAS_MES_POPULAR
    return 3 if compras >= 5 * popular else 2 if compras >= popular else 1 if compras >= popular / 5 else 0


def _ordenar_candidatos(candidatos):
    candidatos = list(candidatos)
    recentes = store.ofertas_recentes(config.DIVERSIDADE_JANELA_POSTS)
    historico = store.ofertas_desde(config.DIAS_BLOQUEIO_PRODUTO_SEMELHANTE)
    lojas_hoje = store.posts_por_loja_hoje()
    multiplicadores = store.multiplicadores_desempenho(candidatos)
    elegiveis = []
    bloqueadas_loja = 0
    bloqueadas_semelhanca = 0
    bloqueadas_tipo = 0
    desde_tipo = time.time() - config.HORAS_ENTRE_MESMO_TIPO * 3600
    tipos_recentes = {}   # tipo → ids postados na janela
    for anterior in (store.ofertas_desde(1 + config.HORAS_ENTRE_MESMO_TIPO // 24)
                     if config.HORAS_ENTRE_MESMO_TIPO else []):
        tipo = desempenho.tipo_produto(anterior.get("titulo"))
        if tipo and float(anterior.get("postada_em") or 0) >= desde_tipo:
            tipos_recentes.setdefault(tipo, set()).add(str(anterior.get("oferta_id")))
    for oferta in candidatos:
        chave_historico = (str(oferta.get("fonte") or ""),
                           str(oferta.get("oferta_id") or ""))
        oferta["_multiplicador_desempenho"] = multiplicadores.get(
            chave_historico, 1.0
        )
        oferta["_semelhante_recente"] = any(
            desempenho.produtos_semelhantes(
                oferta, recente.get("titulo"), config.SIMILARIDADE_MAXIMA
            ) for recente in recentes[:1]
        )
        categorias_recentes = [r.get("categoria") for r in recentes]
        oferta["_diversidade"] = (
            0 if oferta["_semelhante_recente"] else
            1 if oferta.get("categoria") in categorias_recentes else 2
        )
        loja = _vendedor(oferta)
        if (config.MAX_POSTS_POR_LOJA_DIA and loja
                and lojas_hoje.get(loja, 0) >= config.MAX_POSTS_POR_LOJA_DIA):
            bloqueadas_loja += 1
            continue
        # Completar redes de uma oferta que já saiu não conta como repetir o tipo.
        if (oferta.get("_motivo") != "canal_pendente"
                and tipos_recentes.get(desempenho.tipo_produto(oferta), set())
                - {str(oferta.get("oferta_id"))}):
            bloqueadas_tipo += 1
            continue
        bloqueada = False
        for anterior in historico:
            if str(anterior.get("oferta_id")) == str(oferta.get("oferta_id")):
                continue
            if not desempenho.produtos_semelhantes(
                oferta, anterior.get("titulo"), config.SIMILARIDADE_MAXIMA
            ):
                continue
            preco_anterior = float(anterior.get("preco") or 0)
            preco_atual = float(oferta.get("price") or 0)
            queda_suficiente = (
                preco_anterior > 0 and preco_atual > 0
                and preco_atual <= preco_anterior *
                (1 - config.QUEDA_PRECO_REPOST_PERCENT / 100)
            )
            if not queda_suficiente:
                bloqueada = True
                break
        if not bloqueada:
            elegiveis.append(oferta)
        else:
            bloqueadas_semelhanca += 1
    print(
        "   Diagnostico de variedade: "
        f"entrada={len(candidatos)}, aptas={len(elegiveis)}, "
        f"limite_loja={bloqueadas_loja}, semelhantes={bloqueadas_semelhanca}, "
        f"mesmo_tipo={bloqueadas_tipo}."
    )
    if bloqueadas_tipo:
        observabilidade.evento("ofertas_rejeitadas", motivo="mesmo_tipo",
                                quantidade=bloqueadas_tipo)
    if bloqueadas_loja:
        observabilidade.evento("ofertas_rejeitadas", motivo="limite_loja",
                                quantidade=bloqueadas_loja)
    if bloqueadas_semelhanca:
        observabilidade.evento("ofertas_rejeitadas", motivo="semelhante",
                                quantidade=bloqueadas_semelhanca)
    candidatos = elegiveis
    prioridade = {"canal_pendente": 4, "queda_preco": 3,
                  "mais_clicada": 3, "inedita": 2, "repescagem": 1, "repescagem_boa": 0}

    def chave(oferta):
        motivo = oferta.get("_motivo")
        if motivo == "repescagem":
            # Repescagem só concorre com repescagem (prioridade própria): as
            # mais clicadas primeiro e, no empate, a postada há mais tempo.
            return (prioridade[motivo], int(oferta.get("_cliques_periodo") or 0),
                    -store.quando_postada(oferta["oferta_id"]))
        comercial = pontuacao(oferta)
        desconto = float(oferta.get("priceDiscountRate") or 0)
        cupom = bool(str(oferta.get("cupom") or "").strip())
        curada = oferta.get("fonte") in {"Amazon", "Mercado Livre"}
        # Ofertas prestes a acabar vêm primeiro, em qualquer loja: quanto mais
        # perto do fim, mais acima (até 6 h, até 24 h, até 48 h).
        restante = segundos_restantes(oferta)
        urgencia = (faixa_urgencia(restante), -(restante or 0)) if restante else (0, 0)
        # Mais vendidos do Mercado Livre (API) vencem itens da lista manual
        # quando a vaga for do Mercado Livre; entre eles, o melhor colocado.
        mais_vendido = oferta.get("_ml_mais_vendido")
        api_ml = (1, -int(mais_vendido or 99)) if mais_vendido else (0, 0)
        # Preço que caiu de verdade na frente e preço de sempre só quando não há
        # outra opção na loja: o desconto anunciado, sozinho, não prova nada.
        return (prioridade.get(motivo, 0), urgencia,
                telegram_poster.faixa_preco(oferta), api_ml,
                faixa_popular(oferta) if curada else 0,
                desconto if curada else 0, cupom, comercial,
                oferta.get("_diversidade", 2), desconto)

    return sorted(candidatos, key=chave, reverse=True)


def _oferta_diversa_da_rodada(oferta, selecionadas):
    """Evita repetir o mesmo tipo de produto na mesma rodada quando há opção."""
    categoria = str(oferta.get("categoria") or "outros")
    tipo = desempenho.tipo_produto(oferta) if config.HORAS_ENTRE_MESMO_TIPO else ""
    for selecionada in selecionadas:
        if tipo and tipo == desempenho.tipo_produto(selecionada):
            return False
        if desempenho.produtos_semelhantes(
            oferta, selecionada.get("productName"), config.SIMILARIDADE_MAXIMA
        ):
            return False
        # Categoria conhecida é uma proteção extra para títulos de kit muito
        # genéricos, que podem não compartilhar palavras suficientes.
        if categoria != "outros" and categoria == selecionada.get("categoria"):
            return False
    return True


def _priorizar_campeao_no_pico(fila, agora=None):
    """Reserva somente a primeira vaga do pico para o melhor campeão Shopee."""
    fila = list(fila)
    agora = agora or datetime.now(FUSO_BRASILIA)
    if (not config.PICO_PRIORIZA_MAIS_VENDIDOS
            or agora.hour not in config.HORAS_PICO):
        return fila
    campeoes = [(i, oferta) for i, oferta in enumerate(fila)
                if oferta.get("fonte") == "Shopee"
                and oferta.get("_shopee_campeao")
                and telegram_poster.faixa_preco(oferta) > 0]
    if not campeoes:
        return fila

    def chave(par):
        _, oferta = par
        # Deltas observados vencem o total acumulado. Enquanto não há histórico,
        # o total é um fallback seguro e a pontuação comercial desempata.
        semanal = oferta.get("_vendas_janela")
        diario = oferta.get("_vendas_24h")
        tem_historico = semanal is not None or diario is not None
        return (
            int(tem_historico), int(semanal or 0), int(diario or 0),
            int(oferta.get("sales") or 0), pontuacao(oferta),
        )

    indice, campeao = max(campeoes, key=chave)
    if indice:
        fila.pop(indice)
        fila.insert(0, campeao)
    print("🏆 Pico: primeira vaga reservada para campeão de vendas da Shopee "
          f"(24h={campeao.get('_vendas_24h')}, "
          f"{config.PICO_JANELA_VENDAS_DIAS}d={campeao.get('_vendas_janela')}).")
    return fila


def _so_completa_canais_secundarios(oferta):
    """Indica uma oferta já entregue nos canais principais e pendente só nos demais."""
    if oferta.get("_motivo") != "canal_pendente":
        return False
    ativos = canais_ativos()
    principais = [canal.NOME for canal in CANAIS_PRINCIPAIS if canal in ativos]
    if not principais:
        return False
    curada = (bool(oferta.get("curadoriaManual"))
              and oferta.get("fonte") in {"Amazon", "Mercado Livre"})
    preco = None if curada else float(oferta.get("price") or 0)
    if str(oferta["oferta_id"]) in bluesky_fila.ids_retidos():
        principais = [nome for nome in principais if nome != bluesky_fila.CANAL]
    if str(oferta["oferta_id"]) in telegram_ritmo.ids_fora():
        principais = [nome for nome in principais if nome != telegram_ritmo.CANAL]
    return not store.ha_canal_pendente(oferta["oferta_id"], principais, preco)


def _marcar_postada(fonte, oferta):
    store.marcar_postada(
        oferta["oferta_id"], oferta.get("price"), oferta.get("priceDiscountRate"), fonte.NOME,
        titulo=oferta.get("productName"), categoria=oferta.get("categoria"),
        experimento=oferta.get("experimento"), variante=oferta.get("variante"),
        loja=oferta.get("shopName"), imagem=oferta.get("imageUrl"),
        origem=oferta.get("origem")
    )


def situacao_dos_canais(oid) -> dict:
    """{canal: o que acontece se o produto for publicado agora}, para a prévia do painel."""
    ativos, situacao = canais_ativos(), {}
    for canal in CANAIS:
        if not canal.esta_configurada():
            continue
        situacao[canal.NOME] = (
            "Só recebe o Top 5" if canal is facebook and config.FACEBOOK_SO_TOP5
            else "No limite de posts agora: não sai" if canal not in ativos
            else "Já saiu hoje" if not store.canal_pendente(oid, canal.NOME, repetir_apos_dias=0)
            else "Vai sair")
    if site_publisher.esta_configurado():
        situacao["Site"] = ("Vai sair" if store.canal_pendente(oid, "Site", repetir_apos_dias=0)
                            else "Já saiu hoje")
    return situacao


def publicar_pedido_do_painel(fonte, oferta) -> dict:
    """Publica o produto que o dono escolheu no painel; devolve {canal: situação}."""
    oferta.update(_manual=True, _motivo="manual", _buffer=True)
    if publicar(fonte, oferta):
        _marcar_postada(fonte, oferta)
    return oferta.get("_resultados") or {}


def _publicar_fila(fila, limite):
    """Publica a fila global, alternando a plataforma após uma sequência longa."""
    postadas = 0
    complementos = 0
    esperas = 0
    pendentes = list(fila)
    selecionadas = []
    trocas, preferida = 0, None
    lojas_hoje = store.posts_por_loja_hoje()
    fontes_hoje = store.posts_por_fonte_desde(
        time.time() - config.JANELA_EQUILIBRIO_DIAS * 86400)
    ultima_fonte, fontes_consecutivas = store.sequencia_fonte_recente(
        config.MAX_POSTS_CONSECUTIVOS_FONTE
    )
    categorias_recentes = [
        str(item.get("categoria") or "outros")
        for item in store.ofertas_recentes(config.DIVERSIDADE_JANELA_POSTS)
    ]
    fontes_fila = sorted({str(o.get("fonte")) for o in pendentes})
    if fontes_fila:
        soma_metas = sum(config.percentual_loja(f) for f in fontes_fila) or 1
        total_7d = sum(fontes_hoje.get(f, 0) for f in fontes_fila)
        print(f"   Equilíbrio {config.JANELA_EQUILIBRIO_DIAS} dias: " + " · ".join(
            f"{f} {fontes_hoje.get(f, 0)} posts "
            f"({100 * fontes_hoje.get(f, 0) / (total_7d or 1):.0f}% vs meta "
            f"{100 * config.percentual_loja(f) / soma_metas:.0f}%)"
            for f in fontes_fila) + f"; sequência: {ultima_fonte} x{fontes_consecutivas}.")
    while pendentes and postadas < limite:
        elegiveis = [
            (i, oferta) for i, oferta in enumerate(pendentes)
             if _oferta_diversa_da_rodada(oferta, selecionadas)
             and (not config.MAX_POSTS_POR_LOJA_DIA
                  or not _vendedor(oferta)
                  or lojas_hoje.get(_vendedor(oferta), 0)
                  < config.MAX_POSTS_POR_LOJA_DIA)
        ]
        if not elegiveis:
            break
        max_categoria = config.MAX_POSTS_CATEGORIA_NA_JANELA
        if max_categoria:
            contagens = {
                categoria: categorias_recentes.count(categoria)
                for categoria in set(categorias_recentes)
            }
            alternativas = [
                par for par in elegiveis
                if str(par[1].get("categoria") or "outros") == "outros"
                or contagens.get(str(par[1].get("categoria") or "outros"), 0)
                < max_categoria
            ]
            if alternativas:
                elegiveis = alternativas
        limite_fonte = config.MAX_POSTS_CONSECUTIVOS_FONTE
        if limite_fonte and fontes_consecutivas >= limite_fonte:
            alternativas = [par for par in elegiveis
                            if par[1].get("fonte") != ultima_fonte]
            if alternativas:
                elegiveis = alternativas
        fontes_disponiveis = {o.get("fonte") for _, o in elegiveis}
        pesos = {fonte: config.percentual_loja(fonte)
                 for fonte in fontes_disponiveis}
        soma_pesos = sum(pesos.values())
        # Oferta que acaba em até 6 h fura a divisão entre lojas: depois não
        # haveria outra chance de publicá-la.
        urgentes = [(i, o) for i, o in elegiveis
                    if (segundos_restantes(o) or URGENTE_SEGUNDOS + 1) <= URGENTE_SEGUNDOS]
        # Selo "Oferta Black Friday" também fura a divisão, até a loja ocupar
        # BLACK_FRIDAY_MAX_PERCENTUAL da janela, para o canal não virar uma loja só.
        total_janela = sum(fontes_hoje.get(f, 0) for f in fontes_disponiveis)
        black_friday = [
            (i, o) for i, o in elegiveis if o.get("blackFriday")
            and 100 * (fontes_hoje.get(o.get("fonte"), 0) + 1) / (total_janela + 1)
            <= config.BLACK_FRIDAY_MAX_PERCENTUAL
        ]
        trocada = next((i for i, o in elegiveis if preferida and o.get("oferta_id") == preferida), None)
        if trocada is not None:   # a mesma oferta, na loja mais barata
            indice = trocada
        elif urgentes:
            indice, _ = min(urgentes, key=lambda par: segundos_restantes(par[1]))
        elif black_friday:
            indice = black_friday[0][0]
        elif soma_pesos:
            def deficit(par):
                _, oferta = par
                fonte = oferta.get("fonte")
                meta = pesos[fonte] / soma_pesos
                return ((total_janela + 1) * meta - fontes_hoje.get(fonte, 0),
                        -par[0])
            indice, _ = max(elegiveis, key=deficit)
        else:
            indice = elegiveis[0][0]
        oferta = pendentes.pop(indice)
        fonte = oferta["_fonte_obj"]
        oid = oferta["oferta_id"]

        # Completar Facebook/X/Stories de uma oferta anterior não deve tirar
        # a vez de uma oferta nova no Telegram e no Bluesky.
        complemento = _so_completa_canais_secundarios(oferta)
        if not complemento and conferencia.deve_esperar(oferta, esperas):
            esperas += 1
            continue
        if complemento:
            if complementos >= MAX_COMPLEMENTOS_POR_RODADA:
                continue
            complementos += 1
        elif trocas < outras_lojas.MAX_TROCAS and oid != preferida:
            barata = outras_lojas.conferir(oferta)
            if barata:
                trocas += 1
                preferida = str(barata.get("id") or "")
                na_fila = outras_lojas.levar_fato(oferta, preferida, pendentes)
                print(f"   🏷️  Mais barato em outra loja ({barata.get('loja')}): esta não sai"
                      + (", vai a de lá." if na_fila else "."))
                continue
        if publicar(fonte, oferta) == 0:
            continue
        if complemento:
            print(f"   ↪️  Canais pendentes completados ({fonte.NOME}); "
                  "a vaga da rodada segue livre para uma oferta nova.")
            continue
        _marcar_postada(fonte, oferta)
        oferta["_saiu"] = True
        postadas += 1
        if oferta.get("_motivo") == "repescagem_boa":
            hoje = datetime.now(FUSO_BRASILIA).date().isoformat()
            store._definir_estado(f"repescagem_boa:{hoje}",
                                  int(store._estado(f"repescagem_boa:{hoje}") or 0) + 1)
        if oferta.get("_motivo") == "mais_clicada":
            hoje = datetime.now(FUSO_BRASILIA).date().isoformat()
            store._definir_estado(f"repost_clicada:{oid}", hoje)
            store._definir_estado(f"repost_clicadas:{hoje}",
                                  int(store._estado(f"repost_clicadas:{hoje}") or 0) + 1)
            print(f"   🔁 Repostada por ter sido bem clicada ({oferta.get('_cliques')} cliques).")
        store.registrar_nota_publicada(pontuacao(oferta), fonte=fonte.NOME)
        fontes_hoje[fonte.NOME] = fontes_hoje.get(fonte.NOME, 0) + 1
        if fonte.NOME == ultima_fonte:
            fontes_consecutivas += 1
        else:
            ultima_fonte, fontes_consecutivas = fonte.NOME, 1
        selecionadas.append(oferta)
        categorias_recentes.append(str(oferta.get("categoria") or "outros"))
        categorias_recentes = categorias_recentes[-config.DIVERSIDADE_JANELA_POSTS:]
        loja = _vendedor(oferta)
        if loja:
            lojas_hoje[loja] = lojas_hoje.get(loja, 0) + 1
        nome = (oferta.get("productName") or "")[:50]
        motivo = oferta.get("_motivo") or "inedita"
        cliques = (f", {oferta['_cliques_periodo']} cliques em {config.REPESCAGEM_DIAS_CLIQUES} dias"
                   if motivo == "repescagem" else "")
        print(f"   ✅ Postado ({fonte.NOME}): {nome}... [motivo: {motivo}{cliques}]")

        if postadas < limite:
            time.sleep(config.DELAY_BETWEEN_POSTS_SECONDS)
    if esperas:
        print(f"   🔎 {esperas} oferta(s) da Amazon com preço antigo aguardam a conferência ao vivo.")
    return postadas


def conferir_posts_do_x() -> int:
    """Confere em grupo os posts do X; nunca atrapalha a rodada."""
    try:
        falhas = buffer_x.conferir_entregas()
    except Exception as erro:
        print(f"   ⚠️  Conferência do X adiada: {seguranca.redigir_segredos(erro)}")
        return 0
    for oferta_id, canal in falhas:
        observabilidade.evento("publicacao_falha", oferta_id=oferta_id, canal=canal,
                               motivo="erro_na_entrega")
    return len(falhas)


def rodar_uma_vez() -> int:
    """Busca lojas em paralelo e compara todas as ofertas antes de publicar."""
    observabilidade.evento("execucao_iniciada")
    sincronizar_shopee_vip_site()
    for chave in ASSINATURAS:
        if chave != "shopee_vip":
            sincronizar_assinatura_site(chave)
    limite = config.limite_posts_por_rodada()
    turno, inicio_turno, fim_turno = turnos.janela()
    restantes_turno = turnos.COTAS["Ofertas"][turno] - store.posts_entre(inicio_turno, fim_turno)
    if restantes_turno <= 0:
        print(f"🛑 Cota do turno {turno} atingida. Outras redes continuam até o limite diário.")
        # As campanhas de assinatura têm hora marcada e não gastam a cota.
        conferencia.pedir([], _oferta_diversa_da_rodada, antes=_paginas_da_thread())
        alertas_cupom = publicar_cupons_sem_ofertas()
        vip = publicar_assinaturas_se_preciso(alertas_cupom=alertas_cupom)
        observabilidade.evento("execucao_concluida", motivo="limite_turno", quantidade=alertas_cupom + vip)
        return alertas_cupom + vip
    limite = min(limite, restantes_turno)
    if config.MAX_POSTS_POR_DIA:
        restantes = config.MAX_POSTS_POR_DIA - store.posts_hoje()
        if restantes <= 0:
            print(f"🛑 Limite diário de {config.MAX_POSTS_POR_DIA} ofertas atingido.")
            conferencia.pedir([], _oferta_diversa_da_rodada, antes=_paginas_da_thread())
            alertas_cupom = publicar_cupons_sem_ofertas()
            vip = publicar_assinaturas_se_preciso(alertas_cupom=alertas_cupom)
            observabilidade.evento("execucao_concluida", motivo="limite_diario",
                                    quantidade=alertas_cupom + vip)
            return alertas_cupom + vip
        limite = min(limite, restantes)
    lojas = fontes_ativas()
    sincronizar_links_lojas_site(lojas)
    atualizar_catalogo_site(lojas)
    atualizar_historico_diario(lojas)
    candidatos = []
    if lojas:
        with ThreadPoolExecutor(max_workers=len(lojas)) as executor:
            futuros = {executor.submit(buscar_candidatos, fonte): fonte for fonte in lojas}
            for futuro in as_completed(futuros):
                try:
                    candidatos.extend(futuro.result())
                except Exception as erro:
                    fonte = futuros[futuro]
                    print(f"   ❌ Falha inesperada em {fonte.NOME}: "
                          f"{seguranca.redigir_segredos(erro)}")
    avisar_lojas_sem_ofertas(lojas, candidatos)
    # Radar primeiro: cupom em tempo real tem prioridade na vaga das redes.
    cupons = cupons_do_radar() + cupons_oficiais(candidatos) + cupons_das_plataformas(lojas)
    diagnosticar_cupons_aliexpress()
    diagnosticar_amazon_api()
    alertas_cupom = publicar_cupons(_deduplicar_cupons(cupons))
    try:
        encerrar_cupons(_deduplicar_cupons(cupons))
    except Exception as erro:
        print(f"   ⚠️  Verificação de cupons encerrados falhou: {seguranca.redigir_segredos(erro)}")
    fila = _priorizar_campeao_no_pico(_ordenar_candidatos(candidatos))
    total = _publicar_fila(fila, limite)
    conferencia.pedir(fila, _oferta_diversa_da_rodada, _paginas_dos_posts(), _paginas_da_thread())
    vip = publicar_assinaturas_se_preciso(alertas_cupom=alertas_cupom)
    # Depois das ofertas: o guia do dia nunca atrasa a publicação nas redes.
    guias.gerar_guia_do_dia()
    print(f"🏁 Rodada concluida. {total} oferta(s), {alertas_cupom} alerta(s) de "
          f"cupom e {vip} divulgação(ões) de assinatura.")
    observabilidade.evento("execucao_concluida",
                            quantidade=total + alertas_cupom + vip)
    return total + alertas_cupom + vip


def avisar_lojas_sem_ofertas(lojas, candidatos):
    """Um aviso por loja que ficou horas sem nenhuma oferta apta."""
    for fonte in lojas:
        aptas = sum(1 for o in candidatos if o.get("fonte") == fonte.NOME)
        try:
            monitor.avisar_loja_sem_ofertas(fonte.NOME, aptas,
                                            MOTIVO_SEM_OFERTAS.get(fonte.NOME, ""))
        except Exception as erro:
            print(f"   ⚠️  Aviso de loja sem ofertas indisponível: "
                  f"{seguranca.redigir_segredos(erro)}")


def checar() -> bool:
    faltando = config.validar()
    if faltando:
        print("❌ Faltam configuracoes no .env: " + ", ".join(faltando))
        print("   Copie o arquivo .env.example para .env e preencha.")
        return False
    print("✅ Configuracoes basicas preenchidas.")
    print(f"   Canal: {config.TELEGRAM_CHANNEL}")
    lojas = ", ".join(f.NOME for f in fontes_ativas()) or "(nenhuma)"
    print(f"   Lojas ativas: {lojas}")
    canais = ", ".join(c.NOME for c in canais_ativos()) or "(nenhum)"
    print(f"   Canais ativos: {canais}")
    if config.FACEBOOK_ATIVO and not facebook.esta_configurada():
        print("   ⚠️  Facebook solicitado, mas o ID ou token da pagina ainda nao foi configurado.")
    if config.INSTAGRAM_STORIES_ATIVO and not instagram_stories.esta_configurada():
        print("   ⚠️  Instagram solicitado, mas a Pagina, o token ou o site de imagens ainda nao foi configurado.")
    print(f"   Filtros: desconto>={config.MIN_DISCOUNT}%  nota>={config.MIN_RATING}"
          f"  vendas>={config.MIN_SALES}")
    print(f"   Ritmo: ate {config.MAX_POSTS_PER_RUN} post(s) por rodada, "
          f"somando todas as lojas")
    return True


def enviar_relatorio_seguro(forcar=False) -> bool:
    """Envia o resumo sem permitir que uma falha interrompa as ofertas."""
    if not forcar and not config.RELATORIO_AUTOMATICO_NA_EXECUCAO:
        return False
    try:
        if forcar:
            return relatorio.enviar_se_devido(forcar=True)
        return relatorio.enviar_se_devido()
    except Exception as e:
        print(f"⚠️ Relatorio diario falhou: {seguranca.redigir_segredos(e)}")
        return False


def atualizar_painel_seguro() -> None:
    """Fim da rodada: relatório de ontem (uma vez por dia), threads e saúde do bot no painel."""
    try:
        relatorio.atualizar_painel_se_devido()
    except Exception as e:
        print(f"⚠️ Relatório do painel falhou: {seguranca.redigir_segredos(e)}")
    try:
        thread_semanal.sincronizar()
    except Exception as e:
        print(f"⚠️ Threads do painel falharam: {seguranca.redigir_segredos(e)}")
    try:
        saude.publicar([f.NOME for f in fontes_ativas()],
                       [c.NOME for c in CANAIS if c.esta_configurada()] + [site_publisher.NOME])
    except Exception as e:
        print(f"⚠️ Saúde do painel falhou: {seguranca.redigir_segredos(e)}")


def teste_telegram() -> None:
    """Posta UMA oferta de exemplo nos canais, so pra ver como fica."""
    exemplo = {
        "fonte": "AliExpress",
        "productName": "PRODUTO DE EXEMPLO - Fone Bluetooth (isto e so um teste)",
        "price": 79.90,
        "priceDiscountRate": 60,
        "ratingStar": 4.8,
        "sales": 1234,
        "shopName": "Loja de Exemplo",
        "imageUrl": "https://picsum.photos/600/600",
    }
    print("📮 Enviando uma oferta de EXEMPLO para os canais...")
    for canal in canais_ativos():
        canal.postar(exemplo, "https://example.com")
    print("✅ Enviado! Confira os canais. Pode apagar a mensagem de teste depois.")


def publicar_teste_facebook_real() -> int:
    """Publica uma oferta real somente no Facebook, para diagnóstico manual."""
    if not facebook.esta_configurada():
        raise RuntimeError("Facebook via Buffer não está configurado")

    candidatos = []
    for fonte in fontes_ativas():
        candidatos.extend(buscar_candidatos(fonte))
    for oferta in _ordenar_candidatos(candidatos):
        oid = str(oferta.get("oferta_id") or "")
        preco = float(oferta.get("price") or 0)
        if not oid or not store.canal_pendente(oid, facebook.NOME, preco):
            continue
        fonte = next(
            (item for item in FONTES if item.NOME == oferta.get("fonte")), None
        )
        if fonte is None:
            continue
        oferta = _revalidar_antes_de_publicar(fonte, oferta)
        if oferta is None:
            continue
        oid = str(oferta.get("oferta_id") or "")
        preco = float(oferta.get("price") or 0)
        link = fonte.gerar_link(
            oferta.get("productUrl"), facebook.TRACKING_ID, etiquetas(oferta)
        )
        if fonte.NOME != "Mercado Livre" and shortlinks.esta_configurado():
            try:
                link = shortlinks.criar(link, oid, facebook.NOME, fonte.NOME)
            except Exception as erro_link:
                print("   ⚠️  Link próprio indisponível; usando afiliado oficial: "
                      f"{seguranca.redigir_segredos(erro_link)}")
        facebook.postar(oferta, link)
        store.registrar_entrega(oid, facebook.NOME, True, preco, fonte.NOME)
        observabilidade.evento(
            "publicacao_sucesso", oferta_id=oid,
            canal=facebook.NOME, fonte=fonte.NOME,
        )
        print("✅ Oferta real publicada somente no Facebook via Buffer.")
        return 1
    print("⚠️ Nenhuma oferta inédita disponível para o teste do Facebook.")
    return 0


def main():
    args = sys.argv[1:]

    if "--check" in args:
        checar()
        return

    if "--teste-telegram" in args:
        teste_telegram()
        return

    if "--teste-facebook-real" in args:
        try:
            publicado = publicar_teste_facebook_real()
        except Exception as erro:
            print("❌ Teste do Facebook falhou: "
                  f"{seguranca.redigir_segredos(erro)}")
            sys.exit(1)
        if publicado:
            return
        sys.exit(2)

    if "--relatorio" in args:
        if enviar_relatorio_seguro(forcar=True):
            print("✅ Relatorio privado enviado.")
            return
        print("❌ Relatorio nao enviado. Confira TELEGRAM_BOT_TOKEN e "
              "TELEGRAM_ADMIN_ID.")
        sys.exit(1)

    if "--campanha" in args:
        indice = args.index("--campanha")
        if indice + 1 >= len(args):
            print("❌ Informe o nome da campanha.")
            sys.exit(2)
        campanha = args[indice + 1]
        if executar_campanha(campanha):
            print(f"✅ Campanha {campanha} publicada.")
            return
        print(f"❌ Campanha {campanha} não publicada. Confira se está ativa e configurada.")
        sys.exit(1)

    if not checar():
        sys.exit(1)

    # O diário é independente do snapshot completo. Se o Actions falhou depois
    # de publicar, ele recompõe as entregas antes de qualquer nova tentativa.
    try:
        restauradas = idempotencia.sincronizar()
        if restauradas:
            print(f"🛡️ Diário remoto restaurou {restauradas} entrega(s).")
    except Exception as erro:
        print("❌ Não foi possível validar o diário anti-duplicação: "
              f"{seguranca.redigir_segredos(erro)}")
        sys.exit(1)

    if "--once" in args:
        if not dentro_do_horario():
            print(f"🌙 Fora do horario ({config.HORA_INICIO}h as {config.HORA_FIM}h59). Nada a fazer.")
            return
        conferir_posts_do_x()
        proximo = store.proximo_post()
        agora_ts = int(time.time())
        agenda_interna = any((config.MIN_MINUTOS_ENTRE_POSTS,
                              config.MAX_MINUTOS_ENTRE_POSTS,
                              config.MIN_MINUTOS_FORA_PICO,
                              config.MAX_MINUTOS_FORA_PICO))
        if agenda_interna and proximo and agora_ts < proximo:
            # O relatorio diario nao depende de haver uma oferta liberada agora.
            enviar_relatorio_seguro()
            enviar_resumo_cupons_se_preciso()
            enviar_resumo_cupons_redes()
            enviar_convite_cupons_se_preciso()
            enviar_top_whatsapp_se_preciso()
            radar_cupons_seguro()
            atualizar_painel_seguro()
            print(f"⏳ Proxima postagem prevista para {datetime.fromtimestamp(proximo).strftime('%H:%M')}.")
            return
        try:
            bom_dia_publicado = enviar_bom_dia_se_preciso()
        except Exception as e:
            print(f"⚠️ Bom dia falhou: {seguranca.redigir_segredos(e)}")
            bom_dia_publicado = False
        if bom_dia_publicado:
            print("⏳ Aguardando 5 minutos antes da primeira oferta...")
            time.sleep(300)
        total = rodar_uma_vez()
        liberar_fila_bluesky_seguro()
        agendar_proxima(tentativa_curta=total == 0)
        conferir_posts_do_telegram()
        # O resumo administrativo pode consultar varias paginas do AliExpress.
        # Ele roda por ultimo para nunca atrasar a publicacao nem o agendamento.
        enviar_relatorio_seguro()
        enviar_resumo_cupons_se_preciso()
        enviar_resumo_cupons_redes()
        enviar_convite_cupons_se_preciso()
        enviar_top_whatsapp_se_preciso()
        radar_cupons_seguro()
        atualizar_painel_seguro()
        return

    print(f"🤖 Bot no ar! Procurando ofertas a cada "
          f"{config.POLL_MIN_MINUTES}-{config.POLL_MAX_MINUTES} minutos. (Ctrl+C para parar)")
    while True:
        agora = datetime.now()
        if not dentro_do_horario():
            # fora do horario: dorme ate o proximo inicio de janela
            alvo = agora.replace(hour=config.HORA_INICIO, minute=0, second=0, microsecond=0)
            if alvo <= agora:
                alvo += timedelta(days=1)
            segundos = max(60, int((alvo - agora).total_seconds()))
            print(f"🌙 Fora do horario. Dormindo ate {alvo.strftime('%H:%M')}.")
            time.sleep(segundos)
            continue

        if rodar_uma_vez() > 0:
            espera = random.randint(config.POLL_MIN_MINUTES, config.POLL_MAX_MINUTES)
            print(f"😴 Postou. Proxima rodada em {espera} minutos.")
        else:
            # ponytail: nada postado -> tenta de novo logo (pausa curta evita
            # martelar a API se a busca vier vazia varias vezes seguidas)
            espera = config.RETRY_MINUTES
            print(f"🔁 Nada encontrado. Tentando de novo em {espera} min.")
        time.sleep(espera * 60)


if __name__ == "__main__":
    main()
