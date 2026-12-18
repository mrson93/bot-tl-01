import assert from 'node:assert/strict';
import test from 'node:test';
import {head,responseHead,responseHtml} from '../functions/_site.js';
import {indexableCollection,indexableOffer,indexableStore,MIN_COLLECTION_OFFERS,MIN_PRICE_HISTORY_DAYS,MIN_STORE_OFFERS,OFFERS_IN_INDEX} from '../functions/_indexing.js';
import {onRequestGet as sitemap} from '../functions/sitemap.xml.js';
import {onRequestGet as offerPage,onRequestHead as offerHead} from '../functions/oferta/[id].js';
import {collectionPage} from '../functions/_collection.js';

test('ofertas ficam fora da busca; com a chave ligada exigem histórico e disponibilidade',()=>{
  assert.equal(OFFERS_IN_INDEX,false);
  assert.equal(indexableOffer({availability:'active'},30),false);
  assert.equal(MIN_PRICE_HISTORY_DAYS,7);
  assert.equal(indexableOffer({availability:'active'},6,true),false);
  assert.equal(indexableOffer({availability:'active'},7,true),true);
  assert.equal(indexableOffer({availability:'unverified'},10,true),false);
  assert.equal(indexableOffer({availability:'unavailable'},10,true),false);
});

test('só lojas grandes entram na busca',()=>{
  assert.equal(MIN_STORE_OFFERS,20);
  assert.equal(indexableStore(19),false);
  assert.equal(indexableStore(20),true);
});

test('coleções com menos de três produtos ficam navegáveis mas não indexáveis',async()=>{
  assert.equal(indexableCollection(2),false);
  assert.equal(indexableCollection(3),true);
  const DB={prepare(sql){return {bind(){return this;},async all(){
    if(sql.includes('SELECT DISTINCT shop value'))return {results:[{value:'Loja A'}]};
    return {results:[{id:'a',title:'Produto A',price:10,image_url:'https://example.com/a.jpg',source:'Amazon',category:'outros',shop:'Loja A'}]};
  }};}};
  const page=await collectionPage({DB},'shop','loja-a');
  assert.equal(page.headers.get('X-Robots-Tag'),'noindex, follow');
  assert.match(await page.text(),/Produto A/);
});

test('metatag e cabeçalho HTTP concordam quando uma oferta não deve ser indexada',()=>{
  assert.match(head({title:'Oferta',description:'Descrição',canonical:'https://canaltabarato.com.br/oferta/a',indexable:false}),/name="robots" content="noindex,follow"/);
  assert.equal(responseHtml('oferta',200,undefined,false).headers.get('X-Robots-Tag'),'noindex, follow');
  assert.equal(responseHtml('guia').headers.get('X-Robots-Tag'),'index, follow, max-image-preview:large');
  assert.equal(responseHtml('não encontrado',404).headers.get('X-Robots-Tag'),'noindex, nofollow');
  const headOnly=responseHead(responseHtml('oferta',200,undefined,false));
  assert.equal(headOnly.body,null);
  assert.equal(headOnly.headers.get('X-Robots-Tag'),'noindex, follow');
});

test('oferta continua comprável, mas fica fora da busca mesmo com histórico',async()=>{
  const offer={id:'amazon_ABC123',title:'Produto de teste',price:100,discount:10,image_url:'https://example.com/p.jpg',
    source:'Amazon',category:'eletronicos',shop:'Loja',published_at:1_780_000_000,last_checked_at:1_780_000_000,availability:'active'};
  async function render(days){
    const agora=Math.floor(Date.now()/1000);  // a página separa os últimos 30 dias no código
    const prices=Array.from({length:days},(_,index)=>({price:100-index,observed_at:agora-(days-index)*86400}));
    const DB={prepare(){return {bind(){return this;},async first(){return offer;}};},async batch(){return [{results:prices},{results:[]}];}};
    const context={params:{id:offer.id},env:{DB}};
    return {page:await offerPage(context),head:await offerHead(context)};
  }
  const {page:fresh,head:freshHead}=await render(1),{page:mature,head:matureHead}=await render(7);
  assert.equal(fresh.headers.get('X-Robots-Tag'),'noindex, follow');
  assert.equal(freshHead.headers.get('X-Robots-Tag'),'noindex, follow');
  assert.match(await fresh.text(),/href="\/go\/amazon_ABC123"/);
  assert.equal(mature.headers.get('X-Robots-Tag'),'noindex, follow');
  assert.equal(matureHead.headers.get('X-Robots-Tag'),'noindex, follow');
  const texto=await mature.text();
  assert.match(texto,/name="robots" content="noindex,follow/);
  assert.match(texto,/href="\/go\/amazon_ABC123"/);
});

test('sitemap sem ofertas e com lojas só a partir de 20 produtos',async()=>{
  let offerQuery,collectionQueries=[];
  const env={DB:{prepare(sql){if(sql.includes('FROM offers o'))offerQuery=sql;
    if(sql.includes('GROUP BY category')||sql.includes('GROUP BY shop'))collectionQueries.push(sql);
    return {
    bind(...values){if(sql.includes('FROM offers o'))assert.equal(values[0],MIN_PRICE_HISTORY_DAYS);
      else assert.equal(values[0],sql.includes('GROUP BY shop')?MIN_STORE_OFFERS:MIN_COLLECTION_OFFERS);return this;},
    async all(){return {results:sql.includes('FROM offers o')?[{id:'amazon_X',title:'Produto X',updated_at:1_780_000_000}]:[]};},
  };},async batch(){throw new Error('sem tabela');}}};
  const result=await sitemap({env});
  assert.equal(result.status,200);
  assert.match(offerQuery,/o\.availability='active'/);
  assert.match(offerQuery,/LEFT JOIN offer_stats s/);
  assert.match(offerQuery,/COALESCE\(s\.dias,0\)>=\?/);
  assert.equal(collectionQueries.length,2);
  for(const query of collectionQueries)assert.match(query,/HAVING COUNT\(\*\)>=\?/);
  const corpo=await result.text();
  assert.doesNotMatch(corpo,/\/oferta\//);
  assert.match(corpo,/\/sobre</);
});

test('IndexNow não recebe páginas de oferta',async()=>{
  const {notifyIndexNow}=await import('../functions/_indexnow.js');
  const enviados=[];const original=globalThis.fetch;
  globalThis.fetch=async(url,init)=>{enviados.push(JSON.parse(init.body).urlList);return {ok:true,status:200};};
  try{
    await notifyIndexNow(['/oferta/produto--amazon_X']);
    await notifyIndexNow(['/oferta/produto--amazon_X','/categorias/casa']);
  }finally{globalThis.fetch=original;}
  assert.deepEqual(enviados,[['https://canaltabarato.com.br/categorias/casa']]);
});
