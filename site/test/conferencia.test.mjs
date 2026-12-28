import test from 'node:test';
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {amazonPediuVerificacao,conferirPrecos,lerProdutoAmazon,lerProdutoMl} from '../../extensao/conferencia.js';
import {PALAVRAS,PAGINAS_OFERTAS,contarNovas,nomeDaPagina,palavrasDoDia,paginasCom} from '../../extensao/amazon/escolha.js';
import {anotarRendimento,buscasDeHoje} from '../../extensao/amazon/rotinas.js';
import {CATEGORIAS_PADRAO,ALARMES,categoriasDaRodada,enviarMaisVendidos,paginasDeOfertas,pausarMl,mlEmPausa} from '../../extensao/mercadolivre/rotinas.js';
import {refreshPublished} from '../functions/api/ml-list.js';
import {onRequestGet,onRequestPost,limparLeitura} from '../functions/api/conferencia.js';

const A='B0ABCDEF12';
const pagina=({asin=A,campo='123.45',inteiro='123',centavos='45',comprar=true,estoque='Em estoque'}={})=>`<input type="hidden" id="ASIN" name="ASIN" value="${asin}">
 <div id="corePriceDisplay_desktop_feature_div"><span class="a-price priceToPay"><span class="a-offscreen"> </span><span class="a-price-whole">${inteiro}<span class="a-price-decimal">,</span></span><span class="a-price-fraction">${centavos}</span></span></div>
 <div id="availability"><span>${estoque}</span></div>${campo?`<input type="hidden" name="items[0.base][customerVisiblePrice][amount]" value="${campo}">`:''}
 ${comprar?'<input id="add-to-cart-button" type="submit">':''}`;

function chromeLocal(inicial={}){
  const local={tokenSite:'t',...inicial};
  globalThis.chrome={storage:{local:{async get(){return structuredClone(local);},async set(v){Object.assign(local,v);}},sync:{async get(){return {};}}}};
  return local;
}

test('Amazon ao vivo: preço e estoque só quando a página é clara',()=>{
  assert.deepEqual(lerProdutoAmazon(pagina(),A),{preco:123.45,disponivel:true});
  assert.deepEqual(lerProdutoAmazon(pagina({campo:'',inteiro:'1.299',centavos:'90'}),A),{preco:1299.9,disponivel:true});
  assert.equal(lerProdutoAmazon(pagina({asin:'B0OUTRO123'}),A),null);            // outra variação
  assert.equal(lerProdutoAmazon(pagina({campo:'99.00'}),A),null);                 // preços que não batem
  assert.deepEqual(lerProdutoAmazon(pagina({comprar:false,estoque:'Não disponível.'}),A),{preco:null,disponivel:false});
  assert.equal(lerProdutoAmazon(pagina({comprar:false,estoque:''}),A),null);      // sem sinal nenhum
  assert.equal(lerProdutoAmazon('',A),null);
  assert.equal(amazonPediuVerificacao('<form action="/errors/validateCaptcha">'),true);
  assert.equal(amazonPediuVerificacao(pagina()),false);
});

test('Mercado Livre ao vivo: preço em destaque da página, como no site real',()=>{
  const html='<div class="ui-pdp-price__second-line"><span class="andes-money-amount" itemProp="offers"><meta itemProp="price" content="920.55"/></span></div><button>Comprar agora</button>';
  assert.deepEqual(lerProdutoMl(html),{preco:920.55,disponivel:true});
  assert.deepEqual(lerProdutoMl('<p>Este produto está indisponível no momento</p>'),{preco:null,disponivel:false});
  assert.equal(lerProdutoMl('<p>Olá</p>'),null);
  assert.equal(lerProdutoMl('<button>Comprar agora</button>'),null);
});

test('conferência: lê só o pedido, manda só o confirmado e para 2 h se a Amazon pedir verificação',async()=>{
  const local=chromeLocal();
  const pedidos=['amazon_'+A,'amazon_B0CAPTCHA1','amazon_B0DEPOIS01','https://mal.example'];
  const enviados=[],lidas=[];
  const fetchImpl=async(url,init={})=>{if(init.method==='POST'){enviados.push(JSON.parse(init.body));return new Response('{}',{status:201});}return new Response(JSON.stringify({pedidos}));};
  const ler=async url=>{lidas.push(url);return url.includes(A)?pagina():'validateCaptcha';};
  const r=await conferirPrecos({ler,pausa:0,fetchImpl});
  assert.deepEqual([r.ok,r.lidos],[true,1]);
  assert.deepEqual(enviados,[{leituras:[{id:'amazon_'+A,preco:123.45,disponivel:true}]}]);
  assert.equal(lidas.length,2);
  assert.ok(local.conferenciaAmazonAte>Date.now()+3600_000);
  assert.equal((await conferirPrecos({ler,pausa:0,fetchImpl})).ok,false);
  assert.equal(lidas.length,2);   // em pausa: nem tentou
});

function banco(){
  const db=new DatabaseSync(':memory:');
  return {prepare(sql){const st=db.prepare(sql);let a=[];return {bind(...v){a=v;return this;},async first(){return st.get(...a)??null;},async run(){return st.run(...a);},async all(){return {results:st.all(...a)};}};}};
}

test('site: bot pede, extensão lê e devolve, e cada token só faz a sua parte',async()=>{
  const env={DB:banco(),PUBLISH_TOKEN:'bot-'.padEnd(40,'x'),ML_LIST_TOKEN:'ext-'.padEnd(40,'y')};
  const pedir=(token,corpo)=>new Request('https://x/api/conferencia',{method:corpo?'POST':'GET',headers:{Authorization:`Bearer ${token}`},...(corpo?{body:JSON.stringify(corpo)}:{})});
  const get=async t=>onRequestGet({request:pedir(t),env}),post=async(t,c)=>onRequestPost({request:pedir(t,c),env});
  assert.equal((await get('errado')).status,401);
  assert.equal((await post('errado',{pedidos:[]})).status,401);
  assert.equal((await post(env.PUBLISH_TOKEN,{pedidos:['amazon_'+A,'amazon_'+A,'lixo','mercadolivre_MLB1234567']})).status,201);
  assert.deepEqual((await (await get(env.ML_LIST_TOKEN)).json()).pedidos,['amazon_'+A,'mercadolivre_MLB1234567']);
  assert.equal((await post(env.ML_LIST_TOKEN,{leituras:[{id:'amazon_'+A,preco:10,disponivel:true},{id:'lixo',preco:1,disponivel:true}]})).status,201);
  assert.deepEqual((await (await get(env.ML_LIST_TOKEN)).json()).pedidos,['mercadolivre_MLB1234567']);
  const {leituras}=await (await get(env.PUBLISH_TOKEN)).json();
  assert.equal(leituras['amazon_'+A].preco,10);
  assert.equal((await post(env.PUBLISH_TOKEN,{leituras:[{id:'amazon_'+A,preco:1,disponivel:true}]})).status,400);
  assert.equal(limparLeitura({id:'amazon_'+A,preco:0,disponivel:true}),null);
});

test('Mercado Livre: as 12 categorias cabem em 90 min e as páginas de ofertas revezam',()=>{
  const voltas=CATEGORIAS_PADRAO.length/categoriasDaRodada(CATEGORIAS_PADRAO,0).length;
  assert.ok(voltas*ALARMES['enviar-mais-vendidos'].periodo<90);
  assert.equal(new Set([0,1,2,3].map(n=>paginasDeOfertas(n)[1])).size,4);
});

test('Mercado Livre: verificação pausa a leitura automática por 2 h; outro erro não',async()=>{
  chromeLocal();
  await pausarMl(new Error('Falha de rede'));
  assert.equal(await mlEmPausa(),false);
  await pausarMl(new Error('O Mercado Livre pediu verificação. Abra...'));
  assert.equal(await mlEmPausa(),true);
  assert.equal(await enviarMaisVendidos(),null);
});

test('site: preço igual conferido há pouco não é regravado',async()=>{
  const agora=1_800_000_000,feitos=[];
  const linhas=[{id:'mercadolivre_MLB1000001',price:10,original_price:null,last_checked_at:agora-3600,availability:'active'},
    {id:'mercadolivre_MLB1000002',price:11,original_price:null,last_checked_at:agora-3600,availability:'active'},
    {id:'mercadolivre_MLB1000003',price:10,original_price:null,last_checked_at:agora-3*3600,availability:'active'}];
  const env={DB:{prepare:sql=>({bind(){return this;},async all(){return {results:linhas};},sql}),async batch(l){feitos.push(...l);}}};
  assert.equal(await refreshPublished(env,[1,2,3].map(n=>({id:`MLB100000${n}`,price:10,original_price:null})),agora),2);
});

test('Amazon: 11 buscas por dia, as 5 que mais renderam e as outras em rodízio',async()=>{
  assert.equal(new Set(PALAVRAS).size,PALAVRAS.length);
  const nomes=paginasCom(PALAVRAS).map(nomeDaPagina);
  assert.equal(new Set(nomes).size,nomes.length);
  for(const n of nomes)assert.match(n,/^[a-z-]{1,40}$/);
  assert.deepEqual(paginasCom(palavrasDoDia()),PAGINAS_OFERTAS);   // 1º dia: as de antes
  const rendimento={};let dia=1;const usadas=new Set();
  for(;dia<=8;dia++){
    const hoje=palavrasDoDia(rendimento);
    assert.equal(new Set(hoje).size,11);
    for(const p of hoje){usadas.add(p);rendimento[p]={dia:`2027-01-0${dia}`,novas:p==='perfume'?20:p.length%7};}
    if(dia>1)assert.equal(hoje[0],'perfume');
  }
  assert.equal(usadas.size,PALAVRAS.length);   // todas passam em cerca de uma semana
});

test('Amazon: a escolha vale o dia todo e só produto novo conta',async()=>{
  const local=chromeLocal();
  const t=Date.UTC(2027,0,1,15);
  const hoje=await buscasDeHoje(t);
  const url=paginasCom(hoje)[1];
  assert.equal(await anotarRendimento(url,['A','B'],t),2);
  assert.equal(await anotarRendimento(url,['A','C'],t+3600_000),1);
  assert.equal(local.rendimentoBuscas[hoje[0]].novas,3);
  assert.deepEqual(await buscasDeHoje(t+3600_000),hoje);
  for(const u of paginasCom(hoje).slice(2)) await anotarRendimento(u,[u],t+3600_000);
  assert.notDeepEqual(await buscasDeHoje(t+86400_000),hoje);
  assert.equal((await buscasDeHoje(t+86400_000)).filter(p=>hoje.includes(p)).length,5);
  assert.equal(contarNovas(['A'],{A:t},t+8*86400_000).novas,1);
});

test('cupom da página do Mercado Livre: rótulo e regra; sem cupom é null, sem o bloco não diz nada',()=>{
  const pagina=beneficios=>`<div class="ui-pdp-price__second-line"><meta itemProp="price" content="194.92"/></div><button>Comprar agora</button>`+
    (beneficios?`<script>x={"benefits":${JSON.stringify(beneficios)},"y":1}</script>`:'');
  const pix={source:'pix',status:'applied',resolution:'price_decrement',label:'Desconto no Pix',discount:{mode:'fixed',value:61.23}};
  const cupom=(label,status,discount)=>({source:'meli_coupon',status,label,discount});
  const vinte={mode:'percentage',value:20,cap:{value:15}};
  assert.deepEqual(lerProdutoMl(pagina({coupons:[pix,cupom('R$ 183 com Cupom','applied',vinte)]})),
    {preco:194.92,disponivel:true,pix:true,com_cupom:false,cupom:{price:183,percent:20,cap:15}});
  const dentro=lerProdutoMl(pagina({coupons:[{source:'seller_coupon',status:'applied',resolution:'price_decrement',label:'Cupom da loja'}]}));
  assert.deepEqual([dentro.pix,dentro.com_cupom,dentro.cupom],[false,true,null]);
  assert.deepEqual(lerProdutoMl(pagina({coupons:[cupom('R$ 1.375,50 com Cupom','available',{mode:'fixed',value:12})]})).cupom,{price:1375.5,fixed:12});
  assert.equal(lerProdutoMl(pagina({coupons:[pix]})).cupom,null);
  assert.equal(lerProdutoMl(pagina({coupons:[cupom('R$ 133 com Cupom por seguir a loja','available',vinte)]})).cupom,null);
  assert.equal(lerProdutoMl(pagina({coupons:[cupom('Compre R$ 160 e ganhe R$ 12 OFF por seguir a loja','not_applicable',vinte)]})).cupom,null);
  assert.ok(!('cupom' in lerProdutoMl(pagina(null))));
});

test('a conferência guarda o cupom só do Mercado Livre, e guarda também que não há',()=>{
  const ml='mercadolivre_MLB22569962';
  assert.deepEqual(limparLeitura({id:ml,preco:194.92,disponivel:true,cupom:{price:183,percent:20,cap:15}}),
    {id:ml,preco:194.92,disponivel:true,cupom:{price:183,percent:20,cap:15}});
  assert.equal(limparLeitura({id:ml,preco:194.92,disponivel:true,cupom:null}).cupom,null);
  assert.ok(!('cupom' in limparLeitura({id:ml,preco:194.92,disponivel:true})));
  assert.deepEqual(limparLeitura({id:ml,preco:10,disponivel:true,pix:true,com_cupom:'sim'}),{id:ml,preco:10,disponivel:true,pix:true});
  assert.ok(!('cupom' in limparLeitura({id:'amazon_'+A,preco:10,disponivel:true,cupom:{price:9}})));
});
