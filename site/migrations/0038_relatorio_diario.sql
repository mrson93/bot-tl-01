-- Painel administrativo: um resumo por dia (contagens e valores somados, sem
-- pedido, comprador ou visitante). Cada abertura do painel lê só estas linhas.
CREATE TABLE IF NOT EXISTS relatorio_diario (
  data TEXT PRIMARY KEY,
  dados TEXT NOT NULL,
  texto TEXT,
  atualizado_em INTEGER NOT NULL
);
