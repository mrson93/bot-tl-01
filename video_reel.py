"""Monta o vídeo vertical (Reel) de uma oferta: 4 cenas e ffmpeg.

Cenas de 1080×1920 desenhadas com o Pillow nos blocos de design.py:
gancho, foto com zoom lento, preço (média de 30 dias quando medida) e a
chamada com o link. O ffmpeg junta tudo em MP4 H.264 com trilha muda, o
formato que Instagram e Facebook aceitam para Reels.
"""
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

import design
import story_card as card

LARGURA, ALTURA = card.LARGURA, card.ALTURA
FPS = 30
SEGUNDOS_CENA = (2.6, 3.6, 3.4, 3.4)
FADE = 0.3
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

    Mesmo desconto das outras artes (design.queda): média de 30 dias medida
    pelo site, preço normal medido pelo bot ou o desconto não inflado da loja.
    """
    dados = design.queda(oferta)
    if not dados:
        return None
    rotulo = {"média de 30 dias": "MÉDIA DE 30 DIAS", "preço normal": "PREÇO NORMAL"}
    return (rotulo.get(dados["rotulo"], "ANTES"), dados["antes"], dados["hoje"],
            dados["pct"])


# Zona segura do Reel: o Instagram cobre o topo e, embaixo, a legenda e os
# botões. Texto importante fica entre estas alturas.
ZONA_TOPO = 230
ZONA_FIM = 1600


def _base():
    canvas = Image.new("RGB", (LARGURA, ALTURA), design.AMARELO)
    design.logo(canvas, ZONA_TOPO + 10, altura=110)
    return canvas, ImageDraw.Draw(canvas)


def _titulo_curto(oferta, limite=90):
    titulo = design.titulo_legivel(" ".join(str(oferta.get("productName") or "Oferta").split()))
    if len(titulo) > limite:
        titulo = titulo[:limite - 1].rsplit(" ", 1)[0].rstrip(" ,.-:") + "…"
    return titulo


def cena_gancho(oferta, foto):
    canvas, draw = _base()
    y = design.texto_centro(draw, 400, gancho(oferta), design.fonte(116, "forte"))
    design.cartao_foto(canvas, (design.MARGEM, y + 56, LARGURA - design.MARGEM, ZONA_FIM - 130),
                       foto)
    design.texto_centro(draw, ZONA_FIM - 80, "confere o preço »", design.fonte(64, "forte"))
    return canvas


def cena_foto(oferta, foto):
    canvas, draw = _base()
    linhas, fonte = design.ajustar(draw, _titulo_curto(oferta), 960, 200,
                                   (60, 54, 48, 44, 40), max_linhas=3, cortar=True)
    topo_titulo = ZONA_FIM - design.altura_bloco(linhas, fonte)
    design.cartao_foto(canvas, (design.MARGEM, 380, LARGURA - design.MARGEM, topo_titulo - 40),
                       foto, loja=str(oferta.get("fonte") or "").upper() or None)
    design.texto_centro(draw, topo_titulo, linhas, fonte)
    return canvas


def cena_preco(oferta, foto):
    canvas, draw = _base()
    preco_topo = ZONA_FIM - 40 - design.altura_preco(oferta, 150)
    design.cartao_foto(canvas, (design.MARGEM, 380, LARGURA - design.MARGEM, preco_topo - 56),
                       foto)
    design.bloco_preco(draw, preco_topo, oferta, tamanho=150)
    return canvas


def cena_chamada(oferta, link):
    canvas, draw = _base()
    y = design.texto_centro(draw, 480, "Link no perfil", design.fonte(104, "forte"))
    y = design.texto_centro(draw, y + 36, "ou digite:", design.fonte(48, "semi"))
    texto_link = card._link_exibivel(link) if link else ""
    for tamanho in (72, 64, 56, 48, 42, 36):
        fonte_link = design.fonte(tamanho, "forte")
        if design.largura_texto(draw, texto_link, fonte_link) <= 900:
            break
    caixa = (design.MARGEM, y + 32, LARGURA - design.MARGEM, y + 32 + fonte_link.size + 80)
    draw.rounded_rectangle(caixa, radius=design.RAIO, fill=design.BRANCO)
    draw.text((LARGURA // 2, (caixa[1] + caixa[3]) // 2), texto_link, font=fonte_link,
              fill=design.TINTA, anchor="mm")
    y = design.texto_centro(draw, caixa[3] + 120, "Mais ofertas todo dia no Telegram:",
                            design.fonte(46, "semi"))
    design.texto_centro(draw, y + 14, "canal Tá Barato", design.fonte(54, "forte"))
    aviso, fonte_aviso = f"{oferta.get('fonte') or 'Loja'} · preço pode mudar", design.fonte(34, "semi")
    design.texto_centro(draw, ZONA_FIM - 40, aviso, fonte_aviso)
    base = ZONA_FIM - 40 - design._folga_topo(fonte_aviso) + fonte_aviso.getmetrics()[0]
    design.ad(draw, (LARGURA + design.largura_texto(draw, aviso, fonte_aviso)) / 2, base, design.TINTA)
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
