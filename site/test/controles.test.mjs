import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {DatabaseSync} from 'node:sqlite';
import test from 'node:test';
import {onRequestGet as pagina,paginaControles} from '../functions/admin/controles.js';
import {onRequestGet as ler,onRequestPost as pedir} from '../functions/api/admin/controles.js';
import {montarEstado} from '../../telegram-control/src/controles.js';
import {dica,mostrar,mudancas,normalizar,pedido,problema,problemasGerais} from '../public/admin-controles-contas.js';

const MODOS={normal:{label:'Normal',detail:'15 min'},pausado:{label:'Pausado',detail:'parado'},economico:{label:'Econômico',detail:'30 min'}};
const estado=()=>montarEstado({BOT_MODE:'normal',MAX_POSTS_POR_DIA:'60',HORAS_PICO:'18,19',SHOPEE_VIP_DIAS:'0,2'},MODOS);
const base64Url=valor=>Buffer.from(valor).toString('base64url');
const chaves=await crypto.subtle.generateKey({name:'RSASSA-PKCS1-v1_5',modulusLength:2048,publicExponent:new Uint8Array([1,0,1]),hash:'SHA-256'},true,['sign','verify']);
const jwk={...await crypto.subtle.exportKey('jwk',chaves.publicKey),kid:'teste-controles'};
const ENV={CF_ACCESS_TEAM_DOMAIN:'controles.cloudflareaccess.com',CF_ACCESS_AUD:'aud',ADMIN_EMAILS:'editor@example.com'};
async function token(haSegundos=60,email='editor@example.com') {
  const agora=Math.floor(Date.now()/1000),corpo=`${base64Url(JSON.stringify({alg:'RS256',kid:jwk.kid}))}.${base64Url(JSON.stringify({iss:`https://${ENV.CF_ACCESS_TEAM_DOMAIN}`,aud:['aud'],email,iat:agora-haSegundos,nbf:agora-haSegundos,exp:agora+300}))}`;
  return `${corpo}.${Buffer.from(await crypto.subtle.sign('RSASSA-PKCS1-v1_5',chaves.privateKey,new TextEncoder().encode(corpo))).toString('base64url')}`;
}
function banco() {
  const db=new DatabaseSync(':memory:');db.exec(readFileSync(new URL('../migrations/0040_controles.sql',import.meta.url),'utf8'));
  const preparar=(sql,v=[])=>({bind:(...x)=>preparar(sql,x),first:async()=>db.prepare(sql).get(...v)??null,run:async()=>db.prepare(sql).run(...v)});
  db.prepare('INSERT INTO controle_estado VALUES(1,?,1)').run(JSON.stringify(estado()));
  return {db,prepare:preparar};
}
async function comRede(acao) {const antigo=globalThis.fetch;globalThis.fetch=async()=>Response.json({keys:[jwk]});try{await acao();}finally{globalThis.fetch=antigo;}}
const SITE='https://canaltabarato.com.br',certo={itens:{MAX_POSTS_POR_DIA:'50'},antes:{MAX_POSTS_POR_DIA:'60'}};
async function enviar(DB,corpo=certo,{jwt,origem=SITE,tipo='application/json'}={}) {
  const headers={'Content-Type':tipo,'Cf-Access-Jwt-Assertion':jwt??await token()};if(origem) headers.Origin=origem;
  return pedir({env:{...ENV,DB},request:new Request(`${SITE}/api/admin/controles`,{method:'POST',headers,body:JSON.stringify(corpo)})});
}

test('pedido certo é gravado, e só um por vez',()=>comRede(async()=>{
  const DB=banco(),resposta=await enviar(DB);
  assert.equal(resposta.status,200);assert.deepEqual(await resposta.json(),{id:1});
  assert.equal((await enviar(DB)).status,409);
  DB.db.exec("UPDATE controle_pedidos SET estado='feito'");
  assert.equal((await enviar(DB)).status,200);
}));

test('sem login, com outro e-mail, de outro site ou com login antigo, nada é gravado',()=>comRede(async()=>{
  const DB=banco(),status=async opcoes=>(await enviar(DB,certo,opcoes)).status;
  assert.equal(await status({jwt:''}),401);
  assert.equal(await status({jwt:await token(60,'intruso@example.com')}),401);
  assert.equal(await status({origem:'https://site-ruim.example'}),403);assert.equal(await status({origem:''}),403);
  assert.equal(await status({tipo:'text/plain'}),415);
  const antigo=await enviar(DB,certo,{jwt:await token(3700)});assert.equal(antigo.status,403);assert.equal((await antigo.json()).error,'login_antigo');
  assert.equal(DB.db.prepare('SELECT COUNT(*) n FROM controle_pedidos').get().n,0);
}));

test('só chaves da lista, com valor curto e o valor que ele viu',()=>comRede(async()=>{
  const DB=banco();
  for(const ruim of [{},{itens:{GITHUB_TOKEN:'x'},antes:{GITHUB_TOKEN:''}},{itens:{MAX_POSTS_POR_DIA:50},antes:{MAX_POSTS_POR_DIA:'60'}},{itens:{MAX_POSTS_POR_DIA:'50'},antes:{BOT_MODE:'normal'}},
    {itens:{MAX_POSTS_POR_DIA:'5'.repeat(121)},antes:{MAX_POSTS_POR_DIA:'60'}},{itens:[],antes:[]}]) assert.equal((await enviar(DB,ruim)).status,400,JSON.stringify(ruim).slice(0,60));
}));

test('leitura: valores, último pedido e se o login ainda serve para alterar',()=>comRede(async()=>{
  const DB=banco(),ver=async(jwt)=>ler({env:{...ENV,DB},request:new Request(`${SITE}/api/admin/controles`,{headers:jwt?{'Cf-Access-Jwt-Assertion':jwt}:{}})});
  assert.equal((await ver()).status,401);
  await enviar(DB);const dados=await (await ver(await token(4000))).json();
  assert.equal(dados.pedido.estado,'pendente');assert.equal(dados.login.recente,false);assert.equal(dados.estado.modo.valor,'normal');
  const tela=await pagina({env:ENV,request:new Request(`${SITE}/admin/controles`,{headers:{'Cf-Access-Jwt-Assertion':await token()}})});
  assert.equal(tela.status,200);assert.match(tela.headers.get('X-Robots-Tag'),/noindex/);
  assert.notEqual((await pagina({env:ENV,request:new Request(`${SITE}/admin/controles`)})).status,200);
  assert.ok(!paginaControles('<i>').includes('<i>'));
}));

test('a tela mostra De e Para e avisa antes de enviar',()=>{
  const e=estado(),a=chave=>e.ajustes.find(x=>x.chave===chave);
  const lista=mudancas(e,{MAX_POSTS_POR_DIA:'50',BOT_MODE:'pausado',HORAS_PICO:'18,19'});
  assert.deepEqual(lista.map(m=>[m.nome,m.de,m.para]),[['Ritmo do bot','Normal','Pausado'],['Limite diário de ofertas','60','50']]);
  assert.deepEqual(pedido(lista),{itens:{BOT_MODE:'pausado',MAX_POSTS_POR_DIA:'50'},antes:{BOT_MODE:'normal',MAX_POSTS_POR_DIA:'60'}});
  assert.equal(problema(a('MAX_POSTS_POR_DIA'),'999'),'O máximo é 150.');assert.equal(problema(a('MAX_POSTS_POR_DIA'),''),'Digite um número.');
  assert.equal(problema(a('MIN_GANHO'),'2.5'),'');assert.equal(problema(a('HORAS_PICO'),''),'Escolha pelo menos uma hora.');
  assert.equal(normalizar(a('MIN_GANHO'),'2,50'),'2.5');assert.equal(normalizar(a('HORAS_PICO'),[20,8,20]),'8,20');assert.equal(normalizar(a('AMAZON_ATIVA'),true),'true');
  assert.equal(mostrar(a('SHOPEE_VIP_DIAS'),'0,2'),'seg, qua');
  assert.equal(dica(a('SHOPEE_VIP_DIAS')),'Toque nos dias.');assert.equal(dica(a('CUPOM_RESUMO_HORAS')),'Toque nas horas (até 12). Em cada horário, o resumo sai uma vez se houver cupom ativo.');
  assert.match(problemasGerais(e,{PERCENTUAL_SHOPEE:'40'})[0],/somam 110%/);assert.deepEqual(problemasGerais(e,{MAX_POSTS_POR_DIA:'50'}),[]);
  assert.match(problemasGerais(e,{SHOPEE_ATIVA:'false',ALIEXPRESS_ATIVA:'false',MERCADOLIVRE_ATIVA:'false'})[0],/uma loja/);
});
