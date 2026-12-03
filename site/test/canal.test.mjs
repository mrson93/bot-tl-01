import assert from 'node:assert/strict';
import test from 'node:test';
import {canal,comCanal} from '../functions/_canal.js';
import {onRequestGet as loja} from '../functions/loja/[slug].js';
import {onRequestGet as cupom} from '../functions/cupom/[id].js';

const HOSTS='s.shopee.com.br,amazon.com.br,mercadolivre.com.br,amzn.to';

test('canal: troca só a tag/etiqueta e nunca tira o código de afiliado', () => {
  assert.equal(canal('BSKY'),'bsky');
  assert.equal(canal('qualquer'),null);
  assert.equal(comCanal('https://www.amazon.com.br/cupons?tag=canaltb-site-20','bsky'),
    'https://www.amazon.com.br/cupons?tag=canaltb-bluesky-20');
  assert.equal(comCanal('https://www.mercadolivre.com.br/?matt_word=tbsite&matt_tool=71195511','telegram'),
    'https://www.mercadolivre.com.br/?matt_word=tbtelegram&matt_tool=71195511');
  // Sem tag (Amazon) ou sem matt_tool (Mercado Livre): não mexe.
  assert.equal(comCanal('https://www.amazon.com.br/cupons','bsky'),'https://www.amazon.com.br/cupons');
  assert.equal(comCanal('https://www.mercadolivre.com.br/?matt_word=x','bsky'),'https://www.mercadolivre.com.br/?matt_word=x');
  // Instagram não tem etiqueta no Mercado Livre: fica a do link.
  assert.equal(comCanal('https://www.mercadolivre.com.br/?matt_word=tbsite&matt_tool=71195511','instagram'),
    'https://www.mercadolivre.com.br/?matt_word=tbsite&matt_tool=71195511');
  assert.equal(comCanal('https://s.shopee.com.br/abc','bsky'),'https://s.shopee.com.br/abc');
  assert.equal(comCanal('https://www.amazon.com.br/x?tag=canaltabarato-20','invalido'),'https://www.amazon.com.br/x?tag=canaltabarato-20');
});

function db(linhas){
  return {prepare(sql){return {args:[],bind(...a){this.args=a;return this;},
    async first(){
      if(sql.includes('FROM store_links WHERE slug=?')) return linhas[this.args[0]]?{destination:linhas[this.args[0]]}:null;
      if(sql.includes('FROM store_links WHERE destination=?')){const s=Object.keys(linhas).find(k=>linhas[k]===this.args[0]&&k.startsWith('cupons-'));return s?{slug:s}:null;}
      if(sql.includes('FROM coupons')) return linhas.__cupom?{destination:linhas.__cupom}:null;
      return null;},
    async run(){return {};}};}};
}
const ctx=(url,slug,linhas)=>({params:{slug,id:slug},request:new Request(url),waitUntil(){},
  env:{DB:db(linhas),ALLOWED_DESTINATION_HOSTS:HOSTS}});

test('/loja: canal escolhe a versão do canal (Shopee) ou troca a tag (Amazon/ML)', async () => {
  const linhas={'cupons-shopee':'https://s.shopee.com.br/geral','cupons-shopee-bsky':'https://s.shopee.com.br/bsky',
    'amazon':'https://www.amazon.com.br/?tag=canaltb-site-20','mercadolivre':'https://www.mercadolivre.com.br/?matt_word=tbsite&matt_tool=71195511'};
  const destino=async(url,slug)=>(await loja(ctx(url,slug,linhas))).headers.get('Location');
  assert.equal(await destino('https://canaltabarato.com.br/loja/cupons-shopee?c=bsky','cupons-shopee'),'https://s.shopee.com.br/bsky');
  assert.equal(await destino('https://canaltabarato.com.br/loja/cupons-shopee?c=x','cupons-shopee'),'https://s.shopee.com.br/geral');
  assert.equal(await destino('https://canaltabarato.com.br/loja/cupons-shopee','cupons-shopee'),'https://s.shopee.com.br/geral');
  assert.equal(await destino('https://canaltabarato.com.br/loja/amazon?c=telegram','amazon'),'https://www.amazon.com.br/?tag=canaltb-telegram-20');
  assert.equal(await destino('https://canaltabarato.com.br/loja/mercadolivre?c=alerta','mercadolivre'),
    'https://www.mercadolivre.com.br/?matt_word=tbalerta&matt_tool=71195511');
  assert.equal(await destino('https://canaltabarato.com.br/loja/amazon?c=xx','amazon'),'https://www.amazon.com.br/?tag=canaltb-site-20');
});

test('/cupom: clique vindo de um post leva o canal até a loja', async () => {
  const linhas={'cupons-shopee':'https://s.shopee.com.br/geral','cupons-shopee-x':'https://s.shopee.com.br/x',__cupom:'https://s.shopee.com.br/geral'};
  const r=await cupom(ctx('https://canaltabarato.com.br/cupom/radar_1?c=x','radar_1',linhas));
  assert.equal(r.headers.get('Location'),'https://s.shopee.com.br/x');
  const ml={__cupom:'https://www.mercadolivre.com.br/cupons?matt_word=tbsite&matt_tool=71195511'};
  const r2=await cupom(ctx('https://canaltabarato.com.br/cupom/radar_2?c=bsky','radar_2',ml));
  assert.equal(r2.headers.get('Location'),'https://www.mercadolivre.com.br/cupons?matt_word=tbbluesky&matt_tool=71195511');
});
