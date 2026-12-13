import assert from 'node:assert/strict';
import test from 'node:test';
import {onRequestGet,titleSearchTerms} from '../functions/api/offers.js';

test('busca separa palavras, limita termos e escapa curingas do SQL',()=>{
  assert.deepEqual(titleSearchTerms(' Galaxy   A36 256GB '),['%Galaxy%','%A36%','%256GB%']);
  assert.deepEqual(titleSearchTerms('100%_'),['%100\\%\\_%']);
  assert.equal(titleSearchTerms('a b c d e f g h i').length,8);
});

test('catálogo procura todos os termos sem exigir que estejam juntos no título',async()=>{
  let principal;
  const DB={prepare(sql){const st={sql,args:[],bind(...args){this.args=args;return this;},
    async all(){if(sql.includes('o.title LIKE'))principal=this;return {results:[{id:'1',title:'Samsung Galaxy A36 5G com 256GB'}]};},
    async first(){return sql.includes('COUNT(*)total')?{total:1,latest:0,best_discount:0}:null;},
    async run(){return {};}};return st;},
    async batch(items){return items.map(item=>item.sql.includes('group_concat')?{results:[{sources:'Amazon',categories:'eletronicos'}]}:{results:[]});}};
  const request=new Request('https://canaltabarato.com.br/api/offers?q=Galaxy+A36+256GB');
  const response=await onRequestGet({request,env:{DB}}),data=await response.json();
  assert.equal(data.total,1);
  assert.equal((principal.sql.match(/o\.title LIKE \?/g)||[]).length,3);
  assert.match(principal.sql,/LEFT JOIN offer_stats s/);
  assert.deepEqual(principal.args.slice(1,4)  // 1 data de cliques antes dos termos
    ,['%Galaxy%','%A36%','%256GB%']);
  assert.deepEqual(data.facets.sources,['Amazon']);
});
