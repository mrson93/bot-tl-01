-- Página de Conteúdo do painel (/admin/conteudo): produto pedido pelo dono e
-- aprovação das threads. Tabelas pequenas, longe de offers/offer_prices.
CREATE TABLE IF NOT EXISTS conteudo_pedidos (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  oferta_id TEXT NOT NULL,
  estado TEXT NOT NULL,
  leitura TEXT,
  previa TEXT,
  resultado TEXT,
  erro TEXT,
  criado_em INTEGER NOT NULL,
  mudou_em INTEGER NOT NULL,
  disparado_em INTEGER,
  disparos INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_conteudo_estado ON conteudo_pedidos (estado, mudou_em);
CREATE TABLE IF NOT EXISTS conteudo_threads (
  id TEXT PRIMARY KEY,
  data TEXT NOT NULL,
  dados TEXT NOT NULL,
  versao TEXT NOT NULL,
  decisao TEXT,
  decisao_versao TEXT,
  decidido_em INTEGER
);
