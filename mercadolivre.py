"""Ofertas escolhidas na lista publica de recomendacoes do Mercado Livre."""
from html.parser import HTMLParser
import re
import time
from urllib.parse import parse_qs, parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

import requests

import config
import mercadolivre_api
import monitor
import observabilidade
import seguranca
import site_publisher
import store

NOME = "Mercado Livre"
VALIDA_ANTES_PUBLICAR = True
_HOSTS_PAGINA = ("meli.la", "mercadolivre.com.br")
_HOSTS_PRODUTO = ("mercadolivre.com.br",)
_HOSTS_IMAGEM = ("mlstatic.com",)
_MAX_HTML = 3_000_000
_MAX_PAGINAS = 20


# Leitura da rodada reaproveitada na revalidação: evita refazer a busca na
# API (que também avançaria o rodízio de categorias) a cada oferta.
_VALIDADE_LEITURA = 15 * 60
# Mesma chave que monitor.avisar_falha_lista monta para "Mercado Livre (lista manual)".
_CHAVE_FALHA_LISTA = "falha_lista:mercado_livre_(lista_manual)"
_ultima_leitura = {"em": 0.0, "ofertas": None}


def esta_configurada() -> bool:
    return bool(config.MERCADOLIVRE_LIST_URL) or mercadolivre_api.pode_publicar()


def _classes(attrs):
    return set(dict(attrs).get("class", "").split())


def _texto(valor):
    return " ".join(str(valor or "").replace("\xa0", " ").split())


def _preco_por_rotulo(rotulo):
    # A página alterna o rótulo acessível entre português ("151 reais com 50
    # centavos") e espanhol ("Ahora: 151 reales con 50 centavos").
    texto = _texto(rotulo).lower()
    reais = re.search(r"(\d[\d.]*)\s+(?:reais|reales|real)\b", texto)
    if not reais:
        return None
    inteiro = int(reais.group(1).replace(".", ""))
    centavos = re.search(r"(?:com|con)\s+(\d{1,2})\s+centavos?", texto)
    return inteiro + (int(centavos.group(1)) / 100 if centavos else 0)


def _id_produto(url):
    partes = urlsplit(url)
    parametros = parse_qs(partes.query)
    parametros.update(parse_qs(partes.fragment))
    wid = (parametros.get("wid") or [""])[0]
    if re.fullmatch(r"MLB\d+", wid, re.I):
        return wid.upper()
    catalogo = re.search(r"/p/(MLB\d+)", partes.path, re.I)
    if catalogo:
        return catalogo.group(1).upper()
    # Anúncio sem página de catálogo: produto.mercadolivre.com.br/MLB-123-titulo
    anuncio = re.search(r"/(MLB)-?(\d+)", partes.path, re.I)
    return f"MLB{anuncio.group(2)}" if anuncio else None


class _ParserLista(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ofertas = []
        self.card = None
        self.profundidade = 0
        self.campo = None

    def handle_starttag(self, tag, attrs):
        valores = dict(attrs)
        classes = _classes(attrs)
        if tag == "div" and "lists-card" in classes and self.card is None:
            self.card = {}
            prazo = (valores.get("data-deal-end-date")
                     or valores.get("data-promotion-end-date"))
            if prazo:
                self.card["expira_em"] = prazo
            self.profundidade = 1
            return
        if self.card is None:
            return
        prazo = (valores.get("data-deal-end-date")
                 or valores.get("data-promotion-end-date"))
        if prazo:
            self.card["expira_em"] = prazo
        if tag == "div":
            self.profundidade += 1
        if tag == "img" and "poly-component__picture" in classes:
            self.card["imageUrl"] = valores.get("src")
            self.card.setdefault("productName", valores.get("alt"))
        elif tag == "a" and "poly-component__title" in classes:
            self.card["productUrl"] = valores.get("href")
            self.card["productName"] = ""
            self.campo = "productName"
        elif "poly-component__seller" in classes:
            self.campo = "shopName"
        elif "poly-price__disc--pill" in classes:
            self.campo = "discountText"
        elif "poly-reviews__rating" in classes:
            self.campo = "ratingText"
        elif "poly-price__previous" in classes:
            self.card["precoOriginal"] = _preco_por_rotulo(valores.get("aria-label"))
        elif "poly-price__amount" in classes:
            self.card["price"] = _preco_por_rotulo(valores.get("aria-label"))

    def handle_endtag(self, tag):
        if self.card is None:
            return
        if tag in {"a", "span"}:
            self.campo = None
        if tag == "div":
            self.profundidade -= 1
            if self.profundidade == 0:
                self.ofertas.append(self.card)
                self.card = None
                self.campo = None

    def handle_data(self, data):
        if self.card is None or not self.campo:
            return
        self.card[self.campo] = _texto(
            f"{self.card.get(self.campo, '')} {data}"
        )


def _adicionar_marcadores_lista(url_produto, url_lista):
    """Mantém no produto os marcadores oficiais recebidos na vitrine social."""
    produto = urlsplit(url_produto)
    lista = urlsplit(url_lista or "")
    parametros = list(parse_qsl(produto.query, keep_blank_values=True))
    chaves = {chave for chave, _ in parametros}
    for chave, valor in parse_qsl(lista.query, keep_blank_values=True):
        # matt_tool identifica a ferramenta oficial que originou o link. Os
        # demais parâmetros da lista (por exemplo, forceInApp e page) não são
        # atributos do produto e não devem ser copiados.
        if chave == "matt_tool" and chave not in chaves and valor:
            parametros.append((chave, valor))
            chaves.add(chave)
    # O link da lista não traz o matt_word do afiliado; completa com os
    # parâmetros configurados para não perder a atribuição da venda.
    for chave, valor in mercadolivre_api.parametros_afiliado():
        if chave not in chaves:
            parametros.append((chave, valor))
            chaves.add(chave)
    return urlunsplit((produto.scheme, produto.netloc, produto.path,
                       urlencode(parametros), produto.fragment))


def _normalizar(card, url_lista=None):
    url = seguranca.validar_url_https_em_hosts(
        card.get("productUrl"), _HOSTS_PRODUTO, "Link de produto do Mercado Livre"
    )
    url = _adicionar_marcadores_lista(url, url_lista)
    imagem = seguranca.validar_url_https_em_hosts(
        card.get("imageUrl"), _HOSTS_IMAGEM, "Imagem do Mercado Livre"
    )
    produto_id = _id_produto(url)
    preco = float(card.get("price") or 0)
    original = float(card.get("precoOriginal") or 0)
    desconto_texto = re.search(r"(\d+(?:[.,]\d+)?)\s*%", card.get("discountText", ""))
    desconto = float(desconto_texto.group(1).replace(",", ".")) if desconto_texto else 0
    if not desconto and original > preco > 0:
        desconto = round((1 - preco / original) * 100)
    if not produto_id or not preco or not card.get("productName"):
        raise ValueError("Produto incompleto na lista do Mercado Livre")
    vendedor = re.sub(r"^Por\s+", "", _texto(card.get("shopName")), flags=re.I)
    oferta = {
        "fonte": NOME,
        "oferta_id": f"mercadolivre_{produto_id}",
        "productName": _texto(card["productName"]),
        "price": preco,
        "precoOriginal": original or None,
        "priceDiscountRate": desconto,
        "ratingStar": float(card.get("ratingText") or 0) or None,
        "sales": None,
        "shopName": vendedor or NOME,
        "imageUrl": imagem,
        "productUrl": url,
        # A inclusão na lista é a curadoria humana; não depende de métricas que
        # a página pública não fornece, como vendas e comissão estimada.
        "curadoriaManual": True,
        "comissao": None,
    }
    if card.get("expira_em"):
        oferta["expira_em"] = card["expira_em"]
    return oferta


def _baixar_html(url):
    atual = url
    for _ in range(6):
        atual = seguranca.validar_url_https_em_hosts(
            atual, _HOSTS_PAGINA, "Lista do Mercado Livre"
        )
        resposta = requests.get(
            atual, headers={"User-Agent": "CanalTaBarato/1.0"}, timeout=30,
            allow_redirects=False, stream=True,
        )
        try:
            if resposta.status_code in {301, 302, 303, 307, 308}:
                destino = resposta.headers.get("Location")
                if not destino:
                    raise RuntimeError("Mercado Livre redirecionou sem destino")
                atual = urljoin(atual, destino)
                continue
            resposta.raise_for_status()
            tamanho = int(resposta.headers.get("Content-Length") or 0)
            if tamanho > _MAX_HTML:
                raise RuntimeError("Lista do Mercado Livre excedeu o tamanho seguro")
            partes, total = [], 0
            for parte in resposta.iter_content(64 * 1024):
                total += len(parte)
                if total > _MAX_HTML:
                    raise RuntimeError("Lista do Mercado Livre excedeu o tamanho seguro")
                partes.append(parte)
            return b"".join(partes).decode(resposta.encoding or "utf-8", "replace"), atual
        finally:
            resposta.close()
    raise RuntimeError("Lista do Mercado Livre redirecionou vezes demais")


def buscar_ofertas() -> list:
    """Lista manual (curadoria) + mais vendidos da API oficial, quando liberada."""
    ofertas, erro_lista = {}, None
    if config.MERCADOLIVRE_LIST_URL:
        try:
            for oferta in _buscar_lista():
                ofertas[oferta["oferta_id"]] = oferta
            store._definir_estado(_CHAVE_FALHA_LISTA, "normal")
        except Exception as erro:
            erro_lista = erro
    if mercadolivre_api.pode_publicar() and mercadolivre_api.busca_pausada():
        print("   Mercado Livre (API): mais vendidos em pausa de 24 h (acesso recusado pelo ML).")
    elif mercadolivre_api.pode_publicar():
        try:
            mais_vendidos = mercadolivre_api.buscar_mais_vendidos()
            print(f"   Mercado Livre (API): {len(mais_vendidos)} mais vendido(s) nas categorias "
                  f"da rodada ({mercadolivre_api.resumo_diagnostico()}).")
            for oferta in mais_vendidos:
                ofertas.setdefault(oferta["oferta_id"], oferta)
        except mercadolivre_api.AcessoRevogado:
            print("   ⚠️  Mercado Livre (API): autorização expirou; rode scripts/autorizar_mercadolivre.py.")
            observabilidade.evento("fonte_falha", fonte="Mercado Livre API", motivo="autorizacao")
        except Exception as erro:
            print(f"   ⚠️  Mercado Livre (API) indisponível: {seguranca.redigir_segredos(erro)}")
            observabilidade.evento("fonte_falha", fonte="Mercado Livre API", motivo="erro")
    if not ofertas and mercadolivre_api.pode_publicar():
        for oferta in _ofertas_da_extensao():
            ofertas.setdefault(oferta["oferta_id"], oferta)
    if not ofertas and erro_lista:
        raise erro_lista
    if erro_lista:
        # A API sozinha mantém a loja no ar, mas a curadoria manual sumiu:
        # sem este aviso a falha da lista passaria despercebida.
        print("   ⚠️  Lista do Mercado Livre falhou; seguindo só com a API: "
              f"{seguranca.redigir_segredos(erro_lista)}")
        observabilidade.evento("fonte_falha", fonte="Mercado Livre lista",
                               motivo="erro")
        try:
            monitor.avisar_falha_lista(
                "Mercado Livre (lista manual)", erro_lista,
                impacto="Só os mais vendidos da API estão sendo publicados.")
        except Exception as erro_alerta:
            print("   ⚠️  Aviso da lista indisponível: "
                  f"{seguranca.redigir_segredos(erro_alerta)}")
    if not ofertas:
        raise RuntimeError("Nenhuma oferta válida encontrada na lista do Mercado Livre")
    _ultima_leitura.update(em=time.monotonic(), ofertas=[dict(o) for o in ofertas.values()])
    return list(ofertas.values())


PAGINA_CUPONS = "https://www.mercadolivre.com.br/cupons"
_COPIA_CUPONS_MAX_HORAS = 24


def _valor_cupom(cupom):
    """Ordem dos cupons: sem compra mínima primeiro; depois o maior desconto em R$."""
    minimo = cupom.get("min_value")
    return (minimo == 0, float(cupom.get("cap_value") or 0), -float(minimo or 0))


def _lista_confirmada(cupom) -> bool:
    """O link da lista de produtos veio da página, e não do palpite pelo número
    da campanha (que em 27/12/2026 abria vazio nos 5 cupons do resumo)."""
    url = str(cupom.get("products_url") or "")
    return bool(url) and (cupom.get("products_checked") is True
                          or f"/_Container_{cupom.get('id')}?" not in url + "?")


def buscar_cupons() -> list:
    """Cupons públicos de campanha da página de cupons (cópia da extensão).

    A maioria se ativa na conta de quem compra, sem código: o link leva à
    página de cupons com o código de afiliado. Alguns só valem digitando um
    código (ex.: MELIVIP35), que a extensão manda em `code`.
    """
    if not mercadolivre_api.pode_publicar():
        return []
    copia = site_publisher.ler_cupons_mercadolivre()
    if not copia:
        print("   ℹ️  Sem cupons do Mercado Livre no site (extensão ainda não enviou).")
        return []
    capturada, cupons = copia
    idade = (time.time() - capturada) / 3600
    if idade > _COPIA_CUPONS_MAX_HORAS:
        print(f"   ⚠️  Cupons do Mercado Livre no site têm {idade:.0f} h; velhos demais, ignorados.")
        return []
    agora = int(time.time())
    destino = mercadolivre_api.link_afiliado(PAGINA_CUPONS)
    resultado = []
    for cupom in sorted(cupons, key=_valor_cupom, reverse=True):
        titulo = " ".join(str(cupom.get("title") or "").split())
        expira = int(cupom.get("expires_at") or 0) or None
        if not titulo or (expira and expira <= agora):
            continue
        regras = [str(cupom.get(c) or "").strip().rstrip(".") for c in ("min_text", "cap_text")]
        codigo = str(cupom.get("code") or "").strip()
        condicao = " · ".join([r for r in regras if r]
                              + ([] if codigo else ["ative na página de cupons do Mercado Livre"]))
        produtos = None
        if _lista_confirmada(cupom):
            try:
                produtos = mercadolivre_api.link_afiliado(str(cupom["products_url"]))
            except ValueError:
                produtos = None
        resultado.append({
            "produtos": produtos,
            "id": f"mercadolivre_cupom_{cupom.get('id')}",
            "fonte": NOME, "codigo": codigo, "titulo": titulo, "tipo": "code" if codigo else "voucher",
            "condicao": condicao[:220], "destino": destino,
            "ativo_em": int(cupom.get("starts_at") or 0) or None, "expira_em": expira,
            "_fonte_obj": __import__(__name__),
        })
    return resultado


def _avisar_copia(idade_horas):
    try:
        monitor.avisar_copia_mercadolivre(idade_horas)
    except Exception as erro:
        print(f"   ⚠️  Aviso da extensão do Mercado Livre indisponível: {seguranca.redigir_segredos(erro)}")


def _lido_em(item, capturada):
    """Quando a extensão leu o produto (epoch em segundos); sem a hora, a da cópia."""
    try:
        lido = float(item.get("seen_at") or 0)
    except (TypeError, ValueError):
        lido = 0
    if lido > 1e11:  # milissegundos
        lido /= 1000
    return lido or capturada


def _url_do_vendedor(url, item_id):
    """Na página de catálogo (/p/), fixa o anúncio que a lista mostrou.

    Sem isso, o catálogo abre com o vendedor que estiver ganhando naquela hora,
    muitas vezes com outro preço. pdp_filters=item_id:MLB... é o parâmetro que o
    próprio Mercado Livre usa para abrir o catálogo já no anúncio escolhido.
    """
    item_id = str(item_id or "").upper()
    if not url or not re.fullmatch(r"MLB\d+", item_id):
        return url
    partes = urlsplit(url)
    if not re.search(r"/p/MLB\d+", partes.path, re.I):
        return url
    parametros = [(c, v) for c, v in parse_qsl(partes.query, keep_blank_values=True)
                  if c != "pdp_filters"]
    parametros.append(("pdp_filters", f"item_id:{item_id}"))
    return urlunsplit((partes.scheme, partes.netloc, partes.path,
                       urlencode(parametros), partes.fragment))


def _link_direto(url, produto_id):
    """Troca o link de patrocinado pela página do produto no catálogo.

    A página de Ofertas traz os patrocinados com um link que só funciona com os
    parâmetros originais; sem o código do catálogo, a oferta é recusada adiante.
    """
    produto_id = str(produto_id or "").upper()
    if mercadolivre_api.eh_link_de_anuncio(url) and re.fullmatch(r"MLB\d+", produto_id):
        return f"https://www.mercadolivre.com.br/p/{produto_id}"
    return url


def cupom_da_pagina(bruto, preco) -> dict:
    """Cupom de ativar do anúncio ("R$ 183 com Cupom"), ou {} se não servir.

    `preco`: a oferta já com ele; `tira`: quanto ele desconta. Não tem código:
    a pessoa ativa na página do produto."""
    def numero(chave):
        try:
            return max(0.0, float((bruto or {}).get(chave) or 0))
        except (TypeError, ValueError, AttributeError):
            return 0.0
    preco = float(preco or 0)
    com, tira = numero("price"), numero("off")
    # Desconto de menos de 2% não vale a linha; mais de 70% parece leitura errada.
    if com and not preco * 0.3 <= com <= preco * 0.98:
        return {}
    if not com and not preco * 0.02 <= tira <= preco * 0.7:
        return {}
    cupom = {"preco": com} if com else {"tira": tira}
    if not cupom.get("preco") and not cupom.get("tira"):
        return {}
    cupom.update({destino: numero(origem) for origem, destino in
                  (("percent", "percentual"), ("cap", "teto"), ("fixed", "valor")) if numero(origem)})
    return cupom


def _ofertas_da_extensao() -> list:
    """Mais vendidos lidos pela extensão do navegador (cópia no site).

    O Mercado Livre recusa preço de catálogo à API e pede verificação ao
    servidor do bot; a extensão lê a mesma página no navegador do dono do canal.
    """
    try:
        copia = site_publisher.ler_lista_mercadolivre()
    except Exception as erro:
        print(f"   ⚠️  Cópia do Mercado Livre no site indisponível: {seguranca.redigir_segredos(erro)}")
        return []
    if not copia:
        print("   ℹ️  Sem cópia do Mercado Livre no site (extensão ainda não enviou).")
        _avisar_copia(999)
        return []
    capturada, itens = copia
    idade = (time.time() - capturada) / 3600
    if idade > config.MERCADOLIVRE_COPIA_MAX_HORAS:
        print(f"   ⚠️  Cópia do Mercado Livre no site tem {idade:.0f} h; velha demais, ignorada.")
        _avisar_copia(idade)
        return []
    _avisar_copia(None)
    ofertas, descartados, velhos = [], 0, 0
    limite = time.time() - config.MERCADOLIVRE_ITEM_MAX_MINUTOS * 60
    for item in itens:
        if _lido_em(item, capturada) < limite:
            velhos += 1
            continue
        try:
            oferta = mercadolivre_api._oferta(
                item.get("product_id") or item["id"], item.get("title"), item.get("price"),
                item.get("original_price"), _url_do_vendedor(
                    _link_direto(item.get("url"), item.get("product_id")), item.get("id")),
                seguranca.validar_url_https_em_hosts(item.get("image"), ("mlstatic.com",),
                                                     "Imagem do Mercado Livre"),
                item.get("position"))
            # O preço do cartão de mais vendidos é o do Pix quando a página diz.
            oferta["precoNoPix"] = bool(item.get("pix"))
            oferta["_vistoEm"] = _lido_em(item, capturada)
            # "com Cupom" ao lado do preço: ele já conta com um cupom do anúncio.
            oferta["precoComCupom"] = item.get("with_coupon") is True
            # Parcelas sem juros e preço à vista, como o próprio cartão mostra.
            parcelas = item.get("installments") or {}
            try:
                vezes, valor = int(parcelas.get("n") or 0), float(parcelas.get("value") or 0)
                if 2 <= vezes <= 48 and valor > 0:
                    oferta["parcelas"] = {"n": vezes, "valor": valor}
            except (TypeError, ValueError):
                pass
            if item.get("cash") is True and not oferta.get("precoNoPix"):
                oferta["precoAVista"] = True
            # Selo "Loja oficial" lido do cartão pela extensão.
            loja = " ".join(str(item.get("official_store") or "").split())[:60]
            if loja:
                oferta["lojaOficial"] = loja
            cupom = cupom_da_pagina(item.get("coupon"), oferta["price"])
            if cupom:
                oferta["cupomPagina"] = cupom
            ofertas.append(oferta)
        except (KeyError, TypeError, ValueError):
            descartados += 1
    validas = [o for o in ofertas if o["productName"] and o["price"] > 0]
    print(f"   Mercado Livre (extensão): {len(validas)} mais vendido(s) da cópia de "
          f"{int(idade * 60)} min" + (f", {descartados} descartado(s)" if descartados else "")
          + (f", {velhos} lido(s) há mais de {config.MERCADOLIVRE_ITEM_MAX_MINUTOS} min" if velhos else "")
          + ".")
    return validas


def vistas_na_rodada() -> list:
    """Tudo o que esta execução já leu da lista, com a hora em "_vistoEm"."""
    return [dict(oferta) for oferta in _ultima_leitura["ofertas"] or []]


def _leitura_recente():
    if (_ultima_leitura["ofertas"] is not None
            and time.monotonic() - _ultima_leitura["em"] <= _VALIDADE_LEITURA):
        # Cópias: a publicação limpa e regrava a oferta revalidada, e um objeto
        # compartilhado apagaria os dados da própria oferta.
        return [dict(oferta) for oferta in _ultima_leitura["ofertas"]]
    return None


def _buscar_lista() -> list:
    html, url_lista = _baixar_html(config.MERCADOLIVRE_LIST_URL)
    url_lista = seguranca.validar_url_https_em_hosts(
        url_lista, _HOSTS_PRODUTO, "Lista do Mercado Livre"
    )
    base = urlsplit(url_lista)
    parametros = [(chave, valor) for chave, valor in parse_qsl(base.query)
                  if chave != "page"]
    ofertas = {}
    pagina = 1
    while pagina <= _MAX_PAGINAS and len(ofertas) < config.MERCADOLIVRE_FETCH_LIMIT:
        parser = _ParserLista()
        parser.feed(html)
        novos = 0
        for card in parser.ofertas:
            try:
                oferta = _normalizar(card, url_lista)
            except (TypeError, ValueError):
                continue
            if oferta["oferta_id"] not in ofertas:
                ofertas[oferta["oferta_id"]] = oferta
                novos += 1
            if len(ofertas) >= config.MERCADOLIVRE_FETCH_LIMIT:
                break
        # A paginação pode ser criada pelo JavaScript do site e não existir no
        # HTML que o bot recebe. Avançamos até uma página sem produtos novos.
        if not novos or len(ofertas) >= config.MERCADOLIVRE_FETCH_LIMIT:
            break
        pagina += 1
        consulta = urlencode([*parametros, ("page", str(pagina))])
        url_pagina = urlunsplit((base.scheme, base.netloc, base.path,
                               consulta, ""))
        try:
            html, _ = _baixar_html(url_pagina)
        except requests.HTTPError as erro:
            if erro.response is not None and erro.response.status_code == 404:
                break
            raise
    if not ofertas:
        raise RuntimeError("Nenhuma oferta válida encontrada na lista do Mercado Livre")
    return list(ofertas.values())


def consultar_produtos(ids) -> dict:
    """Consulta novamente a lista e devolve somente os produtos ainda vigentes."""
    procurados = {str(item) for item in ids if item}
    if not procurados:
        return {}
    encontrados = {
        oferta["oferta_id"]: oferta
        for oferta in (_leitura_recente() or buscar_ofertas())
        if oferta["oferta_id"] in procurados
    }
    faltando = procurados - set(encontrados)
    if faltando and mercadolivre_api.pode_publicar():
        try:
            encontrados.update(mercadolivre_api.consultar(sorted(faltando)))
        except Exception as erro:
            print(f"   ⚠️  Revalidação pela API do Mercado Livre falhou: {seguranca.redigir_segredos(erro)}")
    return encontrados


def revalidar_oferta(oferta: dict):
    """Obtém preço e disponibilidade atuais imediatamente antes da publicação."""
    oferta_id = str(oferta.get("oferta_id") or "")
    return consultar_produtos([oferta_id]).get(oferta_id)


def gerar_link(url_produto: str, tracking_id: str = None, etiquetas=None) -> str:
    """Preserva o link rastreado do Mercado Livre, com a etiqueta do canal."""
    url = seguranca.validar_url_https_em_hosts(
        url_produto, _HOSTS_PAGINA, "Link afiliado do Mercado Livre"
    )
    if mercadolivre_api.eh_link_de_anuncio(url):
        raise ValueError("Link de patrocinado do Mercado Livre não abre o produto")
    return mercadolivre_api.etiqueta_do_canal(url, tracking_id)
