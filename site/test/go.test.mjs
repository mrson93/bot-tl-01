import assert from 'node:assert/strict';
import test from 'node:test';
import {onRequestGet} from '../functions/go/[id].js';

function contexto(row,id='mercadolivre_MLB1'){
  const esperas=[];
  return {esperas,params:{id},request:new Request(`https://canaltabarato.com.br/go/${id}?utm_source=meta`),
    env:{ALLOWED_DESTINATION_HOSTS:'mercadolivre.com.br,amazon.com.br',DB:{prepare(){return {bind(){return this;},
      async first(){return row;},async run(){return {};},async all(){return {results:[]};}};}}},
    waitUntil(p){esperas.push(Promise.resolve(p).catch(()=>{}));}};
}

test('go: oferta ativa vai direto para o link de afiliado e conta o clique',async()=>{
  const c=contexto({title:'Galaxy S26 Ultra',destination:'https://www.mercadolivre.com.br/p/MLB1?matt_tool=1',availability:'available'});
  const r=await onRequestGet(c);
  assert.equal(r.status,302);
  assert.equal(r.headers.get('Location'),'https://www.mercadolivre.com.br/p/MLB1?matt_tool=1');
  assert.equal(c.esperas.length,1);
});

test('go: oferta que acabou ou destino fora das lojas cai na página da oferta',async()=>{
  for(const row of [{title:'Galaxy S26 Ultra',destination:'https://www.mercadolivre.com.br/p/MLB1',availability:'unavailable'},
    {title:'Galaxy S26 Ultra',destination:'https://evil.example/x',availability:'available'}]){
    const c=contexto(row);
    const r=await onRequestGet(c);
    assert.equal(r.status,302);
    assert.match(r.headers.get('Location'),/^https:\/\/canaltabarato\.com\.br\/oferta\/galaxy-s26-ultra--mercadolivre_MLB1$/);
    assert.equal(c.esperas.length,0);
  }
  assert.equal((await onRequestGet(contexto(null))).status,404);
});
