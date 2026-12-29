-- Preço normal (mediana de 90 dias, sem contar hoje) de cada oferta, para o
-- selo dos cards usar a mesma regra dos posts, da página e do bot.
ALTER TABLE offer_stats ADD COLUMN normal REAL;
ALTER TABLE offer_stats ADD COLUMN dias_normal INTEGER;

-- Quantas conferências por dia (site, bot, grupo) e o que deu. Só totais: nem o
-- link nem quem perguntou ficam guardados.
CREATE TABLE IF NOT EXISTS conferencias(
  dia TEXT NOT NULL,
  origem TEXT NOT NULL,
  resultado TEXT NOT NULL,
  quantidade INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY(dia,origem,resultado)
) WITHOUT ROWID;

-- Os dois artigos que explicam os selos falavam em "média". A troca é por trecho:
-- texto que já tiver sido editado no painel fica como está.
UPDATE blog_posts SET updated_at=unixepoch(),body_markdown=replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(body_markdown,
  'Com esses registros calculamos a média do período, o preço normal (mediana) e o menor preço observado. Comparando o preço de hoje com esses números, marcamos a oferta como preço baixo, na média, preço alto ou desconto inflado.',
  'Com esses registros calculamos o preço normal (mediana) e o menor preço observado. Comparando o preço de hoje com o normal, marcamos a oferta como preço baixo, preço normal, preço alto ou desconto inflado.'),
  '- **Média do período**: a soma dos preços registrados dividida pelo número de registros, nos últimos 30 dias.'||char(10)||'',
  ''),
  'o valor do meio quando ordenamos os preços dos dias anteriores.',
  'o valor do meio quando ordenamos os preços dos dias anteriores, em até 90 dias.'),
  '- **Preço baixo**: o preço de hoje está bem abaixo do normal do produto.',
  '- **Preço baixo**: o preço de hoje está 5% ou mais abaixo do normal do produto.'),
  '- **Na média**: o preço está próximo do que o produto costuma custar.',
  '- **Preço normal**: o preço está próximo do que o produto costuma custar.'),
  '- **Preço alto**: o preço está acima do normal.',
  '- **Preço alto**: o preço está 5% ou mais acima do normal.'),
  '- **Desconto inflado**: o preço riscado pela loja está muito acima do que registramos. O desconto anunciado não reflete o preço praticado.',
  '- **Desconto inflado**: a loja anuncia 20% ou mais de desconto, mas o preço de hoje é o de costume.'),
  'Esperamos ter registros de vários dias antes de dizer se o preço está bom.',
  'Esperamos ter pelo menos 7 dias de registro antes de dizer se o preço está bom. Você pode conferir qualquer produto pelo link em [Conferir desconto](https://canaltabarato.com.br/conferir).'),
  'No histórico, a média do período é R$ 80,33, o preço normal (mediana) é R$ 76,24 e o menor preço observado é R$ 71,47.',
  'No histórico, o preço normal (mediana) é R$ 76,24 e o menor preço observado é R$ 71,47.'),
  'O preço de hoje está um pouco abaixo da média, mas acima do preço normal e cerca de 9% acima do menor valor já visto. O selo fica "na média": dá',
  'O preço de hoje está perto do normal e cerca de 9% acima do menor valor já visto. O selo fica "preço normal": dá'),
  'Se está na média, compre se precisar agora',
  'Se está no preço normal, compre se precisar agora'),
  excerpt=replace(excerpt,
  'Média, preço normal, menor preço e o selo "desconto inflado"',
  'Preço normal, menor preço e o selo "desconto inflado"'),
  meta_title=replace(meta_title,
  'calcula média e preço normal',
  'calcula o preço normal'),
  meta_description=replace(meta_description,
  'o que significam média, mediana e menor preço',
  'o que significam preço normal e menor preço')
WHERE slug='como-funciona-historico-de-preco';
UPDATE blog_posts SET updated_at=unixepoch(),body_markdown=replace(replace(body_markdown,
  'aparecem a média do período, o preço normal (mediana) e o menor preço observado. Se o preço de hoje está bem abaixo da média, é uma boa oportunidade.',
  'aparecem o preço normal (mediana) e o menor preço observado. Se o preço de hoje está bem abaixo do normal, é uma boa oportunidade.'),
  'como preço baixo, na média, preço alto ou desconto inflado. "Desconto inflado" significa que o preço riscado está muito acima do que registramos.',
  'como preço baixo, preço normal, preço alto ou desconto inflado. "Desconto inflado" significa que a loja anuncia desconto, mas o preço é o de costume.')
WHERE slug='como-saber-se-promocao-e-real';
