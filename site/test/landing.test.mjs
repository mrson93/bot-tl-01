import assert from 'node:assert/strict';
import test from 'node:test';
import {SQL_SEMANA,dadosDaPagina,diaDoPost,onRequestGet,paginaEntrar,textosDaVersao} from '../functions/entrar.js';
import {onRequestGet as resumo,onRequestPost as contar} from '../functions/api/lp-metric.js';
import {versaoValida} from '../functions/_landing.js';

const oferta=(id,extra={})=>({id,title:`Produto ${id}`,price:50,image_url:`https://img/${id}.jpg`,availability:'available',price_level:'baixo',...extra});

test('landing: 4 versões, versão desconhecida vira "a"',()=>{
  assert.equal(versaoValida('B'),'b');
  assert.equal(versaoValida('z'),'a');
  assert.match(textosDaVersao('a').titulo,/confere antes de postar/);
  assert.match(textosDaVersao('b').titulo,/saíram no canal esta semana/);
  assert.match(textosDaVersao('b').aviso,/Preços do dia/);
  assert.match(textosDaVersao('c').titulo,/celular, TV ou notebook/);
  assert.match(textosDaVersao('c',{antes:200,agora:120}).lead,/R\$\s?200,00.*R\$\s?120,00/);
  assert.match(textosDaVersao('d').titulo,/Grátis/);
});

test('landing: fora do Google, botão no link da versão, contador só acima do mínimo',async()=>{
  const r=paginaEntrar({versao:'c',ofertas:[oferta('x1')],link:'https://t.me/+abcdefgh12',membros:800,minimoMembros:1000,pixel:'123456789012'});
  const corpo=await r.text();
  assert.equal(r.headers.get('X-Robots-Tag'),'noindex, follow');
  assert.match(corpo,/<meta name="robots" content="noindex,follow">/);
  assert.match(corpo,/href="https:\/\/t\.me\/\+abcdefgh12"/);
  assert.match(corpo,/data-versao="c" data-pixel="123456789012"/);
  assert.match(corpo,/Produto x1/);
  assert.match(corpo,/🟢 Preço baixo/);
  assert.doesNotMatch(corpo,/pessoas já recebem/);
  assert.doesNotMatch(corpo,/<script>[^<]/);   // nenhum script inline (CSP)
  const grande=await paginaEntrar({versao:'a',membros:2500,minimoMembros:1000}).text();
  assert.match(grande,/2\.500 pessoas já recebem/);
  assert.match(grande,/href="https:\/\/t\.me\/CanalTaBarato"/);
});

function fakeDb(state={}){
  return {state,prepare(sql){return {args:[],bind(...a){this.args=a;return this;},
    async run(){if(sql.startsWith('INSERT INTO lp_metricas')) (state.metricas??=[]).push([sql,this.args]);return {meta:{changes:1}};},
    async first(){
      if(sql.includes('FROM lp_convites')) return state.convites?.[this.args[0]]?{link:state.convites[this.args[0]]}:null;
      if(sql.includes('FROM lp_info')) return state.membros?{valor:String(state.membros),atualizado_em:Math.floor(Date.now()/1000)}:null;
      return null;},
    async all(){
      if(sql.includes('FROM lp_metricas')) return {results:[{versao:'a',visitas:10,cliques:4}]};
      if(sql.includes('FROM canal_entradas')) return {results:[{origem:'lp-a',entradas:3,saidas:0},{origem:'outros',entradas:5,saidas:2}]};
      return {results:[]};}};}};
}

test('landing: usa o convite da versão e ignora link estranho no banco',async()=>{
  const cache={match:async()=>null,put:async()=>{}};
  const db=fakeDb({convites:{a:'https://t.me/+abcdefgh12',b:'https://evil.example/x'},membros:1500});
  assert.equal((await dadosDaPagina({DB:db},'a',cache)).link,'https://t.me/+abcdefgh12');
  assert.equal((await dadosDaPagina({DB:db},'b',cache)).link,'https://t.me/CanalTaBarato');
  assert.equal((await dadosDaPagina({DB:db},'a',cache)).membros,1500);
  const pagina=await (await onRequestGet({request:new Request('https://canaltabarato.com.br/entrar?v=zz'),env:{DB:db,META_PIXEL_ID:'abc'}})).text();
  assert.match(pagina,/data-versao="a" data-pixel=""/);   // pixel inválido não entra
});

test('landing: conta visita e clique por versão e o bot lê o funil do dia',async()=>{
  const db=fakeDb();
  const env={DB:db,ABUSE_HASH_SECRET:'s'.repeat(32),PUBLISH_TOKEN:'token-do-bot'};
  const post=(body)=>contar({request:new Request('https://canaltabarato.com.br/api/lp-metric',{method:'POST',
    headers:{'Content-Type':'application/json','CF-Connecting-IP':'203.0.113.1'},body:JSON.stringify(body)}),env});
  assert.equal((await post({versao:'b',tipo:'clique'})).status,202);
  assert.equal((await post({versao:'x',tipo:'clique'})).status,400);
  assert.equal((await post({versao:'a',tipo:'compra'})).status,400);
  assert.match(db.state.metricas[0][0],/cliques/);
  assert.equal(db.state.metricas[0][1][1],'b');
  const get=(token,dia='2026-12-08')=>resumo({request:new Request(`https://canaltabarato.com.br/api/lp-metric?dia=${dia}`,{headers:{Authorization:`Bearer ${token}`}}),env});
  assert.equal((await get('errado')).status,401);
  assert.equal((await get('token-do-bot','ontem')).status,400);
  const dados=await (await get('token-do-bot')).json();
  assert.deepEqual(dados.versoes.a,{visitas:10,cliques:4,entradas:3});
  assert.equal(dados.entradas_canal,8);
  assert.equal(dados.saidas_canal,2);
});

test('landing b: preços que saíram no canal na semana, com a data e o aviso',async()=>{
  const agora=Math.floor(Date.now()/1000);
  const semana=[oferta('s1',{title:'Galaxy A17 256GB',price:1480.02,saiu_em:1797616988}),
    oferta('s2',{title:'Galaxy A17 256GB',price:1490,saiu_em:agora}),   // mesmo título: fica um só
    oferta('s3',{title:'Smart TV 50',price:1529,saiu_em:agora})];
  let vinculo=null;
  const env={DB:{prepare(sql){return {bind(...a){if(sql===SQL_SEMANA) vinculo=a;return this;},
    async all(){if(sql===SQL_SEMANA) return {results:semana};throw new Error('sem descoberta');},
    async first(){return null;},async run(){return {};}};}}};
  const dados=await dadosDaPagina(env,'b');
  assert.deepEqual(dados.ofertas.map(o=>o.id),['s1','s3']);
  assert.ok(Math.abs(vinculo[0]-(agora-7*86400))<5);
  assert.equal(diaDoPost(1797616988),'18/12');
  const corpo=await paginaEntrar({versao:'b',ofertas:dados.ofertas}).text();
  assert.match(corpo,/Saíram no canal/);
  assert.match(corpo,/saiu em 18\/12/);
  assert.match(corpo,/Preço e estoque mudam rápido/);
  assert.match(corpo,/Contém links de afiliado/);
  // Sem a consulta da semana, a página não quebra.
  const vazio={DB:{prepare(){return {bind(){return this;},async all(){throw new Error('x');},async first(){return null;},async run(){return {};}};}}};
  assert.deepEqual((await dadosDaPagina(vazio,'b')).ofertas,[]);
});
