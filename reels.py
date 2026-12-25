"""Publica o vídeo da oferta como Reel no Instagram e na Página do Facebook.

Os dois usam o token da Página que já publica os Stories. O arquivo vai
direto para a Meta (upload "resumable"), sem precisar de hospedagem.
"""
import re
import time

import requests

import config
import instagram_stories
import desempenho
import seguranca
import telegram_poster as fmt

NOME_INSTAGRAM = "Instagram Reels"
NOME_FACEBOOK = "Facebook Reels"
TRACKING_ID = "reels"
_VERSAO = re.compile(r"v\d+\.\d+")
_ID = re.compile(r"\d+")
_RUPLOAD = "https://rupload.facebook.com"


def _versao():
    versao = str(config.FACEBOOK_GRAPH_API_VERSION or "")
    if not _VERSAO.fullmatch(versao):
        raise ValueError("Versão da Graph API inválida")
    return versao


def _id(valor, nome):
    valor = str(valor or "")
    if not _ID.fullmatch(valor):
        raise RuntimeError(f"{nome} inválido devolvido pela Meta")
    return valor


def _token():
    return config.FACEBOOK_PAGE_ACCESS_TOKEN


def _graph(metodo, recurso, dados=None, params=None, prefixo="Meta recusou o Reel"):
    url = f"https://graph.facebook.com/{_versao()}/{recurso}"
    resposta = requests.request(
        metodo, url, headers={"Authorization": f"Bearer {_token()}"},
        data=dados, params=params, timeout=60, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise instagram_stories._erro(resposta, prefixo)
    return instagram_stories._corpo(resposta)


def _enviar_arquivo(caminho, video: bytes, prefixo):
    resposta = requests.post(
        f"{_RUPLOAD}/{caminho}",
        headers={"Authorization": f"OAuth {_token()}", "offset": "0",
                 "file_size": str(len(video)),
                 "Content-Type": "application/octet-stream"},
        data=video, timeout=180, allow_redirects=False,
    )
    corpo = instagram_stories._corpo(resposta)
    if not 200 <= resposta.status_code < 300 or not corpo.get("success", True):
        raise instagram_stories._erro(resposta, prefixo)
    return corpo


def esta_configurado():
    return bool(config.REELS_ATIVO and config.FACEBOOK_PAGE_ID
                and config.FACEBOOK_PAGE_ACCESS_TOKEN)


def postar_instagram(video: bytes, legenda: str) -> str:
    """Contêiner REELS, upload do MP4, espera o processamento e publica."""
    conta = instagram_stories._conta_instagram()
    container = _graph("POST", f"{conta}/media", {
        "media_type": "REELS", "upload_type": "resumable",
        "caption": legenda, "share_to_feed": "true",
    }, prefixo="Instagram recusou o Reel")
    container_id = _id(container.get("id"), "Contêiner do Reel")
    _enviar_arquivo(f"ig-api-upload/{_versao()}/{container_id}", video,
                    "Instagram recusou o vídeo do Reel")
    for tentativa in range(config.REELS_ESPERA_TENTATIVAS):
        corpo = _graph("GET", container_id, params={"fields": "status_code,status"},
                       prefixo="Instagram recusou a consulta do Reel")
        status = str(corpo.get("status_code") or "").upper()
        if status == "FINISHED":
            break
        if status in {"ERROR", "EXPIRED"}:
            raise RuntimeError("Instagram não processou o Reel: "
                               f"{str(corpo.get('status') or status)[:300]}")
        if tentativa + 1 < config.REELS_ESPERA_TENTATIVAS:
            time.sleep(config.REELS_ESPERA_SEGUNDOS)
    else:
        raise RuntimeError("Instagram demorou demais para processar o Reel")
    # Sem nova tentativa: uma falha de rede aqui pode vir depois de publicar.
    publicado = _graph("POST", f"{conta}/media_publish", {"creation_id": container_id},
                       prefixo="Instagram recusou a publicação do Reel")
    return _id(publicado.get("id"), "Reel publicado")


def postar_facebook(video: bytes, legenda: str) -> str:
    """Reel da Página: início, upload do arquivo e publicação."""
    pagina = _id(config.FACEBOOK_PAGE_ID, "ID da Página")
    inicio = _graph("POST", f"{pagina}/video_reels", {"upload_phase": "start"},
                    prefixo="Facebook recusou o Reel")
    video_id = _id(inicio.get("video_id"), "Vídeo do Reel")
    _enviar_arquivo(f"video-upload/{_versao()}/{video_id}", video,
                    "Facebook recusou o vídeo do Reel")
    fim = _graph("POST", f"{pagina}/video_reels", {
        "upload_phase": "finish", "video_id": video_id,
        "video_state": "PUBLISHED", "description": legenda,
    }, prefixo="Facebook recusou a publicação do Reel")
    if fim.get("success") is False:
        raise RuntimeError("Facebook não confirmou a publicação do Reel")
    return video_id


def link_clicavel(link: str, nome="Link do Reel") -> str:
    """Link completo (https), no domínio principal: o site encaminha o código."""
    url = seguranca.validar_url_https_publica(link, nome)
    return url.replace("https://go.canaltabarato.com.br/", "https://canaltabarato.com.br/", 1)


def condicoes_preco(oferta) -> list:
    """O que a pessoa precisa para pagar o preço mostrado: cupom e Prime."""
    cupom = str(oferta.get("cupom") or "").strip()
    return [*([f"Cupom: {cupom}"] if cupom else []),
            *(["Exclusivo para membros Prime"] if oferta.get("exclusivoPrime") else [])]


def _linhas_produto(oferta, valores):
    # Nome curto: o preço precisa aparecer antes do "ver mais" (cerca de 125 caracteres).
    titulo, onde, condicoes = fmt.titulo_post(oferta), fmt.sufixo_preco(oferta), condicoes_preco(oferta)
    if valores:
        rotulo, antes, hoje, queda = valores
        referencia = "média de 30 dias" if rotulo.startswith("MÉDIA") else "antes"
        return [titulo, f"💰 {_preco(hoje)}{onde} ({referencia}: {_preco(antes)} · -{queda}%)", *condicoes]
    return [titulo, f"💰 {_preco(oferta.get('price'))}{onde}", *condicoes]


def legenda(oferta: dict, link: str, gancho: str, valores=None) -> str:
    """Instagram: a legenda não tem link clicável, então o link vai para digitar."""
    linhas = [gancho, *_linhas_produto(oferta, valores)]
    exibivel = link_clicavel(link).removeprefix("https://")
    linhas += ["", f"🔗 Link no perfil ou digite: {exibivel}",
               "📣 Mais ofertas todo dia no canal Tá Barato no Telegram.",
               f"#ad · Preço {desempenho.com_artigo('d', oferta.get('fonte') or 'loja')} pode mudar.", "",
               config.REELS_HASHTAGS]
    return "\n".join(linha for linha in linhas if linha is not None).strip()[:2100]


def legenda_facebook(oferta: dict, link: str, gancho: str, valores=None) -> str:
    """Facebook: o link completo na primeira linha (aparece antes do "ver mais")."""
    linhas = [f"🛒 Compre aqui: {link_clicavel(link)}", "", gancho, *_linhas_produto(oferta, valores),
              "", "📣 Mais ofertas todo dia no canal Tá Barato no Telegram.",
              f"#ad · Preço {desempenho.com_artigo('d', oferta.get('fonte') or 'loja')} pode mudar.", "",
              config.REELS_HASHTAGS]
    return "\n".join(linha for linha in linhas if linha is not None).strip()[:2100]


def _preco(valor):
    try:
        return f"R$ {float(valor):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    except (TypeError, ValueError):
        return "preço na loja"
