import assert from 'node:assert/strict';
import test from 'node:test';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync} from 'node:fs';
import {anotar,anotarNoCaderno,anotarSemFalhar,diaBrasilia,levarAoSite} from '../functions/_caderno_precos.js';
import {onRequestGet,onRequestPost} from '../functions/api/historico-precos.js';
import {onRequestPost as guardarRaioX} from '../functions/api/raio-x.js';
import {onRequestPost as enviarMl} from '../functions/api/ml-list.js';
import {onRequestPost as enviarAmazon} from '../functions/api/amazon-deals.js';

const DIA=86400,AGORA=Math.floor(Date.now()/1000),EXT='e'.repeat(32),BOT='p'.repeat(32);
const migracao=readFileSync(new URL('../migrations/0044_caderno_precos.sql',import.meta.url),'utf8');
function banco({comCaderno=true}={}){
  const b=new DatabaseSync(':memory:');
  b.exec(`CREATE TABLE offers(id TEXT PRIMARY KEY,price REAL,original_price REAL,discount REAL,last_checked_at INTEGER,availability TEXT DEFAULT 'active',payment_label TEXT,
      rating REAL,sales INTEGER,last_seen_at INTEGER,refresh_failures INTEGER DEFAULT 0,price_changed_at INTEGER);
    CREATE TABLE offer_prices(offer_id TEXT,observed_on TEXT,price REAL,observed_at INTEGER,PRIMARY KEY(offer_id,observed_on));`);
  if(comCaderno) b.exec(migracao);
  let gravadas=0;
  const DB={prepare(sql){let args=[];return {bind(...a){args=a;return this;},
    async all(){return {results:b.prepare(sql).all(...args)};},async first(){return b.prepare(sql).get(...args)??null;},
    async run(){const r=b.prepare(sql).run(...args);if(sql.includes('INTO caderno_precos(')) gravadas+=Number(r.changes);return {meta:{changes:Number(r.changes)}};}};},
    async batch(l){const r=[];for(const s of l) r.push(await s.all());return r;}};
  const ler=id=>b.prepare('SELECT * FROM caderno_precos WHERE id=?').get(id);
  return {b,ler,env:{DB,ML_LIST_TOKEN:EXT,PUBLISH_TOKEN:BOT},get gravadas(){return gravadas;}};
}
const pedir=(token,corpo,url='https://x/api/historico-precos')=>new Request(url,{method:corpo?'POST':'GET',headers:{Authorization:`Bearer ${token}`},...(corpo?{body:JSON.stringify(corpo)}:{})});
const am=n=>`amazon_B00000000${n}`;

test('caderno: guarda o menor preço de cada dia e joga fora o que passou de 90 dias',()=>{
  assert.equal(anotar('','2026-12-28',29.99,'2026-09-29'),'2026-12-28=29.99');
  assert.equal(anotar('2026-12-28=29.99','2026-12-28',31,'2026-09-29'),null);
  assert.equal(anotar('2026-12-28=29.99','2026-12-28',29.99,'2026-09-29'),null);
  assert.equal(anotar('2026-12-27=40;2026-12-28=29.99','2026-12-28',25,'2026-09-29'),'2026-12-27=40;2026-12-28=25');
  assert.equal(anotar('2026-09-01=10;2026-12-27=40','2026-12-28',41,'2026-09-29'),'2026-12-27=40;2026-12-28=41');
  assert.equal(diaBrasilia(Date.parse('2026-12-29T01:30:00Z')/1000),'2026-12-28');
});

test('caderno: uma gravação por produto por dia, a não ser que o preço baixe',async()=>{
  const s=banco(),p=(price,extra={})=>[{id:am(1),price,original_price:200,...extra},{id:am(1),price:1},{id:'shopee_1_2',price:9},{id:am(2),price:0}];
  assert.equal(await anotarNoCaderno(s.env,p(100),AGORA),1);
  assert.equal(await anotarNoCaderno(s.env,p(100),AGORA+60),0);
  assert.equal(await anotarNoCaderno(s.env,p(120),AGORA+120),0);
  assert.equal(s.gravadas,1);
  assert.equal(await anotarNoCaderno(s.env,p(80),AGORA+180),1);
  assert.equal(await anotarNoCaderno(s.env,p(90),AGORA+DIA),1);
  assert.deepEqual({...s.ler(am(1))},{id:am(1),precos:`${diaBrasilia(AGORA)}=80;${diaBrasilia(AGORA+DIA)}=90`,anunciado:55,visto_em:AGORA+DIA});
  // Quem some por mais de 90 dias sai sozinho.
  await anotarNoCaderno(s.env,[{id:am(3),price:5}],AGORA+95*DIA);
  assert.equal(s.ler(am(1)),undefined);
});

test('caderno: sem a tabela, o envio da extensão segue normal',async()=>{
  const erro=console.error;console.error=()=>{};
  try{assert.equal(await anotarSemFalhar(banco({comCaderno:false}).env,[{id:am(1),price:5}],AGORA),null);}finally{console.error=erro;}
});

test('as listas do Mercado Livre e da Amazon entram no caderno; preço só do Prime não',async()=>{
  const s=banco();
  const item=(n,extra={})=>({id:`MLB500000${n}`,title:`Produto ${n}`,price:50+n,original_price:100,image:'https://http2.mlstatic.com/x.webp',url:'https://www.mercadolivre.com.br/p/x',...extra});
  const r=await enviarMl({env:s.env,request:pedir(EXT,{items:[1,2,3,4,5].map(n=>item(n,n===1?{product_id:'MLB777777'}:{})),categories:['MLB1000']},'https://x/api/ml-list')});
  assert.equal(r.status,201);assert.equal((await r.json()).anotados,5);
  assert.equal(s.ler('mercadolivre_MLB777777').precos,`${diaBrasilia(AGORA)}=51`);
  assert.equal(s.ler('mercadolivre_MLB5000001'),undefined);
  const deal=(asin,extra={})=>({asin,title:`Produto ${asin}`,price:60,original_price:100,image:'https://m.media-amazon.com/images/I/x.jpg',...extra});
  const a=await enviarAmazon({env:s.env,request:pedir(EXT,{deals:[deal('B000000001'),deal('B000000002',{prime:true})]},'https://x/api/amazon-deals')});
  assert.equal((await a.json()).anotados,1);
  assert.equal(s.ler(am(1)).anunciado,40);assert.equal(s.ler(am(2)),undefined);
});

test('o bot recebe o caderno junto com o histórico das ofertas publicadas',async()=>{
  const s=banco();
  await anotarNoCaderno(s.env,[{id:am(1),price:70},{id:am(2),price:10}],AGORA);
  const ontem=diaBrasilia(AGORA-DIA);
  s.b.prepare('INSERT INTO offer_prices VALUES(?,?,?,?)').run(am(1),ontem,99.9,AGORA-DIA);
  s.b.prepare('INSERT INTO offer_prices VALUES(?,?,?,?)').run('shopee_1_23',ontem,12,AGORA-DIA);
  s.b.prepare('INSERT INTO offer_prices VALUES(?,?,?,?)').run('shopee_1_23',diaBrasilia(AGORA-120*DIA),5,AGORA-120*DIA);
  const r=await onRequestPost({env:s.env,request:pedir(BOT,{ids:[am(1),'shopee_1_23',am(9),"x' OR 1=1"]})});
  assert.deepEqual((await r.json()).historicos,{[am(1)]:`${diaBrasilia(AGORA)}=70;${ontem}=99.9`,'shopee_1_23':`${ontem}=12.0`});
  assert.equal((await onRequestPost({env:s.env,request:pedir(EXT,{ids:[am(1)]})})).status,401);
  assert.equal((await onRequestPost({env:s.env,request:pedir(BOT,{ids:[]})})).status,400);
  assert.equal((await onRequestPost({env:s.env,request:pedir(BOT,{ids:Array.from({length:301},(_,i)=>`shopee_1_${1000+i}`)})})).status,400);
});

test('balanço: ofertas publicadas e caderno, sem contar o mesmo produto duas vezes',async()=>{
  const s=banco(),dias=n=>Array.from({length:n},(_,i)=>diaBrasilia(AGORA-(n-i)*DIA));
  const oferta=(id,preco,de,n,{lida=AGORA,situacao='active'}={})=>{
    s.b.prepare('INSERT INTO offers(id,price,original_price,discount,last_checked_at,availability) VALUES(?,?,?,?,?,?)').run(id,preco,de,0,lida,situacao);
    dias(n).forEach(d=>s.b.prepare('INSERT INTO offer_prices VALUES(?,?,?,?)').run(id,d,preco,AGORA));
  };
  oferta('shopee_1_10',50,100,8);
  oferta('shopee_1_11',95,100,8);                       // anuncia só 5%
  oferta('shopee_1_12',50,100,6);                       // pouco histórico
  oferta('shopee_1_13',50,100,8,{lida:AGORA-9*DIA});    // parada
  oferta('shopee_1_14',50,100,8,{situacao:'unavailable'});
  const caderno=(id,n,anunciado)=>s.b.prepare('INSERT INTO caderno_precos VALUES(?,?,?,?)').run(id,dias(n).map(d=>`${d}=70.5`).join(';'),anunciado,AGORA);
  caderno(am(1),7,30);caderno(am(2),7,10);caderno(am(3),5,30);caderno('shopee_1_10',7,30);
  const r=await (await onRequestGet({env:s.env,request:pedir(BOT,null,'https://x/api/historico-precos?balanco=1')})).json();
  assert.deepEqual(r.ofertas.map(o=>o.slice(0,3)),[['shopee_1_10',50,50],[am(1),null,30]]);
  assert.equal(r.ofertas[0][3].split(';').length,8);
  assert.equal((await onRequestGet({env:s.env,request:pedir(BOT,null)})).status,400);
  assert.equal((await onRequestGet({env:s.env,request:pedir(EXT,null,'https://x/api/historico-precos?balanco=1')})).status,401);
});

test('oferta que estreia no site leva os dias que o caderno já tinha, sem mexer nos dela',async()=>{
  const s=banco();
  await anotarNoCaderno(s.env,[{id:am(1),price:80}],AGORA-2*DIA);
  await anotarNoCaderno(s.env,[{id:am(1),price:70}],AGORA);
  s.b.prepare('INSERT INTO offer_prices VALUES(?,?,?,?)').run(am(1),diaBrasilia(AGORA),75,AGORA);
  assert.equal(await levarAoSite(s.env,am(1)),1);
  assert.deepEqual(s.b.prepare('SELECT observed_on,price FROM offer_prices ORDER BY 1').all().map(r=>[r.observed_on,r.price]),[[diaBrasilia(AGORA-2*DIA),80],[diaBrasilia(AGORA),75]]);
  assert.equal(await levarAoSite(s.env,am(9)),0);
  assert.equal(await levarAoSite(s.env,'shopee_1_2'),0);
});

test('espere: só produto conhecido da Shopee acima da média, com o histórico junto',async()=>{
  const s=banco();
  s.b.exec(`ALTER TABLE offers ADD COLUMN title TEXT;ALTER TABLE offers ADD COLUMN image_url TEXT;ALTER TABLE offers ADD COLUMN category TEXT;ALTER TABLE offers ADD COLUMN source TEXT;
    CREATE TABLE offer_stats(offer_id TEXT PRIMARY KEY,dias INTEGER,minimo REAL,media REAL);`);
  const oferta=(n,{price=140,source='Shopee',sales=5000,rating=4.9,dias=30,media=100,lida=AGORA,situacao='active'}={})=>{
    const id=`shopee_1_${n}`;
    s.b.prepare('INSERT INTO offers(id,title,price,image_url,category,source,sales,rating,last_checked_at,availability) VALUES(?,?,?,?,?,?,?,?,?,?)')
      .run(id,`Produto ${n}`,price,'https://cf.shopee.com.br/file/x','casa',source,sales,rating,lida,situacao);
    s.b.prepare('INSERT INTO offer_stats VALUES(?,?,?,?)').run(id,dias,90,media);
    s.b.prepare('INSERT INTO offer_prices VALUES(?,?,?,?)').run(id,diaBrasilia(AGORA-DIA),100,AGORA-DIA);
  };
  oferta(10);oferta(11,{sales:9000});oferta(12,{price:104});oferta(13,{sales:900});oferta(14,{rating:4.6});oferta(15,{dias:19});
  oferta(16,{lida:AGORA-3*DIA});oferta(17,{situacao:'unavailable'});oferta(18,{source:'Mercado Livre'});oferta(19,{price:29,media:20});
  const url='https://x/api/historico-precos?espere=1';
  const {candidatas}=await (await onRequestGet({env:s.env,request:pedir(BOT,null,url)})).json();
  assert.deepEqual(candidatas.map(c=>c.id),['shopee_1_11','shopee_1_10']);
  assert.deepEqual([candidatas[0].title,candidatas[0].precos],['Produto 11',`${diaBrasilia(AGORA-DIA)}=100.0`]);
  assert.equal((await onRequestGet({env:s.env,request:pedir(EXT,null,url)})).status,401);
  s.b.exec('DELETE FROM offers');
  assert.deepEqual((await (await onRequestGet({env:s.env,request:pedir(BOT,null,url)})).json()).candidatas,[]);
});

test('raio-x: guarda os números da semana, sem aceitar conta que não fecha',async()=>{
  const s=banco();s.b.exec(readFileSync(new URL('../migrations/0045_raio_x.sql',import.meta.url),'utf8'));
  const n={total:1346,caiu:117,igual:981,caro:248,anunciado:48,medido:0},url='https://x/api/raio-x';
  const enviar=(corpo,token=BOT)=>guardarRaioX({env:s.env,request:pedir(token,corpo,url)}).then(r=>r.status);
  assert.equal(await enviar({dia:'2027-01-03',numeros:n}),201);
  assert.equal(await enviar({dia:'2027-01-03',numeros:{...n,total:1347,caro:249,medido:-2,x:'<b>'}}),201);
  assert.deepEqual(s.b.prepare('SELECT dia,numeros FROM raio_x').all().map(r=>[r.dia,JSON.parse(r.numeros)]),
    [['2027-01-03',{total:1347,caiu:117,igual:981,caro:249,anunciado:48,medido:-2}]]);
  for(const numeros of [null,{...n,caiu:1},{...n,total:0,caiu:0,igual:0,caro:0},{...n,anunciado:'x'},{...n,medido:400}])
    assert.equal(await enviar({dia:'2027-01-10',numeros}),400);
  // Faixas do desconto anunciado: entram só quando somam os números da semana.
  const faixas={'20':[431,30],'40':[600,47],'60':[315,40]};
  assert.equal(await enviar({dia:'2027-01-10',numeros:{...n,faixas:{...faixas,x:[1,1]}}}),201);
  assert.deepEqual(JSON.parse(s.b.prepare("SELECT numeros FROM raio_x WHERE dia='2027-01-10'").get().numeros).faixas,faixas);
  for(const ruim of [null,{},{...faixas,'60':[315,41]},{...faixas,'20':[430,30]},{...faixas,'20':[431,'x']},{'20':[1346,117]}])
    assert.equal(await enviar({dia:'2027-01-17',numeros:{...n,faixas:ruim}}),400);
  assert.equal(await enviar({dia:'ontem',numeros:n}),400);
  assert.equal(await enviar({dia:'2027-01-10',numeros:n},EXT),401);
});
