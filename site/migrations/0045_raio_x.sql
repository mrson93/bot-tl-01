-- Números de cada Raio-X dos descontos (uma linha por semana, com a data do
-- domingo): sem isto a página com a evolução não teria as primeiras edições.
CREATE TABLE IF NOT EXISTS raio_x (
  dia TEXT PRIMARY KEY,
  numeros TEXT NOT NULL,
  criado_em INTEGER NOT NULL
) WITHOUT ROWID;
