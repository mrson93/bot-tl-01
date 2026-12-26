-- As filas de releitura varriam o catálogo inteiro a cada pedido (~700 mil linhas
-- por dia). Troca um índice sem uso por outro, sem aumentar as gravações.
CREATE INDEX IF NOT EXISTS idx_offers_fila
  ON offers(source,availability,COALESCE(last_checked_at,0));
DROP INDEX IF EXISTS idx_offers_availability_checked;
