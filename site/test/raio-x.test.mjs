import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {DatabaseSync} from 'node:sqlite';
import {paginaRaioX,porcentos,raioXNoIndice} from '../functions/_raio_x.js';
import {onRequestGet,onRequestHead} from '../functions/raio-x.js';
import {onRequestGet as sitemap} from '../functions/sitemap.xml.js';

const ler=caminho=>readFileSync(new URL(caminho,import.meta.url),'utf8');
const AGORA=Math.floor(Date.now()/1000);
const SEMANA={total:1400,caiu:113,igual:1029,caro:258,anunciado:48,medido:0,faixas:{'20':[431,28],'40':[639,49],'60':[330,36]}};
const DOMINGOS=['2027-01-03','2027-01-10','2027-01-17','2027-01-24'];

function banco(numeros=[]){
  const db=new DatabaseSync(':memory:');
  db.exec(`CREATE TABLE offers(id TEXT PRIMARY KEY,title TEXT,price REAL,original_price REAL,discount REAL,rating REAL,sales INTEGER,shop TEXT,image_url TEXT,source TEXT,category TEXT,
      published_at INTEGER,cataloged_at INTEGER,last_checked_at INTEGER,last_seen_at INTEGER,availability TEXT DEFAULT 'active',price_changed_at INTEGER,coupon_code TEXT,coupon_condition TEXT,
      coupon_expires_at INTEGER,payment_label TEXT);
    CREATE TABLE offer_prices(offer_id TEXT,observed_on TEXT,price REAL,observed_at INTEGER,PRIMARY KEY(offer_id,observed_on));
    CREATE TABLE offer_stats(offer_id TEXT PRIMARY KEY,dias INTEGER NOT NULL,minimo REAL,media REAL,normal REAL,dias_normal INTEGER);
    CREATE TABLE offer_stats_meta(id INTEGER PRIMARY KEY CHECK(id=1),calculado_em INTEGER NOT NULL);
    INSERT INTO offer_stats_meta VALUES(1,${AGORA});`);
  db.exec(ler('../migrations/0045_raio_x.sql'));
  numeros.forEach((n,i)=>db.prepare('INSERT INTO raio_x VALUES(?,?,?)').run(DOMINGOS[i],typeof n==='string'?n:JSON.stringify(n),1));
  const DB={prepare(sql){let args=[];return {bind(...a){args=a;return this;},async all(){return {results:db.prepare(sql).all(...args)};},
    async first(){return db.prepare(sql).get(...args)??null;},async run(){db.prepare(sql).run(...args);return {};}};},
    async batch(l){const r=[];for(const s of l) r.push(await s.all());return r;}};
  return {db,env:{DB},oferta(id,price,normal,{dias=20,source='Shopee',category='casa',sales=500,rating=4.8,visto=AGORA-3600,availability='active'}={}){
    db.prepare('INSERT INTO offers(id,title,price,original_price,discount,rating,sales,shop,image_url,source,category,published_at,last_checked_at,last_seen_at,availability) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)')
      .run(id,`Produto ${id}`,price,999,87,rating,sales,'Loja X','https://exemplo.com/f.jpg',source,category,visto,visto,visto,availability);
    db.prepare('INSERT INTO offer_stats VALUES(?,?,?,?,?,?)').run(id,dias,price,normal,normal,dias);}};
}
const abrir=async env=>{const r=await paginaRaioX(env,AGORA);return {r,t:await r.text()};};

test('porcentagens: somam 100 e batem com as do post do robô',()=>{
  // Os mesmos casos de tests/test_balanco_semanal.py.
  assert.deepEqual(porcentos({total:1346,caiu:117,igual:981,caro:248}),{caiu:9,igual:73,caro:18});
  assert.deepEqual(porcentos({total:3,caiu:1,igual:1,caro:1}),{caiu:34,igual:33,caro:33});
  assert.deepEqual(porcentos({total:200,caiu:17,igual:166,caro:17}),{caiu:8,igual:84,caro:8});   // 8,5 vai para o par, como no Python
  for(const [caiu,igual,caro] of [[0,200,1],[333,333,334],[0,5,0]]){
    const p=porcentos({total:caiu+igual+caro,caiu,igual,caro});assert.equal(p.caiu+p.igual+p.caro,100);
  }
});

test('antes da primeira edição a página explica quando sai, fora da busca',async()=>{
  const {env}=banco();const {r,t}=await abrir(env);
  assert.equal(r.status,200);assert.match(t,/A primeira edição sai no domingo, depois das 18h/);
  assert.match(t,/Como fazemos a conta/);assert.doesNotMatch(t,/Semana a semana|Desconto maior/);
  assert.match(r.headers.get('X-Robots-Tag'),/noindex/);assert.match(t,/name="robots" content="noindex,follow"/);
});

test('primeira edição: número da semana, faixas e nenhum gráfico',async()=>{
  const {env}=banco([SEMANA]);const {r,t}=await abrir(env);
  assert.match(t,/Semana de 28\/12 a 03\/01/);assert.match(t,/class="rx-number">8%</);assert.match(t,/de 1\.400 ofertas com 20%/);
  assert.match(t,/No preço de sempre<\/span><b>74%<\/b><small>1\.029</);
  assert.deepEqual([...t.matchAll(/<li><span>([^<]+)<\/span><svg[\s\S]*?<b>(\d+%)<\/b><\/li>/g)].map(m=>[m[1],m[2]]),[['20% a 39%','6%'],['40% a 59%','8%'],['60% ou mais','11%']]);
  assert.match(t,/Das 330 ofertas que anunciavam 60% ou mais, 36 estavam mais baratas que o normal/);
  assert.doesNotMatch(t,/Semana a semana|rx-chart/);assert.match(r.headers.get('X-Robots-Tag'),/noindex/);
});

test('política de segurança: nada de style="" e nenhuma loja acusada no texto dos números',async()=>{
  const {env,oferta}=banco([SEMANA,SEMANA,SEMANA,SEMANA]);oferta('shopee_1',80,100);
  const {t}=await abrir(env);
  assert.doesNotMatch(t.replace(/<header[\s\S]*?<\/header>|<footer[\s\S]*?<\/footer>/g,''),/\sstyle=/);
  for(const loja of ['Shopee','Amazon','Mercado Livre']) assert.doesNotMatch(t.slice(t.indexOf('<h1>'),t.indexOf('Abaixo do preço normal agora')),new RegExp(loja));
});

test('semanas: tabela com duas, linha com três e busca com quatro',async()=>{
  const com=q=>banco(Array.from({length:q},(_,i)=>({...SEMANA,caiu:113+i*14,igual:1029-i*14})));
  const dois=(await abrir(com(2).env)).t;assert.match(dois,/Semana a semana/);assert.doesNotMatch(dois,/rx-chart/);
  const tres=await abrir(com(3).env);assert.match(tres.t,/rx-chart/);assert.match(tres.r.headers.get('X-Robots-Tag'),/noindex/);
  assert.deepEqual([...tres.t.matchAll(/class="rx-day"[^>]*>([^<]+)/g)].map(m=>m[1]),['03/01','10/01','17/01']);
  assert.match(tres.t,/Semana de 11\/01 a 17\/01/);                                  // a mais nova em cima
  assert.deepEqual([...tres.t.matchAll(/<th scope="row">([^<]+)/g)].map(m=>m[1]),['17/01/2027','10/01/2027','03/01/2027']);
  assert.equal(await raioXNoIndice(com(3).env),false);
  const quatro=await abrir(com(4).env);assert.match(quatro.r.headers.get('X-Robots-Tag'),/^index/);assert.equal(await raioXNoIndice(com(4).env),true);
  assert.match(await (await sitemap({env:com(4).env})).text(),/canaltabarato\.com\.br\/raio-x</);
  assert.doesNotMatch(await (await sitemap({env:com(3).env})).text(),/raio-x/);
});

test('edição sem faixas, com faixa pequena ou estragada não derruba a página',async()=>{
  const {faixas,...sem}=SEMANA;
  assert.doesNotMatch((await abrir(banco([sem]).env)).t,/Desconto maior/);
  const pequena=(await abrir(banco([{...SEMANA,faixas:{'20':[700,60],'40':[680,50],'60':[20,3]}}]).env)).t;
  assert.match(pequena,/Das 680 ofertas que anunciavam 40% a 59%/);assert.doesNotMatch(pequena,/60% ou mais/);
  assert.match((await abrir(banco([SEMANA,'{quebrado']).env)).t,/Semana de 28\/12 a 03\/01/);
  const fora=await paginaRaioX({DB:{prepare(){throw new Error('banco fora');}}},AGORA);
  assert.equal(fora.status,503);     // não promete "a primeira edição" nem tira a página da busca
  assert.match(await fora.text(),/Não conseguimos carregar os números agora/);
});

test('ofertas: só abaixo do normal medido, uma por categoria e sem o desconto da loja',async()=>{
  const {env,oferta}=banco([SEMANA]);
  oferta('shopee_boa',80,100);oferta('shopee_mesma_categoria',85,100);
  oferta('mercadolivre_MLB1',70,100,{source:'Mercado Livre',category:'pet',sales:null,rating:null});
  oferta('shopee_normal',98,100,{category:'moda'});oferta('shopee_poucos_dias',50,100,{category:'beleza',dias:6});
  oferta('shopee_demais',40,100,{category:'esportes'});oferta('shopee_sem_vendas',70,100,{category:'livros',sales:3});
  oferta('shopee_velha',70,100,{category:'mercado',visto:AGORA-3*86400});oferta('shopee_fora',70,100,{category:'infantil',availability:'unavailable'});
  const {t}=await abrir(env);
  assert.deepEqual([...t.matchAll(/class="analysis-chip">([^<]+)/g)].map(m=>m[1]),['30% abaixo do normal (R$ 100,00)','20% abaixo do normal (R$ 100,00)']);
  assert.match(t,/Produto mercadolivre_MLB1[\s\S]*Produto shopee_boa/);assert.doesNotMatch(t,/−87%|999/);
});

test('rodapé leva à página e a rota responde a HEAD',async()=>{
  const {env}=banco([SEMANA]);
  assert.match(await (await onRequestGet({env})).text(),/<footer>[\s\S]*href="\/raio-x">Raio-X dos descontos/);
  const h=await onRequestHead({env});assert.equal(h.status,200);assert.equal(await h.text(),'');
});
