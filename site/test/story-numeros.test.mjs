import assert from 'node:assert/strict';
import test from 'node:test';
import {DatabaseSync} from 'node:sqlite';
import {onRequestPost} from '../functions/api/story-numeros.js';
import {onRequestGet as abrir} from '../functions/[slug].js';
import {onRequestGet as storiesPage} from '../functions/stories.js';
import {criarNumero,numerosRecentes} from '../functions/_story_numeros.js';

function d1() {
  const banco=new DatabaseSync(':memory:');
  return {banco,prepare(sql){let args=[];return {
    bind(...a){args=a;return this;},
    async all(){return {results:banco.prepare(sql).all(...args)};},
    async first(){return banco.prepare(sql).get(...args)??null;},
    async run(){banco.prepare(sql).run(...args);return {};},
  };}};
}
const ambiente=()=>({DB:d1(),PUBLISH_TOKEN:'t',ALLOWED_DESTINATION_HOSTS:'mercadolivre.com.br,meli.la,go.canaltabarato.com.br'});
const pedir=(env,corpo,token='t')=>onRequestPost({env,request:new Request('https://s/api/story-numeros',{
  method:'POST',headers:{Authorization:`Bearer ${token}`,'Content-Type':'application/json'},body:JSON.stringify(corpo)})});
const digitar=(env,slug)=>abrir({env,params:{slug},next(){throw new Error('não deveria continuar');}});
const CURTO='https://go.canaltabarato.com.br/a7kp3mq9';

test('número do Story: só o bot cria, e quem digita chega à loja com o link de afiliado',async()=>{
  const env=ambiente();
  assert.equal((await pedir(env,{offer_id:'shopee_1',link:CURTO},'x')).status,401);
  assert.equal((await pedir(env,{offer_id:'shopee_1',link:'https://evil.com/x'})).status,400);
  assert.equal((await pedir(env,{link:CURTO})).status,400);
  const resposta=await pedir(env,{offer_id:'shopee_1',link:CURTO});
  assert.equal(resposta.status,201);
  assert.deepEqual(await resposta.json(),{numero:100});
  const aberto=await digitar(env,'100');
  assert.equal(aberto.status,302);
  assert.equal(aberto.headers.get('location'),CURTO);
  assert.equal(aberto.headers.get('cache-control'),'no-store');
});

test('Mercado Livre abre a página do produto, sem encurtar o endereço oficial',async()=>{
  const env=ambiente();
  env.DB.banco.exec("CREATE TABLE offers(id TEXT PRIMARY KEY); INSERT INTO offers VALUES('mercadolivre_MLB1')");
  const {numero:semPagina}=await (await pedir(env,{offer_id:'mercadolivre_MLB9',link:'https://meli.la/xyz'})).json();
  assert.equal((await digitar(env,String(semPagina))).headers.get('location'),'/stories');
  for(const link of ['https://www.mercadolivre.com.br/p/MLB1?matt_tool=1','https://meli.la/abc']){
    const {numero}=await (await pedir(env,{offer_id:'mercadolivre_MLB1',link})).json();
    assert.equal((await digitar(env,String(numero))).headers.get('location'),'/oferta/mercadolivre_MLB1');
  }
});

test('número que não existe leva à página dos Stories, mesmo sem a tabela',async()=>{
  const env=ambiente();
  assert.equal((await digitar(env,'555')).headers.get('location'),'/stories');
  await pedir(env,{offer_id:'a',link:CURTO});
  assert.equal((await digitar(env,'555')).headers.get('location'),'/stories');
});

test('só três algarismos são número de Story',async()=>{
  const pagina=new Response('site');
  for(const slug of ['12','1234','012','23a','faq']){
    assert.equal(abrir({env:{},params:{slug},next(){return pagina;}}),pagina,slug);
  }
});

test('os números andam em sequência, voltam ao 100 depois do 999 e trocam a oferta antiga',async()=>{
  const db=d1();
  assert.equal(await criarNumero(db,{offerId:'velha',link:CURTO+'1',agora:1000}),100);
  assert.equal(await criarNumero(db,{offerId:'b',link:CURTO+'2',agora:1001}),101);
  assert.equal(await criarNumero(db,{offerId:'c',link:CURTO+'3',agora:1001}),102);
  db.banco.prepare('INSERT INTO story_numeros VALUES(999,?,?,?)').run('fim',CURTO+'4',2000);
  assert.equal(await criarNumero(db,{offerId:'nova',link:CURTO+'5',agora:3000}),100);
  assert.equal(await criarNumero(db,{offerId:'d',link:CURTO+'6',agora:3001}),101);
  assert.equal(db.banco.prepare('SELECT offer_id FROM story_numeros WHERE numero=100').get().offer_id,'nova');
  assert.deepEqual([...await numerosRecentes(db,3000)],[[CURTO+'5',100],[CURTO+'6',101]]);
});

test('a página dos Stories mostra o mesmo número da arte',async()=>{
  const env=ambiente(),agora=Math.floor(Date.now()/1000);
  env.DB.banco.exec(`CREATE TABLE instagram_story_offers(media_id TEXT PRIMARY KEY,container_id TEXT,offer_id TEXT,title TEXT,price REAL,link TEXT,published_at INTEGER,expires_at INTEGER);
    CREATE TABLE offers(id TEXT PRIMARY KEY,image_url TEXT,shop TEXT,source TEXT,availability TEXT)`);
  const story=env.DB.banco.prepare('INSERT INTO instagram_story_offers VALUES(?,?,?,?,?,?,?,?)');
  story.run('17900000000000001','1','a','Panela',79.9,CURTO,agora-60,agora+9999);
  assert.doesNotMatch(await (await storiesPage({env})).text(),/story-numero/);
  const {numero}=await (await pedir(env,{offer_id:'a',link:CURTO})).json();
  assert.match(await (await storiesPage({env})).text(),new RegExp(`story-numero">${numero}</span>`));
});
