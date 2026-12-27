import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {DatabaseSync} from 'node:sqlite';
import test from 'node:test';
import {onRequestGet as pagina,paginaRelatorio} from '../functions/admin.js';
import {onRequestGet as ler} from '../functions/api/admin/relatorio.js';
import {limpar,onRequestPost as gravar} from '../functions/api/relatorio.js';
import {cliques,comissao,escala,janela,media,periodoAnterior,pontos,porHorario,porLoja,porRede,ranking,total,vendas} from '../public/admin-painel-contas.js';

const base64Url=valor=>Buffer.from(valor).toString('base64url');
async function acesso() {
  const {privateKey,publicKey}=await crypto.subtle.generateKey({name:'RSASSA-PKCS1-v1_5',modulusLength:2048,publicExponent:new Uint8Array([1,0,1]),hash:'SHA-256'},true,['sign','verify']);
  const jwk=await crypto.subtle.exportKey('jwk',publicKey);jwk.kid='teste';
  const agora=Math.floor(Date.now()/1000),corpo=`${base64Url(JSON.stringify({alg:'RS256',kid:'teste'}))}.${base64Url(JSON.stringify({iss:'https://equipe.cloudflareaccess.com',aud:['aud'],email:'editor@example.com',nbf:agora-10,exp:agora+300}))}`;
  const assinatura=await crypto.subtle.sign('RSASSA-PKCS1-v1_5',privateKey,new TextEncoder().encode(corpo));
  return {jwk,token:`${corpo}.${Buffer.from(assinatura).toString('base64url')}`,env:{CF_ACCESS_TEAM_DOMAIN:'equipe.cloudflareaccess.com',CF_ACCESS_AUD:'aud',ADMIN_EMAILS:'editor@example.com'}};
}
function banco() {
  const db=new DatabaseSync(':memory:');db.exec(readFileSync(new URL('../migrations/0038_relatorio_diario.sql',import.meta.url),'utf8'));
  const preparar=(sql,valores=[])=>({bind:(...v)=>preparar(sql,v),executar:()=>{const s=db.prepare(sql);return /^\s*select/i.test(sql)?{results:s.all(...valores)}:{changes:Number(s.run(...valores).changes)};}});
  return {db,prepare:preparar,batch:async lista=>lista.map(item=>item.executar())};
}
const enviar=(DB,dias,token='segredo')=>gravar({env:{DB,PUBLISH_TOKEN:'segredo'},request:new Request('https://site/api/relatorio',{method:'POST',headers:{Authorization:`Bearer ${token}`},body:JSON.stringify({dias})})});

const dia=(data,extra={})=>({data,visitas:100,cliques:{total:10,lojas:{Shopee:6,Amazon:4},redes:{Telegram:7,Site:3}},
  posts:{total:20,falhas:1,lojas:{Shopee:15,Amazon:5},redes:{Telegram:20,X:10}},horas:{9:[10,2],10:[10,1]},origens:{x:5,google:9},
  vendas:{Shopee:{validas:2,canceladas:1,comissao:{BRL:3.5},redes:{Telegram:{validas:2,comissao:{BRL:3.5}}}},AliExpress:null},
  mais_clicados:[['Panela','Shopee',3]],...extra});

test('gravar exige o token do bot e datas reais',async()=>{
  const DB=banco();
  assert.equal((await enviar(DB,[{data:'2026-12-26',dados:{}}],'errado')).status,401);
  for(const dias of [[],[{data:'2026-02-31',dados:{}}],[{data:"26/12'",dados:{}}],[{data:'2026-12-26',dados:[]}]]) assert.equal((await enviar(DB,dias)).status,400);
});

test('reenvio atualiza o dia, e o histórico não apaga o texto',async()=>{
  const DB=banco();
  await enviar(DB,[{data:'2026-12-26',dados:{visitas:1},texto:'completo'}]);
  DB.db.exec('UPDATE relatorio_diario SET atualizado_em=1');
  await enviar(DB,[{data:'2026-12-26',dados:{visitas:1}}]);
  assert.equal(DB.db.prepare('SELECT atualizado_em FROM relatorio_diario').get().atualizado_em,1);  // igual: não grava
  await enviar(DB,[{data:'2026-12-26',dados:{visitas:2}}]);
  assert.deepEqual({...DB.db.prepare('SELECT dados,texto FROM relatorio_diario').get()},{dados:'{"visitas":2}',texto:'completo'});
});

test('limpar deixa só dados simples',()=>{
  assert.deepEqual(limpar({a:Infinity,b:'x'.repeat(500),c:[1,{d:true}]}),{a:null,b:'x'.repeat(200),c:[1,{d:true}]});
});

test('página e leitura só com login do Access',async()=>{
  const DB=banco(),{jwk,token,env}=await acesso(),pedido=(url,com=true)=>new Request(url,com?{headers:{'Cf-Access-Jwt-Assertion':token}}:{});
  await enviar(DB,[{data:'2026-12-25',dados:{visitas:1},texto:'antigo'},{data:'2026-12-26',dados:{visitas:2},texto:'novo'}]);
  assert.equal((await ler({request:pedido('https://site/api/admin/relatorio',false),env:{DB,...env}})).status,401);
  assert.equal((await pagina({request:pedido('https://site/admin',false),env})).status,401);
  const antes=globalThis.fetch;globalThis.fetch=async()=>Response.json({keys:[jwk]});
  try {
    const dados=await (await ler({request:pedido('https://site/api/admin/relatorio'),env:{DB,...env}})).json();
    assert.deepEqual(dados.dias.map(d=>[d.data,d.visitas]),[['2026-12-25',1],['2026-12-26',2]]);
    assert.deepEqual(dados.relatorio,{data:'2026-12-26',texto:'novo'});
    const vazio={batch:async()=>{throw new Error('D1_ERROR: no such table: relatorio_diario');},prepare:()=>({bind(){return this;}})};
    assert.deepEqual((await (await ler({request:pedido('https://site/api/admin/relatorio'),env:{DB:vazio,...env}})).json()).dias,[]);
    const html=await pagina({request:pedido('https://site/admin'),env});
    assert.equal(html.headers.get('Cache-Control'),'no-store');assert.match(html.headers.get('X-Robots-Tag'),/noindex/);
    const antigo=await pagina({request:pedido('https://site/admin?post=guia'),env});
    assert.deepEqual([antigo.status,antigo.headers.get('Location')],[302,'/admin/blog?post=guia']);
  } finally {globalThis.fetch=antes;}
});

test('a página não usa estilo nem script embutido (a política de segurança bloqueia)',()=>{
  const html=paginaRelatorio('<b>@x');
  assert.doesNotMatch(html,/ style=|<style|<script>| on[a-z]+=/);assert.match(html,/&lt;b&gt;@x/);
  const js=readFileSync(new URL('../public/admin-painel.js',import.meta.url),'utf8');
  assert.doesNotMatch(js,/innerHTML|insertAdjacentHTML/);
  for(const [,id] of js.matchAll(/byId\('([^']+)'\)/g)) assert.match(html,new RegExp(`id="${id}"`),id);
});

test('período, dias sem relatório e comparação',()=>{
  const dias=[dia('2026-12-24'),dia('2026-12-26')],atual=janela(dias,3,'2026-12-26');
  assert.deepEqual(atual.map(i=>[i.data,Boolean(i.dia)]),[['2026-12-24',true],['2026-12-25',false],['2026-12-26',true]]);
  assert.equal(total(atual,cliques),20);
  assert.equal(total(janela(dias,1,'2026-12-25'),cliques),null);           // sem dado não vira zero
  assert.equal(periodoAnterior(dias,3,'2026-12-26'),null);
  assert.equal(periodoAnterior([dia('2026-12-25'),dia('2026-12-26')],1,'2026-12-26').length,1);
  assert.deepEqual(pontos(atual,[cliques]).map(p=>p.valores[0]),[10,null,10]);
  assert.equal(media(atual,cliques),10);assert.equal(media(janela(dias,1,'2026-12-25'),cliques),null);
  const semana=['2026-12-20','2026-12-21','2026-12-22','2026-12-23','2026-12-24','2026-12-26'].map(data=>dia(data));
  const semanas=pontos(janela([dia('2026-12-18'),...semana],84,'2026-12-26'),[cliques]);
  assert.equal(semanas.length,12);assert.deepEqual([semanas[11].de,semanas[11].ate,semanas[11].valores[0]],['2026-12-20','2026-12-26',60]);
  assert.equal(semanas[10].valores[0],null);                                // só 1 dia: semana incompleta
});

test('contas por loja, rede, horário e produto',()=>{
  const itens=janela([dia('2026-12-25'),dia('2026-12-26')],2,'2026-12-26');
  assert.equal(vendas(itens[0].dia),2);assert.equal(comissao(itens[0].dia,'AliExpress','USD'),null);
  const lojas=Object.fromEntries(porLoja(itens).map(l=>[l.nome,l]));
  assert.deepEqual([lojas.Shopee.posts,lojas.Shopee.cliques,lojas.Shopee.taxa,lojas.Shopee.vendas,lojas.Shopee.reais],[30,12,40,4,7]);
  assert.deepEqual([lojas.Amazon.vendas,lojas.AliExpress.vendas],[null,null]);   // não informam: traço, não zero
  const redes=Object.fromEntries(porRede(itens).map(r=>[r.nome,r]));
  assert.deepEqual([redes.Telegram.cliques,redes.Telegram.vendas,redes.X.visitas,redes.Site.taxa],[14,4,10,null]);
  const horario=porHorario(itens);
  assert.deepEqual([horario.dias,horario.faixas[1]],[2,{nome:'09–12h',posts:40,cliques:6,taxa:15}]);
  assert.deepEqual(ranking(itens,'mais_clicados'),[{nome:'Panela',loja:'Shopee',quantidade:6}]);
  assert.deepEqual([escala(7),escala(0),escala(3.2,4,false).at(-1)],[[0,2,4,6,8],[0,1],4]);
});
