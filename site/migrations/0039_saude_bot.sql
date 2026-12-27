-- Saúde do bot no painel: só o último retrato (uma linha) e as leituras do
-- banco por dia (UTC), medidas de hora em hora pelo Worker do Telegram.
CREATE TABLE IF NOT EXISTS saude_bot (
  id INTEGER PRIMARY KEY CHECK (id=1),
  dados TEXT NOT NULL,
  atualizado_em INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS uso_d1 (
  dia TEXT PRIMARY KEY,
  lidas INTEGER NOT NULL,
  medido_em INTEGER NOT NULL
);
