import assert from 'node:assert/strict';
import test from 'node:test';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync} from 'node:fs';
import {montarFila,onRequestGet,onRequestPost} from '../functions/api/fila-precos.js';
import {PAUSA_FILA_MS,relerAntigas} from '../../extensao/conferencia.js';

const AGORA=Math.floor(Date.now()/1000),DIA=86400,EXT='ext-'.padEnd(40,'y'),BOT='bot-'.padEnd(40,'x');
function site(){
  const b=new DatabaseSync(':memory:');
  b.exec(`CREATE TABLE offers(id TEXT PRIMARY KEY,price REAL,original_price REAL,discount REAL,rating REAL,sales INTEGER,destination TEXT,source TEXT,published_at INTEGER,
      last_checked_at INTEGER,last_seen_at INTEGER,availability TEXT DEFAULT 'active',refresh_failures INTEGER DEFAULT 0,price_changed_at INTEGER,payment_label TEXT);
    CREATE TABLE clicks(offer_id TEXT,clicked_at INTEGER);
    CREATE TABLE offer_prices(offer_id TEXT,observed_on TEXT,price REAL,observed_at INTEGER,PRIMARY KEY(offer_id,observed_on));`);
  const DB={prepare(sql){let args=[];const st=()=>b.prepare(sql);return {bind(...a){args=a;return this;},
    async all(){return {results:st().all(...args)};},async first(){return st().get(...args)??null;},async run(){return st().run(...args);}};},
    async batch(l){for(const s of l) await s.run();return [];}};
  const env={DB,ML_LIST_TOKEN:EXT,PUBLISH_TOKEN:BOT};
  const oferta=(id,{preco=100,de=200,dias=5,cliques=1,cliqueHa=2,destino,...extra}={})=>{
    const t=AGORA-dias*DIA,ml=id.startsWith('mercadolivre_');
    b.prepare('INSERT INTO offers(id,price,original_price,discount,destination,source,published_at,last_checked_at,last_seen_at,price_changed_at,availability,payment_label) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)')
      .run(id,preco,de,50,destino??(ml?`https://www.mercadolivre.com.br/p/${id.slice(13)}?matt_tool=1`:`https://www.amazon.com.br/dp/${id.slice(7)}`),
        extra.fonte??(ml?'Mercado Livre':'Amazon'),t,t,t,t,extra.situacao??'active',extra.rotulo??null);
    for(let i=0;i<cliques;i++) b.prepare('INSERT INTO clicks VALUES(?,?)').run(id,AGORA-cliqueHa*DIA);
  };
  const pedido=(token,corpo)=>({env,request:new Request('https://x/api/fila-precos',{method:corpo?'POST':'GET',headers:{Authorization:`Bearer ${token}`},...(corpo?{body:JSON.stringify(corpo)}:{})})});
  return {b,env,oferta,get:t=>onRequestGet(pedido(t)),post:(t,c)=>onRequestPost(pedido(t,c)),ler:id=>b.prepare('SELECT * FROM offers WHERE id=?').get(id)};
}
const am=n=>`amazon_B00000000${n}`,ml=n=>`mercadolivre_MLB100000${n}`;

test('fila: clicadas primeiro, só o que está há mais de 24 h sem leitura e tem página',async()=>{
  const s=site();
  s.oferta(am(1),{cliques:1});s.oferta(am(2),{cliques:9});s.oferta(am(3),{cliques:5});s.oferta(am(4),{cliques:3});
  s.oferta(am(5),{cliques:50,dias:0.5});               // lida hoje
  s.oferta(am(6),{cliques:0,dias:40});                 // ninguém clicou e já saiu das listas
  s.oferta(am(7),{cliques:50,cliqueHa:40,dias:40});    // clique antigo
  s.oferta(am(8),{cliques:50,situacao:'unavailable'});
  s.oferta(ml(1),{cliques:2});s.oferta(ml(2),{cliques:4});s.oferta(ml(3),{cliques:1});
  s.oferta(ml(4),{cliques:50,destino:'https://produto.mercadolivre.com.br/MLB-1'});   // sem página pelo código
  s.oferta('shopee_1_2',{cliques:50,fonte:'Shopee'});
  assert.deepEqual((await montarFila(s.env)).sort(),[am(1),am(2),am(3),am(4),ml(1),ml(2),ml(3)].sort());
  assert.equal((await montarFila(s.env))[0],am(2));
  assert.equal((await s.get(BOT)).status,401);
  assert.equal((await s.post(BOT,{tentados:[am(1)]})).status,401);
  assert.equal((await s.post(EXT,{leituras:[]})).status,400);
});

test('fila: 6 por loja, com vaga para a que falhou, as clicadas e as paradas que ninguém clicou',async()=>{
  const s=site();
  for(const n of [1,2,3,4]) s.oferta(am(n),{cliques:10-n});
  const parada=n=>`amazon_B00000001${n}`;
  for(const [n,dias] of [[0,20],[1,9],[2,8],[3,7],[4,6]]) s.oferta(parada(n),{cliques:0,dias});
  assert.deepEqual(await montarFila(s.env),[am(1),am(2),...[0,1,2,3].map(parada)]);
  s.oferta(am(7),{cliques:0,dias:3,situacao:'unverified'});
  assert.deepEqual(await montarFila(s.env),[am(7),am(1),am(2),...[0,1,2].map(parada)]);
  // As consultas novas usam o índice da fila, sem varrer o catálogo.
  s.b.exec(readFileSync(new URL('../migrations/0037_indice_fila.sql',import.meta.url),'utf8'));
  const sqls=[],preparar=s.env.DB.prepare;
  s.env.DB.prepare=sql=>{sqls.push(sql);return preparar(sql);};
  await montarFila(s.env);
  const novas=sqls.filter(q=>q.startsWith('SELECT o.id FROM offers o'));
  assert.equal(novas.length,3);
  for(const q of novas){
    const plano=s.b.prepare(`EXPLAIN QUERY PLAN ${q}`).all(...(q.includes('?1')?['Amazon',0,1]:[])).map(x=>x.detail).join(' | ');
    assert.match(plano,/SEARCH o USING INDEX idx_offers_fila/);
  }
});

test('leituras corrigem a oferta; duvidosa não mexe no preço e espera 3 dias; esgotada só sai na terceira',async()=>{
  const s=site();
  s.oferta(am(1),{preco:100,de:200});s.oferta(am(2),{preco:100,de:110});s.oferta(am(3),{preco:100});s.oferta(am(4),{preco:100});
  s.oferta(ml(1),{preco:100,de:200,rotulo:'Preço no Pix'});s.oferta(ml(2));
  const r=await (await s.post(EXT,{tentados:[am(1),am(2),am(3),am(4),ml(1),ml(2),'lixo'],leituras:[{id:am(1),preco:80,disponivel:true},{id:am(2),preco:120,disponivel:true},
    {id:am(3),preco:20,disponivel:true},{id:ml(1),preco:90,disponivel:true},{id:ml(2),disponivel:false},{id:am(9),preco:5,disponivel:true}]})).json();
  assert.deepEqual([r.tentados,r.gravadas],[6,4]);
  const v=id=>{const o=s.ler(id);return [o.price,o.original_price,o.discount];};
  assert.deepEqual(v(am(1)),[80,200,60]);
  assert.deepEqual(v(am(2)),[120,null,0]);          // subiu acima do "de"
  assert.deepEqual(v(am(3)),[100,200,50]);          // caiu 80%: duvidoso
  assert.ok(s.ler(am(3)).last_seen_at<AGORA-DIA);
  assert.deepEqual([...v(ml(1)),s.ler(ml(1)).payment_label],[90,200,55,'Preço no Pix']);
  assert.equal(s.ler(ml(2)).availability,'unverified');
  assert.equal(s.b.prepare('SELECT COUNT(*) n FROM offer_prices').get().n,3);
  assert.deepEqual(await montarFila(s.env),[]);     // nenhuma volta agora
  assert.deepEqual(await montarFila(s.env,AGORA+4*3600+60),[ml(2)]);   // a que falhou volta em 4 h
  const amanha=AGORA+DIA+60;
  assert.deepEqual((await montarFila(s.env,amanha)).sort(),[am(1),am(2),ml(1),ml(2)].sort());
  assert.equal((await montarFila(s.env,AGORA+3*DIA+60)).length,6);
  for(const status of ['unverified','unavailable']){
    await s.post(EXT,{tentados:[ml(2)],leituras:[{id:ml(2),disponivel:false}]});
    assert.equal(s.ler(ml(2)).availability,status);
  }
});

const pagina=(asin,preco)=>`<input type="hidden" id="ASIN" name="ASIN" value="${asin}"><input type="hidden" name="items[0.base][customerVisiblePrice][amount]" value="${preco}"><input id="buy-now-button">`;
function navegador(fila,inicial={}){
  const local={tokenSite:'t',...inicial},enviados=[];
  globalThis.chrome={storage:{local:{async get(){return structuredClone(local);},async set(v){Object.assign(local,v);}}}};
  const fetchImpl=async(url,init={})=>{assert.match(url,/\/api\/fila-precos$/);
    if(init.method==='POST'){enviados.push(JSON.parse(init.body));return new Response('{}',{status:201});}return new Response(JSON.stringify({fila}));};
  return {local,enviados,fetchImpl};
}
const mlVazio=async()=>({leituras:[],tentados:[],verificacao:false});

test('extensão: conta como tentada a página sem preço claro e ignora id estranho',async()=>{
  const n=navegador([am(1),am(2),'https://mal.example']);
  const r=await relerAntigas({pausa:0,fetchImpl:n.fetchImpl,lerMl:mlVazio,ler:async url=>url.endsWith('1')?pagina('B000000001','50.90'):'<p>sem preço</p>'});
  assert.deepEqual([r.ok,r.lidos,r.pedidos],[true,1,2]);
  assert.deepEqual(n.enviados,[{tentados:[am(1),am(2)],leituras:[{id:am(1),preco:50.9,disponivel:true}]}]);
  const vazia=navegador([]);
  assert.deepEqual([(await relerAntigas({fetchImpl:vazia.fetchImpl,lerMl:mlVazio})).pedidos,vazia.enviados.length],[0,0]);
});

test('extensão: verificação da loja para só esta fila por 24 h, e a outra loja continua',async()=>{
  const n=navegador([am(1),am(2),ml(1)]),lidas=[];
  const lerMl=async ids=>({leituras:ids.map(id=>({id,preco:10,disponivel:true})),tentados:ids,verificacao:false});
  const opcoes={pausa:0,fetchImpl:n.fetchImpl,lerMl,ler:async url=>{lidas.push(url);return 'validateCaptcha';}};
  const r=await relerAntigas(opcoes);
  assert.equal(r.ok,false);assert.match(r.erro,/Amazon.*24 h/);
  assert.ok(n.local.filaPausa.amazon>Date.now()+PAUSA_FILA_MS-60_000);
  assert.deepEqual(n.enviados[0].tentados,[ml(1)]);   // a que pediu verificação volta depois
  n.local.conferenciaAmazonAte=0;                     // as 2 h da pausa geral já passaram
  await relerAntigas(opcoes);
  assert.equal(lidas.length,1);
  assert.equal(n.enviados.length,2);
  n.local.filaPausa.mercadolivre=Date.now()+1000;
  assert.equal(await relerAntigas(opcoes),null);
});
