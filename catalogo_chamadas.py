"""Catálogo de chamadas: o que cada tipo de produto faz e como abrir o post.

Para incluir um tipo, acrescente uma linha em _CATALOGO:

    T("nome na frase", "m" ou "f", "para que serve", ("palavra do título", ...),
      ("Chamada pelo uso", "Outra chamada"))

- As palavras são procuradas no começo do título, sem acento nem maiúscula. Se
  duas servirem, vale a que aparece primeiro; no empate, a mais comprida.
- A chamada diz para que serve ou para quem é. Nunca dá opinião, promete
  resultado, incentiva bebida ou finge que alguém usou.
- Sem chamadas (tupla vazia), o tipo só abre com fato: preço ou vendas.
- `exige`: a palavra precisa estar no título ("infantil").
- `ingrediente`: não vale depois de "com" ("Shampoo com creatina").
"""
import re
from collections import namedtuple

import desempenho

Tipo = namedtuple("Tipo", "nome genero uso termos chamadas exige ingrediente")


def T(nome, genero, uso, termos, chamadas=(), exige="", ingrediente=False):
    return Tipo(nome, genero, uso, termos, chamadas, exige, ingrediente)


_CATALOGO = (
    # Clima
    T("ar-condicionado", "m", "esfria o ambiente fechado",
      ("ar condicionado", "ar cond", "split inverter", "split hi wall"),
      ("Pra dormir no fresquinho", "Pra gelar o quarto ou a sala")),
    T("climatizador", "m", "refresca o ar com água",
      ("climatizador",), ("Pra dar uma refrescada no calor", "Pra refrescar o ambiente sem instalação")),
    T("ventilador de teto", "m", "ventila o cômodo sem ocupar o chão",
      ("ventilador de teto",), ("Pra ventilar sem ocupar o chão",)),
    T("ventilador", "m", "faz vento para aliviar o calor",
      ("ventilador", "ventiladores", "circulador de ar"), ("Pra encarar o calor", "Tá quente aí?")),
    T("umidificador", "m", "deixa o ar menos seco",
      ("umidificador",), ("Pra quando o ar tá seco",)),
    T("purificador de água", "m", "filtra a água da torneira",
      ("purificador de agua", "filtro de agua", "purificador agua"),
      ("Pra ter água filtrada em casa",)),

    # Cozinha
    T("air fryer", "f", "frita e assa com pouco ou nenhum óleo",
      ("air fryer", "airfryer", "fritadeira", "fritadeira eletrica"),
      ("Pra facilitar o jantar", "Pra fritar sem panela de óleo")),
    T("panela de pressão", "f", "cozinha mais rápido",
      ("panela de pressao", "panela pressao"), ("Pro feijão de todo dia", "Pra cozinhar mais rápido")),
    T("panela elétrica", "f", "cozinha arroz e outros pratos sozinha",
      ("panela eletrica", "panela de arroz"), ("Pro arroz sair sem ficar de olho",)),
    T("jogo de panelas", "m", "reúne as panelas do dia a dia",
      ("jogo de panelas", "conjunto de panelas", "kit de panelas", "jogo panelas", "conjunto panelas", "kit panelas"),
      ("Pra trocar as panelas de uma vez", "Pra montar a cozinha")),
    T("panela", "f", "cozinha no fogão", ("panela", "cacarola"), ("Pra comida de todo dia",)),
    T("frigideira", "f", "frita e grelha no fogão", ("frigideira",), ("Pro ovo de todo dia",)),
    T("cooktop", "m", "fogão de embutir na bancada", ("cooktop",),
      ("Pra cozinhar direto na bancada", "Pra quem tá montando a cozinha")),
    T("fogão", "m", "cozinha e assa", ("fogao",), ("Pra quem tá montando a cozinha",)),
    T("forno", "m", "assa e gratina", ("forno eletrico", "forno de embutir"),
      ("Pro assado do fim de semana",)),
    T("micro-ondas", "m", "esquenta e descongela comida", ("micro ondas", "microondas"),
      ("Pra esquentar a marmita", "Pra esquentar a comida em minutos")),
    T("geladeira", "f", "conserva os alimentos", ("geladeira", "refrigerador"),
      ("Pra quem precisa trocar a geladeira",)),
    T("freezer", "m", "congela e guarda alimentos", ("freezer",), ("Pra estocar comida congelada",)),
    T("adega", "f", "guarda vinho na temperatura certa", ("adega",)),
    T("lava-louças", "f", "lava a louça", ("lava loucas", "lava louca", "lavadora de loucas"),
      ("Pra se livrar da pia cheia", "Quem lava a louça hoje?")),
    T("depurador", "m", "puxa a fumaça e a gordura do fogão", ("depurador", "coifa"),
      ("Pra tirar a fumaça da cozinha",)),
    T("multiprocessador", "m", "pica, rala e fatia alimentos",
      ("multiprocessador", "processador de alimentos", "mini processador"),
      ("Pra picar e ralar sem esforço", "Pra adiantar o preparo da comida")),
    T("liquidificador", "m", "bate sucos, vitaminas e massas", ("liquidificador",),
      ("Pro suco e pra vitamina", "Pra bater o suco do dia")),
    T("batedeira", "f", "bate massas", ("batedeira",), ("Pro bolo do fim de semana",)),
    T("mixer", "m", "tritura direto na panela ou no copo", ("mixer",),
      ("Pra triturar direto na panela",)),
    T("panificadora", "f", "sova e assa o pão sozinha", ("panificadora", "maquina de pao"),
      ("Pra ter pão feito em casa",)),
    T("cafeteira", "f", "faz café", ("cafeteira", "maquina de cafe", "nespresso", "dolce gusto"),
      ("Pro café de todo dia", "Bora de cafezinho?")),
    T("sanduicheira", "f", "faz sanduíche quente", ("sanduicheira", "grill"),
      ("Pro misto-quente do lanche",)),
    T("escorredor", "m", "seca e apoia a louça", ("escorredor",),
      ("Pra louça secar sem ocupar a pia toda",)),
    T("kit de potes", "m", "guarda e separa alimentos",
      ("potes", "kit potes", "pote hermetico", "marmita", "marmitas"),
      ("Pra organizar a despensa e a geladeira", "Pra guardar comida pronta")),
    T("porta-talheres", "m", "separa os talheres na gaveta", ("porta talheres",),
      ("Pra arrumar a gaveta de talheres",)),
    T("faqueiro", "m", "reúne os talheres da mesa", ("faqueiro", "jogo de talheres"),
      ("Pra mesa completa",)),
    T("garrafa térmica", "f", "mantém a bebida quente ou gelada", ("garrafa termica", "copo termico"),
      ("Pra água ficar gelada por mais tempo", "Pra levar bebida gelada ou quente")),
    T("garrafa", "f", "leva água para qualquer lugar", ("garrafa de agua", "garrafa"),
      ("Água sempre por perto",)),

    # Casa e limpeza
    T("aspirador robô", "m", "aspira o chão sozinho",
      ("aspirador robo", "robo aspirador", "aspirador de po robo"),
      ("Pra aspirar o chão sem pegar na vassoura",)),
    T("aspirador", "m", "aspira poeira e sujeira", ("aspirador",),
      ("Pra tirar o pó da casa", "Pro dia da faxina")),
    T("lavadora de alta pressão", "f", "lava quintal, calçada e carro com jato de água",
      ("lavadora de alta pressao", "lavadora alta pressao", "lavadora e desobstruidora"),
      ("Pra lavar o quintal e o carro", "Pra tirar a sujeira grossa da calçada")),
    T("máquina de lavar", "f", "lava a roupa",
      ("lavadora de roupas", "maquina de lavar", "lava e seca"),
      ("Pra dar conta da roupa suja", "Pra roupa da casa toda")),
    T("ferro de passar", "m", "passa a roupa", ("ferro de passar", "ferro a vapor", "passadeira"),
      ("Pra tirar o amassado da roupa",)),
    T("detergente", "m", "lava a louça", ("detergente",), ("Pra repor na cozinha",)),
    T("sabão", "m", "lava a roupa", ("sabao em po", "sabao liquido", "lava roupas"),
      ("Pra repor na lavanderia",)),
    T("amaciante", "m", "amacia e perfuma a roupa", ("amaciante",),
      ("Pra roupa sair cheirosa", "Pra repor na lavanderia")),
    T("lixeira", "f", "guarda o lixo", ("lixeira",), ("Pra cozinha, banheiro ou escritório",)),
    T("organizador", "m", "separa e guarda objetos",
      ("organizador", "organizadora", "caixa organizadora", "organizador de geladeira"),
      ("Pra acabar com a bagunça", "Pra cada coisa ter seu lugar")),
    T("porta-joias", "m", "guarda brincos, anéis e colares", ("porta joias", "caixa de joias"),
      ("Pra guardar brincos e anéis",)),
    T("cadeira de escritório", "f", "apoia quem trabalha ou estuda sentado",
      ("cadeira de escritorio", "cadeira escritorio", "cadeira ergonomica", "cadeira gamer"),
      ("Pra quem passa o dia sentado", "Pro cantinho de trabalho")),
    T("poltrona", "f", "assento confortável", ("poltrona",)),
    T("colchão inflável", "m", "cama extra que infla e guarda", ("colchao inflavel",),
      ("Pra quando chega visita", "Pra visita ou acampamento")),
    T("colchão", "m", "serve para dormir", ("colchao",), ("Pra quem precisa trocar de colchão",)),
    T("travesseiro", "m", "apoia a cabeça para dormir", ("travesseiro",),
      ("Pra trocar aquele travesseiro velho",)),
    T("jogo de cama", "m", "veste a cama", ("jogo de cama", "jogo de lencol", "lencol", "edredom"),
      ("Pra trocar a roupa de cama",)),
    T("luminária", "f", "ilumina o ambiente", ("plafon", "luminaria", "lustre", "abajur", "lampada"),
      ("Pra clarear o ambiente",)),
    T("fechadura inteligente", "f", "abre a porta com senha, digital ou aplicativo",
      ("fechadura inteligente", "fechadura digital", "fechadura eletronica"),
      ("Pra abrir a porta sem chave",)),
    T("campainha", "f", "avisa quando chega alguém", ("campainha",),
      ("Pra saber quando chega alguém",)),
    T("tenda", "f", "faz sombra em área aberta", ("tenda", "gazebo", "barraca tenda"),
      ("Sombra pro churrasco ou pra praia", "Pra ter sombra ao ar livre")),
    T("barraca", "f", "abriga no acampamento", ("barraca",), ("Pra acampar",)),
    T("piscina", "f", "refresca no quintal", ("piscina inflavel", "piscina"),
      ("Pra refrescar no quintal", "Pra curtir o calor em casa")),
    T("cloro para piscina", "m", "trata a água da piscina", ("cloro para piscina", "cloro"),
      ("Pra cuidar da água da piscina",)),
    T("vaso sanitário", "m", "peça do banheiro", ("vaso sanitario", "sanitario vaso"),
      ("Pra reforma do banheiro",)),

    # Ferramentas e jardim
    T("parafusadeira", "f", "aperta parafusos e fura", ("parafusadeira",),
      ("Pra montar móvel sem sofrer", "Pra apertar parafuso sem esforço")),
    T("furadeira", "f", "fura parede, madeira e metal", ("furadeira",),
      ("Pra pendurar o que falta na parede", "Pros furos na parede")),
    T("esmerilhadeira", "f", "corta e desbasta metal", ("esmerilhadeira", "lixadeira"),
      ("Pra cortar e desbastar",)),
    T("serra", "f", "corta madeira", ("serra circular", "serra marmore", "serra tico tico"),
      ("Pra cortar madeira em casa ou na obra",)),
    T("roçadeira", "f", "corta grama e mato", ("rocadeira", "aparador de grama", "cortador de grama"),
      ("Pra baixar o mato do quintal", "Pra deixar a grama baixa")),
    T("jogo de ferramentas", "m", "reúne ferramentas básicas",
      ("jogo de ferramentas", "kit ferramentas", "kit de ferramentas", "maleta de ferramentas"),
      ("Pra ter ferramenta à mão em casa",)),

    # Eletrônicos
    T("celular", "m", "liga, tira foto e acessa a internet",
      ("celular", "smartphone", "iphone", "galaxy s24", "galaxy s25", "galaxy s26", "galaxy a",
       "galaxy z", "moto g", "moto edge", "motorola moto", "redmi", "xiaomi poco", "poco x7", "poco m7", "poco f7"),
      ("Pra quem tá precisando trocar de celular", "Tá na hora de trocar de celular?")),
    T("tablet", "m", "tela grande para vídeo, leitura e estudo",
      ("tablet", "ipad", "galaxy tab", "vision tab", "redmi pad"),
      ("Pra estudar ou ver série", "Pra ver vídeo em tela maior que a do celular")),
    T("leitor Kindle", "m", "lê livros digitais", ("kindle",),
      ("Pra levar vários livros num só lugar",)),
    T("notebook", "m", "computador para levar", ("notebook", "macbook", "chromebook"),
      ("Pra trabalhar ou estudar de qualquer lugar",)),
    T("monitor", "m", "tela maior para o computador", ("monitor", "monitor gamer"),
      ("Pra trabalhar ou jogar em tela maior", "Mais espaço na tela pra trabalhar ou jogar")),
    T("processador", "m", "peça que comanda o computador", ("processador amd", "processador intel", "ryzen"),
      ("Pra montar ou renovar o PC",)),
    T("SSD", "m", "armazena arquivos com rapidez", ("ssd",), ("Pra dar mais espaço pro computador",)),
    T("impressora 3D", "f", "imprime peças em plástico ou resina", ("impressora 3d",),
      ("Pra tirar projetos do papel", "Pra imprimir suas próprias peças")),
    T("impressora de cupom", "f", "imprime cupom e recibo no comércio",
      ("impressora cupom", "impressora de cupom", "impressora termica"),
      ("Pra imprimir cupom no balcão",)),
    T("impressora", "f", "imprime documentos", ("impressora", "multifuncional hp"),
      ("Pra imprimir em casa", "Pra trabalho da escola e boleto")),
    T("roteador", "m", "distribui o Wi-Fi", ("roteador", "deco x50", "wifi mesh", "repetidor"),
      ("Pro Wi-Fi chegar no resto da casa",)),
    T("antena Starlink", "f", "leva internet por satélite", ("antena starlink", "starlink"),
      ("Internet por satélite, até longe da cidade",)),
    T("fone", "m", "ouve música e atende chamadas",
      ("fone", "fones", "headphone", "headset", "earbuds", "airpods"),
      ("Pra ouvir música no caminho", "Pra música, série e chamada")),
    T("smart speaker", "m", "toca música e atende comandos de voz",
      ("echo dot", "echo show", "echo pop", "smart speaker", "smart display"),
      ("Pra pedir música por voz",)),
    T("caixa de som", "f", "toca música alto", ("caixa de som", "caixa amplificada", "soundbar"),
      ("Pra música no churrasco", "Pra ouvir música em casa")),
    T("smartwatch", "m", "mostra avisos e atividades no pulso",
      ("smartwatch", "smart watch", "relogio inteligente", "relogio smartwatch", "smartband",
       "huawei watch", "apple watch", "galaxy watch"),
      ("Pra ver os avisos no pulso", "Pra acompanhar o treino no pulso")),
    T("relógio", "m", "mostra as horas", ("relogio",),
      ("Pra usar ou presentear", "Pra não perder a hora")),
    T("câmera de segurança", "f", "mostra a casa pelo celular",
      ("camera de seguranca", "cameras de seguranca", "camera seguranca", "camera inteligente",
       "camera dupla seguranca", "camera ip", "camera wifi"),
      ("Pra ficar de olho na casa pelo celular", "Pra ver quem tá no portão")),
    T("câmera instantânea", "f", "tira a foto e já imprime", ("camera instantanea",),
      ("Pra tirar a foto e já sair com ela na mão",)),
    T("filme instantâneo", "m", "papel das câmeras instantâneas",
      ("filme instantaneo", "pacote de filme instantaneo", "filme instax"),
      ("Pra quem tem câmera instantânea",)),
    T("projetor", "m", "projeta filmes e jogos na parede", ("projetor",),
      ("Pra ter cinema na parede de casa",)),
    T("Smart TV", "f", "passa TV e aplicativos de vídeo", ("smart tv", "tv led", "tv qled", "tv oled"),
      ("Pra ver série e futebol na sala", "Pra maratonar no sofá")),
    T("carregador", "m", "recarrega aparelhos", ("carregador", "power bank", "carregador portatil"),
      ("Pra não ficar sem bateria",)),
    T("controle", "m", "comanda o videogame", ("controle sem fio", "controle dualsense", "controle xbox"),
      ("Pra ter um controle a mais pro jogo",)),
    T("jogo de Switch 2", "m", "jogo para o videogame da Nintendo", ("ns2",),
      ("Pra jogar no Switch 2",)),
    T("videogame", "m", "roda jogos na TV ou na mão",
      ("playstation 5", "console", "nintendo switch 2", "xbox series"), ("Pra jogar em casa",)),
    T("balança", "f", "mede o peso", ("balanca", "bascula")),

    # Beleza e cuidado
    T("protetor solar", "m", "protege a pele do sol", ("protetor solar", "filtro solar"),
      ("Pra usar antes de sair no sol", "Pro sol de todo dia")),
    T("body splash", "m", "perfuma o corpo de leve", ("body splash", "body splashes"),
      ("Pra usar depois do banho", "Cheirinho leve pro dia a dia")),
    T("perfume", "m", "perfuma a pele",
      ("perfume", "eau de parfum", "eau de toilette", "deo parfum", "parfum intense", "le male", "edp", "edt"),
      ("Pra usar ou presentear", "Bora trocar de perfume?")),
    T("sérum", "m", "cuida da pele do rosto", ("serum",), ("Pra rotina de cuidados com a pele",)),
    T("kit de skincare", "m", "reúne os cuidados com a pele", ("skincare", "metodo skincare"),
      ("Pra rotina de cuidados com a pele",)),
    T("hidratante", "m", "hidrata a pele", ("hidratante", "creme hidratante"),
      ("Pra passar depois do banho",)),
    T("óleo capilar", "m", "cuida das pontas do cabelo", ("oleo capilar", "oleo serum", "dove oleo"),
      ("Pra finalizar o cabelo",)),
    T("shampoo", "m", "lava o cabelo", ("shampoo", "condicionador", "kit shampoo"),
      ("Pra repor no banheiro",)),
    T("batom", "m", "dá cor aos lábios", ("batom", "gloss"), ("Pra mudar a cor do batom",)),
    T("blush", "m", "dá cor ao rosto", ("blush",), ("Pra dar uma cor no rosto",)),
    T("base", "f", "uniformiza o tom da pele", ("base matte", "base mate", "base liquida"),
      ("Pra preparar a pele na make",)),
    T("primer", "m", "prepara a pele para a maquiagem", ("primer",), ("Pra passar antes da make",)),
    T("máscara de cílios", "f", "alonga e dá volume aos cílios", ("mascara de cilios", "rimel"),
      ("Pra realçar os cílios",)),
    T("secador", "m", "seca o cabelo", ("secador",), ("Pra não sair de cabelo molhado",)),
    T("chapinha", "f", "alisa o cabelo", ("chapinha", "prancha alisadora", "escova secadora"),
      ("Pra arrumar o cabelo em casa",)),
    T("barbeador", "m", "faz a barba", ("barbeador", "aparador de pelos", "maquina de cortar cabelo"),
      ("Pra fazer a barba em casa",)),
    T("escova elétrica", "f", "escova os dentes com cerdas que giram",
      ("escova de dente eletrica", "escova eletrica", "escova de dentes eletrica"),
      ("Pra escovação de todo dia",)),

    # Treino. Suplemento: só para quem é; nenhum resultado prometido.
    T("creatina", "f", "suplemento para quem treina", ("creatina", "creatine"),
      ("Pra quem treina", "Pra quem já toma creatina"), "", True),
    T("whey", "m", "proteína em pó", ("whey",),
      ("Pro shake depois do treino", "Pra quem já toma whey"), "", True),
    T("pré-treino", "m", "suplemento tomado antes do treino", ("pre treino",),
      ("Pra quem já usa pré-treino",), "", True),
    T("ômega 3", "m", "suplemento alimentar", ("omega 3", "mega dha"), (), "", True),
    T("esteira", "f", "caminha e corre em casa", ("esteira ergometrica", "esteira eletrica", "esteira"),
      ("Pra caminhar sem sair de casa", "Chuva não atrapalha a caminhada")),
    T("bike ergométrica", "f", "pedala parado em casa",
      ("bicicleta ergometrica", "bicicleta spinning", "bike spinning"),
      ("Pra pedalar sem sair de casa",)),
    T("bicicleta elétrica", "f", "pedala com ajuda de motor", ("bicicleta eletrica", "bike eletrica"),
      ("Pra ir pro trabalho sem suar tanto",)),
    T("bicicleta", "f", "transporte e lazer", ("bicicleta", "bike"),
      ("Pro pedal do fim de semana",)),
    T("plataforma vibratória", "f", "aparelho de exercício em casa", ("plataforma vibratoria",)),
    T("halter", "m", "peso para exercício", ("halter", "halteres", "kit halteres"),
      ("Pra treinar em casa",)),
    T("legging", "f", "calça justa para treino ou dia a dia", ("legging",),
      ("Pra treinar ou usar no dia a dia",)),

    # Moda e acessórios
    T("tênis", "m", "calça para andar, treinar ou passear", ("tenis",),
      ("Pra renovar o par", "Tem espaço pra mais um tênis aí?")),
    T("camiseta", "f", "roupa do dia a dia",
      ("camiseta", "camisetas", "camisa"), ("Pra renovar o guarda-roupa",)),
    T("blusa", "f", "roupa do dia a dia", ("blusa", "blusinha"), ("Pra renovar o guarda-roupa",)),
    T("calça", "f", "roupa do dia a dia", ("calca jeans", "calca"), ("Pra renovar o guarda-roupa",)),
    T("short", "m", "roupa para o calor", ("short", "shorts", "bermuda"),
      ("Pra usar nos dias quentes",)),
    T("kit de cuecas", "m", "repõe a gaveta", ("cueca", "cuecas"), ("Pra renovar a gaveta",)),
    T("kit de meias", "m", "repõe a gaveta", ("meia", "meias", "pares meias"),
      ("Pra dar fim nas meias sem par",)),
    T("mochila", "f", "leva as coisas nas costas", ("mochila",),
      ("Pra carregar tudo no dia a dia", "Pra escola, trabalho ou viagem")),
    T("mala", "f", "leva a roupa na viagem", ("mala de bordo", "mala de viagem", "mala"),
      ("Pra próxima viagem", "Tem viagem marcada?")),
    T("colar", "m", "acessório para o pescoço", ("colar",), ("Pra usar ou presentear",)),
    T("par de alianças", "m", "anéis para o casal", ("aliancas", "par aliancas"), ("Pro casal",)),

    # Criança e bebê
    T("carrinho elétrico infantil", "m", "brinquedo em que a criança passeia",
      ("carrinho eletrico", "carrinho jipe eletrico", "jipe infantil", "jipe eletrico", "moto eletrica"),
      ("Pra criançada passear", "Pra criança dirigir no quintal"), "infantil"),
    T("triciclo infantil", "m", "brinquedo em que a criança passeia", ("triciclo",),
      ("Pra criançada passear", "Pra brincar no quintal"), "infantil"),
    T("patinete infantil", "m", "brinquedo em que a criança passeia", ("patinete",),
      ("Pra criançada passear", "Pra brincar no quintal"), "infantil"),
    T("patinete", "m", "transporte curto na cidade", ("patinete",), ("Pra andar por perto sem carro",)),
    T("hoverboard", "m", "prancha elétrica de duas rodas", ("hoverboard", "skate eletrico"),
      ("Pra passear sobre duas rodas",)),
    T("cama elástica", "f", "brinquedo de pular", ("cama elastica", "pula pula"),
      ("Pra criançada pular em casa",)),
    T("carrinho de bebê", "m", "leva o bebê para passear",
      ("carrinho de passeio bebe", "carrinho de bebe", "carrinho bebe", "travel system"),
      ("Pra passear com o bebê",)),
    T("berço", "m", "serve para o bebê dormir", ("berco",), ("Pro quartinho do bebê",)),
    T("fralda", "f", "higiene do bebê", ("fralda", "fraldas"), ("Pra repor o estoque do bebê",)),
    T("lenço umedecido", "m", "limpa o bebê na troca de fralda",
      ("lencos umedecidos", "lenco umedecido"), ("Pra troca de fralda", "Pra repor o estoque do bebê")),
    T("carrinho Hot Wheels", "m", "miniatura para brincar ou colecionar",
      ("carros sortidos hot wheels", "hot wheels", "pacote 5 carros"),
      ("Pra brincar ou colecionar",)),
    T("kit Pokémon", "m", "cartas para jogar e colecionar", ("pokemon", "combo booster pokemon"),
      ("Pra quem coleciona cartas",)),
    T("jogo de tabuleiro", "m", "diversão em grupo na mesa", ("jogo de tabuleiro",),
      ("Pra reunir a turma na mesa",)),
    T("LEGO", "m", "monta e brinca", ("lego",), ("Pra montar com calma",)),

    # Pet, leitura e mercado
    T("ração", "f", "alimenta cães e gatos", ("racao",),
      ("Pra repor o pote do pet", "A ração tá acabando aí?")),
    T("areia para gato", "f", "banheiro do gato", ("areia para gato", "areia higienica"),
      ("Pra caixinha do gato",)),
    T("livro", "m", "leitura", ("livro", "livros", "box livros"),
      ("Pra sua próxima leitura", "Tem lugar na estante?")),
    T("café", "m", "bebida do dia a dia", ("cafe em graos", "cafe em po", "cafe torrado"),
      ("Pro café de todo dia",)),
    T("azeite", "m", "tempero", ("azeite",), ("Pra repor na cozinha",)),
    T("whisky", "m", "bebida alcoólica", ("whisky", "whiskey", "bourbon whiskey", "uisque")),
    T("vinho", "m", "bebida alcoólica", ("vinho", "reservado carmenere")),
    T("gin", "m", "bebida alcoólica", ("gin",)),
    T("cerveja", "f", "bebida alcoólica", ("cerveja",)),
)

# Saúde, remédio e uso íntimo: o post abre direto no nome do produto.
_SEM_CHAMADA = ("intimo", "intima", "comprimidos", "cirurgica", "cirurgico", "saude animal",
                "luva nitrilica", "sexual", "vibrador", "gestante", "emagrecedor", "termogenico")
# Antes do tipo, indicam peça ou acessório ("Suporte para monitor").
_ACESSORIOS = tuple(t for t in desempenho._TERMOS_ACESSORIO if t not in ("carregador", "protetor")) + (
    "para", "p", "compativeis", "refil", "peca", "tampa", "forma", "papel", "mesa", "bolsa",
    "filtro para", "controle remoto", "bateria", "adesivo", "botao", "cesto", "borracha")
_PALAVRAS_ANTES = 5


def _posicao(titulo, termo):
    achado = re.search(rf"(?<![a-z0-9]){re.escape(termo)}(?![a-z0-9])", titulo)
    return achado.start() if achado else None


def reconhecer(oferta):
    """Tipo do catálogo para a oferta (ou título); None se não houver certeza."""
    if isinstance(oferta, dict):
        oferta = oferta.get("productName") or oferta.get("titulo")
    titulo = desempenho._normalizar(oferta)
    if sem_chamada(titulo) or titulo.startswith("tenis de mesa"):
        return None
    achados = []
    for ordem, tipo in enumerate(_CATALOGO):
        if tipo.exige and tipo.exige not in titulo:
            continue
        for termo in tipo.termos:
            posicao = _posicao(titulo, termo)
            if posicao is not None:
                achados.append((posicao, -len(termo), ordem))
    if not achados:
        return None
    posicao, _, ordem = min(achados)
    tipo, antes = _CATALOGO[ordem], titulo[:posicao].split()
    if len(antes) > _PALAVRAS_ANTES or (tipo.ingrediente and "com" in antes):
        return None
    if any(_posicao(titulo[:posicao], termo) is not None for termo in _ACESSORIOS):
        return None
    return tipo


def sem_chamada(titulo) -> bool:
    """Produto que não recebe chamada de propósito (saúde, remédio, uso íntimo)."""
    titulo = desempenho._normalizar(titulo)
    return any(_posicao(titulo, termo) is not None for termo in _SEM_CHAMADA)


def sem_tipo(oferta) -> bool:
    """Falta incluir no catálogo (o bot anota o título no registro da rodada)."""
    titulo = oferta.get("productName") if isinstance(oferta, dict) else oferta
    return bool(titulo) and not sem_chamada(titulo) and reconhecer(oferta) is None
