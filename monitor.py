"""Monitor externo do workflow e emissor mínimo de alertas privados."""
import argparse
import os
import time
from datetime import datetime, timezone

import requests

import config
import desempenho
import seguranca
import store


def _repositorio_valido(repositorio):
    return (repositorio.count("/") == 1 and all(
        parte and parte.replace("-", "").replace("_", "").replace(".", "").isalnum()
        for parte in repositorio.split("/")
    ))


def enviar_alerta(mensagem, sessao=requests):
    return _enviar_privado(f"🚨 Alerta do bot\n{mensagem}", sessao)


def _enviar_privado(mensagem, sessao=requests):
    if not config.TELEGRAM_ADMIN_ID or not config.TELEGRAM_BOT_TOKEN:
        return False
    url = f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/sendMessage"
    resposta = sessao.post(url, json={"chat_id": config.TELEGRAM_ADMIN_ID,
        "text": mensagem}, timeout=30)
    corpo = resposta.json()
    if not corpo.get("ok"):
        raise RuntimeError(seguranca.redigir_segredos(
            f"Telegram recusou o alerta: {corpo}"
        ))
    return True


def enviar_mensagem_privada(mensagem, sessao=requests):
    """Envia uma atualização administrativa sem o prefixo de alerta."""
    return _enviar_privado(str(mensagem), sessao)


def enviar_foto_privada(url_imagem, legenda, sessao=requests):
    """Foto com legenda em texto puro, para copiar e colar em outro app."""
    if not config.TELEGRAM_ADMIN_ID or not config.TELEGRAM_BOT_TOKEN:
        return False
    url_imagem = seguranca.validar_url_https_publica(url_imagem, "Imagem do produto")
    url = f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/sendPhoto"
    resposta = sessao.post(url, json={"chat_id": config.TELEGRAM_ADMIN_ID,
        "photo": url_imagem, "caption": str(legenda)[:1024]}, timeout=30)
    corpo = resposta.json()
    if not corpo.get("ok"):
        raise RuntimeError(seguranca.redigir_segredos(
            f"Telegram recusou a foto: {corpo}"
        ))
    return True


def avisar_falha_total_publicacao(loja, titulo, resultados, sessao=requests):
    """Avisa apenas quando nenhum dos destinos conseguiu publicar a oferta."""
    resultados = dict(resultados or {})
    falhas = {canal: resultado for canal, resultado in resultados.items()
              if str(resultado).startswith("❌")}
    houve_sucesso = any(str(resultado).startswith("✅")
                        for resultado in resultados.values())
    if not falhas or houve_sucesso:
        return False
    titulo = " ".join(str(titulo or "Oferta").split())[:100]
    linhas = [f"🚨 Publicação falhou em todos os destinos — {loja}", titulo, ""]
    linhas.extend(f"{canal}: {resultado}" for canal, resultado in resultados.items())
    return _enviar_privado("\n".join(linhas), sessao)


_CHAVE_COPIA_ML = "aviso_copia_mercadolivre"
AVISO_COPIA_ML_INTERVALO = 6 * 3600
AVISO_COPIA_ML_HORAS = 24


def avisar_copia_mercadolivre(idade_horas, agora=None, sessao=requests):
    """Extensão do Mercado Livre parada (cópia velha ou ausente): avisa no
    máximo a cada 6 h, nunca de madrugada, e rearma quando a cópia volta.

    idade_horas=None quer dizer cópia em dia: só rearma o aviso.
    """
    if not config.AVISOS_LEITURA_LOJAS:
        return False
    # Só avisa depois de 24 h sem envio: até lá o bot segue com a última cópia.
    if idade_horas is None or idade_horas < AVISO_COPIA_ML_HORAS:
        store._definir_estado(_CHAVE_COPIA_ML, "")
        return False
    agora = agora or datetime.now(timezone.utc)
    hora_brasilia = (agora.hour - 3) % 24
    if hora_brasilia >= 23 or hora_brasilia < 7:
        return False
    ultimo = float(store._estado(_CHAVE_COPIA_ML) or 0)
    if ultimo and agora.timestamp() - ultimo < AVISO_COPIA_ML_INTERVALO:
        return False
    quanto = f"há {int(idade_horas)} h" if idade_horas < 999 else "ainda"
    mensagem = (f"🛒 Mercado Livre: a extensão do Chrome não envia os mais vendidos {quanto}. "
                "Sem ela, o Mercado Livre fica fora do canal. Abra o ícone ML no Chrome e "
                "clique em Enviar agora.")
    if _enviar_privado(mensagem, sessao):
        store._definir_estado(_CHAVE_COPIA_ML, str(agora.timestamp()))
        return True
    return False


_CHAVE_BUSCA_AMAZON = "aviso_busca_amazon"
BUSCA_AMAZON_PARADA_HORAS = 24
# Passado esse tempo, a busca foi desligada no ícone: o aviso para sozinho.
BUSCA_AMAZON_DESLIGADA_HORAS = 72


def avisar_busca_amazon(idade_horas, agora=None, sessao=requests):
    """Busca automática da Amazon parada há 24 h: avisa no máximo a cada 6 h,
    nunca de madrugada; depois de 72 h sem leitura entende que foi desligada."""
    if not config.AVISOS_LEITURA_LOJAS:
        return False
    if idade_horas is None or idade_horas < BUSCA_AMAZON_PARADA_HORAS:
        store._definir_estado(_CHAVE_BUSCA_AMAZON, "")
        return False
    if idade_horas > BUSCA_AMAZON_DESLIGADA_HORAS:
        return False
    agora = agora or datetime.now(timezone.utc)
    hora_brasilia = (agora.hour - 3) % 24
    if hora_brasilia >= 23 or hora_brasilia < 7:
        return False
    ultimo = float(store._estado(_CHAVE_BUSCA_AMAZON) or 0)
    if ultimo and agora.timestamp() - ultimo < AVISO_COPIA_ML_INTERVALO:
        return False
    mensagem = (f"🤖 Amazon: a busca automática de ofertas da extensão não envia há {int(idade_horas)} h. "
                "Confira se o notebook e o Chrome estão abertos, ou clique em Buscar agora no ícone da extensão.")
    if _enviar_privado(mensagem, sessao):
        store._definir_estado(_CHAVE_BUSCA_AMAZON, str(agora.timestamp()))
        return True
    return False


def avisar_estoque_lista(loja, ineditas, sessao=requests):
    """Notifica uma vez quando a lista curada fica sem produtos inéditos."""
    if not config.AVISOS_LEITURA_LOJAS:
        return False
    # Chave nova: alertas antigos de "estoque baixo" não podem impedir o
    # primeiro aviso quando a lista realmente chegar a zero.
    chave = f"estoque_lista_vazio:{loja.lower().replace(' ', '_')}"
    if ineditas > 0:
        store._definir_estado(chave, "normal")
        return False
    if store._estado(chave) == "vazio":
        return False
    mensagem = (f"📦 Lista {loja}: não há ofertas inéditas e elegíveis. "
                "Adicione novos produtos à lista para manter a publicação.")
    if _enviar_privado(mensagem, sessao):
        store._definir_estado(chave, "vazio")
        return True
    return False


def avisar_falha_lista(loja, erro, sessao=requests,
                       impacto="Nenhuma oferta dessa loja será publicada nesta rodada."):
    """Avisa só após falhas seguidas; rearma após uma leitura bem-sucedida."""
    if not config.AVISOS_LEITURA_LOJAS:
        return False
    chave = f"falha_lista:{loja.lower().replace(' ', '_')}"
    estado = store._estado(chave)
    if estado == "alertada":
        return False
    try:
        falhas = int(estado or 0) + 1
    except ValueError:
        falhas = 1
    store._definir_estado(chave, falhas)
    limite = max(1, config.FALHAS_CONSECUTIVAS_ALERTA)
    if falhas < limite:
        return False
    detalhe = seguranca.redigir_segredos(erro)[:200]
    if _enviar_privado(f"⚠️ A lista {desempenho.com_artigo('d', loja)} falhou em {falhas} rodadas "
                      f"consecutivas. {impacto} {detalhe}", sessao):
        store._definir_estado(chave, "alertada")
        return True
    return False


# API de loja fora do ar (ex.: Shopee com "System Error" o dia todo em
# 08/12/2026): avisa depois de 2 h seguidas, avisa quando volta e, enquanto
# está fora, tenta só a cada 30 min.
API_FORA_ALERTA_S = 2 * 3600
API_FORA_INTERVALO_S = 30 * 60


def _chave_api(loja):
    return f"api_fora:{loja.lower().replace(' ', '_')}"


def _estado_api(loja):
    try:
        desde, tentativa, alertada = str(store._estado(_chave_api(loja)) or "").split(",")
        return float(desde), float(tentativa), alertada == "1"
    except ValueError:
        return None


def _hora_brasilia(momento):
    from zoneinfo import ZoneInfo
    return datetime.fromtimestamp(momento, ZoneInfo("America/Sao_Paulo")).strftime("%Hh%M")


def api_em_espera(loja, agora=None) -> bool:
    """Fora há mais de 30 min e tentou há menos de 30 min: pula esta rodada."""
    estado = _estado_api(loja)
    if not estado:
        return False
    agora = agora or time.time()
    desde, tentativa, _ = estado
    return agora - desde >= API_FORA_INTERVALO_S and agora - tentativa < API_FORA_INTERVALO_S


def registrar_api_fora(loja, erro, agora=None, sessao=requests) -> bool:
    agora = agora or time.time()
    desde, _, alertada = _estado_api(loja) or (agora, agora, False)
    store._definir_estado(_chave_api(loja), f"{desde:.0f},{agora:.0f},{int(alertada)}")
    if alertada or agora - desde < API_FORA_ALERTA_S or not config.AVISOS_LEITURA_LOJAS:
        return False
    horas = (agora - desde) / 3600
    detalhe = seguranca.redigir_segredos(erro)[:160]
    if _enviar_privado(f"⚠️ API {desempenho.com_artigo('d', loja)} fora do ar desde {_hora_brasilia(desde)} "
                      f"({horas:.0f} h). Sem ofertas {desempenho.com_artigo('d', loja)} até a API voltar; o bot "
                      f"tenta de novo a cada 30 min. Erro: {detalhe}", sessao):
        store._definir_estado(_chave_api(loja), f"{desde:.0f},{agora:.0f},1")
        return True
    return False


def registrar_api_ok(loja, agora=None, sessao=requests) -> bool:
    estado = _estado_api(loja)
    if not estado:
        return False
    agora = agora or time.time()
    store._definir_estado(_chave_api(loja), "")
    desde, _, alertada = estado
    if not alertada or not config.AVISOS_LEITURA_LOJAS:
        return False
    return _enviar_privado(f"✅ API {desempenho.com_artigo('d', loja)} voltou às {_hora_brasilia(agora)} "
                          f"(ficou fora {(agora - desde) / 3600:.1f} h).", sessao)


def registrar_resultado_canal(canal, sucesso, erro=""):
    """Alerta uma vez por sequência de falhas e rearma após a recuperação."""
    if sucesso:
        store.limpar_alerta_falha_canal(canal)
        return False

    falhas = store.falhas_consecutivas(canal)
    limite = max(1, config.FALHAS_CONSECUTIVAS_ALERTA)
    if falhas < limite or store.falha_canal_ja_alertada(canal):
        return False

    detalhe = seguranca.redigir_segredos(erro)[:350]
    mensagem = f"{canal}: {falhas} publicações consecutivas falharam."
    if detalhe:
        mensagem += f" Último erro: {detalhe}"
    if enviar_alerta(mensagem):
        store.marcar_falha_canal_alertada(canal)
        return True
    return False


def verificar_execucoes(agora=None, sessao=requests, limite_minutos=20):
    agora = agora or datetime.now(timezone.utc)
    repositorio = os.getenv("GITHUB_REPOSITORY", "")
    token = os.getenv("GH_TOKEN", "")
    if not repositorio or not token:
        raise RuntimeError("Monitor sem acesso ao GitHub")
    if not _repositorio_valido(repositorio):
        raise RuntimeError("GITHUB_REPOSITORY invalido")
    url = (f"https://api.github.com/repos/{repositorio}/actions/workflows/"
           "bot.yml/runs")
    resposta = sessao.get(url, headers={"Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json"}, params={"per_page": 5},
        timeout=30, allow_redirects=False)
    resposta.raise_for_status()
    execucoes = [run for run in (resposta.json().get("workflow_runs") or [])
                 if run.get("conclusion") != "skipped"]
    if not execucoes:
        return "Nenhuma execucao do workflow do bot foi encontrada."
    ultima = execucoes[0]
    criada = datetime.fromisoformat(str(ultima["created_at"]).replace("Z", "+00:00"))
    atraso = (agora - criada).total_seconds() / 60
    if atraso > limite_minutos:
        return f"Nenhuma execucao nova ha {int(atraso)} minutos."
    if ultima.get("status") == "completed" and ultima.get("conclusion") != "success":
        return f"A ultima execucao terminou como {ultima.get('conclusion')}."
    return ""


def mensagem_falha_workflow(run, publicacao_resultado="", estado_resultado=""):
    """Distingue falha de publicação de erro técnico posterior à postagem."""
    if publicacao_resultado == "success":
        if estado_resultado == "failure":
            return (f"A execucao {run} publicou a oferta, mas falhou ao salvar "
                    "o estado. Nao execute a rodada novamente para evitar duplicacao.")
        return (f"A execucao {run} publicou a oferta, mas encontrou uma falha "
                "tecnica ao finalizar. Nao execute a rodada novamente.")
    return f"A execucao {run} falhou durante a publicacao."


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workflow-failure", action="store_true")
    args = parser.parse_args()
    if args.workflow_failure:
        run = os.getenv("GITHUB_RUN_ID", "desconhecida")
        enviar_alerta(mensagem_falha_workflow(
            run,
            os.getenv("PUBLICACAO_RESULTADO", ""),
            os.getenv("ESTADO_RESULTADO", ""),
        ))
        return
    alerta = verificar_execucoes()
    if alerta:
        enviar_alerta(alerta)
        print(alerta)
    else:
        print("✅ Workflow do bot executando normalmente.")


if __name__ == "__main__":
    main()


def avisar_loja_sem_ofertas(loja, aptas, motivo="", agora=None, sessao=requests) -> bool:
    """O único aviso de loja: sem nenhuma oferta apta há LOJA_SEM_OFERTAS_HORAS.

    Conta a partir da última rodada em que a loja teve oferta apta; avisa uma
    vez por ocorrência, nunca das 23h às 7h, e se rearma em silêncio quando a
    loja volta a ter ofertas.
    """
    agora = agora or time.time()
    slug = loja.lower().replace(" ", "_")
    chave_ok, chave_aviso = f"loja_com_ofertas:{slug}", f"aviso_loja_sem_ofertas:{slug}"
    if aptas > 0:
        store._definir_estado(chave_ok, f"{agora:.0f}")
        store._definir_estado(chave_aviso, "")
        return False
    try:
        desde = float(store._estado(chave_ok) or 0)
    except ValueError:
        desde = 0
    if not desde:
        store._definir_estado(chave_ok, f"{agora:.0f}")
        return False
    if store._estado(chave_aviso) or agora - desde < config.LOJA_SEM_OFERTAS_HORAS * 3600:
        return False
    hora = int(_hora_brasilia(agora)[:2])
    if hora >= 23 or hora < 7:
        return False
    horas = (agora - desde) / 3600
    mensagem = f"🛒 {loja}: sem ofertas para postar desde {_hora_brasilia(desde)} ({horas:.0f} h)."
    if motivo:
        mensagem += f" Motivo provável: {seguranca.redigir_segredos(motivo)[:160]}"
    if _enviar_privado(mensagem, sessao):
        store._definir_estado(chave_aviso, "1")
        return True
    return False
