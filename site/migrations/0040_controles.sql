-- Controles do painel: o site grava o pedido, o Worker do Telegram aplica no
-- minuto seguinte e responde na mesma linha. Só ajustes da lista permitida.
CREATE TABLE IF NOT EXISTS controle_estado (
  id INTEGER PRIMARY KEY CHECK (id=1),
  dados TEXT NOT NULL,
  atualizado_em INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS controle_pedidos (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  itens TEXT NOT NULL,
  antes TEXT NOT NULL,
  estado TEXT NOT NULL DEFAULT 'pendente',
  erro TEXT,
  criado_em INTEGER NOT NULL,
  respondido_em INTEGER
);
CREATE INDEX IF NOT EXISTS idx_controle_abertos ON controle_pedidos (id) WHERE estado IN ('pendente','aplicando');
