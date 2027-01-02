"""Estado persistente do bot: histórico, entregas e agendamento."""
import datetime
import json
import math
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

import config

_DB = Path(__file__).parent / "postadas.db"


_ESQUEMAS_PRONTOS = set()


def _criar_esquema(con):
    con.execute("CREATE TABLE IF NOT EXISTS postadas (id TEXT PRIMARY KEY, postada_em INTEGER)")
    existentes = {r[1] for r in con.execute("PRAGMA table_info(postadas)")}
    for nome, tipo in (("preco", "REAL"), ("desconto", "REAL"), ("fonte", "TEXT"),
                       ("titulo", "TEXT"), ("categoria", "TEXT"),
                       ("experimento", "TEXT"), ("variante", "TEXT"),
                       ("loja", "TEXT"), ("imagem", "TEXT"), ("origem", "TEXT")):
        if nome not in existentes:
            con.execute(f"ALTER TABLE postadas ADD COLUMN {nome} {tipo}")
    con.execute("CREATE TABLE IF NOT EXISTS entregas (id TEXT NOT NULL, canal TEXT NOT NULL, sucesso INTEGER NOT NULL, preco REAL, fonte TEXT, tentativas INTEGER NOT NULL DEFAULT 1, erro TEXT, entregue_em INTEGER NOT NULL, PRIMARY KEY(id,canal))")
    con.execute("CREATE TABLE IF NOT EXISTS entregas_log (id TEXT, canal TEXT, sucesso INTEGER, preco REAL, fonte TEXT, erro TEXT, entregue_em INTEGER)")
    con.execute("CREATE TABLE IF NOT EXISTS carrosseis (oferta_id TEXT NOT NULL, canal TEXT NOT NULL, tema TEXT, media_id TEXT, publicado_em INTEGER NOT NULL, PRIMARY KEY(oferta_id,canal,publicado_em))")
    con.execute("CREATE TABLE IF NOT EXISTS reels (oferta_id TEXT NOT NULL, canal TEXT NOT NULL, media_id TEXT, publicado_em INTEGER NOT NULL, PRIMARY KEY(oferta_id,canal,publicado_em))")
    con.execute("CREATE TABLE IF NOT EXISTS buffer_posts (id TEXT NOT NULL, canal TEXT NOT NULL, post_id TEXT NOT NULL, criado_em INTEGER NOT NULL, PRIMARY KEY(id,canal))")
    colunas_buffer = {r[1] for r in con.execute("PRAGMA table_info(buffer_posts)")}
    if "ultimo_retry_em" not in colunas_buffer:
        con.execute("ALTER TABLE buffer_posts ADD COLUMN ultimo_retry_em INTEGER")
    con.execute("CREATE TABLE IF NOT EXISTS estado (chave TEXT PRIMARY KEY, valor TEXT)")
    con.execute("CREATE TABLE IF NOT EXISTS desempenho (fonte TEXT NOT NULL, oferta_id TEXT NOT NULL, categoria TEXT, conversoes INTEGER NOT NULL DEFAULT 0, quantidade INTEGER NOT NULL DEFAULT 0, comissao REAL NOT NULL DEFAULT 0, atualizado_em INTEGER NOT NULL, PRIMARY KEY(fonte,oferta_id))")
    con.execute("CREATE TABLE IF NOT EXISTS metricas_diarias (data TEXT NOT NULL, fonte TEXT NOT NULL, canal TEXT NOT NULL DEFAULT '', posts INTEGER NOT NULL DEFAULT 0, conversoes INTEGER NOT NULL DEFAULT 0, quantidade INTEGER NOT NULL DEFAULT 0, comissao REAL NOT NULL DEFAULT 0, canceladas INTEGER NOT NULL DEFAULT 0, cliques INTEGER NOT NULL DEFAULT 0, atualizado_em INTEGER NOT NULL, PRIMARY KEY(data,fonte,canal))")
    con.execute("CREATE TABLE IF NOT EXISTS metricas_categoria_diarias (data TEXT NOT NULL, fonte TEXT NOT NULL, categoria TEXT NOT NULL, conversoes INTEGER NOT NULL DEFAULT 0, quantidade INTEGER NOT NULL DEFAULT 0, atualizado_em INTEGER NOT NULL, PRIMARY KEY(data,fonte,categoria))")
    con.execute("CREATE TABLE IF NOT EXISTS experimentos_diarios (data TEXT NOT NULL, experimento TEXT NOT NULL, variante TEXT NOT NULL, fonte TEXT NOT NULL, posts INTEGER NOT NULL DEFAULT 0, conversoes INTEGER NOT NULL DEFAULT 0, comissao REAL NOT NULL DEFAULT 0, atualizado_em INTEGER NOT NULL, PRIMARY KEY(data,experimento,variante,fonte))")
    # Apenas metadados publicos de campanhas recebidos das APIs afiliadas.
    # Nao guardamos usuarios, pedidos ou qualquer dado de comprador.
    con.execute("CREATE TABLE IF NOT EXISTS cupons_ativos (id TEXT PRIMARY KEY, fonte TEXT NOT NULL, codigo TEXT NOT NULL, condicao TEXT, destino TEXT NOT NULL, ativo_em INTEGER, expira_em INTEGER, visto_em INTEGER NOT NULL)")
    colunas_cupom = {r[1] for r in con.execute("PRAGMA table_info(cupons_ativos)")}
    if "titulo" not in colunas_cupom:
        con.execute("ALTER TABLE cupons_ativos ADD COLUMN titulo TEXT")
    if "tipo" not in colunas_cupom:
        con.execute("ALTER TABLE cupons_ativos ADD COLUMN tipo TEXT NOT NULL DEFAULT 'codigo'")
    con.execute("CREATE TABLE IF NOT EXISTS entregas_cupom (id TEXT NOT NULL, canal TEXT NOT NULL, sucesso INTEGER NOT NULL, entregue_em INTEGER NOT NULL, PRIMARY KEY(id,canal))")
    # Onde cada cupom foi publicado (mensagem do Telegram, Site), para avisar
    # "encerrado" quando ele vencer ou sumir da página da loja.
    con.execute("CREATE TABLE IF NOT EXISTS mensagens_cupom (id TEXT NOT NULL, canal TEXT NOT NULL, mensagem_id TEXT NOT NULL DEFAULT '', publicado_em INTEGER NOT NULL, encerrado_em INTEGER, PRIMARY KEY(id,canal))")
    # Ofertas no ar no canal, para avisar no post se o preço subir ou o produto acabar.
    con.execute("CREATE TABLE IF NOT EXISTS posts_telegram (mensagem_id INTEGER PRIMARY KEY, oferta_id TEXT NOT NULL, fonte TEXT NOT NULL, preco REAL NOT NULL, condicao TEXT NOT NULL DEFAULT '', anuncio TEXT NOT NULL DEFAULT '', pagina INTEGER NOT NULL DEFAULT 0, legenda TEXT NOT NULL, botoes TEXT NOT NULL, publicado_em INTEGER NOT NULL, lido_em INTEGER NOT NULL DEFAULT 0, pedido_em INTEGER NOT NULL DEFAULT 0, suspeita TEXT NOT NULL DEFAULT '', suspeita_em INTEGER NOT NULL DEFAULT 0, situacao TEXT NOT NULL DEFAULT '', preco_aviso REAL, recusas INTEGER NOT NULL DEFAULT 0)")
    con.execute("CREATE TABLE IF NOT EXISTS eventos (id INTEGER PRIMARY KEY AUTOINCREMENT, ocorrido_em INTEGER NOT NULL, execucao_id TEXT NOT NULL, tipo TEXT NOT NULL, oferta_id TEXT, canal TEXT, fonte TEXT, motivo TEXT, quantidade INTEGER NOT NULL DEFAULT 1)")
    con.execute("CREATE INDEX IF NOT EXISTS idx_eventos_periodo ON eventos(ocorrido_em,tipo)")
    con.execute("CREATE TABLE IF NOT EXISTS vendas_produto_diarias (data TEXT NOT NULL, fonte TEXT NOT NULL, oferta_id TEXT NOT NULL, vendas INTEGER NOT NULL, observado_em INTEGER NOT NULL, PRIMARY KEY(data,fonte,oferta_id))")
    con.execute("CREATE INDEX IF NOT EXISTS idx_vendas_produto_historico ON vendas_produto_diarias(fonte,oferta_id,data)")
    con.execute("CREATE TABLE IF NOT EXISTS historico_site (oferta_id TEXT PRIMARY KEY, consultado_em TEXT NOT NULL, precos TEXT NOT NULL)")
    con.execute("CREATE TABLE IF NOT EXISTS precos_produto_diarios (data TEXT NOT NULL, fonte TEXT NOT NULL, oferta_id TEXT NOT NULL, preco REAL NOT NULL, PRIMARY KEY(fonte,oferta_id,data))")
    con.commit()


@contextmanager
def _conn():
    con = sqlite3.connect(_DB, timeout=30)
    # O esquema é conferido uma vez por arquivo, não a cada consulta: uma
    # rodada abre milhares de conexões e repetia ~25 comandos em cada uma.
    chave = str(_DB)
    if chave not in _ESQUEMAS_PRONTOS or not con.execute(
            "SELECT 1 FROM sqlite_master WHERE name='precos_produto_diarios'").fetchone():
        _criar_esquema(con)
        _ESQUEMAS_PRONTOS.add(chave)
    try:
        yield con
        con.commit()
    finally:
        con.close()


def _inicio_do_dia(agora=None):
    dt = datetime.datetime.fromtimestamp(agora or time.time())
    return int(dt.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())


def ja_postada(oferta_id):
    with _conn() as con:
        return con.execute("SELECT 1 FROM postadas WHERE id=?", (str(oferta_id),)).fetchone() is not None


def posts_entre(inicio, fim):
    with _conn() as con:
        return int(con.execute(
            "SELECT COUNT(*) FROM postadas WHERE postada_em>=? AND postada_em<?",
            (int(inicio), int(fim))
        ).fetchone()[0])


def quando_postada(oferta_id):
    with _conn() as con:
        row = con.execute("SELECT postada_em FROM postadas WHERE id=?", (str(oferta_id),)).fetchone()
        return int(row[0]) if row else 0


def dias_desde_postagem(oferta_id, agora=None):
    """Dias desde a última publicação (None se nunca saiu)."""
    with _conn() as con:
        row = con.execute("SELECT postada_em FROM postadas WHERE id=?", (str(oferta_id),)).fetchone()
    if not row or not row[0]:
        return None
    return (int(agora or time.time()) - int(row[0])) / 86400


def preco_quando_postada(oferta_id):
    """Preço da última publicação, usado só para explicar uma queda real."""
    with _conn() as con:
        row = con.execute("SELECT preco FROM postadas WHERE id=?",
                          (str(oferta_id),)).fetchone()
    if not row or row[0] in (None, ""):
        return None
    try:
        return float(row[0])
    except (TypeError, ValueError):
        return None


def avaliar_elegibilidade(oferta_id, preco, dias, queda_percent, agora=None):
    agora = int(agora or time.time())
    with _conn() as con:
        row = con.execute("SELECT postada_em,preco FROM postadas WHERE id=?", (str(oferta_id),)).fetchone()
    if not row:
        return "inedita"
    if row[0] >= _inicio_do_dia(agora):
        return None
    if dias <= 0 or row[0] < agora - dias * 86400:
        return "repescagem"
    anterior, atual = float(row[1] or 0), float(preco or 0)
    if anterior > 0 and atual > 0 and atual <= anterior * (1 - queda_percent / 100):
        return "queda_preco"
    return None


def marcar_postada(oferta_id, preco=None, desconto=None, fonte=None, agora=None,
                   titulo=None, categoria=None, experimento=None, variante=None,
                   loja=None, imagem=None, origem=None):
    with _conn() as con:
        con.execute("INSERT INTO postadas(id,postada_em,preco,desconto,fonte,titulo,categoria,experimento,variante,loja,imagem,origem) VALUES(?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET postada_em=excluded.postada_em,preco=excluded.preco,desconto=excluded.desconto,fonte=excluded.fonte,titulo=COALESCE(excluded.titulo,postadas.titulo),categoria=COALESCE(excluded.categoria,postadas.categoria),experimento=COALESCE(excluded.experimento,postadas.experimento),variante=COALESCE(excluded.variante,postadas.variante),loja=COALESCE(excluded.loja,postadas.loja),imagem=COALESCE(excluded.imagem,postadas.imagem),origem=COALESCE(excluded.origem,postadas.origem)",
                    (str(oferta_id), int(agora or time.time()), preco, desconto,
                     fonte, titulo, categoria, experimento, variante, loja, imagem, origem))


def posts_por_fonte_desde(inicio):
    """Conta ofertas distintas da janela para equilibrar a distribuição."""
    with _conn() as con:
        return {fonte: int(total) for fonte, total in con.execute(
            "SELECT fonte, COUNT(*) FROM postadas "
            "WHERE postada_em >= ? AND fonte IS NOT NULL GROUP BY fonte",
            (int(inicio),),
        )}


def sequencia_fonte_recente(limite=3):
    """Devolve a plataforma mais recente e seu tamanho de sequência."""
    limite = max(1, int(limite or 1))
    with _conn() as con:
        fontes = [linha[0] for linha in con.execute(
            "SELECT fonte FROM postadas WHERE fonte IS NOT NULL "
            "ORDER BY postada_em DESC, rowid DESC LIMIT ?", (limite,)
        )]
    if not fontes:
        return None, 0
    primeira = fontes[0]
    consecutivas = 0
    for fonte in fontes:
        if fonte != primeira:
            break
        consecutivas += 1
    return primeira, consecutivas


# Marca da entrega que ninguém confirmou: vale para a cota e para não repetir,
# mas não conta como publicada nem como falha.
SEM_CONFIRMACAO = "sem confirmação"


def registrar_entrega(oferta_id, canal, sucesso, preco=None, fonte=None, erro=None, agora=None):
    momento = int(agora or time.time())
    with _conn() as con:
        dados = (str(oferta_id), canal, int(bool(sucesso)), preco, fonte, erro, momento)
        con.execute("INSERT INTO entregas(id,canal,sucesso,preco,fonte,tentativas,erro,entregue_em) VALUES(?,?,?,?,?,1,?,?) ON CONFLICT(id,canal) DO UPDATE SET sucesso=excluded.sucesso,preco=excluded.preco,fonte=excluded.fonte,tentativas=entregas.tentativas+1,erro=excluded.erro,entregue_em=excluded.entregue_em", dados)
        con.execute("INSERT INTO entregas_log(id,canal,sucesso,preco,fonte,erro,entregue_em) VALUES(?,?,?,?,?,?,?)", dados)


def registrar_reservada(oferta_id, canal, preco=None, fonte=None, desde=0, agora=None):
    """A reserva do diário existe, então o canal não tenta de novo.

    Se a última tentativa desde a reserva falhou, o post pode ou não estar no
    ar: entra como "sem confirmação". Sem falha anotada, a publicação deu certo
    e só o registro local se perdeu.
    """
    with _conn() as con:
        ultima = con.execute("SELECT sucesso,entregue_em FROM entregas WHERE id=? AND canal=?",
                             (str(oferta_id), canal)).fetchone()
    falhou = bool(ultima and not ultima[0] and ultima[1] >= int(desde or 0))
    registrar_entrega(oferta_id, canal, True, preco, fonte,
                      SEM_CONFIRMACAO if falhou else None, agora=agora)


def buffer_post_info(oferta_id, canal):
    with _conn() as con:
        entregue = con.execute(
            "SELECT sucesso,entregue_em FROM entregas WHERE id=? AND canal=?",
            (str(oferta_id), canal),
        ).fetchone()
        row = con.execute("SELECT post_id,criado_em,ultimo_retry_em FROM buffer_posts WHERE id=? AND canal=?",
                          (str(oferta_id), canal)).fetchone()
    if not row or (entregue and entregue[0] and entregue[1] >= row[1]):
        return None
    return row


def registrar_buffer_post(oferta_id, canal, post_id):
    with _conn() as con:
        con.execute("INSERT INTO buffer_posts(id,canal,post_id,criado_em,ultimo_retry_em) VALUES(?,?,?,?,NULL) "
                    "ON CONFLICT(id,canal) DO UPDATE SET post_id=excluded.post_id, "
                    "criado_em=excluded.criado_em,ultimo_retry_em=NULL",
                    (str(oferta_id), canal, str(post_id), int(time.time())))


def marcar_retry_buffer(oferta_id, canal, agora=None):
    with _conn() as con:
        con.execute("UPDATE buffer_posts SET ultimo_retry_em=? WHERE id=? AND canal=?",
                    (int(agora or time.time()), str(oferta_id), canal))


def registrar_evento(tipo, execucao_id, quantidade=1, oferta_id=None,
                     canal=None, fonte=None, motivo=None, agora=None):
    """Persiste telemetria técnica sem conteúdo, links ou dados pessoais."""
    momento = int(agora or time.time())
    with _conn() as con:
        con.execute(
            "INSERT INTO eventos(ocorrido_em,execucao_id,tipo,oferta_id,canal,fonte,motivo,quantidade) VALUES(?,?,?,?,?,?,?,?)",
            (momento, str(execucao_id)[:64], str(tipo)[:48],
             str(oferta_id)[:100] if oferta_id else None,
             str(canal)[:30] if canal else None,
             str(fonte)[:30] if fonte else None,
             str(motivo)[:64] if motivo else None,
             max(0, int(quantidade or 0))),
        )
        con.execute("DELETE FROM eventos WHERE ocorrido_em<?", (momento - 90 * 86400,))


def resumo_eventos(inicio, fim):
    """Resumo agregado para o relatório privado do Telegram."""
    with _conn() as con:
        linhas = con.execute(
            "SELECT tipo,COALESCE(motivo,''),COALESCE(canal,''),SUM(quantidade) FROM eventos WHERE ocorrido_em>=? AND ocorrido_em<? GROUP BY tipo,motivo,canal",
            (int(inicio), int(fim)),
        ).fetchall()
    resultado = {"por_tipo": {}, "rejeicoes": {}, "fallbacks": {},
                 "falhas_por_canal": {}, "imagens_omitidas": 0, "selos": {}}
    for tipo, motivo, canal, total in linhas:
        total = int(total or 0)
        resultado["por_tipo"][tipo] = resultado["por_tipo"].get(tipo, 0) + total
        if tipo == "ofertas_rejeitadas":
            resultado["rejeicoes"][motivo] = resultado["rejeicoes"].get(motivo, 0) + total
        elif tipo == "fallback":
            resultado["fallbacks"][motivo] = resultado["fallbacks"].get(motivo, 0) + total
            if motivo.startswith("bluesky_imagem_"):
                resultado["imagens_omitidas"] += total
        elif tipo == "selo_preco":
            resultado["selos"][motivo] = resultado["selos"].get(motivo, 0) + total
        elif tipo == "publicacao_falha":
            resultado["falhas_por_canal"][canal or "desconhecido"] = total
    return resultado


def eventos_por_hora(inicio, fim):
    """(hora cheia, tipo, vezes, quantidade) das rodadas começadas e concluídas."""
    with _conn() as con:
        return con.execute(
            "SELECT ocorrido_em-ocorrido_em%3600,tipo,COUNT(*),COALESCE(SUM(quantidade),0) FROM eventos "
            "WHERE ocorrido_em>=? AND ocorrido_em<? AND tipo IN ('execucao_iniciada','execucao_concluida') "
            "GROUP BY 1,2", (int(inicio), int(fim))).fetchall()


def entregas_por_canal(inicio, fim):
    """Entregas certas e falhas de cada canal, a última certa e o último erro.

    A sem confirmação já está entre as falhas: aqui interessa o canal que não respondeu.
    """
    canais = {}
    with _conn() as con:
        for canal, sucesso, total, ultimo in con.execute(
                "SELECT canal,sucesso,COUNT(*),MAX(entregue_em) FROM entregas_log "
                "WHERE entregue_em>=? AND entregue_em<? AND COALESCE(erro,'')<>? GROUP BY canal,sucesso",
                (int(inicio), int(fim), SEM_CONFIRMACAO)):
            item = canais.setdefault(canal, {"ok": 0, "falhas": 0, "ultimo_em": None, "erro": None})
            if sucesso:
                item.update(ok=int(total), ultimo_em=int(ultimo))
            else:
                item["falhas"] = int(total)
                linha = con.execute("SELECT erro FROM entregas_log WHERE canal=? AND sucesso=0 AND entregue_em=? "
                                    "LIMIT 1", (canal, ultimo)).fetchone()
                item["erro"] = linha[0] if linha else None
    return canais


def saude_fontes(inicio, fim):
    """Rodadas com e sem leitura de cada loja, com o tipo de cada falha."""
    with _conn() as con:
        linhas = con.execute(
            "SELECT tipo,fonte,COALESCE(motivo,''),COUNT(*) FROM eventos "
            "WHERE ocorrido_em>=? AND ocorrido_em<? AND fonte IS NOT NULL "
            "AND tipo IN ('ofertas_recebidas','fonte_falha') GROUP BY tipo,fonte,motivo",
            (int(inicio), int(fim)),
        ).fetchall()
    saude = {}
    for tipo, fonte, motivo, total in linhas:
        item = saude.setdefault(fonte, {"ok": 0, "falhas": {}})
        if tipo == "ofertas_recebidas":
            item["ok"] += int(total)
        else:
            item["falhas"][motivo or "erro"] = item["falhas"].get(motivo or "erro", 0) + int(total)
    return saude


def _caiu_o_bastante(preco, anterior):
    """Só a queda que justifica repostar reabre um canal já entregue.

    Antes qualquer centavo a menos reabria a oferta e ela voltava ao topo da
    fila a cada rodada, sem nunca ser repostada.
    """
    if preco is None or anterior is None:
        return False
    queda = max(0.0, float(config.QUEDA_PRECO_REPOST_PERCENT))
    if queda <= 0:
        return float(preco) < float(anterior)
    return float(preco) <= float(anterior) * (1 - queda / 100)


def canal_pendente(oferta_id, canal, preco=None, repetir_apos_dias=None, agora=None):
    with _conn() as con:
        row = con.execute("SELECT sucesso,preco,entregue_em FROM entregas WHERE id=? AND canal=?", (str(oferta_id), canal)).fetchone()
    if not row or not row[0]:
        return True
    if repetir_apos_dias is not None:
        momento = int(agora or time.time())
        corte = min(_inicio_do_dia(momento), momento - max(0, repetir_apos_dias) * 86400)
        if row[2] < corte:
            return True
    return _caiu_o_bastante(preco, row[1])


def entregue_em(oferta_id, canal) -> int:
    """Quando a oferta saiu na rede pela última vez (0 se nunca saiu)."""
    with _conn() as con:
        row = con.execute("SELECT entregue_em FROM entregas WHERE id=? AND canal=? AND sucesso=1",
                          (str(oferta_id), canal)).fetchone()
    return int(row[0]) if row else 0


def ha_canal_pendente(oferta_id, canais, preco=None):
    if not canais:
        return False
    marcas = ",".join("?" for _ in canais)
    with _conn() as con:
        rows = con.execute(f"SELECT canal,sucesso,preco FROM entregas WHERE id=? AND canal IN ({marcas})",
                           (str(oferta_id), *canais)).fetchall()
    entregues = {row[0]: row for row in rows}
    return any(canal not in entregues or not entregues[canal][1]
               or _caiu_o_bastante(preco, entregues[canal][2])
               for canal in canais)


def _estado(chave):
    with _conn() as con:
        row = con.execute("SELECT valor FROM estado WHERE chave=?", (chave,)).fetchone()
        return row[0] if row else None


def _definir_estado(chave, valor):
    with _conn() as con:
        con.execute("INSERT INTO estado(chave,valor) VALUES(?,?) ON CONFLICT(chave) DO UPDATE SET valor=excluded.valor", (chave, str(valor)))


_CHAVE_NOTAS = "notas_publicadas"


def _ler_notas(chave):
    try:
        return [float(n) for n in json.loads(_estado(chave) or "[]")]
    except (TypeError, ValueError):
        return []


def registrar_nota_publicada(nota, limite=80, fonte=None):
    """Guarda a nota das últimas ofertas publicadas, no geral e por loja."""
    for chave in [_CHAVE_NOTAS] + ([f"{_CHAVE_NOTAS}:{fonte}"] if fonte else []):
        notas = _ler_notas(chave) + [round(float(nota), 2)]
        _definir_estado(chave, json.dumps(notas[-limite:]))


def notas_publicadas(fonte=None):
    """Notas da loja; enquanto ela não tem 20 posts, as de todas."""
    da_loja = _ler_notas(f"{_CHAVE_NOTAS}:{fonte}") if fonte else []
    return da_loja if len(da_loja) >= 20 else _ler_notas(_CHAVE_NOTAS)


def registrar_estoque_lista(loja, ineditas, total, agora=None):
    """Guarda quantos produtos inéditos restam numa lista curada."""
    slug = str(loja).lower().replace(" ", "_")
    _definir_estado(f"estoque_lista_atual:{slug}", json.dumps({
        "loja": loja, "ineditas": int(ineditas), "total": int(total),
        "em": int(agora or time.time()),
    }))


def estoque_listas(max_idade_horas=48, agora=None):
    """Último estoque conhecido de cada lista curada, ignorando leituras antigas."""
    limite = int(agora or time.time()) - max_idade_horas * 3600
    with _conn() as con:
        linhas = con.execute(
            "SELECT valor FROM estado WHERE chave LIKE 'estoque_lista_atual:%'"
        ).fetchall()
    estoque = {}
    for (valor,) in linhas:
        try:
            dados = json.loads(valor)
        except (TypeError, ValueError):
            continue
        if int(dados.get("em") or 0) >= limite:
            estoque[dados["loja"]] = dados
    return estoque


def proximo_post():
    valor = _estado("next_post_at")
    return int(valor) if valor else None


def definir_proximo_post(timestamp):
    _definir_estado("next_post_at", int(timestamp))


def link_loja_site_sincronizado(data, fonte):
    return _estado(f"link_loja_site:{str(fonte).lower()}") == str(data)


def marcar_link_loja_site_sincronizado(data, fonte):
    _definir_estado(f"link_loja_site:{str(fonte).lower()}", str(data))


def campanha_enviada(data, campanha, canal="Telegram"):
    chave = f"campanha:{str(campanha).lower()}:{str(canal).lower()}"
    return _estado(chave) == str(data)


def marcar_campanha_enviada(data, campanha, canal="Telegram"):
    chave = f"campanha:{str(campanha).lower()}:{str(canal).lower()}"
    _definir_estado(chave, str(data))


def salvar_cupom(cupom: dict, agora=None):
    """Atualiza um cupom oficial visto na API e devolve seu identificador."""
    momento = int(agora or time.time())
    with _conn() as con:
        con.execute(
            "INSERT INTO cupons_ativos(id,fonte,codigo,titulo,tipo,condicao,destino,ativo_em,expira_em,visto_em) "
            "VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET "
            "codigo=excluded.codigo,titulo=excluded.titulo,tipo=excluded.tipo,condicao=excluded.condicao,"
            "destino=excluded.destino,ativo_em=excluded.ativo_em,"
            "expira_em=excluded.expira_em,visto_em=excluded.visto_em",
            (str(cupom["id"]), str(cupom["fonte"]), str(cupom.get("codigo") or ""),
             str(cupom.get("titulo") or cupom.get("codigo") or "Voucher"),
             str(cupom.get("tipo") or ("codigo" if cupom.get("codigo") else "voucher")),
             str(cupom.get("condicao") or ""), str(cupom["destino"]),
             # "vale_ate" é a nossa estimativa (radar): serve para parar de
             # divulgar, mas nunca aparece no post como validade da loja.
             cupom.get("ativo_em"), cupom.get("expira_em") or cupom.get("vale_ate"), momento),
        )
    return str(cupom["id"])


def cupom_pendente(cupom_id, canal):
    with _conn() as con:
        row = con.execute("SELECT sucesso FROM entregas_cupom WHERE id=? AND canal=?",
                          (str(cupom_id), str(canal))).fetchone()
    return not row or not bool(row[0])


def registrar_entrega_cupom(cupom_id, canal, sucesso, agora=None, desistir=False):
    """Com "desistir", a segunda falha seguida grava -1: o cupom não volta à fila."""
    with _conn() as con:
        con.execute(
            "INSERT INTO entregas_cupom(id,canal,sucesso,entregue_em) VALUES(?,?,?,?) "
            "ON CONFLICT(id,canal) DO UPDATE SET entregue_em=excluded.entregue_em,sucesso="
            "CASE WHEN ? AND excluded.sucesso=0 AND entregas_cupom.sucesso=0 THEN -1 ELSE excluded.sucesso END",
            (str(cupom_id), str(canal), int(bool(sucesso)), int(agora or time.time()), int(bool(desistir))),
        )


def guardar_post_telegram(post: dict):
    campos = ("mensagem_id", "oferta_id", "fonte", "preco", "condicao", "anuncio", "pagina", "legenda",
              "botoes", "publicado_em")
    with _conn() as con:
        con.execute(f"INSERT OR REPLACE INTO posts_telegram({','.join(campos)}) "
                    f"VALUES({','.join('?' * len(campos))})", [post[c] for c in campos])


def posts_telegram_desde(inicio) -> list:
    with _conn() as con:
        con.row_factory = sqlite3.Row
        return [dict(linha) for linha in con.execute(
            "SELECT * FROM posts_telegram WHERE publicado_em>=? ORDER BY publicado_em", (int(inicio),))]


_CAMPOS_POST = {"lido_em", "pedido_em", "suspeita", "suspeita_em", "situacao", "preco_aviso", "recusas"}


def atualizar_post_telegram(mensagem_id, **campos):
    if not campos or set(campos) - _CAMPOS_POST:
        raise ValueError("Campo de post inválido")
    with _conn() as con:
        con.execute(f"UPDATE posts_telegram SET {','.join(f'{c}=?' for c in campos)} WHERE mensagem_id=?",
                    [*campos.values(), int(mensagem_id)])


def registrar_mensagem_cupom(cupom_id, canal, mensagem_id="", agora=None):
    with _conn() as con:
        con.execute(
            "INSERT INTO mensagens_cupom(id,canal,mensagem_id,publicado_em) VALUES(?,?,?,?) "
            "ON CONFLICT(id,canal) DO UPDATE SET mensagem_id=excluded.mensagem_id,publicado_em=excluded.publicado_em,encerrado_em=NULL",
            (str(cupom_id), str(canal), str(mensagem_id or ""), int(agora or time.time())),
        )


def cupons_publicados_abertos():
    """Publicações de cupom ainda não marcadas como encerradas, com fonte e validade."""
    with _conn() as con:
        linhas = con.execute(
            "SELECT m.id,m.canal,m.mensagem_id,c.fonte,c.titulo,c.codigo,c.expira_em FROM mensagens_cupom m "
            "LEFT JOIN cupons_ativos c ON c.id=m.id WHERE m.encerrado_em IS NULL"
        ).fetchall()
    campos = ("id", "canal", "mensagem_id", "fonte", "titulo", "codigo", "expira_em")
    return [dict(zip(campos, linha)) for linha in linhas]


def marcar_cupom_encerrado(cupom_id, canal, agora=None):
    with _conn() as con:
        con.execute("UPDATE mensagens_cupom SET encerrado_em=? WHERE id=? AND canal=?",
                    (int(agora or time.time()), str(cupom_id), str(canal)))


def cupons_ativos(limite=5, agora=None):
    """Cupons que ainda nao expiraram (ou sem data oficial de expiracao)."""
    momento = int(agora or time.time())
    with _conn() as con:
        linhas = con.execute(
            "SELECT id,fonte,codigo,titulo,tipo,condicao,destino,ativo_em,expira_em FROM cupons_ativos "
            # Cupom do radar gravado sem validade (antes de 01/01/2027): vale 12 h.
            "WHERE expira_em>? OR (expira_em IS NULL AND (substr(id,1,6)<>'radar_' OR visto_em>?)) ORDER BY "
            # A validade do radar é estimada: não passa na frente das datas oficiais.
            "CASE WHEN expira_em IS NULL OR substr(id,1,6)='radar_' THEN 1 ELSE 0 END, "
            "expira_em ASC, visto_em DESC LIMIT ?",
            (momento, momento - 12 * 3600, int(limite)),
        ).fetchall()
    campos = ("id", "fonte", "codigo", "titulo", "tipo", "condicao", "destino", "ativo_em", "expira_em")
    return [dict(zip(campos, linha)) for linha in linhas]


def resumo_cupons_enviado(data_hora):
    return _estado("resumo_cupons:" + str(data_hora)) == "1"


def marcar_resumo_cupons_enviado(data_hora):
    _definir_estado("resumo_cupons:" + str(data_hora), "1")


def resumo_periodo(inicio, fim):
    """Publicadas e falhas por canal e loja; a sem confirmação fica fora das duas."""
    with _conn() as con:
        return con.execute(
            "SELECT canal,sucesso,fonte,COUNT(DISTINCT id) FROM entregas_log AS e "
            "WHERE entregue_em>=?1 AND entregue_em<?2 AND COALESCE(erro,'')<>?3 "
            "AND (sucesso=1 OR NOT EXISTS (SELECT 1 FROM entregas_log AS s WHERE s.id=e.id AND s.canal=e.canal "
            "AND s.erro=?3 AND s.entregue_em>=?1 AND s.entregue_em<?2)) "
            "GROUP BY canal,sucesso,fonte", (int(inicio), int(fim), SEM_CONFIRMACAO)).fetchall()


def sem_confirmacao(inicio, fim):
    """{canal: posts} que a rede não confirmou: podem ou não estar no ar."""
    with _conn() as con:
        return dict(con.execute(
            "SELECT canal,COUNT(DISTINCT id) FROM entregas_log WHERE entregue_em>=? AND entregue_em<? "
            "AND erro=? GROUP BY canal", (int(inicio), int(fim), SEM_CONFIRMACAO)).fetchall())


def publicacoes_por_fonte(inicio, fim):
    with _conn() as con:
        return dict(con.execute(
            "SELECT COALESCE(fonte,'Desconhecida'),COUNT(DISTINCT id) "
            "FROM entregas_log WHERE sucesso=1 AND entregue_em>=? AND entregue_em<? "
            "AND COALESCE(erro,'')<>? GROUP BY fonte", (int(inicio), int(fim), SEM_CONFIRMACAO)
        ).fetchall())


def publicacoes_por_fonte_canal(inicio, fim):
    with _conn() as con:
        linhas = con.execute(
            "SELECT COALESCE(fonte,'Desconhecida'),canal,COUNT(DISTINCT id) "
            "FROM entregas_log WHERE sucesso=1 AND entregue_em>=? AND entregue_em<? "
            "AND COALESCE(erro,'')<>? GROUP BY fonte,canal", (int(inicio), int(fim), SEM_CONFIRMACAO)
        ).fetchall()
    resultado = {}
    for fonte, canal, quantidade in linhas:
        resultado.setdefault(fonte, {})[canal] = int(quantidade)
    return resultado


def metadados_ofertas(ids):
    ids = [str(i) for i in ids if i]
    if not ids:
        return {}
    marcas = ",".join("?" for _ in ids)
    with _conn() as con:
        linhas = con.execute(
            f"SELECT id,preco,desconto,fonte,titulo,categoria,experimento,variante FROM postadas "
            f"WHERE id IN ({marcas})", ids
        ).fetchall()
    return {linha[0]: {
        "preco": linha[1], "desconto": linha[2], "fonte": linha[3],
        "titulo": linha[4], "categoria": linha[5],
        "experimento": linha[6], "variante": linha[7],
    } for linha in linhas}


def ofertas_recentes(limite=3):
    with _conn() as con:
        linhas = con.execute(
            "SELECT id,fonte,titulo,categoria,postada_em FROM postadas "
            "WHERE titulo IS NOT NULL ORDER BY postada_em DESC LIMIT ?", (int(limite),)
        ).fetchall()
    return [{"oferta_id": r[0], "fonte": r[1], "titulo": r[2],
             "categoria": r[3], "postada_em": r[4]} for r in linhas]


def ofertas_desde(dias=7, agora=None):
    """Histórico editorial para bloquear o mesmo produto com outro itemId."""
    limite = int(agora or time.time()) - max(0, int(dias)) * 86400
    with _conn() as con:
        linhas = con.execute(
            "SELECT id,fonte,titulo,categoria,postada_em,preco,loja "
            "FROM postadas WHERE titulo IS NOT NULL AND postada_em>=? "
            "ORDER BY postada_em DESC", (limite,)
        ).fetchall()
    campos = ("oferta_id", "fonte", "titulo", "categoria", "postada_em",
              "preco", "loja")
    return [dict(zip(campos, linha)) for linha in linhas]


def melhores_postadas_desde(inicio, limite=30):
    """Ofertas publicadas na janela, das maiores descontos para os menores."""
    with _conn() as con:
        linhas = con.execute(
            "SELECT id,fonte,titulo,categoria,preco,desconto,imagem FROM postadas "
            "WHERE titulo IS NOT NULL AND postada_em>=? AND preco>0 "
            "ORDER BY COALESCE(desconto,0) DESC, postada_em DESC LIMIT ?",
            (int(inicio), int(limite)),
        ).fetchall()
    campos = ("oferta_id", "fonte", "titulo", "categoria", "preco", "desconto", "imagem")
    return [dict(zip(campos, linha)) for linha in linhas]


def posts_hoje(agora=None):
    with _conn() as con:
        return int(con.execute(
            "SELECT COUNT(*) FROM postadas WHERE postada_em>=?",
            (_inicio_do_dia(agora),),
        ).fetchone()[0])


def posts_canal_hoje(canal, agora=None):
    """Conta ofertas distintas entregues hoje a um canal especifico."""
    with _conn() as con:
        return int(con.execute(
            "SELECT COUNT(DISTINCT id) FROM entregas_log WHERE canal=? "
            "AND sucesso=1 AND entregue_em>=?",
            (str(canal), _inicio_do_dia(agora)),
        ).fetchone()[0])


def posts_canal_desde(canal, inicio):
    with _conn() as con:
        return int(con.execute(
            "SELECT COUNT(DISTINCT id) FROM entregas_log WHERE canal=? "
            "AND sucesso=1 AND entregue_em>=?", (str(canal), int(inicio))
        ).fetchone()[0])


def posts_canal_entre(canal, inicio, fim):
    with _conn() as con:
        return int(con.execute(
            "SELECT COUNT(DISTINCT id) FROM entregas_log WHERE canal=? "
            "AND sucesso=1 AND entregue_em>=? AND entregue_em<?",
            (str(canal), int(inicio), int(fim))
        ).fetchone()[0])


def cupons_avulsos(canal, inicio, fim=None):
    """Cupons que saíram pelo Buffer com post próprio (os do resumo não contam)."""
    with _conn() as con:
        return int(con.execute(
            "SELECT COUNT(*) FROM entregas_cupom e JOIN buffer_posts b ON b.id=e.id AND b.canal=e.canal "
            "WHERE e.canal=? AND e.sucesso=1 AND b.criado_em>=? AND b.criado_em<?",
            (str(canal), int(inicio), int(fim if fim is not None else time.time() + 60)),
        ).fetchone()[0])


def cupons_por_canal(inicio, fim):
    """Cupons com post próprio em cada rede no período."""
    with _conn() as con:
        return {str(canal): int(total) for canal, total in con.execute(
            "SELECT canal,COUNT(*) FROM entregas_cupom WHERE sucesso=1 AND entregue_em>=? AND entregue_em<? GROUP BY canal",
            (int(inicio), int(fim)))}


def posts_por_loja_hoje(agora=None):
    with _conn() as con:
        linhas = con.execute(
            "SELECT loja,COUNT(*) FROM postadas WHERE postada_em>=? "
            "AND loja IS NOT NULL AND TRIM(loja)<>'' GROUP BY loja",
            (_inicio_do_dia(agora),),
        ).fetchall()
    return {str(loja).casefold(): int(total) for loja, total in linhas}


def registrar_vendas_produtos(ofertas, agora=None, janela_dias=7):
    """Guarda um retrato diário e devolve crescimento observado em 1 e N dias.

    `sales` não informa um período na API. Por isso os deltas só são calculados
    contra retratos realmente observados, nunca apresentados como dado oficial.
    """
    momento = int(agora or time.time())
    data = datetime.datetime.fromtimestamp(momento).date().isoformat()
    janela_dias = max(1, int(janela_dias))
    resultado = {}
    with _conn() as con:
        for oferta in ofertas or []:
            fonte = str(oferta.get("fonte") or "")
            oferta_id = str(oferta.get("oferta_id") or "")
            vendas = oferta.get("sales")
            if not (fonte and oferta_id) or vendas is None:
                continue
            try:
                vendas = max(0, int(vendas))
            except (TypeError, ValueError):
                continue
            deltas = {}
            for nome, dias in (("24h", 1), ("janela", janela_dias)):
                alvo = (datetime.datetime.fromtimestamp(momento).date()
                        - datetime.timedelta(days=dias)).isoformat()
                linha = con.execute(
                    "SELECT vendas FROM vendas_produto_diarias WHERE fonte=? "
                    "AND oferta_id=? AND data<=? ORDER BY data DESC LIMIT 1",
                    (fonte, oferta_id, alvo),
                ).fetchone()
                deltas[nome] = max(0, vendas - int(linha[0])) if linha else None
            resultado[(fonte, oferta_id)] = deltas
            con.execute(
                "INSERT INTO vendas_produto_diarias(data,fonte,oferta_id,vendas,observado_em) "
                "VALUES(?,?,?,?,?) ON CONFLICT(data,fonte,oferta_id) DO UPDATE SET "
                "vendas=MAX(vendas,excluded.vendas),observado_em=excluded.observado_em",
                (data, fonte, oferta_id, vendas, momento),
            )
        con.execute(
            "DELETE FROM vendas_produto_diarias WHERE data<?",
            ((datetime.datetime.fromtimestamp(momento).date()
              - datetime.timedelta(days=max(8, janela_dias + 2))).isoformat(),),
        )
    return resultado


# 90 dias (08/12/2026): dá o "preço normal" (mediana) além do menor preço.
DIAS_HISTORICO_PRECO = 90


def registrar_precos_produtos(ofertas, agora=None):
    """Guarda o menor preço visto no dia de cada produto apto a publicação."""
    momento = int(agora or time.time())
    hoje = datetime.datetime.fromtimestamp(momento).date()
    with _conn() as con:
        for oferta in ofertas or []:
            fonte = str(oferta.get("fonte") or "")
            oferta_id = str(oferta.get("oferta_id") or "")
            try:
                preco = float(oferta.get("price") or 0)
            except (TypeError, ValueError):
                continue
            if not (fonte and oferta_id) or preco <= 0:
                continue
            con.execute(
                "INSERT INTO precos_produto_diarios(data,fonte,oferta_id,preco) "
                "VALUES(?,?,?,?) ON CONFLICT(fonte,oferta_id,data) DO UPDATE SET "
                "preco=MIN(preco,excluded.preco)",
                (hoje.isoformat(), fonte, oferta_id, preco),
            )
        con.execute(
            "DELETE FROM precos_produto_diarios WHERE data<?",
            ((hoje - datetime.timedelta(days=DIAS_HISTORICO_PRECO + 1)).isoformat(),),
        )


def ofertas_do_dia(inicio, fim, limite=15):
    """Ofertas postadas na janela, das de maior desconto para as de menor."""
    with _conn() as con:
        linhas = con.execute(
            "SELECT id,titulo,preco,desconto,fonte FROM postadas "
            "WHERE postada_em>=? AND postada_em<? AND titulo IS NOT NULL "
            "AND preco>0 AND desconto>=20 AND desconto<=80 AND fonte IS NOT NULL "
            "ORDER BY desconto DESC LIMIT ?", (int(inicio), int(fim), int(limite)),
        ).fetchall()
    return [{"oferta_id": i, "productName": t, "price": p, "priceDiscountRate": d,
             "fonte": f} for i, t, p, d, f in linhas]


def candidatas_reel(inicio, fim, desconto_minimo=20, limite=40):
    """Ofertas postadas na janela com foto e desconto, das de maior desconto."""
    with _conn() as con:
        linhas = con.execute(
            "SELECT id,titulo,preco,desconto,fonte,categoria,imagem FROM postadas "
            "WHERE postada_em>=? AND postada_em<? AND titulo IS NOT NULL AND preco>0 "
            "AND desconto>=? AND desconto<=80 AND fonte IS NOT NULL "
            "ORDER BY desconto DESC LIMIT ?",
            (int(inicio), int(fim), float(desconto_minimo), int(limite)),
        ).fetchall()
    return [{"oferta_id": i, "productName": t, "price": p, "priceDiscountRate": d,
             "fonte": f, "categoria": c, "imageUrl": img}
            for i, t, p, d, f, c, img in linhas]


def reel_recente(oferta_id, desde):
    with _conn() as con:
        return con.execute("SELECT 1 FROM reels WHERE oferta_id=? AND publicado_em>=? LIMIT 1",
                           (str(oferta_id), int(desde))).fetchone() is not None


def registrar_reel(oferta_id, canal, media_id=None, agora=None):
    with _conn() as con:
        con.execute("INSERT OR IGNORE INTO reels(oferta_id,canal,media_id,publicado_em) VALUES(?,?,?,?)",
                    (str(oferta_id), str(canal), str(media_id or "") or None,
                     int(agora or time.time())))


def reels_publicados(inicio, fim):
    with _conn() as con:
        linha = con.execute("SELECT COUNT(*) FROM reels WHERE publicado_em>=? AND publicado_em<?",
                            (int(inicio), int(fim))).fetchone()
    return int(linha[0] or 0)


def carrossel_recente(oferta_id, desde):
    with _conn() as con:
        return con.execute("SELECT 1 FROM carrosseis WHERE oferta_id=? AND publicado_em>=? LIMIT 1",
                           (str(oferta_id), int(desde))).fetchone() is not None


def temas_carrossel_recentes(desde):
    """{tema: quando saiu pela última vez} dos carrosséis publicados desde então."""
    with _conn() as con:
        return {tema: int(quando) for tema, quando in con.execute(
            "SELECT tema, MAX(publicado_em) FROM carrosseis WHERE publicado_em>=? "
            "AND tema IS NOT NULL GROUP BY tema", (int(desde),))}


def registrar_carrossel(oferta_ids, canal, tema, media_id=None, agora=None):
    with _conn() as con:
        con.executemany(
            "INSERT OR IGNORE INTO carrosseis(oferta_id,canal,tema,media_id,publicado_em) VALUES(?,?,?,?,?)",
            [(str(i), str(canal), str(tema), str(media_id or "") or None, int(agora or time.time()))
             for i in oferta_ids])


def carrosseis_publicados(inicio, fim):
    with _conn() as con:
        linha = con.execute("SELECT COUNT(DISTINCT canal || publicado_em) FROM carrosseis "
                            "WHERE publicado_em>=? AND publicado_em<?", (int(inicio), int(fim))).fetchone()
    return int(linha[0] or 0)


def posts_da_reserva(inicio, fim):
    """Ofertas postadas na janela que vieram da reserva (API da loja fora)."""
    with _conn() as con:
        linha = con.execute(
            "SELECT COUNT(*) FROM postadas WHERE origem='reserva' "
            "AND postada_em>=? AND postada_em<?", (int(inicio), int(fim)),
        ).fetchone()
    return int(linha[0] or 0)


def historicos_a_buscar(oferta_ids, agora=None):
    """Os que ainda não foram perguntados ao site hoje. Dia passado não muda:
    uma pergunta por produto por dia basta."""
    hoje = datetime.datetime.fromtimestamp(int(agora or time.time())).date().isoformat()
    with _conn() as con:
        feitos = {linha[0] for linha in con.execute(
            "SELECT oferta_id FROM historico_site WHERE consultado_em=?", (hoje,))}
    return [i for i in dict.fromkeys(str(i or "") for i in oferta_ids) if i and i not in feitos]


def guardar_historicos_site(oferta_ids, historicos, agora=None):
    """Guarda a resposta do site; quem não tem histórico fica marcado também."""
    hoje = datetime.datetime.fromtimestamp(int(agora or time.time())).date()
    with _conn() as con:
        con.executemany(
            "INSERT INTO historico_site(oferta_id,consultado_em,precos) VALUES(?,?,?) "
            "ON CONFLICT(oferta_id) DO UPDATE SET consultado_em=excluded.consultado_em,"
            "precos=excluded.precos",
            [(i, hoje.isoformat(), str(historicos.get(i) or "")) for i in oferta_ids])
        con.execute("DELETE FROM historico_site WHERE consultado_em<?",
                    ((hoje - datetime.timedelta(days=3)).isoformat(),))


def _precos_do_site(texto, inicio, fim):
    """{dia: menor preço} de "2026-12-27=31;2026-12-28=29.99", de inicio até antes de fim."""
    dias = {}
    for parte in str(texto or "").split(";"):
        dia, _, valor = parte.partition("=")
        try:
            preco = float(valor)
            datetime.date.fromisoformat(dia)
        except ValueError:
            continue
        if preco > 0 and inicio <= dia < fim:
            dias[dia] = min(preco, dias.get(dia, preco))
    return dias


def dia_de(agora=None):
    return datetime.datetime.fromtimestamp(int(agora or time.time())).date()


def serie_precos(fonte, oferta_id, agora=None) -> list:
    """[(data, menor preço do dia)] dos dias anteriores observados (exclui o dia atual).

    Junta o que o bot anotou com o caderno e o histórico do site, dia a dia.
    """
    hoje = dia_de(agora)
    inicio = (hoje - datetime.timedelta(days=DIAS_HISTORICO_PRECO)).isoformat()
    with _conn() as con:
        linhas = con.execute(
            "SELECT data, preco FROM precos_produto_diarios "
            "WHERE fonte=? AND oferta_id=? AND data>=? AND data<? ORDER BY data",
            (str(fonte), str(oferta_id), inicio, hoje.isoformat()),
        ).fetchall()
        do_site = con.execute("SELECT precos FROM historico_site WHERE oferta_id=?",
                              (str(oferta_id),)).fetchone()
    dias = _precos_do_site(do_site and do_site[0], inicio, hoje.isoformat())
    for dia, preco in linhas:
        dias[dia] = min(float(preco), dias.get(dia, float(preco)))
    return [(datetime.date.fromisoformat(dia), dias[dia]) for dia in sorted(dias)]


def resumo_precos(serie, agora=None):
    """Quantos dias, o menor preço e o preço normal (mediana) de serie_precos."""
    if not serie:
        return None
    precos = sorted(preco for _, preco in serie)
    meio = len(precos) // 2
    mediana = precos[meio] if len(precos) % 2 else (precos[meio - 1] + precos[meio]) / 2
    return {"dias_observados": len(precos), "minimo_anterior": precos[0],
            "mediana": round(mediana, 2), "desde_dias": (dia_de(agora) - serie[0][0]).days}


def historico_preco(fonte, oferta_id, agora=None):
    return resumo_precos(serie_precos(fonte, oferta_id, agora), agora)


def falhas_consecutivas(canal, limite=20):
    """A sem confirmação não é sucesso: não pode zerar a sequência de falhas."""
    with _conn() as con:
        linhas = con.execute(
            "SELECT sucesso FROM entregas_log WHERE canal=? AND COALESCE(erro,'')<>? "
            "ORDER BY entregue_em DESC LIMIT ?", (str(canal), SEM_CONFIRMACAO, int(limite))
        ).fetchall()
    total = 0
    for (sucesso,) in linhas:
        if sucesso:
            break
        total += 1
    return total


def falha_canal_ja_alertada(canal):
    """Indica se a sequência atual de falhas já gerou um alerta privado."""
    return _estado(f"alerta_falha_canal:{str(canal).lower()}") == "1"


def marcar_falha_canal_alertada(canal):
    _definir_estado(f"alerta_falha_canal:{str(canal).lower()}", "1")


def limpar_alerta_falha_canal(canal):
    """Libera um novo alerta depois que o canal volta a publicar."""
    _definir_estado(f"alerta_falha_canal:{str(canal).lower()}", "0")


def salvar_desempenho(fonte, produtos, agora=None):
    """Substitui o retrato agregado de 7 dias; não recebe IDs de pedidos."""
    momento = int(agora or time.time())
    with _conn() as con:
        con.execute("DELETE FROM desempenho WHERE fonte=?", (str(fonte),))
        for produto in produtos or []:
            oferta_id = str(produto.get("oferta_id") or "").strip()
            if not oferta_id:
                continue
            comissao = produto.get("comissao", 0)
            if isinstance(produto.get("comissoes"), dict):
                comissao = sum(float(v or 0) for v in produto["comissoes"].values())
            con.execute(
                "INSERT INTO desempenho(fonte,oferta_id,categoria,conversoes,"
                "quantidade,comissao,atualizado_em) VALUES(?,?,?,?,?,?,?)",
                (str(fonte), oferta_id,
                 produto.get("categoria") or "outros",
                 int(produto.get("conversoes") or 0),
                 int(produto.get("quantidade") or 0), float(comissao or 0), momento),
            )


def multiplicador_desempenho(oferta):
    """Atalho para a mesma regra comercial usada na fila em lote."""
    chave = (str(oferta.get("fonte") or ""), str(oferta.get("oferta_id") or ""))
    return multiplicadores_desempenho([oferta]).get(chave, 1.0)


def multiplicadores_desempenho(ofertas):
    """Pontuação bayesiana limitada por conversão, comissão, recência e cancelamento."""
    ofertas = list(ofertas or [])
    fontes = sorted({str(o.get("fonte") or "") for o in ofertas if o.get("fonte")})
    if not fontes:
        return {}
    marcas = ",".join("?" for _ in fontes)
    limite = int(time.time()) - 7 * 86400
    with _conn() as con:
        linhas = con.execute(
            f"SELECT fonte,oferta_id,categoria,conversoes,comissao,atualizado_em "
            f"FROM desempenho "
            f"WHERE fonte IN ({marcas})", fontes
        ).fetchall()
        posts = dict(con.execute(
            f"SELECT fonte,COUNT(DISTINCT id) FROM entregas_log "
            f"WHERE sucesso=1 AND entregue_em>=? AND fonte IN ({marcas}) "
            f"GROUP BY fonte", (limite, *fontes)
        ).fetchall())
        posts_categoria = {(r[0], r[1] or "outros"): int(r[2]) for r in con.execute(
            f"SELECT fonte,COALESCE(categoria,'outros'),COUNT(DISTINCT id) "
            f"FROM postadas WHERE postada_em>=? AND fonte IN ({marcas}) "
            f"GROUP BY fonte,categoria", (limite, *fontes)
        ).fetchall()}
        cancelamentos = {r[0]: (int(r[1] or 0), int(r[2] or 0)) for r in con.execute(
            "SELECT fonte,SUM(conversoes),SUM(canceladas) FROM metricas_diarias "
            "WHERE canal='' AND data>=? GROUP BY fonte",
            ((datetime.date.today() - datetime.timedelta(days=30)).isoformat(),)
        ).fetchall()}

    exatas = {}
    categorias = {}
    totais = {}
    comissoes_categoria = {}
    comissoes_fonte = {}
    atualizacoes = {}
    for fonte, oferta_id, categoria, conversoes, comissao, atualizado_em in linhas:
        quantidade = int(conversoes or 0)
        exatas[(fonte, oferta_id)] = quantidade
        categorias[(fonte, categoria or "outros")] = (
            categorias.get((fonte, categoria or "outros"), 0) + quantidade
        )
        totais[fonte] = totais.get(fonte, 0) + quantidade
        chave_categoria = (fonte, categoria or "outros")
        comissoes_categoria[chave_categoria] = (
            comissoes_categoria.get(chave_categoria, 0.0) + float(comissao or 0)
        )
        comissoes_fonte[fonte] = comissoes_fonte.get(fonte, 0.0) + float(comissao or 0)
        atualizacoes[fonte] = max(atualizacoes.get(fonte, 0), int(atualizado_em or 0))

    total_posts = sum(int(v or 0) for v in posts.values())
    total_conversoes = sum(totais.values())
    total_comissao = sum(comissoes_fonte.values())
    taxa_base = (total_conversoes + 1.0) / (total_posts + 20.0)
    comissao_base = total_comissao / total_posts if total_posts else 0.0
    agora = int(time.time())

    resultado = {}
    for oferta in ofertas:
        fonte = str(oferta.get("fonte") or "")
        oferta_id = str(oferta.get("oferta_id") or "")
        categoria = str(oferta.get("categoria") or "outros")
        import config
        if agora - atualizacoes.get(fonte, 0) > config.DESEMPENHO_MAX_DIAS * 86400:
            resultado[(fonte, oferta_id)] = 1.0
            continue
        quantidade_posts = int(posts.get(fonte, 0))
        conversoes_fonte = totais.get(fonte, 0)
        taxa_fonte = (conversoes_fonte + taxa_base * 12) / (quantidade_posts + 12)
        fator = max(0.85, min(1.15, taxa_fonte / taxa_base)) if taxa_base else 1.0

        chave_categoria = (fonte, categoria)
        qtd_categoria = posts_categoria.get(chave_categoria, 0)
        conv_categoria = categorias.get(chave_categoria, 0)
        if qtd_categoria >= 3:
            taxa_categoria = (conv_categoria + taxa_base * 8) / (qtd_categoria + 8)
            fator *= max(0.90, min(1.12, taxa_categoria / taxa_base))

        if comissao_base and quantidade_posts >= 5:
            media_comissao = comissoes_fonte.get(fonte, 0.0) / quantidade_posts
            fator *= max(0.95, min(1.12, media_comissao / comissao_base))
        fator *= 1 + min(0.15, math.log1p(exatas.get((fonte, oferta_id), 0)) * 0.07)

        conversoes_30d, canceladas_30d = cancelamentos.get(fonte, (0, 0))
        total_resultados = conversoes_30d + canceladas_30d
        if total_resultados >= 5:
            fator *= max(0.82, 1 - (canceladas_30d / total_resultados) * 0.35)
        resultado[(fonte, oferta_id)] = round(max(0.75, min(1.50, fator)), 3)
    return resultado


def salvar_metricas_diarias(data, fonte, resumo, posts_por_canal=None,
                            cliques_por_canal=None, posts_total=None, agora=None):
    """Guarda séries agregadas; nunca recebe pedido ou comprador."""
    momento = int(agora or time.time())
    posts_por_canal = posts_por_canal or {}
    cliques_por_canal = cliques_por_canal or {}
    if fonte == "AliExpress":
        conversoes = int(resumo.get("pagos", 0)) + int(resumo.get("confirmados", 0))
        canceladas = int(resumo.get("invalidos", 0))
        comissao = sum(float(v or 0) for v in (resumo.get("comissoes") or {}).values())
        por_canal_comissao = {
            canal: sum(float(v or 0) for v in moedas.values())
            for canal, moedas in (resumo.get("comissoes_por_tracking") or {}).items()
        }
    else:
        conversoes = int(resumo.get("pendentes", 0)) + int(resumo.get("concluidas", 0))
        canceladas = int(resumo.get("canceladas", 0))
        comissao = float(resumo.get("comissao_estimada", 0)) + float(
            resumo.get("comissao_liquida", 0)
        )
        por_canal_comissao = {
            canal: float(valor or 0)
            for canal, valor in (resumo.get("comissao_por_tracking") or {}).items()
        }
    por_tracking = resumo.get("por_tracking") or {}
    canais = set(posts_por_canal) | set(por_tracking) | set(cliques_por_canal)
    with _conn() as con:
        linhas = [("", int(posts_total if posts_total is not None else
                            sum(posts_por_canal.values())), conversoes,
                   sum(int(p.get("quantidade") or 0) for p in resumo.get("produtos") or []),
                   comissao, canceladas, sum(cliques_por_canal.values()))]
        linhas.extend((canal, int(posts_por_canal.get(canal, 0)),
                       int(por_tracking.get(canal, 0)), 0,
                       float(por_canal_comissao.get(canal, 0)), 0,
                       int(cliques_por_canal.get(canal, 0))) for canal in canais)
        for canal, posts_qtd, conv_qtd, quantidade, valor, canc, cliques in linhas:
            con.execute(
                "INSERT INTO metricas_diarias(data,fonte,canal,posts,conversoes,"
                "quantidade,comissao,canceladas,cliques,atualizado_em) "
                "VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(data,fonte,canal) DO UPDATE SET "
                "posts=excluded.posts,conversoes=excluded.conversoes,"
                "quantidade=excluded.quantidade,comissao=excluded.comissao,"
                "canceladas=excluded.canceladas,cliques=excluded.cliques,"
                "atualizado_em=excluded.atualizado_em",
                (str(data), fonte, canal, posts_qtd, conv_qtd, quantidade,
                 valor, canc, cliques, momento),
            )
        for categoria, quantidade in (resumo.get("por_categoria") or {}).items():
            con.execute(
                "INSERT INTO metricas_categoria_diarias(data,fonte,categoria,"
                "conversoes,quantidade,atualizado_em) VALUES(?,?,?,?,?,?) "
                "ON CONFLICT(data,fonte,categoria) DO UPDATE SET "
                "conversoes=excluded.conversoes,quantidade=excluded.quantidade,"
                "atualizado_em=excluded.atualizado_em",
                (str(data), fonte, categoria, int(quantidade or 0),
                 int(quantidade or 0), momento),
            )
        corte = (datetime.date.fromisoformat(str(data)) - datetime.timedelta(days=180)).isoformat()
        con.execute("DELETE FROM metricas_diarias WHERE data<?", (corte,))
        con.execute("DELETE FROM metricas_categoria_diarias WHERE data<?", (corte,))
        con.execute("DELETE FROM experimentos_diarios WHERE data<?", (corte,))


def salvar_experimentos_diarios(data, fonte, produtos, inicio, fim, agora=None):
    momento = int(agora or time.time())
    produtos = produtos or []
    metas = metadados_ofertas(p.get("oferta_id") for p in produtos)
    agregados = {}
    with _conn() as con:
        for experimento, variante, posts in con.execute(
            "SELECT experimento,variante,COUNT(*) FROM postadas WHERE fonte=? "
            "AND postada_em>=? AND postada_em<? AND experimento IS NOT NULL "
            "GROUP BY experimento,variante", (fonte, int(inicio), int(fim))
        ).fetchall():
            agregados[(experimento, variante)] = [int(posts), 0, 0.0]
        for produto in produtos:
            meta = metas.get(str(produto.get("oferta_id")), {})
            experimento, variante = meta.get("experimento"), meta.get("variante")
            if not experimento or not variante:
                continue
            chave = (experimento, variante)
            agregado = agregados.setdefault(chave, [0, 0, 0.0])
            agregado[1] += int(produto.get("conversoes") or 0)
            valor = produto.get("comissao", 0)
            if isinstance(produto.get("comissoes"), dict):
                valor = sum(float(v or 0) for v in produto["comissoes"].values())
            agregado[2] += float(valor or 0)
        for (experimento, variante), valores in agregados.items():
            con.execute(
                "INSERT INTO experimentos_diarios(data,experimento,variante,fonte,"
                "posts,conversoes,comissao,atualizado_em) VALUES(?,?,?,?,?,?,?,?) "
                "ON CONFLICT(data,experimento,variante,fonte) DO UPDATE SET "
                "posts=excluded.posts,conversoes=excluded.conversoes,"
                "comissao=excluded.comissao,atualizado_em=excluded.atualizado_em",
                (str(data), experimento, variante, fonte, *valores, momento),
            )


def metricas_do_dia(data):
    """{loja: {canal: {conversoes, comissao, canceladas}}}; canal "" é o total."""
    with _conn() as con:
        linhas = con.execute(
            "SELECT fonte,canal,conversoes,comissao,canceladas FROM metricas_diarias "
            "WHERE data=?", (str(data),)).fetchall()
    resultado = {}
    for fonte, canal, conversoes, comissao, canceladas in linhas:
        resultado.setdefault(fonte, {})[canal] = {
            "conversoes": int(conversoes or 0), "comissao": float(comissao or 0),
            "canceladas": int(canceladas or 0)}
    return resultado


def tendencias_diarias(hoje=None, dias=7):
    hoje = hoje or datetime.date.today()
    inicio_atual = (hoje - datetime.timedelta(days=dias)).isoformat()
    inicio_anterior = (hoje - datetime.timedelta(days=dias * 2)).isoformat()
    fim_atual = hoje.isoformat()
    with _conn() as con:
        linhas = con.execute(
            "SELECT fonte,CASE WHEN data>=? THEN 'atual' ELSE 'anterior' END,"
            "SUM(posts),SUM(conversoes),SUM(comissao),SUM(canceladas),COUNT(DISTINCT data) "
            "FROM metricas_diarias WHERE canal='' AND data>=? AND data<? "
            "GROUP BY fonte,CASE WHEN data>=? THEN 'atual' ELSE 'anterior' END",
            (inicio_atual, inicio_anterior, fim_atual, inicio_atual),
        ).fetchall()
    resultado = {}
    for fonte, periodo, posts, conversoes, comissao, canceladas, qtd_dias in linhas:
        resultado.setdefault(fonte, {})[periodo] = {
            "posts": int(posts or 0), "conversoes": int(conversoes or 0),
            "comissao": float(comissao or 0), "canceladas": int(canceladas or 0),
            "dias": int(qtd_dias or 0),
        }
    return resultado


def resumo_experimentos(hoje=None, dias=30):
    hoje = hoje or datetime.date.today()
    inicio = (hoje - datetime.timedelta(days=dias)).isoformat()
    with _conn() as con:
        linhas = con.execute(
            "SELECT experimento,variante,SUM(posts),SUM(conversoes),SUM(comissao) "
            "FROM experimentos_diarios WHERE data>=? GROUP BY experimento,variante",
            (inicio,),
        ).fetchall()
    return [{"experimento": r[0], "variante": r[1], "posts": int(r[2] or 0),
             "conversoes": int(r[3] or 0), "comissao": float(r[4] or 0)}
            for r in linhas]


def ofertas_sem_conversao(inicio, convertidas, limite=3):
    convertidas = {str(i) for i in convertidas}
    with _conn() as con:
        linhas = con.execute(
            "SELECT id,fonte,titulo FROM postadas WHERE postada_em>=? "
            "AND titulo IS NOT NULL ORDER BY postada_em DESC", (int(inicio),)
        ).fetchall()
    return [linha for linha in linhas if linha[0] not in convertidas][:limite]


def relatorio_enviado(data):
    return _estado("ultimo_relatorio") == data


def marcar_relatorio_enviado(data):
    _definir_estado("ultimo_relatorio", data)


def bom_dia_enviado(data, canal):
    return _estado(f"ultimo_bom_dia_{canal.lower()}") == data


def marcar_bom_dia_enviado(data, canal):
    _definir_estado(f"ultimo_bom_dia_{canal.lower()}", data)
