-- Caderno de preços: um preço por dia de tudo que a extensão lê nas listas do
-- Mercado Livre e da Amazon, mesmo do que o bot não posta. Uma linha por produto
-- ("2026-12-28=29.99;2026-12-29=31") para gastar pouco do limite diário do D1.
CREATE TABLE IF NOT EXISTS caderno_precos (
  id TEXT PRIMARY KEY,
  precos TEXT NOT NULL,
  anunciado REAL NOT NULL DEFAULT 0,
  visto_em INTEGER NOT NULL
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS caderno_precos_meta (
  id INTEGER PRIMARY KEY CHECK (id=1),
  calculado_em INTEGER NOT NULL
);
