import assert from 'node:assert/strict';
import test from 'node:test';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync,readdirSync} from 'node:fs';
import {conferir,dadosDaPagina,respostaDaConferencia,resultadoDa} from '../functions/_conferir.js';
import {diaBrasilia} from '../functions/_caderno_precos.js';
import {garantirStats} from '../functions/_offer_stats.js';
import {handlePriceAlert} from '../functions/_price_alerts.js';
import {handleGroupMessage} from '../functions/_groups.js';
import {handleUpdate} from '../functions/_telegram_alerts.js';
import {adicionar} from '../functions/_webapp_api.js';
import {linkDoTexto,onRequestPost} from '../functions/api/conferir.js';
import {onRequestGet as pagina} from '../functions/conferir.js';

const DIA=86400,AGORA=Math.floor(Date.now()/1000);
const ler=c=>readFileSync(new URL(c,import.meta.url),'utf8');
const semRede=async()=>{throw new Error('sem rede');};

// Banco de verdade, criado pelo schema e por todas as migrações, na ordem.
async function banco(){
  const b=new DatabaseSync(':memory:');b.exec(ler('../schema.sql'));
  const DB={prepare(sql){let args=[];const st=()=>b.prepare(sql);return {
      bind(...a){args=a;return this;},async all(){return {results:st().all(...args)};},async first(){return st().get(...args)??null;},
      async run(){const r=st().run(...args);return {meta:{changes:Number(r.changes)}};}};},
    async batch(l){const r=[];for(const s of l) r.push(await s.all());return r;}};
  const migracoes=readdirSync(new URL('../migrations/',import.meta.url)).filter(n=>n.endsWith('.sql')).sort();
  for(const m of migracoes){
    if(m.startsWith('0046')) b.exec('CREATE TABLE IF NOT EXISTS offer_stats(offer_id TEXT PRIMARY KEY,dias INTEGER NOT NULL,minimo REAL,media REAL)');
    try{b.exec(ler(`../migrations/${m}`));}catch(e){if(!/duplicate column|already exists/.test(e.message)) throw new Error(`${m}: ${e.message}`);}
  }
  const oferta=(id,price,precos,extra={})=>{
    const o={title:`Produto ${id}`,original_price:null,discount:0,source:'Loja',image_url:'https://cf.shopee.com.br/a.jpg',url:'https://x.com',published_at:AGORA-40*DIA,last_seen_at:AGORA-600,availability:'active',...extra};
    const colunas=b.prepare('PRAGMA table_info(offers)').all().map(c=>c.name),dados={id,price,...o};
    for(const c of b.prepare('PRAGMA table_info(offers)').all()) if(c.notnull&&c.dflt_value===null&&!(c.name in dados)) dados[c.name]=/INT|REAL/.test(c.type)?0:'x';
    const uso=Object.keys(dados).filter(c=>colunas.includes(c));
    b.prepare(`INSERT INTO offers(${uso}) VALUES(${uso.map(()=>'?')})`).run(...uso.map(c=>dados[c]));
    precos.forEach((p,i)=>b.prepare('INSERT INTO offer_prices(offer_id,observed_on,price,observed_at) VALUES(?,?,?,?)')
      .run(id,diaBrasilia(AGORA-(precos.length-i)*DIA),p,AGORA-(precos.length-i)*DIA));
  };
  const caderno=(id,precos,anunciado=0)=>b.prepare('INSERT INTO caderno_precos(id,precos,anunciado,visto_em) VALUES(?,?,?,?)')
    .run(id,precos.map((p,i)=>`${diaBrasilia(AGORA-(precos.length-1-i)*DIA)}=${p}`).join(';'),anunciado,AGORA-3600);
  return {b,oferta,caderno,env:{DB}};
}
const SP='https://shopee.com.br/product/11/22',ML='https://www.mercadolivre.com.br/fone/p/MLB12345678',AMZ='https://www.amazon.com.br/dp/B0C1234567';
const cem=n=>Array(n).fill(100);

test('conferir: queda de verdade, preço de sempre com desconto anunciado, preço alto e pouco histórico',async()=>{
  const s=await banco();
  s.oferta('shopee_11_22',80,cem(20),{original_price:160,discount:50});
  s.oferta('shopee_11_23',100,cem(20),{original_price:200});
  s.oferta('shopee_11_24',130,cem(20));
  s.oferta('shopee_11_25',80,cem(3));
  const ver=async id=>{const r=await conferir(s.env,{link:`https://shopee.com.br/product/11/${id}`},AGORA,semRede);return [resultadoDa(r),respostaDaConferencia(r).text];};
  const [a,ta]=await ver(22),[b,tb]=await ver(23),[c,tc]=await ver(24),[d,td]=await ver(25),[e,te]=await ver(99);
  assert.deepEqual([a,b,c,d,e],['baixo','inflado','alto','formando','sem_historico']);
  assert.match(ta,/^🟢 <b>Preço baixo<\/b>: 20% abaixo do normal \(R\$ 100,00\), o menor em 20 dias anotados\n/);
  assert.match(ta,/Desconto anunciado: 50% · medido por nós: 20%/);
  assert.match(tb,/^🟡 <b>Preço normal<\/b>: o de costume é R\$ 100,00\n[\s\S]*anunciado: 50% · medido por nós: 0%/);
  assert.match(tc,/^🔴 <b>Preço alto<\/b>: 30% acima do normal/);assert.doesNotMatch(tc,/medido/);
  assert.match(td,/Anotamos 3 dias de preço/);
  assert.match(te,/Ainda não acompanhamos este produto[\s\S]*começa a anotar hoje/);
  for(const t of [ta,tb,tc,td,te]) assert.doesNotMatch(t,/undefined|null|NaN/);
});

test('conferir: junta caderno e catálogo; Amazon responde sem oferecer alerta',async()=>{
  const s=await banco();
  s.caderno('amazon_B0C1234567',[...cem(8),70],41);
  const r=await conferir(s.env,{link:AMZ},AGORA,semRede),t=respostaDaConferencia(r);
  assert.equal(resultadoDa(r),'baixo');
  assert.match(t.text,/30% abaixo[\s\S]*anunciado: 41% · medido por nós: 30%[\s\S]*A Amazon ainda não entra nos alertas/);
  assert.equal(t.markup,undefined);
  // Anúncio do vendedor sem histórico: vale o do catálogo da mesma página.
  s.caderno('mercadolivre_MLB12345678',[...cem(8),120]);
  const m=await conferir(s.env,{link:`${ML}?wid=MLB99999999`},AGORA,semRede);
  assert.deepEqual([m.id,resultadoDa(m),m.alerta],['MLB12345678','alto','ml_MLB99999999']);
});

test('conferir: leitura velha não vira "agora", e o preço que a pessoa vê resolve',async()=>{
  const s=await banco();
  s.oferta('mercadolivre_MLB12345678',90,cem(20),{last_seen_at:AGORA-5*DIA});
  const velho=await conferir(s.env,{link:ML},AGORA,semRede),t=respostaDaConferencia(velho).text;
  assert.equal(resultadoDa(velho),'antigo');
  assert.match(t,/Preço normal: R\$ 100,00[\s\S]*última leitura foi em[\s\S]*informe também o preço[^\n]*\/conferir link 199,90/);assert.doesNotMatch(t,/💰/);
  const visto=await conferir(s.env,{link:ML,precoVisto:79.9},AGORA,semRede),v=respostaDaConferencia(visto).text;
  assert.match(v,/20% abaixo[\s\S]*Você está vendo: R\$\s79,90[\s\S]*Preço informado por você/);
  s.b.exec("UPDATE offers SET availability='unavailable',last_seen_at=unixepoch()");
  const fora=await conferir(s.env,{link:ML},AGORA,semRede);
  assert.deepEqual([resultadoDa(fora),fora.linkLoja],['sem_estoque',null]);
});

test('conferir: Shopee lê o preço na hora e usa ele, não o do catálogo',async()=>{
  const s=await banco();s.oferta('shopee_11_22',100,cem(20),{original_price:200});
  const pedidos=[],fetcher=async(u,i)=>{pedidos.push(i.body);return Response.json({data:{productOfferV2:{nodes:[{shopId:11,itemId:22,productName:'Fone & Cia',priceMin:'75'}]}}});};
  const r=await conferir({...s.env,SHOPEE_APP_ID:'1',SHOPEE_SECRET:'2'},{link:SP},AGORA,fetcher),t=respostaDaConferencia(r);
  assert.deepEqual([r.preco,resultadoDa(r),pedidos.length],[75,'baixo',1]);
  assert.match(t.text,/<b>Fone &amp; Cia<\/b>/);assert.doesNotMatch(t.text,/anunciado/);
  assert.equal(t.markup.inline_keyboard[0][0].callback_data,'b:sp:11_22');
  assert.match(t.markup.inline_keyboard[1][0].url,/\/go\/shopee_11_22$/);
});

const mensagem=(text,chat={id:55,type:'private'})=>({message:{chat,from:{id:55},text}});
test('bot: /conferir no privado e no grupo não cria alerta; só totais ficam guardados',async()=>{
  const s=await banco();s.oferta('mercadolivre_MLB12345678',80,cem(20));
  const p=await handleUpdate(s.env,mensagem(`/conferir ${ML}`),AGORA);
  assert.match(p.text,/20% abaixo/);
  const g=await handleGroupMessage(s.env,mensagem(`/conferir@TaBaratoAlertaDePrecoBot ${ML} 100,00`,{id:-100123,type:'supergroup'}).message,AGORA,semRede);
  assert.match(g.text,/Preço normal/);
  assert.match(await handleUpdate(s.env,mensagem('/conferir'),AGORA),/Mande o link do produto junto/);
  assert.equal(s.b.prepare('SELECT COUNT(*) n FROM alerta_precos').get().n,0);
  assert.deepEqual(s.b.prepare('SELECT origem,resultado,quantidade q FROM conferencias ORDER BY origem').all().map(r=>Object.values(r)),[['bot','baixo',1],['grupo','medio',1]]);
});

test('bot: link colado cria o alerta com o veredito no topo e o histórico do caderno',async()=>{
  const s=await banco();s.oferta('mercadolivre_MLB12345678',80,[...cem(3),80]);s.caderno('mercadolivre_MLB12345678',[...cem(12),80]);
  const r=await handlePriceAlert(s.env,'55',ML,AGORA,semRede);
  assert.match(r.text,/^🟢 <b>Preço baixo: 20% abaixo do normal \(R\$ 100,00\)[^\n]*<\/b>\n\n✅ <b>Alerta criado!/);
  assert.equal(r.text.match(/Preço baixo/g).length,1);
  assert.equal(s.b.prepare('SELECT COUNT(DISTINCT date(lido_em-10800,\'unixepoch\')) n FROM monitor_leituras').get().n,13);
  // Dias com falha na anotação: conta os anotados. Preço baixo não vem com aviso de maquiado.
  s.caderno('mercadolivre_MLB55555555',[...Array(8).fill(80),...Array(20).fill(110),79]);
  const {precos}=s.b.prepare("SELECT precos FROM caderno_precos WHERE id='mercadolivre_MLB55555555'").get();
  s.b.prepare("UPDATE caderno_precos SET precos=? WHERE id='mercadolivre_MLB55555555'").run(precos.split(';').filter((_,i)=>i<12||i>14).join(';'));
  const c=await handlePriceAlert(s.env,'56','https://www.mercadolivre.com.br/x/p/MLB55555555',AGORA,semRede);
  assert.match(c.text,/^🟢 <b>Preço baixo[\s\S]*Em 26 dias anotados: menor R\$\s79,00/);assert.doesNotMatch(c.text,/maquiado/);
  // Amazon no mini app: explica, não parece erro.
  const a=await adicionar(s.env,'55',AMZ,AGORA,semRede);
  assert.deepEqual([a.erro,/A Amazon ainda não entra/.test(a.mensagem)],['nao_criado',true]);
});

const pedir=(corpo,cabecalhos={})=>new Request('https://canaltabarato.com.br/api/conferir',{method:'POST',body:JSON.stringify(corpo),
  headers:{'Content-Type':'application/json',Origin:'https://canaltabarato.com.br','User-Agent':'Mozilla/5.0 (iPhone)',...cabecalhos}});
test('api: responde só ao próprio site, com teto por dia, e não devolve nada além do necessário',async()=>{
  const s=await banco();s.oferta('mercadolivre_MLB12345678',80,cem(20),{original_price:160});
  const r=await onRequestPost({env:s.env,request:pedir({link:`Olha isso! ${ML}, corre`})}),d=await r.json();
  assert.equal(r.status,200);
  assert.deepEqual([d.tipo,d.titulo,d.preco,d.numeros.normal,d.medido],['baixo','Preço baixo',80,100,'🔎 Desconto anunciado: 50% · medido por nós: 20%']);
  assert.equal(d.links.alerta,'https://t.me/TaBaratoAlertaDePrecoBot?start=ml_MLB12345678');
  const status=async(c,h)=>(await onRequestPost({env:s.env,request:pedir(c,h)})).status;
  assert.equal(await status({link:ML},{Origin:'https://outro.com'}),403);
  assert.equal(await status({link:ML},{'User-Agent':'curl/8 bot'}),403);
  assert.equal(await status({link:'air fryer'}),400);
  assert.equal(await status({link:ML,preco:'abc'}),400);
  assert.equal((await (await onRequestPost({env:s.env,request:pedir({link:'https://example.com/x'})})).json()).tipo,'nao_reconhecido');
  const limite={...s.env,ABUSE_HASH_SECRET:'x'.repeat(32),FEEDBACK_RATE_LIMITER:{limit:async()=>({success:false})}};
  assert.equal((await onRequestPost({env:limite,request:pedir({link:ML})})).status,429);
  s.b.exec('UPDATE conferencias SET quantidade=3000');
  assert.equal(await status({link:ML}),503);
  assert.equal(linkDoTexto('http://s.shopee.com.br/abc).'),'https://s.shopee.com.br/abc');
});

test('página: abre sem consultar o banco, com o formulário e sem script embutido',async()=>{
  const t=await pagina().text();
  assert.match(t,/<h1>O desconto é de verdade\?<\/h1>/);assert.match(t,/src="\/conferir\.js\?v=/);assert.doesNotMatch(t,/style=|<script>[^<]/);
  assert.match(t,/for="check-link"/);assert.match(t,/for="check-price"/);
});

test('os selos dos cards usam o mesmo preço normal da conferência',async()=>{
  const s=await banco();s.oferta('shopee_11_22',94,[...cem(9),60,140]);
  await garantirStats(s.env.DB,AGORA);
  const r=await conferir(s.env,{link:SP},AGORA,semRede),linha=s.b.prepare("SELECT normal,dias_normal d FROM offer_stats WHERE offer_id='shopee_11_22'").get();
  assert.deepEqual([linha.normal,linha.d],[r.v.normal,r.v.dias]);
  assert.equal(dadosDaPagina(r,'Bot').tipo,'baixo');
});
