import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {DatabaseSync} from 'node:sqlite';
import test from 'node:test';
import {onRequestGet as pagina,paginaConteudo} from '../functions/admin/conteudo.js';
import {onRequestGet as ler,onRequestPost as pedir,primeiroLink} from '../functions/api/admin/conteudo.js';
import {onRequestGet as filaGet,onRequestPost as filaPost} from '../functions/api/conteudo.js';
import {LER_VALE_S,PUBLICANDO_VALE_S} from '../functions/_conteudo.js';
import {canaisDaPrevia,canaisDoResultado,esperando,podePublicar,situacaoDaThread} from '../public/admin-conteudo-contas.js';
import {detalhesAmazon,detalhesMl} from '../../extensao/conferencia.js';

const base64Url=valor=>Buffer.from(valor).toString('base64url');
const chaves=await crypto.subtle.generateKey({name:'RSASSA-PKCS1-v1_5',modulusLength:2048,publicExponent:new Uint8Array([1,0,1]),hash:'SHA-256'},true,['sign','verify']);
const jwk={...await crypto.subtle.exportKey('jwk',chaves.publicKey),kid:'teste-conteudo'};
const ENV={CF_ACCESS_TEAM_DOMAIN:'conteudo.cloudflareaccess.com',CF_ACCESS_AUD:'aud',ADMIN_EMAILS:'editor@example.com',PUBLISH_TOKEN:'token-do-bot',ML_LIST_TOKEN:'token-ml',AMAZON_LIST_TOKEN:'token-amazon'};
const SITE='https://canaltabarato.com.br',AMAZON='https://www.amazon.com.br/dp/B0ABCDEFGH',SHOPEE='https://shopee.com.br/product/123/456';
async function token(haSegundos=60) {
  const agora=Math.floor(Date.now()/1000),corpo=`${base64Url(JSON.stringify({alg:'RS256',kid:jwk.kid}))}.${base64Url(JSON.stringify({iss:`https://${ENV.CF_ACCESS_TEAM_DOMAIN}`,aud:['aud'],email:'editor@example.com',iat:agora-haSegundos,nbf:agora-haSegundos,exp:agora+300}))}`;
  return `${corpo}.${Buffer.from(await crypto.subtle.sign('RSASSA-PKCS1-v1_5',chaves.privateKey,new TextEncoder().encode(corpo))).toString('base64url')}`;
}
function banco() {
  const db=new DatabaseSync(':memory:');db.exec(readFileSync(new URL('../migrations/0041_conteudo.sql',import.meta.url),'utf8'));
  const preparar=(sql,v=[])=>({bind:(...x)=>preparar(sql,x),first:async()=>db.prepare(sql).get(...v)??null,run:async()=>db.prepare(sql).run(...v),all:async()=>({results:db.prepare(sql).all(...v)})});
  return {db,prepare:preparar,batch:async lista=>{for(const item of lista) await item.run();}};
}
async function comRede(acao) {const antigo=globalThis.fetch;globalThis.fetch=async()=>Response.json({keys:[jwk]});try{await acao();}finally{globalThis.fetch=antigo;}}
async function dono(DB,corpo,{ha=60,origem=SITE,jwt}={}) {
  const headers={'Content-Type':'application/json','Cf-Access-Jwt-Assertion':jwt??await token(ha)};if(origem) headers.Origin=origem;
  const r=await pedir({env:{...ENV,DB},request:new Request(`${SITE}/api/admin/conteudo`,{method:'POST',headers,body:JSON.stringify(corpo)})});
  return {status:r.status,...await r.json()};
}
async function tela(DB) {return (await ler({env:{...ENV,DB},request:new Request(`${SITE}/api/admin/conteudo`,{headers:{'Cf-Access-Jwt-Assertion':await token()}})})).json();}
async function maquina(DB,quem,corpo) {
  const init={headers:{Authorization:`Bearer ${quem}`,'Content-Type':'application/json'},...(corpo?{method:'POST',body:JSON.stringify(corpo)}:{})};
  const r=await (corpo?filaPost:filaGet)({env:{...ENV,DB},request:new Request(`${SITE}/api/conteudo`,init)});return {status:r.status,...await r.json()};
}
const agora=()=>Math.floor(Date.now()/1000),bot='token-do-bot';
const previa=(extra={})=>({nome:'Creatina 300g',loja:'Amazon',preco:50,lido_em:agora(),avisos:[],textos:[{rede:'Telegram',texto:'x'.repeat(1500)}],artes:[],canais:{Telegram:'Vai sair',Facebook:'Só recebe o Top 5'},...extra});

test('caminho completo da Amazon: extensão lê, bot monta a prévia, dono confirma, bot publica uma vez',()=>comRede(async()=>{
  const DB=banco();
  assert.deepEqual(await dono(DB,{acao:'buscar',link:`Olha isso: ${AMAZON}?tag=x`}),{status:200,id:1});
  assert.deepEqual((await maquina(DB,'token-amazon')).produtos,['amazon_B0ABCDEFGH']);
  assert.deepEqual((await maquina(DB,bot)).pedidos,[]);
  const lida={id:'amazon_B0ABCDEFGH',preco:49.9,disponivel:true,nome:' Creatina  300g ',imagem:'https://m.media-amazon.com/images/I/x.jpg',original:80};
  assert.equal((await maquina(DB,'token-ml',{leituras:[lida],falhas:[]})).status,201);
  const [pedido]=(await maquina(DB,bot)).pedidos;
  assert.deepEqual([pedido.estado,pedido.leitura.nome,pedido.leitura.preco,pedido.leitura.original],['buscar','Creatina 300g',49.9,80]);
  assert.equal((await maquina(DB,bot,{acao:'previa',id:1,previa:previa()})).ok,true);
  const visto=(await tela(DB)).pedido;assert.equal(visto.estado,'pronto');assert.equal(visto.previa.textos[0].texto.length,1500);
  assert.equal((await dono(DB,{acao:'publicar',id:1})).status,200);
  assert.equal((await dono(DB,{acao:'publicar',id:1})).status,409);
  assert.equal((await dono(DB,{acao:'buscar',link:SHOPEE})).error,'publicacao_em_andamento');
  assert.equal((await maquina(DB,bot,{acao:'reservar',id:1})).ok,true);
  assert.equal((await maquina(DB,bot,{acao:'reservar',id:1})).ok,false);
  assert.equal((await maquina(DB,bot,{acao:'resultado',id:1,resultado:{Telegram:'✅ publicado',X:'❌ falhou'}})).ok,true);
  const fim=await tela(DB);assert.equal(fim.pedido.estado,'feito');assert.equal(fim.recentes[0].resultado.X,'❌ falhou');
  assert.equal((await dono(DB,{acao:'descartar',id:1})).status,200);assert.equal((await tela(DB)).recentes.length,1);
  DB.db.exec(`UPDATE conteudo_pedidos SET mudou_em=mudou_em-3700`);assert.equal((await tela(DB)).pedido,null);
}));

test('publicar e aprovar pedem login recente; nada passa sem login ou de outro site',()=>comRede(async()=>{
  const DB=banco();
  assert.equal((await dono(DB,{acao:'buscar',link:SHOPEE},{jwt:''})).status,401);
  assert.equal((await dono(DB,{acao:'buscar',link:SHOPEE},{origem:'https://site-ruim.example'})).status,403);
  assert.equal((await dono(DB,{acao:'buscar',link:SHOPEE},{ha:4000})).status,200);
  await maquina(DB,bot,{acao:'previa',id:1,previa:previa()});
  assert.equal((await dono(DB,{acao:'publicar',id:1},{ha:4000})).error,'login_antigo');
  assert.equal((await dono(DB,{acao:'thread',id:'a',versao:'b',decisao:'aprovada'},{ha:4000})).error,'login_antigo');
  assert.equal((await tela(DB)).pedido.estado,'pronto');
  for(const quem of ['','errado']) assert.equal((await maquina(DB,quem)).status,401);
  assert.equal((await maquina(DB,'token-ml',{acao:'reservar',id:1})).status,201); // a extensão só entrega leitura
  assert.equal((await tela(DB)).pedido.estado,'pronto');
}));

test('link: aceita o texto do compartilhar, prefere o catálogo do ML e recusa anúncio, perfil e loja desconhecida',()=>comRede(async()=>{
  assert.equal(primeiroLink('Veja (https://shopee.com.br/x-i.1.2).'),'https://shopee.com.br/x-i.1.2');
  const DB=banco(),erro=async link=>(await dono(DB,{acao:'buscar',link})).error;
  assert.equal(await erro('sem link'),'link_vazio');
  assert.equal(await erro('https://produto.mercadolivre.com.br/MLB-1234567890-nome-_JM'),'link_de_anuncio');
  assert.equal(await erro('https://exemplo.com/produto'),'link_desconhecido');
  await dono(DB,{acao:'buscar',link:'https://www.mercadolivre.com.br/nome/p/MLB19713876?pdp_filters=x&wid=MLB4444444444'});
  assert.equal((await tela(DB)).pedido.oferta_id,'mercadolivre_MLB19713876');
  await dono(DB,{acao:'buscar',link:SHOPEE});
  const {pedido}=await tela(DB);assert.deepEqual([pedido.oferta_id,pedido.estado],['shopee_123_456','buscar']);
  assert.equal(DB.db.prepare("SELECT COUNT(*) n FROM conteudo_pedidos WHERE estado='descartado'").get().n,1);
}));

test('sem resposta, o pedido vence com o motivo; prévia velha não é publicada',()=>comRede(async()=>{
  const DB=banco(),atrasar=s=>DB.db.exec(`UPDATE conteudo_pedidos SET mudou_em=mudou_em-${s}`);
  await dono(DB,{acao:'buscar',link:AMAZON});atrasar(LER_VALE_S+5);
  assert.match((await tela(DB)).pedido.erro,/Brave/);
  await dono(DB,{acao:'buscar',link:SHOPEE});await dono(DB,{acao:'descartar',id:2});
  assert.equal((await tela(DB)).pedido,null); // o erro antigo não volta para a tela
  await dono(DB,{acao:'buscar',link:SHOPEE});await maquina(DB,bot,{acao:'previa',id:3,previa:previa({lido_em:agora()-1900})});
  assert.equal((await dono(DB,{acao:'publicar',id:3})).error,'previa_velha');
  DB.db.exec("UPDATE conteudo_pedidos SET estado='publicando' WHERE id=3");atrasar(PUBLICANDO_VALE_S+5);
  assert.match((await tela(DB)).pedido.erro,/parou no meio/);
}));

test('leitura duvidosa da extensão vira erro explicado, nunca prévia',()=>comRede(async()=>{
  const id='amazon_B0ABCDEFGH',boa={id,preco:10,disponivel:true,nome:'Produto',imagem:'https://m.media-amazon.com/images/I/x.jpg'};
  for(const [corpo,motivo] of [[{leituras:[{...boa,disponivel:false}]},/sem estoque/],[{leituras:[{...boa,imagem:'https://site-ruim.example/x.jpg'}]},/clareza/],[{leituras:[{...boa,preco:0}]},/clareza/],[{falhas:[id]},/verificação/]]) {
    const DB=banco();await dono(DB,{acao:'buscar',link:AMAZON});await maquina(DB,'token-amazon',corpo);
    const {pedido}=await tela(DB);assert.equal(pedido.estado,'erro');assert.match(pedido.erro,motivo);
  }
}));

test('thread: a decisão vale para o texto lido; texto novo pede decisão nova',()=>comRede(async()=>{
  const DB=banco(),t={id:'creatina',data:'2026-12-30',versao:'a'.repeat(16),titulo:'Creatina',posts:['Um','Dois'],facebook:'Texto',aprovada:false,saiu:[]};
  assert.deepEqual((await maquina(DB,bot,{acao:'threads',threads:[t]})).decisoes,{});
  assert.equal((await dono(DB,{acao:'thread',id:'creatina',versao:'b'.repeat(16),decisao:'aprovada'})).error,'thread_mudou');
  assert.equal((await dono(DB,{acao:'thread',id:'creatina',versao:t.versao,decisao:'aprovada'})).status,200);
  assert.equal((await tela(DB)).threads[0].decisao,'aprovada');
  assert.deepEqual((await maquina(DB,bot,{acao:'threads',threads:[t]})).decisoes,{creatina:{decisao:'aprovada',versao:t.versao}});
  assert.deepEqual((await maquina(DB,bot,{acao:'threads',threads:[{...t,versao:'c'.repeat(16),posts:['Outro']}]})).decisoes,{});
  const [nova]=(await tela(DB)).threads;assert.equal(nova.decisao,null);assert.deepEqual(nova.posts,['Outro']);
  assert.equal((await maquina(DB,bot,{acao:'threads',threads:[{...t,id:'<b>'}]})).status,400);
}));

test('página protegida, sem HTML vindo de fora, e fora dos buscadores',()=>comRede(async()=>{
  assert.notEqual((await pagina({env:ENV,request:new Request(`${SITE}/admin/conteudo`)})).status,200);
  const certa=await pagina({env:ENV,request:new Request(`${SITE}/admin/conteudo`,{headers:{'Cf-Access-Jwt-Assertion':await token()}})});
  assert.equal(certa.status,200);assert.match(certa.headers.get('X-Robots-Tag'),/noindex/);assert.ok(!paginaConteudo('<i>').includes('<i>'));
  assert.doesNotMatch(readFileSync(new URL('../public/admin-conteudo.js',import.meta.url),'utf8'),/innerHTML|insertAdjacentHTML/);
}));

test('a tela separa o que sai do que não sai, e mostra a situação de cada thread',()=>{
  assert.deepEqual(canaisDaPrevia({Facebook:'Só recebe o Top 5',X:'Vai sair'}).map(c=>[c.nome,c.sai]),[['X',true],['Facebook',false]]);
  assert.deepEqual(canaisDoResultado({X:'❌ falhou',Site:'✅ publicado',Facebook:'⏭ só o Top 5'}).map(c=>[c.ok,c.falhou]),[[false,true],[true,false],[false,false]]);
  const pedido={estado:'pronto',previa:previa()};
  assert.equal(podePublicar(pedido,agora()),'');assert.match(podePublicar(pedido,agora()+1900),/30 minutos/);
  assert.match(podePublicar({estado:'pronto',previa:previa({canais:{X:'Já saiu hoje'}})},agora()),/Nenhum canal/);
  assert.equal(esperando({estado:'publicando'}),true);assert.equal(esperando({estado:'pronto'}),false);assert.equal(esperando(null),false);
  const t={data:'2026-12-30',aprovada:true,saiu:[],decisao:null},s=(extra,dia='2026-12-28')=>situacaoDaThread({...t,...extra},dia).id;
  assert.deepEqual([s(),s({decisao:'cancelada'}),s({aprovada:false}),s({aprovada:false,decisao:'aprovada'}),s({saiu:['Bluesky']}),s({},'2027-01-02')],['aprovada','cancelada','espera','aprovada','saiu','passou']);
});

test('extensão: nome, foto, preço De e Pix saem da página do produto',()=>{
  const ml=`<meta property="og:image" content="https://http2.mlstatic.com/D_NQ_NP_1-O.webp"/><h1 class="ui-pdp-title">Fonte &amp; Cabo 20W</h1><s class="andes-money-amount ui-pdp-price__part ui-pdp-price__original-value andes-money-amount--previous" aria-label="Antes: 1.419 reais com 90 centavos"></s><div class="ui-pdp-price__second-line"><span>156,83</span><span>62% OFF no Pix</span></div><div class="ui-pdp-price__subtitles">ou R$ 161</div>`;
  assert.deepEqual(detalhesMl(ml),{nome:'Fonte & Cabo 20W',imagem:'https://http2.mlstatic.com/D_NQ_NP_1-O.webp',original:1419.9,pix:true});
  assert.equal(detalhesMl(ml.replace('62% OFF no Pix','62% OFF').replace('ou R$ 161','no Pix')).pix,false);
  const amazon=`<span id="productTitle" class="a-size-large">  Creatina &quot;Pura&quot; 300g </span><img data-old-hires="https://m.media-amazon.com/images/I/abc.jpg"><div id="corePriceDisplay_desktop_feature_div"><span class="basisPrice">De: <span class="a-offscreen">R$ 1.080,50</span></span></div>`;
  assert.deepEqual(detalhesAmazon(amazon),{nome:'Creatina "Pura" 300g',imagem:'https://m.media-amazon.com/images/I/abc.jpg',original:1080.5});
  assert.deepEqual(detalhesAmazon(''),{nome:null,imagem:null,original:null});
});
