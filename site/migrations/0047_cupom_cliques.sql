-- Cliques nos cupons por dia e rede de onde a pessoa veio (o ?c= do post); sem
-- ?c= fica "site". Só contagens: nenhum dado de quem clicou.
CREATE TABLE IF NOT EXISTS cupom_cliques_diarios (
  dia TEXT NOT NULL,
  canal TEXT NOT NULL,
  cupom_id TEXT NOT NULL,
  quantidade INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (dia, canal, cupom_id)
) WITHOUT ROWID;
