import assert from 'node:assert/strict';
import test from 'node:test';
import {onRequestGet,onRequestPost} from '../functions/api/stores.js';

function database(rows=[]){
  return {prepare(sql){return {sql,args:[],bind(...args){this.args=args;return this;},
    async all(){assert.doesNotMatch(sql,/slug<>'mercadolivre'/);return {results:rows};},
    async run(){return {meta:{changes:1}};}};}};
}

test('lista as lojas, Mercado Livre incluído',async()=>{
  const lojas=[{slug:'mercadolivre',name:'Mercado Livre'},{slug:'shopee',name:'Shopee'}];
  const response=await onRequestGet({env:{DB:database(lojas)}});
  assert.deepEqual((await response.json()).stores,lojas);
});

async function postarMl(destination,source='Mercado Livre'){
  const token='t'.repeat(32);
  const request=new Request('https://canaltabarato.com.br/api/stores',{method:'POST',
    headers:{Authorization:`Bearer ${token}`,'Content-Type':'application/json'},
    body:JSON.stringify({source,destination})});
  return (await onRequestPost({request,env:{DB:database(),PUBLISH_TOKEN:token,
    ALLOWED_DESTINATION_HOSTS:'mercadolivre.com.br'}})).status;
}

test('Mercado Livre: aceita só a página com o código de afiliado, nunca o perfil',async()=>{
  assert.equal(await postarMl('https://www.mercadolivre.com.br/?matt_word=canaltabarato&matt_tool=71195511'),201);
  assert.equal(await postarMl('https://www.mercadolivre.com.br/'),400);
  assert.equal(await postarMl('https://www.mercadolivre.com.br/social/fulano/lists/1?matt_tool=71195511'),400);
  // Página da campanha (cupons do 12.12/Natal): também só com o código de afiliado.
  assert.equal(await postarMl('https://www.mercadolivre.com.br/natal?matt_word=canaltabarato&matt_tool=71195511','Cupons Mercado Livre Natal'),201);
  assert.equal(await postarMl('https://www.mercadolivre.com.br/natal','Cupons Mercado Livre Natal'),400);
});
