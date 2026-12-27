-- Dois computadores com a extensão: só um lê por vez (uma linha só) e os que
-- apareceram ficam anotados para a página de Saúde. Sem dados pessoais: o id é
-- sorteado pela extensão e o nome é o que o dono escrever.
CREATE TABLE IF NOT EXISTS extensao_vez (
  id INTEGER PRIMARY KEY CHECK (id=1),
  computador TEXT NOT NULL,
  visto_em INTEGER NOT NULL,
  desde INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS extensao_computadores (
  id TEXT PRIMARY KEY,
  nome TEXT NOT NULL,
  visto_em INTEGER NOT NULL
);
-- Quantas vezes o bot de alertas foi aberto por cada convite (só a contagem).
CREATE TABLE IF NOT EXISTS alerta_inicios (
  dia TEXT NOT NULL,
  origem TEXT NOT NULL,
  total INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (dia, origem)
);
