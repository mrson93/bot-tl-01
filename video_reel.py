"""Monta o vídeo vertical (Reel) de uma oferta: 4 cenas e ffmpeg.

Cenas de 1080×1920 desenhadas com o Pillow, nas fontes e na logo dos Stories:
gancho, foto com zoom lento, preço (média de 30 dias quando medida) e a
chamada com o link. O ffmpeg junta tudo em MP4 H.264 com trilha muda, o
formato que Instagram e Facebook aceitam para Reels.
"""
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

import story_card as card

LARGURA, ALTURA = card.LARGURA, card.ALTURA
FPS = 30
SEGUNDOS_CENA = (2.6, 3.6, 3.4, 3.4)
FADE = 0.3
AMARELO = "#FFC400"
PRETO = "#111111"
VERDE = "#0A7D32"
CINZA = "#666666"
CATEGORIAS_CASA = {"casa", "cozinha"}
GANCHOS_CASA = ("ACHADO DE CASA", "PRA SUA CASA", "OLHA ESSE ACHADO")
GANCHOS = ("CAIU DE PREÇO", "OLHA ESSE PREÇO", "ACHADO DO DIA")


def ganchos(oferta):
    casa = str(oferta.get("categoria") or "").lower() in CATEGORIAS_CASA
    return GANCHOS_CASA if casa else GANCHOS


def gancho(oferta):
    """Frase estável por produto, para o mesmo item não mudar de chamada."""
    opcoes = ganchos(oferta)
    chave = str(oferta.get("oferta_id") or oferta.get("productName") or "")
    return opcoes[sum(ord(c) for c in chave) % len(opcoes)]


def precos(oferta):
    """(rótulo, preço de antes, preço de hoje, % de queda) ou None.

    Prefere a média de 30 dias medida pelo site; sem ela, usa o desconto da
    loja (que já passou pelo filtro de desconto inflado).
    """
    try:
        hoje = float(oferta.get("price") or 0)
    except (TypeError, ValueError):
        return None
    if hoje <= 0:
        return None
    media = oferta.get("_media_30d")
    try:
        media = float(media or 0)
    except (TypeError, ValueError):
        media = 0
    if media > hoje * 1.05:
        return "MÉDIA DE 30 DIAS", media, hoje, round((1 - hoje / media) * 100)
    try:
        desconto = float(oferta.get("priceDiscountRate") or 0)
    except (TypeError, ValueError):
        desconto = 0
    if 5 <= desconto < 95:
        return "ANTES", hoje / (1 - desconto / 100), hoje, round(desconto)
    return None


def _texto_centro(draw, y, texto, fonte, cor=PRETO, largura=980):
    linhas = card._quebrar_completo(draw, texto, fonte, largura)
    altura = fonte.size + 14
    for linha in linhas:
        x0, _, x1, _ = draw.textbbox((0, 0), linha, font=fonte)
        draw.text(((LARGURA - (x1 - x0)) // 2, y), linha, font=fonte, fill=cor)
        y += altura
    return y


def _base(fundo="white"):
    canvas = Image.new("RGB", (LARGURA, ALTURA), fundo)
    draw = ImageDraw.Draw(canvas)
    card._desenhar_logo(canvas, draw)
    return canvas, draw


def _colar_foto(canvas, foto, caixa):
    x0, y0, x1, y1 = caixa
    if foto is None:
        return
    ajustada = ImageOps.contain(foto, (x1 - x0, y1 - y0), Image.Resampling.LANCZOS)
    canvas.paste(ajustada, (x0 + (x1 - x0 - ajustada.width) // 2,
                            y0 + (y1 - y0 - ajustada.height) // 2))


def _titulo_curto(oferta, limite=90):
    titulo = " ".join(str(oferta.get("productName") or "Oferta").split())
    if len(titulo) > limite:
        titulo = titulo[:limite - 1].rsplit(" ", 1)[0].rstrip(" ,.-:") + "…"
    return titulo


def cena_gancho(oferta, foto):
    canvas, draw = _base(AMARELO)
    y = _texto_centro(draw, 300, gancho(oferta), card._fonte(104, True))
    _colar_foto(canvas, foto, (90, max(y + 60, 560), 990, 1700))
    _texto_centro(draw, 1760, "confere o preço", card._fonte(64, True))
    return canvas


def cena_foto(oferta, foto):
    canvas, draw = _base()
    _colar_foto(canvas, foto, (60, 280, 1020, 1380))
    linhas, fonte, entrelinha = card._ajustar_titulo(
        draw, _titulo_curto(oferta), largura=960, altura=330)
    y = 1440
    for linha in linhas:
        x0, _, x1, _ = draw.textbbox((0, 0), linha, font=fonte)
        draw.text(((LARGURA - (x1 - x0)) // 2, y), linha, font=fonte, fill=PRETO)
        y += entrelinha
    return canvas


def cena_preco(oferta, foto):
    canvas, draw = _base()
    _colar_foto(canvas, foto, (240, 280, 840, 820))
    valores = precos(oferta)
    y = 900
    if valores:
        rotulo, antes, hoje, queda = valores
        y = _texto_centro(draw, y, rotulo, card._fonte(54, True), CINZA)
        texto_antes = card._preco(antes)
        fonte_antes = card._fonte(78, True)
        x0, y0, x1, y1 = draw.textbbox((0, 0), texto_antes, font=fonte_antes)
        x = (LARGURA - (x1 - x0)) // 2
        draw.text((x, y), texto_antes, font=fonte_antes, fill=CINZA)
        meio = y + (y1 - y0) // 2 + 10
        draw.line((x - 10, meio, x + (x1 - x0) + 10, meio), fill="#D11", width=8)
        y += 130
        y = _texto_centro(draw, y, "HOJE", card._fonte(58, True))
        y = _texto_centro(draw, y, card._preco(hoje), card._fonte(150, True), VERDE)
        draw.rounded_rectangle((330, y + 20, 750, y + 160), radius=40, fill="#D11")
        _texto_centro(draw, y + 40, f"-{queda}%", card._fonte(88, True), "white")
    else:
        y = _texto_centro(draw, y + 80, "HOJE", card._fonte(58, True))
        _texto_centro(draw, y, card._preco(oferta.get("price")),
                      card._fonte(150, True), VERDE)
    return canvas


def cena_chamada(oferta, link):
    canvas, draw = _base(AMARELO)
    y = _texto_centro(draw, 420, "LINK NO PERFIL", card._fonte(100, True))
    y = _texto_centro(draw, y + 40, "ou digite:", card._fonte(50))
    texto_link = card._link_exibivel(link) if link else ""
    for tamanho in (72, 64, 56, 48, 42, 36):
        fonte_link = card._fonte(tamanho, True)
        if draw.textbbox((0, 0), texto_link, font=fonte_link)[2] <= 920:
            break
    draw.rounded_rectangle((50, y + 30, 1030, y + 70 + fonte_link.size + 40),
                           radius=36, fill="white")
    y = _texto_centro(draw, y + 70, texto_link, fonte_link, largura=940)
    y = _texto_centro(draw, y + 140, "Mais ofertas todo dia no canal",
                      card._fonte(54, True))
    y = _texto_centro(draw, y, "Tá Barato no Telegram", card._fonte(54, True))
    _texto_centro(draw, 1780, f"{oferta.get('fonte') or 'Loja'} · preço pode mudar",
                  card._fonte(38), "#333333")
    return canvas


def cenas(oferta, link, foto):
    return [cena_gancho(oferta, foto), cena_foto(oferta, foto),
            cena_preco(oferta, foto), cena_chamada(oferta, link)]


def ffmpeg_exe():
    caminho = shutil.which("ffmpeg")
    if caminho:
        return caminho
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as erro:
        raise RuntimeError("ffmpeg não encontrado para montar o Reel") from erro


def comando_ffmpeg(exe, arquivos, saida):
    """Uma entrada por cena; zoom lento na cena da foto; fade entre cenas."""
    comando = [exe, "-hide_banner", "-loglevel", "error", "-y"]
    for arquivo, segundos in zip(arquivos, SEGUNDOS_CENA):
        comando += ["-loop", "1", "-framerate", str(FPS), "-t", f"{segundos}",
                    "-i", str(arquivo)]
    comando += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]
    filtros, rotulos = [], []
    for indice, segundos in enumerate(SEGUNDOS_CENA[:len(arquivos)]):
        base = f"[{indice}:v]"
        if indice == 1:
            base += (f"scale={LARGURA * 2}:{ALTURA * 2},"
                     f"zoompan=z='1+0.0007*on':d=1:s={LARGURA}x{ALTURA}:fps={FPS}"
                     ":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)',")
        else:
            base += f"scale={LARGURA}:{ALTURA},"
        base += (f"format=yuv420p,setsar=1,fade=t=in:st=0:d={FADE},"
                 f"fade=t=out:st={segundos - FADE:.2f}:d={FADE}[v{indice}]")
        filtros.append(base)
        rotulos.append(f"[v{indice}]")
    filtros.append("".join(rotulos) + f"concat=n={len(rotulos)}:v=1:a=0[v]")
    total = sum(SEGUNDOS_CENA[:len(arquivos)])
    comando += ["-filter_complex", ";".join(filtros), "-map", "[v]",
                "-map", f"{len(arquivos)}:a", "-t", f"{total}",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                "-pix_fmt", "yuv420p", "-r", str(FPS), "-c:a", "aac", "-b:a", "96k",
                "-movflags", "+faststart", str(saida)]
    return comando


def gerar(oferta: dict, link: str) -> bytes:
    """MP4 vertical de ~13 s; exige foto do produto."""
    foto = card._baixar_imagem(oferta.get("imageUrl"))
    if foto is None:
        raise RuntimeError("Reel sem foto do produto")
    with tempfile.TemporaryDirectory() as pasta:
        pasta = Path(pasta)
        arquivos = []
        for indice, imagem in enumerate(cenas(oferta, link, foto)):
            arquivo = pasta / f"cena{indice}.png"
            imagem.save(arquivo)
            arquivos.append(arquivo)
        saida = pasta / "reel.mp4"
        resultado = subprocess.run(
            comando_ffmpeg(ffmpeg_exe(), arquivos, saida),
            capture_output=True, timeout=180, check=False,
        )
        if resultado.returncode != 0 or not saida.is_file():
            detalhe = (resultado.stderr or b"").decode("utf-8", "replace")[-300:]
            raise RuntimeError(f"ffmpeg não montou o Reel: {detalhe}")
        return saida.read_bytes()
