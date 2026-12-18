// Matérias de utilidade (17/12/2026), parte da revisão do AdSense: conteúdo
// próprio, com dados do histórico de preços do site. Entram no D1 uma vez
// (site_migrations), como as demais matérias editoriais.
export const UTILITY_SEED_ID='utilidade-2026-12-v1';
const CATEGORIA='Guia prático';

export const UTILITY_ARTICLES=[
  {
    id:'utilidade-promocao-real',slug:'como-saber-se-promocao-e-real',
    title:'Desconto de 50%? Como saber se a promoção é real',
    excerpt:'Analisamos o histórico de mais de 1.300 produtos: o desconto anunciado ficava em 44%, mas o preço de hoje quase sempre era o preço normal. Veja como conferir antes de comprar.',
    meta_title:'Como saber se a promoção é real: o que mostram 50 mil preços',
    meta_description:'O desconto anunciado nas lojas fica em 44% em média, mas em 93% dos casos o preço "de" está inflado. Veja como checar se a oferta é real.',
    body_markdown:`## Resposta rápida

Não confie só na etiqueta "-50%". Compare o preço de hoje com o que o produto custou nas últimas semanas. Se o valor estiver perto da média ou do menor preço já visto, a oferta é boa. Se o desconto só existe porque o preço "de" é alto, ela é comum.

## O que o nosso histórico mostrou

O Tá Barato acompanha o preço dos mesmos produtos na Amazon, no Mercado Livre e na Shopee desde setembro de 2026. Até 17 de dezembro eram mais de 50 mil registros de preço. Separamos os 1.336 produtos que acompanhamos por pelo menos 14 dias e comparamos o que a loja anunciava com o que registramos.

- O desconto anunciado pelas lojas ficava, em média, em **44%**.
- Em **93%** dos produtos, o preço "de" estava mais de 30% acima da média que observamos no período.
- Só **7%** dos produtos estavam pelo menos 10% abaixo da própria média.
- **37%** estavam no menor preço já registrado, mas o menor preço costuma ficar apenas cerca de 10% abaixo da média.

Em outras palavras: na maioria das vezes, o "-44%" compara o preço de hoje com um valor que quase ninguém pagou. O produto não está necessariamente caro, mas também não está em promoção de verdade.

## Por que o preço "de" é tão alto

O preço riscado é definido pelo vendedor. Em marketplaces, muitos anúncios mantêm um preço de referência alto o ano inteiro, e o preço de venda fica sempre "com desconto". Em datas como Black Friday, alguns produtos sobem de preço nas semanas anteriores e voltam ao valor normal no dia da promoção.

Por isso o desconto em porcentagem diz pouco. O que diz muito é a comparação com o próprio histórico do produto.

## Como conferir em 3 passos

- **Olhe o histórico, não a etiqueta.** Em cada oferta do Tá Barato aparecem a média do período, o preço normal (mediana) e o menor preço observado. Se o preço de hoje está bem abaixo da média, é uma boa oportunidade.
- **Veja o selo do preço.** Marcamos cada produto com histórico suficiente como preço baixo, na média, preço alto ou desconto inflado. "Desconto inflado" significa que o preço riscado está muito acima do que registramos.
- **Compare o preço final.** Frete, cupom, moedas do aplicativo e parcelamento mudam o valor no carrinho. Às vezes uma oferta sem desconto com frete grátis sai mais barata que uma com "-50%" e frete pago.

## Quando vale comprar mesmo sem grande desconto

Se você precisa do produto agora e o preço está dentro da média, comprar não é um erro. O preço normal é, por definição, o preço que o produto costuma ter. O que vale evitar é pagar caro achando que está em promoção.

Já para compras que podem esperar, crie um alerta de preço. O site avisa no Telegram quando o produto baixar, sem você precisar ficar conferindo todo dia.

## Sinais de alerta

- Desconto acima de 60% em produto de marca conhecida, vendido por loja sem histórico.
- Preço "de" muito diferente do preço praticado em outras lojas.
- Produto que aparece "em promoção" toda semana com o mesmo desconto.
- Pressa artificial: contadores de tempo que reiniciam quando a página é recarregada.

## Como fizemos este levantamento

Usamos apenas os registros de preço do próprio Tá Barato. O preço "de" e o desconto vêm do que a loja informava no momento da consulta. Consideramos "inflado" o preço "de" mais de 30% acima da média que observamos. Os números são do período de 5 de setembro a 17 de dezembro de 2026 e mudam conforme o catálogo cresce.`
  },
  {
    id:'utilidade-historico-preco',slug:'como-funciona-historico-de-preco',
    title:'Como funciona o histórico de preço do Tá Barato',
    excerpt:'Média, preço normal, menor preço e o selo "desconto inflado": o que cada número significa e como usamos o histórico para dizer se uma oferta vale a pena.',
    meta_title:'Histórico de preço: como o Tá Barato calcula média e preço normal',
    meta_description:'Entenda como acompanhamos preços na Amazon, no Mercado Livre e na Shopee, o que significam média, mediana e menor preço e quais são os limites do método.',
    body_markdown:`## Resposta rápida

O Tá Barato registra o preço de cada produto várias vezes por dia. Com esses registros calculamos a média do período, o preço normal (mediana) e o menor preço observado. Comparando o preço de hoje com esses números, marcamos a oferta como preço baixo, na média, preço alto ou desconto inflado.

## De onde vêm os preços

Os produtos vêm da Amazon, do Mercado Livre e da Shopee. Um sistema automático consulta o preço exibido pela loja e guarda cada leitura com data e hora. Quando o produto deixa de estar disponível, ele sai do catálogo, mas o histórico fica guardado.

Cada página de oferta mostra quando o preço foi conferido pela última vez. Esse é o valor que usamos; o preço na loja pode ter mudado depois.

## Os números de cada produto

- **Preço atual**: o último valor consultado na loja.
- **Média do período**: a soma dos preços registrados dividida pelo número de registros, nos últimos 30 dias.
- **Preço normal (mediana)**: o valor do meio quando ordenamos os preços dos dias anteriores. A mediana ignora picos isolados, como um dia em que o preço subiu muito ou caiu por erro.
- **Menor preço observado**: o valor mais baixo que registramos.
- **Maior preço observado**: o mais alto, útil para ver a variação.

## Os selos de preço

Com histórico suficiente, cada oferta recebe um selo:

- **Preço baixo**: o preço de hoje está bem abaixo do normal do produto.
- **Na média**: o preço está próximo do que o produto costuma custar.
- **Preço alto**: o preço está acima do normal.
- **Desconto inflado**: o preço riscado pela loja está muito acima do que registramos. O desconto anunciado não reflete o preço praticado.

Um produto que acabou de entrar no catálogo não recebe selo. Esperamos ter registros de vários dias antes de dizer se o preço está bom.

## Um exemplo

Imagine um conjunto de roupa de treino acompanhado por 24 dias. A loja anuncia R$ 78,15 com 15% de desconto. No histórico, a média do período é R$ 80,33, o preço normal (mediana) é R$ 76,24 e o menor preço observado é R$ 71,47.

O preço de hoje está um pouco abaixo da média, mas acima do preço normal e cerca de 9% acima do menor valor já visto. O selo fica "na média": dá para comprar se precisar, mas não é o melhor momento. Se o produto voltar perto de R$ 71, aí sim é um preço baixo.

## Por que não usamos só o desconto da loja

O desconto anunciado compara o preço de hoje com um preço de referência definido pelo vendedor. Nos produtos que acompanhamos por 14 dias ou mais, esse preço de referência estava mais de 30% acima da média observada em 93% dos casos. O histórico mostra o que de fato aconteceu com o preço. Veja os números em [Como saber se a promoção é real](https://canaltabarato.com.br/blog/como-saber-se-promocao-e-real).

## Limites do método

- Registramos o preço exibido na página do produto. Cupons, frete, moedas do aplicativo e preços para membros de programas de assinatura podem mudar o total no carrinho.
- Variações do mesmo anúncio (cor, tamanho, voltagem) podem ter preços diferentes. Usamos o preço principal exibido.
- Se a loja muda o anúncio de forma importante, o histórico pode misturar produtos diferentes por alguns dias.
- O histórico começa quando o produto entra no catálogo. Antes disso, não temos registro.

## Como usar o histórico na prática

Se o preço está abaixo do normal e perto do menor já visto, é uma boa hora para comprar. Se está na média, compre se precisar agora; se puder esperar, crie um alerta de preço e receba um aviso no Telegram quando baixar.`
  },
  {
    id:'utilidade-cupons',slug:'como-usar-cupons-shopee-amazon-mercado-livre',
    title:'Cupons na Shopee, Amazon e Mercado Livre: como usar sem cair em pegadinha',
    excerpt:'Valor mínimo, limite de uso, categoria e prazo: o que conferir em um cupom antes de comprar e como saber se ele realmente baixa o preço final.',
    meta_title:'Como usar cupons na Shopee, Amazon e Mercado Livre',
    meta_description:'Veja as regras que mais travam um cupom (valor mínimo, limite de uso, categoria e prazo) e como conferir se o desconto vale a pena.',
    body_markdown:`## Resposta rápida

Antes de usar um cupom, confira quatro coisas: valor mínimo do pedido, limite de uso, produtos ou categorias válidas e prazo. Depois compare o preço final no carrinho com o preço do mesmo produto sem cupom em outra loja. Cupom bom é o que baixa o total, não o que obriga a gastar mais.

## As regras que mais travam um cupom

- **Valor mínimo**: muitos cupons só funcionam acima de um valor de compra. Se você precisa acrescentar itens que não ia comprar, o desconto pode não compensar.
- **Limite de uso**: alguns cupons valem para os primeiros clientes ou têm número limitado de usos. Quando esgotam, deixam de aparecer no carrinho.
- **Categoria ou produto**: cupons de loja valem só para produtos daquela loja; cupons de categoria valem só para ela.
- **Prazo**: a maioria vale por poucas horas ou dias. Cupons de datas especiais costumam ter horário de início.
- **Primeira compra**: alguns são só para quem nunca comprou na plataforma ou no aplicativo.
- **Desconto máximo**: um cupom de 20% pode ter teto em reais, o que reduz o desconto em compras maiores.

## Diferenças entre as plataformas

Na **Shopee**, há cupons da própria plataforma, cupons de loja e cupons de frete. Muitos precisam ser "resgatados" antes, na página do cupom ou da loja, para aparecer no carrinho. Moedas da Shopee também podem abater parte do valor.

Na **Amazon**, alguns produtos têm um cupom que aparece como uma caixinha para marcar na página do produto. O desconto é aplicado no fechamento do pedido. Há também códigos promocionais digitados no pagamento.

No **Mercado Livre**, os cupons aparecem na área de cupons da conta e são aplicados no pagamento quando o produto se encaixa nas regras. Algumas ofertas trazem desconto à vista no Pix ou condições diferentes no parcelamento.

As regras mudam com frequência; confira sempre o texto do cupom na própria plataforma.

## Como saber se o cupom vale a pena

- Monte o carrinho com o que você realmente vai comprar.
- Veja o total com o cupom, já com o frete.
- Compare com o preço do mesmo produto sem cupom, no histórico do Tá Barato ou em outra loja.
- Se o produto subiu de preço junto com o cupom, o desconto pode ser só aparente.

## Um exemplo de conta

Um fone custa R$ 120 e há um cupom de R$ 20 para compras acima de R$ 150. Para usar o cupom, você precisaria colocar mais R$ 30 em produtos. Se esses produtos não estavam nos seus planos, o pedido sai por R$ 130 em vez de R$ 120: você gastou R$ 10 a mais para "ganhar" um desconto.

Agora outro caso: o mesmo fone, com um cupom de 10% sem valor mínimo e teto de R$ 15. O desconto é de R$ 12 e o total cai para R$ 108. Esse cupom vale a pena, desde que o preço do fone não esteja acima do normal no histórico.

## Cupom de frete ou cupom de desconto?

Quando a plataforma permite escolher, faça a conta com os dois. Em produtos baratos e pesados, o frete costuma pesar mais, e o cupom de frete rende mais. Em produtos caros com frete barato ou grátis, o cupom de desconto em porcentagem quase sempre ganha.

## Onde acompanhar cupons

O Tá Barato publica cupons ativos na página [Cupons](https://canaltabarato.com.br/cupons) e no canal de cupons no Telegram, com as condições informadas pela loja. Quando um cupom deixa de funcionar, ele sai da lista.

## Erros comuns

- Achar que o cupom acumula com outro: em geral, só um cupom de plataforma vale por pedido.
- Não resgatar o cupom antes de ir ao carrinho, na Shopee.
- Esquecer do valor mínimo depois de tirar um item do carrinho.
- Fechar a compra sem conferir o frete, que pode anular o desconto.`
  },
  {
    id:'utilidade-frete',slug:'frete-gratis-vale-a-pena-preco-final',
    title:'Frete grátis vale a pena? Como comparar o preço final',
    excerpt:'Preço baixo com frete caro, frete grátis com preço maior, prazo e devolução: como comparar ofertas pelo valor que você realmente vai pagar.',
    meta_title:'Frete grátis vale a pena? Como comparar o preço final',
    meta_description:'Aprenda a comparar ofertas pelo preço final: produto, frete, prazo, cupom e devolução. Nem sempre o frete grátis é a opção mais barata.',
    body_markdown:`## Resposta rápida

Compare sempre o total: preço do produto + frete − cupons. Frete grátis só é vantagem se o total ficar menor ou igual ao das outras opções e o prazo servir para você. Em produtos baratos, o frete costuma pesar mais que o desconto.

## Por que o preço do anúncio não é o preço final

O preço que aparece na busca é só o do produto. No carrinho entram o frete, que depende do seu CEP, e os descontos de cupom, moedas ou forma de pagamento. Dois anúncios com o mesmo preço podem ter totais bem diferentes.

Por isso o Tá Barato mostra o preço consultado na página do produto e avisa que frete, cupons e condições do aplicativo podem mudar o total.

## Quando o frete grátis compensa

- **Produtos baratos**: em uma compra de R$ 30, um frete de R$ 15 é metade do valor. Aqui o frete grátis quase sempre ganha.
- **Mesmo produto em lojas diferentes**: um preço um pouco maior com frete grátis pode sair mais barato que o menor preço com frete pago.
- **Vários itens da mesma loja**: juntar produtos pode atingir o valor mínimo para frete grátis.

## Quando não compensa

- Quando o preço do produto sobe para "embutir" o frete. Compare com o histórico: se o preço está acima do normal, o frete grátis pode estar saindo caro.
- Quando você precisa acrescentar itens que não ia comprar só para ganhar o frete.
- Quando o prazo é longo demais para a sua necessidade.

## Um exemplo de conta

Uma garrafa térmica aparece em duas lojas. Na primeira custa R$ 49,90 com frete de R$ 18,90: total de R$ 68,80, entrega em 3 dias. Na segunda custa R$ 59,90 com frete grátis: total de R$ 59,90, entrega em 6 dias.

A segunda sai R$ 8,90 mais barata, mesmo com o preço do produto mais alto. Se você não tem pressa, é a melhor escolha. Se precisa da garrafa para uma viagem daqui a 4 dias, a primeira resolve, e a diferença passa a ser o preço da rapidez.

Agora some um cupom de R$ 15 válido só na primeira loja: o total cai para R$ 53,80, e ela volta a ganhar. Por isso a comparação precisa ser feita no carrinho, com tudo aplicado.

## Programas de assinatura

Amazon Prime, Meli+ e outros programas oferecem frete grátis em muitos produtos, além de outros benefícios. Valem a pena para quem compra com frequência. Para quem compra pouco, o valor da assinatura pode passar do que se economiza em frete. Faça a conta com o seu número de pedidos por mês.

## Prazo e devolução também têm preço

- **Prazo**: entregas rápidas costumam vir de produtos em estoque no centro de distribuição da plataforma. Produtos importados podem levar semanas.
- **Devolução**: veja se a devolução é grátis e qual o prazo. Pelo Código de Defesa do Consumidor, compras feitas fora da loja física podem ser desistidas em até 7 dias do recebimento.
- **Vendedor**: lojas oficiais e vendedores bem avaliados costumam resolver problemas com mais facilidade.

## Um jeito simples de comparar

- Coloque o produto no carrinho em cada loja com o seu CEP.
- Aplique os cupons disponíveis.
- Anote o total e o prazo.
- Escolha o menor total que chega no prazo de que você precisa.

Se o produto não é urgente, crie um alerta de preço no Tá Barato: você recebe um aviso no Telegram quando ele baixar e decide com calma.`
  },
];

export async function ensureUtilitySeed(env,now=Math.floor(Date.now()/1000)){
  await env.DB.prepare('CREATE TABLE IF NOT EXISTS site_migrations (id TEXT PRIMARY KEY,applied_at INTEGER NOT NULL)').run();
  const applied=await env.DB.prepare('SELECT id FROM site_migrations WHERE id=?').bind(UTILITY_SEED_ID).first();
  if(applied) return {created:0};
  const statements=UTILITY_ARTICLES.map((article,index)=>env.DB.prepare(`INSERT OR IGNORE INTO blog_posts
    (id,slug,title,excerpt,body_markdown,cover_image_url,category,status,meta_title,meta_description,published_at,created_at,updated_at)
    VALUES(?,?,?,?,?,NULL,?,'published',?,?,?,?,?)`).bind(article.id,article.slug,article.title,article.excerpt,article.body_markdown,
    CATEGORIA,article.meta_title,article.meta_description,now-index*60,now,now));
  statements.push(env.DB.prepare('INSERT INTO site_migrations(id,applied_at) VALUES(?,?)').bind(UTILITY_SEED_ID,now));
  await env.DB.batch(statements);
  return {created:UTILITY_ARTICLES.length};
}
