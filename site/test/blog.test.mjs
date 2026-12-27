import assert from 'node:assert/strict';
import test from 'node:test';
import {articleSidebarAd,articleSummary,articleTableOfContents,comparisonTable,editorialComparisonTable,editorialProductCard,extractProductSpecs,renderArticleBody} from '../functions/_blog.js';
import {onRequestGet as blogIndex} from '../functions/blog.js';
import {onRequestGet as adminPage} from '../functions/admin/blog.js';
import {onRequestGet as adminPosts} from '../functions/api/admin/posts.js';
import {onRequestGet as adminMetrics} from '../functions/api/admin/metrics.js';
import {adminIdentity} from '../functions/_admin.js';
import {CELLULAR_GUIDES_COVER,EDITORIAL_ARTICLES,EDITORIAL_MODELS,editorialBody} from '../functions/_editorial_seed.js';
import {coverForPost} from '../functions/_blog_covers.js';

const base64Url=value=>Buffer.from(value).toString('base64url');

test('coleção editorial tem dez matérias originais e completas sobre celulares',()=>{
  assert.equal(EDITORIAL_ARTICLES.length,10);
  assert.equal(new Set(EDITORIAL_ARTICLES.map(article=>article.slug)).size,10);
  for(const article of EDITORIAL_ARTICLES){
    assert.equal(article.body_markdown.trim().split(/\s+/).length>=500,true,article.slug);
    assert.match(article.body_markdown,/## Fontes/);
    assert.doesNotMatch(article.body_markdown,/\{\{offer:|\{\{product:/);
    assert.equal(article.meta_title.length<=60,true,article.slug);
    assert.equal(article.meta_description.length<=155,true,article.slug);
    assert.equal(article.cover_image_url,CELLULAR_GUIDES_COVER,article.slug);
    assert.match(article.cover_image_url,/^https:\/\/canaltabarato\.com\.br\/images\/blog\/[^?]+\.jpg$/);
    assert.match(editorialBody(article),/## Leia também/);
  }
});

test('todas as matérias de celulares recebem uma seleção de modelos descritos',()=>{
  const articleIds=new Set(EDITORIAL_ARTICLES.map(article=>article.id));
  assert.equal(new Set(EDITORIAL_MODELS.map(model=>model.post_id)).size,EDITORIAL_ARTICLES.length);
  for(const articleId of articleIds){
    const models=EDITORIAL_MODELS.filter(model=>model.post_id===articleId);
    assert.equal(models.length>=3,true,articleId);
    for(const model of models){assert.ok(model.name);assert.ok(model.summary);assert.match(model.image_url,/^https:\/\/(?:canaltabarato\.com\.br\/images\/blog\/produtos\/|images\.samsung\.com\/is\/image\/samsung\/)/);assert.equal(Object.keys(model.specs).length>=3,true);}
  }
});

test('resumo da matéria aparece antes do conteúdo com texto seguro',()=>{
  const summary=articleSummary({excerpt:'Compare bateria, câmera e <desempenho>.'});
  assert.match(summary,/EM POUCAS PALAVRAS/);assert.match(summary,/Resumo da matéria/);
  assert.match(summary,/&lt;desempenho&gt;/);assert.doesNotMatch(summary,/<desempenho>/);
});

test('matéria de celular sem capa usa a imagem editorial sem substituir capa própria',()=>{
  assert.equal(coverForPost({category:'Guia de compra · Celulares'}),CELLULAR_GUIDES_COVER);
  assert.equal(coverForPost({category:'Celulares',cover_image_url:'https://img.example/capa.jpg'}),'https://img.example/capa.jpg');
  assert.equal(coverForPost({category:'Casa'}),'');
});

test('conteúdo editorial formata texto, links seguros e bloqueia HTML arbitrário',()=>{
  const rendered=renderArticleBody('## Comparativo\n\nProduto **bom** com [fonte](https://example.com/ficha).\n\n- Seguro\n- Barato\n\n<script>alert(1)</script>');
  assert.match(rendered,/<h2 id="comparativo">Comparativo<\/h2>/);
  assert.match(rendered,/<strong>bom<\/strong>/);
  assert.match(rendered,/<a href="https:\/\/example\.com\/ficha" rel="noopener noreferrer">fonte<\/a>/);
  assert.match(rendered,/<ul><li>Seguro<\/li><li>Barato<\/li><\/ul>/);
  assert.doesNotMatch(rendered,/<script>/);
  assert.match(rendered,/&lt;script&gt;/);
});

test('conteúdo editorial insere apenas blocos cadastrados',()=>{
  const rendered=renderArticleBody('Texto.\n\n{{offer:abc}}\n\n{{offer:desconhecida}}',{
    '{{offer:abc}}':'<aside>Oferta segura</aside>',
  });
  assert.match(rendered,/<aside>Oferta segura<\/aside>/);
  assert.match(rendered,/\{\{offer:desconhecida\}\}/);
});

test('sumário aponta para títulos e subtítulos com IDs estáveis',()=>{
  const markdown='## Como escolher\n\n### Tela\n\n## Comparativo';
  const toc=articleTableOfContents(markdown),body=renderArticleBody(markdown);
  assert.match(toc,/href="#como-escolher"/);assert.match(toc,/href="#tela"/);
  assert.match(body,/id="como-escolher"/);assert.match(body,/id="tela"/);
});

test('tabela prioriza especificações e mantém preço apenas como referência',()=>{
  const specs=extractProductSpecs('Power Bank 20000mAh 33W USB-C Bluetooth 5.3');
  assert.deepEqual(specs,{battery:'20000 mAh',power:'33 W',features:'Bluetooth 5.3, USB-C'});
  const table=comparisonTable([
    {id:'a',title:'Power Bank 20000mAh 33W USB-C',price:120,discount:40,rating:4.8,sales:1500,shop:'Loja A',source:'Shopee'},
    {id:'b',title:'Power Bank 5000 mAh sem fio',price:70,discount:0,rating:null,sales:null,shop:'Loja B',source:'Mercado Livre'},
  ]);
  assert.match(table,/Capacidade/);assert.match(table,/Potência/);assert.match(table,/Recursos/);
  assert.match(table,/20000 mAh/);assert.match(table,/33 W/);assert.match(table,/Sem fio/);
  assert.match(table,/R\$\s*70,00/);assert.match(table,/Preço de referência/);assert.match(table,/Pode mudar/);
  assert.match(table,/data-label="Capacidade"/);assert.match(table,/Ver produto/);
  assert.doesNotMatch(table,/Menor preço|Nota e vendas|<th>Desconto<\/th>/);
  assert.match(table,/Não informado/);assert.match(table,/Confirme a ficha completa/);
});

test('extrai especificações técnicas relevantes de calçados',()=>{
  assert.deepEqual(extractProductSpecs('Tênis corrida maratona malha respirável placa de carbono'),{
    purpose:'Corrida, Maratona',upper:'Malha/mesh, Respirável',sole:'Placa de carbono anunciada',
  });
});

test('produto editorial aceita vários links afiliados fora do catálogo de ofertas',()=>{
  const lido=Math.floor(Date.now()/1000)-5*86400,dia=new Date(lido*1000).toLocaleDateString('pt-BR',{timeZone:'America/Sao_Paulo'});
  const product={id:'celular-a',name:'Celular A',brand:'Marca',summary:'Bom para fotos.',image_url:'https://img.example/a.jpg',price_label:'Até R$ 2.000',price_checked_at:lido,specs:{Tela:'6,5 polegadas',Memória:'256 GB'},links:[{store:'amazon',label:'Amazon',affiliate_url:'https://amazon.com.br/dp/abc?tag=canaltabarato-20'},{store:'mercado-livre',label:'Mercado Livre',affiliate_url:'https://mercadolivre.com.br/item?matt_tool=abc'}]};
  const card=editorialProductCard(product),table=editorialComparisonTable([product]);
  assert.match(card,/Bom para fotos/);assert.match(card,/amazon\.com\.br\/dp\/abc\?tag=canaltabarato-20/);
  assert.match(card,/Conferir na Amazon/);assert.match(card,/Conferir no Mercado Livre/);assert.match(table,/Onde comprar/);
  assert.match(card,/Preço estimado/);assert.ok(card.includes(`Consultado em ${dia}`));assert.match(card,/Pode mudar/);
  assert.match(table,/Tela/);assert.match(table,/6,5 polegadas/);assert.match(table,/Até R\$ 2\.000/);
  assert.ok(table.includes(`Consulta: ${dia}`));assert.match(table,/Conferir na Amazon/);
  assert.doesNotMatch(`${card}${table}`,/\/go\//);
  // Preço consultado há mais de 30 dias não aparece mais; o link continua.
  const velho={...product,price_checked_at:lido-40*86400},antigo=editorialProductCard(velho)+editorialComparisonTable([velho]);
  assert.doesNotMatch(antigo,/R\$|Consulta/);assert.match(antigo,/Conferir na Amazon/);
});

test('modelo editorial pode ser exibido antes de receber link afiliado',()=>{
  const card=editorialProductCard({id:'galaxy-a56-5g',name:'Modelo sem link',summary:'Descrição pronta.',specs:{Tela:'OLED'}});
  assert.match(card,/Descrição pronta/);assert.match(card,/OLED/);assert.doesNotMatch(card,/cadastre no painel|Links em atualização|Consulte o preço atual|<a /i);
  assert.match(card,/images\/blog\/produtos\/galaxy-a56-5g\.png/);
});

test('tabela não expõe recados administrativos em linhas sem afiliado',()=>{
  const table=editorialComparisonTable([
    {id:'a',name:'Com link',specs:{Tela:'OLED'},links:[{store:'amazon',affiliate_url:'https://amazon.com.br/a'}]},
    {id:'b',name:'Sem link',specs:{Tela:'LCD'},links:[]},
  ]);
  assert.match(table,/Sem link de compra disponível/);
  assert.doesNotMatch(table,/cadastrado|cadastre no painel/i);
});

test('matéria reserva um único anúncio lateral responsivo e discreto',()=>{
  const ad=articleSidebarAd();
  assert.match(ad,/article-ad-sidebar/);assert.match(ad,/Publicidade/);
  assert.match(ad,/data-ad-slot="3688125182"/);assert.match(ad,/data-ad-format="auto"/);
  assert.doesNotMatch(ad,/<script|style=/);
});

test('blog abre com estado vazio antes da primeira matéria',async()=>{
  const env={DB:{prepare(){throw new Error('table missing');}}};
  const response=await blogIndex({env});
  assert.equal(response.status,200);
  const body=await response.text();
  assert.match(body,/primeiras matérias estão sendo preparadas/);
  assert.match(body,/href="\/precos" aria-current="page">Preços/);  // Guias fica em Preços
});

test('painel e API administrativa falham fechados sem Cloudflare Access',async()=>{
  const request=new Request('https://canaltabarato.com.br/admin');
  const page=await adminPage({request,env:{}});
  assert.equal(page.status,401);
  assert.match(page.headers.get('X-Robots-Tag'),/noindex/);
  const api=await adminPosts({request,env:{}});
  assert.equal(api.status,401);
  assert.equal((await adminMetrics({request,env:{}})).status,401);
});

test('painel valida assinatura, audiência e e-mail do Cloudflare Access',async()=>{
  const {privateKey,publicKey}=await crypto.subtle.generateKey({
    name:'RSASSA-PKCS1-v1_5',modulusLength:2048,publicExponent:new Uint8Array([1,0,1]),hash:'SHA-256',
  },true,['sign','verify']);
  const jwk=await crypto.subtle.exportKey('jwk',publicKey);jwk.kid='teste';
  const now=Math.floor(Date.now()/1000),header=base64Url(JSON.stringify({alg:'RS256',kid:'teste'}));
  const payload=base64Url(JSON.stringify({iss:'https://equipe.cloudflareaccess.com',aud:['aud-blog'],email:'editor@example.com',nbf:now-10,exp:now+300}));
  const signature=await crypto.subtle.sign('RSASSA-PKCS1-v1_5',privateKey,new TextEncoder().encode(`${header}.${payload}`));
  const token=`${header}.${payload}.${Buffer.from(signature).toString('base64url')}`;
  const previousFetch=globalThis.fetch;globalThis.fetch=async()=>Response.json({keys:[jwk]});
  try {
    const request=new Request('https://canaltabarato.com.br/admin',{headers:{'Cf-Access-Jwt-Assertion':token}});
    const identity=await adminIdentity(request,{CF_ACCESS_TEAM_DOMAIN:'equipe.cloudflareaccess.com',CF_ACCESS_AUD:'aud-blog',ADMIN_EMAILS:'editor@example.com'});
    assert.equal(identity.email,'editor@example.com');
    const page=await adminPage({request,env:{CF_ACCESS_TEAM_DOMAIN:'equipe.cloudflareaccess.com',CF_ACCESS_AUD:'aud-blog',ADMIN_EMAILS:'editor@example.com'}});
    assert.equal(page.status,200);
    const pageBody=await page.text();
    assert.match(pageBody,/id="editorial-audit"/);
    assert.match(pageBody,/\/admin-blog\.js\?v=20260930-3/);
    assert.match(pageBody,/\/admin-metrics\.js\?v=20261227-1/);
    const DB={prepare(sql){return {async all(){return {results:sql.includes('FROM page_views_daily')?[{slug:'melhor-celular-ate-2000-reais',quantity:12}]
      :sql.includes('FROM editorial_metrics_daily')?[{slug:'melhor-celular-ate-2000-reais',event_type:'click',quantity:2}]
      :sql.includes('FROM catalog_search_daily')?[{source:'google',device:'mobile',outcome:'empty',quantity:3}]
      :[{id:'post-1',slug:'melhor-celular-ate-2000-reais',title:'Melhor celular até R$ 2.000',model_count:5,missing_links:2}]};}};}};
    const metrics=await adminMetrics({request,env:{DB,CF_ACCESS_TEAM_DOMAIN:'equipe.cloudflareaccess.com',CF_ACCESS_AUD:'aud-blog',ADMIN_EMAILS:'editor@example.com'}});
    assert.equal(metrics.status,200);
    const summary=await metrics.json();
    assert.equal(summary.by_post['melhor-celular-ate-2000-reais'].missing_links,2);
    assert.equal(summary.by_post['melhor-celular-ate-2000-reais'].visits,12);
    assert.equal(summary.catalog_search.by_device.mobile.empty,3);
    assert.equal(await adminIdentity(request,{CF_ACCESS_TEAM_DOMAIN:'equipe.cloudflareaccess.com',CF_ACCESS_AUD:'outra',ADMIN_EMAILS:'editor@example.com'}),null);
  } finally {globalThis.fetch=previousFetch;}
});
