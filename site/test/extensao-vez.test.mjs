import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {DatabaseSync} from 'node:sqlite';
import {onRequestPost,limparComputador,VEZ_VALE_S} from '../functions/api/extensao-vez.js';
import {handleUpdate} from '../functions/_telegram_alerts.js';
import {daExtensao,dosComputadores} from '../public/admin-saude-contas.js';
import {minhaVez,textoDaVez,VEZ_MS} from '../../extensao/vez.js';

const MAC='11111111-1111-4111-8111-111111111111',PC='22222222-2222-4222-8222-222222222222';
function banco() {
  const db=new DatabaseSync(':memory:');db.exec(readFileSync(new URL('../migrations/0042_extensao_vez_e_inicios.sql',import.meta.url),'utf8'));
  const preparar=(sql,v=[])=>({bind:(...n)=>preparar(sql,n),run:async()=>db.prepare(sql).run(...v),first:async()=>db.prepare(sql).get(...v)??null,all:async()=>({results:db.prepare(sql).all(...v)})});
  return {db,prepare:preparar};
}
const pedir=async(DB,corpo,token='segredo')=>{
  const r=await onRequestPost({env:{DB,ML_LIST_TOKEN:'segredo'},request:new Request('https://site/api/extensao-vez',{method:'POST',headers:{Authorization:`Bearer ${token}`},body:JSON.stringify(corpo)})});
  return {status:r.status,...await r.json()};
};
const calar=(DB,s)=>DB.db.exec(`UPDATE extensao_vez SET visto_em=visto_em-${s}`);

test('só um computador lê; o outro assume quando ele some e não perde a vez quando volta',async()=>{
  const DB=banco();
  assert.equal((await pedir(DB,{id:MAC,nome:'Mac'},'errado')).status,401);
  assert.equal((await pedir(DB,{id:'x'})).status,400);
  assert.equal((await pedir(DB,{id:MAC,nome:'Mac'})).leitor,true);
  const espera=await pedir(DB,{id:PC,nome:'PC da sala'});
  assert.equal(espera.leitor,false);assert.equal(espera.nome,'Mac');
  calar(DB,VEZ_VALE_S-5);
  assert.equal((await pedir(DB,{id:PC,nome:'PC da sala'})).leitor,false);
  assert.equal((await pedir(DB,{id:MAC,nome:'Mac'})).leitor,true); // renovou
  calar(DB,VEZ_VALE_S+5);
  assert.equal((await pedir(DB,{id:PC,nome:'PC da sala'})).leitor,true);
  const volta=await pedir(DB,{id:MAC,nome:'Mac'});
  assert.equal(volta.leitor,false);assert.equal(volta.nome,'PC da sala');
  assert.equal((await pedir(DB,{id:MAC,nome:'Mac',assumir:true})).leitor,true);
  assert.equal((await pedir(DB,{id:PC,nome:'PC da sala'})).leitor,false);
  assert.equal(DB.db.prepare('SELECT COUNT(*) n FROM extensao_vez').get().n,1);
});

test('nome do computador vai limpo, e sem nome ganha um',()=>{
  assert.equal(limparComputador({id:MAC,nome:'<b>PC</b>  da   sala'}).nome,'bPCb da sala');
  assert.equal(limparComputador({id:MAC}).nome,'Computador 1111');
  assert.equal(limparComputador({id:MAC,nome:'x'.repeat(90)}).nome.length,30);
});

test('a extensão pergunta a cada 2 min e segue lendo se o site não responder',async()=>{
  const local={tokenSite:'t'.repeat(30)};let pedidos=0,resposta=()=>Response.json({leitor:false,nome:'PC'});
  globalThis.chrome={storage:{local:{async get(){return {...local};},async set(v){Object.assign(local,v);}}}};
  const fetchImpl=async(url,opcoes)=>{pedidos+=1;assert.match(url,/\/api\/extensao-vez$/);assert.match(JSON.parse(opcoes.body).id,/^[a-f0-9-]{36}$/);return resposta();};
  const agora=1_000_000_000;
  assert.equal(await minhaVez({agora,fetchImpl}),false);
  assert.equal(await minhaVez({agora:agora+VEZ_MS-1,fetchImpl}),false);assert.equal(pedidos,1);
  assert.match(textoDaVez(local.vez),/Em espera.*PC/);
  resposta=()=>new Response('fora',{status:500});
  assert.equal(await minhaVez({agora:agora+VEZ_MS,fetchImpl}),false); // vale a última resposta
  delete local.vez;
  assert.equal(await minhaVez({agora,fetchImpl}),true);
  resposta=()=>Response.json({leitor:true,nome:'Mac'});
  assert.equal(await minhaVez({agora,assumir:true,fetchImpl}),true);
  assert.match(textoDaVez(local.vez),/está lendo/);
  delete local.vez;delete local.tokenSite;
  assert.equal(await minhaVez({agora,fetchImpl}),true);assert.equal(pedidos,4);
});

test('toda leitura automática passa pela vez; os botões, não',()=>{
  const fundo=readFileSync(new URL('../../extensao/fundo.js',import.meta.url),'utf8');
  assert.match(fundo,/ROTINAS\[alarme\.name\] && await minhaVez\(\)/);
  assert.match(fundo,/if \(!await minhaVez\(\)\) return;\s+if \(ml\.eDoMercadoLivre/);
  assert.equal((fundo.match(/minhaVez\(\)/g)||[]).length,2);
});

test('a Saúde mostra quem lê e quem está de reserva',()=>{
  const agora=1_800_000_000,dados=[{nome:'PC da sala',visto_em:agora-60,desde:agora-7200},{nome:'Mac',visto_em:agora-90,desde:null},{nome:'Velho',visto_em:agora-200000,desde:null}];
  assert.deepEqual(dosComputadores(dados,agora).map(i=>[i.nome,i.estado,i.valor]),[['PC da sala','ok','Lendo as lojas'],['Mac','info','De reserva']]);
  assert.equal(dosComputadores([{nome:'Mac',visto_em:agora-3600,desde:agora-9999}],agora)[0].valor,'Parou de ler');
  assert.equal(daExtensao([{tipo:'lista',ultimo_ok:agora-60}],agora,dados).length,3);
  assert.equal(daExtensao([{tipo:'lista',ultimo_ok:agora-60}],agora).length,1);
});

test('o bot de alertas conta de qual convite a pessoa veio, sem guardar quem foi',async()=>{
  const DB=banco(),enviar=texto=>handleUpdate({DB},{message:{chat:{id:7,type:'private'},text:texto}});
  try{await enviar('/start bluesky');await enviar('/start bluesky');await enviar('/start inventado');}catch{/* outras tabelas não existem aqui */}
  assert.deepEqual(DB.db.prepare('SELECT origem,total FROM alerta_inicios').all().map(l=>({...l})),[{origem:'bluesky',total:2}]);
});
