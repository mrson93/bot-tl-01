"""Mini gráfico do preço dia a dia, embaixo da foto nas artes das ofertas.

Só entra quando conta a mesma história do post: preço de hoje 5% ou mais abaixo
do normal (a mediana dos dias anotados) e mais barato que quase todos esses
dias. Se o produto já custou isso por semanas, a oferta sai como sempre saiu.
"""
import datetime

from PIL import Image, ImageDraw

import config
import design
import store
import telegram_poster as fmt

ABAIXO = 0.95        # do preço normal
MAIS_CARO = 1.05     # dia que custava ao menos 5% mais que hoje
MAIORIA = 0.80       # parte dos dias anotados que precisa ter sido mais cara
ALTURA = 200
_COLUNA = 135        # à direita, para "normal" e "hoje"
_LETRA = 30
_TRACO = 5
_CURVA = "#A1A1A6"
_ESCALA = 4          # desenha maior e reduz: o Pillow não suaviza linhas
_MESES = "jan fev mar abr mai jun jul ago set out nov dez".split()


def dados(oferta, agora=None):
    """{"dias": [(data, preço)], "hoje", "preco", "normal"}, ou None sem gráfico."""
    if not config.GRAFICO_PRECO_ATIVO or not oferta.get("oferta_id"):
        return None
    # Preço que depende de Prime ou de cupom não se compara com o dos outros dias.
    if (oferta.get("exclusivoPrime") or oferta.get("precoComCupom")
            or str(oferta.get("cupom") or "").strip()):
        return None
    preco = design._numero(oferta.get("price"))
    mediana, observados, _ = fmt._historico_numeros(oferta)
    if preco <= 0 or observados < fmt._MIN_DIAS_MEDIANA or preco > mediana * ABAIXO:
        return None
    dias = store.serie_precos(oferta.get("fonte"), oferta["oferta_id"], agora)
    resumo = store.resumo_precos(dias, agora)
    if not resumo or resumo["dias_observados"] < fmt._MIN_DIAS_MEDIANA or preco > resumo["mediana"] * ABAIXO:
        return None
    if sum(valor >= preco * MAIS_CARO for _, valor in dias) < MAIORIA * len(dias):
        return None
    return {"dias": dias, "hoje": store.dia_de(agora), "preco": preco,
            "normal": resumo["mediana"], "resumo": resumo}


def _desde(dia: datetime.date) -> str:
    return f"Desde {'1º' if dia.day == 1 else dia.day} de {_MESES[dia.month - 1]}"


def desenhar(canvas, topo, grafico, margem):
    """Linha em degraus (o preço de um dia vale até o próximo anotado) e o ponto de hoje."""
    draw, letra = ImageDraw.Draw(canvas), design.fonte(_LETRA, "inter")
    dias, normal, preco = grafico["dias"], grafico["normal"], grafico["preco"]
    pontos = dias + [(grafico["hoje"], preco)]
    x0, fim, base = margem, canvas.width - margem - _COLUNA, topo + ALTURA - _LETRA - 22
    valores = [valor for _, valor in pontos] + [normal]
    # Faixa mínima de 30% do preço normal: queda pequena não pode parecer enorme.
    vao = max(max(valores) - min(valores), normal * 0.30)
    piso, total = (max(valores) + min(valores) - vao) / 2, (pontos[-1][0] - pontos[0][0]).days

    def lugar(dia, valor):
        x = x0 + (dia - pontos[0][0]).days / max(1, total) * (fim - x0 - 14)
        return x, base - 10 - (valor - piso) / vao * (base - topo - 20)

    folga = 20
    camada = Image.new("RGBA", (canvas.width * _ESCALA, (base - topo + 2 * folga) * _ESCALA), (255, 255, 255, 0))
    traco = ImageDraw.Draw(camada)

    def ampliar(x, y):
        return x * _ESCALA, (y - topo + folga) * _ESCALA

    def bola(centro, raio, cor):
        x, y = centro
        traco.ellipse((x - raio, y - raio, x + raio, y + raio), fill=cor)

    altura_normal, x = lugar(pontos[0][0], normal)[1], x0
    while x < fim + 4:
        traco.line([ampliar(x, altura_normal), ampliar(min(x + 12, fim + 4), altura_normal)],
                   fill=design.CINZA_TEXTO, width=3 * _ESCALA)
        x += 20
    caminho = []
    for i, (dia, valor) in enumerate(pontos):
        if i:
            caminho.append(ampliar(*lugar(dia, pontos[i - 1][1])))
        caminho.append(ampliar(*lugar(dia, valor)))
    traco.line(caminho, fill=_CURVA, width=_TRACO * _ESCALA)
    for canto in caminho:
        bola(canto, _TRACO * _ESCALA / 2, _CURVA)
    bola(caminho[-1], 16 * _ESCALA, design.BRANCO)
    bola(caminho[-1], 11 * _ESCALA, design.TINTA)
    camada = camada.resize((canvas.width, base - topo + 2 * folga), Image.Resampling.LANCZOS)
    canvas.paste(camada, (0, topo - folga), camada)

    # Os dois nomes ao lado das linhas, afastados quando os preços são próximos.
    y_normal, y_hoje, vao_nomes = altura_normal, lugar(*pontos[-1])[1], _LETRA * 1.4
    if y_hoje - y_normal < vao_nomes:
        meio = (y_normal + y_hoje) / 2
        y_normal, y_hoje = meio - vao_nomes / 2, meio + vao_nomes / 2
    ajuste = _LETRA * 0.35
    design.escrever_junto(draw, fim + 26, y_normal + ajuste, "normal", letra, design.CINZA_TEXTO, -0.01)
    design.escrever_junto(draw, fim + 26, y_hoje + ajuste, "hoje", design.fonte(_LETRA, "inter_semi"),
                          design.TINTA, -0.01)
    design.escrever_junto(draw, x0, base + _LETRA + 14, _desde(dias[0][0]),
                          design.fonte(design.TEXTO_MINIMO, "inter"), design.CINZA_TEXTO, -0.01)
