"""Publica na vitrine própria sem interferir nos canais sociais."""
import base64
import functools
import json
import time
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlencode, urlsplit, urlunsplit

import requests

import config
import desempenho
import seguranca
import store
import telegram_poster

NOME = "Site"

PAGINAS_INICIAIS = {
    "Shopee": "https://shopee.com.br/",
    "AliExpress": "https://pt.aliexpress.com/",
    "Amazon": "https://www.amazon.com.br/",
    "Mercado Livre": "https://www.mercadolivre.com.br/",
}


def esta_configurado():
    return bool(config.SITE_ATIVO and config.SITE_API_URL and config.SITE_API_TOKEN)


def _api_path(path):
    partes = urlsplit(seguranca.validar_url_https_publica(
        config.SITE_API_URL, "API do site"
    ))
    return urlunsplit((partes.scheme, partes.netloc, path, "", ""))


def _timestamp(valor):
    if valor in (None, ""):
        return None
    try:
        numero = float(valor)
        return int(numero / 1000 if numero > 10_000_000_000 else numero)
    except (TypeError, ValueError):
        return None


def _com_copia_de_seguranca(nome):
    """Guarda a última leitura boa; se o site falhar, devolve essa cópia.

    Em 23/12/2026 a cota diária do banco do site estourou às 19h25 e o bot ficou
    sem ofertas até as 21h, com a reserva da Amazon cheia. A cópia volta com a
    hora em que foi lida na loja, então o prazo de validade de cada loja
    continua valendo. "Sem cópia" (404) é resposta do site, não falha.
    """
    def decorador(ler):
        @functools.wraps(ler)
        def com_copia(*args):
            chave = ":".join(["copia_site", nome, *map(str, args)])
            try:
                copia = ler(*args)
            except (requests.RequestException, RuntimeError, ValueError) as erro:
                try:
                    salva = json.loads(store._estado(chave) or "null")
                    capturada, itens = salva
                except Exception:
                    raise erro
                print(f"   🛟 Site fora do ar ({nome}): usando a cópia de "
                      f"{max(0, int((time.time() - capturada) / 60))} min atrás.")
                return capturada, itens
            if copia and copia[1]:
                try:
                    if store._estado(f"{chave}:em") != str(copia[0]):
                        store._definir_estado(chave, json.dumps(copia, ensure_ascii=False))
                        store._definir_estado(f"{chave}:em", copia[0])
                except Exception as erro:
                    print(f"   ⚠️  Cópia de segurança não guardada: {seguranca.redigir_segredos(erro)}")
            return copia
        return com_copia
    return decorador


@_com_copia_de_seguranca("lista_amazon")
def ler_lista_amazon(lista_id):
    """Cópia da lista de ideias da Amazon enviada pela extensão: (epoch, páginas)."""
    resposta = requests.get(
        _api_path("/api/amazon-list"),
        headers={"Authorization": f"Bearer {config.SITE_API_TOKEN}"},
        params={"list_id": lista_id}, timeout=20, allow_redirects=False,
    )
    if resposta.status_code == 404:
        return None
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(f"Site recusou a lista da Amazon ({resposta.status_code})")
    dados = resposta.json() or {}
    paginas = [p for p in dados.get("pages") or [] if isinstance(p, str)]
    capturada = _timestamp(dados.get("captured_at"))
    if not paginas or not capturada:
        return None
    return capturada, paginas


def ler_cupons_mercadolivre():
    """Cupons públicos do Mercado Livre enviados pela extensão: (epoch, cupons)."""
    resposta = requests.get(
        _api_path("/api/ml-coupons"),
        headers={"Authorization": f"Bearer {config.SITE_API_TOKEN}"},
        timeout=20, allow_redirects=False,
    )
    if resposta.status_code == 404:
        return None
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(f"Site recusou os cupons do Mercado Livre ({resposta.status_code})")
    dados = resposta.json() or {}
    cupons = [c for c in dados.get("coupons") or [] if isinstance(c, dict)]
    capturada = _timestamp(dados.get("captured_at"))
    if not cupons or not capturada:
        return None
    return capturada, cupons


@_com_copia_de_seguranca("ofertas_amazon")
def ler_ofertas_amazon():
    """Ofertas do Dia lidas pela busca automática da extensão: (epoch, ofertas)."""
    resposta = requests.get(
        _api_path("/api/amazon-deals"),
        headers={"Authorization": f"Bearer {config.SITE_API_TOKEN}"},
        timeout=20, allow_redirects=False,
    )
    if resposta.status_code == 404:
        return None
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(f"Site recusou as ofertas da Amazon ({resposta.status_code})")
    dados = resposta.json() or {}
    capturada = _timestamp(dados.get("captured_at"))
    if not capturada:
        return None
    return capturada, [d for d in dados.get("deals") or [] if isinstance(d, dict)]


def comparar_lojas(oferta: dict) -> list:
    """O mesmo produto nas outras lojas: [{id, loja, nome, preco, lido_em}]."""
    resposta = requests.post(
        _api_path("/api/comparar"),
        headers={"Authorization": f"Bearer {config.SITE_API_TOKEN}"},
        json={"id": str(oferta.get("oferta_id") or ""), "title": str(oferta.get("productName") or ""),
              "price": oferta.get("price"), "source": oferta.get("fonte")},
        timeout=8, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(f"Site recusou a comparação ({resposta.status_code})")
    outras = (resposta.json() or {}).get("outras")
    return [o for o in outras if isinstance(o, dict)] if isinstance(outras, list) else []


def link_painel() -> str:
    return config.SITE_PUBLICO_URL.rstrip("/") + "/admin"


def salvar_relatorio(dias: list) -> None:
    """Grava no painel [{data, dados, texto?}]; só contagens, nada pessoal."""
    resposta = requests.post(
        _api_path("/api/relatorio"),
        headers={"Authorization": f"Bearer {config.SITE_API_TOKEN}"},
        json={"dias": dias}, timeout=20, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(f"Site recusou o relatório do painel ({resposta.status_code})")


def salvar_saude(dados: dict) -> None:
    """Troca o retrato da saúde do bot no painel; só contagens e horários."""
    resposta = requests.post(
        _api_path("/api/saude"),
        headers={"Authorization": f"Bearer {config.SITE_API_TOKEN}"},
        json={"dados": dados}, timeout=15, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(f"Site recusou a saúde do bot ({resposta.status_code})")


def ler_conteudo() -> list:
    """Pedidos do dono na página de Conteúdo: prévia ou publicação de um produto."""
    resposta = requests.get(
        _api_path("/api/conteudo"), headers={"Authorization": f"Bearer {config.SITE_API_TOKEN}"},
        timeout=15, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(f"Site recusou os pedidos de conteúdo ({resposta.status_code})")
    return [p for p in (resposta.json() or {}).get("pedidos") or [] if isinstance(p, dict)]


def enviar_conteudo(corpo: dict) -> dict:
    """Responde um pedido da página de Conteúdo ou manda as threads para aprovação."""
    resposta = requests.post(
        _api_path("/api/conteudo"), headers={"Authorization": f"Bearer {config.SITE_API_TOKEN}"},
        json=corpo, timeout=20, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(f"Site recusou a resposta do conteúdo ({resposta.status_code})")
    return resposta.json() or {}


def ler_tema(tema) -> list:
    """Ofertas do site inteiro sobre o assunto da thread, lidas nos últimos 3 dias."""
    resposta = requests.get(
        _api_path("/api/tema-ofertas"), headers={"Authorization": f"Bearer {config.SITE_API_TOKEN}"},
        params={"tema": tema}, timeout=20, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(f"Site recusou as ofertas do tema ({resposta.status_code})")
    return [{"oferta_id": o["id"], "productName": str(o.get("title") or ""), "price": float(o["price"]),
             "priceDiscountRate": o.get("discount") or 0, "fonte": o["source"], "categoria": o.get("category"),
             "shopName": o.get("shop"), "imageUrl": o.get("image_url"), "productUrl": o.get("destination")}
            for o in (resposta.json() or {}).get("ofertas") or []
            if isinstance(o, dict) and o.get("id") and o.get("source") and o.get("price")]


def pedir_conferencia(ids) -> None:
    """Diz à extensão quais produtos conferir ao vivo (próximas ofertas prováveis)."""
    resposta = requests.post(
        _api_path("/api/conferencia"),
        headers={"Authorization": f"Bearer {config.SITE_API_TOKEN}"},
        json={"pedidos": list(ids)}, timeout=15, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(f"Site recusou o pedido de conferência ({resposta.status_code})")


def ler_conferencia() -> dict:
    """{oferta_id: {preco, disponivel, lido_em}} lidos ao vivo na última hora."""
    resposta = requests.get(
        _api_path("/api/conferencia"),
        headers={"Authorization": f"Bearer {config.SITE_API_TOKEN}"},
        timeout=15, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(f"Site recusou a conferência ({resposta.status_code})")
    leituras = (resposta.json() or {}).get("leituras")
    return {k: v for k, v in leituras.items() if isinstance(v, dict)} if isinstance(leituras, dict) else {}


@_com_copia_de_seguranca("mercadolivre")
def ler_lista_mercadolivre():
    """Cópia dos mais vendidos do Mercado Livre enviada pela extensão: (epoch, itens)."""
    resposta = requests.get(
        _api_path("/api/ml-list"),
        headers={"Authorization": f"Bearer {config.SITE_API_TOKEN}"},
        timeout=20, allow_redirects=False,
    )
    if resposta.status_code == 404:
        return None
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(f"Site recusou a lista do Mercado Livre ({resposta.status_code})")
    dados = resposta.json() or {}
    itens = [i for i in dados.get("items") or [] if isinstance(i, dict)]
    capturada = _timestamp(dados.get("captured_at"))
    if not itens or not capturada:
        return None
    return capturada, itens



def ler_reserva_shopee(limite=20):
    """Produtos da Shopee já no site com queda real sobre a média de 30 dias."""
    resposta = requests.get(
        _api_path("/api/shopee-reserva"),
        headers={"Authorization": f"Bearer {config.SITE_API_TOKEN}"},
        params={"limite": int(limite)}, timeout=20, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(f"Site recusou a reserva da Shopee ({resposta.status_code})")
    return [i for i in (resposta.json() or {}).get("itens") or [] if isinstance(i, dict)]


def publicar_achados(lista: dict) -> None:
    """Grava a lista do último carrossel na página /achados (link da bio)."""
    resposta = requests.post(
        _api_path("/api/achados"),
        headers={"Authorization": f"Bearer {config.SITE_API_TOKEN}"},
        json=lista, timeout=20, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(f"Site recusou a lista de achados ({resposta.status_code})")


def ler_medias_shopee():
    """{oferta_id: (média de 30 dias, dias com preço)} dos produtos da Shopee no site."""
    resposta = requests.get(
        _api_path("/api/shopee-medias"),
        headers={"Authorization": f"Bearer {config.SITE_API_TOKEN}"},
        timeout=20, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(f"Site recusou as médias da Shopee ({resposta.status_code})")
    medias = {}
    for oferta_id, valor in ((resposta.json() or {}).get("medias") or {}).items():
        try:
            media, dias = float(valor[0]), int(valor[1])
        except (TypeError, ValueError, IndexError):
            continue
        if media > 0:
            medias[str(oferta_id)] = (media, dias)
    return medias


_HISTORICOS_POR_PEDIDO = 200


def ler_historicos(oferta_ids):
    """{oferta_id: "2026-12-27=31;2026-12-28=29.99"} do caderno e das ofertas do site."""
    historicos, ids = {}, list(oferta_ids)
    for i in range(0, len(ids), _HISTORICOS_POR_PEDIDO):
        resposta = requests.post(
            _api_path("/api/historico-precos"),
            headers={"Authorization": f"Bearer {config.SITE_API_TOKEN}"},
            json={"ids": ids[i:i + _HISTORICOS_POR_PEDIDO]}, timeout=20, allow_redirects=False,
        )
        if not 200 <= resposta.status_code < 300:
            raise RuntimeError(f"Site recusou o histórico de preços ({resposta.status_code})")
        historicos.update((resposta.json() or {}).get("historicos") or {})
    return historicos


def ler_balanco():
    """Ofertas da semana com desconto anunciado e histórico: [[id, preço, %, preços]]."""
    resposta = requests.get(
        _api_path("/api/historico-precos"),
        headers={"Authorization": f"Bearer {config.SITE_API_TOKEN}"},
        params={"balanco": 1}, timeout=45, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(f"Site recusou o balanço dos descontos ({resposta.status_code})")
    return [o for o in (resposta.json() or {}).get("ofertas") or [] if isinstance(o, list) and len(o) == 4]


def guardar_raio_x(dia, numeros):
    """Guarda no site os números do Raio-X da semana."""
    resposta = requests.post(
        _api_path("/api/raio-x"),
        headers={"Authorization": f"Bearer {config.SITE_API_TOKEN}"},
        json={"dia": str(dia), "numeros": numeros}, timeout=20, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(f"Site recusou os números do Raio-X ({resposta.status_code})")


def ler_espere():
    """Produtos conhecidos da Shopee acima da média, com o histórico, do mais ao menos vendido."""
    resposta = requests.get(
        _api_path("/api/historico-precos"),
        headers={"Authorization": f"Bearer {config.SITE_API_TOKEN}"},
        params={"espere": 1}, timeout=30, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(f"Site recusou os produtos do Espere um pouco ({resposta.status_code})")
    return [c for c in (resposta.json() or {}).get("candidatas") or [] if isinstance(c, dict) and c.get("id")]


def resumo_landing(dia):
    """Funil da landing page (/entrar) e entradas/saídas do canal num dia (YYYY-MM-DD)."""
    resposta = requests.get(
        _api_path("/api/lp-metric"),
        headers={"Authorization": f"Bearer {config.SITE_API_TOKEN}"},
        params={"dia": str(dia)}, timeout=20, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(f"Site recusou o funil da landing ({resposta.status_code})")
    dados = resposta.json() or {}
    versoes = {}
    for versao, item in (dados.get("versoes") or {}).items():
        if isinstance(item, dict):
            versoes[str(versao)] = {chave: int(item.get(chave) or 0)
                                    for chave in ("visitas", "cliques", "entradas")}
    return {"versoes": versoes, "entradas_canal": int(dados.get("entradas_canal") or 0),
            "saidas_canal": int(dados.get("saidas_canal") or 0)}


def resumo_extensao_ml(inicio, fim):
    """Horas com e sem leitura da extensão do Mercado Livre no período."""
    resposta = requests.get(
        _api_path("/api/ml-status"),
        headers={"Authorization": f"Bearer {config.SITE_API_TOKEN}"},
        params={"start": int(inicio), "end": int(fim)},
        timeout=20, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(f"Site recusou o status da extensão ({resposta.status_code})")
    dados = resposta.json() or {}
    return {chave: int(dados.get(chave) or 0) for chave in
            ("horas", "horas_com_leitura", "horas_sem_leitura", "erros", "verificacao", "ultimo_ok")}


def _categoria(oferta):
    # A releitura de preço traz a oferta crua da loja, sem a categoria que o bot
    # deu ao publicar; sem isto o site rebaixava tudo para "outros".
    return oferta.get("categoria") or desempenho.categoria_produto(oferta)


def publicar(fonte, oferta):
    api = seguranca.validar_url_https_publica(config.SITE_API_URL, "API do site")
    destino = fonte.gerar_link(oferta.get("productUrl"), config.SITE_TRACKING_ID,
                               ["site", _categoria(oferta)])
    resposta = requests.post(
        api, headers={"Authorization": f"Bearer {config.SITE_API_TOKEN}"},
        json={
            "id": str(oferta["oferta_id"]), "title": oferta.get("productName"),
            "price": oferta.get("price"),
            "original_price": oferta.get("precoOriginal"),
            "discount": oferta.get("priceDiscountRate"),
            "rating": oferta.get("ratingStar"), "sales": oferta.get("sales"),
            "shop": oferta.get("shopName"), "image_url": oferta.get("imageUrl"),
            "destination": destino, "source": fonte.NOME,
            "category": _categoria(oferta),
            "coupon_code": oferta.get("cupom"),
            "coupon_condition": oferta.get("cupomCondicao"),
            "coupon_expires_at": _timestamp(oferta.get("cupomExpiraEm")),
            "payment_label": telegram_poster.rotulo_pagamento(oferta),
            "campaign": "black_friday" if oferta.get("blackFriday") else None,
        }, timeout=15, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(f"Site recusou a oferta ({resposta.status_code})")


def publicar_imagem_story(conteudo: bytes) -> str:
    """Hospeda temporariamente um JPEG para a Meta buscar durante a publicação."""
    if not esta_configurado():
        raise RuntimeError("Site não configurado para hospedar a imagem do Story")
    if not isinstance(conteudo, bytes) or not conteudo.startswith(b"\xff\xd8\xff"):
        raise ValueError("Imagem do Story deve ser um JPEG válido")
    if len(conteudo) > 850_000:
        raise ValueError("Imagem do Story excede 850 KB")
    resposta = requests.post(
        _api_path("/api/story-assets"),
        headers={"Authorization": f"Bearer {config.SITE_API_TOKEN}"},
        json={"image_base64": base64.b64encode(conteudo).decode("ascii")},
        timeout=20, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(
            f"Site recusou a imagem do Story ({resposta.status_code})"
        )
    try:
        url = (resposta.json() or {}).get("url")
    except ValueError:
        url = None
    return seguranca.validar_url_https_publica(url, "Imagem pública do Story")


def verificar_imagem_publica_story(url: str, tamanho_esperado: int) -> None:
    """Confere o contrato público que a Meta usará para buscar o JPEG."""
    url = seguranca.validar_url_https_publica(url, "Imagem pública do Story")
    ultimo = None
    for tentativa in range(4):
        try:
            resposta = requests.get(
                url, stream=True, timeout=15, allow_redirects=False,
                headers={"User-Agent": "CanalTaBarato/1.0"},
            )
        except requests.RequestException:
            ultimo = RuntimeError("Não foi possível validar a imagem pública do Story")
        else:
            try:
                content_type = str(resposta.headers.get("Content-Type") or "").lower()
                content_length = int(resposta.headers.get("Content-Length") or 0)
                if not 200 <= resposta.status_code < 300:
                    raise RuntimeError(
                        f"Imagem pública do Story retornou HTTP {resposta.status_code}"
                    )
                if not content_type.startswith("image/jpeg"):
                    raise RuntimeError(
                        "Imagem pública do Story não retornou Content-Type image/jpeg"
                    )
                if content_length and content_length != int(tamanho_esperado):
                    raise RuntimeError("Imagem pública do Story retornou tamanho inesperado")
                primeiro = next(resposta.iter_content(3), b"")
                if not primeiro.startswith(b"\xff\xd8\xff"):
                    raise RuntimeError("Imagem pública do Story não retornou um JPEG válido")
                return
            except RuntimeError as erro:
                ultimo = erro
                # O upload D1 pode levar um instante para aparecer no ponto que
                # atenderá a Meta. Só repetimos falhas transitórias de leitura.
                if resposta.status_code not in {404, 408, 425, 429} and resposta.status_code < 500:
                    raise
            finally:
                resposta.close()
        if tentativa < 3:
            time.sleep(tentativa + 1)
    raise ultimo or RuntimeError("Não foi possível validar a imagem pública do Story")


def reservar_numero_story(oferta: dict, link_afiliado: str) -> int:
    """Número de 3 algarismos que o site abre em canaltabarato.com.br/<número>."""
    link_afiliado = seguranca.validar_url_https_publica(link_afiliado, "Link do Story")
    resposta = requests.post(
        _api_path("/api/story-numeros"),
        headers={"Authorization": f"Bearer {config.SITE_API_TOKEN}"},
        json={"offer_id": str(oferta.get("oferta_id") or "")[:100], "link": link_afiliado},
        timeout=15, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(f"Site recusou o número do Story ({resposta.status_code})")
    numero = (resposta.json() or {}).get("numero")
    if not isinstance(numero, int) or not 100 <= numero <= 999:
        raise RuntimeError("Site devolveu um número de Story inválido")
    return numero


def registrar_story_instagram(media_id, container_id, oferta: dict,
                              link_afiliado: str) -> None:
    """Associa o Story à oferta usada pela resposta automática no Direct."""
    media_id = str(media_id or "")
    if not media_id.isdigit():
        raise ValueError("Instagram não devolveu o ID do Story publicado")
    container_id = str(container_id or "")
    if not container_id.isdigit():
        raise ValueError("Instagram não devolveu o ID do contêiner do Story")
    link_afiliado = seguranca.validar_url_https_publica(
        link_afiliado, "Link do Direct do Instagram"
    )
    resposta = requests.post(
        _api_path("/api/instagram-story-links"),
        headers={"Authorization": f"Bearer {config.SITE_API_TOKEN}"},
        json={
            "media_id": media_id,
            "container_id": container_id,
            "offer_id": str(oferta.get("oferta_id") or "")[:100],
            "title": str(oferta.get("productName") or "Oferta")[:180],
            "price": oferta.get("price") or oferta.get("priceMin"),
            "link": link_afiliado,
        },
        timeout=15, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(
            f"Site recusou o registro do Story ({resposta.status_code})"
        )


def publicar_cupom(cupom, link_afiliado):
    """Publica somente cupons oficiais, usando o mesmo segredo da vitrine."""
    destino = seguranca.validar_url_https_publica(link_afiliado, "Link do cupom")
    resposta = requests.post(
        _api_path("/api/coupons"),
        headers={"Authorization": f"Bearer {config.SITE_API_TOKEN}"},
        json={
            "id": str(cupom["id"]), "source": cupom.get("fonte"),
            "code": cupom.get("codigo"), "title": cupom.get("titulo"),
            "kind": cupom.get("tipo"), "condition": cupom.get("condicao"),
            "destination": destino, "active_at": cupom.get("ativo_em"),
            "expires_at": cupom.get("expira_em"),
        }, timeout=15, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(f"Site recusou o cupom ({resposta.status_code})")


def encerrar_cupom(cupom_id):
    """Marca o cupom como encerrado no site (fica 24 h como "Encerrado" e sai)."""
    resposta = requests.post(
        _api_path("/api/coupons"),
        headers={"Authorization": f"Bearer {config.SITE_API_TOKEN}"},
        json={"id": str(cupom_id), "ended": True}, timeout=15, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(f"Site recusou encerrar o cupom ({resposta.status_code})")


def publicar_loja(fonte):
    """Gera e publica o atalho afiliado para a página principal da loja."""
    # Página inicial da loja com o nosso código de afiliado. Nada de vitrine,
    # lista ou perfil de afiliado: esses endereços mostram o nome da conta.
    pagina = PAGINAS_INICIAIS.get(fonte.NOME)
    if not pagina:
        raise RuntimeError(f"Loja sem página principal cadastrada: {fonte.NOME}")
    if fonte.NOME == "Mercado Livre":
        import mercadolivre_api
        destino = mercadolivre_api.link_afiliado(pagina, config.SITE_TRACKING_ID)
    else:
        destino = fonte.gerar_link(pagina, config.SITE_TRACKING_ID,
                                   ["site", "loja", fonte.NOME.lower()])
    resposta = requests.post(
        _api_path("/api/stores"),
        headers={"Authorization": f"Bearer {config.SITE_API_TOKEN}"},
        json={"source": fonte.NOME, "destination": destino},
        timeout=15, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(f"Site recusou o atalho da loja ({resposta.status_code})")


# Páginas de cupons de cada loja: o botão "Ativar na loja" dos cupons abre a
# página de resgate com o nosso código de afiliado, sem mostrar o perfil.
PAGINAS_CUPONS = {
    "Shopee": "https://shopee.com.br/m/cupom-de-desconto",
    "Mercado Livre": "https://www.mercadolivre.com.br/cupons",
    "Amazon": "https://www.amazon.com.br/cupons",
}
HOSTS_CUPONS = {
    "Shopee": ("s.shopee.com.br", "shope.ee", "shopee.com.br"),
    "Mercado Livre": ("mercadolivre.com.br",),
    "Amazon": ("amazon.com.br",),
}


def link_pagina_cupons(loja):
    """Link de afiliado da página de cupons da loja (sem o nosso perfil)."""
    pagina = PAGINAS_CUPONS[loja]
    if loja == "Shopee":
        import shopee
        return shopee.gerar_link(pagina, config.SHOPEE_SUBID, ["cupons"])
    if loja == "Mercado Livre":
        import mercadolivre_api
        return mercadolivre_api.link_afiliado(pagina, config.SITE_TRACKING_ID)
    # Padrão do site; o atalho /loja/cupons-amazon?c=<canal> troca pela tag do canal.
    tag = config.AMAZON_TAGS_CANAIS.get(config.SITE_TRACKING_ID) or config.AMAZON_ASSOCIATE_TAG
    if not tag:
        raise RuntimeError("Sem tag de associado da Amazon")
    return f"{pagina}?tag={tag}"


# Canais com link próprio da página de cupons da Shopee (o link curto não
# deixa trocar o sub_id depois): código do canal no site -> sub_id da Shopee.
SUBIDS_CUPONS_SHOPEE = {
    "telegram": "telegram", "bsky": "bsky", "x": "x", "facebook": "facebook",
    "instagram": "instagram", "site": "site", "alerta": "alerta",
}


def _publicar_cupons_shopee_por_canal():
    import shopee
    for canal, subid in SUBIDS_CUPONS_SHOPEE.items():
        try:
            link = shopee.gerar_link(PAGINAS_CUPONS["Shopee"], subid, ["cupons"])
            publicar_assinatura(f"Cupons Shopee {canal}", link, HOSTS_CUPONS["Shopee"])
        except Exception as erro:
            print(f"   ⚠️  Cupons da Shopee ({canal}) não atualizados: {seguranca.redigir_segredos(erro)}")


# Página da campanha de Natal/12.12 do Mercado Livre (cupons com hora
# marcada): botão "Resgatar" dos lembretes do radar (/loja/cupons-natal).
PAGINA_CAMPANHA_ML = "https://www.mercadolivre.com.br/natal"


def _publicar_campanha_ml():
    import mercadolivre_api
    try:
        link = mercadolivre_api.link_afiliado(PAGINA_CAMPANHA_ML, config.SITE_TRACKING_ID)
        publicar_assinatura("Cupons Mercado Livre Natal", link, HOSTS_CUPONS["Mercado Livre"])
    except Exception as erro:
        print(f"   ⚠️  Página da campanha do Mercado Livre não atualizada: {seguranca.redigir_segredos(erro)}")


def publicar_paginas_cupons():
    """Guarda no site (/loja/cupons-<loja>) o link de afiliado das páginas de cupons."""
    feitas = []
    for loja in PAGINAS_CUPONS:
        try:
            publicar_assinatura(f"Cupons {loja}", link_pagina_cupons(loja), HOSTS_CUPONS[loja])
            feitas.append(loja)
            if loja == "Shopee":
                _publicar_cupons_shopee_por_canal()
            if loja == "Mercado Livre":
                _publicar_campanha_ml()
        except Exception as erro:
            print(f"   ⚠️  Página de cupons de {loja} não atualizada: {seguranca.redigir_segredos(erro)}")
    return feitas


def publicar_assinatura(nome, link_afiliado, hosts):
    """Mantém no site o atalho rastreável de uma assinatura (VIP, Prime)."""
    destino = seguranca.validar_url_https_em_hosts(
        link_afiliado, hosts, f"Link do {nome}"
    )
    resposta = requests.post(
        _api_path("/api/stores"),
        headers={"Authorization": f"Bearer {config.SITE_API_TOKEN}"},
        json={"source": nome, "destination": destino},
        timeout=15, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(f"Site recusou o {nome} ({resposta.status_code})")


# Nome do canal no bot -> código do canal no site (?c=), que escolhe a tag da
# Amazon / etiqueta do Mercado Livre / sub_id da Shopee daquele canal.
CODIGOS_CANAL = {
    "Telegram": "telegram", "Bluesky": "bsky", "X": "x", "Facebook": "facebook",
    "Instagram Stories": "instagram", "Site": "site", "Alerta": "alerta",
}
_CODIGO_POR_TRACKING = {"telegram": "telegram", "bsky": "bsky", "x": "x", "facebook": "facebook",
                        "instagram": "instagram", "site": "site", "alerta": "alerta"}


def codigo_canal(nome_ou_tracking):
    valor = str(nome_ou_tracking or "")
    return CODIGOS_CANAL.get(valor) or _CODIGO_POR_TRACKING.get(valor.lower())


def link_publico_loja(slug, canal=None):
    """Cria a URL pública rastreável usando a mesma origem da API do site."""
    partes = urlsplit(seguranca.validar_url_https_publica(
        config.SITE_API_URL, "API do site"
    ))
    slug = str(slug or "").strip().lower()
    if not slug or any(c not in "abcdefghijklmnopqrstuvwxyz0123456789-" for c in slug):
        raise ValueError("Atalho do site inválido")
    codigo = codigo_canal(canal)
    return urlunsplit((partes.scheme, partes.netloc, f"/loja/{slug}",
                       f"c={codigo}" if codigo else "", ""))


def link_publico_oferta(oferta_id, titulo, origem=None):
    """Página pública da oferta, com preço atual e botão rastreado de compra."""
    base = urlsplit(seguranca.validar_url_https_publica(
        config.SITE_PUBLICO_URL, "Site público"
    ))
    texto = unicodedata.normalize("NFKD", str(titulo or ""))
    texto = "".join(c for c in texto if not unicodedata.combining(c)).lower()
    slug = re.sub(r"[^a-z0-9]+", "-", texto).strip("-")[:80].strip("-") or "oferta"
    caminho = f"/oferta/{slug}--{quote(str(oferta_id), safe='')}"
    consulta = urlencode({"utm_source": origem}) if origem else ""
    return urlunsplit((base.scheme, base.netloc, caminho, consulta, ""))


def _payload_atualizacao(oferta_id, oferta):
    """Mantém no envio apenas os dados públicos necessários à vitrine."""
    if not oferta:
        return {"id": str(oferta_id), "found": False}
    preco = oferta.get("price")
    imagem = str(oferta.get("imageUrl") or "")
    titulo = str(oferta.get("productName") or "").strip()
    try:
        valido = float(preco or 0) > 0 and imagem.startswith("https://") and bool(titulo)
    except (TypeError, ValueError):
        valido = False
    if not valido:
        return {"id": str(oferta_id), "found": False}
    return {
        "id": str(oferta_id), "found": True, "title": titulo,
        "price": preco, "original_price": oferta.get("precoOriginal"),
        "discount": oferta.get("priceDiscountRate"),
        "rating": oferta.get("ratingStar"), "sales": oferta.get("sales"),
        "shop": oferta.get("shopName"), "image_url": imagem,
        "category": _categoria(oferta),
        "payment_label": telegram_poster.rotulo_pagamento(oferta),
        "campaign": "black_friday" if oferta.get("blackFriday") else None,
    }


def atualizar_catalogo(fontes, limite=None):
    """Revalida itens antigos aos poucos, sem criar posts nas redes sociais."""
    limite = config.SITE_REFRESH_PER_RUN if limite is None else limite
    if not esta_configurado() or int(limite or 0) <= 0:
        return {"consultados": 0, "encontrados": 0}
    headers = {"Authorization": f"Bearer {config.SITE_API_TOKEN}"}
    resposta = requests.get(
        _api_path("/api/refresh-candidates"), headers=headers,
        params={"limit": max(1, min(20, int(limite)))},
        timeout=15, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(
            f"Site recusou a fila de atualização ({resposta.status_code})"
        )
    candidatos = (resposta.json() or {}).get("candidates") or []
    por_fonte = {}
    for candidato in candidatos:
        oferta_id = str(candidato.get("id") or "")
        fonte_nome = str(candidato.get("source") or "")
        if oferta_id and fonte_nome:
            por_fonte.setdefault(fonte_nome, []).append(oferta_id)

    fontes_por_nome = {fonte.NOME: fonte for fonte in fontes}
    atualizacoes = []
    for nome, ids in por_fonte.items():
        fonte = fontes_por_nome.get(nome)
        consultar = getattr(fonte, "consultar_produtos", None) if fonte else None
        if not callable(consultar):
            continue
        try:
            encontrados = consultar(ids)
        except Exception as erro:
            # Não registrar ausência quando foi a API da loja que falhou.
            print(f"   ⚠️  Atualização do catálogo em {nome} adiada: "
                  f"{seguranca.redigir_segredos(erro)}")
            continue
        atualizacoes.extend(
            _payload_atualizacao(oferta_id, encontrados.get(oferta_id))
            for oferta_id in ids
        )
    if not atualizacoes:
        return {"consultados": 0, "encontrados": 0}
    resposta = requests.post(
        _api_path("/api/refresh"), headers=headers,
        json={"updates": atualizacoes}, timeout=20, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(f"Site recusou a atualização ({resposta.status_code})")
    return {
        "consultados": len(atualizacoes),
        "encontrados": sum(1 for item in atualizacoes if item["found"]),
    }


LOJAS_DIARIAS = ("Mercado Livre", "AliExpress")


def atualizar_catalogo_diario(fontes, lojas=LOJAS_DIARIAS, lotes=None):
    """Histórico diário: um preço por dia para cada oferta ativa destas lojas.

    O site devolve quem ainda não foi conferido hoje (Brasília), 20 por vez; a
    cada rodada do bot vão alguns lotes, até a fila do dia acabar. A Shopee é
    lida pelo próprio site (painel na Cloudflare), sem gastar minutos aqui.
    """
    lotes = config.SITE_DIARIO_LOTES_POR_RODADA if lotes is None else lotes
    if not esta_configurado() or int(lotes or 0) <= 0:
        return {"consultados": 0, "encontrados": 0}
    headers = {"Authorization": f"Bearer {config.SITE_API_TOKEN}"}
    fontes_por_nome = {fonte.NOME: fonte for fonte in fontes}
    total = {"consultados": 0, "encontrados": 0}
    hoje = datetime.now(timezone(timedelta(hours=-3))).date().isoformat()
    for nome in lojas:
        consultar = getattr(fontes_por_nome.get(nome), "consultar_produtos", None)
        if not callable(consultar):
            continue
        # Loja que não respondeu hoje fica pausada até amanhã: insistir a cada
        # rodada só somaria consultas a uma API que está recusando.
        chave_pausa = f"historico_diario_pausado:{nome}"
        if store._estado(chave_pausa) == hoje:
            continue
        for _ in range(int(lotes)):
            resposta = requests.get(
                _api_path("/api/refresh-candidates"), headers=headers,
                params={"daily": "1", "source": nome, "limit": 20},
                timeout=15, allow_redirects=False,
            )
            if not 200 <= resposta.status_code < 300:
                raise RuntimeError(f"Site recusou a fila diária ({resposta.status_code})")
            ids = [str(c.get("id")) for c in (resposta.json() or {}).get("candidates") or [] if c.get("id")]
            if not ids:
                break
            try:
                encontrados = consultar(ids)
            except Exception as erro:
                print(f"   ⚠️  Histórico diário de {nome} pausado até amanhã: {seguranca.redigir_segredos(erro)}")
                store._definir_estado(chave_pausa, hoje)
                break
            if not encontrados:
                # Lote inteiro sem nada: é a API da loja que falhou, não 20 produtos
                # que sumiram juntos. Não marca ninguém e pausa a loja até amanhã.
                print(f"   ⚠️  Histórico diário de {nome}: a loja não devolveu nenhum produto; pausado até amanhã.")
                store._definir_estado(chave_pausa, hoje)
                break
            atualizacoes = [_payload_atualizacao(oferta_id, encontrados.get(oferta_id)) for oferta_id in ids]
            enviada = requests.post(
                _api_path("/api/refresh"), headers=headers,
                json={"updates": atualizacoes}, timeout=20, allow_redirects=False,
            )
            if not 200 <= enviada.status_code < 300:
                raise RuntimeError(f"Site recusou o histórico diário ({enviada.status_code})")
            total["consultados"] += len(atualizacoes)
            total["encontrados"] += sum(1 for item in atualizacoes if item["found"])
            if len(ids) < 20:
                break
    return total


def resumo_cliques(inicio, fim):
    """Lê somente contagens agregadas, sem dados dos visitantes."""
    api = _api_path("/api/stats")
    resposta = requests.get(
        api, headers={"Authorization": f"Bearer {config.SITE_API_TOKEN}"},
        params={"start": int(inicio.timestamp()), "end": int(fim.timestamp())},
        timeout=15, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(f"Site recusou o relatório ({resposta.status_code})")
    dados = resposta.json() or {}
    return {
        "total": int(dados.get("total") or 0),
        "visitas": int(dados.get("views") or 0),
        "ctr": float(dados.get("ctr") or 0),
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
        "por_origem": {str(k): int(v) for k, v in
                       (dados.get("by_traffic_source") or {}).items()},
        "cupons_por_canal": {str(k): int(v) for k, v in
                             (dados.get("coupon_clicks_by_channel") or {}).items()},
        "editorial": {
            "visitas": int((dados.get("editorial") or {}).get("views") or 0),
            "cliques": int((dados.get("editorial") or {}).get("clicks") or 0),
            "cliques_por_exposicao": float(
                (dados.get("editorial") or {}).get("clicks_per_view_percent") or 0
            ),
            "por_materia": (dados.get("editorial") or {}).get("by_post") or {},
            "por_produto": (dados.get("editorial") or {}).get("by_product") or {},
            "por_loja": (dados.get("editorial") or {}).get("by_store") or {},
            "por_origem": (dados.get("editorial") or {}).get("by_source") or {},
        },
    }
