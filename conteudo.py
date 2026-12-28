"""Página de Conteúdo do painel (/admin/conteudo).

O dono cola o link de um produto; o bot confere na loja e devolve a prévia
(textos de cada rede, artes e avisos). Só depois da confirmação dele o produto
sai, pelos mesmos caminhos das outras ofertas. Na Amazon e no Mercado Livre
quem lê a página é a extensão, e a leitura vem dentro do pedido.
"""
import html
import re
import time
from datetime import datetime

import aliexpress
import amazon
import bluesky
import buffer_x
import desempenho
import experimentos
import feed_card
import mercadolivre
import mercadolivre_api
import monitor
import outras_lojas
import seguranca
import shopee
import shortlinks
import site_publisher
import store
import story_card
import telegram_poster as fmt

FONTES = {"shopee": shopee, "aliexpress": aliexpress, "amazon": amazon, "mercadolivre": mercadolivre}
TOLERANCIA = 0.01                # o preço publicado é o que o dono viu
LEITURA_VALE_SEGUNDOS = 3600     # o site já exige prévia de até 30 min
_MOTIVOS = {
    "preco": "o preço está abaixo do mínimo", "desconto": "o desconto está abaixo do mínimo",
    "desconto_preferido": "o desconto é baixo e há poucas vendas para compensar",
    "avaliacao": "a nota está abaixo do mínimo", "vendas": "tem poucas vendas",
    "comissao": "a comissão por venda é baixa", "replica": "o nome parece de réplica",
    "modelo_antigo": "parece um modelo antigo",
    "espere": "saiu há pouco no \"Espere um pouco\" e ainda não voltou ao preço normal",
}


class Recusa(Exception):
    """Motivo escrito para o dono ler no painel."""


def _da_leitura(oferta_id, leitura) -> dict:
    """Oferta da Amazon ou do Mercado Livre com o que a extensão leu na página."""
    codigo = oferta_id.split("_", 1)[1]
    nome, preco = " ".join(str(leitura.get("nome") or "").split()), float(leitura.get("preco") or 0)
    original = float(leitura.get("original") or 0)
    if len(nome) < 3 or preco <= 0:
        raise Recusa("A leitura da página veio incompleta. Busque de novo.")
    if oferta_id.startswith("mercadolivre_"):
        oferta = mercadolivre_api._oferta(
            codigo, nome, preco, original, f"https://www.mercadolivre.com.br/p/{codigo}",
            seguranca.validar_url_https_em_hosts(leitura.get("imagem"), ("mlstatic.com",), "Imagem do Mercado Livre"), None)
        oferta["precoNoPix"] = bool(leitura.get("pix"))
        return oferta
    return {
        "fonte": amazon.NOME, "oferta_id": oferta_id, "productName": amazon.limpar_titulo_do_cartao(nome),
        "price": preco, "precoOriginal": original if original > preco else None,
        "priceDiscountRate": int((1 - preco / original) * 100) if original > preco else 0,
        "ratingStar": None, "sales": None, "shopName": amazon.NOME, "comissao": None,
        "imageUrl": amazon._foto_grande(seguranca.validar_url_https_em_hosts(
            leitura.get("imagem"), amazon._HOSTS_IMAGEM, "Imagem da Amazon")),
        "productUrl": amazon.gerar_link(f"https://www.amazon.com.br/dp/{codigo}"),
    }


def buscar(pedido, filtro):
    """(fonte, oferta pronta para os textos, avisos, hora da leitura) com o preço de agora."""
    oid = str(pedido["oferta_id"])
    fonte = FONTES[oid.split("_", 1)[0]]
    if not fonte.esta_configurada():
        raise Recusa(f"{fonte.NOME} não está configurada no bot.")
    leitura = pedido.get("leitura")
    if leitura:
        lido_em = int(leitura.get("lido_em") or 0)
        if time.time() - lido_em > LEITURA_VALE_SEGUNDOS:
            raise Recusa("A leitura do preço ficou velha. Busque de novo.")
        oferta = _da_leitura(oid, leitura)
    else:
        lido_em, oferta = int(time.time()), fonte.consultar_produtos([oid]).get(oid)
    if not oferta or not float(oferta.get("price") or 0) or not oferta.get("productUrl"):
        raise Recusa(f"{fonte.NOME} não devolveu esse produto para afiliados. Ele pode estar esgotado ou fora do programa.")
    oferta["categoria"] = oferta.get("categoria") or desempenho.categoria_produto(oferta)
    experimentos.aplicar(oferta)
    motivo = filtro(oferta)          # também refaz o desconto pela conta dos preços
    store.registrar_precos_produtos([oferta])
    oferta["_historico_preco"] = store.historico_preco(fonte.NOME, oid)
    barata = outras_lojas.conferir(oferta)
    avisos = []
    if motivo:
        avisos.append(f"O bot não escolheria sozinho: {_MOTIVOS.get(motivo, motivo.replace('_', ' '))}.")
    if barata:
        avisos.append(f"Está mais barato em outra loja: R$ {fmt._preco(barata['preco'])} ({barata.get('loja')}).")
    if fmt.desconto_inflado(oferta):
        avisos.append("O preço \"De\" da loja não bate com os últimos dias; o post não mostra esse desconto.")
    saiu = store.quando_postada(oid)
    if saiu >= store._inicio_do_dia(int(time.time())):
        avisos.append(f"Já saiu hoje às {datetime.fromtimestamp(saiu, story_card.FUSO):%Hh%M}: só vai para os canais que faltaram.")
    elif saiu:
        avisos.append(f"Já saiu no canal em {datetime.fromtimestamp(saiu, story_card.FUSO):%d/%m}.")
    return fonte, oferta, avisos, lido_em


def para_texto(marcado, whatsapp=False) -> str:
    """Legenda do Telegram em texto puro, ou com as marcas do WhatsApp (*, ~)."""
    texto = re.sub(r'<a href="([^"]+)">(.*?)</a>', r"\2: \1", marcado, flags=re.S)
    if whatsapp:
        texto = re.sub(r"</?b>", "*", re.sub(r"</?s>", "~", texto))
    return html.unescape(re.sub(r"<[^>]+>", "", texto))


def _textos(fonte, oferta, etiquetas) -> list:
    """Um texto por rede, com o link de afiliado e a medição daquela rede."""
    redes = (
        (fmt.NOME, fmt.TRACKING_ID, lambda link: para_texto(fmt.montar_legenda(oferta, link))),
        ("WhatsApp", "whatsapp", lambda link: para_texto(fmt.montar_legenda(oferta, link), whatsapp=True)),
        (buffer_x.NOME, buffer_x.TRACKING_ID, lambda link: buffer_x._da_oferta(buffer_x.montar_texto(oferta, link))),
        (bluesky.NOME, bluesky.TRACKING_ID, lambda link: bluesky.montar_texto(oferta, link)[0] + bluesky.FIM_OFERTA),
    )
    prontos = []
    for rede, tracking, montar in redes:
        link = shortlinks.do_canal(fonte, oferta, tracking, rede, etiquetas(oferta))
        try:
            texto = montar(link)
        except ValueError as erro:
            print(f"   ⚠️  Prévia sem o texto de {rede}: {seguranca.redigir_segredos(erro)}")
            continue
        # Link longo do Mercado Livre aparece encurtado no Bluesky e no X: o post
        # leva o clique certo, mas o texto copiado perderia o código de afiliado.
        prontos.append({"rede": rede, "texto": texto, "copia": link.split("://", 1)[-1] in texto})
    return prontos


def _artes(oferta) -> list:
    prontas = []
    for nome, gerar in (("Story (o link entra ao publicar)", story_card.gerar_com_figurinha), ("Post", feed_card.gerar)):
        try:
            prontas.append({"nome": nome, "url": site_publisher.publicar_imagem_story(gerar(oferta))})
        except (OSError, RuntimeError, ValueError) as erro:
            print(f"   ⚠️  Prévia sem a arte {nome}: {seguranca.redigir_segredos(erro)}")
    return prontas


def montar_previa(pedido, filtro, etiquetas, canais) -> dict:
    fonte, oferta, avisos, lido_em = buscar(pedido, filtro)
    return {
        "nome": fmt.titulo_post(oferta), "loja": fonte.NOME, "preco": float(oferta["price"]),
        "original": fmt.preco_de_exibido(oferta) or None, "desconto": int(round(fmt.desconto_exibido(oferta) or 0)),
        "lido_em": lido_em, "avisos": avisos, "textos": _textos(fonte, oferta, etiquetas),
        "artes": _artes(oferta), "canais": canais(pedido["oferta_id"]),
    }


def _publicar(pedido, filtro, publicar) -> None:
    if not site_publisher.enviar_conteudo({"acao": "reservar", "id": pedido["id"]}).get("ok"):
        return                       # outra rodada já pegou, ou o prazo passou
    fonte, oferta, _, _ = buscar(pedido, filtro)
    visto, agora = float((pedido.get("previa") or {}).get("preco") or 0), float(oferta["price"])
    if abs(agora - visto) > visto * TOLERANCIA:
        raise Recusa(f"O preço mudou de R$ {fmt._preco(visto)} para R$ {fmt._preco(agora)} desde a prévia. "
                     "Nada foi publicado; busque de novo.")
    canais = publicar(fonte, oferta)
    site_publisher.enviar_conteudo({"acao": "resultado", "id": pedido["id"], "resultado": canais})
    print(f"   📣 Pedido do painel publicado ({fonte.NOME}).")
    monitor.enviar_mensagem_privada("\n".join([
        "📣 Publicado pelo painel do site:", fmt.titulo_post(oferta), "",
        *(f"{canal}: {situacao}" for canal, situacao in canais.items()),
        "", "Se não foi você, saia do painel e troque a senha do Google."]))


def executar(filtro, etiquetas, canais, publicar) -> bool:
    """Atende os pedidos abertos. As regras da rodada vêm do main."""
    pedidos = site_publisher.ler_conteudo()
    print(f"📝 Painel: {len(pedidos)} pedido(s) de conteúdo.")
    for pedido in pedidos:
        publicando = pedido.get("estado") == "publicar"
        try:
            if publicando:
                _publicar(pedido, filtro, publicar)
            else:
                site_publisher.enviar_conteudo({
                    "acao": "previa", "id": pedido["id"],
                    "previa": montar_previa(pedido, filtro, etiquetas, canais)})
        except Exception as erro:
            print(f"   ⚠️  Pedido do painel não atendido: {seguranca.redigir_segredos(erro)}")
            site_publisher.enviar_conteudo({"acao": "erro", "id": pedido["id"], "erro": (
                str(erro) if isinstance(erro, Recusa)
                else "A publicação parou no meio. Confira os canais antes de tentar de novo." if publicando
                else "O bot não conseguiu montar a prévia. Tente de novo daqui a pouco.")})
    return True
