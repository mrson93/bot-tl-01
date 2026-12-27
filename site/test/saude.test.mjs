import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {DatabaseSync} from 'node:sqlite';
import test from 'node:test';
import {onRequestGet as pagina,paginaSaude} from '../functions/admin/saude.js';
import {onRequestGet as ler} from '../functions/api/admin/saude.js';
import {onRequestPost as gravar} from '../functions/api/saude.js';
import {avaliar,abertoHa,daAgenda,daExtensao,dasLojas,doBanco,doBot,dosCanais,duracao,geral,motivos} from '../public/admin-saude-contas.js';

const AGORA=Date.parse('2026-12-27T18:20:00Z')/1000,H=3600; // 15h20 em Brasília
const base64Url=valor=>Buffer.from(valor).toString('base64url');
async function acesso() {
  const {privateKey,publicKey}=await crypto.subtle.generateKey({name:'RSASSA-PKCS1-v1_5',modulusLength:2048,publicExponent:new Uint8Array([1,0,1]),hash:'SHA-256'},true,['sign','verify']);
  const jwk=await crypto.subtle.exportKey('jwk',publicKey);jwk.kid='teste-saude';
  const agora=Math.floor(Date.now()/1000),corpo=`${base64Url(JSON.stringify({alg:'RS256',kid:'teste-saude'}))}.${base64Url(JSON.stringify({iss:'https://saude.cloudflareaccess.com',aud:['aud'],email:'editor@example.com',nbf:agora-10,exp:agora+300}))}`;
  const assinatura=await crypto.subtle.sign('RSASSA-PKCS1-v1_5',privateKey,new TextEncoder().encode(corpo));
  return {jwk,token:`${corpo}.${Buffer.from(assinatura).toString('base64url')}`,env:{CF_ACCESS_TEAM_DOMAIN:'saude.cloudflareaccess.com',CF_ACCESS_AUD:'aud',ADMIN_EMAILS:'editor@example.com'}};
}
function banco() {
  const db=new DatabaseSync(':memory:');db.exec(readFileSync(new URL('../migrations/0039_saude_bot.sql',import.meta.url),'utf8'));
  const preparar=(sql,valores=[])=>({bind:(...v)=>preparar(sql,v),all:async()=>({results:db.prepare(sql).all(...valores)}),run:async()=>db.prepare(sql).run(...valores)});
  return {db,prepare:preparar};
}
const enviar=(DB,corpo,token='segredo')=>gravar({env:{DB,PUBLISH_TOKEN:'segredo'},request:new Request('https://site/api/saude',{method:'POST',headers:{Authorization:`Bearer ${token}`},body:JSON.stringify(corpo)})});

const bot=(extra={})=>({gerado_em:AGORA-600,horario:[6,0],proxima:AGORA+300,turno:{nome:'tarde',feitas:12,cota:30},limite_falhas:3,
  horas:Array.from({length:24},(_,i)=>[AGORA-(23-i)*H,3,2]),
  lojas:[{nome:'Shopee',leituras:70,falhas:{},fora_desde:null,com_ofertas_em:AGORA-600}],
  canais:[{nome:'Telegram',enviados:80,falhas:0,seguidas:0,ultimo_em:AGORA-600,erro:null}],
  rejeicoes:[['repetida',300],['algo_novo',2]],fila_bluesky:4,listas:[],agenda:[],...extra});

test('só o bot grava, e fica só o último retrato',async()=>{
  const DB=banco();
  assert.equal((await enviar(DB,{dados:bot()},'errado')).status,401);
  assert.equal((await enviar(DB,{dados:[]})).status,400);
  assert.equal((await enviar(DB,{dados:{sem:'hora'}})).status,400);
  assert.equal((await enviar(DB,{dados:bot({lixo:'x'.repeat(40000)})})).status,413);
  assert.equal((await enviar(DB,{dados:bot()})).status,200);
  assert.equal((await enviar(DB,{dados:bot({fila_bluesky:9})})).status,200);
  const linhas=DB.db.prepare('SELECT id,dados FROM saude_bot').all();
  assert.equal(linhas.length,1);assert.equal(JSON.parse(linhas[0].dados).fila_bluesky,9);
});

test('página e dados só para o dono; tabela que falta não derruba o resto',async()=>{
  const {jwk,token,env}=await acesso(),DB=banco(),antigo=globalThis.fetch;
  globalThis.fetch=async()=>Response.json({keys:[jwk]});
  try{
    const sem=new Request('https://site/admin/saude'),com=url=>new Request(url,{headers:{'Cf-Access-Jwt-Assertion':token}});
    assert.equal((await ler({request:sem,env:{...env,DB}})).status,401);
    assert.notEqual((await pagina({request:sem,env})).status,200);
    const tela=await pagina({request:com('https://site/admin/saude'),env});
    assert.equal(tela.status,200);assert.match(tela.headers.get('X-Robots-Tag'),/noindex/);
    await enviar(DB,{dados:bot()});
    DB.db.exec(`INSERT INTO uso_d1 VALUES('2026-12-26',100,1),('2026-12-27',200,2)`);
    const dados=await (await ler({request:com('https://site/api/admin/saude'),env:{...env,DB}})).json();
    assert.equal(dados.bot.fila_bluesky,4);assert.deepEqual(dados.banco.map(d=>d.dia),['2026-12-26','2026-12-27']);
    assert.deepEqual(dados.extensao,[]);assert.equal(dados.monitor_fila,null);
  }finally{globalThis.fetch=antigo;}
});

test('a tela tem um lugar para cada grupo e não aceita HTML no e-mail',()=>{
  const tela=paginaSaude('<b>x</b>');
  for(const grupo of Object.keys(avaliar({agora:AGORA,bot:null}))) assert.ok(tela.includes(`id="s-${grupo}"`),grupo);
  assert.ok(!tela.includes('<b>x</b>'));assert.match(tela,/aria-current="page"[^>]*>Saúde/);
});

test('rodada atrasada: atenção em 45 min, problema em 90, e a madrugada não conta',()=>{
  const estado=(idade,agora=AGORA)=>doBot(bot({gerado_em:agora-idade}),agora)[0].estado;
  assert.equal(estado(20*60),'ok');assert.equal(estado(50*60),'atencao');assert.equal(estado(2*H),'parado');
  assert.equal(estado(2*H,Date.parse('2026-12-27T06:00:00Z')/1000),'info'); // 3h da manhã
  assert.equal(estado(5*H,Date.parse('2026-12-27T09:10:00Z')/1000),'ok');   // 6h10: acabou de abrir
  assert.equal(abertoHa(Date.parse('2026-12-27T03:30:00Z')/1000,[6,0]),18*60+30); // 0h30 ainda é do dia
  assert.equal(doBot(null,AGORA)[0].estado,'info');
});

test('lojas: fora do ar, sem ofertas e falhando',()=>{
  const loja=extra=>dasLojas(bot({lojas:[{nome:'Shopee',leituras:10,falhas:{},fora_desde:null,com_ofertas_em:AGORA,...extra}]}),AGORA)[0];
  assert.equal(loja({}).estado,'ok');
  assert.equal(loja({fora_desde:AGORA-3*H}).estado,'parado');
  assert.equal(loja({com_ofertas_em:AGORA-13*H}).estado,'atencao');
  assert.equal(loja({leituras:1,falhas:{bloqueio:5}}).estado,'atencao');assert.match(loja({leituras:1,falhas:{bloqueio:5}}).detalhe,/a loja recusou \(5\)/);
  assert.equal(loja({leituras:0}).estado,'info');
});

test('canais: falhas seguidas são problema; falha solta não assusta',()=>{
  const canal=extra=>dosCanais(bot({canais:[{nome:'X',enviados:40,falhas:0,seguidas:0,ultimo_em:AGORA-60,erro:'limite',...extra}]}),AGORA)[0];
  assert.equal(canal({}).estado,'ok');assert.equal(canal({falhas:1}).estado,'ok');assert.doesNotMatch(canal({falhas:1}).detalhe,/limite/);
  assert.equal(canal({falhas:20}).estado,'atencao');assert.equal(canal({seguidas:3}).estado,'parado');assert.match(canal({seguidas:3}).detalhe,/limite/);
  assert.equal(canal({enviados:0}).estado,'info');
});

test('extensão: Mac dormindo e erro aparecem com motivo',()=>{
  const ver=linha=>daExtensao([{tipo:'lista',ultimo_ok:AGORA-300,ultimo_erro_em:0,ultimo_erro:'',...linha}],AGORA)[0];
  assert.equal(ver({}).estado,'ok');assert.equal(ver({ultimo_ok:AGORA-H}).estado,'atencao');assert.match(ver({ultimo_ok:AGORA-H}).detalhe,/computador pode ter dormido/);assert.equal(ver({ultimo_ok:AGORA-H}).valor,'Sem ler há 60 min');
  assert.equal(ver({ultimo_ok:AGORA-4*H,ultimo_erro_em:AGORA-60,ultimo_erro:'verificação'}).estado,'parado');
  assert.match(ver({ultimo_ok:AGORA-4*H,ultimo_erro_em:AGORA-60,ultimo_erro:'verificação'}).detalhe,/verificação/);
  assert.equal(daExtensao([],AGORA)[0].estado,'info');
});

test('banco: faixas da cota, sem medição e alertas de preço',()=>{
  const uso=lidas=>doBanco({banco:[{dia:'2026-12-27',lidas,medido_em:AGORA-60}]},AGORA)[0];
  assert.equal(uso(1e6).estado,'ok');assert.equal(uso(1e6).valor,'20% do limite');assert.equal(uso(3.6e6).estado,'atencao');assert.equal(uso(4.8e6).estado,'parado');
  assert.match(doBanco({banco:[{dia:'2026-12-26',lidas:1,medido_em:1}]},AGORA)[0].detalhe,/CF_ANALYTICS_TOKEN/);
  const monitor=h=>doBanco({banco:[],monitor_em:AGORA-h*H},AGORA)[1].estado;
  assert.deepEqual([monitor(1),monitor(6),monitor(13)],['ok','atencao','parado']);
});

test('agenda: feito, por vir, na próxima rodada e perdido',()=>{
  const agenda=[['12:00',true],['20:00',false],['15:00',false],['13:30',false]].map(([hora,feito])=>({hora,nome:hora,feito}));
  assert.deepEqual(daAgenda(bot({agenda}),AGORA).map(i=>[i.estado,i.valor]),[['ok','Feito'],['info','Às 20h'],['info','Na próxima rodada'],['atencao','Não saiu']]);
  // Retrato de ontem não vale como feito hoje.
  assert.equal(daAgenda(bot({agenda:[agenda[0]],gerado_em:AGORA-24*H}),AGORA)[0].estado,'atencao');
});

test('o topo resume o pior estado e os motivos ganham nome',()=>{
  const dados={agora:AGORA,bot:bot(),extensao:[],banco:[]};
  assert.deepEqual(geral(avaliar(dados)),{estado:'ok',titulo:'Tudo funcionando',itens:[]});
  const ruim=geral(avaliar({...dados,bot:bot({gerado_em:AGORA-3*H,canais:[{nome:'X',enviados:10,falhas:9,seguidas:0,ultimo_em:AGORA,erro:''}]})}));
  assert.equal(ruim.estado,'parado');assert.equal(ruim.titulo,'1 problema e 1 ponto de atenção');assert.equal(ruim.itens.length,2);
  assert.deepEqual(motivos(bot()).map(m=>m.nome),['Já postada','algo novo']);
  assert.equal(duracao(30),'agora há pouco');assert.equal(duracao(3*H),'há 3 h');assert.equal(duracao(72*H),'há 3 dias');
});
