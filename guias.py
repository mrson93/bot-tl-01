"""Guias de compra automáticos para o blog (um por dia, por rodízio de pautas).

Cada pauta corresponde a uma busca real ("melhor air fryer até R$ 600") e tem
endereço fixo no site: quando volta no rodízio, a mesma página é atualizada com
preços e produtos atuais, em vez de criar páginas novas e rasas todo dia.

Os produtos vêm das APIs oficiais de afiliados (Shopee e AliExpress) e do
catálogo do site (que também tem Amazon e Mercado Livre). Nada é inventado: o
texto usa apenas preço, avaliação, vendas, loja e características que constam
no anúncio, e a página diz quando a loja não informa nota ou vendas.
"""
import math
import re
import time
import unicodedata
from datetime import datetime
from urllib.parse import quote
from zoneinfo import ZoneInfo

import requests

import aliexpress
import config
import desempenho
import seguranca
import shopee
import site_publisher
import store

FUSO = ZoneInfo("America/Sao_Paulo")
# Só com a Shopee ativa, exigir 4 deixou o blog sem guia novo por dias.
MIN_PRODUTOS = 3
MAX_PRODUTOS = 5
MAX_POR_FONTE = 3              # as outras vagas ficam para outra loja, se houver
CATALOGO_DIAS = 3              # preço do catálogo lido há mais que isso não entra

# Pautas de busca. "termos": ao menos um precisa estar no título;
# "excluir": acessórios e peças que não são o produto comparado.
PAUTAS = [
    {"slug": "melhor-air-fryer-ate-600-reais", "genero": "f", "busca": "air fryer", "nome": "air fryer",
     "plural": "air fryers", "preco_max": 600, "termos": ["air fryer", "airfryer", "fritadeira eletrica"],
     # Abaixo de 3 litros é porção individual: não serve de "melhor até R$ 600".
     "litros_min": 3,
     "buscas_extras": ["fritadeira eletrica air fryer 4l", "air fryer mondial"],
     "excluir": ["forma", "papel", "forro", "cesto", "tapete", "acessorio", "kit acessorios"],
     "criterios": ["Capacidade útil do cesto (em litros) para o tamanho da família",
                   "Potência e faixa de temperatura",
                   "Facilidade de limpeza, revestimento antiaderente e voltagem"]},
    {"slug": "melhor-fone-bluetooth-ate-200-reais", "genero": "m", "busca": "fone bluetooth", "nome": "fone bluetooth",
     "plural": "fones bluetooth", "preco_max": 200, "termos": ["fone", "headphone", "earbud", "headset"],
     "buscas_extras": ["fone de ouvido bluetooth sem fio"],
     "excluir": ["capa", "case para", "estojo para", "almofada", "espuma", "suporte", "cabo"],
     "criterios": ["Formato (intra-auricular, over-ear) e conforto",
                   "Versão do Bluetooth, cancelamento de ruído e microfone",
                   "Autonomia da bateria e resistência à água"]},
    {"slug": "melhor-power-bank-ate-150-reais", "genero": "m", "busca": "power bank", "nome": "power bank",
     "plural": "power banks", "preco_max": 150, "termos": ["power bank", "powerbank", "carregador portatil", "bateria portatil"],
     "excluir": ["capa", "case", "bolsa", "suporte", "cabo para"],
     "criterios": ["Capacidade em mAh e quantas cargas ela rende",
                   "Potência de saída e carregamento rápido (PD/QC)",
                   "Número de portas, peso e proteções elétricas"]},
    {"slug": "melhor-smartwatch-ate-300-reais", "genero": "m", "busca": "smartwatch", "nome": "smartwatch",
     "plural": "smartwatches", "preco_max": 300, "termos": ["smartwatch", "relogio inteligente"],
     "excluir": ["pulseira", "capa", "case", "pelicula", "carregador", "suporte"],
     "criterios": ["Compatibilidade com Android e iPhone",
                   "Sensores (frequência cardíaca, oxigenação, GPS)",
                   "Autonomia e resistência à água"]},
    {"slug": "melhor-caixa-de-som-bluetooth-ate-300-reais", "genero": "f", "busca": "caixa de som bluetooth",
     "nome": "caixa de som bluetooth", "plural": "caixas de som bluetooth", "preco_max": 300,
     "termos": ["caixa de som", "speaker"], "excluir": ["capa", "case", "suporte", "bolsa"],
     "criterios": ["Potência (W) e qualidade sonora",
                   "Autonomia da bateria e conexões",
                   "Resistência à água e portabilidade"]},
    {"slug": "melhor-aspirador-vertical-ate-500-reais", "genero": "m", "busca": "aspirador de po vertical",
     "nome": "aspirador vertical", "plural": "aspiradores verticais", "preco_max": 500,
     "termos": ["aspirador"], "excluir": ["filtro", "bico", "mangueira", "saco para", "peca", "refil"],
     "criterios": ["Potência de sucção e tipo de filtro",
                   "Capacidade do reservatório e acessórios",
                   "Com fio ou bateria: alcance e autonomia"]},
    {"slug": "melhor-cafeteira-ate-400-reais", "genero": "f", "busca": "cafeteira", "nome": "cafeteira",
     "plural": "cafeteiras", "preco_max": 400, "termos": ["cafeteira"],
     "excluir": ["filtro", "capsula", "jarra", "capa", "suporte", "refil"],
     "criterios": ["Tipo de café (filtro, expresso, cápsula) e pressão",
                   "Capacidade e custo dos insumos",
                   "Facilidade de limpeza e voltagem"]},
    {"slug": "melhor-ventilador-ate-300-reais", "genero": "m", "busca": "ventilador", "nome": "ventilador",
     "plural": "ventiladores", "preco_max": 300, "termos": ["ventilador"],
     "excluir": ["capa", "helice", "motor", "grade", "peca"],
     "criterios": ["Diâmetro, vazão e número de velocidades",
                   "Nível de ruído", "Consumo de energia, voltagem e segurança"]},
    {"slug": "melhor-parafusadeira-ate-400-reais", "genero": "f", "busca": "parafusadeira", "nome": "parafusadeira",
     "plural": "parafusadeiras", "preco_max": 400, "termos": ["parafusadeira"],
     "excluir": ["broca", "bit", "bateria para", "carregador para", "maleta para"],
     "criterios": ["Torque e controle de velocidade",
                   "Voltagem e tipo de bateria", "Acessórios inclusos e mandril"]},
    {"slug": "melhor-panela-eletrica-de-pressao-ate-500-reais", "genero": "f", "busca": "panela de pressao eletrica",
     "nome": "panela de pressão elétrica", "plural": "panelas de pressão elétricas", "preco_max": 500,
     "termos": ["panela de pressao eletrica", "panela eletrica"],
     "excluir": ["tampa", "anel", "vedacao", "valvula", "organizador"],
     "criterios": ["Capacidade em litros", "Funções programadas e potência",
                   "Segurança (travas e válvulas) e revestimento"]},
    {"slug": "melhor-mouse-gamer-ate-150-reais", "genero": "m", "busca": "mouse gamer", "nome": "mouse gamer",
     "plural": "mouses gamer", "preco_max": 150, "termos": ["mouse"],
     "excluir": ["mousepad", "mouse pad", "pes para", "grip para", "bungee"],
     "criterios": ["Sensor e DPI máximo", "Com fio ou sem fio e taxa de resposta",
                   "Formato, peso e botões programáveis"]},
    {"slug": "melhor-teclado-mecanico-ate-300-reais", "genero": "m", "busca": "teclado mecanico", "nome": "teclado mecânico",
     "plural": "teclados mecânicos", "preco_max": 300, "termos": ["teclado mecanico"],
     "excluir": ["keycap", "switch avulso", "capa", "apoio para"],
     "criterios": ["Tipo de switch e sensação de digitação",
                   "Tamanho (full, TKL, 60%) e layout ABNT2",
                   "Conexão, iluminação e construção"]},
    {"slug": "melhor-mixer-ate-200-reais", "genero": "m", "busca": "mixer", "nome": "mixer",
     "plural": "mixers", "preco_max": 200, "termos": ["mixer"],
     "excluir": ["copo para", "lamina", "faca para"],
     "criterios": ["Potência e número de velocidades", "Acessórios inclusos (copo, batedor, picador)", "Material da haste e facilidade de limpeza"]},
    {"slug": "melhor-liquidificador-ate-300-reais", "genero": "m", "busca": "liquidificador", "nome": "liquidificador",
     "plural": "liquidificadores", "preco_max": 300, "termos": ["liquidificador"],
     "excluir": ["copo para", "jarra para", "lamina", "faca para"],
     "criterios": ["Potência e número de velocidades", "Capacidade e material do copo", "Filtro, função pulsar e voltagem"]},
    {"slug": "melhor-garrafa-termica-ate-150-reais", "genero": "f", "busca": "garrafa termica", "nome": "garrafa térmica",
     "plural": "garrafas térmicas", "preco_max": 150, "termos": ["garrafa termica"],
     "excluir": ["tampa para", "alca para"],
     "criterios": ["Capacidade e tempo que mantém a temperatura", "Material (inox, parede dupla) e vedação", "Peso e facilidade de limpeza"]},
    {"slug": "melhor-mochila-para-notebook-ate-200-reais", "genero": "f", "busca": "mochila para notebook", "nome": "mochila para notebook",
     "plural": "mochilas para notebook", "preco_max": 200, "termos": ["mochila"],
     "excluir": ["chaveiro", "capa de chuva"],
     "criterios": ["Tamanho do compartimento acolchoado (polegadas)", "Material e resistência à água", "Alças, peso e compartimentos extras"]},
    {"slug": "melhor-secador-de-cabelo-ate-250-reais", "genero": "m", "busca": "secador de cabelo", "nome": "secador de cabelo",
     "plural": "secadores de cabelo", "preco_max": 250, "termos": ["secador de cabelo", "secador"],
     "excluir": ["bico para", "difusor para"],
     "criterios": ["Potência (W) e temperaturas", "Íons/cerâmica e jato frio", "Peso, cabo e voltagem"]},
    {"slug": "melhor-chapinha-ate-200-reais", "genero": "f", "busca": "prancha alisadora", "nome": "chapinha",
     "plural": "chapinhas", "preco_max": 200, "termos": ["chapinha", "prancha alisadora", "prancha de cabelo"],
     "excluir": ["protetor termico"],
     "criterios": ["Temperatura máxima e controle", "Material das placas (cerâmica, titânio)", "Largura das placas e voltagem"]},
    {"slug": "melhor-escova-de-dentes-eletrica-ate-200-reais", "genero": "f", "busca": "escova de dentes eletrica", "nome": "escova de dentes elétrica",
     "plural": "escovas de dentes elétricas", "preco_max": 200, "termos": ["escova de dentes eletrica", "escova eletrica"],
     "excluir": ["refil", "cabeca", "cabecas"],
     "criterios": ["Tipo (sônica ou rotativa) e modos", "Bateria e carregamento", "Preço e disponibilidade dos refis"]},
    {"slug": "melhor-balanca-de-cozinha-ate-80-reais", "genero": "f", "busca": "balanca de cozinha digital", "nome": "balança de cozinha",
     "plural": "balanças de cozinha", "preco_max": 80, "termos": ["balanca de cozinha", "balanca digital de cozinha", "balanca para cozinha"],
     "excluir": ["pilha", "bateria para"],
     "criterios": ["Capacidade máxima e precisão (g)", "Função tara e unidades", "Alimentação (pilha ou USB) e limpeza"]},
    {"slug": "melhor-balanca-de-bioimpedancia-ate-200-reais", "genero": "f", "busca": "balanca bioimpedancia", "nome": "balança de bioimpedância",
     "plural": "balanças de bioimpedância", "preco_max": 200, "termos": ["balanca de bioimpedancia", "balanca bioimpedancia", "balanca corporal"],
     "excluir": ["pilha", "bateria para"],
     "criterios": ["Medidas disponíveis (gordura, água, massa muscular)", "Aplicativo e número de usuários", "Capacidade máxima e precisão"]},
    {"slug": "melhor-umidificador-de-ar-ate-200-reais", "genero": "m", "busca": "umidificador de ar", "nome": "umidificador de ar",
     "plural": "umidificadores de ar", "preco_max": 200, "termos": ["umidificador"],
     "excluir": ["essencia", "refil", "filtro para"],
     "criterios": ["Capacidade do reservatório e autonomia", "Tipo (ultrassônico) e nível de ruído", "Área coberta, timer e desligamento automático"]},
    {"slug": "melhor-luminaria-de-mesa-ate-150-reais", "genero": "f", "busca": "luminaria de mesa led", "nome": "luminária de mesa",
     "plural": "luminárias de mesa", "preco_max": 150, "termos": ["luminaria"],
     "excluir": ["lampada para", "cupula"],
     "criterios": ["Intensidade e temperatura de cor ajustáveis", "Haste articulável e base", "Alimentação e consumo"]},
    {"slug": "melhor-webcam-ate-250-reais", "genero": "f", "busca": "webcam full hd", "nome": "webcam",
     "plural": "webcams", "preco_max": 250, "termos": ["webcam"],
     "excluir": ["suporte para", "capa para"],
     "criterios": ["Resolução e taxa de quadros", "Microfone e foco automático", "Compatibilidade e fixação no monitor"]},
    {"slug": "melhor-headset-gamer-ate-250-reais", "genero": "m", "busca": "headset gamer", "nome": "headset gamer",
     "plural": "headsets gamer", "preco_max": 250, "termos": ["headset"],
     "excluir": ["almofada", "espuma", "suporte para"],
     "criterios": ["Conforto das almofadas e peso", "Microfone e som surround", "Conexão (P2, USB, sem fio) e compatibilidade"]},
    {"slug": "melhor-controle-para-pc-ate-200-reais", "genero": "m", "busca": "controle gamer pc", "nome": "controle para PC",
     "plural": "controles para PC", "preco_max": 200, "termos": ["controle", "gamepad", "joystick"],
     "excluir": ["grip", "case para", "controle remoto"],
     "criterios": ["Compatibilidade (PC, celular, consoles)", "Com fio ou sem fio e bateria", "Ergonomia e vibração"]},
    {"slug": "melhor-ssd-ate-300-reais", "genero": "m", "busca": "ssd", "nome": "SSD",
     "plural": "SSDs", "preco_max": 300, "termos": ["ssd"],
     "excluir": ["case para", "gaveta", "adaptador", "dissipador"],
     "criterios": ["Capacidade e interface (SATA ou NVMe)", "Velocidade de leitura e gravação", "Garantia e TBW (durabilidade)"]},
    {"slug": "melhor-roteador-wifi-ate-300-reais", "genero": "m", "busca": "roteador wifi", "nome": "roteador Wi-Fi",
     "plural": "roteadores Wi-Fi", "preco_max": 300, "termos": ["roteador"],
     "excluir": ["antena para", "fonte para"],
     "criterios": ["Padrão (Wi-Fi 5 ou 6) e bandas", "Número de antenas e portas", "Alcance, mesh e controle pelo app"]},
    {"slug": "melhor-carregador-turbo-ate-100-reais", "genero": "m", "busca": "carregador turbo usb c", "nome": "carregador turbo",
     "plural": "carregadores turbo", "preco_max": 100, "termos": ["carregador"],
     "excluir": ["cabo", "portatil", "veicular"],
     "criterios": ["Potência (W) e protocolos (PD, QC)", "Número e tipo de portas", "Certificação Anatel e proteções"]},
    {"slug": "melhor-kit-de-ferramentas-ate-200-reais", "genero": "m", "busca": "kit de ferramentas", "nome": "kit de ferramentas",
     "plural": "kits de ferramentas", "preco_max": 200, "termos": ["kit de ferramentas", "jogo de ferramentas", "maleta de ferramentas"],
     "excluir": ["organizador"],
     "criterios": ["Quantidade e tipo de peças", "Material (aço cromo-vanádio)", "Maleta e garantia"]},
    {"slug": "melhor-tapete-de-yoga-ate-100-reais", "genero": "m", "busca": "tapete de yoga", "nome": "tapete de yoga",
     "plural": "tapetes de yoga", "preco_max": 100, "termos": ["tapete de yoga", "tapete yoga", "colchonete"],
     "excluir": [],
     "criterios": ["Espessura e densidade", "Material antiderrapante", "Tamanho e alça para transporte"]},
]

_UNIDADES = [
    ("Capacidade", r"(\d{3,6})\s?mah\b", lambda m: f"{int(m.group(1)):,} mAh".replace(",", ".")),
    ("Capacidade", r"(\d{1,2}(?:[.,]\d{1,2})?)\s?(?:l|litros?)\b",
     lambda m: f"{m.group(1).replace('.', ',')} L"),
    ("Potência", r"(\d{2,5})\s?w\b", lambda m: f"{m.group(1)} W"),
    ("Armazenamento", r"(\d{2,4})\s?(gb|tb)\b", lambda m: f"{m.group(1)} {m.group(2).upper()}"),
    ("Tela", r"(\d{1,2}(?:[.,]\d)?)\s?(?:\"|''|polegadas|pol)\b",
     lambda m: f"{m.group(1).replace('.', ',')}\""),
    ("Bluetooth", r"bluetooth\s?(\d\.\d)", lambda m: f"versão {m.group(1)}"),
    ("DPI", r"(\d{3,5})\s?dpi\b", lambda m: f"{int(m.group(1)):,} DPI".replace(",", ".")),
    ("Voltagem", r"\b(bivolt|110\s?v|127\s?v|220\s?v)\b",
     lambda m: m.group(1).replace(" ", "").upper().replace("BIVOLT", "Bivolt")),
]


def _normalizar(texto) -> str:
    base = unicodedata.normalize("NFKD", str(texto or ""))
    base = "".join(c for c in base if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9.,\"]+", " ", base).strip()


def _contem(texto: str, termo: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(_normalizar(termo))}(?![a-z0-9])", texto) is not None


def extrair_ficha(titulo: str) -> dict:
    """Características que o próprio título declara (nunca supostas)."""
    texto = _normalizar(titulo)
    ficha = {}
    for rotulo, padrao, formatar in _UNIDADES:
        if rotulo in ficha:
            continue
        achado = re.search(padrao, texto)
        if achado:
            ficha[rotulo] = formatar(achado)
    # "220V/127V" é anúncio com as duas versões: mostrar só a primeira engana.
    junto = re.sub(r"(?<!\d)(110|127)\s+(?=(?:ou |e )?220\s?v)", r"\1v ", texto)   # "127/220V"
    volts = sorted(set(re.findall(r"(?<!\d)(110|127|220)\s?v(?![a-z])", junto)), key=int)
    if len(volts) > 1 and ficha.get("Voltagem") != "Bivolt":
        ficha["Voltagem"] = f"{' ou '.join(f'{v}V' for v in volts)} (escolha no anúncio)"
    return ficha


def _litros(titulo):
    achado = re.search(r"(?<![\d.,])(\d{1,2}(?:[.,]\d{1,2})?)\s?(?:l|litros?)(?![a-z])", _normalizar(titulo))
    return float(achado.group(1).replace(",", ".")) if achado else None


def _preco(valor) -> str:
    return f"R$ {float(valor):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _milhar(valor) -> str:
    valor = int(valor or 0)
    if valor >= 1000:
        return f"{valor / 1000:.1f} mil".replace(".", ",").replace(",0 mil", " mil")
    return str(valor)


def _nota(produto) -> float:
    """Nota de 0 a 5. No AliExpress a API dá % de avaliações positivas."""
    try:
        estrelas = float(produto.get("ratingStar") or 0)
    except (TypeError, ValueError):
        estrelas = 0
    if estrelas:
        return estrelas
    positivas = produto.get("positiveFeedbackPercent")
    return float(positivas) / 20 if positivas else 0.0


def _avaliacao_texto(produto) -> str:
    if produto.get("ratingStar"):
        return f"{float(produto['ratingStar']):.1f} de 5".replace(".", ",")
    if produto.get("positiveFeedbackPercent"):
        return f"{float(produto['positiveFeedbackPercent']):.0f}% positivas"
    return "Não informada"


def _vendas(produto) -> int:
    return int(float(produto.get("sales") or 0))


def _vendas_texto(produto) -> str:
    return _milhar(_vendas(produto)) if _vendas(produto) else "Não informadas"


def _pontuacao(produto) -> float:
    vendas = max(0, int(float(produto.get("sales") or 0)))
    desconto = min(60.0, float(produto.get("priceDiscountRate") or 0))
    # Sem nota informada (Amazon e Mercado Livre): conta como o mínimo exigido.
    nota = ((_nota(produto) or 4.5) - 4.0) * 20 + math.log10(vendas + 1) * 8 + desconto * 0.1
    if desempenho.loja_oficial(produto):
        nota += 5
    return nota


# O tipo do produto precisa aparecer no começo do título: "Cabo USB-C ... para
# Power Bank" e "Fone TWS ... com Power Bank" não são power banks.
_POSICAO_MAX_TERMO = 4


# Acessórios e móveis que citam o produto ("Suporte para Air Fryer") valem
# para todas as pautas, além das exclusões específicas de cada uma.
_ACESSORIOS_GERAIS = ("suporte", "nicho", "prateleira", "organizador", "capa", "capinha",
                      "pelicula", "adesivo", "refil", "peca de reposicao", "kit acessorios",
                      "case para", "bolsa para", "tampa para")


def _posicao_palavra(titulo: str, termo: str):
    achado = re.search(rf"(?<![a-z0-9]){re.escape(_normalizar(termo))}(?![a-z0-9])", titulo)
    return len(titulo[:achado.start()].split()) if achado else None


def motivo_rejeicao(produto, pauta):
    titulo = _normalizar(produto.get("productName"))
    try:
        preco = float(produto.get("price") or 0)
    except (TypeError, ValueError):
        return "preco"
    if not pauta["preco_max"] * 0.15 <= preco <= pauta["preco_max"]:
        return "preco"
    # Amazon e Mercado Livre não informam nota nem vendas: do catálogo do site
    # elas entram sem o número (a página avisa); número baixo nunca entra.
    do_catalogo = bool(produto.get("_catalogo"))
    if _nota(produto) < 4.5 and not (do_catalogo and not _nota(produto)):
        return "avaliacao"
    if _vendas(produto) < 50 and not (do_catalogo and not _vendas(produto)):
        return "vendas"
    litros = _litros(produto.get("productName")) if pauta.get("litros_min") else None
    if litros is not None and litros < pauta["litros_min"]:
        return "capacidade"
    posicoes = [p for p in (_posicao_palavra(titulo, termo) for termo in pauta["termos"])
                if p is not None]
    if not posicoes or min(posicoes) >= _POSICAO_MAX_TERMO:
        return "fora_do_tema"
    if any(_contem(titulo, termo) for termo in (*pauta["excluir"], *_ACESSORIOS_GERAIS)):
        return "acessorio"
    if desempenho.parece_replica(produto):
        return "replica"
    if desempenho.parece_modelo_antigo(produto):
        return "modelo_antigo"
    if not produto.get("productUrl") or not str(produto.get("imageUrl") or "").startswith("https://"):
        return "sem_link_ou_imagem"
    return None


def _apto(produto, pauta) -> bool:
    return motivo_rejeicao(produto, pauta) is None


def _do_catalogo(item) -> dict:
    """Oferta do site no formato das lojas. O link é o do site, com o afiliado."""
    return {
        "_catalogo": True, "oferta_id": item["id"], "fonte": item.get("source"),
        "productName": item.get("title"), "price": item.get("price"),
        "ratingStar": item.get("rating"), "sales": item.get("sales"),
        "priceDiscountRate": item.get("discount"), "shopName": item.get("shop"),
        "imageUrl": item.get("image_url"),
        "productUrl": f"{config.SITE_PUBLICO_URL}/go/{quote(str(item['id']), safe='')}",
    }


def buscar_catalogo(pauta, agora=None) -> list:
    """O que o site já acompanha do assunto, de todas as lojas, com preço recente."""
    desde = (agora or time.time()) - CATALOGO_DIAS * 86400
    itens = []
    # Uma consulta por termo: cada uma lê o catálogo inteiro no banco do site.
    for termo in [pauta["busca"]] + list(pauta.get("buscas_extras") or [])[:1]:
        resposta = requests.get(f"{config.SITE_PUBLICO_URL}/api/offers", timeout=20, params={
            "q": termo, "limit": 48, "sort": "recent",
            "min_price": round(pauta["preco_max"] * 0.15), "max_price": pauta["preco_max"]})
        resposta.raise_for_status()
        itens += [_do_catalogo(o) for o in resposta.json().get("offers") or []
                  if o.get("availability") == "active" and float(o.get("last_seen_at") or 0) >= desde]
    return itens


def buscar_candidatos(pauta, falhas=None) -> list:
    """Consulta as lojas oficiais pela busca da pauta (sem depender das redes).

    `falhas`: lista que recebe o nome de cada busca que a loja não respondeu.

    A busca da Shopee mistura muitos acessórios baratos; por isso cada pauta
    pode ter buscas alternativas e lemos duas páginas de cada lista.
    """
    produtos, vistos = [], set()
    falhas = [] if falhas is None else falhas

    def juntar(itens):
        for item in itens:
            if item.get("oferta_id") and item["oferta_id"] not in vistos:
                vistos.add(item["oferta_id"])
                produtos.append(item)

    buscas = [pauta["busca"]] + list(pauta.get("buscas_extras") or [])
    if shopee.esta_configurada() and config.loja_ativa(shopee.NOME):
        for termo in buscas:
            for lista in (0, 2):
                for pagina in (1, 2):
                    try:
                        juntar(shopee._normalizar_produto(n)
                               for n in shopee._buscar_pagina(pagina, lista, termo))
                    except Exception as erro:
                        falhas.append("Shopee")
                        print(f"   ⚠️  Guia: busca Shopee indisponível ({seguranca.redigir_segredos(erro)})")
                        break
    if aliexpress.esta_configurada() and config.loja_ativa(aliexpress.NOME):
        for termo in buscas:
            try:
                juntar(aliexpress._normalizar_produto(p)
                       for p in aliexpress._buscar_pagina(1, termo))
            except Exception as erro:
                falhas.append("AliExpress")
                print(f"   ⚠️  Guia: busca AliExpress indisponível ({seguranca.redigir_segredos(erro)})")
    try:
        juntar(buscar_catalogo(pauta))
    except Exception as erro:
        falhas.append("catálogo")
        print(f"   ⚠️  Guia: catálogo do site indisponível ({seguranca.redigir_segredos(erro)})")
    return produtos


_UNIDADE = re.compile(r"^\d+(?:[.,]\d+)?(?:l|ml|w|h|mah|gb|tb|v|mm|cm|m|g|kg|pcs|pecas|x)$")


def _codigos_modelo(titulo) -> set:
    palavras = re.findall(r"[a-z0-9]+", _normalizar(titulo))
    return {p for p in palavras
            if len(p) >= 3 and re.search(r"[a-z]", p) and re.search(r"\d", p)
            and not _UNIDADE.match(p) and not p.startswith(("usb", "bluetooth"))}


def _mesmo_produto(a, b) -> bool:
    """Mesmo modelo vendido por lojas diferentes: título quase igual, ou mesma
    ficha técnica (capacidade, potência...) com título parecido."""
    semelhanca = desempenho.similaridade_produtos(a, b.get("productName"))
    if semelhanca >= 0.85:
        return True
    # Códigos de modelo (TWS300, BFR38, M25) identificam o produto mesmo quando
    # cada loja escreve o título de um jeito.
    if _codigos_modelo(a.get("productName")) & _codigos_modelo(b.get("productName")):
        return True
    ficha_a, ficha_b = extrair_ficha(a.get("productName")), extrair_ficha(b.get("productName"))
    comuns = [chave for chave in ficha_a if chave in ficha_b and chave != "Voltagem"]
    return (len(comuns) >= 1 and all(ficha_a[c] == ficha_b[c] for c in comuns)
            and semelhanca >= 0.3)


def selecionar(produtos, pauta, limite=MAX_PRODUTOS) -> list:
    """Melhores aptos, sem modelos repetidos, no máximo um por loja e, quando dá,
    de mais de uma plataforma (até MAX_POR_FONTE de cada)."""
    escolhidos, lojas, por_fonte, sobra = [], set(), {}, []
    motivos = {}
    for produto in produtos:
        motivo = motivo_rejeicao(produto, pauta)
        if motivo:
            motivos[motivo] = motivos.get(motivo, 0) + 1
    if produtos:
        detalhe = ", ".join(f"{m}={q}" for m, q in sorted(motivos.items())) or "nenhuma"
        print(f"   Diagnostico guia {pauta['slug']}: recebidos={len(produtos)}; rejeicoes: {detalhe}.")

    def entra(produto):
        loja = str(produto.get("shopName") or "").strip().casefold()
        if loja and loja in lojas:
            return
        # Só barra anúncios praticamente iguais: modelos diferentes da mesma
        # categoria costumam ter títulos parecidos, e é isso que comparamos.
        if any(_mesmo_produto(produto, outro) for outro in escolhidos):
            return
        escolhidos.append(produto)
        if loja:
            lojas.add(loja)
        fonte = produto.get("fonte")
        por_fonte[fonte] = por_fonte.get(fonte, 0) + 1

    aptos = sorted((p for p in produtos if _apto(p, pauta)), key=_pontuacao, reverse=True)
    for produto in aptos:
        if len(escolhidos) >= limite:
            break
        if por_fonte.get(produto.get("fonte"), 0) >= MAX_POR_FONTE:
            sobra.append(produto)
        else:
            entra(produto)
    for produto in sobra:       # sem outra plataforma, completa com a mesma
        if len(escolhidos) >= limite:
            break
        entra(produto)
    return sorted(escolhidos, key=_pontuacao, reverse=True)


def _destaques(produtos) -> dict:
    """Nota e vendas só entre quem informa; sem ninguém, o destaque não existe."""
    com_nota = [p for p in produtos if _nota(p)]
    com_vendas = [p for p in produtos if _vendas(p)]
    return {
        "melhor": max((p for p in com_nota if _vendas(p)), key=_pontuacao, default=None),
        "avaliado": max(com_nota, key=lambda p: (_nota(p), _vendas(p)), default=None),
        "vendido": max(com_vendas, key=_vendas, default=None),
        "barato": min(produtos, key=lambda p: float(p.get("price") or 0)),
    }


def _titulo_curto(produto, limite=80) -> str:
    texto = " ".join(str(produto.get("productName") or "Produto").split())
    return texto if len(texto) <= limite else texto[:limite].rsplit(" ", 1)[0] + "…"


def montar_guia(pauta, produtos, links, agora=None) -> dict:
    """Matéria em markdown + produtos editoriais no formato do painel do site."""
    agora = agora or datetime.now(FUSO)
    data = agora.strftime("%d/%m/%Y")
    d = _destaques(produtos)
    ids = {id(p): f"p{i + 1}" for i, p in enumerate(produtos)}
    fem = pauta.get("genero") == "f"
    o, um, os_, analisados = (("a", "uma", "As", "analisadas") if fem
                              else ("o", "um", "Os", "analisados"))
    # Sem mês no título: a página mostra a data da atualização, e um guia que
    # espera a vez no rodízio não fica com "outubro" no nome em dezembro.
    titulo = f"Melhor {pauta['nome']} até R$ {pauta['preco_max']}: {len(produtos)} opções comparadas"
    fontes = [desempenho.com_artigo("d", f) for f in sorted({str(p["fonte"]) for p in produtos})]
    onde = " e ".join([", ".join(fontes[:-1]), fontes[-1]] if len(fontes) > 1 else fontes)
    resumo = (f"Comparamos {len(produtos)} {pauta['plural']} até R$ {pauta['preco_max']} {onde} "
              f"por preço, avaliação, vendas e ficha do anúncio. Preços consultados em {data}.")

    corpo = [
        f"Procurando {o} melhor {pauta['nome']} até R$ {pauta['preco_max']}? Reunimos opções "
        f"{onde} e comparamos o que cada anúncio informa. Os preços foram consultados em "
        f"{data} e mudam com frequência.",
        "",
        "## Resposta rápida",
        "",
        *([f"- **Melhor equilíbrio entre nota, vendas e preço:** {_titulo_curto(d['melhor'])} "
           f"({_preco(d['melhor']['price'])})."] if d["melhor"] else []),
        *([f"- **Mais bem avaliado:** {_titulo_curto(d['avaliado'])} "
           f"({_avaliacao_texto(d['avaliado'])})."] if d["avaliado"] else []),
        *([f"- **Mais vendido:** {_titulo_curto(d['vendido'])} "
           f"({_vendas_texto(d['vendido'])} vendidos)."] if d["vendido"] else []),
        f"- **Menor preço:** {_titulo_curto(d['barato'])} ({_preco(d['barato']['price'])}).",
        "",
        "## Tabela comparativa",
        "",
        "{{editorial-comparison-table}}",
        "",
        f"## {os_} {len(produtos)} {pauta['plural']} {analisados}",
        "",
    ]
    for posicao, produto in enumerate(produtos, start=1):
        ficha = extrair_ficha(produto.get("productName"))
        selos = [rotulo for chave, rotulo in (("melhor", "melhor equilíbrio"),
                                               ("avaliado", "mais bem avaliado"),
                                               ("vendido", "mais vendido"),
                                               ("barato", "menor preço"))
                 if d[chave] is produto]
        corpo += [f"### {posicao}. {_titulo_curto(produto, 90)}", "",
                  f"{{{{product:{ids[id(produto)]}}}}}", ""]
        if selos:
            corpo.append(f"Destaque desta seleção: **{', '.join(selos)}**.")
            corpo.append("")
        corpo.append(f"- **Preço consultado:** {_preco(produto['price'])} em {data}.")
        corpo.append(f"- **Avaliação dos compradores:** {_avaliacao_texto(produto)}.")
        corpo.append(f"- **Vendas informadas pela loja:** {_vendas_texto(produto)}.")
        for rotulo, valor in ficha.items():
            corpo.append(f"- **{rotulo}:** {valor} (segundo o anúncio).")
        if not ficha:
            corpo.append("- O anúncio não detalha a ficha técnica no título; confirme "
                         "medidas e especificações na página da loja.")
        corpo.append("")
    # O site troca a marca pelos preços de agora do catálogo (some se não houver).
    corpo += ["{{ofertas-do-tema}}", "", f"## Como escolher {um} {pauta['nome']}", ""]
    corpo += [f"- **{criterio}.**" for criterio in pauta["criterios"]]
    corpo += ["- **Reputação da loja e garantia:** prefira lojas oficiais ou bem avaliadas "
              "e confira a política de troca.", "",
              "## Perguntas frequentes", "",
              f"### Qual {o} melhor {pauta['nome']} até R$ {pauta['preco_max']}?", "",
              (f"Nesta atualização, o melhor equilíbrio entre avaliação, vendas e preço foi "
               f"{_titulo_curto(d['melhor'])}. " if d["melhor"] else
               f"Nesta atualização, o menor preço foi {_titulo_curto(d['barato'])}. ")
              + "A escolha certa depende do seu uso: compare os critérios acima na tabela.", "",
              "### Os preços deste guia são definitivos?", "",
              f"Não. Os valores foram consultados em {data} e podem mudar a qualquer momento. "
              "Confira o preço final, o frete e os cupons na página da loja.", "",
              "## Como montamos este guia", "",
              "Selecionamos produtos dentro da faixa de preço e sem indícios de réplica de marca. "
              "Quando a loja informa os números, exigimos avaliação de pelo menos 4,5 de 5 e pelo "
              "menos 50 vendas. Amazon e Mercado Livre nem sempre nos informam nota e vendas: nesses "
              "casos escrevemos isso na tabela. Não fazemos teste físico: as características vêm do anúncio "
              "e devem ser confirmadas na loja. Os links são de afiliado e podem gerar comissão "
              "para o Tá Barato, sem custo extra para você. Este guia é atualizado "
              "periodicamente com novos preços.", ""]

    produtos_site = []
    for produto in produtos:
        ficha = {"Avaliação": _avaliacao_texto(produto),
                 "Vendidos": _vendas_texto(produto)}
        ficha.update(extrair_ficha(produto.get("productName")))
        if produto.get("shopName"):
            ficha["Loja"] = str(produto["shopName"])[:60]
        loja = produto.get("fonte") or "Loja"
        rotulo = f"Ver {desempenho.com_artigo('n', loja)}"
        produtos_site.append({
            "id": ids[id(produto)], "name": _titulo_curto(produto, 170),
            "summary": " · ".join(filter(None, [
                _avaliacao_texto(produto) if _nota(produto) else "",
                f"{_vendas_texto(produto)} vendidos" if _vendas(produto) else ""]))
            or "A loja não nos informa nota nem vendas deste anúncio.",
            "image_url": produto["imageUrl"], "price_label": _preco(produto["price"]),
            "price_checked_at": int(agora.timestamp()), "specs": ficha,
            "links": [{"store": {"Amazon": "amazon", "Mercado Livre": "mercado-livre"}.get(loja, "outro"),
                       "label": rotulo,
                       "affiliate_url": links[id(produto)]}],
        })
    return {
        "topic": pauta["slug"], "slug": pauta["slug"], "title": titulo[:180],
        "excerpt": resumo[:320], "body_markdown": "\n".join(corpo),
        "cover_image_url": produtos[0]["imageUrl"],
        "category": "Guia de compra", "meta_title": titulo[:70],
        "meta_description": resumo[:170], "status": config.BLOG_GUIAS_STATUS,
        "products": produtos_site,
    }


def _gerar_link(produto) -> str:
    if produto.get("_catalogo"):
        return produto["productUrl"]
    fonte = aliexpress if produto.get("fonte") == "AliExpress" else shopee
    tracking = (config.ALIEXPRESS_SITE_TRACKING_ID if fonte is aliexpress
                else config.SITE_TRACKING_ID)
    return fonte.gerar_link(produto["productUrl"], tracking, ["guia"])


# Suba quando a seleção mudar de forma relevante: guias publicados com uma
# versão anterior são refeitos antes de qualquer pauta nova.
VERSAO_SELECAO = 6
HORAS_APOS_FALHA = 3           # busca que falhou: tenta outro guia e volta depois


def _desatualizado(pauta) -> bool:
    publicado = store._estado(f"guia_atualizado:{pauta['slug']}")
    versao = store._estado(f"guia_versao:{pauta['slug']}")
    return bool(publicado) and str(versao) != str(VERSAO_SELECAO)


def proxima_pauta(agora=None):
    """Guias de versão antiga primeiro; depois inéditos; depois os mais antigos."""
    momento = int(agora or time.time())
    def idade(pauta):
        return int(store._estado(f"guia_atualizado:{pauta['slug']}") or 0)
    pautas = [p for p in PAUTAS if momento - int(store._estado(f"guia_falha:{p['slug']}") or 0)
              >= HORAS_APOS_FALHA * 3600]
    revisar = [p for p in pautas if _desatualizado(p)]
    if revisar:
        return min(revisar, key=idade)
    candidatas = [p for p in pautas if momento - idade(p) >= 5 * 86400]
    return min(candidatas, key=idade) if candidatas else None


def arquivar(pauta) -> None:
    """Tira do ar um guia que não pode mais ser montado com qualidade."""
    resposta = requests.post(
        site_publisher._api_path("/api/editorial-guides"),
        headers={"Authorization": f"Bearer {config.SITE_API_TOKEN}"},
        json={"topic": pauta["slug"], "status": "archived"},
        timeout=30, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(f"Site recusou arquivar o guia ({resposta.status_code})")


def publicar(guia) -> dict:
    resposta = requests.post(
        site_publisher._api_path("/api/editorial-guides"),
        headers={"Authorization": f"Bearer {config.SITE_API_TOKEN}"},
        json=guia, timeout=30, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        raise RuntimeError(f"Site recusou o guia ({resposta.status_code})")
    return resposta.json() or {}


def gerar_guia_do_dia(agora=None) -> bool:
    """No máximo um guia por dia; nunca interrompe a rodada de ofertas."""
    agora = agora or datetime.now(FUSO)
    chave_dia = f"guia_dia:{agora.date().isoformat()}:v{VERSAO_SELECAO}"
    if (not config.BLOG_GUIAS_AUTOMATICOS or not site_publisher.esta_configurado()
            or agora.hour < config.BLOG_GUIAS_HORA
            or store._estado(chave_dia) == "publicado"):
        return False
    tentadas = 0
    while tentadas < 3:
        pauta = proxima_pauta(agora.timestamp())
        if not pauta:
            return False
        tentadas += 1
        reparo = _desatualizado(pauta)
        try:
            falhas = []
            produtos = selecionar(buscar_candidatos(pauta, falhas), pauta)
            if len(produtos) < MIN_PRODUTOS and falhas:
                # Loja sem responder não é falta de produto: o guia fica como está
                # (em 27/12/2026 dois saíram do ar sem a Shopee ter respondido).
                store._definir_estado(f"guia_falha:{pauta['slug']}", int(agora.timestamp()))
                print(f"📝 Guia '{pauta['slug']}' adiado: busca com falha ({', '.join(sorted(set(falhas)))}).")
                return False
            if len(produtos) < MIN_PRODUTOS:
                print(f"📝 Guia '{pauta['slug']}' adiado: só {len(produtos)} produto(s) aptos.")
                if reparo:
                    # Melhor sem página do que com uma seleção que não é do tema.
                    try:
                        arquivar(pauta)
                        print(f"📝 Guia antigo '{pauta['slug']}' arquivado até haver produtos aptos.")
                    except Exception as erro:
                        print(f"   ⚠️  Não foi possível arquivar '{pauta['slug']}': "
                              f"{seguranca.redigir_segredos(erro)}")
                # Tentada com a seleção atual: não deve voltar como "desatualizada".
                store._definir_estado(f"guia_versao:{pauta['slug']}", VERSAO_SELECAO)
                # Volta ao fim da fila para não travar o rodízio.
                store._definir_estado(f"guia_atualizado:{pauta['slug']}", int(agora.timestamp()))
                continue
            links = {id(p): _gerar_link(p) for p in produtos}
            resultado = publicar(montar_guia(pauta, produtos, links, agora))
            store._definir_estado(f"guia_atualizado:{pauta['slug']}", int(agora.timestamp()))
            store._definir_estado(f"guia_versao:{pauta['slug']}", VERSAO_SELECAO)
            # A trava diária conta só guias novos publicados. Reparos de guias
            # antigos e tentativas sem produtos aptos não ocupam a vaga do dia.
            if not reparo:
                store._definir_estado(chave_dia, "publicado")
            endereco = f"{config.SITE_PUBLICO_URL}/blog/{resultado.get('slug') or pauta['slug']}"
            print(f"📝 Guia publicado: {endereco}")
            return True
        except Exception as erro:
            print(f"⚠️ Guia do blog adiado: {seguranca.redigir_segredos(erro)}")
            return False
    return False
