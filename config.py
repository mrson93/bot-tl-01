"""Le as configuracoes do arquivo .env e deixa disponiveis para o resto do bot."""
import os
import re
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()  # carrega o arquivo .env que fica ao lado deste codigo


def _get(nome, padrao=""):
    return os.getenv(nome, padrao).strip()


def _int(nome, padrao):
    try:
        return int(_get(nome) or padrao)
    except ValueError:
        return padrao


def _float(nome, padrao):
    try:
        return float((_get(nome) or padrao))
    except ValueError:
        return padrao


def _bool(nome, padrao=False):
    valor = _get(nome)
    if not valor:
        return bool(padrao)
    return valor.lower() in {"1", "true", "yes", "sim", "on"}


def _normalizar_canal(valor: str) -> str:
    """Aceita @usuario, link t.me/usuario ou ID numerico e devolve o formato
    que o Telegram entende (@usuario ou -100...)."""
    valor = valor.strip()
    if not valor:
        return valor
    # link do tipo https://t.me/usuario  ->  @usuario
    if "t.me/" in valor:
        parte = valor.split("t.me/", 1)[1].strip("/")
        # links privados (com + ou joinchat) NAO servem como destino de postagem
        if parte.startswith("+") or parte.startswith("joinchat"):
            return valor  # deixa como esta; validar() vai avisar
        return "@" + parte
    # ja e ID numerico (ex: -1001234567890)
    if valor.lstrip("-").isdigit():
        return valor
    # ja veio como @usuario ou usuario simples
    return valor if valor.startswith("@") else "@" + valor


# --- Telegram ---
TELEGRAM_BOT_TOKEN = _get("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHANNEL = _normalizar_canal(_get("TELEGRAM_CHANNEL"))
# id de rastreio so deste canal (crie no painel da loja). Vazio = usa o padrao.
TELEGRAM_TRACKING_ID = _get("TELEGRAM_TRACKING_ID")

# --- Bluesky ---
BLUESKY_HANDLE = _get("BLUESKY_HANDLE")          # ex: seucanal.bsky.social
BLUESKY_APP_PASSWORD = _get("BLUESKY_APP_PASSWORD")  # senha de app (Settings > App Passwords)
BLUESKY_PDS = _get("BLUESKY_PDS") or "https://bsky.social"
IMAGEM_HOSTS_PERMITIDOS = tuple(
    host.strip().lower() for host in (
        _get("IMAGEM_HOSTS_PERMITIDOS")
        or "cf.shopee.com.br,img.susercontent.com,aliexpress-media.com,alicdn.com,m.media-amazon.com,images-na.ssl-images-amazon.com,http2.mlstatic.com,mla-s2-p.mlstatic.com"
    ).split(",") if host.strip()
)
# id de rastreio so deste canal (crie no painel da loja). Vazio = usa o padrao.
BLUESKY_TRACKING_ID = _get("BLUESKY_TRACKING_ID")

# --- Facebook Page (Graph API) ---
# Comeca desligado: criar o aplicativo na Meta nao autoriza publicacoes ate que
# o ID e o token da pagina sejam configurados com pages_manage_posts.
FACEBOOK_ATIVO = _bool("FACEBOOK_ATIVO", False)
FACEBOOK_PAGE_ID = _get("FACEBOOK_PAGE_ID")
FACEBOOK_PAGE_ACCESS_TOKEN = _get("FACEBOOK_PAGE_ACCESS_TOKEN")
FACEBOOK_GRAPH_API_VERSION = _get("FACEBOOK_GRAPH_API_VERSION") or "v26.0"
FACEBOOK_TRACKING_ID = _get("FACEBOOK_TRACKING_ID") or "facebook"
# Zero desativa apenas o limite configurável; a proteção obrigatória de
# 30 publicações por 24 h e as cotas por turno no Buffer continuam ativas.
FACEBOOK_MAX_POSTS_DIA = max(0, _int("FACEBOOK_MAX_POSTS_DIA", 30))
# Fração do limite diário que pode sair antes das 18h; o resto fica para o
# pico (18h-1h), onde os cliques rendem 4-10x mais (16/12/2026: as 10 vagas
# acabavam às 13h30 e o Facebook ficava parado à noite).
FACEBOOK_FRACAO_ATE_18H = min(1.0, max(0.0, _float("FACEBOOK_FRACAO_ATE_18H", 0.4)))
# Posts do feed pelo Buffer (antigo); o padrão é direto pela Graph API.
FACEBOOK_VIA_BUFFER = _bool("FACEBOOK_VIA_BUFFER", False)
# Página do Facebook só com o Top 5 (TOP5_HORAS), um álbum por vez: sem as
# ofertas avulsas, o resumo de cupons e o carrossel (26/12/2026).
FACEBOOK_SO_TOP5 = _bool("FACEBOOK_SO_TOP5", True)
# Chamadas ao Buffer em 24 h (só o X usa). O plano grátis dá 1.000 em 30 dias
# por canal conectado; o bot ainda reparte o saldo do mês pelos dias.
BUFFER_MAX_CHAMADAS_DIA = max(0, _int("BUFFER_MAX_CHAMADAS_DIA", 90))
# O X recebe as ofertas em tempo real, menos as mais fracas: a nota precisa
# estar acima deste percentil das últimas publicadas. Saem ~55 por dia e o X
# aceita até 50 de conta não verificada, então uma parte pequena fica de fora.
BUFFER_NOTA_PERCENTIL = max(0.0, min(95.0, _float("BUFFER_NOTA_PERCENTIL", 20)))
BUFFER_CANAIS = ("Facebook", "X")
# Perfil novo no X: quando ele começa a postar (AAAA-MM-DD ou AAAA-MM-DDTHH:MM,
# hora de Brasília). Antes, nada sai no X; depois, ritmo normal. Vazio: sem data.
X_ESTREIA_EM = _get("X_ESTREIA_EM")
# Decisão do dono (01/01/2027): no X só ofertas e cupons. Ficam fora o "Espere um
# pouco", o Raio-X, a oferta do dia e o convite do Telegram ("false" traz de volta).
X_SO_OFERTAS_E_CUPONS = _bool("X_SO_OFERTAS_E_CUPONS", True)
# Oferta que teve cliques de verdade volta uma vez no dia seguinte, em outro
# horário, se o preço não subiu.
REPOST_CLICADAS_ATIVO = _bool("REPOST_CLICADAS_ATIVO", True)
REPOST_CLICADAS_MIN_CLIQUES = max(1, _int("REPOST_CLICADAS_MIN_CLIQUES", 3))
REPOST_CLICADAS_POR_DIA = max(0, _int("REPOST_CLICADAS_POR_DIA", 3))
# Repescagem (oferta postada há DIAS_ANTES_DE_REPETIR dias ou mais, usada
# quando faltam inéditas): só volta quem teve pelo menos este número de
# cliques nos últimos REPESCAGEM_DIAS_CLIQUES dias; as mais clicadas primeiro.
REPESCAGEM_MIN_CLIQUES = max(1, _int("REPESCAGEM_MIN_CLIQUES", 1))
# Repescagem sem cliques ("boa oferta de novo"): volta depois de N dias se o
# desconto do dia for alto e o preço não subiu; poucas por dia.
REPESCAGEM_BOA_DIAS = max(1, _int("REPESCAGEM_BOA_DIAS", 21))
REPESCAGEM_BOA_DESCONTO = max(0.0, _float("REPESCAGEM_BOA_DESCONTO", 30))
REPESCAGEM_BOA_POR_DIA = max(0, _int("REPESCAGEM_BOA_POR_DIA", 3))
# Produtos que o Botize postou no canal ficam fora do bot por N horas (0 desliga).
BOTIZE_DEDUPE_HORAS = max(0, _int("BOTIZE_DEDUPE_HORAS", 48))
REPESCAGEM_DIAS_CLIQUES = max(1, _int("REPESCAGEM_DIAS_CLIQUES", 30))
# Antes deste momento (deploy do filtro "só cliques do Brasil", 15/11/2026) os
# cliques eram quase todos robôs de datacenter: não contam para a repescagem.
REPESCAGEM_CLIQUES_DESDE = _int("REPESCAGEM_CLIQUES_DESDE", 1794704400)

# --- Instagram Stories (Graph API via Pagina do Facebook) ---
# Reutiliza o token protegido da Pagina, mas fica desligado ate o primeiro
# teste real. O ID da conta profissional e descoberto pela propria Graph API.
INSTAGRAM_STORIES_ATIVO = _bool("INSTAGRAM_STORIES_ATIVO", False)
INSTAGRAM_TRACKING_ID = _get("INSTAGRAM_TRACKING_ID") or "instagram"
INSTAGRAM_USERNAME = (_get("INSTAGRAM_USERNAME") or "ofertascanaltabarato").lstrip("@").lower()
INSTAGRAM_MAX_STORIES_DIA = max(0, _int("INSTAGRAM_MAX_STORIES_DIA", 45))
INSTAGRAM_DIRECT_ATIVO = _bool("INSTAGRAM_DIRECT_ATIVO", False)
INSTAGRAM_CONTAINER_TENTATIVAS = max(
    1, min(30, _int("INSTAGRAM_CONTAINER_TENTATIVAS", 15))
)

# --- Shopee ---
SHOPEE_APP_ID = _get("SHOPEE_APP_ID")
SHOPEE_SECRET = _get("SHOPEE_SECRET")
SHOPEE_SUBID = _get("SHOPEE_SUBID") or "telegram"
SHOPEE_ATIVA = _bool("SHOPEE_ATIVA", True)
PESO_SHOPEE = _float("PESO_SHOPEE", 1.0)
PERCENTUAL_SHOPEE = _float("PERCENTUAL_SHOPEE", 30)
# Listas usadas na busca: 0 = padrao (mais variedade e comissao maior),
# 2 = campeoes de venda (muito mais popular, comissao menor). Buscamos as duas
# e deixamos a pontuacao escolher. SHOPEE_PAGES vale por lista.
SHOPEE_LIST_TYPES = [int(x) for x in (_get("SHOPEE_LIST_TYPES") or "0,2").split(",")
                     if x.strip().lstrip("-").isdigit()]
SHOPEE_KEYWORD = _get("SHOPEE_KEYWORD")
SHOPEE_KEYWORDS = tuple(x.strip() for x in _get("SHOPEE_KEYWORDS").split("|") if x.strip())[:16]
SHOPEE_FETCH_LIMIT = _int("SHOPEE_FETCH_LIMIT", 50)
# quantas paginas buscar por rodada (mais paginas = mais ofertas ineditas)
SHOPEE_PAGES = _int("SHOPEE_PAGES", 3)
# No pico, reserva a primeira vaga da rodada para um item da lista oficial de
# campeões. O histórico local estima a aceleração de vendas em 1 e 7 dias.
PICO_PRIORIZA_MAIS_VENDIDOS = _bool("PICO_PRIORIZA_MAIS_VENDIDOS", False)
PICO_JANELA_VENDAS_DIAS = max(1, min(30, _int("PICO_JANELA_VENDAS_DIAS", 7)))

# Campanha recorrente do programa Shopee VIP. O link ja vem pronto do painel
# afiliado; os dias seguem datetime.weekday() (0=segunda, 6=domingo).
SHOPEE_VIP_URL = _get("SHOPEE_VIP_URL")
SHOPEE_VIP_ATIVO = _bool("SHOPEE_VIP_ATIVO", True)
SHOPEE_VIP_DIAS = [int(x) for x in (_get("SHOPEE_VIP_DIAS") or "0,2,5").split(",")
                   if x.strip().isdigit() and 0 <= int(x) <= 6]
SHOPEE_VIP_HORAS = [int(x) for x in (_get("SHOPEE_VIP_HORAS") or "10,11,19,20").split(",")
                    if x.strip().isdigit() and 0 <= int(x) <= 23]


def _dias(nome, padrao):
    return [int(x) for x in (_get(nome) or padrao).split(",")
            if x.strip().isdigit() and 0 <= int(x) <= 6]


def _horas(nome, padrao):
    return [int(x) for x in (_get(nome) or padrao).split(",")
            if x.strip().isdigit() and 0 <= int(x) <= 23]


# Mesma campanha recorrente para a assinatura da Amazon (Prime), em dias
# diferentes do Shopee VIP para não repetir no mesmo dia. O link do Prime é o
# mesmo usado nas ofertas exclusivas Prime.
AMAZON_PRIME_ATIVO = _bool("AMAZON_PRIME_ATIVO", True)
AMAZON_PRIME_DIAS = _dias("AMAZON_PRIME_DIAS", "1,4")
AMAZON_PRIME_HORAS = _horas("AMAZON_PRIME_HORAS", "12,13,20,21")
# Cartão Amazon: a Amazon paga ao associado por cartão aprovado pedido pelo
# link dele (programa "Recompensa do Cartão Amazon"). Dias livres das outras
# campanhas; o cupom AFILIADO35 vale para quem pedir o cartão após 19/11/2026.
CARTAO_AMAZON_URL = _get("CARTAO_AMAZON_URL") or (
    f"https://www.amazon.com.br/associadoscartaoamazon?tag={_get('AMAZON_ASSOCIATE_TAG')}"
    if _get("AMAZON_ASSOCIATE_TAG") else "")
CARTAO_AMAZON_ATIVO = _bool("CARTAO_AMAZON_ATIVO", True)
CARTAO_AMAZON_DIAS = _dias("CARTAO_AMAZON_DIAS", "3,6")
CARTAO_AMAZON_HORAS = _horas("CARTAO_AMAZON_HORAS", "12,13,20,21")
CARTAO_AMAZON_CUPOM = _get("CARTAO_AMAZON_CUPOM") or "AFILIADO35"

# Passe de convidado do Claude Pro (1 semana grátis). Só sai por disparo
# manual: são poucos passes, então não há dias nem horas automáticos.
CLAUDE_PRO_URL = _get("CLAUDE_PRO_URL")
CLAUDE_PRO_ATIVO = _bool("CLAUDE_PRO_ATIVO", True)
CLAUDE_PRO_DIAS = _dias("CLAUDE_PRO_DIAS", "")
CLAUDE_PRO_HORAS = _horas("CLAUDE_PRO_HORAS", "")
# Convite do canal do Telegram, publicado no Bluesky: o Telegram tinha só 82
# inscritos e o Bluesky é onde está a audiência.
# Divulgação do bot público de alertas de preço (@TaBaratoAlertaDePrecoBot).
ALERTA_BOT_URL = _get("ALERTA_BOT_URL") or "https://t.me/TaBaratoAlertaDePrecoBot?start=canal"
ALERTA_BOT_ATIVO = _bool("ALERTA_BOT_ATIVO", True)
# Botão "Avisar quando baixar" nas ofertas do canal (lojas com leitura pela API).
ALERTA_BOT_USUARIO = _get("ALERTA_BOT_USUARIO") or "TaBaratoAlertaDePrecoBot"
ALERTA_BOT_BOTAO_POSTS = _bool("ALERTA_BOT_BOTAO_POSTS", True)
ALERTA_BOT_DIAS = _dias("ALERTA_BOT_DIAS", "1,4")
ALERTA_BOT_HORAS = _horas("ALERTA_BOT_HORAS", "15,16")
ALERTA_BOT_BLUESKY_URL = "https://t.me/TaBaratoAlertaDePrecoBot?start=bluesky"
ALERTA_BOT_BLUESKY_ATIVO = _bool("ALERTA_BOT_BLUESKY_ATIVO", True)
ALERTA_BOT_BLUESKY_DIAS = _dias("ALERTA_BOT_BLUESKY_DIAS", "0,1,2,3,4,5,6")
ALERTA_BOT_BLUESKY_HORAS = _horas("ALERTA_BOT_BLUESKY_HORAS", "20,21")
CONVITE_TELEGRAM_URL = _get("CONVITE_TELEGRAM_URL") or "https://t.me/CanalTaBarato"
CONVITE_TELEGRAM_ATIVO = _bool("CONVITE_TELEGRAM_ATIVO", True)
CONVITE_TELEGRAM_DIAS = _dias("CONVITE_TELEGRAM_DIAS", "0,3,6")
CONVITE_TELEGRAM_HORAS = _horas("CONVITE_TELEGRAM_HORAS", "18,19")
# Post do dia: a melhor oferta do dia vai ao Bluesky e ao X com o convite do canal.
POST_DO_DIA_ATIVO = _bool("POST_DO_DIA_ATIVO", True)
POST_DO_DIA_DIAS = _dias("POST_DO_DIA_DIAS", "0,1,2,3,4,5,6")
POST_DO_DIA_HORAS = _horas("POST_DO_DIA_HORAS", "21,22")
# Reels: vídeo curto de uma oferta com queda real (Instagram e Facebook).
REELS_ATIVO = _bool("REELS_ATIVO", True)
REELS_HORAS = _horas("REELS_HORAS", "12,19")
REELS_FACEBOOK_ATIVO = _bool("REELS_FACEBOOK_ATIVO", True)
REELS_DESCONTO_MINIMO = max(5, min(80, _int("REELS_DESCONTO_MINIMO", 20)))
REELS_DIAS_SEM_REPETIR = max(1, min(90, _int("REELS_DIAS_SEM_REPETIR", 14)))
REELS_CATEGORIAS_PRIORIDADE = {
    item.strip().lower() for item in
    (_get("REELS_CATEGORIAS_PRIORIDADE") or "casa,cozinha").split(",") if item.strip()
}
REELS_HASHTAGS = " ".join((_get("REELS_HASHTAGS")
                           or "#achadinhos #achadinhosdacasa #ofertas #promoção #casa").split()[:5])
REELS_ESPERA_TENTATIVAS = max(1, min(60, _int("REELS_ESPERA_TENTATIVAS", 30)))
REELS_ESPERA_SEGUNDOS = max(1, min(10, _int("REELS_ESPERA_SEGUNDOS", 4)))
# Carrossel: 5 achados num tema, 1 por dia; links na página /achados (bio).
CAROSSEL_ATIVO = _bool("CAROSSEL_ATIVO", True)
CAROSSEL_HORAS = _horas("CAROSSEL_HORAS", "20")
CAROSSEL_FACEBOOK_ATIVO = _bool("CAROSSEL_FACEBOOK_ATIVO", True)
CAROSSEL_DESCONTO_MINIMO = max(5, min(80, _int("CAROSSEL_DESCONTO_MINIMO", 15)))
CAROSSEL_DIAS_SEM_REPETIR = max(1, min(90, _int("CAROSSEL_DIAS_SEM_REPETIR", 14)))
# O mesmo tema só volta depois disso (salvo se nenhum outro fechar 5 achados).
CAROSSEL_DIAS_SEM_REPETIR_TEMA = max(0, min(30, _int("CAROSSEL_DIAS_SEM_REPETIR_TEMA", 7)))
CAROSSEL_HASHTAGS = " ".join((_get("CAROSSEL_HASHTAGS")
                              or "#achadinhos #achadinhosdacasa #ofertas #promoção #comprinhas").split()[:5])

# Top 5 numerado nos Stories. Ligado, substitui os Stories avulsos.
# Raio-X dos descontos: anunciado contra medido, uma vez por semana (0 = segunda, 6 = domingo).
BALANCO_ATIVO = _bool("BALANCO_ATIVO", True)
BALANCO_DIAS = _dias("BALANCO_DIAS", "6")
BALANCO_HORAS = _horas("BALANCO_HORAS", "18,19,20")
# "Espere um pouco": um produto conhecido acima do preço normal, com o botão do alerta.
ESPERE_ATIVO = _bool("ESPERE_ATIVO", True)
# Por quantos dias a oferta postada no Telegram é acompanhada, para avisar no próprio
# post se o preço subir ou o produto acabar (acompanha_post.py). Zero desliga.
AVISO_POST_DIAS = max(0, min(7, _int("AVISO_POST_DIAS", 3)))
# Mini gráfico do preço dia a dia na arte, só nas quedas comprovadas (grafico_preco.py).
GRAFICO_PRECO_ATIVO = _bool("GRAFICO_PRECO_ATIVO", True)
ESPERE_HORAS = _horas("ESPERE_HORAS", "9,10,11")
TOP5_ATIVO = _bool("TOP5_ATIVO", False)
TOP5_HORAS = _horas("TOP5_HORAS", "12,19")
# Com o Top 5 ligado, volta também o Story de cada oferta, só junto com o post
# do Telegram e com o link curto (canaltabarato.com.br/237) na arte.
STORIES_OFERTAS_ATIVO = _bool("STORIES_OFERTAS_ATIVO", False)

# Story de cada oferta no privado do dono, para postar com a figurinha de link.
STORY_PRONTO_ATIVO = _bool("STORY_PRONTO_ATIVO", False)

# --- AliExpress (API de afiliado) ---
ALIEXPRESS_APP_KEY = _get("ALIEXPRESS_APP_KEY")
ALIEXPRESS_APP_SECRET = _get("ALIEXPRESS_APP_SECRET")
ALIEXPRESS_TRACKING_ID = _get("ALIEXPRESS_TRACKING_ID") or "default"
# O subID do site deve existir no painel de afiliados do AliExpress. Se não
# houver um próprio, use o padrão em vez de repetir uma tentativa inválida.
ALIEXPRESS_SITE_TRACKING_ID = _get("ALIEXPRESS_SITE_TRACKING_ID") or ALIEXPRESS_TRACKING_ID
ALIEXPRESS_ATIVA = _bool("ALIEXPRESS_ATIVA", True)
PESO_ALIEXPRESS = _float("PESO_ALIEXPRESS", 1.0)
PERCENTUAL_ALIEXPRESS = _float("PERCENTUAL_ALIEXPRESS", 15)
ALIEXPRESS_KEYWORD = _get("ALIEXPRESS_KEYWORD")
ALIEXPRESS_KEYWORDS = tuple(x.strip() for x in _get("ALIEXPRESS_KEYWORDS").split("|") if x.strip())[:8]
ALIEXPRESS_SORT = _get("ALIEXPRESS_SORT") or "LAST_VOLUME_DESC"
ALIEXPRESS_FETCH_LIMIT = _int("ALIEXPRESS_FETCH_LIMIT", 40)
# quantas paginas buscar por rodada (mais paginas = mais chance de achar ineditas)
ALIEXPRESS_PAGES = _int("ALIEXPRESS_PAGES", 3)
ALIEXPRESS_SHIP_TO = _get("ALIEXPRESS_SHIP_TO") or "BR"
ALIEXPRESS_CURRENCY = _get("ALIEXPRESS_CURRENCY") or "BRL"
ALIEXPRESS_LANGUAGE = _get("ALIEXPRESS_LANGUAGE") or "pt"

# --- Amazon (Creators API) ---
AMAZON_CREDENTIAL_ID = _get("AMAZON_CREDENTIAL_ID")
AMAZON_CREDENTIAL_SECRET = _get("AMAZON_CREDENTIAL_SECRET")
AMAZON_ASSOCIATE_TAG = _get("AMAZON_ASSOCIATE_TAG")
# Página de teste grátis do Prime (Prime Video incluso), com a tag de afiliado.
# Vai nos posts de ofertas exclusivas para membros Prime.
AMAZON_PRIME_TESTE_URL = _get("AMAZON_PRIME_TESTE_URL") or (
    f"https://www.amazon.com.br/amazonprime?tag={AMAZON_ASSOCIATE_TAG}"
    if AMAZON_ASSOCIATE_TAG else "")
# Tag da Amazon por canal, no formato "telegram=xxx-20,bsky=yyy-20". A chave é
# o TRACKING_ID do canal; canal sem tag aqui usa AMAZON_ASSOCIATE_TAG. As tags
# precisam existir no painel de Associados, senão a venda não é paga.
AMAZON_TAGS_CANAIS = {
    chave.strip(): valor.strip()
    for chave, _, valor in (
        item.partition("=") for item in (_get("AMAZON_TAGS_CANAIS") or "").split(",")
    )
    if chave.strip() and re.fullmatch(r"[a-z0-9-]{3,40}-2[01]", valor.strip())
}
# Etiqueta (matt_word) do Mercado Livre por canal: "telegram=tbtelegram,bsky=tbbluesky".
# Chave = TRACKING_ID do canal; canal sem etiqueta usa a de MERCADOLIVRE_AFILIADO_PARAMETROS.
MERCADOLIVRE_ETIQUETAS_CANAIS = {
    chave.strip(): valor.strip()
    for chave, _, valor in (
        item.partition("=") for item in (_get("MERCADOLIVRE_ETIQUETAS_CANAIS") or "").split(",")
    )
    if chave.strip() and re.fullmatch(r"[A-Za-z0-9_-]{2,40}", valor.strip())
}
AMAZON_LIST_URL = _get("AMAZON_LIST_URL")
AMAZON_LIST_SOURCE_TAGS = tuple(
    tag.strip() for tag in (_get("AMAZON_LIST_SOURCE_TAGS") or "").split(",")
    if tag.strip()
)
AMAZON_ATIVA = _bool("AMAZON_ATIVA", False)
PESO_AMAZON = _float("PESO_AMAZON", 1.0)
PERCENTUAL_AMAZON = _float("PERCENTUAL_AMAZON", 25)
AMAZON_MARKETPLACE = _get("AMAZON_MARKETPLACE") or "www.amazon.com.br"
AMAZON_KEYWORD = _get("AMAZON_KEYWORD")
# Termos da busca pela Creators API (um por bloco de 6 h). Com a lista configurada,
# a busca só completa a lista e a busca da extensão.
AMAZON_KEYWORDS = tuple(x.strip() for x in (_get("AMAZON_KEYWORDS") or (
    "fone bluetooth|air fryer|smartwatch|kindle|echo dot|perfume|ferramentas|brinquedos"
)).split("|") if x.strip())[:8]
# Páginas (10 produtos cada) da busca pela API quando há lista da Amazon.
AMAZON_API_PAGINAS_EXTRA = max(0, min(3, _int("AMAZON_API_PAGINAS_EXTRA", 1)))
AMAZON_SEARCH_INDEX = _get("AMAZON_SEARCH_INDEX")
AMAZON_SORT = _get("AMAZON_SORT") or "Featured"
AMAZON_PAGES = _int("AMAZON_PAGES", 3)
AMAZON_FETCH_LIMIT = max(1, min(100, _int("AMAZON_FETCH_LIMIT", 100)))
# Quando a vitrine recusa a leitura (503), usa a última leitura boa até esta idade.
AMAZON_LISTA_RESERVA_MINUTOS = max(0, _int("AMAZON_LISTA_RESERVA_MINUTOS", 1440))
# Cópia da lista enviada pela extensão do navegador ao site: vale até esta idade.
# Zero desliga e o bot volta a ler sempre a Amazon direto.
AMAZON_LISTA_SITE_MINUTOS = max(0, _int("AMAZON_LISTA_SITE_MINUTOS", 1440))
# Ofertas do Dia lidas pela busca automática da extensão: usadas enquanto a
# leitura tiver até N minutos (0 desliga). A lista de curadoria tem prioridade.
AMAZON_OFERTAS_AUTO_MINUTOS = max(0, _int("AMAZON_OFERTAS_AUTO_MINUTOS", 1440))
# Preço e estoque conferidos pela extensão pouco antes do post (conferencia.py).
CONFERENCIA_ATIVA = _bool("CONFERENCIA_ATIVA", True)
# Mesmo produto mais barato em outra loja: posta a mais barata (outras_lojas.py).
COMPARAR_LOJAS_ATIVO = _bool("COMPARAR_LOJAS_ATIVO", True)

# --- Mercado Livre (lista publica de recomendacoes do afiliado) ---
MERCADOLIVRE_LIST_URL = _get("MERCADOLIVRE_LIST_URL")
MERCADOLIVRE_ATIVA = _bool("MERCADOLIVRE_ATIVA", True)
PESO_MERCADOLIVRE = _float("PESO_MERCADOLIVRE", 1.0)
PERCENTUAL_MERCADOLIVRE = _float("PERCENTUAL_MERCADOLIVRE", 30)
MERCADOLIVRE_FETCH_LIMIT = max(1, min(150, _int("MERCADOLIVRE_FETCH_LIMIT", 150)))
# API oficial (mais vendidos por categoria). Credenciais via scripts/autorizar_mercadolivre.py.
MERCADOLIVRE_CLIENT_ID = _get("MERCADOLIVRE_CLIENT_ID")
MERCADOLIVRE_CLIENT_SECRET = _get("MERCADOLIVRE_CLIENT_SECRET")
MERCADOLIVRE_REFRESH_TOKEN = _get("MERCADOLIVRE_REFRESH_TOKEN")
# Parâmetros do link de afiliado (ex.: "matt_word=SEUNOME&matt_tool=123"). Sem
# eles, os mais vendidos da API não são publicados.
MERCADOLIVRE_AFILIADO_PARAMETROS = _get("MERCADOLIVRE_AFILIADO_PARAMETROS")
MERCADOLIVRE_CATEGORIAS = tuple(c.strip().upper() for c in (
    _get("MERCADOLIVRE_CATEGORIAS")
    or "MLB1574,MLB5726,MLB1000,MLB264586,MLB1051,MLB1246,MLB1276,MLB263532,MLB3937,MLB1132,MLB1071,MLB1430"
).split(",") if c.strip())
# Idade máxima (em horas) da cópia de mais vendidos que a extensão do
# navegador envia ao site; usada quando a API do Mercado Livre não traz ofertas.
MERCADOLIVRE_COPIA_MAX_HORAS = max(1, _int("MERCADOLIVRE_COPIA_MAX_HORAS", 3))
# Idade máxima (em minutos) de cada produto da cópia, contada da hora em que a
# extensão o leu: preço do Mercado Livre muda rápido, e preço velho no post
# vira reclamação ("o preço não é esse").
MERCADOLIVRE_ITEM_MAX_MINUTOS = max(10, _int("MERCADOLIVRE_ITEM_MAX_MINUTOS", 90))
# Quantas categorias da lista acima a API lê por rodada (revezando entre elas).
MERCADOLIVRE_CATEGORIAS_POR_RODADA = max(1, _int("MERCADOLIVRE_CATEGORIAS_POR_RODADA", 4))

# --- Filtros ("o que e uma boa oferta") ---
MIN_DISCOUNT = _float("MIN_DISCOUNT", 15)
MIN_RATING = _float("MIN_RATING", 4.5)
MIN_SALES = _int("MIN_SALES", 50)
# Shopee: o feed da API traz poucos itens com 50+ vendas e a rodada ficava sem
# oferta; a nota mínima continua valendo.
# 26/12/2026: com 100 vendas passavam 3 ofertas em 9 buscas; com 20, 34 em 8.
SHOPEE_MIN_SALES = _int("SHOPEE_MIN_SALES", 20)
# Abaixo de MIN_DISCOUNT, a Shopee só entra com vendas fortes
# (VENDAS_EXCECAO_DESCONTO e nota 4,8).
SHOPEE_MIN_DISCOUNT = _float("SHOPEE_MIN_DISCOUNT", 10)
SHOPEE_MIN_RATING = _float("SHOPEE_MIN_RATING", 4.7)
MIN_PRICE = _float("MIN_PRICE", 10)
# quanto a venda precisa render de comissao (preco x taxa) para valer o post
MIN_GANHO = _float("MIN_GANHO", 0)
# quantos dias uma oferta fica "de molho" antes de poder ser repetida
DIAS_ANTES_DE_REPETIR = _int("DIAS_ANTES_DE_REPETIR", 7)
QUEDA_PRECO_REPOST_PERCENT = _float("QUEDA_PRECO_REPOST_PERCENT", 15)
# quanto a comissao pesa na escolha da oferta. 0 = so desconto (comportamento
# antigo); 1 = uma comissao de 40%% multiplica a nota por 1.4.
PESO_COMISSAO = _float("PESO_COMISSAO", 1.0)
# O histórico só influencia a fila enquanto estiver recente.
DESEMPENHO_MAX_DIAS = _int("DESEMPENHO_MAX_DIAS", 14)
# Quantas publicações recentes entram na proteção de variedade.
DIVERSIDADE_JANELA_POSTS = max(1, _int("DIVERSIDADE_JANELA_POSTS", 6))
MAX_POSTS_CATEGORIA_NA_JANELA = max(
    0, _int("MAX_POSTS_CATEGORIA_NA_JANELA", 2)
)
SIMILARIDADE_MAXIMA = _float("SIMILARIDADE_MAXIMA", 0.55)
# Protecao adicional contra o mesmo produto reaparecer com outro itemId, URL
# ou vendedor. A comparacao respeita a excecao de queda real de preco.
DIAS_BLOQUEIO_PRODUTO_SEMELHANTE = _int(
    "DIAS_BLOQUEIO_PRODUTO_SEMELHANTE", 3
)
# Produtos do mesmo tipo (creatina, air fryer...), de qualquer marca ou loja, só
# voltam depois deste intervalo. Zero desliga.
HORAS_ENTRE_MESMO_TIPO = max(0, _int("HORAS_ENTRE_MESMO_TIPO", 6))
# Limites editoriais. Zero desliga o respectivo limite.
MAX_POSTS_POR_DIA = max(0, _int("MAX_POSTS_POR_DIA", 60))
MAX_POSTS_POR_LOJA_DIA = max(0, _int("MAX_POSTS_POR_LOJA_DIA", 3))
MAX_POSTS_CONSECUTIVOS_FONTE = max(0, _int("MAX_POSTS_CONSECUTIVOS_FONTE", 3))
# Dias de posts usados para comparar cada loja com a sua meta de participação.
JANELA_EQUILIBRIO_DIAS = max(1, _int("JANELA_EQUILIBRIO_DIAS", 1))
# Abaixo deste desconto, a oferta so entra se tiver um sinal comercial forte.
DESCONTO_PREFERIDO = _float("DESCONTO_PREFERIDO", 30)
VENDAS_EXCECAO_DESCONTO = max(0, _int("VENDAS_EXCECAO_DESCONTO", 1000))
# Titulos longos perdem legibilidade no Telegram e no Bluesky.
TITULO_MAX_CARACTERES = max(45, min(140, _int("TITULO_MAX_CARACTERES", 90)))

# Experimento simples e rastreável: A usa chamada humana; B começa objetiva.
AB_TEST_ATIVO = _bool("AB_TEST_ATIVO", False)
CHAMADAS_HUMANAS_ATIVAS = _bool("CHAMADAS_HUMANAS_ATIVAS", False)
AB_TEST_NOME = _get("AB_TEST_NOME") or "chamada_humana_v1"
# Formato com chamada de impacto, preço por unidade, "pra chegar no valor" e
# loja oficial, sempre a partir de dados da oferta: "off", "ab" (só a
# variante B do A/B, com AB_TEST_ATIVO) ou "on" (todas as ofertas).
FORMATO_FATOS = (_get("FORMATO_FATOS") or "off").strip().lower()
# Texto com jeito de conversa em todos os posts (texto_natural.py). Ligado,
# encerra o A/B dos formatos: em 21 dias foram ~10 cliques, sem como comparar.
TEXTO_NATURAL = _bool("TEXTO_NATURAL", False)
# "Compras no mês" da Amazon a partir do qual o produto é popular: vem antes
# dos demais e pode sair com desconto menor que DESCONTO_PREFERIDO.
COMPRAS_MES_POPULAR = max(1, _int("COMPRAS_MES_POPULAR", 1000))

# --- Ritmo ---
POLL_INTERVAL_MINUTES = _int("POLL_INTERVAL_MINUTES", 30)
# intervalo variavel: sorteia entre MIN e MAX a cada rodada (default = fixo acima)
POLL_MIN_MINUTES = _int("POLL_MIN_MINUTES", POLL_INTERVAL_MINUTES)
POLL_MAX_MINUTES = _int("POLL_MAX_MINUTES", POLL_INTERVAL_MINUTES)
# quando uma rodada nao posta nada, espera so isso antes de tentar de novo
RETRY_MINUTES = _int("RETRY_MINUTES", 2)
# espacamento minimo entre posts (usado no modo --once/nuvem, que roda com
# frequencia alta pra compensar execucoes puladas pelo agendador)
MIN_MINUTOS_ENTRE_POSTS = _int("MIN_MINUTOS_ENTRE_POSTS", 15)
# a cada rodada sorteia o espacamento entre MIN e MAX (padrao = fixo no MIN)
MAX_MINUTOS_ENTRE_POSTS = _int("MAX_MINUTOS_ENTRE_POSTS", MIN_MINUTOS_ENTRE_POSTS)
# so posta entre HORA_INICIO e HORA_FIM (inclusive). Ex: 6 e 23 = 06:00 as 23:59.
HORA_INICIO = _int("HORA_INICIO", 6)
HORA_FIM = _int("HORA_FIM", 23)
# Horas em que o brasileiro compra mais (almoco e noite). Fora delas o bot
# espera mais entre um post e outro, guardando as ofertas boas para o pico.
HORAS_PICO = [int(x) for x in (_get("HORAS_PICO") or "18,19,20,21,22").split(",")
              if x.strip().isdigit()]
# Compatibilidade com instalações antigas que definiam apenas um multiplicador.
ESPERA_FORA_PICO = _float("ESPERA_FORA_PICO", 2.0)
MIN_MINUTOS_FORA_PICO = _int(
    "MIN_MINUTOS_FORA_PICO",
    int(round(MIN_MINUTOS_ENTRE_POSTS * ESPERA_FORA_PICO)),
)
MAX_MINUTOS_FORA_PICO = _int(
    "MAX_MINUTOS_FORA_PICO",
    int(round(MAX_MINUTOS_ENTRE_POSTS * ESPERA_FORA_PICO)),
)
HTTP_MAX_TENTATIVAS = max(1, _int("HTTP_MAX_TENTATIVAS", 3))

# Relatorio privado opcional. Use o ID numerico da sua conversa com o bot.
TELEGRAM_ADMIN_ID = _get("TELEGRAM_ADMIN_ID")
RELATORIO_HORA = _int("RELATORIO_HORA", 11)
RELATORIO_MINUTO = max(0, min(59, _int("RELATORIO_MINUTO", 30)))
RELATORIO_ALERTA_MIN_POSTS = _int("RELATORIO_ALERTA_MIN_POSTS", 10)
# Pontos extras na seleção para lojas que se identificam como oficiais.
LOJA_OFICIAL_BONUS = _float("LOJA_OFICIAL_BONUS", 10)
# Preço que caiu de verdade (5%+ abaixo da mediana dos dias que vimos).
PRECO_CAIU_BONUS = _float("PRECO_CAIU_BONUS", 15)
# O que já vendeu (01/08 a 05/11/2026): suplementos, casa, cozinha e pet, de
# R$ 30 a R$ 120. Beleza e moda entraram em 20/12/2026: são quase metade dos
# produtos do canal de referência (Xet) e só 14% dos nossos. Essas ofertas
# ganham um empurrão, sem passar à frente de uma promoção muito melhor.
CATEGORIAS_QUE_VENDEM = tuple(c.strip() for c in (
    _get("CATEGORIAS_QUE_VENDEM")
    or "esporte,cozinha,casa,pet,hidratacao,beleza,moda").split(",") if c.strip())
CATEGORIA_QUE_VENDE_BONUS = _float("CATEGORIA_QUE_VENDE_BONUS", 10)
# Eletrônico caro com desconto morno ocupava 27% dos posts e tinha pouco
# clique. Ele perde alguns pontos; com desconto grande de verdade, não perde.
ELETRONICO_CARO_A_PARTIR = _float("ELETRONICO_CARO_A_PARTIR", 1500)
ELETRONICO_CARO_DESCONTO_LIVRE = _float("ELETRONICO_CARO_DESCONTO_LIVRE", 40)
ELETRONICO_CARO_PENALIDADE = _float("ELETRONICO_CARO_PENALIDADE", 10)
FAIXA_PRECO_QUE_VENDE = (_float("FAIXA_PRECO_QUE_VENDE_MIN", 30), _float("FAIXA_PRECO_QUE_VENDE_MAX", 120))
FAIXA_PRECO_QUE_VENDE_BONUS = _float("FAIXA_PRECO_QUE_VENDE_BONUS", 6)
# Cliques reais (30 dias até 14/12/2026): R$ 200-500 teve a maior taxa de
# clique por link; nota 4,8+ teve o dobro de cliques das notas mais baixas.
FAIXA_PRECO_CLIQUE = (_float("FAIXA_PRECO_CLIQUE_MIN", 200), _float("FAIXA_PRECO_CLIQUE_MAX", 500))
FAIXA_PRECO_CLIQUE_BONUS = _float("FAIXA_PRECO_CLIQUE_BONUS", 6)
NOTA_ALTA = _float("NOTA_ALTA", 4.8)
NOTA_ALTA_BONUS = _float("NOTA_ALTA_BONUS", 6)
NOTA_BAIXA = _float("NOTA_BAIXA", 4.5)
NOTA_BAIXA_PENALIDADE = _float("NOTA_BAIXA_PENALIDADE", 8)
# Endereço público do site usado em links compartilháveis (ex.: Top 5 do WhatsApp).
SITE_PUBLICO_URL = _get("SITE_PUBLICO_URL") or "https://canaltabarato.com.br"
# Hora de Brasília em que o administrador recebe o Top 5 pronto para o WhatsApp.
TOP_WHATSAPP_ATIVO = _bool("TOP_WHATSAPP_ATIVO", False)
TOP_WHATSAPP_HORA = _int("TOP_WHATSAPP_HORA", 18)
# Abaixo deste número de produtos inéditos, o relatório pede itens novos na lista curada.
ESTOQUE_LISTA_ALERTA = _int("ESTOQUE_LISTA_ALERTA", 10)
FALHAS_CONSECUTIVAS_ALERTA = _int("FALHAS_CONSECUTIVAS_ALERTA", 3)
# Avisos de leitura por loja (extensão, lista, API fora). Desde 15/12/2026 o
# dono só quer saber quando uma loja fica sem ofertas para postar
# (monitor.avisar_loja_sem_ofertas); AVISOS_LEITURA_LOJAS=true religa os antigos.
AVISOS_LEITURA_LOJAS = _bool("AVISOS_LEITURA_LOJAS", False)
LOJA_SEM_OFERTAS_HORAS = _float("LOJA_SEM_OFERTAS_HORAS", 2.0)
# Na nuvem, o controlador do Telegram agenda o relatório sem gastar uma
# execução do GitHub a cada verificação. Instalações locais mantêm o padrão.
RELATORIO_AUTOMATICO_NA_EXECUCAO = _bool("RELATORIO_AUTOMATICO_NA_EXECUCAO", True)

# Redirecionador proprio opcional. Fica desligado ate o dominio estar aprovado
# nos programas de afiliados e o Worker ter sido implantado.
SHORTLINK_API_URL = _get("SHORTLINK_API_URL")
SHORTLINK_BASE_URL = _get("SHORTLINK_BASE_URL")
SHORTLINK_API_TOKEN = _get("SHORTLINK_API_TOKEN")

# Vitrine pública opcional. O token é secreto e nunca deve ir para o código.
SITE_ATIVO = _bool("SITE_ATIVO", False)
# Monitor de preços com histórico (comandos /add, /lista, /historico no painel).
# Só posta quando a oferta é de verdade; todos os números são ajustáveis.
MONITOR_ATIVO = _bool("MONITOR_ATIVO", True)
MONITOR_QUEDA_MEDIA_PERCENT = max(1.0, _float("MONITOR_QUEDA_MEDIA_PERCENT", 15))
MONITOR_QUEDA_REPOST_PERCENT = max(0.0, _float("MONITOR_QUEDA_REPOST_PERCENT", 5))
# No critério "menor preço", exige também estar um pouco abaixo da média, para
# não postar um produto que nunca muda de preço.
MONITOR_MIN_ABAIXO_MEDIA_PERCENT = max(0.0, _float("MONITOR_MIN_ABAIXO_MEDIA_PERCENT", 3))
MONITOR_PICO_PERCENT = max(1.0, _float("MONITOR_PICO_PERCENT", 10))
MONITOR_DIAS_MINIMOS = max(1, _int("MONITOR_DIAS_MINIMOS", 7))
MONITOR_DIAS_MEDIA = max(2, _int("MONITOR_DIAS_MEDIA", 30))
MONITOR_DIAS_MINIMO = max(2, min(120, _int("MONITOR_DIAS_MINIMO", 90)))
MONITOR_DIAS_PICO = max(1, _int("MONITOR_DIAS_PICO", 15))
MONITOR_HORAS_REPOST = max(1, _int("MONITOR_HORAS_REPOST", 72))
MONITOR_LIMITE_DIARIO = max(0, _int("MONITOR_LIMITE_DIARIO", 8))
MONITOR_SILENCIO_INICIO = max(0, min(23, _int("MONITOR_SILENCIO_INICIO", 23)))
MONITOR_SILENCIO_FIM = max(0, min(23, _int("MONITOR_SILENCIO_FIM", 7)))
MONITOR_PAUSA_SEGUNDOS = max(0.0, min(10.0, _float("MONITOR_PAUSA_SEGUNDOS", 0.5)))
# Post diário "Maiores quedas de hoje" no canal (primeira coleta depois da hora).
MONITOR_QUEDAS_ATIVO = _bool("MONITOR_QUEDAS_ATIVO", True)
MONITOR_QUEDAS_HORA = max(0, min(22, _int("MONITOR_QUEDAS_HORA", 20)))
MONITOR_QUEDAS_MINIMO = max(1, min(10, _int("MONITOR_QUEDAS_MINIMO", 3)))

SITE_API_URL = _get("SITE_API_URL")
SITE_API_TOKEN = _get("SITE_API_TOKEN")
SITE_TRACKING_ID = _get("SITE_TRACKING_ID") or "site"
# Guia de compra diário do blog (uma pauta de busca por dia, em rodízio).
BLOG_GUIAS_AUTOMATICOS = _bool("BLOG_GUIAS_AUTOMATICOS", True)
BLOG_GUIAS_STATUS = "draft" if _get("BLOG_GUIAS_STATUS").strip().lower() == "draft" else "published"
BLOG_GUIAS_HORA = _int("BLOG_GUIAS_HORA", 9)
# Produtos antigos sao revistos aos poucos dentro das rodadas que ja existem.
# Isso nao cria novas execucoes do GitHub Actions.
SITE_REFRESH_PER_RUN = max(0, min(20, _int("SITE_REFRESH_PER_RUN", 6)))
# Histórico diário (Mercado Livre e AliExpress): lotes de 20 por rodada do bot.
SITE_DIARIO_LOTES_POR_RODADA = max(0, min(10, _int("SITE_DIARIO_LOTES_POR_RODADA", 3)))

# Compatibilidade com instalações antigas. Posts de oferta não usam mais esse
# link; o convite deve ficar em mensagem institucional ou post fixado.
LINK_COMPARTILHAR = _get("LINK_COMPARTILHAR")
MAX_POSTS_PER_RUN = _int("MAX_POSTS_PER_RUN", 3)
# Fora do pico, uma rodada menor preserva a qualidade do canal. Zero significa
# usar o mesmo limite do pico, para manter compatibilidade com instalacoes antigas.
MAX_POSTS_PER_RUN_FORA_PICO = _int("MAX_POSTS_PER_RUN_FORA_PICO", 0)
# Um cupom oficial ativo deve passar na frente da fila normal na próxima rodada.
CUPOM_PRIORIDADE_BONUS = _float("CUPOM_PRIORIDADE_BONUS", 1000)
# Produto com selo "Oferta Black Friday" na Amazon passa à frente das demais
# ofertas, mas abaixo de cupom oficial (que costuma acabar antes).
BLACK_FRIDAY_BONUS = _float("BLACK_FRIDAY_BONUS", 500)
# Com selo Black Friday, a loja pode passar da sua meta de divisão até esta
# fatia dos posts da janela de equilíbrio (0 desliga o atalho).
BLACK_FRIDAY_MAX_PERCENTUAL = max(0.0, min(100.0, _float("BLACK_FRIDAY_MAX_PERCENTUAL", 50)))
# Um alerta de cupom e uma mensagem separada da oferta. So e criado quando a
# propria API devolve codigo E pagina de resgate; assim nao propagamos cupons
# copiados, vencidos ou sem destino verificavel.
CUPOM_ALERTA_SEPARADO = _bool("CUPOM_ALERTA_SEPARADO", True)
CUPOM_ALERTAS_POR_RODADA = max(0, _int("CUPOM_ALERTAS_POR_RODADA", 1))
# Bluesky: todo cupom novo, sem teto por dia, até N por rodada.
CUPOM_BLUESKY_POR_RODADA = max(0, _int("CUPOM_BLUESKY_POR_RODADA", 3))
# Redes que recebem os cupons juntos num post só (nas CUPOM_RESUMO_HORAS),
# em vez de um post por cupom. O X saiu daqui em 01/01/2027: cupom acaba rápido,
# então sai na hora, até CUPOM_REDES_POR_DIA ("X,Facebook" volta ao resumo).
CUPOM_REDES_RESUMO = {x.strip() for x in (_get("CUPOM_REDES_RESUMO") or "Facebook").split(",") if x.strip()}
# Bluesky: tudo sai nas horas fortes; nas fracas, só as melhores, e as outras
# esperam (bluesky_fila.py). Os cupons viram um resumo por dia. Desligado,
# volta a sair tudo na hora e um post por cupom.
BLUESKY_HORARIOS_ATIVO = _bool("BLUESKY_HORARIOS_ATIVO", False)
BLUESKY_HORAS_FORTES = _horas("BLUESKY_HORAS_FORTES", "8,9,19,20,21,22,23")
BLUESKY_MIN_POSTS_DIA = max(0, _int("BLUESKY_MIN_POSTS_DIA", 41))
BLUESKY_RESUMO_CUPONS_HORAS = _horas("BLUESKY_RESUMO_CUPONS_HORAS", "19")
# Telegram só com as melhores do dia (telegram_ritmo.py): quantas por dia (0
# desliga) e até que dia, inclusive (vazio = sem fim).
TELEGRAM_MELHORES_DIA = max(0, _int("TELEGRAM_MELHORES_DIA", 0))
TELEGRAM_MELHORES_ATE = _get("TELEGRAM_MELHORES_ATE") or ""
# Lista única (lista_do_dia.py): quantas ofertas por dia têm vaga garantida no X e
# nos Stories. No teste do Telegram vale a meta dele. 0 desliga.
LISTA_DO_DIA = max(0, _int("LISTA_DO_DIA", 28))
# Teto de alertas de cupom por dia nos canais (os cupons do Mercado Livre são
# dezenas: sem teto, sairia um a cada rodada).
CUPOM_ALERTAS_POR_DIA = max(0, _int("CUPOM_ALERTAS_POR_DIA", 8))
# Cupons por dia nas redes das ofertas (hoje só o X; o Bluesky não tem teto e o
# Facebook usa o resumo). As vagas são liberadas por turno: cupom_fila.py.
CUPOM_REDES_POR_DIA = max(0, _int("CUPOM_REDES_POR_DIA", 6))
# Canal do Telegram só de cupons.
TELEGRAM_CANAL_CUPONS = _get("TELEGRAM_CANAL_CUPONS") or "@CanalTaBaratoCupons"
# Radar de cupons: canais públicos do Telegram (usuários, separados por
# vírgula) lidos nas horas abaixo; os códigos novos vão só para o admin.
RADAR_CUPONS_CANAIS = tuple(c.strip() for c in (_get("RADAR_CUPONS_CANAIS") or "").split(",") if c.strip())
RADAR_CUPONS_HORAS = [int(x) for x in (_get("RADAR_CUPONS_HORAS") or "10,15,20").split(",")
                      if x.strip().isdigit()]
# Maior que 0: lê a cada N minutos (das 7:00 às 23:00) em vez das horas acima.
RADAR_CUPONS_INTERVALO_MIN = max(0, _int("RADAR_CUPONS_INTERVALO_MIN", 0))
# Consulta campanhas oficiais da API afiliada da Shopee. Não usa scraping e
# continua funcionando independentemente do domínio público da vitrine.
SHOPEE_CAMPANHAS_CUPOM = _bool("SHOPEE_CAMPANHAS_CUPOM", True)
# Horas (Brasilia) em que a proxima execucao publica um resumao dos cupons
# ainda ativos que o bot encontrou. Vazio desliga o resumo.
CUPOM_RESUMO_HORAS = [int(x) for x in (_get("CUPOM_RESUMO_HORAS") or "12,20").split(",")
                      if x.strip().isdigit() and 0 <= int(x) <= 23]
CUPOM_RESUMO_MAX_ITENS = max(1, _int("CUPOM_RESUMO_MAX_ITENS", 5))
# Em execuções com mais de uma oferta, o intervalo evita uma sequência com cara
# de spam. A variável antiga em segundos continua funcionando localmente.
_INTERVALO_ENTRE_POSTS = _get("INTERVALO_ENTRE_POSTS_MINUTOS")
INTERVALO_ENTRE_POSTS_MINUTOS = _int("INTERVALO_ENTRE_POSTS_MINUTOS", 3)
DELAY_BETWEEN_POSTS_SECONDS = (
    max(1, INTERVALO_ENTRE_POSTS_MINUTOS) * 60 if _INTERVALO_ENTRE_POSTS
    else _int("DELAY_BETWEEN_POSTS_SECONDS", 5)
)


def limite_posts_por_rodada(hora=None):
    """Retorna o limite aplicável ao horário, sem exceder o limite do pico."""
    hora = datetime.now().hour if hora is None else int(hora)
    if hora not in HORAS_PICO and MAX_POSTS_PER_RUN_FORA_PICO > 0:
        return min(MAX_POSTS_PER_RUN, MAX_POSTS_PER_RUN_FORA_PICO)
    return MAX_POSTS_PER_RUN


def shopee_configurada():
    return bool(SHOPEE_APP_ID and SHOPEE_SECRET)


def aliexpress_configurada():
    return bool(ALIEXPRESS_APP_KEY and ALIEXPRESS_APP_SECRET)


def amazon_configurada():
    return bool(AMAZON_ASSOCIATE_TAG and (
        AMAZON_LIST_URL
        or (AMAZON_CREDENTIAL_ID and AMAZON_CREDENTIAL_SECRET
            and (AMAZON_KEYWORD or AMAZON_KEYWORDS))
    ))


def mercadolivre_configurada():
    return bool(MERCADOLIVRE_LIST_URL or (MERCADOLIVRE_CLIENT_ID and MERCADOLIVRE_REFRESH_TOKEN))


def loja_ativa(nome):
    """Permite desligar uma fonte sem apagar suas credenciais."""
    return {
        "Shopee": SHOPEE_ATIVA,
        "AliExpress": ALIEXPRESS_ATIVA,
        "Amazon": AMAZON_ATIVA,
        "Mercado Livre": MERCADOLIVRE_ATIVA,
    }.get(nome, True)


def peso_loja(nome):
    """Preferência comercial moderada configurável por fonte."""
    return max(0.5, min(2.0, {
        "Shopee": PESO_SHOPEE,
        "AliExpress": PESO_ALIEXPRESS,
        "Amazon": PESO_AMAZON,
        "Mercado Livre": PESO_MERCADOLIVRE,
    }.get(nome, 1.0)))


def percentual_loja(nome):
    """Meta de participação da fonte, normalizada entre fontes disponíveis."""
    return max(0.0, {
        "Shopee": PERCENTUAL_SHOPEE,
        "Mercado Livre": PERCENTUAL_MERCADOLIVRE,
        "Amazon": PERCENTUAL_AMAZON,
        "AliExpress": PERCENTUAL_ALIEXPRESS,
    }.get(nome, 0.0))


def validar():
    """Confere se o basico foi preenchido. Retorna lista de problemas (vazia = tudo ok)."""
    faltando = []
    telegram_ok = bool(TELEGRAM_BOT_TOKEN and TELEGRAM_CHANNEL)
    bluesky_ok = bool(BLUESKY_HANDLE and BLUESKY_APP_PASSWORD)
    facebook_ok = bool(FACEBOOK_ATIVO and FACEBOOK_PAGE_ID
                       and FACEBOOK_PAGE_ACCESS_TOKEN)
    instagram_ok = bool(INSTAGRAM_STORIES_ATIVO and FACEBOOK_PAGE_ID
                        and FACEBOOK_PAGE_ACCESS_TOKEN and SITE_ATIVO
                        and SITE_API_URL and SITE_API_TOKEN)
    if FACEBOOK_PAGE_ID and not FACEBOOK_PAGE_ID.isdigit():
        faltando.append("FACEBOOK_PAGE_ID deve conter somente numeros")
    # precisa de PELO MENOS um canal onde publicar
    if not telegram_ok and not bluesky_ok and not facebook_ok and not instagram_ok:
        faltando.append(
            "nenhum canal configurado (Telegram, Bluesky, Facebook ou Instagram)"
        )
    if TELEGRAM_CHANNEL and "t.me/" in TELEGRAM_CHANNEL:
        faltando.append("TELEGRAM_CHANNEL (link privado nao serve; use @usuario "
                        "do canal ou o ID numerico)")
    # precisa de PELO MENOS uma loja configurada
    if not (shopee_configurada() or aliexpress_configurada()
            or amazon_configurada() or mercadolivre_configurada()):
        faltando.append("nenhuma loja configurada (preencha Shopee, AliExpress "
                        "Amazon OU Mercado Livre)")
    return faltando
