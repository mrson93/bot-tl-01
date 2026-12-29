import assert from 'node:assert/strict';
import test from 'node:test';
import {readFile} from 'node:fs/promises';
import {DatabaseSync} from 'node:sqlite';
import {onRequestGet as listar,priceLevel,descontoAnunciado} from '../functions/api/offers.js';
import {discoveryRows,priceRangePage} from '../functions/_discovery.js';
import {collectionPage} from '../functions/_collection.js';
import {faixaDoPreco,porFaixa,sqlFaixaDoPreco} from '../functions/_veredito.js';

const AGORA=Math.floor(Date.now()/1000),DIA=86400;
function site(){
  const b=new DatabaseSync(':memory:');
  b.exec(`CREATE TABLE offers(id TEXT PRIMARY KEY,title TEXT,price REAL,original_price REAL,discount REAL,rating REAL,sales INTEGER,shop TEXT,image_url TEXT,destination TEXT,source TEXT,category TEXT,
      published_at INTEGER,cataloged_at INTEGER,last_checked_at INTEGER,last_seen_at INTEGER,availability TEXT DEFAULT 'active',price_changed_at INTEGER,
      coupon_code TEXT,coupon_condition TEXT,coupon_expires_at INTEGER,payment_label TEXT);
    CREATE TABLE clicks(offer_id TEXT,clicked_at INTEGER);
    CREATE TABLE offer_prices(offer_id TEXT,observed_on TEXT,price REAL,observed_at INTEGER,PRIMARY KEY(offer_id,observed_on));
    CREATE TABLE offer_stats(offer_id TEXT PRIMARY KEY,dias INTEGER,minimo REAL,media REAL,normal REAL,dias_normal INTEGER);
    CREATE TABLE offer_stats_meta(id INTEGER PRIMARY KEY,calculado_em INTEGER);INSERT INTO offer_stats_meta VALUES(1,${AGORA});`);
  const preparar=sql=>{let args=[];const st=()=>b.prepare(sql);return {bind(...a){args=a;return this;},
    async all(){return {results:st().all(...args)};},async first(){return st().get(...args)??null;},async run(){return st().run(...args);}};};
  const DB={prepare:preparar,async batch(l){const r=[];for(const s of l) r.push(await s.all());return r;}};
  const oferta=(id,{preco=100,normal=null,dias=30,original=200,desconto=50,publicada=1,vista=0,mudou=null}={})=>{
    b.prepare(`INSERT INTO offers(id,title,price,original_price,discount,sales,shop,image_url,source,category,published_at,cataloged_at,last_checked_at,last_seen_at,price_changed_at)
      VALUES(?,?,?,?,?,10,'Loja A','https://x/i.jpg','Shopee','casa',?,?,?,?,?)`)
      .run(id,`Panela ${id}`,preco,original,desconto,AGORA-publicada*DIA,AGORA-publicada*DIA,AGORA-60,AGORA-vista*DIA-60,mudou===null?null:AGORA-mudou*DIA);
    if(normal) b.prepare('INSERT INTO offer_stats VALUES(?,?,?,?,?,?)').run(id,dias,Math.min(preco,normal),normal,normal,dias);
  };
  const ids=async busca=>(await (await listar({env:{DB},request:new Request(`https://x/api/offers?${busca}`)})).json()).offers.map(o=>o.id);
  return {b,env:{DB},oferta,ids};
}
function catalogo(){
  const s=site();
  s.oferta('inflado',{normal:100,desconto:90,original:1000,publicada:0});   // loja diz −90%, preço de sempre
  s.oferta('alto',{preco:130,normal:100,desconto:0,original:null,publicada:1});
  s.oferta('nova',{desconto:60,publicada:0});   // sem histórico
  s.oferta('caiu-antes',{preco:80,normal:100,desconto:20,original:100,publicada:40,mudou:5});
  s.oferta('caiu-agora',{preco:90,normal:100,desconto:10,original:100,publicada:40,mudou:0});
  s.oferta('leitura-velha',{preco:70,normal:100,desconto:30,original:100,publicada:40,vista:6,mudou:6});
  return s;
}

test('ordem de abertura: abaixo do normal primeiro, inflado e preço alto por último',async()=>{
  const s=catalogo();
  assert.deepEqual(await s.ids('sort=bons'),['caiu-agora','caiu-antes','nova','leitura-velha','inflado','alto']);
});

test('Maior desconto e Em alta não abrem mais com desconto inflado',async()=>{
  const s=catalogo();
  assert.deepEqual(await s.ids('sort=discount'),['caiu-antes','caiu-agora','nova','leitura-velha','inflado','alto']);
  for(const busca of ['sort=trending','']) {
    const ids=await s.ids(busca);
    assert.deepEqual(ids.slice(-2).sort(),['alto','inflado'],busca);
  }
});

test('ordens que dizem só um fato continuam como eram',async()=>{
  const s=catalogo();
  assert.equal((await s.ids('sort=price-asc'))[0],'leitura-velha');
  assert.equal((await s.ids('sort=price-desc'))[0],'alto');
  assert.ok(['inflado','alto','nova'].includes((await s.ids('sort=recent'))[0]));
});

test('a regra em SQL dá o mesmo resultado do selo do card',()=>{
  const s=site(),casos=[];
  for(const preco of [50,94,95,95.01,96,97,97.01,100,104.99,105,140])
    for(const [normal,dias] of [[100,30],[100,7],[100,6],[null,0]])
      for(const [desconto,original] of [[0,null],[10,null],[20,null],[0,preco*1.25],[0,preco*1.2],[50,preco*2]])
        for(const vista of [0,2,6]) casos.push({preco,normal,dias,desconto,original,vista});
  casos.forEach((c,i)=>s.oferta(`o${i}`,c));
  const linhas=s.b.prepare(`SELECT o.*,s.normal,s.dias_normal,${sqlFaixaDoPreco()} faixa FROM offers o LEFT JOIN offer_stats s ON s.offer_id=o.id`).all();
  assert.equal(linhas.length,casos.length);
  assert.deepEqual([...new Set(linhas.map(l=>l.faixa))].sort(),[0,1,2]);
  for(const l of linhas){
    const price_level=priceLevel(l.price,l.normal,l.dias_normal,descontoAnunciado(l));
    assert.equal(l.faixa,faixaDoPreco({...l,price_level}),JSON.stringify(l));
  }
});

test('quedas, menores preços e faixas de preço seguem a mesma ordem e mostram o selo',async()=>{
  const s=catalogo();
  const menores=(await discoveryRows(s.env,'lows',10,AGORA)).map(o=>o.id);
  assert.deepEqual(menores.slice(0,2).sort(),['caiu-agora','caiu-antes']);
  assert.equal(menores.at(-1),'inflado');
  // O inflado "caiu" de um pico de R$ 300 para o preço de sempre: não abre a lista de quedas.
  s.b.prepare('UPDATE offers SET price_changed_at=? WHERE id=?').run(AGORA-3600,'inflado');
  for(const [id,preco] of [['inflado',300],['caiu-agora',100]]) s.b.prepare('INSERT INTO offer_prices VALUES(?,?,?,?)').run(id,'2026-01-01',preco,AGORA-DIA*2);
  assert.deepEqual((await discoveryRows(s.env,'drops',10,AGORA)).map(o=>o.id),['caiu-agora','inflado']);
  const faixa=await (await priceRangePage(s.env,'de-50-a-100')).text(),onde=id=>faixa.indexOf(`Panela ${id}`);
  assert.ok(onde('caiu-antes')<onde('nova')&&onde('nova')<onde('inflado'));
  assert.match(faixa,/🟠 Desconto inflado/);
  assert.doesNotMatch(faixa,/−90%/);
});

test('categoria: reordena só a página lida, sem mudar quem está nela',async()=>{
  const s=catalogo(),texto=await (await collectionPage(s.env,'category','casa')).text(),onde=id=>texto.indexOf(`Panela ${id}`);
  assert.ok(onde('caiu-agora')<onde('nova')&&onde('nova')<onde('inflado'));
  const lista=[{id:1,price_level:'inflado'},{id:2},{id:3,price_level:'baixo',last_seen_at:AGORA},{id:4,price_level:'medio'}];
  assert.deepEqual(porFaixa(lista,AGORA).map(o=>o.id),[3,2,4,1]);
  assert.deepEqual(lista.map(o=>o.id),[1,2,3,4]);
});

test('a página inicial abre com a ordem nova e a aba certa marcada',async()=>{
  const [pagina,codigo]=await Promise.all(['index.html','app.js'].map(f=>readFile(new URL(`../public/${f}`,import.meta.url),'utf8')));
  assert.match(pagina,/class="browse-mode active" type="button" data-sort="bons"/);
  assert.equal((pagina.match(/browse-mode active/g)||[]).length,1);
  assert.match(pagina,/<option value="bons">/);
  assert.match(codigo,/ORDEM='bons'/);
  assert.match(codigo,/initial\.get\('sort'\)\|\|ORDEM;marcarAba\(\)/);
});
