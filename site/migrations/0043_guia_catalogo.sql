-- 1) Quais ofertas do catálogo aparecem em cada guia do blog. Só os códigos: o
-- preço é lido da oferta na hora. Refeito a cada 12 h (_tema_ofertas.js).
CREATE TABLE IF NOT EXISTS guia_catalogo (
  slug TEXT PRIMARY KEY,
  calculado_em INTEGER NOT NULL,
  ids TEXT NOT NULL DEFAULT '[]'
);

-- 2) Guias antigos com o mês no nome ("em outubro de 2026"): tira só o mês. O
-- robô refaz o texto deles depois, um por rodada (VERSAO_SELECAO em guias.py).
UPDATE blog_posts SET
  title=replace(replace(replace(title,' em outubro de 2026',''),' em novembro de 2026',''),' em dezembro de 2026','')
WHERE slug LIKE 'melhor-%' AND title LIKE '% de 2026:%';
UPDATE blog_posts SET meta_title=title
WHERE slug LIKE 'melhor-%' AND meta_title LIKE '% de 2026:%' AND title NOT LIKE '% de 2026:%';

-- 3) Matéria da creatina. As linhas entre chaves viram preços de hoje.
INSERT OR IGNORE INTO blog_posts(id,slug,title,excerpt,body_markdown,cover_image_url,category,status,meta_title,meta_description,published_at,created_at,updated_at)
VALUES('tema-tipos-de-creatina','tipos-de-creatina','Creatina monohidratada ou micronizada: qual a diferença e quanto custa a dose',
'A micronizada é a mesma creatina monohidratada, em pó mais fino. Veja o que muda em cada tipo e compare os potes pelo preço de cada dose de 3 g.',
'A dúvida na hora de comprar é sempre a mesma: por que um pote custa o dobro do outro, se os dois dizem "creatina 100% pura"? Nesta página explicamos a diferença entre os tipos e comparamos os potes do nosso catálogo pelo que importa no bolso: o preço de cada dose.

## Resposta rápida

- **Monohidratada e micronizada são a mesma substância.** A micronizada só foi moída mais fina, o que ajuda a misturar.
- **Creapure é uma marca de monohidratada**, feita na Alemanha. Você paga pela origem da matéria-prima, não por outro tipo de creatina.
- **HCl e outras formas** não se mostraram superiores à monohidratada nas revisões de estudos que consultamos.
- **Compare o preço por dose, não o preço do pote.** Um pote maior pode parecer caro e sair mais barato.

{{creatina-hoje}}

## O que muda em cada tipo de creatina

{{creatina-tipos}}

### Monohidratada

É a creatina comum. A Sociedade Internacional de Nutrição Esportiva a descreve como a forma mais estudada e a mais eficaz entre as disponíveis em suplementos. Se o rótulo diz só "creatina monohidratada", é dela que se trata.

### Micronizada

É a monohidratada com partículas menores. A diferença aparece no copo: o pó se espalha melhor e sobra menos no fundo. Não é uma creatina mais forte. Quando as duas custam parecido, escolha a que preferir.

### Creapure

É o nome comercial da monohidratada fabricada pela Alzchem, na Alemanha. Várias marcas de suplemento compram essa matéria-prima e colocam o selo no pote.

{{creatina-creapure}}

### HCl e outras formas

O cloridrato de creatina (HCl) dissolve com mais facilidade e costuma ser vendido em porções menores. Uma revisão publicada em 2022 na revista Nutrients não encontrou prova de que outras formas superem a monohidratada. Antes de pagar mais, veja no rótulo quantos gramas de creatina há em cada porção.

## Menor preço por dose hoje

{{creatina-ranking}}

A conta divide o preço do pote pelo número de porções de 3 g. Entram só potes de creatina pura em pó, com o peso escrito no título e o preço lido nos últimos 3 dias. Ficam de fora kits, cápsulas, misturas e versões com sabor, porque nelas parte do peso não é creatina. O frete não está incluído.

Usamos 3 g porque é a quantidade diária de referência nas regras da Anvisa para suplementos com creatina. Aqui ela serve só de medida para comparar potes. A quantidade para cada pessoa é assunto do rótulo e do nutricionista ou médico.

## Pote maior compensa?

{{creatina-tamanhos}}

O "preço do meio" é aquele em que metade dos potes custa menos e metade custa mais. Ele evita que uma promoção isolada distorça a comparação. Antes de levar o pote grande, confira a validade e pense em quanto tempo ele vai durar na sua casa.

## O que conferir antes de comprar

- **Gramas de creatina por porção.** Se a porção tem 5 g e só 3 g são de creatina, o restante é outro ingrediente.
- **Lista de ingredientes.** No pote de creatina pura, ela deve ser o único item.
- **Peso do pote.** Há embalagens parecidas de 100 g, 150 g, 250 g e 300 g.
- **Quem vende.** Prefira a loja da marca ou um vendedor bem avaliado.
- **Lacre e validade.** Confira assim que receber.

## O que a Anvisa encontrou nas creatinas

Em abril de 2025, a Anvisa divulgou a análise de dezenas de creatinas vendidas no Brasil. A quantidade de creatina estava dentro do esperado. O que apareceu foram várias incorreções nos rótulos. Por isso vale ler a embalagem com calma, mesmo nas marcas conhecidas.

Pela regra brasileira, o suplemento de creatina é para adultos a partir de 19 anos, e o rótulo deve avisar que ele não deve ser consumido por gestantes, lactantes e crianças.

## Perguntas frequentes

### Creatina micronizada é melhor que a monohidratada?

Não. É a mesma creatina em pó mais fino. Ela mistura melhor, e essa é a vantagem.

### Vale pagar mais por Creapure?

Só se a origem da matéria-prima for importante para você. O tipo de creatina é o mesmo da monohidratada comum.

### Creatina em cápsula compensa?

Compare pelos gramas de creatina por dia, não pelo número de cápsulas. O rótulo informa quantas cápsulas formam uma porção. Não colocamos cápsulas na tabela porque o título do anúncio raramente traz esse número.

### Por que o preço muda de um dia para o outro?

As lojas mudam preços e cupons o tempo todo. Esta página usa a última leitura do nosso catálogo e mostra a data ao lado de cada preço. O valor final é sempre o da loja.

## Fontes consultadas

- [Anvisa: resultados da análise de creatinas, abril de 2025](https://www.gov.br/anvisa/pt-br/assuntos/noticias-anvisa/2025/creatinas-anvisa-divulga-resultados-de-analise-em-suplementos)
- [Anvisa: voto nº 135/2025, sobre as regras da creatina em suplementos](https://www.gov.br/anvisa/pt-br/composicao/diretoria-colegiada/reunioes-da-diretoria/votos/2025/rop-8.2025/2-5.pdf)
- [Sociedade Internacional de Nutrição Esportiva: posição sobre a creatina, 2017](https://pmc.ncbi.nlm.nih.gov/articles/PMC5469049/)
- [Nutrients: revisão crítica sobre a creatina e outras formas, 2022](https://pmc.ncbi.nlm.nih.gov/articles/PMC8912867/)

Este texto é informativo e não substitui a orientação de um nutricionista ou médico.',
'https://canaltabarato.com.br/images/blog/tipos-de-creatina.jpg','Entenda antes de comprar','published','Creatina monohidratada ou micronizada? Diferença e preço',
'A micronizada é a monohidratada em pó mais fino. Entenda Creapure e HCl e compare os potes pelo preço de cada dose de 3 g, atualizado todo dia.',
CAST(strftime('%s','now') AS INTEGER),CAST(strftime('%s','now') AS INTEGER),CAST(strftime('%s','now') AS INTEGER));
