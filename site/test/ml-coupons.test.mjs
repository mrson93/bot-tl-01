import assert from 'node:assert/strict';
import test from 'node:test';
import {lerCupons,valorEmReais} from '../../extensao/mercadolivre/cupons.js';
import {cleanCoupon,onRequestGet,onRequestPost} from '../functions/api/ml-coupons.js';

const cupom=(id,titulo,sub,minimo,limite,fim='2026-12-01T02:59Z',extra={})=>({campaign_id:id,title:{text:titulo},
  initial_subtitle:{text:sub},amount:{min_amount:minimo,cap_amount:limite},
  future_coupon_info:{start_date:'2026-11-05T14:15Z',expiration_date:fim},code:'TOKENSECRETO',...extra});
const pagina=grupos=>`<script>x=1</script><script>_n.ctx.r=${JSON.stringify({appProps:{pageProps:{landingData:{groupings:grupos}}}})};</script>`;

test('extensão: lê só os cupons públicos de campanha, sem repetir',()=>{
  const html=pagina([
    {key:'my_page',rawCoupons:[cupom('111111','R$ 20 OFF','Em produtos selecionados','Compra mínima R$ 100','Limite de R$ 20')]},
    {key:'ce_vertical',rawCoupons:[
      cupom('14034559','20% OFF em LIQUIDA','Em produtos selecionados','Sem compra mínima.','Limite de R$ 1.000'),
      cupom('222222','R$20 OFF Seguidor','Em produtos selecionados','Compra mínima R$ 220','Limite de R$ 20'),
      cupom('333333','20% OFF','Em produtos de Atr Essências','Compra mínima R$ 30','Limite de R$ 5.000'),
    ]},
    {key:'price',rawCoupons:[
      cupom('14034559','20% OFF em LIQUIDA','Em produtos selecionados','Sem compra mínima.','Limite de R$ 1.000'),
      cupom('444444','R$ 190 OFF MÓVEIS PARA CASA','Em produtos selecionados','Compra mínima R$ 1.100,01','Limite de R$ 190'),
    ]},
  ]);
  const cupons=lerCupons(html);
  assert.deepEqual(cupons.map(c=>c.id),['14034559','444444']);
  assert.deepEqual(cupons[0],{id:'14034559',title:'20% OFF em LIQUIDA',min_text:'Sem compra mínima.',cap_text:'Limite de R$ 1.000',
    min_value:0,cap_value:1000,starts_at:Date.parse('2026-11-05T14:15Z')/1000,expires_at:Date.parse('2026-12-01T02:59Z')/1000,group:'ce_vertical',
    products_url:'https://lista.mercadolivre.com.br/_Container_14034559?coupon_campaign_id=14034559',products_checked:false,code:''});
  assert.equal(cupons[1].min_value,1100.01);
  assert.equal(JSON.stringify(cupons).includes('TOKENSECRETO'),false);   // o token pessoal não sai
  assert.equal(valorEmReais('Limite de R$ 10.000'),10000);
  assert.deepEqual(lerCupons('<html></html>'),[]);
});

function fakeDb(){
  const state={row:null};
  return {state,prepare(sql){return {args:[],bind(...a){this.args=a;return this;},
    async run(){if(sql.startsWith('INSERT')){const [coupons,captured_at]=this.args;state.row={coupons,captured_at};}return {};},
    async first(){return state.row;}};}};
}
const env=()=>({DB:fakeDb(),ML_LIST_TOKEN:'token-da-extensao-ml',PUBLISH_TOKEN:'token-do-bot'});
const req=(metodo,token,body)=>new Request('https://canaltabarato.com.br/api/ml-coupons',{method:metodo,
  headers:{Authorization:`Bearer ${token}`,'Content-Type':'application/json'},...(body?{body:JSON.stringify(body)}:{})});
const bom={id:'14034559',title:'20% OFF em LIQUIDA',min_text:'Sem compra mínima.',cap_text:'Limite de R$ 1.000',min_value:0,cap_value:1000,expires_at:2_000_000_000};

test('site: extensão grava os cupons e o bot lê',async()=>{
  const ambiente=env();
  assert.equal((await onRequestPost({request:req('POST','token-do-bot',{coupons:[bom]}),env:ambiente})).status,401);
  assert.equal((await onRequestPost({request:req('POST','token-da-extensao-ml',{coupons:[bom,{...bom},{id:'x',title:'oi'}]}),env:ambiente})).status,201);
  const lido=await (await onRequestGet({request:req('GET','token-do-bot'),env:ambiente})).json();
  assert.deepEqual(lido.coupons.map(c=>c.id),['14034559']);
  assert.equal((await onRequestGet({request:req('GET','token-da-extensao-ml'),env:ambiente})).status,401);
});

test('site: cupom vencido ou sem "OFF" fica de fora',()=>{
  assert.ok(cleanCoupon(bom,1_900_000_000));
  assert.equal(cleanCoupon({...bom,expires_at:1_800_000_000},1_900_000_000),null);
  assert.equal(cleanCoupon({...bom,title:'Frete grátis'},1_900_000_000),null);
  assert.equal(cleanCoupon({...bom,id:'abc'},1_900_000_000),null);
});

import {onRequestPost as postCoupon} from '../functions/api/coupons.js';
import {couponCard} from '../functions/cupons.js';

test('site: cupom encerrado vence agora e aparece apagado como "Encerrado"',async()=>{
  const sqls=[];
  const env={PUBLISH_TOKEN:'token-do-bot',DB:{prepare(sql){return {bind(...a){sqls.push([sql,a]);return this;},async run(){return {};}};}}};
  const r=await postCoupon({request:new Request('https://x/api/coupons',{method:'POST',headers:{Authorization:'Bearer token-do-bot','Content-Type':'application/json'},
    body:JSON.stringify({id:'mercadolivre_cupom_1',ended:true})}),env,waitUntil(){}});
  assert.equal(r.status,200);
  assert.match(sqls[0][0],/UPDATE coupons SET expires_at=MIN/);
  assert.equal(sqls[0][1][2],'mercadolivre_cupom_1');
  const html=couponCard({source:'Mercado Livre',title:'20% OFF em LIQUIDA',ended:true});
  assert.match(html,/coupon-ended/);
  assert.match(html,/<small>Encerrado<\/small>/);
  assert.doesNotMatch(html,/Ativar cupom/);
});

import {centavos,onRequestGet as paginaCupons} from '../functions/cupons.js';

test('site: encerrados ficam recolhidos no fim e fora da contagem; R$ 79,9 vira R$ 79,90',async()=>{
  const agora=Math.floor(Date.now()/1000);
  const cupom=(id,vence,extra={})=>({id,source:'Mercado Livre',code:null,title:`Cupom ${id}`,condition:'Compra mínima R$ 79,9 · Limite de R$ 1.500',expires_at:vence,published_at:agora-3600,...extra});
  const abrir=async lista=>{
    const env={DB:{prepare:sql=>({bind(){return this;},async all(){return {results:/FROM coupons/.test(sql)?lista:[]};}})}};
    return (await paginaCupons({env,request:new Request('https://x/cupons')})).text();
  };
  const html=await abrir([cupom('a',agora+3600),cupom('b',agora-60),cupom('c',agora-120)]);
  assert.match(html,/<strong>1 benefício disponível<\/strong>/);
  const [antes,dentro]=html.split('<details class="coupons-ended">');
  assert.ok(antes.includes('Cupom a')&&!antes.includes('Encerrado<'));
  assert.match(dentro,/^<summary>2 cupons encerrados nas últimas 24 horas<\/summary>/);
  assert.equal(dentro.match(/coupon-ended/g).length,2);
  assert.match(antes,/Compra mínima R\$ 79,90 · Limite de R\$ 1\.500</);
  assert.doesNotMatch(await abrir([cupom('a',agora+3600)]),/coupons-ended/);
  assert.match(await abrir([cupom('b',agora-60)]),/Nenhum cupom ativo agora[\s\S]*1 cupom encerrado/);
  assert.equal(centavos('R$ 15,55 e R$ 7,5'),'R$ 15,55 e R$ 7,50');
});

test('extensão: só o código de digitar sai; o token pessoal dos outros cupons, nunca',()=>{
  const dados=(c,exibidos=[])=>`<script>_n.ctx.r=${JSON.stringify({appProps:{pageProps:{landingData:{groupings:[{key:'price',rawCoupons:c,coupons:exibidos}]}}}})};</script>`;
  const um=extra=>cupom('14189993','35% OFF','Em produtos selecionados','Sem compra mínima.','Limite de R$ 500',undefined,extra);
  const lista='https://lista.mercadolivre.com.br/_Container_aff-list-75?coupon_campaign_id=14189993';
  const [vip]=lerCupons(dados([um({code:'MELIVIP35',activation_type:'INPUT_CODE'})],[{campaignId:'14189993',action:{type:'link',value:lista}}]));
  assert.deepEqual([vip.code,vip.products_url,vip.products_checked],['MELIVIP35',lista,true]);
  for(const extra of [{code:'MELIVIP35',activation_type:'EU_QUERO'},{code:'a'.repeat(88),activation_type:'INPUT_CODE'},{code:'MELIVIP35'}]){
    assert.equal(lerCupons(dados([um(extra)]))[0].code,'');
  }
  assert.equal(lerCupons(dados([um({})],[{campaignId:'14189993',action:{type:'link',value:'nada'}}]))[0].products_checked,false);
  assert.deepEqual([cleanCoupon({...bom,code:'MELIVIP35',products_checked:true},1_900_000_000)].map(c=>[c.code,c.products_checked]),[['MELIVIP35',true]]);
  assert.deepEqual([cleanCoupon({...bom,code:'<b>x</b>',products_checked:'sim'},1_900_000_000)].map(c=>[c.code,c.products_checked]),[['',false]]);
});

import {linkDosProdutos} from '../../extensao/mercadolivre/cupons.js';

test('extensão: link da lista de produtos do cupom (Conferir ou padrão da campanha)', () => {
  assert.equal(linkDosProdutos('13305789','https://lista.mercadolivre.com.br/_Container_13305789?coupon_campaign_id=13305789'),
    'https://lista.mercadolivre.com.br/_Container_13305789?coupon_campaign_id=13305789');
  assert.equal(linkDosProdutos('14034559'), 'https://lista.mercadolivre.com.br/_Container_14034559?coupon_campaign_id=14034559');
  assert.equal(linkDosProdutos('1', 'https://evil.com/x'), 'https://lista.mercadolivre.com.br/_Container_1?coupon_campaign_id=1');
  assert.equal(cleanCoupon({...bom, products_url:'https://evil.com/x'},1_900_000_000).products_url, null);
  assert.equal(cleanCoupon({...bom, products_url:'https://lista.mercadolivre.com.br/_Container_1'},1_900_000_000).products_url,
    'https://lista.mercadolivre.com.br/_Container_1');
});
