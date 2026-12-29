import assert from 'node:assert/strict';
import test from 'node:test';
import {descontoAnunciado,priceLevel,withPriceLevel} from '../functions/api/offers.js';
import {offerCard} from '../functions/_site.js';
import {onRequestGet as offerPage} from '../functions/oferta/[id].js';

test('selo: desconto anunciado alto com preço normal vira "inflado"',()=>{
  assert.equal(descontoAnunciado({price:100,original_price:200,discount:10}),50);
  assert.equal(descontoAnunciado({price:100,discount:30}),30);
  assert.equal(priceLevel(100,100,10,50),'inflado');
  // Queda de verdade continua "baixo", mesmo com desconto anunciado.
  assert.equal(priceLevel(90,100,10,50),'baixo');
  // Preço que nunca mudou não é mais "baixo" (era o selo de 586 dos 705 produtos).
  assert.equal(priceLevel(100,100,30),'medio');
  // Sem 7 dias não há selo; com desconto pequeno, fica como antes.
  assert.equal(priceLevel(100,100,5,50),null);
  assert.equal(priceLevel(100,100,10,10),'medio');
  assert.equal(withPriceLevel({price:100,original_price:200,history_normal:100,history_normal_days:10}).price_level,'inflado');
});

test('card com desconto inflado esconde o −X% e o preço riscado',()=>{
  const base={id:'shopee_1',title:'Panela',price:100,original_price:200,discount:50,image_url:'https://example.com/a.jpg',source:'Shopee'};
  const inflado=offerCard({...base,price_level:'inflado'});
  assert.match(inflado,/🟠 Desconto inflado/);
  assert.doesNotMatch(inflado,/−50%/);
  assert.doesNotMatch(inflado,/class="was"/);
  const normal=offerCard({...base,price_level:'baixo'});
  assert.match(normal,/−50%/);
  assert.match(normal,/class="was"/);
});

async function pagina(offer,precos){
  const agora=Math.floor(Date.now()/1000);
  const prices=precos.map((price,index)=>({price,observed_at:agora-(precos.length-index)*86400}));
  const DB={prepare(){return {bind(){return this;},async first(){return offer;}};},async batch(){return [{results:prices},{results:[]}];}};
  return (await offerPage({params:{id:offer.id},env:{DB}})).text();
}
const oferta={id:'shopee_1',title:'Panela antiaderente',image_url:'https://example.com/p.jpg',source:'Shopee',
  category:'casa',shop:'Loja',published_at:Math.floor(Date.now()/1000)-3600,last_checked_at:Math.floor(Date.now()/1000)-3600,availability:'active'};

test('página: preço normal (mediana) e veredito de desconto inflado',async()=>{
  const texto=await pagina({...oferta,price:100,original_price:200,discount:50},[95,100,101,99,100,102,100,100]);
  assert.match(texto,/Preço normal \(mediana\)/);
  assert.match(texto,/Desconto da loja inflado/);
  assert.match(texto,/Desconto anunciado: 50% · medido por nós: 0%/);
  assert.doesNotMatch(texto,/class="was"/);
});

test('página: mostra quanto está abaixo do preço normal',async()=>{
  const texto=await pagina({...oferta,price:150,original_price:200,discount:25},[190,190,195,185,190,170,160,150]);
  assert.match(texto,/abaixo do preço normal/);
  assert.doesNotMatch(texto,/Desconto da loja inflado/);
  assert.match(texto,/class="was"/);
});
