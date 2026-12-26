"""Gera o cartão vertical usado nos Stories de ofertas.

Fundo branco, nome e preço em cima e o produto grande embaixo, na mesma
letra do cartão do feed. O Top 5 usa a mesma tela, com o número em destaque.
"""
from datetime import datetime
from io import BytesIO
from urllib.parse import urlsplit, urlunsplit
from zoneinfo import ZoneInfo

import requests
from PIL import Image, ImageDraw, ImageOps

import config
import design
import seguranca
import telegram_poster as fmt


LARGURA = 1080
ALTURA = 1920
MAX_DOWNLOAD = 5_000_000
ENDERECO = "canaltabarato.com.br"
FUSO = ZoneInfo("America/Sao_Paulo")


# Zona segura do Story: o Instagram cobre o topo (barra de progresso e nome
# do perfil) e a base (caixa de resposta). Nada importante fora dela.
ZONA_TOPO = 230
ZONA_FIM = 1650
MARGEM = 72
UTIL = LARGURA - 2 * MARGEM
APERTO_TITULO = -0.035
APERTO_PRECO = -0.045
APERTO = -0.02
LOJA_BASE = ZONA_TOPO + 80
TITULOS = (80, 74, 68, 62, 56, 50, 46)


def tela():
    canvas = Image.new("RGB", (LARGURA, ALTURA), design.BRANCO)
    return canvas, ImageDraw.Draw(canvas)


def rodape(draw, linhas, aviso, base=ZONA_FIM - 10):
    """Chamada e, embaixo, o aviso em letra menor; devolve o topo do bloco."""
    design.centro_junto(draw, base, aviso, design.fonte(design.TEXTO_MINIMO, "inter"),
                        design.CINZA_TEXTO, -0.01)
    y = base - 52
    for texto, fonte, cor in reversed(linhas):
        design.centro_junto(draw, y, texto, fonte, cor, APERTO)
        y -= round(fonte.size * 1.3)
    return y


def _loja(canvas, draw, base, loja, numero):
    """Logo da loja (ou o nome em cinza), com o número do Top 5 na frente."""
    fonte, logo, meio = design.fonte(42, "inter_semi"), design.logo_loja(loja), base - 15
    raio, vao = (40, 26 if logo else 22) if numero is not None else (0, 0)
    largura = logo.width if logo else design.largura_junta(loja, fonte, -0.01)
    x = (LARGURA - 2 * raio - vao - largura) / 2
    if numero is not None:
        design.bola_numero(canvas, x + raio, meio, raio, numero)
    x += 2 * raio + vao
    if logo:
        canvas.paste(logo, (round(x), meio - logo.height // 2))
    else:
        design.escrever_junto(draw, x, base, loja, fonte, design.CINZA_TEXTO, -0.01)


def _comparacao(draw, base, dados):
    """"média de 30 dias: R$ X" riscado e, em vermelho, quanto está menor."""
    prefixo = "" if dados["rotulo"] == "antes" else f"{dados['rotulo']}: "
    antes, queda = design.preco_texto(dados["antes"]), f"   {dados['pct']}% menor"
    for tamanho in (40, 38, 36, 34, 32, 30, design.TEXTO_MINIMO):
        fonte, forte = design.fonte(tamanho, "inter"), design.fonte(tamanho, "inter_semi")
        total = (design.largura_junta(prefixo + antes, fonte, -0.01)
                 + design.largura_junta(queda, forte, -0.01))
        if total <= UTIL:
            break
    x = (LARGURA - total) / 2
    if prefixo:
        x = design.escrever_junto(draw, x, base, prefixo, fonte, design.CINZA_TEXTO, -0.01)
    fim = design.escrever_junto(draw, x, base, antes, fonte, design.CINZA_TEXTO, -0.01)
    meio = base - round(tamanho * 0.35)
    draw.line((x - 2, meio, fim + 2, meio), fill=design.CINZA_TEXTO, width=3)
    design.escrever_junto(draw, fim, base, queda, forte, design.VERMELHO, -0.01)


def layout(oferta, loja=LOJA_BASE, titulos=TITULOS, folga=64):
    """Linhas de base de cima pra baixo; a foto fica com o espaço que sobra."""
    linhas, fonte = design.ajustar_junto(design.nome_produto(oferta), UTIL,
                                         titulos, "inter_forte", APERTO_TITULO)
    titulo = loja + round(fonte.size * 1.2) + 28
    passo = round(fonte.size * 1.1)
    preco = titulo + passo * (len(linhas) - 1) + round(fonte.size * 0.75) + 104
    dados = design.queda(oferta)
    fim = preco + 74 if dados else preco
    return {"loja": loja, "linhas": linhas, "fonte": fonte, "titulo": titulo, "passo": passo,
            "preco": preco, "dados": dados, "fim": fim, "foto": fim + folga}


def preco_do_story(oferta) -> str:
    """O preço em destaque na arte, já escrito ("R$ 249,99")."""
    dados = design.queda(oferta)
    return design.preco_texto(dados["hoje"] if dados else
                              oferta.get("price") or oferta.get("priceMin"))


def desenhar_oferta(canvas, oferta, foto, fim_foto, numero=None, **medidas):
    """Loja, nome, preço e a foto do produto até `fim_foto`, em qualquer formato."""
    draw, pos = ImageDraw.Draw(canvas), layout(oferta, **medidas)
    _loja(canvas, draw, pos["loja"], fmt.nome_plataforma(oferta), numero)
    y = pos["titulo"]
    for linha in pos["linhas"]:
        design.centro_junto(draw, y, linha, pos["fonte"], design.TINTA, APERTO_TITULO)
        y += pos["passo"]
    dados = pos["dados"]
    design.centro_junto(draw, pos["preco"], preco_do_story(oferta), design.fonte(112, "inter_semi"),
                        design.TINTA, APERTO_PRECO)
    if dados:
        _comparacao(draw, pos["fim"], dados)
    design.foto_solta(canvas, (MARGEM, pos["foto"], LARGURA - MARGEM, fim_foto), foto)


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


def _link_exibivel(link):
    """Mostra o atalho no domínio principal, sem protocolo ou www."""
    partes = urlsplit(link)
    host = partes.netloc.removeprefix("www.")
    # O redirecionador vive em go.*, mas o site encaminha o mesmo código na
    # raiz. Isso economiza caracteres importantes em uma imagem de Story.
    if host == "go.canaltabarato.com.br" and not partes.query and not partes.fragment:
        host = ENDERECO
    return urlunsplit(("", host, partes.path or "/",
                       partes.query, partes.fragment)).lstrip("//")


def _quebrar_link(texto, largura, max_linhas=2):
    """Quebra URL sem inserir caracteres; quem digitar continuará no destino."""
    for tamanho in (48, 44, 40, 36, 32, 30, 28):
        fonte = design.fonte(tamanho, "inter_semi")
        linhas = design.quebrar_junto(texto, fonte, largura, APERTO)
        if len(linhas) <= max_linhas:
            break
    return linhas, fonte


def lido_em(oferta, agora=None):
    """Hora em que o preço foi lido na loja; sem registro, foi nesta rodada."""
    agora = (agora or datetime.now(FUSO)).astimezone(FUSO)
    lida = float(oferta.get("_lidaEm") or 0)
    return datetime.fromtimestamp(lida, FUSO) if 0 < lida <= agora.timestamp() else agora


def condicao_do_preco(oferta) -> str:
    """O Story não tem legenda: Prime, Pix, app e cupom precisam estar na arte."""
    onde, cupom = fmt.sufixo_preco(oferta).strip(), str(oferta.get("cupom") or "").strip()
    partes = [f"Preço {onde}" if onde else "",
              "Só para membros Prime" if oferta.get("exclusivoPrime") else "",
              f"Cupom {cupom}" if cupom else
              "Resgate o cupom do anúncio" if oferta.get("cupomResgate") else ""]
    return " · ".join(p for p in partes if p)


# Altura da caixa cinza do link, embaixo do produto.
ALTURA_CAIXA = 230


def _com_caixa(oferta, titulo, endereco=None, agora=None) -> bytes:
    """Oferta com a caixa do link: o endereço escrito ou o espaço da figurinha."""
    canvas, draw = tela()
    condicao, linhas = condicao_do_preco(oferta), []
    if condicao:
        textos, fonte = design.ajustar_junto(condicao, UTIL, (44, 40, 36, 32), "inter_semi", APERTO)
        linhas = [(texto, fonte, design.TINTA) for texto in textos]
    # Com a data: o Story fica 24 horas no ar.
    quando = lido_em(oferta, agora).strftime("%d/%m às %Hh%M")
    fim = rodape(draw, linhas, f"#ad · preço de {quando}, pode mudar") - 8
    topo, esquerda = fim - ALTURA_CAIXA, 120
    draw.rounded_rectangle((esquerda, topo, LARGURA - esquerda, fim), radius=48, fill=design.CINZA_FUNDO)
    if endereco:
        design.centro_junto(draw, topo + 80, titulo, design.fonte(38, "inter"),
                            design.CINZA_TEXTO, APERTO)
        # Uma palavra só não quebra: escolhe o tamanho com respiro dos dois lados.
        for tamanho in (68, 64, 62, 60, 58, 56):
            fonte = design.fonte(tamanho, "inter_forte")
            if design.largura_junta(endereco, fonte, APERTO_TITULO) <= LARGURA - 2 * esquerda - 100:
                break
        design.centro_junto(draw, topo + 168, endereco, fonte, design.TINTA, APERTO_TITULO)
    else:
        design.centro_junto(draw, topo + 68, titulo, design.fonte(44, "inter_semi"),
                            design.TINTA, APERTO)
    desenhar_oferta(canvas, oferta, _baixar_imagem(oferta.get("imageUrl")), topo - 40)
    return design.jpeg(canvas, 850_000)


def gerar_com_figurinha(oferta: dict, agora=None) -> bytes:
    """JPEG 9:16 da oferta com espaço livre para a figurinha de link do Instagram."""
    return _com_caixa(oferta, "Link do produto", agora=agora)


def gerar(oferta: dict, link: str, direct_ativo=False, numero=None, agora=None) -> bytes:
    """JPEG 9:16 da oferta com o endereço curto ou, sem número, o link inteiro."""
    link = seguranca.validar_url_https_publica(link, "Link do Story")
    if numero is not None:
        titulo = "Digite no navegador" + (" ou responda QUERO" if direct_ativo else "")
        return _com_caixa(oferta, titulo, f"{ENDERECO}/{numero}", agora)
    canvas, draw = tela()
    linhas_link, fonte_link = _quebrar_link(_link_exibivel(link), UTIL)
    chamada = [(linha, fonte_link, design.TINTA) for linha in linhas_link]
    if direct_ativo:
        chamada.insert(0, ("Responda QUERO no Direct", design.fonte(44, "inter_semi"), design.TINTA))
    instrucao = "ou digite no navegador" if direct_ativo else "digite no navegador"
    topo = rodape(draw, chamada, f"{instrucao} · #ad · preço pode mudar")
    desenhar_oferta(canvas, oferta, _baixar_imagem(oferta.get("imageUrl")), topo - 30)
    return design.jpeg(canvas, 850_000)
