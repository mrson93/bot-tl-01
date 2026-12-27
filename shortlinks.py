"""Cliente opcional do redirecionador próprio, com fallback para o afiliado."""
from urllib.parse import urlparse

import requests

import config
import seguranca


def esta_configurado():
    return bool(config.SHORTLINK_API_URL and config.SHORTLINK_BASE_URL
                and config.SHORTLINK_API_TOKEN)


def _mesma_origem(url, base):
    a, b = urlparse(url), urlparse(base)
    return a.scheme == b.scheme == "https" and a.netloc.lower() == b.netloc.lower()


def criar(destino, oferta_id, canal, fonte):
    """Registra um destino afiliado; nunca devolve URL de outra origem."""
    destino = seguranca.validar_url_https_publica(destino, "Link de afiliado")
    api = seguranca.validar_url_https_publica(config.SHORTLINK_API_URL,
                                               "API de links")
    base = seguranca.validar_url_https_publica(config.SHORTLINK_BASE_URL,
                                                "Base de links")
    resposta = requests.post(
        api.rstrip("/") + "/api/links",
        headers={"Authorization": f"Bearer {config.SHORTLINK_API_TOKEN}"},
        json={"destination": destino, "offer_id": str(oferta_id),
              "channel": str(canal), "source": str(fonte)},
        timeout=15, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(f"Redirecionador recusou o link ({resposta.status_code})")
    curto = seguranca.validar_url_https_publica(
        (resposta.json() or {}).get("short_url"), "Link curto"
    )
    if not _mesma_origem(curto, base):
        raise RuntimeError("Redirecionador devolveu link fora do dominio configurado")
    return curto


def do_canal(fonte, oferta, tracking_id, canal, etiquetas=()):
    """Link de afiliado da oferta com a medição daquele canal.

    Mercado Livre: o programa exige o endereço oficial, sem encurtador.
    """
    link = fonte.gerar_link(oferta.get("productUrl"), tracking_id or None, list(etiquetas))
    if fonte.NOME == "Mercado Livre" or not esta_configurado():
        return link
    try:
        return criar(link, oferta["oferta_id"], canal, fonte.NOME)
    except Exception as erro:
        print(f"   ⚠️  {canal} com link oficial: {seguranca.redigir_segredos(erro)}")
        return link


def resumo_cliques(inicio, fim, por_hora=True):
    """Cliques agregados do período. `por_hora=False` pula a conta por hora do
    post, que lê todos os links do banco: só o relatório diário precisa dela."""
    api = seguranca.validar_url_https_publica(config.SHORTLINK_API_URL,
                                               "API de links")
    resposta = requests.get(
        api.rstrip("/") + "/api/stats",
        headers={"Authorization": f"Bearer {config.SHORTLINK_API_TOKEN}"},
        params={"start": int(inicio.timestamp()), "end": int(fim.timestamp()),
                **({} if por_hora else {"hours": "0"})},
        timeout=15, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(f"Redirecionador recusou o relatorio ({resposta.status_code})")
    dados = resposta.json() or {}
    return {
        "total": int(dados.get("total") or 0),
        "por_canal": {str(k): int(v) for k, v in
                      (dados.get("by_channel") or {}).items()},
        "por_fonte": {str(k): int(v) for k, v in
                      (dados.get("by_source") or {}).items()},
        "por_fonte_canal": {
            str(fonte): {str(canal): int(qtd) for canal, qtd in canais.items()}
            for fonte, canais in (dados.get("by_channel_source") or {}).items()
            if isinstance(canais, dict)
        },
        "por_oferta": {str(k): int(v) for k, v in
                       (dados.get("by_offer") or {}).items()},
        "descartados": {str(k): int(v) for k, v in
                        (dados.get("dropped") or {}).items()},
        "por_hora_post": {
            int(hora): {"links": int((v or {}).get("links") or 0),
                        "cliques": int((v or {}).get("clicks") or 0)}
            for hora, v in (dados.get("by_post_hour") or {}).items()
            if str(hora).isdigit() and 0 <= int(hora) <= 23 and isinstance(v, dict)
        },
    }
