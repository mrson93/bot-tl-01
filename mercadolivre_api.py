"""Mais vendidos do Mercado Livre pela API oficial (sozinha ou junto da lista manual).

O acesso vem do aplicativo autorizado com scripts/autorizar_mercadolivre.py.
O Mercado Livre troca o refresh token a cada renovação, então o mais recente
fica no estado criptografado do bot; o access token (cerca de 6 h) também é
reaproveitado entre rodadas para renovar o mínimo possível.

Nada é publicado sem os parâmetros de afiliado confirmados
(MERCADOLIVRE_AFILIADO_PARAMETROS): sem eles não há como garantir comissão.
"""
import hashlib
import re
import time
from datetime import datetime
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import requests

import config
import seguranca
import store

API = "https://api.mercadolibre.com"
_HOSTS_PRODUTO = ("mercadolivre.com.br",)
_HOSTS_IMAGEM = ("mlstatic.com",)
_CHAVE_REFRESH = "ml_refresh_token"
_CHAVE_ACESSO = "ml_access_token"
_CHAVE_EXPIRA = "ml_access_expira"
_CHAVE_RODIZIO = "ml_categoria_rodizio"
_CHAVE_PRAZO_BLOQUEADO = "ml_prazo_bloqueado_ate"
_CHAVE_ESCOPOS = "ml_escopos"
_CHAVE_BUSCA_PAUSADA = "ml_mais_vendidos_pausados_ate"
_PAUSA_BUSCA = 24 * 3600
_CHAVE_ORIGEM = "ml_refresh_origem"


# Contagem por etapa da última busca, para o log (sem dados de produto).
diagnostico = {}


def _anotar(chave, quantidade=1):
    diagnostico[chave] = diagnostico.get(chave, 0) + quantidade


def _motivo(erro) -> str:
    status = getattr(getattr(erro, "response", None), "status_code", None)
    return f"http_{status}" if status else type(erro).__name__


class AcessoRevogado(RuntimeError):
    """O refresh token deixou de valer: é preciso rodar a autorização de novo."""


def esta_configurada() -> bool:
    return bool(config.MERCADOLIVRE_CLIENT_ID and config.MERCADOLIVRE_CLIENT_SECRET
                and (config.MERCADOLIVRE_REFRESH_TOKEN or store._estado(_CHAVE_REFRESH)))


def pode_publicar() -> bool:
    return esta_configurada() and bool(parametros_afiliado())


def parametros_afiliado() -> list:
    return [(chave, valor) for chave, valor in
            parse_qsl(config.MERCADOLIVRE_AFILIADO_PARAMETROS.lstrip("?"))
            if chave.startswith(("matt_", "tracking")) and valor]


def _access_token(agora=None) -> str:
    momento = int(agora or time.time())
    # Autorização nova (scripts/autorizar_mercadolivre.py grava outro secret):
    # vale mais que o token guardado no estado, que é da autorização anterior.
    origem = hashlib.sha256(str(config.MERCADOLIVRE_REFRESH_TOKEN or "").encode()).hexdigest()[:16]
    if config.MERCADOLIVRE_REFRESH_TOKEN and store._estado(_CHAVE_ORIGEM) != origem:
        store._definir_estado(_CHAVE_REFRESH, config.MERCADOLIVRE_REFRESH_TOKEN)
        store._definir_estado(_CHAVE_ACESSO, "")
        store._definir_estado(_CHAVE_EXPIRA, 0)
        store._definir_estado(_CHAVE_ORIGEM, origem)
    salvo = store._estado(_CHAVE_ACESSO)
    expira = int(store._estado(_CHAVE_EXPIRA) or 0)
    if salvo and momento < expira - 300:
        return salvo
    refresh = store._estado(_CHAVE_REFRESH) or config.MERCADOLIVRE_REFRESH_TOKEN
    resposta = requests.post(f"{API}/oauth/token", data={
        "grant_type": "refresh_token", "client_id": config.MERCADOLIVRE_CLIENT_ID,
        "client_secret": config.MERCADOLIVRE_CLIENT_SECRET, "refresh_token": refresh,
    }, headers={"Accept": "application/json"}, timeout=30)
    corpo = resposta.json() if resposta.content else {}
    if resposta.status_code in {400, 401} and corpo.get("error") == "invalid_grant":
        raise AcessoRevogado("Autorização do Mercado Livre expirou ou foi revogada")
    resposta.raise_for_status()
    # Grava o novo refresh token antes de qualquer outra chamada: o anterior
    # já não vale mais.
    store._definir_estado(_CHAVE_REFRESH, corpo["refresh_token"])
    store._definir_estado(_CHAVE_ACESSO, corpo["access_token"])
    store._definir_estado(_CHAVE_EXPIRA, momento + int(corpo.get("expires_in") or 21600))
    # Permissões que o Mercado Livre deu a este token (não é segredo): mostram
    # se a autorização já tem as permissões funcionais novas.
    store._definir_estado(_CHAVE_ESCOPOS, " ".join(str(corpo.get("scope") or "").split())[:4000])
    return corpo["access_token"]


def detalhe_recusa(resposta) -> str:
    """Motivo curto que o Mercado Livre manda junto com o erro (sem dados sensíveis).

    Só campos de diagnóstico do corpo JSON (code, error, message, blocked_by,
    status), cortados em 120 caracteres; nunca o token nem o endereço completo.
    """
    try:
        corpo = resposta.json()
    except ValueError:
        return ""
    if not isinstance(corpo, dict):
        return ""
    partes = [f"{campo}={str(corpo[campo])[:60]}" for campo in ("code", "error", "message", "blocked_by", "status")
              if corpo.get(campo) not in (None, "", [])]
    return seguranca.redigir_segredos("; ".join(partes))[:120]


def _get(caminho, params=None):
    resposta = requests.get(f"{API}{caminho}", params=params, timeout=30,
                            headers={"Authorization": f"Bearer {_access_token()}",
                                     "Accept": "application/json"})
    if resposta.status_code >= 400:
        detalhe = detalhe_recusa(resposta)
        if detalhe:
            # Guarda o primeiro motivo de cada código na rodada (vai no resumo do diagnóstico).
            diagnostico.setdefault(f"motivo_http_{resposta.status_code}", detalhe)
        try:
            resposta.raise_for_status()
        except requests.HTTPError as erro:
            raise requests.HTTPError(f"{erro}{f' ({detalhe})' if detalhe else ''}", response=resposta) from None
    return resposta.json()


def categorias_da_rodada() -> list:
    """Revezamento das categorias configuradas, poucas por rodada."""
    categorias = list(config.MERCADOLIVRE_CATEGORIAS)
    if not categorias:
        return []
    inicio = int(store._estado(_CHAVE_RODIZIO) or 0) % len(categorias)
    escolhidas = [categorias[(inicio + i) % len(categorias)]
                  for i in range(min(config.MERCADOLIVRE_CATEGORIAS_POR_RODADA, len(categorias)))]
    store._definir_estado(_CHAVE_RODIZIO, inicio + len(escolhidas))
    return escolhidas


def eh_link_de_anuncio(url: str) -> bool:
    """Contador de cliques dos patrocinados (click1.mercadolivre.com.br/mclics/...).

    Sem os parâmetros originais ele abre a página inicial, e não o produto."""
    partes = urlsplit(str(url or ""))
    return bool(re.match(r"click\d*\.", partes.hostname or "", re.I)
                or partes.path.lower().startswith("/mclics/"))


def link_afiliado(url: str, canal: str = None) -> str:
    url = seguranca.validar_url_https_em_hosts(url, _HOSTS_PRODUTO, "Produto do Mercado Livre")
    if eh_link_de_anuncio(url):
        raise ValueError("Link de patrocinado do Mercado Livre não abre o produto")
    partes = urlsplit(url)
    parametros = [(c, v) for c, v in parse_qsl(partes.query) if not c.startswith("matt_")]
    parametros += parametros_afiliado()
    return etiqueta_do_canal(
        urlunsplit((partes.scheme, partes.netloc, partes.path, urlencode(parametros), "")), canal)


def etiqueta_do_canal(url: str, canal: str = None) -> str:
    """Troca só o matt_word pela etiqueta do canal; matt_tool e o resto ficam."""
    etiqueta = config.MERCADOLIVRE_ETIQUETAS_CANAIS.get(str(canal or ""))
    partes = urlsplit(url)
    parametros = parse_qsl(partes.query, keep_blank_values=True)
    if not etiqueta or not any(c == "matt_tool" for c, _ in parametros):
        return url
    parametros = [(c, etiqueta if c == "matt_word" else v) for c, v in parametros]
    if not any(c == "matt_word" for c, _ in parametros):
        parametros.append(("matt_word", etiqueta))
    return urlunsplit((partes.scheme, partes.netloc, partes.path, urlencode(parametros), partes.fragment))


def _imagem(dados) -> str:
    """Primeira foto válida: secure_url, url da 1ª foto, depois a miniatura."""
    fotos = [f for f in (dados.get("pictures") or []) if isinstance(f, dict)]
    candidatas = [fotos[0].get("secure_url"), fotos[0].get("url")] if fotos else []
    candidatas.append(dados.get("thumbnail"))
    # /items/bulk pode vir só com o id da foto: monta o endereço do mlstatic.
    for foto_id in ([f.get("id") for f in fotos[:1]] + [dados.get("thumbnail_id")]):
        if re.fullmatch(r"[\w-]{6,80}", str(foto_id or "")):
            candidatas.append(f"https://http2.mlstatic.com/D_NQ_NP_{foto_id}-O.webp")
    for url in candidatas:
        try:
            return seguranca.validar_url_https_em_hosts(str(url or "").replace("http://", "https://"),
                                                        _HOSTS_IMAGEM, "Imagem do Mercado Livre")
        except ValueError:
            continue
    raise ValueError("Imagem do Mercado Livre invalida ou insegura")


def _oferta(identificador, titulo, preco, original, url, imagem, posicao) -> dict:
    preco, original = float(preco or 0), float(original or 0)
    desconto = round((1 - preco / original) * 100) if original > preco > 0 else 0
    return {
        "fonte": "Mercado Livre", "oferta_id": f"mercadolivre_{identificador}",
        "productName": " ".join(str(titulo or "").split()), "price": preco,
        "precoOriginal": original or None, "priceDiscountRate": desconto,
        # Sem o vendedor real, "Mercado Livre" como loja faria todos os mais
        # vendidos dividirem o limite diário por loja; vazio fica fora dele.
        "ratingStar": None, "sales": None, "shopName": "",
        "imageUrl": imagem, "productUrl": link_afiliado(url), "comissao": None,
        "_ml_mais_vendido": posicao,
    }


def _fim_promocao(item_id, preco):
    """Quando termina o preço promocional atual do anúncio (epoch), se houver."""
    if not item_id:
        return None
    # O fim da promoção costuma ser visível só para o vendedor (403 para
    # afiliados). Depois de uma recusa, para de perguntar por 7 dias.
    if int(store._estado(_CHAVE_PRAZO_BLOQUEADO) or 0) > time.time():
        return None
    try:
        precos = (_get(f"/items/{item_id}/prices") or {}).get("prices") or []
    except (requests.RequestException, ValueError) as erro:
        _anotar(f"prazo_{_motivo(erro)}")
        if getattr(getattr(erro, "response", None), "status_code", None) in {401, 403}:
            store._definir_estado(_CHAVE_PRAZO_BLOQUEADO, int(time.time()) + 7 * 86400)
        return None
    for entrada in precos:
        fim = (entrada.get("conditions") or {}).get("end_time")
        if not fim or abs(float(entrada.get("amount") or 0) - float(preco or 0)) > 0.01:
            continue
        try:
            momento = datetime.fromisoformat(str(fim).replace("Z", "+00:00")).timestamp()
        except ValueError:
            continue
        if momento > time.time():
            _anotar("com_prazo")
            return int(momento)
    return None


def _produto_catalogo(produto_id, posicao):
    dados = _get(f"/products/{produto_id}")
    vencedor = dados.get("buy_box_winner") or {}
    preco, original = vencedor.get("price"), vencedor.get("original_price")
    if not preco:
        # Campos que o catálogo devolve sem vencedor (só nomes, para achar outro
        # caminho até o preço quando /products/<id>/items for recusado).
        diagnostico.setdefault("produto_campos", ",".join(sorted(map(str, dados)))[:300])
        # Sem vencedor da compra: o preço vem dos anúncios que vendem o produto.
        anuncios = (_get(f"/products/{produto_id}/items", {"limit": 5}) or {}).get("results") or []
        validos = [a for a in anuncios if a.get("price")]
        if not validos:
            _anotar("produto_sem_preco")
            return None
        melhor = min(validos, key=lambda a: float(a["price"]))
        preco, original = melhor["price"], melhor.get("original_price")
        vencedor = melhor
        _anotar("produto_preco_por_anuncio")
    url = dados.get("permalink") or f"https://www.mercadolivre.com.br/p/{produto_id}"
    oferta = _oferta(produto_id, dados.get("name"), preco, original, url, _imagem(dados), posicao)
    if original and float(original) > float(preco):
        fim = _fim_promocao(vencedor.get("item_id") or vencedor.get("id"), preco)
        if fim:
            oferta["expira_em"] = fim
    return oferta


def _lote(ids) -> list:
    """Anúncios pela leitura em lote (/items/bulk, até 20 por vez).

    Cada elemento vem como {"id", "status_code", "body"}; os recusados (403,
    404...) entram como None, para quem chama contar.
    """
    itens = []
    for bloco in _get("/items/bulk", {"ids": ",".join(ids[:20])}) or []:
        if not isinstance(bloco, dict):
            itens.append(None)
            continue
        if "body" not in bloco:
            itens.append(bloco)
            continue
        status = int(bloco.get("status_code") or bloco.get("code") or 200)
        if status != 200:
            _anotar(f"lote_http_{status}")
        itens.append(bloco["body"] if status == 200 and isinstance(bloco["body"], dict) else None)
    return itens


def _itens(ids, posicoes):
    if not ids:
        return []
    resultado = []
    for item in _lote(ids):
        if not isinstance(item, dict) or item.get("status") not in (None, "active"):
            _anotar("item_inativo")
            continue
        if item.get("condition") not in (None, "new"):
            _anotar("item_usado")
            continue
        try:
            oferta = _oferta(item["id"], item.get("title"), item.get("price"),
                             item.get("original_price"), item.get("permalink"),
                             _imagem(item), posicoes.get(item["id"]))
        except (ValueError, KeyError, TypeError) as erro:
            # Um anúncio com foto ou link fora do padrão sai sozinho, sem
            # derrubar o resto do lote.
            _anotar("item_descartado")
            diagnostico.setdefault("motivo_item_descartado", f"{type(erro).__name__}: {erro}"[:120])
            diagnostico.setdefault("campos_item_descartado", ",".join(sorted(map(str, item)))[:300])
            continue
        if item.get("original_price") and float(item["original_price"]) > float(item.get("price") or 0):
            fim = _fim_promocao(item["id"], item.get("price"))
            if fim:
                oferta["expira_em"] = fim
        resultado.append(oferta)
    return resultado


def buscar_mais_vendidos() -> list:
    """Mais vendidos das categorias da rodada, só com preço e foto válidos."""
    diagnostico.clear()
    ofertas = []
    for categoria in categorias_da_rodada():
        try:
            destaques = _get(f"/highlights/MLB/category/{categoria}").get("content") or []
        except (requests.RequestException, ValueError) as erro:
            _anotar(f"destaques_{_motivo(erro)}")
            continue
        _anotar("destaques", len(destaques))
        itens, posicoes = [], {}
        for entrada in destaques:
            identificador, tipo = str(entrada.get("id") or ""), entrada.get("type")
            posicao = entrada.get("position")
            if tipo == "ITEM":
                itens.append(identificador)
                posicoes[identificador] = posicao
                continue
            if tipo != "PRODUCT":
                _anotar(f"tipo_{tipo}")
                continue
            try:
                oferta = _produto_catalogo(identificador, posicao)
                if oferta:
                    ofertas.append(oferta)
            except (requests.RequestException, ValueError, KeyError) as erro:
                _anotar(f"produto_{_motivo(erro)}")
        try:
            ofertas += _itens(itens, posicoes)
        except (requests.RequestException, ValueError, KeyError) as erro:
            _anotar(f"itens_{_motivo(erro)}")
            diagnostico.setdefault("motivo_itens", seguranca.redigir_segredos(
                f"{type(erro).__name__}: {erro}")[:120])
    validas = [o for o in ofertas if o["productName"] and o["price"] > 0]
    _anotar("ofertas", len(validas))
    recusas = diagnostico.get("produto_http_403", 0)
    if not validas and recusas >= 10 and recusas * 2 > diagnostico.get("destaques", 0):
        store._definir_estado(_CHAVE_BUSCA_PAUSADA, int(time.time()) + _PAUSA_BUSCA)
    return validas


def busca_pausada() -> bool:
    """O Mercado Livre recusou (403) quase todos os produtos: nova tentativa só em 24 h.

    Vale para a busca automática de cada rodada; a campanha pedida à mão tenta sempre.
    """
    return int(store._estado(_CHAVE_BUSCA_PAUSADA) or 0) > time.time()


def _escopos_resumidos() -> str:
    """Escopos do token sem os genéricos (urn:global:admin...), que enchem a linha."""
    todos = str(store._estado(_CHAVE_ESCOPOS) or "").split()
    if not todos:
        return "desconhecido"
    proprios = [e for e in todos if not e.startswith("urn:global:admin:")]
    return f"{len(todos)} no total; fora os genéricos: {' '.join(proprios) or 'nenhum'}"


def resumo_diagnostico() -> str:
    texto = ", ".join(f"{chave}={valor}" if not str(chave).startswith("motivo_") else f"{chave}: [{valor}]"
                      for chave, valor in sorted(diagnostico.items())) or "vazio"
    if "motivo_http_403" in diagnostico:
        texto += f", escopos_ml: [{_escopos_resumidos()}]"
    return texto


def consultar(ids) -> dict:
    """Preço atual pela API, pelo mesmo caminho da busca (catálogo ou anúncio)."""
    resultado = {}
    for oferta_id in ids:
        identificador = str(oferta_id).removeprefix("mercadolivre_")
        try:
            oferta = _produto_catalogo(identificador, None)
            if oferta:
                resultado[oferta_id] = oferta
                continue
        except (requests.RequestException, ValueError, KeyError):
            pass
        try:
            for oferta in _itens([identificador], {}):
                resultado[oferta_id] = oferta
        except (requests.RequestException, ValueError, KeyError):
            continue
    return resultado


def _categoria(categoria_id):
    if not categoria_id:
        return None
    try:
        return (_get(f"/categories/{categoria_id}") or {}).get("name") or None
    except (requests.RequestException, ValueError):
        return None


def _item_em_lote(identificador):
    """Anúncio pela leitura em lote (/items/bulk); None se também não vier."""
    for item in _lote([identificador]):
        if isinstance(item, dict) and str(item.get("id") or "").upper() == identificador:
            return item
    return None


def ler_monitorado(identificador, tipo=None, com_categoria=False):
    """Leitura de um produto do monitor de preços pela API oficial.

    Devolve preço, preço antigo exibido, disponibilidade e dados do produto, ou
    None quando o produto não existe mais. Erros de rede sobem para quem chamou.
    """
    identificador = str(identificador or "").upper()
    if tipo != "anuncio":
        try:
            dados = _get(f"/products/{identificador}")
        except requests.HTTPError as erro:
            if getattr(erro.response, "status_code", None) != 404 or tipo == "catalogo":
                raise
            dados = None
        if dados:
            vencedor = dados.get("buy_box_winner") or {}
            if not vencedor.get("price"):
                anuncios = (_get(f"/products/{identificador}/items", {"limit": 5}) or {}).get("results") or []
                validos = [a for a in anuncios if a.get("price")]
                vencedor = min(validos, key=lambda a: float(a["price"])) if validos else {}
            try:
                imagem = _imagem(dados)
            except ValueError:
                imagem = None
            return {
                "nome": " ".join(str(dados.get("name") or "").split()) or None,
                "preco": float(vencedor.get("price") or 0) or None,
                "preco_antigo": float(vencedor.get("original_price") or 0) or None,
                "disponivel": bool(vencedor.get("price")),
                "imagem": imagem,
                "url": dados.get("permalink") or f"https://www.mercadolivre.com.br/p/{identificador}",
                "categoria": _categoria(dados.get("category_id")) if com_categoria else None,
            }
    try:
        item = _get(f"/items/{identificador}")
    except requests.HTTPError as erro:
        status = getattr(erro.response, "status_code", None)
        if status == 404:
            return None
        if status != 403:
            raise
        # Alguns anúncios respondem 403 no /items/<id>, mas saem na leitura em
        # lote (a mesma que a busca de ofertas usa).
        item = _item_em_lote(identificador)
        if item is None:
            raise
    disponivel = item.get("status") == "active" and int(item.get("available_quantity") or 0) > 0
    try:
        imagem = _imagem(item)
    except ValueError:
        imagem = None
    return {
        "nome": " ".join(str(item.get("title") or "").split()) or None,
        "preco": float(item.get("price") or 0) or None,
        "preco_antigo": float(item.get("original_price") or 0) or None,
        "disponivel": disponivel,
        "imagem": imagem,
        "url": item.get("permalink"),
        "categoria": _categoria(item.get("category_id")) if com_categoria else None,
    }
