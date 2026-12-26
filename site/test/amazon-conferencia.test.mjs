import assert from 'node:assert/strict';
import test from 'node:test';
import {DatabaseSync} from 'node:sqlite';
import {conferirAmazon,onRequestPost} from '../functions/api/amazon-deals.js';
import {discoveryRows} from '../functions/_discovery.js';

const AGORA=Math.floor(Date.now()/1000),DIA=86400;
const COLUNAS=`id TEXT PRIMARY KEY,title TEXT,price REAL,original_price REAL,discount REAL,rating REAL,sales INTEGER,shop TEXT,image_url TEXT,
  source TEXT,category TEXT,published_at INTEGER,cataloged_at INTEGER,last_checked_at INTEGER,last_seen_at INTEGER,availability TEXT DEFAULT 'active',
  refresh_failures INTEGER DEFAULT 0,price_changed_at INTEGER,coupon_code TEXT,coupon_condition TEXT,coupon_expires_at INTEGER,payment_label TEXT`;
function banco(){
  const b=new DatabaseSync(':memory:');
  b.exec(`CREATE TABLE offers(${COLUNAS});CREATE TABLE clicks(offer_id TEXT,clicked_at INTEGER);
    CREATE TABLE offer_prices(offer_id TEXT,observed_on TEXT,price REAL,observed_at INTEGER,PRIMARY KEY(offer_id,observed_on));`);
  let gravadas=0;
  const DB={prepare(sql){let args=[];return {bind(...a){args=a;return this;},
    async all(){return {results:b.prepare(sql).all(...args)};},async first(){return b.prepare(sql).get(...args)??null;},
    async run(){const r=b.prepare(sql).run(...args);gravadas+=Number(r.changes);return {meta:{changes:Number(r.changes)}};}};},
    async batch(l){for(const s of l) await s.run();return [];}};
  const oferta=(id,preco,de,diasSemLer)=>{const t=AGORA-Math.round(diasSemLer*DIA);
    b.prepare('INSERT INTO offers(id,title,price,original_price,discount,source,category,published_at,last_checked_at,last_seen_at,price_changed_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)')
      .run(id,`Produto ${id}`,preco,de,10,'Amazon','casa',t,t,t,t);
    b.prepare('INSERT INTO offer_prices VALUES(?,?,?,?)').run(id,new Date(t*1000).toISOString().slice(0,10),preco,t);};
  return {b,env:{DB,AMAZON_LIST_TOKEN:'t'.repeat(32),PUBLISH_TOKEN:'p'.repeat(32)},oferta,ler:id=>b.prepare('SELECT * FROM offers WHERE id=?').get(id),get gravadas(){return gravadas;}};
}
const deal=(asin,price,original_price,extra={})=>({asin,title:`Produto ${asin}`,price,original_price,image:'https://m.media-amazon.com/images/I/x.jpg',...extra});
const post=deals=>new Request('https://canaltabarato.com.br/api/amazon-deals',{method:'POST',
  headers:{Authorization:`Bearer ${'t'.repeat(32)}`,'Content-Type':'application/json'},body:JSON.stringify({deals})});

test('Ofertas do Dia renovam o preço das ofertas da Amazon já publicadas',async()=>{
  const x=banco();
  x.oferta('amazon_B000000001',312.9,599.9,40);   // subiu
  x.oferta('amazon_B000000002',50,100,3);         // igual, lida há 3 dias
  x.oferta('amazon_B000000003',50,100,0.1);       // igual, lida há pouco: não regrava
  x.oferta('amazon_B000000004',80,100,10);        // preço só para Prime: não mexe
  x.oferta('amazon_B000000005',80,100,10);        // não apareceu na leitura
  const resposta=await onRequestPost({env:x.env,request:post([deal('B000000001',449.99,599.9),deal('B000000002',50,100),
    deal('B000000003',50,100),deal('B000000004',60,100,{prime:true}),deal('B000000009',10,20)])});
  assert.equal(resposta.status,201);
  assert.equal((await resposta.json()).refreshed,2);
  const um=x.ler('amazon_B000000001');
  assert.deepEqual([um.price,um.original_price,um.discount,um.availability],[449.99,599.9,25,'active']);
  assert.ok(um.last_seen_at>=AGORA&&um.price_changed_at>=AGORA);
  assert.ok(x.ler('amazon_B000000002').last_seen_at>=AGORA);
  assert.ok(x.ler('amazon_B000000002').price_changed_at<AGORA);
  assert.ok(x.ler('amazon_B000000003').last_seen_at<AGORA);
  assert.deepEqual([x.ler('amazon_B000000004').price,x.ler('amazon_B000000005').price],[80,80]);
  assert.equal(x.ler('amazon_B000000009'),undefined);
  assert.equal(x.b.prepare("SELECT COUNT(*) n FROM offer_prices WHERE offer_id='amazon_B000000001'").get().n,2);
  // A mesma leitura de novo não grava nada nas ofertas.
  const antes=x.gravadas;
  assert.equal(await conferirAmazon(x.env,[deal('B000000001',449.99,599.9),deal('B000000002',50,100)],AGORA+3600),0);
  assert.equal(x.gravadas,antes);
});

test('falha ao conferir não perde a cópia das Ofertas do Dia',async()=>{
  const x=banco();x.b.exec('DROP TABLE offers');
  const erro=console.error;console.error=()=>{};
  try{
    const resposta=await onRequestPost({env:x.env,request:post([deal('B000000001',10,20)])});
    assert.equal(resposta.status,201);
    assert.equal((await resposta.json()).refreshed,null);
  }finally{console.error=erro;}
  assert.equal(JSON.parse(x.b.prepare('SELECT deals FROM amazon_deals').get().deals).length,1);
});

test('queda recente só compara com leitura de até 7 dias antes',async()=>{
  const x=banco();
  x.oferta('amazon_B000000001',100,200,2);    // lida há 2 dias: queda de verdade
  x.oferta('amazon_B000000002',100,200,60);   // parada há 60 dias: não é queda de hoje
  assert.equal(await conferirAmazon(x.env,[deal('B000000001',80,200),deal('B000000002',80,200)],AGORA),2);
  const semCache={match:async()=>undefined,put:async()=>{}};
  const quedas=await discoveryRows(x.env,'drops',100,AGORA+60,semCache);
  assert.deepEqual(quedas.map(o=>[o.id,o.previous_price]),[['amazon_B000000001',100]]);
});
