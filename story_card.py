"""Gera o cartão vertical usado nos Stories de ofertas."""
from io import BytesIO
from urllib.parse import urlsplit, urlunsplit

import requests
from PIL import Image, ImageDraw, ImageOps

import config
import design
import seguranca
import telegram_poster as fmt


LARGURA = 1080
ALTURA = 1920
MAX_DOWNLOAD = 5_000_000


def _fonte(tamanho, negrito=False):
    """Compatibilidade: a Barlow das regras de design."""
    return design.fonte(tamanho, "forte" if negrito else "regular")


def _quebrar_completo(draw, texto, fonte, largura):
    """Quebra todo o texto sem omitir palavras nem acrescentar reticências."""
    return design.quebrar(draw, texto, fonte, largura)


# Zona segura do Story: o Instagram cobre o topo (barra de progresso e nome
# do perfil) e a base (caixa de resposta). Nada importante fora dela.
ZONA_TOPO = 230
ZONA_FIM = 1650
PAINEL_ALTURA = 250
FOTO_MINIMA = 520


def _ajustar_titulo(draw, texto, largura=960, altura=300):
    """Maior fonte que comporta o título completo (sem reticências)."""
    linhas, fonte = design.ajustar(
        draw, texto, largura, altura, (52, 48, 44, 40, 36, 33, 30, 28), max_linhas=6)
    return linhas, fonte, design.entrelinha(fonte)


def _altura_preco(oferta):
    return design.altura_preco(oferta, 124)


def _layout(draw, oferta, titulo):
    """Posições de baixo pra cima: painel do link, preço, título e foto."""
    painel_topo = ZONA_FIM - PAINEL_ALTURA
    preco_topo = painel_topo - 40 - _altura_preco(oferta)
    foto_topo = 380
    espaco_titulo = preco_topo - 32 - (foto_topo + FOTO_MINIMA + 36)
    linhas, fonte, _ = _ajustar_titulo(draw, titulo, altura=espaco_titulo)
    titulo_topo = preco_topo - 32 - design.altura_bloco(linhas, fonte)
    return {
        "foto": (design.MARGEM, foto_topo, LARGURA - design.MARGEM, titulo_topo - 36),
        "linhas": linhas, "titulo_fonte": fonte, "titulo_topo": titulo_topo,
        "preco_topo": preco_topo, "painel_topo": painel_topo, "painel_fim": ZONA_FIM,
    }


def _baixar_imagem(url):
    if not url:
        return None
    try:
        url = seguranca.validar_url_https_em_hosts(
            url, config.IMAGEM_HOSTS_PERMITIDOS, "URL da imagem do produto"
        )
        url = seguranca.validar_url_https_publica(
            url, "URL da imagem do produto", resolver=True
        )
        resposta = requests.get(
            url, stream=True, timeout=15, allow_redirects=False,
            headers={"User-Agent": "CanalTaBarato/1.0"},
        )
        try:
            if not 200 <= resposta.status_code < 300:
                return None
            if not str(resposta.headers.get("Content-Type") or "").lower().startswith("image/"):
                return None
            tamanho = int(resposta.headers.get("Content-Length") or 0)
            if tamanho > MAX_DOWNLOAD:
                return None
            partes, total = [], 0
            for parte in resposta.iter_content(64 * 1024):
                total += len(parte)
                if total > MAX_DOWNLOAD:
                    return None
                partes.append(parte)
        finally:
            resposta.close()
        imagem = Image.open(BytesIO(b"".join(partes)))
        imagem.load()
        return ImageOps.exif_transpose(imagem).convert("RGB")
    except (OSError, ValueError, requests.RequestException):
        return None


def _preco(valor):
    return design.preco_texto(valor)


def _link_exibivel(link):
    """Mostra o atalho no domínio principal, sem protocolo ou www."""
    partes = urlsplit(link)
    host = partes.netloc.removeprefix("www.")
    # O redirecionador vive em go.*, mas o site encaminha o mesmo código na
    # raiz. Isso economiza caracteres importantes em uma imagem de Story.
    if host == "go.canaltabarato.com.br" and not partes.query and not partes.fragment:
        host = "canaltabarato.com.br"
    return urlunsplit(("", host, partes.path or "/",
                       partes.query, partes.fragment)).lstrip("//")


def _quebrar_link(draw, texto, largura, max_linhas=2):
    """Quebra URL sem inserir caracteres; quem digitar continuará no destino."""
    for tamanho in (48, 44, 40, 36, 32, 30, 28):
        fonte = design.fonte(tamanho, "forte")
        linhas, atual = [], ""
        for caractere in texto:
            if atual and design.largura_texto(draw, atual + caractere, fonte) > largura:
                linhas.append(atual)
                atual = caractere
            else:
                atual += caractere
        if atual:
            linhas.append(atual)
        if len(linhas) <= max_linhas:
            return linhas, fonte
    return linhas, fonte


def gerar(oferta: dict, link: str, direct_ativo=False) -> bytes:
    """Devolve JPEG 9:16 com o endereço rastreado da oferta."""
    link = seguranca.validar_url_https_publica(link, "Link do Story")
    canvas = Image.new("RGB", (LARGURA, ALTURA), design.AMARELO)
    draw = ImageDraw.Draw(canvas)
    design.logo(canvas, ZONA_TOPO + 10, altura=110)

    titulo = design.titulo_legivel(fmt.limpar_titulo(oferta.get("productName") or "Oferta", 0))
    layout = _layout(draw, oferta, titulo)
    produto = _baixar_imagem(oferta.get("imageUrl"))
    design.cartao_foto(canvas, layout["foto"], produto,
                       loja=fmt.nome_plataforma(oferta).upper())
    design.texto_centro(draw, layout["titulo_topo"], layout["linhas"],
                        layout["titulo_fonte"])
    design.bloco_preco(draw, layout["preco_topo"], oferta, tamanho=124)

    topo = layout["painel_topo"]
    draw.rounded_rectangle((design.MARGEM, topo, LARGURA - design.MARGEM, layout["painel_fim"]),
                           radius=design.RAIO, fill=design.BRANCO)
    chamada = "RESPONDA QUERO NO DIRECT" if direct_ativo else "ACESSE A OFERTA"
    y = design.texto_centro(draw, topo + 28, chamada, design.fonte(34, "forte"), design.VERMELHO)
    linhas_link, fonte_link = _quebrar_link(draw, _link_exibivel(link), 900)
    design.texto_centro(draw, y + 20, linhas_link, fonte_link)
    instrucao = "ou digite no navegador" if direct_ativo else "digite no navegador"
    design.texto_centro(draw, layout["painel_fim"] - 50,
                        f"{instrucao} · #ad · preço pode mudar",
                        design.fonte(design.TEXTO_MINIMO, "semi"), design.CINZA)

    return design.jpeg(canvas, 850_000, qualidades=(86, 76, 66))
