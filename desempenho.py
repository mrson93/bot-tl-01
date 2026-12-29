"""Classificacao simples e agregacoes comerciais sem dados de compradores."""
import re
import unicodedata


_PALAVRAS_FRACAS = {
    "a", "as", "com", "da", "das", "de", "do", "dos", "e", "em", "para",
    "por", "um", "uma", "kit", "novo", "original", "produto", "oferta",
}


_REGRAS = (
    ("livros", (
     "Uma leitura para entrar na sua lista 📚",
     "Mais uma opção para sua próxima leitura 📚",
     "Pra reservar um tempo para ler 📚",
     "Um achado para quem gosta de livros 📚",
     "Uma opção para renovar a lista de leitura 📚",
     "Pra quem está escolhendo o próximo livro 📚",
     "Uma leitura que pode ganhar espaço na estante 📚",
     "Um convite para uma pausa com um livro 📚",
     "Para os leitores de plantão 📚",
     "Mais um título para conhecer 📚",
    ), ("livro", "livros", "brochura", "capa dura")),
    ("hidratacao", (
     "Pra bebida continuar na temperatura certa por mais tempo 💧",
     "Uma companhia prática para a rotina de hidratação 💧",
     "Pra ter água por perto do jeito que você gosta 💧",
     "Boa pedida para levar bebida gelada ou quente por mais tempo 💧",
     "Um item simples que faz diferença ao longo do dia 💧",
     "Pra manter sua bebida pronta entre um compromisso e outro 💧",
     "Hidratação mais prática para casa, trabalho ou passeio 💧",
     "Pra não depender de bebida morna no meio do caminho 💧",
     "Uma escolha útil para quem lembra de beber mais água 💧",
     "Pra acompanhar a rotina sem abrir mão da bebida na temperatura certa 💧",
    ),
     ("garrafa termica", "copo termico", "squeeze", "caneca termica")),
    ("cozinha", (
     "Um achado pra facilitar a rotina na cozinha 🍳",
     "Pra deixar o preparo das refeições mais prático 🍳",
     "Uma ajuda bem-vinda para quem gosta de cozinha organizada 🍳",
     "Daqueles itens que tornam a rotina na cozinha mais leve 🍳",
     "Pra ganhar tempo na hora de preparar ou guardar a comida 🍳",
     "Uma escolha útil para a cozinha do dia a dia 🍳",
     "Pra facilitar desde o café até o jantar 🍳",
     "Bom pra quem adora uma cozinha funcional 🍳",
     "Um detalhe prático que pode salvar o almoço 🍳",
     "Pra deixar cada etapa da cozinha um pouco mais simples 🍳",
    ),
     ("panela", "frigideira", "cozinha", "air fryer", "liquidificador",
      "cafeteira", "garrafa", "copo", "pote", "faca", "talher",
      "chaleira", "sanduicheira", "batedeira", "micro ondas", "microondas",
      "cooktop", "fogao", "geladeira", "cervejeira", "espremedor", "omeleteira",
      "taca", "jarra", "faqueiro", "utensilio", "escorredor", "travessa",
      "tabua de corte", "forma de gelo", "talheres", "cortador", "marmita", "assadeira", "mixer", "processador de alimentos",
      "airfryer", "fritadeira", "pipoqueira", "panificadora", "pano de prato",
      "panos de prato", "picador", "descascador", "azeiteiro", "waffle", "louca",
      "jogo americano", "colher", "colheres")),
    ("ferramentas", (
     "Boa pra resolver pequenos reparos sem improviso 🔧",
     "Pra ter uma solução à mão quando algo precisar de ajuste 🔧",
     "Daquelas ferramentas que valem ter em casa 🔧",
     "Boa para deixar a caixa de ferramentas mais completa 🔧",
     "Pra encarar pequenos consertos com mais tranquilidade 🔧",
     "Um reforço prático para reparos do dia a dia 🔧",
     "Pra não ficar na mão quando surgir aquele ajuste rápido 🔧",
     "Item útil para quem gosta de resolver as coisas por conta própria 🔧",
     "Pra facilitar manutenção, montagem e pequenos consertos 🔧",
     "Uma boa escolha para a gaveta de ferramentas 🔧",
    ),
     ("ferramenta", "furadeira", "parafusadeira", "chave de fenda",
      "chave philips", "chave phillips", "chave allen", "chave inglesa",
      "chave de boca", "chave catraca", "alicate",
      "serra", "broca", "multimetro", "solda",
      "soquete", "soquetes", "jogo de chaves", "lavadora de alta pressao", "disco flap",
      "epi", "botina", "trena", "nivel a laser", "esmerilhadeira", "lixadeira",
      "chave combinada", "boca e estrela", "adesivo de rosca", "manta asfaltica",
      "rocadeira", "aparador de grama", "cortador de grama",
      "finca pino", "fincapino", "drywall")),
    ("casa", (
     "Pra deixar a casa mais prática e organizada 🏠",
     "Um detalhe que ajuda a deixar o lar mais gostoso 🏠",
     "Pra resolver pequenas necessidades da casa com praticidade 🏠",
     "Boa escolha para quem gosta da casa em ordem 🏠",
     "Pra dar mais conforto à rotina dentro de casa 🏠",
     "Um item funcional para os cantinhos do lar 🏠",
     "Pra organizar, iluminar ou cuidar melhor da casa 🏠",
     "Daqueles achados que facilitam o dia a dia em casa 🏠",
     "Pra deixar cada espaço um pouco mais útil 🏠",
     "Uma ajuda simples para uma casa mais funcional 🏠",
    ),
     ("organizador", "prateleira", "luminaria", "lampada", "lustre", "cortina",
      "tapete", "almofada", "aspirador", "limpeza", "cama", "banho",
      "ventilador", "ar condicionado", "climatizador", "aquecedor", "travesseiro",
      "colcha", "cobre leito", "lencol", "edredom", "toalha", "cadeira", "mesa",
      "banqueta", "estante", "espelho", "natal", "natalino", "pisca pisca",
      "guarda chuva", "lixeira", "detergente", "sabao", "amaciante", "alvejante",
      "desinfetante", "limpador", "esfregao", "mangueira", "jardim", "tinta",
      "papel de parede", "chuveiro", "purificador de agua", "refil", "maquina de lavar",
      "lava e seca", "lava loucas", "difusor", "home spray", "organizadora",
      "caixa organizadora", "decoracao", "refletor", "colchao", "sofa",
      "escova de limpeza", "esfregador", "mop", "vassoura", "rodo",
      "ventiladores", "ventilado", "maquina de costura", "saco de lixo", "sacos de lixo",
      "varal", "pano de chao", "limpadores de ambientes", "pulverizador",
      "mata mosquito", "filtro de barro", "purificador", "suporte tv", "split",
      "btu", "painel ripado", "percarbonato", "desincrustante",
      "relogio de parede", "sapateira")),
    ("eletronicos", (
     "Tecnologia útil sem precisar pagar caro ⚡",
     "Um upgrade prático para a rotina digital ⚡",
     "Pra deixar a tecnologia do dia a dia mais redonda ⚡",
     "Boa pedida para quem gosta de praticidade conectada ⚡",
     "Um eletrônico útil para trabalho, estudo ou lazer ⚡",
     "Pra melhorar seu setup sem exagerar no gasto ⚡",
     "Tecnologia que pode facilitar bastante a rotina ⚡",
     "Um achado para quem curte dispositivos que realmente ajudam ⚡",
     "Pra dar uma força na conexão, no som ou na produtividade ⚡",
     "Boa escolha para atualizar um acessório tecnológico ⚡",
    ),
     ("fone", "headset", "teclado", "mouse", "carregador", "cabo",
      "smartwatch", "caixa de som", "bluetooth", "camera", "monitor",
      "echo", "alexa", "smart speaker", "alto falante", "ipad", "tablet",
      "smartphone", "celular", "telefone", "relogio inteligente",
      "smart watch", "filtro de linha", "extensao eletrica", "tomada",
      "notebook", "macbook", "ssd", "pendrive", "memoria ram", "microfone",
      "joystick", "gamepad", "manete", "xbox", "playstation", "nintendo",
      "video game", "videogame", "console", "smart tv", "tv stick", "roku",
      "chromecast", "fire tv", "streaming", "soundbar", "projetor", "impressora",
      "roteador", "starlink", "airpods", "apple watch", "iphone", "kindle",
      "filamento", "webcam", "placa de video", "processador", "switch",
      "power bank", "gabinete", "pilha", "pilhas", "esp32", "localizador",
      "galaxy", "fonte atx", "smart home")),
    ("beleza", (
     "Um cuidado a mais sem pesar no bolso ✨",
     "Pra reservar um momento de autocuidado na rotina ✨",
     "Um achado para renovar os cuidados pessoais ✨",
     "Pra se cuidar com praticidade todos os dias ✨",
     "Boa pedida para dar atenção à pele, cabelo ou visual ✨",
     "Um detalhe de beleza que cabe na rotina ✨",
     "Pra deixar o autocuidado ainda mais acessível ✨",
     "Uma escolha útil para seu ritual de cuidados ✨",
     "Pra adicionar um toque de cuidado ao dia ✨",
     "Um mimo para quem gosta de se sentir bem ✨",
    ),
     ("perfume", "maquiagem", "batom", "creme", "serum", "shampoo",
      "secador", "escova", "barbeador", "beleza", "skincare",
      "desodorante", "protetor solar", "hidratante", "capilar", "condicionador",
      "leave in", "cabelo", "colonia", "body splash", "sabonete", "aparador",
      "cilios", "pestanas", "finalizador", "cachos", "retinol", "hialuronico",
      "facial", "vitamina", "colageno", "biotina", "massageador", "termometro",
      "esmalte", "base liquida", "rimel",
      "magnesio", "melatonina", "coenzima", "psyllium", "frizz", "antifrizz",
      "matizadora", "hair", "pore", "clareador", "redutor de pelos",
      "eau de toilette", "eau de parfum", "pistola de massagem", "balanca corporal", "bioimpedancia",
      "suplemento alimentar", "capsulas")),
    ("pet", (
     "Um mimo útil pro seu companheiro de quatro patas 🐾",
     "Pra deixar a rotina do seu pet mais confortável 🐾",
     "Um cuidado prático para quem faz parte da família 🐾",
     "Boa escolha para facilitar os dias com seu bichinho 🐾",
     "Pra demonstrar carinho com algo que realmente ajuda 🐾",
     "Um achado para o bem-estar do seu pet 🐾",
     "Pra cuidar do companheiro de quatro patas com praticidade 🐾",
     "Um item útil para a casa de quem ama animais 🐾",
     "Pra deixar a rotina do pet mais organizada e gostosa 🐾",
     "Um reforço de cuidado para o seu melhor amigo 🐾",
    ),
     ("pet", "cachorro", "gato", "racao", "coleira", "comedouro",
      "arranhador", "areia",
      "antipulgas", "caes", "cao", "caes e gatos", "tapete higienico", "bravecto",
      "simparic", "nexgard",
      "whiskas", "sache", "pedigree", "golden")),
    ("infantil", (
     "Uma opção prática para a rotina com os pequenos 🧸",
     "Pra deixar os momentos das crianças ainda mais fáceis 🧸",
     "Um achado útil para a fase dos pequenos 🧸",
     "Boa escolha para acompanhar a rotina infantil 🧸",
     "Pra trazer mais praticidade aos cuidados e brincadeiras 🧸",
     "Um item pensado para facilitar o dia a dia em família 🧸",
     "Pra cuidar, entreter ou organizar a rotina das crianças 🧸",
     "Uma opção que pode ajudar bastante quem tem pequenos em casa 🧸",
     "Pra deixar a fase infantil mais leve e prática 🧸",
     "Um achado carinhoso para a rotina com crianças 🧸",
    ),
     ("bebe", "infantil", "crianca", "brinquedo", "fralda", "mamadeira",
      "carrinho", "boneca",
      "pampers", "lenco umedecido", "baby", "kids", "figurinhas", "pokemon",
      "squishy", "travel system", "cadeirinha", "chupeta", "barbie", "lego",
      "jogo de tabuleiro", "quebra cabeca", "xadrez", "educativo", "brinquedos",
      "hot wheels")),
    ("automotivo", (
     "Boa pra deixar no carro e usar quando precisar 🚗",
     "Um item prático para quem vive na rua ou na estrada 🚗",
     "Pra deixar o carro mais preparado para a rotina 🚗",
     "Boa escolha para ter mais praticidade ao dirigir 🚗",
     "Um reforço útil para os cuidados com o veículo 🚗",
     "Pra resolver necessidades do carro sem complicação 🚗",
     "Daqueles acessórios que é bom ter sempre por perto 🚗",
     "Pra deixar cada trajeto um pouco mais tranquilo 🚗",
     "Um achado para quem gosta de carro bem cuidado 🚗",
     "Pra equipar o veículo com algo que pode fazer falta 🚗",
    ),
     ("automotivo", "carro", "moto", "veicular", "pneu", "capacete",
      "suporte celular", "compressor",
      "cera automotiva", "pretinho", "snow foam", "automotiva", "som automotivo")),
    ("esporte", (
     "Pra treinar com mais conforto e gastar menos 🏃",
     "Um incentivo a mais para colocar o corpo em movimento 🏃",
     "Pra deixar o treino mais prático e agradável 🏃",
     "Boa pedida para quem não abre mão da atividade física 🏃",
     "Um achado para acompanhar sua rotina de movimento 🏃",
     "Pra dar mais conforto à academia, corrida ou pedal 🏃",
     "Uma escolha útil para quem busca mais disposição 🏃",
     "Pra levar o treino a sério sem gastar além da conta 🏃",
     "Um item para deixar a atividade física mais gostosa 🏃",
     "Pra acompanhar seus objetivos de saúde e movimento 🏃",
    ),
     ("academia", "fitness", "esporte", "halter", "corrida", "bicicleta",
      "tenis", "mochila", "creatina", "suplemento", "whey", "proteina",
      "patinete", "patins", "pre treino", "running", "corrida", "skate", "yoga",
      "natacao", "bike", "pneu de bicicleta", "ergometrica", "beach tennis",
      "musculacao", "abdominal", "abdomen", "sit up", "hipercalorico")),
    ("moda", (
     "Uma peça versátil pra renovar o visual sem exagerar 💫",
     "Pra dar uma atualizada no guarda-roupa com praticidade 💫",
     "Um achado para montar looks do dia a dia 💫",
     "Boa escolha para quem gosta de se vestir bem sem complicar 💫",
     "Pra renovar o visual com algo fácil de combinar 💫",
     "Uma peça para acompanhar diferentes momentos da rotina 💫",
     "Pra adicionar estilo sem pesar no orçamento 💫",
     "Um item versátil para deixar os looks mais interessantes 💫",
     "Pra encontrar conforto e estilo na mesma escolha 💫",
     "Uma opção prática para variar o visual 💫",
    ),
     ("camisa", "camiseta", "vestido", "calca", "short", "jaqueta",
      "bolsa", "sandalia", "sapato", "moda",
      "bermuda", "meia", "cueca", "calcinha", "blusa", "regata", "pijama", "bone",
      "chinelo", "slide", "bota", "coturno", "sneaker", "relogio", "oculos",
      "babuche", "t shirt", "tshirt", "moletom", "saia", "jeans", "lingerie",
      "cinto", "carteira", "sutia", "mala", "mala de viagem", "mala de bordo")),
    ("mercado", (
     "Pra abastecer a despensa gastando menos 🛒",
     "Um item da lista de compras com preço bom 🛒",
     "Pra garantir o estoque de casa sem pagar caro 🛒",
     "Boa pedida para a próxima compra do mês 🛒",
     "Daqueles itens que sempre acabam antes da hora 🛒",
     "Pra deixar a despensa em dia 🛒",
     "Um achado para o carrinho do mercado 🛒",
     "Pra repor o que não pode faltar em casa 🛒",
     "Boa oportunidade para estocar 🛒",
     "Pra economizar nas compras do dia a dia 🛒",
    ),
     ("cafe", "cafe em capsula", "cafe em graos", "azeite", "castanha", "castanhas",
      "nuts", "cerveja", "whisky", "energetico", "red bull", "salgadinho",
      "tamara", "papel higienico", "arroz", "feijao", "biscoito", "achocolatado",
      "chocolate em barra", "refrigerante",
      "cafeina", "supercoffee", "coffee", "vinho", "merlot", "chocolate ao leite",
      "bombons", "desidratados", "ghee")),
)

# Termos que aparecem em títulos de outra categoria e não podem, sozinhos,
# gerar uma chamada humana errada. Ex.: "lustre para cozinha" é decoração,
# não utensílio; "Casa Limpa Coala" é limpeza, não cosmético.
_EXCLUSOES = {
    "cozinha": ("lustre", "luminaria", "lampada", "plafon", "pendente led"),
    "beleza": ("casa limpa", "produto de limpeza", "limpador", "detergente",
               "amaciante", "desinfetante", "vonixx", "vintex", "automotivo", "automotiva",
               "escova eletrica de limpeza", "escova eletrica giratoria", "escova eletrica rotativa para limpeza"),
    # Relógio de parede, piscina "Slide", lanterna para boné e bolsa de ferramentas não são roupa.
    "moda": ("relogio de parede", "relogio de mesa", "piscina inflavel", "lanterna", "ferramenta", "sapateira"),
    "ferramentas": ("pesca",),
}


def _normalizar(texto) -> str:
    base = unicodedata.normalize("NFKD", str(texto or ""))
    base = "".join(c for c in base if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", " ", base).strip()


def _contem_termo(texto: str, termo: str) -> bool:
    """Reconhece palavras/expressões completas, sem achar 'ração' em 'geração'."""
    termo = _normalizar(termo)
    padrao = rf"(?<![a-z0-9]){re.escape(termo)}s?(?![a-z0-9])"
    return re.search(padrao, texto) is not None


# Marcas muito copiadas. Um produto genérico usando o nome delas no título
# derruba a confiança no canal, então só passa quando a própria loja é da marca
# ou quando o título descreve um acessório compatível.
MARCAS_COPIADAS = ("airpods", "airpod", "apple watch", "iphone", "jbl", "stanley", "dyson",
                   "rolex", "nike", "adidas", "lacoste", "ray ban", "rayban",
                   "oakley", "lego")
_TERMOS_ACESSORIO = ("capa", "capinha", "case", "pelicula", "pulseira", "suporte",
                     "carregador", "cabo", "compativel", "estojo", "protetor")
_TERMOS_LOJA_OFICIAL = ("oficial", "official", "officialstore")


def com_artigo(preposicao: str, loja) -> str:
    """"na Shopee", "no Mercado Livre", "da Amazon", "do AliExpress"."""
    masculina = str(loja) in ("Mercado Livre", "AliExpress")
    return f"{preposicao}{'o' if masculina else 'a'} {loja}"


def loja_oficial(oferta: dict) -> bool:
    """Loja que se identifica como oficial no nome exibido pela plataforma."""
    loja = _normalizar(oferta.get("shopName"))
    return any(_contem_termo(loja, termo) for termo in _TERMOS_LOJA_OFICIAL)


def parece_replica(oferta: dict) -> bool:
    """Título usa marca famosa sem ser da loja da marca nem acessório."""
    titulo = _normalizar(oferta.get("productName"))
    loja = _normalizar(oferta.get("shopName")).replace(" ", "")
    for marca in MARCAS_COPIADAS:
        posicao = _posicao_termo(titulo, marca)
        if posicao is None or marca.replace(" ", "") in loja:
            continue
        # "Capa para iPhone" é acessório; "Fone AirPods com estojo" não é.
        antes = [_posicao_termo(titulo, termo) for termo in _TERMOS_ACESSORIO]
        if any(p is not None and p < posicao for p in antes):
            continue
        return True
    return False


def _posicao_termo(texto: str, termo: str):
    termo = _normalizar(termo)
    achado = re.search(rf"(?<![a-z0-9]){re.escape(termo)}s?(?![a-z0-9])", texto)
    return achado.start() if achado else None


# Produto usado/recondicionado ou celular de linha antiga (lançado há mais de
# uns 5 anos): costuma ser estoque velho e não combina com a curadoria.
_ESTADO_NAO_NOVO = re.compile(
    r"(?<![a-z0-9])(recondicionad[oa]s?|seminov[oa]s?|de vitrine|open box|"
    r"refurbished|renewed|remanufaturad[oa]s?)(?![a-z0-9])")
_CELULARES_ANTIGOS = [re.compile(padrao) for padrao in (
    r"(?<![a-z0-9])iphone ?(4s?|5s?|5c|6s?|7|8|x|xr|xs|11)(?![a-z0-9])",
    r"(?<![a-z0-9])galaxy ?(j ?\d{1,2}|s ?([5-9]|10|20)|a ?[0-5][01]|note ?([5-9]|10|20))(?![a-z0-9])",
    r"(?<![a-z0-9])(honor|huawei) ?(\d{1,2} ?x|p ?(10|20|30)|mate ?(10|20|30))(?![a-z0-9])",
    r"(?<![a-z0-9])redmi ?(note ?)?[4-9]a?(?![a-z0-9])",
    r"(?<![a-z0-9])moto ?[ge] ?[1-9](?![0-9a-z])",
    r"(?<![a-z0-9])(poco ?(f1|x3)|mi ?[5-9]|xiaomi ?mi ?[5-9])(?![a-z0-9])",
)]


def parece_modelo_antigo(oferta: dict) -> bool:
    """Usado/recondicionado, ou celular de modelo antigo (acessórios passam)."""
    titulo = _normalizar(oferta.get("productName"))
    if _ESTADO_NAO_NOVO.search(titulo):
        return True
    for padrao in _CELULARES_ANTIGOS:
        achado = padrao.search(titulo)
        if not achado:
            continue
        antes = titulo[:achado.start()]
        if any(_contem_termo(antes, termo) for termo in _TERMOS_ACESSORIO):
            continue
        return True
    return False


# "Moto G06 Dual Sim", sem "smartphone" no nome, caía em automotivo.
_MOTO_CELULAR = re.compile(r"(?<![a-z0-9])moto [ge]\d{1,3}(?![a-z0-9])")


def classificar_produto(produto) -> tuple:
    """Devolve ``(categoria, confianca)`` sem forçar associação ambígua."""
    titulo = (produto.get("productName") or produto.get("titulo")
              if isinstance(produto, dict) else produto)
    normalizado = _normalizar(titulo)
    # O assunto do livro não define o tipo de produto. Acessórios para livros
    # não entram nessa prioridade e seguem a classificação normal.
    acessorio = any(_contem_termo(normalizado, termo) for termo in (
        "suporte", "estante", "prateleira", "marcador", "capa para",
        "organizador", "luminaria",
    ))
    if not acessorio and any(_contem_termo(normalizado, termo) for termo in (
        "livro", "livros", "brochura", "capa dura", "posfacio", "prefacio",
    )):
        return "livros", 0.98
    # Nomes de linhas como "Moto G35" não transformam um celular em item
    # automotivo. Tipos digitais inequívocos vencem palavras incidentais.
    if any(_contem_termo(normalizado, termo) for termo in (
        "smartphone", "celular", "telefone", "smartwatch",
        "relogio inteligente", "smart watch", "motorola",
    )) or _MOTO_CELULAR.search(normalizado):
        return "eletronicos", 0.98
    # "Patinete infantil" ou "tênis infantil" interessam a quem compra para
    # criança, não a quem procura esporte ou moda adulta.
    if any(_contem_termo(normalizado, termo) for termo in (
        "infantil", "infantis", "crianca", "criancas", "bebe", "bebes", "kids",
    )):
        return "infantil", 0.9
    # O tipo diz mais que palavras soltas ("Creatine ... Pote" não é cozinha).
    if tipo_produto(titulo) in _CATEGORIA_DO_TIPO:
        return _CATEGORIA_DO_TIPO[tipo_produto(titulo)], 0.95
    if isinstance(produto, dict):
        categoria_pronta = str(produto.get("categoria") or "")
        if categoria_pronta in {regra[0] for regra in _REGRAS}:
            # A categoria guardada quase sempre saiu daqui mesmo: se o título
            # empatou, a dúvida continua e não pode virar certeza.
            return categoria_pronta, 0.5 if _pelas_palavras(normalizado) == (categoria_pronta, 0.5) else 1.0
        normalizado = _normalizar(produto.get("productName"))
    return _pelas_palavras(normalizado)


def _pelas_palavras(normalizado: str) -> tuple:
    candidatas = []
    for categoria, _, palavras in _REGRAS:
        if categoria == "livros":
            continue  # Identificação editorial já validada acima.
        if any(_contem_termo(normalizado, termo)
               for termo in _EXCLUSOES.get(categoria, ())):
            continue
        encontradas = [p for p in palavras if _contem_termo(normalizado, p)]
        if encontradas:
            # Expressões específicas e mais de um indício aumentam a certeza.
            melhor = max(len(_normalizar(p).split()) for p in encontradas)
            confianca = min(0.98, 0.62 + 0.12 * (len(encontradas) - 1)
                            + 0.08 * (melhor - 1))
            inicio = min(_posicao_termo(normalizado, p) for p in encontradas)
            candidatas.append((confianca, len(encontradas), -inicio, categoria))
    if not candidatas:
        return "outros", 0.0
    candidatas.sort(reverse=True)
    melhor = candidatas[0]
    # Empate entre duas categorias é um sinal de ambiguidade: melhor ficar sem
    # chamada humana do que inventar contexto. A categoria ainda segue o termo
    # que aparece primeiro, que costuma ser o produto ("Frigideira ... Cabo").
    if len(candidatas) > 1 and melhor[:2] == candidatas[1][:2]:
        return melhor[3], 0.5
    return melhor[3], melhor[0]


def categoria_produto(produto) -> str:
    """Classifica por título; recebe texto ou dicionário da oferta."""
    return classificar_produto(produto)[0]


def comeca_pelo_produto(titulo, categoria: str) -> bool:
    """O termo da categoria está entre as primeiras palavras do título?

    "Philips Walita Cafeteira ..." diz o que é; "Pistola ... e Óculos EPI", não.
    """
    normalizado = _normalizar(titulo)
    for nome, _, palavras in _REGRAS:
        if nome != categoria:
            continue
        for palavra in palavras:
            posicao = _posicao_termo(normalizado, palavra)
            if posicao is not None and sum(
                    p not in _PALAVRAS_FRACAS and not p.isdigit()
                    for p in normalizado[:posicao].split()) <= 2:
                return True
    return False


def chamadas_categoria(categoria: str) -> tuple:
    """Frases aprovadas para uma categoria, sem inventar contexto de produto."""
    for nome, frases, _ in _REGRAS:
        if nome == categoria:
            return frases
    return ()


def chamada_humana(oferta: dict) -> str:
    categoria, confianca = classificar_produto(oferta)
    if confianca < 0.60:
        return ""
    frases = chamadas_categoria(categoria)
    if not frases:
        return ""
    if isinstance(oferta, dict):
        chave = oferta.get("oferta_id") or oferta.get("productName") or oferta.get("titulo")
    else:
        chave = oferta
    # Escolha estável: o mesmo produto não muda de frase a cada nova tentativa,
    # mas produtos diferentes naturalmente variam a chamada publicada.
    indice = sum((posicao + 1) * ord(letra) for posicao, letra in enumerate(str(chave or categoria)))
    return frases[indice % len(frases)]


# Chamadas curtas em maiúsculas. As de produto só valem quando o título começa
# por ele ("Perfume ..."), para um acessório não herdar a chamada do produto.
# Nenhuma afirma preço, estoque ou qualidade: só dizem para quem é.
_CHAMADAS_PRODUTO = (
    (("perfume", "deo parfum", "eau de parfum"), ("BORA TROCAR DE PERFUME?", "PERFUME PRA USAR OU PRESENTEAR")),
    (("tenis",), ("TÊNIS PRA RENOVAR O PAR", "TEM ESPAÇO PRA MAIS UM TÊNIS AÍ?")),
    (("creatina", "whey"), ("PRA QUEM LEVA O TREINO A SÉRIO", "O POTE TÁ ACABANDO?")),
    (("air fryer", "fritadeira air fryer", "fritadeira sem oleo", "fritadeira eletrica sem oleo"), ("PRA FACILITAR O JANTAR DE HOJE", "QUEM AÍ QUER UMA AIR FRYER?")),
    (("ventilador",), ("PRA ENCARAR O CALOR", "TÁ QUENTE AÍ?")),
    (("garrafa termica", "garrafa de agua"), ("ÁGUA SEMPRE POR PERTO", "PRA LEVAR NA MOCHILA")),
)
_CHAMADAS_CURTAS = {
    "livros": ("PRA SUA PRÓXIMA LEITURA", "TEM LUGAR NA ESTANTE?"),
    "hidratacao": ("ÁGUA SEMPRE POR PERTO", "PRA NÃO ESQUECER DE BEBER ÁGUA"),
    "cozinha": ("PRA QUEM VIVE NA COZINHA", "TÁ FALTANDO ISSO NA SUA COZINHA?"),
    "ferramentas": ("PRA QUEM RESOLVE EM CASA", "PRA DEIXAR NA CAIXA DE FERRAMENTAS"),
    "casa": ("PRA DAR UM TRATO NA CASA", "SUA CASA TÁ PRECISANDO?"),
    "eletronicos": ("PRA QUEM CURTE TECNOLOGIA", "TAVA DE OLHO EM UM DESSES?"),
    "beleza": ("HORA DE SE CUIDAR", "PRA CAPRICHAR NO CUIDADO"),
    "pet": ("SEU PET VAI APROVAR?", "PRA QUEM TEM PET EM CASA"),
    "infantil": ("PRA QUEM TEM CRIANÇA EM CASA", "OLHA ESSA PRA CRIANÇADA"),
    "automotivo": ("PRA QUEM CUIDA DO CARRO", "SEU CARRO TÁ PRECISANDO?"),
    "esporte": ("PRA SAIR DO SOFÁ", "BORA TREINAR?"),
    "moda": ("PRA RENOVAR O GUARDA-ROUPA", "COMBINA COM VOCÊ?"),
    "mercado": ("PRA ABASTECER A DESPENSA", "BORA FAZER A COMPRINHA?"),
}


def chamadas_curtas(oferta: dict) -> tuple:
    """Aberturas em maiúsculas para o tipo de produto; vazio se ele for incerto."""
    titulo = str(oferta.get("productName") or oferta.get("titulo") or "")
    normalizado = _normalizar(titulo)
    frases = next((opcoes for termos, opcoes in _CHAMADAS_PRODUTO
                   if any(re.match(rf"{re.escape(t)}\b", normalizado) for t in termos)), ())
    if normalizado.startswith("tenis de mesa"):
        frases = ()
    if not frases:
        # Só o título: a categoria que vem pronta na oferta pode ser um palpite.
        categoria, confianca = classificar_produto(titulo)
        frases = _CHAMADAS_CURTAS.get(categoria, ()) if confianca >= 0.60 else ()
    return tuple(frases)


def chamada_curta(oferta: dict) -> str:
    """Uma das aberturas curtas, sempre a mesma para a mesma oferta."""
    titulo = str(oferta.get("productName") or oferta.get("titulo") or "")
    frases = chamadas_curtas(oferta)
    if not frases:
        return ""
    chave = str(oferta.get("oferta_id") or titulo)
    return frases[sum((i + 1) * ord(c) for i, c in enumerate(chave)) % len(frases)]


# Tipos comuns no canal: títulos de marcas diferentes quase não têm palavras em
# comum, mas para quem lê são "mais uma creatina".
_TIPOS_PRODUTO = {
    "creatina": ("creatina", "creatine"), "whey": ("whey",),
    "air fryer": ("air fryer", "airfryer", "fritadeira"),
    "panela": ("panela", "panelas", "frigideira"),
    "perfume": ("perfume", "eau de parfum", "eau de toilette", "deo parfum", "edp", "edt"),
    "body splash": ("body splash", "body splashes"),
    "celular": ("celular", "smartphone", "iphone", "galaxy s24", "galaxy s25", "galaxy s26"),
    "notebook": ("notebook",), "tablet": ("tablet",), "impressora": ("impressora", "multifuncional hp"),
    "fone": ("fone", "fones", "headphone", "headset"),
    "caixa de som": ("caixa de som", "caixa amplificada", "smart speaker"),
    "relogio": ("relogio", "smartwatch", "smart watch"),
    "camera": ("camera de seguranca", "camera seguranca"),
    "projetor": ("projetor",), "tv": ("smart tv",),
    "aspirador": ("aspirador",), "ventilador": ("ventilador", "ventiladores"),
    "lavadora": ("lavadora de roupas", "maquina de lavar"),
    "liquidificador": ("liquidificador",), "micro-ondas": ("micro ondas", "microondas"),
    "furadeira": ("furadeira", "parafusadeira"),
    "tenis": ("tenis",), "cueca": ("cueca", "cuecas"), "garrafa": ("garrafa",),
    "racao": ("racao",), "protetor solar": ("protetor solar",),
}
_CATEGORIA_DO_TIPO = {"creatina": "esporte", "whey": "esporte", "protetor solar": "beleza",
                      "racao": "pet", "air fryer": "cozinha"}
# Antes do tipo, indicam peça ou acessório ("Botão compatível Air Fryer").
_ANTES_DE_ACESSORIO = _TERMOS_ACESSORIO + ("para", "compativeis", "forma", "refil para", "papel")


def tipo_produto(produto) -> str:
    """Tipo que aparece primeiro no título; vazio se desconhecido ou acessório."""
    if isinstance(produto, dict):
        produto = produto.get("productName") or produto.get("titulo")
    titulo = _normalizar(produto)
    if titulo.startswith(("tenis de mesa", "impressora 3d")):
        return ""
    achados = [(posicao, tipo) for tipo, termos in _TIPOS_PRODUTO.items() for termo in termos
               if (posicao := _posicao_termo(titulo, termo)) is not None]
    if not achados:
        return ""
    posicao, tipo = min(achados)
    # No fim do título é ingrediente ("Hidratação capilar ... com creatina").
    if tipo in ("creatina", "whey") and len(titulo[:posicao].split()) > 5:
        return ""
    antes = [_posicao_termo(titulo, termo) for termo in _ANTES_DE_ACESSORIO
             if termo != "protetor" or tipo != "protetor solar"]
    return "" if any(p is not None and p < posicao for p in antes) else tipo


def tokens_produto(produto) -> set:
    """Palavras úteis para detectar títulos que anunciam essencialmente o mesmo item."""
    if isinstance(produto, dict):
        produto = produto.get("productName") or produto.get("titulo")
    palavras = re.findall(r"[a-z0-9]+", _normalizar(produto))
    return {p for p in palavras if len(p) >= 3 and p not in _PALAVRAS_FRACAS}


def similaridade_produtos(a, b) -> float:
    esquerda, direita = tokens_produto(a), tokens_produto(b)
    if not esquerda or not direita:
        return 0.0
    return len(esquerda & direita) / len(esquerda | direita)


def produtos_semelhantes(a, b, limite=0.55) -> bool:
    return similaridade_produtos(a, b) >= float(limite)


def faixa_preco(valor) -> str:
    try:
        preco = float(valor)
    except (TypeError, ValueError):
        return "nao_informado"
    if preco < 50:
        return "ate R$ 50"
    if preco < 150:
        return "R$ 50 a R$ 150"
    return "acima de R$ 150"


def faixa_desconto(valor) -> str:
    try:
        desconto = float(valor)
    except (TypeError, ValueError):
        return "nao_informado"
    if desconto < 40:
        return "ate 39%"
    if desconto < 70:
        return "40% a 69%"
    return "70% ou mais"


def somar(contadores: dict, chave, quantidade=1) -> None:
    chave = str(chave or "nao_informado")
    contadores[chave] = contadores.get(chave, 0) + int(quantidade or 0)
