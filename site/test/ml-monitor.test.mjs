import assert from 'node:assert/strict';
import test from 'node:test';
import {DatabaseSync} from 'node:sqlite';
import {lerProduto,paginaDoProduto} from '../../extensao-mercadolivre/monitor.js';
import {cleanReading,onRequestGet,onRequestPost} from '../functions/api/ml-monitor.js';
import {onRequestPost as postMonitor} from '../functions/api/monitor.js';

const ld=dados=>`<html><script type="application/ld+json">${JSON.stringify(dados)}</script></html>`;

test('extensão: preço e estoque do JSON-LD da página do produto',()=>{
  assert.equal(paginaDoProduto('MLB15345937'),'https://www.mercadolivre.com.br/p/MLB15345937');
  const html=ld({'@context':'https://schema.org','@type':'Product',name:'Fone De Ouvido  Headset Gamer Havit',
    offers:{'@type':'Offer',price:189.9,priceCurrency:'BRL',availability:'https://schema.org/InStock'}});
  assert.deepEqual(lerProduto(html,'MLB15345937'),{preco:189.9,disponivel:true,nome:'Fone De Ouvido Headset Gamer Havit'});
  // Várias ofertas: a mais barata com estoque.
  const varias=ld({'@graph':[{'@type':'BreadcrumbList'},{'@type':'Product',name:'X',offers:[
    {price:'150',availability:'https://schema.org/OutOfStock'},{price:'170',availability:'https://schema.org/InStock'},
    {price:'160',availability:'https://schema.org/InStock'}]}]});
  assert.deepEqual(lerProduto(varias,'MLB1'),{preco:160,disponivel:true,nome:'X'});
  assert.equal(lerProduto('<html>sem dados</html>','MLB1'),null);
  assert.equal(lerProduto(ld({'@type':'Product',name:'Y',offers:{price:0}}),'MLB1'),null);
  // Página com variações (formato real de /p/MLB15345937, 06/12/2026): só a cor monitorada.
  const grupo=ld({'@context':'https://schema.org','@type':'ProductGroup',name:'Headset - todas as opções de cor',hasVariant:[
    {'@type':'Product',name:'Headset Cor Branco',productID:'MLB15345999',offers:{'@type':'Offer',price:159.9,availability:'https://schema.org/InStock'}},
    {'@type':'Product',name:'Headset Cor Preto',productID:'MLB15345937',offers:{'@type':'Offer',price:189.9,availability:'https://schema.org/InStock'}},
  ]});
  assert.deepEqual(lerProduto(grupo,'MLB15345937'),{preco:189.9,disponivel:true,nome:'Headset Cor Preto'});
  assert.equal(lerProduto(grupo,'MLB00000001'),null,'variação monitorada ausente: sem preço de outra cor');
});

function d1(){
  const banco=new DatabaseSync(':memory:');
  const st=(sql,a)=>{const p=banco.prepare(sql);return {run:()=>p.run(...a),get:()=>p.get(...a)??null,all:()=>p.all(...a)};};
  return {banco,prepare(sql){let a=[];return {bind(...x){a=x;return this;},async run(){st(sql,a).run();return {};},
    async first(){return st(sql,a).get();},async all(){return {results:st(sql,a).all()};},_sql:sql,get _args(){return a;}};},
    async batch(lista){for(const c of lista) await c.run();return [];}};
}
const req=(metodo,token,corpo)=>new Request('https://x/api/ml-monitor',{method:metodo,headers:{Authorization:`Bearer ${token}`,
  'Content-Type':'application/json'},...(corpo?{body:JSON.stringify(corpo)}:{})});

function banco(){
  const db=d1();
  db.banco.exec(`CREATE TABLE monitor_produtos(id INTEGER PRIMARY KEY,loja TEXT,id_produto TEXT,tipo TEXT,ativo INTEGER DEFAULT 1,canal INTEGER DEFAULT 1);
    CREATE TABLE alerta_precos(id INTEGER PRIMARY KEY,produto_id INTEGER,ativo INTEGER,expira_em INTEGER);
    INSERT INTO monitor_produtos VALUES(4,'mercadolivre','MLB4079863189','anuncio',1,0),(7,'mercadolivre','MLB15345937','catalogo',1,0),
      (8,'mercadolivre','MLB99999999','catalogo',1,0),(9,'amazon','B0TESTE123','asin',1,1);
    INSERT INTO alerta_precos VALUES(1,4,1,4000000000),(2,7,1,4000000000),(3,8,0,4000000000);`);
  return db;
}
const env=db=>({DB:db,ML_LIST_TOKEN:'token-da-extensao-ml',PUBLISH_TOKEN:'token-do-bot'});

test('site: a extensão recebe só os produtos de catálogo do Mercado Livre monitorados',async()=>{
  const r=await onRequestGet({request:req('GET','token-da-extensao-ml'),env:env(banco())});
  assert.deepEqual((await r.json()).produtos,['MLB15345937']);
  assert.equal((await onRequestGet({request:req('GET','outro'),env:env(banco())})).status,401);
});

test('site: guarda a leitura da extensão e entrega ao bot',async()=>{
  const db=banco();
  assert.equal((await onRequestPost({request:req('POST','token-do-bot',{leituras:[{id_produto:'MLB15345937',preco:189.9,disponivel:true}]}),env:env(db)})).status,401);
  const r=await onRequestPost({request:req('POST','token-da-extensao-ml',{leituras:[
    {id_produto:'MLB15345937',preco:189.9,disponivel:true,nome:'Headset'},{id_produto:'xx',preco:1}]}),env:env(db)});
  assert.equal(r.status,201);
  const lido=(await (await onRequestGet({request:req('GET','token-do-bot'),env:env(db)})).json()).leituras;
  assert.deepEqual(Object.keys(lido),['MLB15345937']);
  assert.equal(lido.MLB15345937.preco,189.9);
  assert.equal(lido.MLB15345937.disponivel,true);
  assert.equal(cleanReading({id_produto:'MLB15345937',preco:null,disponivel:true}).disponivel,false,'sem preço, sem estoque');
});

test('site: "remover" tira o anúncio sumido do monitor e encerra os alertas dele',async()=>{
  const db=banco();
  const r=await postMonitor({request:new Request('https://x/api/monitor',{method:'POST',headers:{Authorization:'Bearer token-do-bot',
    'Content-Type':'application/json'},body:JSON.stringify({remover:[4]})}),env:env(db)});
  assert.equal(r.status,201);
  assert.deepEqual({...db.banco.prepare('SELECT ativo,canal FROM monitor_produtos WHERE id=4').get()},{ativo:0,canal:0});
  assert.equal(db.banco.prepare('SELECT ativo FROM alerta_precos WHERE id=1').get().ativo,0);
  assert.equal(db.banco.prepare('SELECT ativo FROM alerta_precos WHERE id=2').get().ativo,1,'outros produtos seguem');
});
