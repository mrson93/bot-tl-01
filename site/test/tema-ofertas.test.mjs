import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {DatabaseSync} from 'node:sqlite';
import {SLUG_CREATINA,TEMAS,analisarCreatinas,blocoDoTema,blocosCreatina,doTema,gramasDeCreatina,linkDoGuia,materiasLigadas,melhoresDoTema,ofertasDoTema,temaDoProduto,textoHistorico} from '../functions/_tema_ofertas.js';
import {onRequestGet} from '../functions/blog/[slug].js';

const ler=caminho=>readFileSync(new URL(caminho,import.meta.url),'utf8');
const AGORA=Math.floor(Date.now()/1000);

function banco(){
  const db=new DatabaseSync(':memory:'),consultas=[];
  for(const m of ['0013_blog.sql'])db.exec(ler(`../migrations/${m}`));
  db.exec(`CREATE TABLE offers(id TEXT PRIMARY KEY,title TEXT,price REAL,original_price REAL,discount REAL,rating REAL,sales INTEGER,source TEXT,shop TEXT,image_url TEXT,availability TEXT DEFAULT 'active',published_at INTEGER,last_checked_at INTEGER,last_seen_at INTEGER);
    CREATE TABLE offer_stats(offer_id TEXT PRIMARY KEY,dias INTEGER NOT NULL,minimo REAL,media REAL,normal REAL,dias_normal INTEGER);
    INSERT INTO blog_posts(id,slug,title,excerpt,body_markdown,category,status,meta_title,published_at,created_at,updated_at) VALUES
    ('a','melhor-air-fryer-ate-600-reais','Melhor air fryer até R$ 600 em outubro de 2026: 3 opções comparadas','r','## Como escolher\n\ntexto','Guia de compra','published','Melhor air fryer até R$ 600 em outubro de 2026: 3 op',1,1,1),
    ('b','qual-melhor-celular-comprar-2026','Qual é o melhor celular para comprar em 2026?','r','x','Celulares','published','m',1,1,1),
    ('c','como-usar-cupons','Como usar cupons','r','x','Guia prático','published','m',1,1,1);`);
  db.exec(ler('../migrations/0043_guia_catalogo.sql'));
  const preparar=sql=>{let args=[];const st=()=>db.prepare(sql);return {
    bind(...v){args=v;return this;},
    async first(){consultas.push(sql);return st().get(...args)||null;},
    async all(){consultas.push(sql);return {results:st().all(...args)};},
    async run(){consultas.push(sql);st().run(...args);return {};}};};
  return {db,consultas,env:{DB:{prepare:preparar}},
    oferta(id,title,price,source='Amazon',extra={}){db.prepare('INSERT INTO offers(id,title,price,source,shop,image_url,availability,published_at,last_seen_at) VALUES(?,?,?,?,?,?,?,?,?)').run(id,title,price,source,'Loja','https://exemplo.com/f.jpg',extra.availability||'active',AGORA,extra.visto||AGORA);if(extra.media)db.prepare('INSERT INTO offer_stats VALUES(?,?,?,?)').run(id,extra.dias||20,price,extra.media);}};
}
const pagina=async(env,slug)=>(await onRequestGet({params:{slug},env})).text();

test('a conta por dose do site e a do robô aceitam os mesmos títulos',()=>{
  const {entra,fora}=JSON.parse(ler('../../tests/creatina_titulos.json'));
  for(const [titulo,gramas] of Object.entries(entra))assert.equal(gramasDeCreatina(titulo),gramas,titulo);
  for(const titulo of fora)assert.equal(gramasDeCreatina(titulo),null,titulo);
});

test('os temas usam o mesmo endereço e o mesmo teto de preço dos guias do robô',()=>{
  const guias=ler('../../guias.py');
  for(const [slug,tema] of Object.entries(TEMAS)){
    if(slug===SLUG_CREATINA)continue;
    assert.ok(guias.includes(`"${slug}"`),slug);
    assert.equal(Number(slug.match(/ate-(\d+)-reais$/)[1]),tema.max,slug);
  }
});

test('acessório, peça e preço fora da faixa não entram no tema',()=>{
  const air=TEMAS['melhor-air-fryer-ate-600-reais'];
  assert.ok(doTema(air,{title:'Fritadeira Elétrica Air Fryer Mondial 4L',price:299}));
  assert.ok(!doTema(air,{title:'Forma de Silicone para Air Fryer',price:120}));
  assert.ok(!doTema(air,{title:'Air Fryer 12L',price:899}));
  assert.equal(temaDoProduto({title:'Fone de Ouvido Bluetooth JBL Tune',price:180}),'melhor-fone-bluetooth-ate-200-reais');
  assert.equal(temaDoProduto({title:'Fone de Ouvido com fio P2',price:80}),null);
});

test('a lista do tema varre o catálogo uma vez e guarda só os códigos',async()=>{
  const {env,consultas,oferta,db}=banco(),slug='melhor-air-fryer-ate-600-reais';
  oferta('a1','Air Fryer Mondial 4L',300);oferta('a2','Airfryer Philco 5L',350,'Mercado Livre');
  oferta('velha','Air Fryer Antiga 4L',200,'Amazon',{visto:AGORA-9*86400});oferta('fora','Air Fryer Sumida',200,'Amazon',{availability:'unavailable'});
  assert.deepEqual((await ofertasDoTema(env,slug)).map(o=>o.id).sort(),['a1','a2']);
  db.exec("UPDATE offers SET price=280 WHERE id='a1'");
  const antes=consultas.length,de_novo=await ofertasDoTema(env,slug);
  assert.equal(de_novo.find(o=>o.id==='a1').price,280);
  assert.ok(!consultas.slice(antes).some(c=>/LIKE/.test(c)));
  await ofertasDoTema(env,slug,AGORA+13*3600);
  assert.equal(consultas.filter(c=>/LIKE/.test(c)).length,2);
});

test('sem a tabela, a matéria abre do mesmo jeito e sem marcas à mostra',async()=>{
  const {env,db}=banco();
  db.exec("DROP TABLE guia_catalogo;UPDATE blog_posts SET body_markdown='texto'||char(10)||char(10)||'{{ofertas-do-tema}}'||char(10)||char(10)||'fim' WHERE id='a'");
  const erro=console.error;console.error=()=>{};
  try{const h=await pagina(env,'melhor-air-fryer-ate-600-reais');assert.match(h,/fim/);assert.doesNotMatch(h,/\{\{/);}finally{console.error=erro;}
});

test('o bloco mostra de 3 a 6 ofertas, reveza lojas e compara com o preço normal',()=>{
  const slug='melhor-ventilador-ate-300-reais',nomes=['Arno Turbo','Mondial Preto','Britânia Coluna','Wap Parede','Ventisol Mesa','Cadence Torre','Philco Torre'];
  const lista=nomes.map((n,i)=>({id:`v${i}`,title:`Ventilador ${n}`,price:100+i,source:i<5?'Amazon':'Shopee',image_url:'https://e.com/a.jpg',visto_em:AGORA,history_normal_days:i===6?20:2,history_normal:150}));
  const melhores=melhoresDoTema(lista);
  assert.equal(melhores.length,6);assert.equal(melhores[0].id,'v6');
  assert.equal(new Set(melhores.slice(0,4).map(o=>o.source)).size,2);
  assert.match(textoHistorico(lista[6]),/^29% abaixo do preço normal$/);assert.equal(textoHistorico(lista[0]),'');
  const h=blocoDoTema(slug,lista);
  assert.match(h,/href="\/oferta\/ventilador/);assert.match(h,/nofollow sponsored noopener/);
  assert.equal(blocoDoTema(slug,lista.slice(0,2)),'');
});

test('creatina: junta repetidos, separa Creapure e ordena pela dose',()=>{
  const p=(id,title,price,source='Amazon')=>({id,title,price,source,visto_em:AGORA});
  const lista=[p('1','Creatina Monohidratada 1kg',69,'Mercado Livre'),p('2','Creatina Pura 1kg sem sabor',69,'Mercado Livre'),p('3','Creatina 300g',30),p('4','Creatina 300g Pote',36),p('5','Creatina 1kg Refil',90),p('6','Creatina Creapure 300g',100),p('7','Creatina 500g',45)];
  const a=analisarCreatinas(lista);
  assert.equal(a.potes.length,6);assert.equal(a.potes[0].id,'1');assert.equal(a.creapure.length,1);
  const b=blocosCreatina(lista,AGORA);
  assert.match(b['{{creatina-hoje}}'],/6 potes/);assert.match(b['{{creatina-ranking}}'],/R\$\s?0,21/);
  assert.match(b['{{creatina-tamanhos}}'],/900 g a 1 kg/);assert.match(b['{{creatina-creapure}}'],/R\$\s?1,00/);
  const vazio=blocosCreatina([]);
  assert.match(vazio['{{creatina-ranking}}'],/poucos potes/);assert.match(vazio['{{creatina-tipos}}'],/Micronizada/);
});

test('página da creatina: responde primeiro, sem marcas soltas e com fontes',async()=>{
  const {env,oferta}=banco();
  [['1kg',69],['300g',30],['500g',45],['300g Refil',36],['1kg Refil',90]].forEach(([n,v],i)=>oferta(`c${i}`,`Creatina Monohidratada ${n}`,v));
  const h=await pagina(env,SLUG_CREATINA);
  assert.doesNotMatch(h,/\{\{/);
  assert.match(h,/Monohidratada e micronizada são a mesma substância/);assert.match(h,/dose-table/);
  assert.match(h,/Comparamos <b>5 potes<\/b>/);assert.match(h,/PMC5469049/);
  assert.match(h,/<title>Creatina monohidratada ou micronizada\? Diferença e preço<\/title>/);
  assert.match(h,/tipos-de-creatina\.jpg/);assert.match(h,/class="read-next"/);
  assert.doesNotMatch(h,/FAQPage/);
});

test('a migração tira o mês do nome dos guias e não mexe no "2026" dos celulares',()=>{
  const {db}=banco(),t=id=>db.prepare('SELECT title,meta_title FROM blog_posts WHERE id=?').get(id);
  assert.equal(t('a').title,'Melhor air fryer até R$ 600: 3 opções comparadas');assert.equal(t('a').meta_title,t('a').title);
  assert.equal(t('b').title,'Qual é o melhor celular para comprar em 2026?');
});

test('cada matéria leva a outras do mesmo assunto e a um guia prático',()=>{
  const posts=[1,2,3,4,5].map(i=>({slug:`g${i}`,title:`G${i}`,category:'Guia de compra'}));
  posts.push({slug:'p',title:'P',category:'Guia prático'});
  assert.deepEqual(materiasLigadas(posts,posts[3]).map(p=>p.slug),['g5','g1','g2','p']);
  const recebidos=new Set(posts.slice(0,5).flatMap(p=>materiasLigadas(posts,p).map(x=>x.slug)));
  assert.equal(recebidos.size,6);
});

test('o produto só aponta para o guia que está no ar',async()=>{
  const {env,db}=banco(),oferta={title:'Air Fryer Mondial 4L',price:300};
  assert.match(await linkDoGuia(env,oferta),/\/blog\/melhor-air-fryer-ate-600-reais/);
  db.exec("UPDATE blog_posts SET status='archived' WHERE id='a'");
  assert.equal(await linkDoGuia(env,oferta),'');
  assert.equal(await linkDoGuia(env,{title:'Panela',price:30}),'');
});

test('página de endereço inexistente: fora do Google e com o mesmo estilo do site',()=>{
  const h=ler('../public/404.html'),inicio=ler('../public/index.html');
  assert.match(h,/noindex/);assert.match(h,/href="\/cupons"/);assert.doesNotMatch(h,/canonical/);
  assert.equal(h.match(/styles\.css\?v=[\d-]+/)[0],inicio.match(/styles\.css\?v=[\d-]+/)[0]);
});

test('thread semanal: o bot recebe as ofertas do site inteiro sobre o assunto, só as vivas e recentes',async()=>{
  const {onRequestGet:rota}=await import('../functions/api/tema-ofertas.js');
  const {db,env,oferta}=banco();
  db.exec('ALTER TABLE offers ADD COLUMN destination TEXT;ALTER TABLE offers ADD COLUMN category TEXT');
  env.PUBLISH_TOKEN='token-do-bot-0123456789';
  oferta('ml1','Fritadeira Sem Óleo 4,2l Cadence',183.99,'Mercado Livre');
  oferta('sh1','Air Fryer Britânia 4,2L',209.9,'Shopee');
  oferta('velha','Air Fryer Philco 4L',150,'Amazon',{visto:AGORA-4*86400});
  oferta('fora','Air Fryer Mondial 4L',150,'Amazon',{availability:'unavailable'});
  oferta('ali','Air Fryer 4L',150,'AliExpress');
  oferta('cre','Creatina 300g',30,'Shopee');
  const pedir=(tema,token=env.PUBLISH_TOKEN)=>rota({env,request:new Request(`https://s/api/tema-ofertas?tema=${tema}`,{headers:{Authorization:`Bearer ${token}`}})});
  assert.equal((await pedir('air_fryer','outro')).status,401);
  assert.equal((await pedir('toString')).status,400);
  const {ofertas}=await (await pedir('air_fryer')).json();
  assert.deepEqual(ofertas.map(o=>o.id).sort(),['ml1','sh1']);
  assert.ok('destination' in ofertas[0]);
  assert.deepEqual((await (await pedir('creatina')).json()).ofertas.map(o=>o.id),['cre']);
  // Todo assunto de thread do robô existe na rota.
  const temas=[...ler('../../thread_semanal.py').matchAll(/^        "produtos": "(\w+)"/gm)].map(m=>m[1]);
  assert.ok(temas.length>=2);
  for(const tema of temas)assert.equal((await pedir(tema)).status,200,tema);
});
