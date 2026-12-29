import assert from 'node:assert/strict';
import test from 'node:test';
import {DatabaseSync} from 'node:sqlite';
import {offerCard,precoAntigo} from '../functions/_site.js';
import {onRequestGet as listar} from '../functions/api/offers.js';
import {onRequestGet as pagina} from '../functions/oferta/[id].js';
import {onRequestGet as sitemap} from '../functions/sitemap.xml.js';
import {collectionPage} from '../functions/_collection.js';
import {discoveryRows} from '../functions/_discovery.js';
import {amazonNoCatalogo} from '../functions/_product_search.js';
import {gravarLeituras} from '../functions/api/fila-precos.js';

const AGORA=Math.floor(Date.now()/1000),DIA=86400;
function site(){
  const b=new DatabaseSync(':memory:');
  b.exec(`CREATE TABLE offers(id TEXT PRIMARY KEY,title TEXT,price REAL,original_price REAL,discount REAL,rating REAL,sales INTEGER,shop TEXT,image_url TEXT,destination TEXT,source TEXT,category TEXT,
      published_at INTEGER,cataloged_at INTEGER,last_checked_at INTEGER,last_seen_at INTEGER,availability TEXT DEFAULT 'active',refresh_failures INTEGER DEFAULT 0,price_changed_at INTEGER,
      coupon_code TEXT,coupon_condition TEXT,coupon_expires_at INTEGER,payment_label TEXT,campaign TEXT,campaign_at INTEGER);
    CREATE TABLE clicks(offer_id TEXT,clicked_at INTEGER);
    CREATE TABLE offer_prices(offer_id TEXT,observed_on TEXT,price REAL,observed_at INTEGER,PRIMARY KEY(offer_id,observed_on));
    CREATE TABLE offer_stats(offer_id TEXT PRIMARY KEY,dias INTEGER,minimo REAL,media REAL,normal REAL,dias_normal INTEGER);`);
  const preparar=sql=>{let args=[];const st=()=>b.prepare(sql);return {bind(...a){args=a;return this;},
    async all(){return {results:st().all(...args)};},async first(){return st().get(...args)??null;},async run(){return st().run(...args);}};};
  const DB={prepare:preparar,async batch(l){const r=[];for(const s of l) r.push(await s.all());return r;}};
  const oferta=(id,{dias=1,shop='Loja A',categoria='casa',fonte='Amazon',vista=true,title=`Panela ${id}`}={})=>b.prepare(`INSERT INTO offers(id,title,price,original_price,discount,sales,shop,image_url,destination,source,category,
    published_at,cataloged_at,last_checked_at,last_seen_at) VALUES(?,?,100,200,50,10,?,'https://x/i.jpg','https://www.amazon.com.br/dp/X',?,?,?,?,?,?)`)
    .run(id,title,shop,fonte,categoria,AGORA-dias*DIA,AGORA-dias*DIA,AGORA-60,vista?AGORA-dias*DIA:null);
  const get=(busca='')=>listar({env:{DB},request:new Request(`https://x/api/offers?${busca}`)}).then(r=>r.json());
  return {b,env:{DB},oferta,get};
}
const NOVA='amazon_B000000001',VELHA='amazon_B000000002',LIMITE='amazon_B000000003';

test('preço antigo: mais de 30 dias sem leitura; sem data não é antigo',()=>{
  assert.equal(precoAntigo({last_seen_at:AGORA-31*DIA}),true);
  assert.equal(precoAntigo({last_seen_at:AGORA-29*DIA,published_at:1}),false);
  assert.equal(precoAntigo({published_at:AGORA-31*DIA}),true);
  assert.equal(precoAntigo({}),false);
});

test('listas do site, da busca do bot e do sitemap deixam de fora o preço antigo; favoritas continuam',async()=>{
  const s=site();
  s.oferta(NOVA);s.oferta(LIMITE,{dias:29});s.oferta(VELHA,{dias:31,vista:false,shop:'Loja B',title:'Panela antiga'});
  for(let i=0;i<3;i++) s.oferta(`amazon_C00000000${i}`,{dias:40,categoria:'pet'});
  s.b.prepare('INSERT INTO clicks VALUES(?,?)').run(VELHA,AGORA-DIA);s.b.prepare('INSERT INTO clicks VALUES(?,?)').run(NOVA,AGORA-DIA);
  const r=await s.get();
  assert.deepEqual(r.offers.map(o=>o.id).sort(),[NOVA,LIMITE]);
  assert.equal(r.total,2);
  assert.deepEqual([r.facets.shops,r.facets.categories],[['Loja A'],['casa']]);
  const favoritas=(await s.get(`ids=${VELHA},${NOVA}`)).offers;
  assert.equal(favoritas.length,2);
  const velha=favoritas.find(o=>o.id===VELHA);
  assert.deepEqual([velha.price,velha.discount,velha.original_price],[100,0,null]);
  assert.deepEqual((await discoveryRows(s.env,'popular',10,AGORA)).map(o=>o.id),[NOVA]);
  assert.equal(await amazonNoCatalogo(s.env,'panela antiga'),null);
  assert.ok(await amazonNoCatalogo(s.env,'panela'));
  const mapa=await (await sitemap({env:s.env})).text();
  assert.ok(!mapa.includes('/categorias/pet'));
  const categoria=await (await collectionPage(s.env,'category','casa')).text();
  assert.ok(categoria.includes(NOVA)&&!categoria.includes(VELHA));
  const loja=await collectionPage(s.env,'shop','loja-b');
  assert.equal(loja.status,200);                       // link antigo da loja não quebra
  assert.match(await loja.text(),/Nenhum produto com preço recente/);
});

test('página da oferta antiga continua aberta, com aviso e sem desconto, e volta ao normal quando é lida',async()=>{
  const s=site();s.oferta(VELHA,{dias:45});s.oferta(NOVA);
  const abrir=async()=>{const r=await pagina({params:{id:VELHA},env:s.env});assert.equal(r.status,200);return r.text();};
  const antes=await abrir();
  assert.match(antes,/Preço antigo: a última leitura foi em \d\d\/\d\d\/\d{2,4}\./);
  assert.ok(antes.includes(`/go/${VELHA}`));           // o botão com o código de afiliado continua
  assert.ok(!/−50%/.test(antes.split('</article>')[0]));
  assert.ok(!antes.includes('R$ 200'));
  assert.ok(!/<title>[^<]*R\$/.test(antes));
  assert.deepEqual(await gravarLeituras(s.env,[{id:VELHA,preco:90,disponivel:true}],AGORA),[VELHA]);
  const depois=await abrir();
  assert.ok(!depois.includes('Preço antigo'));
  assert.match(depois,/−55%/);
  assert.equal((await s.get()).total,2);
});

test('cartão de oferta antiga não mostra desconto',()=>{
  const o={id:VELHA,title:'P',price:100,original_price:200,discount:50,source:'Amazon',image_url:'https://x/i.jpg',published_at:AGORA-45*DIA};
  assert.ok(!/class="(discount|was)"/.test(offerCard(o)));
  assert.match(offerCard({...o,last_seen_at:AGORA}),/class="discount"/);
});
