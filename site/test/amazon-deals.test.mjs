import assert from 'node:assert/strict';
import test from 'node:test';
import {cleanDeal,onRequestGet,onRequestPost} from '../functions/api/amazon-deals.js';
import {escolherOfertas,precoBR,limparTitulo,migrarOpcoesBusca,PADRAO_BUSCA} from '../../extensao/amazon/escolha.js';

const FOTO='https://m.media-amazon.com/images/I/71abc.jpg';
const lido=(asin,extra={})=>({asin,title:'Fritadeira Air Fryer Mondial 4L 1500W',price_text:'R$ 196,00',
  original_text:'R$ 319,00',image:FOTO,vendas:1000,blackFriday:false,prime:false,menorPrecoDias:0,...extra});

test('extensão: só ofertas com preço "de" da Amazon, desconto mínimo e mais compradas primeiro', () => {
  assert.equal(precoBR('R$ 1.137,00'),1137);
  assert.equal(precoBR('sem preço'),null);
  const escolhidas=escolherOfertas([
    lido('B000000001',{vendas:50}),
    lido('B000000002',{vendas:5000}),
    lido('B000000003',{original_text:''}),                       // sem preço "de"
    lido('B000000004',{price_text:'R$ 290,00'}),                  // 9% de desconto
    lido('B000000005',{image:'https://evil.com/x.jpg'}),          // foto de fora
    lido('B000000006',{title:'Ab'}),
    lido('B000000002',{vendas:9999}),                             // repetido
    lido('B000000007',{vendas:10}),
  ],{descontoMin:30,vendasMin:20,max:20});
  assert.deepEqual(escolhidas.map(o=>o.asin),['B000000002','B000000001']);
  assert.equal(escolhidas[0].discount,38);
  assert.equal(escolhidas[0].original_price,319);
  assert.equal(escolherOfertas([lido('B000000001'),lido('B000000002')],{max:1}).length,1);
});

test('site: oferta sem preço "de" maior, sem foto da Amazon ou com ASIN inválido fica de fora', () => {
  const bom={asin:'B000000001',title:'Fritadeira Air Fryer Mondial 4L',price:196,original_price:319,image:FOTO,sales_month:1000};
  assert.ok(cleanDeal(bom));
  assert.equal(cleanDeal({...bom,original_price:196}),null);
  assert.equal(cleanDeal({...bom,image:'https://evil.com/a.jpg'}),null);
  assert.equal(cleanDeal({...bom,asin:'b0'}),null);
  assert.equal(cleanDeal({...bom,title:'<script>Fritadeira Air Fryer'}).title,'scriptFritadeira Air Fryer');
});

function fakeDb(){
  const state={row:null};
  return {state,prepare(sql){return {args:[],bind(...a){this.args=a;return this;},
    async run(){if(sql.startsWith('INSERT')){const [deals,captured_at]=this.args;state.row={deals,captured_at};}return {};},
    async first(){return state.row;}};}};
}
const req=(metodo,token,body)=>new Request('https://canaltabarato.com.br/api/amazon-deals',{method:metodo,
  headers:{Authorization:`Bearer ${token}`,'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined});

test('site: extensão grava com o token da lista e o bot lê com o token de publicação', async () => {
  const env={DB:fakeDb(),AMAZON_LIST_TOKEN:'t'.repeat(32),PUBLISH_TOKEN:'p'.repeat(32)};
  const deal={asin:'B000000001',title:'Fritadeira Air Fryer Mondial 4L',price:196,original_price:319,image:FOTO,sales_month:1000,prime:true};
  assert.equal((await onRequestPost({request:req('POST','x'.repeat(32),{deals:[deal]}),env})).status,401);
  assert.equal((await onRequestPost({request:req('POST','t'.repeat(32),{deals:[deal,deal]}),env})).status,201);
  assert.equal((await onRequestPost({request:req('POST','t'.repeat(32),{nada:1}),env})).status,400);
  assert.equal((await onRequestGet({request:req('GET','t'.repeat(32)),env})).status,401);
  const lida=await (await onRequestGet({request:req('GET','p'.repeat(32)),env})).json();
  assert.equal(lida.deals.length,1);
  assert.equal(lida.deals[0].prime,true);
  // Busca que rodou e não achou nada também grava (mostra que está viva).
  assert.equal((await onRequestPost({request:req('POST','t'.repeat(32),{deals:[]}),env})).status,201);
});

test('extensão: título de cartão sem descrição na foto perde selo, prazo e preços colados', () => {
  assert.equal(limparTitulo('O segredo55% offTermina amanhãR$ 40,40R$4040De:R$ 89,90R$ 89,90'),'O segredo');
  assert.equal(limparTitulo('Dom Casmurro - Edição de Luxo Almofadada60% offOfertas 12.12R$ 27,41'),'Dom Casmurro - Edição de Luxo Almofadada');
  assert.equal(limparTitulo('Perfume Hanaan, Eau de Parfum, 100ml48% offTermina em R$ 92,28'),'Perfume Hanaan, Eau de Parfum, 100ml');
  assert.equal(limparTitulo('Fritadeira Air Fryer Mondial 4L 1500W'),'Fritadeira Air Fryer Mondial 4L 1500W');
  const [livro]=escolherOfertas([lido('B000000009',{title:'O cortiço48% offOfertas 12.12R$ 36,33R$3633De:R$ 69,90'})]);
  assert.equal(livro.title,'O cortiço');
});

test('busca automática da Amazon: padrões novos (20% e 40) e migração só dos padrões antigos',()=>{
  assert.deepEqual(PADRAO_BUSCA,{descontoAuto:20,maxAuto:40});
  assert.deepEqual(migrarOpcoesBusca({descontoAuto:30,maxAuto:20}),{descontoAuto:20,maxAuto:40});
  assert.deepEqual(migrarOpcoesBusca({descontoAuto:25,maxAuto:20}),{maxAuto:40});
  assert.deepEqual(migrarOpcoesBusca({descontoAuto:40,maxAuto:10}),{});
  assert.deepEqual(migrarOpcoesBusca({}),{});
  assert.deepEqual(migrarOpcoesBusca(undefined),{});
});

test('Amazon: guarda a página de origem e quanto cada página rendeu; falha do diagnóstico não perde as ofertas',async()=>{
  const env={AMAZON_LIST_TOKEN:'t'.repeat(32),PUBLISH_TOKEN:'p'.repeat(32)};
  const base={asin:'B0ABCDEFGH',title:'Perfume 100 ml',price:90,original_price:150,image:'https://m.media-amazon.com/images/I/x.jpg'};
  assert.equal(cleanDeal({...base,pagina:'beauty'}).pagina,'beauty');
  assert.ok(!('pagina' in cleanDeal({...base,pagina:'<script>'})));
  assert.ok(!('pagina' in cleanDeal(base)));
  const enviar=async(leitura,quebrar=false)=>{
    const gravacoes=[];
    const DB={prepare(sql){return {args:[],bind(...a){this.args=a;return this;},async first(){return null;},
      async run(){if(quebrar&&sql.includes('amazon_leituras')) throw new Error('D1');if(sql.startsWith('INSERT')) gravacoes.push([sql.split('(')[0],this.args]);return {};}};}};
    const resposta=await onRequestPost({request:req('POST','t'.repeat(32),{deals:[{...base,pagina:'beauty'}],leitura}),env:{...env,DB}});
    assert.equal(resposta.status,201);
    return gravacoes;
  };
  const [ofertas,leitura]=await enviar({pagina:'beauty',lidas:44});
  assert.equal(JSON.parse(ofertas[1][0])[0].pagina,'beauty');
  assert.deepEqual(leitura[1].slice(0,3),['beauty',44,1]);
  assert.equal((await enviar({pagina:'beauty',lidas:'x'})).length,1);
  assert.equal((await enviar(undefined)).length,1);
  assert.equal((await enviar({pagina:'beauty',lidas:44},true)).length,1);
});
