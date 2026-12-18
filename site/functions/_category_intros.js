// Texto próprio no topo de cada categoria (página 1). Escrito em 17/12/2026
// para a revisão do AdSense: sem ele a categoria era só uma lista de produtos.
// Os números vêm do histórico do próprio site (produtos acompanhados por 14
// dias ou mais, de 05/09 a 17/12/2026) e ficam datados no texto.
import {html} from './_site.js';

const INTROS={
  eletronicos:{
    texto:['Em eletrônicos, a etiqueta de desconto engana mais do que em qualquer outra categoria. Fone, caixa de som, celular e acessórios passam semanas com um preço "de" alto que quase ninguém pagou, e o "por" costuma ser o preço normal do produto.',
      'Por isso cada item desta página mostra o histórico que o Tá Barato registrou, e não só o desconto informado pela loja. Antes de comprar, compare o preço de hoje com o menor valor observado e com a média do período.'],
    dicas:['Confira a ficha técnica na página do fabricante: potência, bateria e versão do Bluetooth mudam entre modelos com nomes parecidos.',
      'Em celulares, veja se o aparelho é a versão nacional (com garantia no Brasil) e quanto de armazenamento sobra livre.',
      'Desconfie de "-60%" em produto de marca conhecida sem histórico: espere alguns dias e veja se o preço se mantém.'],
    dado:'Nos eletrônicos acompanhados por pelo menos 14 dias, o preço "de" anunciado ficou mais de 30% acima da média que observamos em 97% dos casos (dados até 17/12/2026).'},
  casa:{
    texto:['Utilidades para casa são compras de reposição: organizadores, cama, mesa e banho, limpeza e iluminação. Aqui a diferença entre uma boa compra e uma comum está mais na quantidade e no material do que no desconto.',
      'Os produtos desta página têm o preço conferido na loja e, quando já temos dias suficientes de registro, a média e o menor preço observados para comparar.'],
    dicas:['Compare o preço por unidade em kits: um kit com 6 peças pode sair mais caro por peça que o de 4.',
      'Em tecidos, veja a composição (algodão, poliéster) e a gramatura; em organizadores, as medidas internas.',
      'Leia as avaliações com foto: elas mostram tamanho e acabamento melhor que a foto do anúncio.'],
    dado:'Nos itens de casa com 14 dias ou mais de histórico, 43% estavam no menor preço já observado quando fizemos este levantamento (17/12/2026).'},
  cozinha:{
    texto:['Air fryer, panela, liquidificador, garrafa térmica e utensílios: na cozinha vale pensar em quanto o produto vai durar e em quanto ele gasta, e não só no preço de hoje.',
      'Cada oferta desta página traz o preço conferido na loja e, quando possível, o histórico de preço que registramos, para você saber se o valor está abaixo, dentro ou acima do normal.'],
    dicas:['Em eletroportáteis, confira a voltagem (127 V ou 220 V) antes de fechar o pedido.',
      'Em panelas e frigideiras, veja se servem para fogão de indução, se for o seu caso.',
      'Capacidade importa: uma air fryer de 3 L atende 1 a 2 pessoas; para a família, procure 4 L ou mais.'],
    dado:'Na cozinha, o desconto anunciado pelas lojas ficou em 45% em média, mas o preço de hoje estava, em média, perto da própria média dos últimos dias (dados até 17/12/2026).'},
  beleza:{
    texto:['Em beleza e saúde entram secador, chapinha, perfumes, cuidados com a pele e higiene. São produtos em que a procedência pesa tanto quanto o preço.',
      'Mostramos o preço conferido e a loja de cada item. Prefira lojas oficiais e vendedores bem avaliados, principalmente em perfumes e cosméticos.'],
    dicas:['Em perfumes e dermocosméticos, compre de loja oficial ou do próprio marketplace para reduzir o risco de falsificação.',
      'Em aparelhos de cabelo, veja a temperatura máxima e se há controle de temperatura: isso pesa mais que a potência.',
      'Confira a validade em produtos de uso contínuo comprados em kit.'],
    dado:'Entre os itens de beleza acompanhados por 14 dias ou mais, 25% estavam no menor preço já registrado em 17/12/2026.'},
  esportes:{
    texto:['Roupas de treino, tênis, garrafas, acessórios de academia e bicicletas. Em esportes, tamanho e uso pesam mais que a marca: um tênis barato que não serve não é uma boa compra.',
      'Os preços desta página são conferidos na loja e, com histórico suficiente, comparados com a média e o menor valor que observamos.'],
    dicas:['Consulte a tabela de medidas da própria loja: numeração varia entre marcas.',
      'Em tênis de corrida, veja o tipo de pisada e o amortecimento indicado pelo fabricante.',
      'Em equipamentos (bicicleta ergométrica, halteres), confira a carga máxima suportada.'],
    dado:'Em esportes, o preço de hoje estava em média 8% acima da média observada nos dias anteriores, apesar dos descontos anunciados (dados até 17/12/2026).'},
  moda:{
    texto:['Moda é a categoria em que o desconto anunciado mais se repete: muitas peças ficam com "-40%" ou "-50%" o ano inteiro.',
      'Por isso, nesta página, o que vale é o preço final e o histórico. Quando temos registro de vários dias, mostramos se o preço atual está abaixo, na média ou acima do normal.'],
    dicas:['Leia a composição do tecido e a tabela de medidas antes de escolher o tamanho.',
      'Veja a política de troca: em marketplaces, a troca por tamanho nem sempre é grátis.',
      'Fotos de clientes nas avaliações mostram caimento e cor reais.'],
    dado:'Em moda, todas as peças com 14 dias ou mais de histórico tinham o preço "de" mais de 30% acima da média que observamos (17/12/2026).'},
  infantil:{
    texto:['Brinquedos, itens de bebê e acessórios infantis. Aqui segurança e idade indicada vêm antes do preço.',
      'Mostramos o preço conferido na loja e, quando há histórico, se o valor está bom em relação ao que registramos nos últimos dias.'],
    dicas:['Brinquedos vendidos no Brasil devem ter o selo do Inmetro; confira nas fotos ou na descrição.',
      'Respeite a faixa etária indicada, principalmente em itens com peças pequenas.',
      'Datas como Dia das Crianças e Natal costumam mexer nos preços: o histórico ajuda a ver se a oferta é real.'],
    dado:'Em infantil, 23% dos produtos acompanhados estavam no menor preço já registrado em 17/12/2026.'},
  outros:{
    texto:['Produtos que não se encaixam nas demais categorias: papelaria, presentes, decoração, itens sazonais e achados variados.',
      'Os preços são conferidos na loja de origem. Quando já temos dias suficientes de registro, mostramos o histórico para comparar.'],
    dicas:['Leia a descrição completa: em itens variados, o título do anúncio nem sempre diz o tamanho ou a quantidade.',
      'Confira o prazo de entrega se o produto for presente com data marcada.',
      'Compare com a mesma busca em outra loja antes de fechar.'],
    dado:'Nesta categoria, o preço de hoje estava em média 5,5% acima da média observada nos dias anteriores (dados até 17/12/2026).'},
  ferramentas:{
    texto:['Furadeira, parafusadeira, jogos de chaves, lavadora de alta pressão e acessórios. Em ferramentas, a especificação certa evita comprar duas vezes.',
      'Cada item mostra o preço conferido e, quando possível, o histórico que registramos.'],
    dicas:['Compare potência, torque e se a bateria e o carregador vêm inclusos: muitas ferramentas a bateria são vendidas sem eles.',
      'Veja a voltagem e o tipo de encaixe dos acessórios.',
      'Lavadoras de alta pressão: compare a pressão (libras ou bar) e a vazão.'],
    dado:'Em ferramentas, 40% dos produtos acompanhados estavam no menor preço já observado em 17/12/2026.'},
  pet:{
    texto:['Ração, areia, caminhas, brinquedos e acessórios para cães e gatos. Em itens de consumo como ração, o que importa é o preço por quilo.',
      'Mostramos o preço conferido na loja e o histórico quando já temos registro suficiente.'],
    dicas:['Compare o preço por kg entre pacotes de tamanhos diferentes.',
      'Troca de ração deve ser gradual; não mude só porque outra marca está em promoção.',
      'Em caminhas e roupas, meça o animal antes de escolher o tamanho.'],
    dado:'Em pet, só 11% dos produtos acompanhados estavam no menor preço já registrado em 17/12/2026: vale acompanhar antes de comprar.'},
  mercado:{
    texto:['Itens de mercado e consumo recorrente: bebidas, limpeza, higiene e alimentos. Aqui o desconto de verdade aparece no preço por unidade e na compra em quantidade.',
      'Os preços desta página são conferidos na loja de origem e, com histórico, comparados com o que registramos.'],
    dicas:['Calcule o preço por unidade, litro ou quilo para comparar embalagens diferentes.',
      'Veja a validade antes de comprar em grande quantidade.',
      'Programas de compra recorrente das lojas podem dar desconto extra; confira as condições.'],
    dado:'Em mercado, 27% dos itens acompanhados estavam no menor preço observado em 17/12/2026.'},
  automotivo:{
    texto:['Acessórios para carro e moto, som automotivo, ferramentas de manutenção e itens de limpeza. Compatibilidade com o veículo é o primeiro filtro.',
      'Cada oferta traz o preço conferido e, quando possível, o histórico que registramos.'],
    dicas:['Confira se a peça ou acessório é compatível com o modelo e o ano do veículo.',
      'Em som automotivo, veja o tamanho (1 DIN ou 2 DIN) e as conexões.',
      'Produtos de segurança, como pneus e lâmpadas, devem ter certificação.'],
    dado:'Em automotivo, o desconto anunciado ficou em 50% em média, mas o preço de hoje estava perto da média que observamos (dados até 17/12/2026).'},
  livros:{
    texto:['Livros físicos e boxes. Em livros, o preço muda bastante ao longo do mês, e o "preço de capa" raramente é o que se paga.',
      'Mostramos o preço conferido na loja e o histórico quando temos registro suficiente.'],
    dicas:['Confira a edição, a editora e o tipo de capa: edições diferentes do mesmo título têm preços bem diferentes.',
      'Boxes costumam sair mais baratos por volume; compare com a compra avulsa.',
      'Livros de bolso são uma boa alternativa para clássicos.'],
    dado:'Em livros, metade dos títulos acompanhados estava no menor preço já registrado em 17/12/2026.'},
};

export function categoryIntro(slug){
  const intro=INTROS[String(slug||'')];
  if(!intro) return '';
  return `<section class="collection-intro" aria-label="Como comprar nesta categoria">${intro.texto.map(p=>`<p>${html(p)}</p>`).join('')}`
    +`<h2>O que observar antes de comprar</h2><ul>${intro.dicas.map(d=>`<li>${html(d)}</li>`).join('')}</ul>`
    +`<p class="collection-intro-data">${html(intro.dado)} <a href="/blog/como-saber-se-promocao-e-real">Como saber se a promoção é real</a>.</p></section>`;
}

export const CATEGORY_INTRO_SLUGS=Object.keys(INTROS);
